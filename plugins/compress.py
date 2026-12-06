import asyncio
import logging
import os
import subprocess
import zipfile
from pathlib import Path

from aiogram import F, Router
from aiogram.types import CallbackQuery

from config import STORAGE_DIR
from storage import get_user_language
from storage import get_owned_file, update_file_metadata

PLUGIN_NAME = "File compression"
router = Router(name="compress")
log = logging.getLogger("filetolink.compress")


def _compress(source: Path, output: Path, filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in {".mp4", ".mov", ".mkv", ".webm"}:
        command = [
            "ffmpeg", "-y", "-i", str(source), "-vf",
            "scale=trunc(min(1280\\,iw)/2)*2:-2", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "28", "-c:a", "aac",
            "-b:a", "128k", "-f", "mp4", str(output),
        ]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return filename
    if suffix in {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}:
        command = [
            "ffmpeg", "-y", "-i", str(source), "-vn",
            "-codec:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", str(output),
        ]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return Path(filename).stem + ".mp3"
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
        from PIL import Image
        with Image.open(source) as image:
            if suffix in {".jpg", ".jpeg"}:
                image.convert("RGB").save(output, "JPEG", quality=78, optimize=True, progressive=True)
            elif suffix == ".png":
                image.save(output, "PNG", optimize=True)
            else:
                image.save(output, "WEBP", quality=80, method=6)
        return filename
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.write(source, arcname=filename)
    return filename + ".zip"


@router.callback_query(F.data.startswith("compress:"))
async def compress_file(callback: CallbackQuery):
    token = callback.data.split(":", 1)[1]
    en = get_user_language(callback.from_user.id) == "en"
    record = get_owned_file(token, callback.from_user.id)
    if not record:
        await callback.answer("This file does not belong to your account or has been deleted." if en else "این فایل متعلق به حساب تو نیست یا حذف شده.", show_alert=True)
        return

    source = STORAGE_DIR / token
    temporary = STORAGE_DIR / f"{token}.compressed"
    status = await callback.message.answer("🗜 Optimizing file... Please wait." if en else "🗜 در حال بهینه‌سازی فایل... لطفاً کمی صبر کن.")
    try:
        new_name = await asyncio.to_thread(_compress, source, temporary, record["filename"])
        old_size = source.stat().st_size
        new_size = temporary.stat().st_size
        if new_size >= old_size:
            temporary.unlink(missing_ok=True)
            await status.edit_text("ℹ️ The file could not be reduced with these settings; the original is unchanged." if en else "ℹ️ این فایل با تنظیمات فعلی کوچک‌تر نشد؛ نسخه اصلی بدون تغییر باقی موند.")
            await callback.answer()
            return
        os.replace(temporary, source)
        update_file_metadata(token, callback.from_user.id, new_name, new_size)
        saved = (old_size - new_size) * 100 / old_size if old_size else 0
        result_lines = [
            "✨ Compression completed successfully!" if en else "✨ فشرده‌سازی با موفقیت انجام شد!",
            "",
            (f"📦 Previous size: {old_size / (1024 * 1024):.2f} MB" if en else f"📦 حجم قبلی: {old_size / (1024 * 1024):.2f} MB"),
            (f"📉 New size: {new_size / (1024 * 1024):.2f} MB" if en else f"📉 حجم جدید: {new_size / (1024 * 1024):.2f} MB"),
            (f"🚀 Size reduction: {saved:.1f}%" if en else f"🚀 کاهش حجم: {saved:.1f}%"),
            (f"📄 File name: {new_name}" if en else f"📄 نام فایل: {new_name}")
        ]
        await status.edit_text("\n".join(result_lines))
    except FileNotFoundError:
        temporary.unlink(missing_ok=True)
        await status.edit_text("⚠️ Compression tools are unavailable or this file type is unsupported." if en else "⚠️ ابزار فشرده‌سازی روی سرور نصب نیست یا فرمت فایل پشتیبانی نمی‌شه.")
    except Exception:
        temporary.unlink(missing_ok=True)
        log.exception("Compression failed for %s", token)
        await status.edit_text("❌ Compression failed; the original file is safe and unchanged." if en else "❌ فشرده‌سازی انجام نشد؛ فایل اصلی سالم و بدون تغییر باقی موند.")
    await callback.answer()
