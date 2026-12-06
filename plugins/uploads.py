import asyncio
import logging
import re
import secrets
from pathlib import Path
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import (
    MAX_FILE_SIZE,
    MAX_FILE_SIZE_MB,
    MAX_FILES_PER_USER,
    TELEGRAM_API_BASE,
    STORAGE_DIR,
    get_base_url,
)
from storage import add_file, count_user_files, get_setting

PLUGIN_NAME = "Upload handler"
log = logging.getLogger("filetolink.uploads")
router = Router(name="uploads")


def safe_filename(name: str) -> str:
    name = Path(name or "file").name
    name = re.sub(r"[\\/\x00-\x1f]", "_", name).strip(" .")
    return (name or "file")[:180]


def format_size(size: int) -> str:
    if size >= 1024 ** 3:
        return f"{size / (1024 ** 3):.2f} GB"
    if size >= 1024 ** 2:
        return f"{size / (1024 ** 2):.2f} MB"
    return f"{size / 1024:.1f} KB"


def get_media(message: Message):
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
        return message.photo[-1], "photo.jpg"
    if message.sticker:
        return message.sticker, "sticker.webp"
    return None, None


@router.message(F.document | F.video | F.audio | F.animation | F.photo | F.voice | F.video_note | F.sticker)
async def receive_file(message: Message, bot: Bot):
    media, original_name = get_media(message)
    if not media:
        await message.answer("این نوع فایل پشتیبانی نمی‌شود.")
        return
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    max_size = max_size_mb * 1024 * 1024
    allowed = get_setting("allowed_extensions", "*")
    extension = Path(original_name).suffix.lower()
    if allowed != "*" and extension not in {item for item in allowed.split(",") if item}:
        await message.answer(f"⛔ فرمت {extension or 'بدون پسوند'} در حال حاضر مجاز نیست.")
        return
    if media.file_size and media.file_size > max_size:
        await message.answer(f"⛔ حجم فایل از سقف {max_size_mb} مگابایت بیشتره.")
        return
    if not TELEGRAM_API_BASE and media.file_size and media.file_size > 20 * 1024 * 1024:
        await message.answer(
            "⚠️ این فایل از محدودیت ۲۰ مگابایت Bot API ابری تلگرام بزرگ‌تره. "
            "برای دریافتش باید Local Bot API Server راه‌اندازی و به ربات متصل بشه."
        )
        return
    if MAX_FILES_PER_USER and count_user_files(message.from_user.id) >= MAX_FILES_PER_USER:
        await message.answer(f"به سقف {MAX_FILES_PER_USER} فایل برای هر کاربر رسیده‌ای.")
        return

    status = await message.answer("⏳ فایل دریافت شد؛ در حال ذخیره‌سازی...")
    token = secrets.token_urlsafe(18)
    filename = safe_filename(original_name)
    destination = STORAGE_DIR / token

    try:
        await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
        stop_progress = asyncio.Event()

        async def show_progress():
            previous = ""
            total = media.file_size or 0
            while not stop_progress.is_set():
                current = destination.stat().st_size if destination.exists() else 0
                percent = min(100, int(current * 100 / total)) if total else 0
                filled = min(10, percent // 10)
                bar = "▰" * filled + "▱" * (10 - filled)
                text = (
                    "🚀 در حال دریافت فایل...\n"
                    f"{bar} {percent}%\n"
                    f"📥 {format_size(current)}"
                    + (f" از {format_size(total)}" if total else "")
                )
                if text != previous:
                    try:
                        await status.edit_text(text)
                        previous = text
                    except Exception:
                        pass
                await asyncio.sleep(1.2)

        progress_task = asyncio.create_task(show_progress())
        try:
            await bot.download(media, destination=destination)
        finally:
            stop_progress.set()
            await progress_task
        actual_size = destination.stat().st_size
        if not TELEGRAM_API_BASE and actual_size > 20 * 1024 * 1024:
            destination.unlink(missing_ok=True)
            await status.edit_text(
                "⚠️ فایل از سقف ۲۰ مگابایت Bot API ابری تلگرام بزرگ‌تره. "
                "برای دریافت واقعی فایل‌های تا ۲۰۰ مگابایت باید Local Bot API Server روی سرور راه‌اندازی بشه."
            )
            return

        if actual_size > max_size:
            destination.unlink(missing_ok=True)
            await status.edit_text(f"⛔ حجم فایل از سقف {max_size_mb} مگابایت بیشتره.")
            return

        add_file(token, message.from_user.id, filename, actual_size, getattr(media, "mime_type", None))
        base_url = get_base_url()
        if not base_url:
            await status.edit_text(
                "✅ فایل ذخیره شد، اما دامنه عمومی تنظیم نشده است.\n"
                "در Railway از Settings → Networking گزینه Generate Domain را بزن.\n"
                f"شناسه فایل: {token}"
            )
            return

        url = f"{base_url}/d/{token}/{quote(filename)}"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🗜 فشرده‌سازی فایل", callback_data=f"compress:{token}"),
            InlineKeyboardButton(text="➕ افزودن به ZIP", callback_data=f"zip:add:{token}")
        ]])
        await status.edit_text(
            "✅ فایل آماده دانلود است!\n\n"
            f"📄 نام: {filename}\n"
            f"📦 حجم: {format_size(actual_size)}\n\n"
            f"🔗 لینک مستقیم:\n{url}\n\n"
            f"شناسه فایل: {token}",
            reply_markup=keyboard
        )
    except Exception:
        log.exception("Could not save incoming file")
        destination.unlink(missing_ok=True)
        await status.edit_text("❌ ذخیره فایل ناموفق بود. لطفاً دوباره تلاش کن.")


@router.message()
async def unsupported(message: Message):
    await message.answer("لطفاً یک فایل، عکس یا ویدئو ارسال کن. برای راهنما /help را بزن.")
