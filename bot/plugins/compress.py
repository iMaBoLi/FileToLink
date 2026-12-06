import asyncio
import hashlib
import logging
import os
import subprocess
import zipfile
from pathlib import Path

from aiogram import F, Router
from aiogram.types import CallbackQuery

from bot.config import STORAGE_DIR
from bot.storage import get_owned_file, update_file_metadata, set_file_sha256, file_path
from bot.i18n import t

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
    record = get_owned_file(token, callback.from_user.id)
    if not record:
        await callback.answer(t(callback.from_user.id, "compress_not_owned"), show_alert=True)
        return

    source = file_path(token, record["filename"])
    temporary = source.with_name(token + ".compressed")
    status = await callback.message.answer(t(callback.from_user.id, "compressing"))
    try:
        new_name = await asyncio.to_thread(_compress, source, temporary, record["filename"])
        old_size = source.stat().st_size
        new_size = temporary.stat().st_size
        if new_size >= old_size:
            temporary.unlink(missing_ok=True)
            await status.edit_text(t(callback.from_user.id, "not_smaller"))
            await callback.answer()
            return
        new_path = file_path(token, new_name, create=True)
        if new_path != source:
            source.unlink(missing_ok=True)
        os.replace(temporary, new_path)
        source = new_path
        update_file_metadata(token, callback.from_user.id, new_name, new_size)
        digest = hashlib.sha256()
        with source.open("rb") as saved_file:
            for block in iter(lambda: saved_file.read(1024 * 1024), b""):
                digest.update(block)
        set_file_sha256(token, digest.hexdigest())
        saved = (old_size - new_size) * 100 / old_size if old_size else 0
        await status.edit_text(t(callback.from_user.id, "compress_done", old=f"{old_size / (1024 * 1024):.2f}", new=f"{new_size / (1024 * 1024):.2f}", saved=f"{saved:.1f}", name=new_name))
    except FileNotFoundError:
        temporary.unlink(missing_ok=True)
        await status.edit_text(t(callback.from_user.id, "compress_tools_missing"))
    except Exception:
        temporary.unlink(missing_ok=True)
        log.exception("Compression failed for %s", token)
        await status.edit_text(t(callback.from_user.id, "compress_failed"))
    await callback.answer()
