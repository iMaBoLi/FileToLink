import logging
import re
import secrets
from pathlib import Path
from urllib.parse import quote

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from config import MAX_FILE_SIZE, MAX_FILE_SIZE_MB, MAX_FILES_PER_USER, STORAGE_DIR, get_base_url
from storage import add_file, count_user_files, delete_file, list_user_files, user_stats

log = logging.getLogger("filetolink.bot")
router = Router()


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


@router.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "سلام! به FileToLink خوش اومدی. 👋\n\n"
        "هر فایل، عکس، ویدئو یا صوتی بفرستی، برات لینک دانلود مستقیم می‌سازم.\n\n"
        f"حداکثر حجم هر فایل: {MAX_FILE_SIZE_MB} مگابایت\n\n"
        "دستورها:\n"
        "/myfiles - فهرست فایل‌های من\n"
        "/stats - آمار فایل‌های من\n"
        "/delete TOKEN - حذف فایل با شناسه\n"
        "/help - راهنما"
    )


@router.message(Command("help"))
async def help_command(message: Message):
    await message.answer(
        "راهنمای FileToLink\n\n"
        "۱) فایل را به صورت معمولی یا رسانه ارسال کن.\n"
        "۲) پس از آپلود، لینک مستقیم دریافت می‌کنی.\n"
        "۳) با /myfiles فایل‌های اخیرت را ببین.\n"
        "۴) برای حذف فایل از /delete و شناسه کامل آن استفاده کن.\n\n"
        "نکته: هرکس لینک را داشته باشد می‌تواند فایل را دانلود کند."
    )


@router.message(Command("myfiles"))
async def my_files(message: Message):
    rows = list_user_files(message.from_user.id, 10)
    if not rows:
        await message.answer("هنوز فایلی آپلود نکردی.")
        return
    base_url = get_base_url()
    lines = ["آخرین فایل‌های تو:"]
    for item in rows:
        lines.append(f"• {item['filename']} ({format_size(item['size'])})")
        if base_url:
            lines.append(f"{base_url}/d/{item['token']}/{quote(item['filename'])}")
        lines.append(f"شناسه حذف: {item['token']}")
    await message.answer("\n".join(lines))


@router.message(Command("stats"))
async def stats(message: Message):
    data = user_stats(message.from_user.id)
    await message.answer(
        "آمار حساب تو 📊\n\n"
        f"تعداد فایل‌ها: {data['count']}\n"
        f"حجم کل ذخیره‌شده: {format_size(data['bytes']) if data['bytes'] else '0 KB'}\n"
        f"تعداد دانلودها: {data['downloads']}"
    )


@router.message(Command("delete"))
async def remove_file(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("فرمت دستور:\n/delete TOKEN\nشناسه کامل را از /myfiles بردار.")
        return
    token = parts[1].strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token):
        await message.answer("شناسه فایل معتبر نیست.")
        return
    if delete_file(token, message.from_user.id):
        await message.answer("فایل با موفقیت حذف شد. لینک آن دیگر کار نمی‌کند.")
    else:
        await message.answer("فایلی با این شناسه در حساب تو پیدا نشد.")


@router.message(F.document | F.video | F.audio | F.animation | F.photo | F.voice | F.video_note | F.sticker)
async def receive_file(message: Message, bot: Bot):
    media, original_name = get_media(message)
    if not media:
        await message.answer("این نوع فایل پشتیبانی نمی‌شود.")
        return
    if media.file_size and media.file_size > MAX_FILE_SIZE:
        await message.answer(f"حجم فایل بیشتر از محدودیت {MAX_FILE_SIZE_MB} مگابایتی است.")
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
        await bot.download(media, destination=destination)
        actual_size = destination.stat().st_size
        if actual_size > MAX_FILE_SIZE:
            destination.unlink(missing_ok=True)
            await status.edit_text(f"حجم فایل بیشتر از محدودیت {MAX_FILE_SIZE_MB} مگابایتی است.")
            return

        add_file(token, message.from_user.id, filename, actual_size, getattr(media, "mime_type", None))
        base_url = get_base_url()
        if not base_url:
            await status.edit_text(
                "✅ فایل ذخیره شد، اما دامنه عمومی هنوز تنظیم نشده است.\n"
                "در Railway از Settings → Networking گزینه Generate Domain را بزن و سرویس را Deploy کن.\n"
                f"شناسه فایل: {token}"
            )
            return

        url = f"{base_url}/d/{token}/{quote(filename)}"
        await status.edit_text(
            "✅ فایل آماده دانلود است!\n\n"
            f"📄 نام: {filename}\n"
            f"📦 حجم: {format_size(actual_size)}\n\n"
            f"🔗 لینک مستقیم:\n{url}\n\n"
            f"شناسه فایل: {token}"
        )
    except Exception:
        log.exception("Could not save incoming file")
        destination.unlink(missing_ok=True)
        await status.edit_text("❌ ذخیره فایل ناموفق بود. لطفاً دوباره تلاش کن.")


@router.message()
async def unsupported(message: Message):
    await message.answer("لطفاً یک فایل، عکس یا ویدئو ارسال کن. برای راهنما /help را بزن.")
