import re
import json
from urllib.parse import quote

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.config import get_base_url
from bot.i18n import t
from bot.storage import delete_file, get_owned_file, list_user_files, rename_file, user_stats
from bot.advanced import set_file_options, log_activity, report_file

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
            InlineKeyboardButton(text=t(uid, "zip_named", name=item["filename"][:24]), callback_data=f"zip:add:{item['token']}"),
            InlineKeyboardButton(text=t(uid, "delete"), callback_data=f"file:delete:{item['token']}")
        ])
    if rows:
        buttons.append([InlineKeyboardButton(text=t(uid, "zip"), callback_data="zip:make"),
                        InlineKeyboardButton(text=t(uid, "clear"), callback_data="zip:clear")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("myfiles"))
async def my_files(message: Message):
    uid = message.from_user.id
    rows = list_user_files(uid, 10)
    if not rows:
        await message.answer(t(uid, "no_files"))
        return
    lines = [t(uid, "recent_files"), ""]
    base = get_base_url()
    for item in rows:
        lines.append(f"• {item['filename']} ({format_size(item['size'])})")
        if base:
            lines.append(f"{base}/d/{item['token']}/{quote(item['filename'])}")
    await message.answer("\n".join(lines), reply_markup=files_keyboard(rows), disable_web_page_preview=True)


@router.message(Command("stats"))
async def stats(message: Message):
    uid = message.from_user.id
    data = user_stats(uid)
    await message.answer(t(uid, "files_stats", count=data["count"], size=format_size(data["bytes"]) if data["bytes"] else "0 KB", downloads=data["downloads"]))


@router.callback_query(F.data.startswith("file:info:"))
async def file_info_callback(callback):
    token = callback.data.rsplit(":", 1)[1]
    item = get_owned_file(token, callback.from_user.id)
    if not item:
        await callback.answer(t(callback.from_user.id, "file_not_found"), show_alert=True)
        return
    await callback.message.answer(t(callback.from_user.id, "file_info", name=item["filename"], size=format_size(item["size"]), mime=item.get("mime_type") or t(callback.from_user.id, "unknown"), downloads=item["downloads"], token=item["token"], created=item["created_at"]))
    await callback.answer()


@router.callback_query(F.data.startswith("file:delete:"))
async def confirm_delete_file(callback):
    token = callback.data.rsplit(":", 1)[1]
    item = get_owned_file(token, callback.from_user.id)
    if not item:
        await callback.answer(t(callback.from_user.id, "file_not_found"), show_alert=True)
        return
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(callback.from_user.id, "delete_confirm"), callback_data=f"file:delete_yes:{token}"),
        InlineKeyboardButton(text=t(callback.from_user.id, "delete_cancel"), callback_data="file:delete_no")
    ]])
    await callback.message.answer(t(callback.from_user.id, "delete_ask", name=item["filename"]), reply_markup=keyboard)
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
    uid = message.from_user.id
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not valid_token(parts[1].strip()):
        await message.answer(t(uid, "fileinfo_usage"))
        return
    item = get_owned_file(parts[1].strip(), uid)
    if not item:
        await message.answer(t(uid, "delete_missing"))
        return
    details = t(uid, "file_details", name=item["filename"], size=format_size(item["size"]), mime=item.get("mime_type") or t(uid, "unknown"), downloads=item["downloads"], created=item["created_at"], token=item["token"])
    try:
        metadata = json.loads(item.get("metadata_json") or "{}")
    except (TypeError, ValueError):
        metadata = {}
    parts = []
    if metadata.get("width") and metadata.get("height"):
        parts.append("{}x{}".format(metadata["width"], metadata["height"]))
    if metadata.get("duration_seconds"):
        parts.append("{} s".format(metadata["duration_seconds"]))
    if metadata.get("format"):
        parts.append(str(metadata["format"]))
    if metadata.get("entries") is not None:
        parts.append(t(uid, "metadata_entries", count=metadata["entries"]))
    if parts:
        details += "\n" + t(uid, "metadata_details", details=" · ".join(parts))
    await message.answer(details)


@router.message(Command("rename"))
async def rename(message: Message):
    uid = message.from_user.id
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or not valid_token(parts[1].strip()):
        await message.answer(t(uid, "rename_usage"))
        return
    new_name = parts[2].strip()
    if not new_name or len(new_name) > 180 or any(ch in new_name for ch in "/\\"):
        await message.answer(t(uid, "rename_invalid"))
        return
    if not rename_file(parts[1].strip(), uid, new_name):
        await message.answer(t(uid, "rename_missing"))
        return
    await message.answer(t(uid, "rename_success"))



@router.message(Command("fileoptions"))
async def file_options(message: Message):
    uid = message.from_user.id
    parts = (message.text or "").split(maxsplit=4)
    if len(parts) < 4 or not valid_token(parts[1]) or not parts[2].isdigit() or not parts[3].isdigit():
        await message.answer(t(uid, "fileoptions_usage"))
        return
    token = parts[1]
    if not get_owned_file(token, uid):
        await message.answer(t(uid, "delete_missing"))
        return
    from datetime import datetime, timedelta, timezone
    seconds = int(parts[2])
    if seconds < 0 or seconds > 31536000:
        await message.answer(t(uid, "fileoptions_time"))
        return
    expiry = None if seconds == 0 else (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()
    maximum = int(parts[3])
    if maximum < 0:
        await message.answer(t(uid, "fileoptions_downloads"))
        return
    password = parts[4] if len(parts) == 5 and parts[4] != "-" else None
    try:
        set_file_options(token, uid, expiry, password, maximum)
    except ValueError:
        await message.answer(t(uid, "password_policy"))
        return
    log_activity(uid, "file_options_updated", token)
    await message.answer(t(uid, "fileoptions_saved"))



@router.message(Command("report"))
async def report_link(message: Message):
    uid = message.from_user.id
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) != 3 or not valid_token(parts[1]):
        await message.answer(t(uid, "report_usage"))
        return
    reason = parts[2].strip()
    if not reason or len(reason) > 500:
        await message.answer(t(uid, "report_usage"))
        return
    report_file(parts[1], uid, reason)
    await message.answer(t(uid, "report_saved"))
