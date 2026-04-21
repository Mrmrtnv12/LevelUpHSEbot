from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

def shop_keyboard():
    builder = InlineKeyboardBuilder()
    builder.button(text="🎁 Наклейка (50 баллов)", callback_data="buy_sticker")
    builder.button(text="📝 Шпаргалка (200 баллов)", callback_data="buy_cheatsheet")
    builder.button(text="⭐ Автомат (500 баллов)", callback_data="buy_automatic")
    builder.button(text="❌ Отмена", callback_data="cancel")
    builder.adjust(1)
    return builder.as_markup()

from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

def main_menu_keyboard():
    """Главная клавиатура с командами"""
    buttons = [
        [KeyboardButton(text="👤 Профиль")],
        [KeyboardButton(text="🏪 Магазин")],
        [KeyboardButton(text="🏆 Рейтинг")],
        [KeyboardButton(text="🏅 Достижения")]
    ]
    keyboard = ReplyKeyboardMarkup(
        keyboard=buttons,
        resize_keyboard=True, 
        input_field_placeholder="Выберите действие"
    )
    return keyboard
