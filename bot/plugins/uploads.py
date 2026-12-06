import asyncio
import hashlib
import logging
import os
import shutil
import re
import secrets
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ChatAction
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message

from bot.config import MAX_FILE_SIZE_MB, MAX_FILES_PER_USER, TELEGRAM_API_BASE, STORAGE_DIR, get_base_url
from bot.i18n import t
from bot.storage import add_file, count_user_files, get_setting, find_file_by_sha256, set_file_sha256, set_file_metadata
from bot.metadata import extract_metadata
from bot.security import scan_file
from bot.advanced import account_can_upload, ensure_account, is_blocked, log_activity, rate_limit, reward_referral_on_first_upload

PLUGIN_NAME = "Upload handler"
log = logging.getLogger("filetolink.uploads")
router = Router(name="uploads")
_pending = {}
_rename_waiting = {}


def safe_filename(name):
    name = Path(name or "file").name
    name = re.sub(r"[\\/\x00-\x1f]", "_", name).strip(" .")
    return (name or "file")[:180]


def format_size(size):
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"
    return f"{size / 1024:.1f} KB"


def get_media(message):
    if message.document:
        return message.document, message.document.file_name or "document"
    if message.video:
        return message.video, message.video.file_name or "video.mp4"
    if message.audio:
        return message.audio, message.audio.file_name or "audio"
    if message.animation:
        return message.animation, message.animation.file_name or "animation.mp4"
    if message.voice:
        return message.voice, "voice.ogg"
    if message.video_note:
        return message.video_note, "video-note.mp4"
    if message.photo:
        return message.photo[-1], "image.jpg"
    if message.sticker:
        return message.sticker, "sticker.webp"
    return None, None


@router.message(F.document | F.video | F.audio | F.animation | F.photo | F.voice | F.video_note | F.sticker)
async def receive_file(message: Message):
    try:
        media, original_name = get_media(message)
        if not media:
            await message.answer(t(message.from_user.id, "unsupported"))
            return
        filename = safe_filename(original_name)
        if filename in {"image.jpg", "photo.jpg", "document", "video.mp4", "audio"}:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            suffix = secrets.token_hex(2)
            extension = Path(filename).suffix or ".bin"
            prefix = "image" if message.photo else Path(filename).stem
            filename = f"{prefix}_{stamp}_{suffix}{extension}"
        extension = Path(filename).suffix.lower()
        pending_id = secrets.token_urlsafe(8)
        _pending[(message.from_user.id, pending_id)] = (media, filename, media.file_size or 0, getattr(media, "mime_type", None), message.chat.id, message.message_id)
        size_text = format_size(media.file_size) if media.file_size else t(message.from_user.id, "unknown")
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=t(message.from_user.id, "confirm_upload"), callback_data=f"upload:yes:{pending_id}"),
            InlineKeyboardButton(text=t(message.from_user.id, "cancel"), callback_data=f"upload:no:{pending_id}")
        ], [InlineKeyboardButton(text=t(message.from_user.id, "rename"), callback_data=f"upload:rename:{pending_id}")], [InlineKeyboardButton(text=t(message.from_user.id, "direct_channel"), callback_data=f"channel:direct:{pending_id}")]])
        uid = message.from_user.id
        preview = t(uid, "upload_preview", name=filename, size=size_text, mime=getattr(media, "mime_type", None) or extension or t(uid, "unknown"), minutes=int(get_setting("file_ttl_seconds", "3600")) // 60)
        await message.answer(preview, reply_markup=keyboard)
    except Exception:
        log.exception("Incoming media handler failed")
        await message.answer(t(message.from_user.id, "file_process_error"))


@router.callback_query(F.data.startswith("upload:rename:"))
async def ask_rename(callback: CallbackQuery):
    pending_id = callback.data.rsplit(":", 1)[1]
    key = (callback.from_user.id, pending_id)
    if key not in _pending:
        await callback.answer(t(callback.from_user.id, "request_expired"), show_alert=True)
        return
    _rename_waiting[callback.from_user.id] = (pending_id, callback.message.message_id)
    await callback.message.answer(t(callback.from_user.id, "rename_prompt"))
    await callback.answer()


@router.message(F.text)
async def handle_rename_text(message: Message, bot: Bot):
    waiting = _rename_waiting.pop(message.from_user.id, None)
    if not waiting:
        raise SkipHandler
    pending_id, preview_message_id = waiting
    key = (message.from_user.id, pending_id)
    pending = _pending.get(key)
    if not pending:
        await message.answer(t(message.from_user.id, "rename_expired"))
        return
    raw = (message.text or "").strip()
    if not raw or len(raw) > 160 or any(ch in raw for ch in "/\\\\") or raw.startswith("."):
        await message.answer(t(message.from_user.id, "invalid_filename"))
        return
    old_ext = Path(pending[1]).suffix
    new_name = safe_filename(raw)
    if not Path(new_name).suffix:
        new_name += old_ext
    elif Path(new_name).suffix.lower() != old_ext.lower() and old_ext:
        new_name = Path(new_name).stem + old_ext
    _pending[key] = (pending[0], new_name, *pending[2:])
    size_text = format_size(pending[2]) if pending[2] else t(message.from_user.id, "unknown")
    extension = Path(new_name).suffix.lower()
    preview_text = t(message.from_user.id, "upload_preview", name=new_name, size=size_text, mime=pending[3] or extension or t(message.from_user.id, "unknown"), minutes=int(get_setting("file_ttl_seconds", "3600")) // 60)
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t(message.from_user.id, "confirm_upload"), callback_data=f"upload:yes:{pending_id}"),
         InlineKeyboardButton(text=t(message.from_user.id, "cancel"), callback_data=f"upload:no:{pending_id}")],
        [InlineKeyboardButton(text=t(message.from_user.id, "rename"), callback_data=f"upload:rename:{pending_id}")],
        [InlineKeyboardButton(text=t(message.from_user.id, "direct_channel"), callback_data=f"channel:direct:{pending_id}")]
    ])
    await bot.edit_message_text(preview_text, chat_id=message.chat.id, message_id=preview_message_id, reply_markup=keyboard)
    await message.answer(t(message.from_user.id, "rename_done", name=new_name))


@router.callback_query(F.data.startswith("upload:no:"))
async def cancel_upload(callback: CallbackQuery):
    pending_id = callback.data.rsplit(":", 1)[1]
    _pending.pop((callback.from_user.id, pending_id), None)
    await callback.message.edit_text(t(callback.from_user.id, "upload_cancelled"))
    await callback.answer()


@router.callback_query(F.data.startswith("upload:yes:"))
async def confirm_upload(callback: CallbackQuery, bot: Bot):
    pending_id = callback.data.rsplit(":", 1)[1]
    pending = _pending.pop((callback.from_user.id, pending_id), None)
    if not pending:
        await callback.answer(t(callback.from_user.id, "request_expired"), show_alert=True)
        return
    media, filename, expected_size, mime_type = pending[:4]
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    if expected_size and expected_size > max_size_mb * 1024 * 1024:
        await callback.answer(t(callback.from_user.id, "too_large", size=max_size_mb), show_alert=True)
        return
    extension = Path(filename).suffix.lower()
    allowed = get_setting("allowed_extensions", "*")
    if allowed != "*" and extension not in {item for item in allowed.split(",") if item}:
        await callback.answer(t(callback.from_user.id, "format_not_allowed"), show_alert=True)
        return
    if not TELEGRAM_API_BASE and expected_size > 20 * 1024 * 1024:
        await callback.answer(t(callback.from_user.id, "local_api_required"), show_alert=True)
        return
    uid = callback.from_user.id
    if is_blocked(uid):
        await callback.answer(t(callback.from_user.id, "quota_blocked"), show_alert=True)
        return
    if not rate_limit(f"bot-upload:{uid}", 20, 60):
        await callback.answer(t(callback.from_user.id, "quota_rate"), show_alert=True)
        return
    account = ensure_account(uid)
    account_check = account_can_upload(uid, expected_size)
    if not account_check["ok"] and (account_check["usage"]["count"] >= account["file_count_limit"] or expected_size > account["file_size_limit"] or account_check["usage"]["bytes"] + expected_size > account["storage_limit"]):
        await callback.answer(t(callback.from_user.id, "quota_exceeded"), show_alert=True)
        return
    user_limit = int(get_setting("max_files_per_user", str(MAX_FILES_PER_USER)))
    if user_limit and count_user_files(callback.from_user.id) >= user_limit:
        await callback.answer(t(callback.from_user.id, "user_file_limit", count=user_limit), show_alert=True)
        return
    await callback.answer(t(callback.from_user.id, "upload_started"))
    status = await callback.message.edit_text(t(callback.from_user.id, "uploading"))
    token = secrets.token_urlsafe(18)
    destination = STORAGE_DIR / token
    try:
        await bot.send_chat_action(callback.from_user.id, ChatAction.TYPING)
        stop_progress = asyncio.Event()
        async def show_progress():
            previous = ""
            total = expected_size
            while not stop_progress.is_set():
                current = destination.stat().st_size if destination.exists() else 0
                percent = min(100, int(current * 100 / total)) if total else 0
                bar = "▰" * min(10, percent // 10) + "▱" * (10 - min(10, percent // 10))
                text = t(callback.from_user.id, "progress", bar=bar, percent=percent, current=format_size(current), total=(t(callback.from_user.id, "progress_total", total=format_size(total)) if total else ""))
                if text != previous:
                    try:
                        await status.edit_text(text)
                        previous = text
                    except Exception:
                        pass
                await asyncio.sleep(1.2)
        task = asyncio.create_task(show_progress())
        try:
            await bot.download(media, destination=destination)
        finally:
            stop_progress.set()
            await task
        actual_size = destination.stat().st_size
        max_file_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
        if actual_size > max_file_size_mb * 1024 * 1024:
            destination.unlink(missing_ok=True)
            await status.edit_text(t(callback.from_user.id, "actual_too_large", size=max_file_size_mb))
            return
        if not TELEGRAM_API_BASE and actual_size > 20 * 1024 * 1024:
            destination.unlink(missing_ok=True)
            await status.edit_text(t(callback.from_user.id, "cloud_limit"))
            return
        scan_result = await asyncio.to_thread(scan_file, destination)
        if scan_result["status"] != "clean" and scan_result["status"] != "disabled":
            destination.unlink(missing_ok=True)
            await status.edit_text(t(callback.from_user.id, "malware_blocked"))
            return
        account_check = account_can_upload(callback.from_user.id, actual_size)
        if not account_check["ok"]:
            destination.unlink(missing_ok=True)
            await status.edit_text(t(callback.from_user.id, "quota_storage"))
            return
        digest_state = hashlib.sha256()
        with destination.open("rb") as saved:
            for block in iter(lambda: saved.read(1024 * 1024), b""):
                digest_state.update(block)
        digest = digest_state.hexdigest()
        duplicate_token = find_file_by_sha256(digest)
        if duplicate_token and (STORAGE_DIR / duplicate_token).is_file():
            destination.unlink(missing_ok=True)
            try:
                os.link(STORAGE_DIR / duplicate_token, destination)
            except OSError:
                shutil.copy2(STORAGE_DIR / duplicate_token, destination)
        add_file(token, callback.from_user.id, filename, actual_size, mime_type)
        set_file_sha256(token, digest)
        set_file_metadata(token, extract_metadata(destination, filename))
        log_activity(callback.from_user.id, "telegram_upload", f"{filename} ({actual_size} bytes)")
        reward_referral_on_first_upload(callback.from_user.id)
        ttl = int(get_setting("file_ttl_seconds", "3600"))
        base = get_base_url()
        download_url = f"{base}/d/{token}/{quote(filename)}" if base else ""
        uid = callback.from_user.id
        rows = []
        if download_url:
            rows.append([InlineKeyboardButton(text=t(uid, "download_label"), url=download_url)])
        rows.extend([
            [InlineKeyboardButton(text=t(uid, "compress"), callback_data=f"compress:{token}"),
             InlineKeyboardButton(text=t(uid, "zip_add"), callback_data=f"zip:add:{token}")],
            [InlineKeyboardButton(text=t(uid, "save_channel"), callback_data=f"channel:save:{token}")]
        ])
        keyboard = InlineKeyboardMarkup(inline_keyboard=rows)
        result_text = (
            f"{t(uid, 'upload_success')}\n\n"
            f"{t(uid, 'file_name', name=filename)}\n"
            f"{t(uid, 'file_size', size=format_size(actual_size))}\n"
            f"{t(uid, 'expiry', minutes=ttl // 60)}"
        )
        if download_url:
            result_text += f"\n\n{t(uid, 'download_text', url=download_url)}"
        await status.edit_text(result_text, reply_markup=keyboard, disable_web_page_preview=True)
    except Exception:
        log.exception("Could not save incoming file")
        destination.unlink(missing_ok=True)
        await status.edit_text(t(callback.from_user.id, "save_failed"))


@router.message()
async def unsupported(message: Message):
    await message.answer(t(message.from_user.id, "unsupported"))
