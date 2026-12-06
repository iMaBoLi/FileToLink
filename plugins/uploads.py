import asyncio
import logging
import re
import secrets
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.enums import ChatAction
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import MAX_FILE_SIZE_MB, MAX_FILES_PER_USER, TELEGRAM_API_BASE, STORAGE_DIR, get_base_url
from i18n import t
from storage import add_file, count_user_files, get_setting, get_user_language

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
        size_text = format_size(media.file_size) if media.file_size else "نامشخص"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text=t(message.from_user.id, "confirm_upload"), callback_data=f"upload:yes:{pending_id}"),
            InlineKeyboardButton(text=t(message.from_user.id, "cancel"), callback_data=f"upload:no:{pending_id}")
        ], [InlineKeyboardButton(text=t(message.from_user.id, "rename"), callback_data=f"upload:rename:{pending_id}")], [InlineKeyboardButton(text=t(message.from_user.id, "direct_channel"), callback_data=f"channel:direct:{pending_id}")]])
        uid = message.from_user.id
        en = __import__("storage").get_user_language(uid) == "en"
        preview = (
            f"📋 Upload preview\n\n📄 Name: {filename}\n📦 Size: {size_text}\n"
            f"🧩 Type: {getattr(media, 'mime_type', None) or extension or 'Unknown'}\n"
            f"⏳ Server retention: {int(get_setting('file_ttl_seconds', '3600')) // 60} minutes\n\n"
            "The file has not been saved yet. Confirm to continue."
        ) if en else (
            f"📋 مشخصات فایل برای آپلود\n\n📄 نام: {filename}\n📦 حجم: {size_text}\n"
            f"🧩 نوع: {getattr(media, 'mime_type', None) or extension or 'نامشخص'}\n"
            f"⏳ مدت نگهداری در حالت آپلود سرور: {int(get_setting('file_ttl_seconds', '3600')) // 60} دقیقه\n\n"
            "فایل هنوز روی سرور ذخیره نشده است. برای ادامه تأیید کن."
        )
        await message.answer(preview, reply_markup=keyboard)
    except Exception:
        log.exception("Incoming media handler failed")
        await message.answer("❌ File processing failed. Please try again." if get_user_language(message.from_user.id) == "en" else "❌ پردازش فایل با خطا مواجه شد. لطفاً دوباره امتحان کن.")


@router.callback_query(F.data.startswith("upload:rename:"))
async def ask_rename(callback: CallbackQuery):
    pending_id = callback.data.rsplit(":", 1)[1]
    key = (callback.from_user.id, pending_id)
    if key not in _pending:
        await callback.answer("This request has expired." if get_user_language(callback.from_user.id) == "en" else "درخواست منقضی شده است.", show_alert=True)
        return
    _rename_waiting[callback.from_user.id] = (pending_id, callback.message.message_id)
    await callback.message.answer("✏️ Send the new file name. The extension will be preserved automatically." if get_user_language(callback.from_user.id) == "en" else "✏️ نام جدید فایل را بفرست. پسوند فایل به‌صورت خودکار حفظ می‌شود.")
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
        await message.answer("This rename request expired. Please send the file again." if get_user_language(message.from_user.id) == "en" else "درخواست تغییر نام منقضی شده؛ فایل را دوباره ارسال کن.")
        return
    raw = (message.text or "").strip()
    if not raw or len(raw) > 160 or any(ch in raw for ch in "/\\\\") or raw.startswith("."):
        await message.answer("Invalid name. Use up to 160 characters and do not include / or backslash." if get_user_language(message.from_user.id) == "en" else "نام معتبر نیست؛ حداکثر ۱۶۰ نویسه و بدون / یا \\\\ بفرست.")
        return
    old_ext = Path(pending[1]).suffix
    new_name = safe_filename(raw)
    if not Path(new_name).suffix:
        new_name += old_ext
    elif Path(new_name).suffix.lower() != old_ext.lower() and old_ext:
        new_name = Path(new_name).stem + old_ext
    _pending[key] = (pending[0], new_name, *pending[2:])
    size_text = format_size(pending[2]) if pending[2] else "نامشخص"
    extension = Path(new_name).suffix.lower()
    preview_text = (
        "📋 مشخصات فایل برای آپلود\n\n"
        f"📄 نام: {new_name}\n"
        f"📦 حجم: {size_text}\n"
        f"🧩 نوع: {pending[3] or extension or 'نامشخص'}\n"
        f"⏳ مدت نگهداری در حالت آپلود سرور: {int(get_setting('file_ttl_seconds', '3600')) // 60} دقیقه\n\n"
        "فایل هنوز روی سرور ذخیره نشده است. برای ادامه تأیید کن."
    )
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ تأیید و آپلود روی سرور", callback_data=f"upload:yes:{pending_id}"),
         InlineKeyboardButton(text="❌ لغو", callback_data=f"upload:no:{pending_id}")],
        [InlineKeyboardButton(text="✏️ تغییر نام فایل", callback_data=f"upload:rename:{pending_id}")],
        [InlineKeyboardButton(text="📣 فقط ذخیره در کانال (بدون سرور)", callback_data=f"channel:direct:{pending_id}")]
    ])
    await bot.edit_message_text(preview_text, chat_id=message.chat.id, message_id=preview_message_id, reply_markup=keyboard)
    await message.answer(f"✅ نام فایل تغییر کرد: {new_name}")


@router.callback_query(F.data.startswith("upload:no:"))
async def cancel_upload(callback: CallbackQuery):
    pending_id = callback.data.rsplit(":", 1)[1]
    _pending.pop((callback.from_user.id, pending_id), None)
    await callback.message.edit_text("❌ Upload cancelled; no file was saved." if get_user_language(callback.from_user.id) == "en" else "❌ آپلود لغو شد؛ فایلی روی سرور ذخیره نشد.")
    await callback.answer()


@router.callback_query(F.data.startswith("upload:yes:"))
async def confirm_upload(callback: CallbackQuery, bot: Bot):
    pending_id = callback.data.rsplit(":", 1)[1]
    pending = _pending.pop((callback.from_user.id, pending_id), None)
    if not pending:
        await callback.answer("This request expired. Please send the file again." if get_user_language(callback.from_user.id) == "en" else "درخواست منقضی شده؛ فایل را دوباره بفرست.", show_alert=True)
        return
    media, filename, expected_size, mime_type = pending[:4]
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    if expected_size and expected_size > max_size_mb * 1024 * 1024:
        await callback.answer(f"حجم فایل از سقف {max_size_mb} مگابایت بیشتر است.", show_alert=True)
        return
    extension = Path(filename).suffix.lower()
    allowed = get_setting("allowed_extensions", "*")
    if allowed != "*" and extension not in {item for item in allowed.split(",") if item}:
        await callback.answer("This file format is not allowed." if get_user_language(callback.from_user.id) == "en" else "فرمت این فایل مجاز نیست.", show_alert=True)
        return
    if not TELEGRAM_API_BASE and expected_size > 20 * 1024 * 1024:
        await callback.answer("Local Bot API is required to upload files larger than 20 MB." if get_user_language(callback.from_user.id) == "en" else "برای آپلود سروری فایل بالای ۲۰ مگابایت، Local Bot API لازم است.", show_alert=True)
        return
    user_limit = int(get_setting("max_files_per_user", str(MAX_FILES_PER_USER)))
    if user_limit and count_user_files(callback.from_user.id) >= user_limit:
        await callback.answer(f"به سقف {user_limit} فایل رسیده‌ای.", show_alert=True)
        return
    await callback.answer("Upload started." if get_user_language(callback.from_user.id) == "en" else "آپلود شروع شد.")
    status = await callback.message.edit_text("⏳ Downloading and saving the file to the server..." if get_user_language(callback.from_user.id) == "en" else "⏳ در حال دریافت فایل و ذخیره روی سرور...")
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
                text = f"🚀 دریافت فایل...\n{bar} {percent}%\n📥 {format_size(current)}" + (f" از {format_size(total)}" if total else "")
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
            await status.edit_text(f"⛔ حجم واقعی فایل از سقف {max_file_size_mb} مگابایت بیشتر است.")
            return
        if not TELEGRAM_API_BASE and actual_size > 20 * 1024 * 1024:
            destination.unlink(missing_ok=True)
            await status.edit_text("⚠️ Telegram cloud Bot API cannot download files larger than 20 MB." if get_user_language(callback.from_user.id) == "en" else "⚠️ محدودیت ۲۰ مگابایت Bot API ابری اجازه دریافت این فایل را نمی‌دهد.")
            return
        add_file(token, callback.from_user.id, filename, actual_size, mime_type)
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
        await status.edit_text("❌ Could not save the file. Please try again." if get_user_language(callback.from_user.id) == "en" else "❌ ذخیره فایل ناموفق بود. لطفاً دوباره تلاش کن.")


@router.message()
async def unsupported(message: Message):
    await message.answer(t(message.from_user.id, "unsupported"))
