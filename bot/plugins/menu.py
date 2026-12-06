from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from urllib.parse import quote

from bot.config import ADMIN_ID
from bot.i18n import t
from bot.advanced import create_subscription_request_with_coupon
from bot.storage import create_subscription_request, list_user_files, user_stats
from bot.i18n import language_code

PLUGIN_NAME = "Interactive menu"
router = Router(name="menu")


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"
    return f"{size / 1024:.1f} KB"


@router.callback_query(F.data == "menu:upload")
async def upload_hint(callback: CallbackQuery):
    await callback.message.answer(t(callback.from_user.id, "send_file"))
    await callback.answer()


@router.callback_query(F.data == "menu:files")
async def files_hint(callback: CallbackQuery):
    uid = callback.from_user.id
    rows = list_user_files(uid, 10)
    if not rows:
        await callback.message.answer(t(uid, "no_files"))
        await callback.answer()
        return
    from bot.config import get_base_url
    base = get_base_url()
    buttons = []
    lines = [t(uid, "recent_files"), ""]
    for item in rows:
        url = f"{base}/d/{item['token']}/{quote(item['filename'])}" if base else ""
        lines.append(f"• {item['filename']} · {format_size(item['size'])}")
        if url:
            lines.append(url)
            buttons.append([InlineKeyboardButton(text=t(uid, "download_label") + f" · {item['filename'][:20]}", url=url)])
        buttons.append([InlineKeyboardButton(text=f"{t(uid, 'zip_add')} · {item['filename'][:22]}", callback_data=f"zip:add:{item['token']}"),
                        InlineKeyboardButton(text=t(uid, "delete"), callback_data=f"file:delete:{item['token']}")])
    buttons.append([InlineKeyboardButton(text=t(uid, "zip"), callback_data="zip:make"),
                    InlineKeyboardButton(text=t(uid, "clear"), callback_data="zip:clear")])
    await callback.message.answer("\n".join(lines) + "\n\n" + t(uid, "files_hint"), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons), disable_web_page_preview=True)
    await callback.answer()


@router.callback_query(F.data == "menu:stats")
async def stats_hint(callback: CallbackQuery):
    uid = callback.from_user.id
    data = user_stats(uid)
    await callback.message.answer(
        f"{t(uid, 'stats_title')}\n\n"
        f"{t(uid, 'count', count=data['count'])}\n"
        f"{t(uid, 'total', size=format_size(data['bytes']) if data['bytes'] else '0 KB')}\n"
        f"{t(uid, 'downloads', count=data['downloads'])}"
    )
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def help_hint(callback: CallbackQuery):
    uid = callback.from_user.id
    await callback.message.answer(f"{t(uid, 'help_title')}\n\n{t(uid, 'help_body')}")
    await callback.answer()


@router.callback_query(F.data == "menu:tools")
async def tools_hint(callback: CallbackQuery):
    uid = callback.from_user.id
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(uid, "zip"), callback_data="menu:files")],
        [InlineKeyboardButton(text=t(uid, "compress"), callback_data="tools:compress_help")],
        [InlineKeyboardButton(text=t(uid, "main_menu"), callback_data="menu:home")]
    ])
    await callback.message.answer(t(uid, "tools_body"), reply_markup=keyboard)
    await callback.answer()


@router.callback_query(F.data == "tools:compress_help")
async def compress_help(callback: CallbackQuery):
    en = __import__('bot.storage', fromlist=['']).get_user_language(callback.from_user.id) == "en"
    await callback.message.answer(t(callback.from_user.id, "compress_help"))
    await callback.answer()


@router.callback_query(F.data == "menu:channel")
async def channel_help(callback: CallbackQuery):
    await callback.message.answer(t(callback.from_user.id, "channel_help"))
    await callback.answer()


@router.callback_query(F.data == "menu:home")
async def home(callback: CallbackQuery):
    from bot.plugins.core import main_menu
    await callback.message.answer(t(callback.from_user.id, "main_menu"), reply_markup=main_menu(callback.from_user.id))
    await callback.answer()


async def submit_subscription_request(user, bot, reply_target, coupon_code=None):
    try:
        result = create_subscription_request_with_coupon(
            user.id, user.username or "", user.full_name or "", coupon_code
        )
    except ValueError:
        await reply_target.answer(t(user.id, "coupon_already_used"))
        return
    if not result["ok"]:
        key = "coupon_invalid" if result["reason"] == "invalid" else "coupon_unavailable"
        await reply_target.answer(t(user.id, key))
        return

    request_id = result["request_id"]
    username = f"@{user.username}" if user.username else t(user.id, "no_username")
    discount_line = t(user.id, "subscription_discount", percent=result["discount_percent"]) if result["discount_percent"] else ""
    admin_text = t(user.id, "subscription_admin", id=request_id, name=user.full_name,
                   username=username, user_id=user.id)
    if discount_line:
        admin_text += "\n\n" + discount_line
    admin_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(user.id, "reviewed"), callback_data=f"admin:req:{request_id}:reviewed"),
        InlineKeyboardButton(text=t(user.id, "reject"), callback_data=f"admin:req:{request_id}:rejected")
    ]])
    try:
        await bot.send_message(ADMIN_ID, admin_text, reply_markup=admin_keyboard)
        await reply_target.answer(t(user.id, "subscribe_sent"))
    except Exception:
        await reply_target.answer(t(user.id, "subscribe_fail"))


@router.callback_query(F.data == "menu:subscribe")
async def subscribe(callback: CallbackQuery):
    await callback.message.answer(t(callback.from_user.id, "subscribe_coupon_help"))
    await callback.answer()


@router.message(Command("subscribe"))
async def subscribe_command(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    coupon_code = parts[1].strip() if len(parts) > 1 else None
    await submit_subscription_request(message.from_user, message.bot, message, coupon_code)
