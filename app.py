import asyncio
import logging
import os
import re
import secrets
from pathlib import Path
from urllib.parse import quote

from aiogram import Bot, Dispatcher, F
from aiogram.enums import ChatAction
from aiogram.filters import CommandStart
from aiogram.types import Message
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
import uvicorn

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
BASE_URL = os.getenv("BASE_URL", "").rstrip("/")\nif not BASE_URL:\n    railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()\n    if railway_domain:\n        BASE_URL = f"https://{railway_domain}"
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", "./storage"))
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "20"))
MAX_FILE_SIZE = MAX_FILE_SIZE_MB * 1024 * 1024

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN is required")
if not BASE_URL:
    raise RuntimeError("BASE_URL is required (public HTTPS URL recommended)")

STORAGE_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("filetolink")

bot = Bot(BOT_TOKEN)
dp = Dispatcher()
web = FastAPI(title="FileToLink", docs_url=None, redoc_url=None)


def safe_filename(name: str) -> str:
    name = Path(name or "file").name
    name = re.sub(r"[\\\\/\x00-\x1f]", "_", name).strip(" .")
    return (name or "file")[:180]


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


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "سلام! فایل، عکس یا ویدئوت رو همین‌جا بفرست.\n"
        "لینک دانلود مستقیمش رو برات می‌سازم.\n\n"
        f"حداکثر حجم در این نسخه: {MAX_FILE_SIZE_MB} مگابایت"
    )


@dp.message(F.document | F.video | F.audio | F.animation | F.photo | F.voice | F.video_note | F.sticker)
async def receive_file(message: Message):
    media, original_name = get_media(message)
    if not media:
        await message.answer("این نوع فایل پشتیبانی نمی‌شه.")
        return
    if media.file_size and media.file_size > MAX_FILE_SIZE:
        await message.answer(f"حجم فایل بیشتر از محدودیت {MAX_FILE_SIZE_MB} مگابایتیه.")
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
            await status.edit_text(f"حجم فایل بیشتر از محدودیت {MAX_FILE_SIZE_MB} مگابایتیه.")
            return

        (STORAGE_DIR / f"{token}.name").write_text(filename, encoding="utf-8")
        url = f"{BASE_URL}/d/{token}/{quote(filename)}"
        await status.edit_text(
            "✅ فایل با موفقیت آماده شد!\n\n"
            f"📄 نام: {filename}\n"
            f"📦 حجم: {actual_size / (1024 * 1024):.2f} MB\n\n"
            f"🔗 لینک دانلود مستقیم:\n{url}"
        )
    except Exception:
        log.exception("Could not save incoming file")
        destination.unlink(missing_ok=True)
        await status.edit_text("❌ ذخیره فایل ناموفق بود. لطفاً دوباره تلاش کن.")


@dp.message()
async def unsupported(message: Message):
    await message.answer("لطفاً یک فایل، عکس یا ویدئو برام ارسال کن.")


@web.get("/")
async def home():
    return {"name": "FileToLink", "status": "ok"}


@web.get("/d/{token}/{requested_name:path}")
async def download_file(token: str, requested_name: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token):
        raise HTTPException(status_code=404, detail="File not found")
    path = STORAGE_DIR / token
    name_path = STORAGE_DIR / f"{token}.name"
    if not path.is_file() or not name_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    filename = safe_filename(name_path.read_text(encoding="utf-8"))
    return FileResponse(
        path,
        filename=filename,
        media_type="application/octet-stream",
        headers={"Cache-Control": "private, no-store"},
    )


async def main():
    config = uvicorn.Config(web, host=HOST, port=PORT, log_level="info")
    server = uvicorn.Server(config)
    try:
        await asyncio.gather(server.serve(), dp.start_polling(bot))
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
