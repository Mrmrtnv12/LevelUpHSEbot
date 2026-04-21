from aiogram import Router
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, CommandObject
from sqlalchemy import select
from database import async_session_maker
from models import User, Transaction, Achievement
from keyboards import shop_keyboard, main_menu_keyboard
from config import ADMIN_IDS

router = Router()

async def check_achievements(user: User, session, bot):
    achievements_map = {
        "Новичок": 100,
        "Активист": 500,
        "Эксперт": 1000,
        "Легенда": 5000
    }

    result = await session.execute(
        select(Achievement.name).where(Achievement.user_id == user.telegram_id)
    )
    earned = {row[0] for row in result.all()}

    for ach_name, threshold in achievements_map.items():
        if user.balance >= threshold and ach_name not in earned:
            new_ach = Achievement(user_id=user.telegram_id, name=ach_name)
            session.add(new_ach)
            await bot.send_message(
                user.telegram_id,
                f"🏅 Поздравляем! Вы получили достижение: **{ach_name}**!",
                parse_mode="Markdown"
            )

@router.message(Command("start"))
async def cmd_start(message: Message):
    telegram_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    async with async_session_maker() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()

        if not user:
            new_user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
                balance=0,
                level=1,
                role='admin' if telegram_id in ADMIN_IDS else 'student'
            )
            session.add(new_user)
            await session.commit()
            await message.answer(
                f"Добро пожаловать, {first_name}! Ты зарегистрирован в системе.",
                reply_markup=main_menu_keyboard()
            )
        else:
            await message.answer(
                f"С возвращением, {first_name}!",
                reply_markup=main_menu_keyboard()
            )



@router.message(Command("profile"))
async def cmd_profile(message: Message):
    telegram_id = message.from_user.id
    async with async_session_maker() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()

        if user:
            await message.answer(
                f"👤 Профиль:\n"
                f"Имя: {user.first_name}\n"
                f"Баланс: {user.balance} баллов\n"
                f"Уровень: {user.level}\n"
                f"Дата регистрации: {user.created_at.strftime('%d.%m.%Y')}"
            )
        else:
            await message.answer("Сначала введите /start для регистрации.")


@router.message(Command("shop"))
async def cmd_shop(message: Message):
    await message.answer("🎮 Магазин бонусов:", reply_markup=shop_keyboard())


@router.callback_query(lambda c: c.data.startswith("buy_"))
async def process_buy(callback: CallbackQuery):
    item = callback.data.replace("buy_", "")
    user_id = callback.from_user.id

    prices = {
        "sticker": 50,
        "cheatsheet": 200,
        "automatic": 500
    }

    if item not in prices:
        await callback.answer("Товар не найден", show_alert=True)
        return

    price = prices[item]
    async with async_session_maker() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == user_id)
        )
        user = result.scalar_one_or_none()

        if not user:
            await callback.answer("Сначала зарегистрируйтесь через /start", show_alert=True)
            return

        if user.balance < price:
            await callback.answer(f"Недостаточно баллов! Нужно {price}, у вас {user.balance}", show_alert=True)
            return

        user.balance -= price
        await check_achievements(user, session, callback.bot)

        transaction = Transaction(
            user_id=user_id,
            amount=-price,
            description=f"Покупка: {item}"
        )
        session.add(transaction)
        await session.commit()

        await callback.answer(f"✅ Ты приобрёл {item}!", show_alert=True)
        await callback.message.edit_text(f"Покупка совершена! Остаток баллов: {user.balance}")


@router.callback_query(lambda c: c.data == "cancel")
async def cancel_callback(callback: CallbackQuery):
    await callback.message.delete()
    await callback.answer("Действие отменено")


@router.message(Command("add_points"))
async def cmd_add_points(message: Message, command: CommandObject):
    # Проверка прав
    async with async_session_maker() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == message.from_user.id)
        )
        cur_user = result.scalar_one_or_none()
        if not cur_user or cur_user.role not in ['admin', 'teacher']:
            await message.answer("⛔ У вас нет прав.")
            return

    args = command.args
    if not args:
        await message.answer("Формат: /add_points @username количество [причина]")
        return

    parts = args.split()
    if len(parts) < 2:
        await message.answer("Нужно указать username и количество баллов.")
        return

    username = parts[0].lstrip('@')
    try:
        points = int(parts[1])
    except ValueError:
        await message.answer("Количество баллов должно быть числом.")
        return

    reason = " ".join(parts[2:]) if len(parts) > 2 else "Без пояснения"

    async with async_session_maker() as session:
        result = await session.execute(
            select(User).where(User.username == username)
        )
        user = result.scalar_one_or_none()

        if not user:
            await message.answer(f"Пользователь @{username} не найден в базе.")
            return

        user.balance += points
        transaction = Transaction(
            user_id=user.telegram_id,
            amount=points,
            description=f"Начислено админом: {reason}"
        )
        session.add(transaction)
        await check_achievements(user, session, message.bot)
        await session.commit()
        await message.answer(f"✅ Начислено {points} баллов пользователю @{username}. Текущий баланс: {user.balance}")


@router.message(Command("leaderboard"))
async def cmd_leaderboard(message: Message):
    async with async_session_maker() as session:
        result = await session.execute(
            select(User).order_by(User.balance.desc()).limit(10)
        )
        top_users = result.scalars().all()

        if not top_users:
            await message.answer("Пока нет пользователей в рейтинге.")
            return

        text = "🏆 Топ студентов по баллам:\n\n"
        for idx, user in enumerate(top_users, 1):
            name = user.first_name or user.username or f"User{user.telegram_id}"
            text += f"{idx}. {name} — {user.balance} баллов\n"
        await message.answer(text)


@router.message(Command("achievements"))
async def cmd_achievements(message: Message):
    user_id = message.from_user.id
    async with async_session_maker() as session:
        result = await session.execute(
            select(Achievement).where(Achievement.user_id == user_id).order_by(Achievement.awarded_at)
        )
        achs = result.scalars().all()
        if not achs:
            await message.answer("У вас пока нет достижений.")
            return
        text = "🏅 Ваши достижения:\n"
        for ach in achs:
            text += f"• {ach.name} — получено {ach.awarded_at.strftime('%d.%m.%Y')}\n"
        await message.answer(text)

@router.message(lambda message: message.text == "👤 Профиль")
async def profile_button(message: Message):
    await cmd_profile(message) 

@router.message(lambda message: message.text == "🏪 Магазин")
async def shop_button(message: Message):
    await cmd_shop(message)

@router.message(lambda message: message.text == "🏆 Рейтинг")
async def leaderboard_button(message: Message):
    await cmd_leaderboard(message)

@router.message(lambda message: message.text == "🏅 Достижения")
async def achievements_button(message: Message):
    await cmd_achievements(message)

@router.message()
async def echo_all(message: Message):
    await message.answer(f"Эхо: {message.text}")