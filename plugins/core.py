from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import MAX_FILE_SIZE_MB
from i18n import t
from storage import get_setting, set_user_language

PLUGIN_NAME = "Core commands"
router = Router(name="core")


def main_menu(user_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(user_id, "upload"), callback_data="menu:upload"), InlineKeyboardButton(text=t(user_id, "files"), callback_data="menu:files")],
        [InlineKeyboardButton(text=t(user_id, "stats"), callback_data="menu:stats"), InlineKeyboardButton(text=t(user_id, "subscribe"), callback_data="menu:subscribe")],
        [InlineKeyboardButton(text=t(user_id, "tools"), callback_data="menu:tools"), InlineKeyboardButton(text=t(user_id, "help"), callback_data="menu:help")],
        [InlineKeyboardButton(text=t(user_id, "channel"), callback_data="menu:channel"), InlineKeyboardButton(text=t(user_id, "language_button"), callback_data="language:open")],
        [InlineKeyboardButton(text=t(user_id, "admin"), callback_data="admin:open")]
    ])


def language_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇮🇷 فارسی", callback_data="language:set:fa"),
         InlineKeyboardButton(text="🇬🇧 English", callback_data="language:set:en")]
    ])


@router.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    await message.answer(
        f"{t(uid, 'hello')}\n\n{t(uid, 'intro')}\n{t(uid, 'limit', size=max_size_mb)}\n\n{t(uid, 'menu_hint')}",
        reply_markup=main_menu(uid)
    )


@router.callback_query(F.data == "language:open")
async def open_language(callback: CallbackQuery):
    await callback.message.answer(t(callback.from_user.id, "choose_language"), reply_markup=language_keyboard())
    await callback.answer()


@router.callback_query(F.data.startswith("language:set:"))
async def set_language(callback: CallbackQuery):
    language = callback.data.rsplit(":", 1)[1]
    set_user_language(callback.from_user.id, language)
    await callback.message.answer(
        "✅ زبان ربات روی فارسی تنظیم شد." if language == "fa" else "✅ Bot language set to English.",
        reply_markup=main_menu(callback.from_user.id)
    )
    await callback.answer()


@router.message(Command("help"))
async def help_command(message: Message):
    uid = message.from_user.id
    await message.answer(f"{t(uid, 'help_title')}\n\n{t(uid, 'help_body')}")


@router.message(Command("plugins"))
async def plugins_command(message: Message):
    from plugins import LOADED_PLUGINS
    names = "\n".join(f"• {name}" for name in LOADED_PLUGINS) or "No active plugins."
    await message.answer(f"Active plugins:\n{names}")
