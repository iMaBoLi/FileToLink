import re

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from urllib.parse import quote

from config import get_base_url
from i18n import t

from storage import (
    delete_file, get_owned_file, list_user_files, rename_file, user_stats,
)

PLUGIN_NAME = "File manager"
router = Router(name="files")


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"
    return f"{size / 1024:.1f} KB"


def valid_token(token: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token))


def files_keyboard(rows):
    buttons = []
    base = get_base_url()
    uid = rows[0]["owner_id"] if rows else 0
    for item in rows:
        if base:
            url = f"{base}/d/{item['token']}/{quote(item['filename'])}"
            buttons.append([InlineKeyboardButton(text=t(uid, "download_label"), url=url)])
        buttons.append([
            InlineKeyboardButton(text=f"➕ ZIP: {item['filename'][:24]}", callback_data=f"zip:add:{item['token']}"),
            InlineKeyboardButton(text=t(uid, "delete"), callback_data=f"file:delete:{item['token']}")
        ])
    if rows:
        buttons.append([InlineKeyboardButton(text=t(uid, "zip"), callback_data="zip:make"),
                        InlineKeyboardButton(text=t(uid, "clear"), callback_data="zip:clear")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("myfiles"))
async def my_files(message: Message):
    rows = list_user_files(message.from_user.id, 10)
    if not rows:
        await message.answer(t(message.from_user.id, "no_files"))
        return
    lines = [t(message.from_user.id, "recent_files"), ""]
    base = get_base_url()
    for item in rows:
        lines.append(f"• {item['filename']} ({format_size(item['size'])})")
        if base:
            lines.append(f"{base}/d/{item['token']}/{quote(item['filename'])}")
    await message.answer("\n".join(lines), reply_markup=files_keyboard(rows), disable_web_page_preview=True)


@router.message(Command("stats"))
async def stats(message: Message):
    data = user_stats(message.from_user.id)
    await message.answer(
        t(message.from_user.id, "files_stats", count=data['count'], size=format_size(data['bytes']) if data['bytes'] else "0 KB", downloads=data['downloads'])
        f"تعداد فایل‌ها: {data['count']}\n"
        f"حجم کل: {format_size(data['bytes']) if data['bytes'] else '0 KB'}\n"
        f"تعداد دانلودها: {data['downloads']}"
    )


@router.callback_query(F.data.startswith("file:info:"))
async def file_info_callback(callback):
    token = callback.data.rsplit(":", 1)[1]
    item = get_owned_file(token, callback.from_user.id)
    if not item:
        await callback.answer(t(callback.from_user.id, "file_not_found"), show_alert=True)
        return
    await callback.message.answer(
        f"📄 {item['filename']}\nحجم: {format_size(item['size'])}\n"
        f"نوع: {item.get('mime_type') or 'نامشخص'}\nدانلودها: {item['downloads']}\n"
        f"شناسه: {item['token']}\nثبت: {item['created_at']}"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("file:delete:"))
async def confirm_delete_file(callback):
    token = callback.data.rsplit(":", 1)[1]
    item = get_owned_file(token, callback.from_user.id)
    if not item:
        await callback.answer("فایل پیدا نشد.", show_alert=True)
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(callback.from_user.id, "delete_confirm"), callback_data=f"file:delete_yes:{token}"),
        InlineKeyboardButton(text=t(callback.from_user.id, "delete_cancel"), callback_data="file:delete_no")
    ]])
    await callback.message.answer(f"⚠️ فایل «{item['filename']}» حذف شود؟ لینک دانلود هم غیرفعال می‌شود.", reply_markup=keyboard)
    await callback.answer()

@router.callback_query(F.data.startswith("file:delete_yes:"))
async def delete_file_button(callback):
    token = callback.data.rsplit(":", 1)[1]
    if delete_file(token, callback.from_user.id):
        await callback.message.edit_text(t(callback.from_user.id, "delete_done"))
    else:
        await callback.message.edit_text(t(callback.from_user.id, "delete_already"))
    await callback.answer()

@router.callback_query(F.data == "file:delete_no")
async def cancel_delete_file(callback):
    await callback.message.edit_text(t(callback.from_user.id, "delete_cancelled"))
    await callback.answer()

@router.message(Command("delete"))
async def remove_file(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not valid_token(parts[1].strip()):
        await message.answer(t(message.from_user.id, "delete_usage"))
        return
    if delete_file(parts[1].strip(), message.from_user.id):
        await message.answer(t(message.from_user.id, "delete_success"))
    else:
        await message.answer(t(message.from_user.id, "delete_missing"))


@router.message(Command("fileinfo"))
async def file_info(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not valid_token(parts[1].strip()):
        await message.answer(t(message.from_user.id, "fileinfo_usage"))
        return
    item = get_owned_file(parts[1].strip(), message.from_user.id)
    if not item:
        await message.answer("فایلی با این شناسه در حساب تو پیدا نشد.")
        return
    await message.answer(
        f"جزئیات فایل 📄\n\nنام: {item['filename']}\nحجم: {format_size(item['size'])}\n"
        f"نوع: {item.get('mime_type') or 'نامشخص'}\nدانلودها: {item['downloads']}\n"
        f"زمان ثبت: {item['created_at']}\nشناسه: {item['token']}"
    )


@router.message(Command("rename"))
async def rename(message: Message):
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or not valid_token(parts[1].strip()):
        await message.answer(t(message.from_user.id, "rename_usage"))
        return
    new_name = parts[2].strip()
    if not new_name or len(new_name) > 180 or any(ch in new_name for ch in "/\\"):
        await message.answer(t(message.from_user.id, "rename_invalid"))
        return
    if not rename_file(parts[1].strip(), message.from_user.id, new_name):
        await message.answer("فایلی با این شناسه در حساب تو پیدا نشد.")
        return
    await message.answer(t(message.from_user.id, "rename_success"))
