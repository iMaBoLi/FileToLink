from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, WebAppInfo

from bot.config import MAX_FILE_SIZE_MB, get_base_url
from bot.i18n import t
from bot.storage import get_setting, set_user_language, upsert_user_profile
from bot.advanced import ensure_account, register_referral

PLUGIN_NAME = "Core commands"
router = Router(name="core")


def main_menu(user_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(user_id, "upload"), callback_data="menu:upload"), InlineKeyboardButton(text=t(user_id, "files"), callback_data="menu:files")],
        [InlineKeyboardButton(text=t(user_id, "stats"), callback_data="menu:stats"), InlineKeyboardButton(text=t(user_id, "subscribe"), callback_data="menu:subscribe")],
        [InlineKeyboardButton(text=t(user_id, "tools"), callback_data="menu:tools"), InlineKeyboardButton(text=t(user_id, "help"), callback_data="menu:help")],
        [InlineKeyboardButton(text=t(user_id, "channel"), callback_data="menu:channel"), InlineKeyboardButton(text=t(user_id, "language_button"), callback_data="language:open")],
        *([[InlineKeyboardButton(text=t(user_id, "miniapp_open"), web_app=WebAppInfo(url=get_base_url() + "/app"))]] if get_base_url() else []),
        [InlineKeyboardButton(text=t(user_id, "admin"), callback_data="admin:open")]
    ])


def language_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(0, "language_fa"), callback_data="language:set:fa"),
         InlineKeyboardButton(text=t(0, "language_en"), callback_data="language:set:en")]
    ])


@router.message(CommandStart())
async def start(message: Message):
    uid = message.from_user.id
    ensure_account(uid)
    upsert_user_profile(uid, message.from_user.username or "", message.from_user.first_name or "", message.from_user.last_name or "", message.from_user.language_code or "", getattr(message.from_user, "is_premium", False))
    start_args = (message.text or "").split(maxsplit=1)
    if len(start_args) == 2 and start_args[1].startswith("ref_") and start_args[1][4:].isdigit():
        register_referral(int(start_args[1][4:]), uid)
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
        t(callback.from_user.id, "language_saved"),
        reply_markup=main_menu(callback.from_user.id)
    )
    await callback.answer()


@router.message(Command("help"))
async def help_command(message: Message):
    uid = message.from_user.id
    await message.answer(f"{t(uid, 'help_title')}\n\n{t(uid, 'help_body')}")


@router.message(Command("plugins"))
async def plugins_command(message: Message):
    await message.answer(t(message.from_user.id, "plugin_list"))



@router.message(Command("invite"))
async def invite_command(message: Message):
    me = await message.bot.get_me()
    link = f"https://t.me/{me.username}?start=ref_{message.from_user.id}"
    await message.answer(t(message.from_user.id, "invite_text", url=link))
