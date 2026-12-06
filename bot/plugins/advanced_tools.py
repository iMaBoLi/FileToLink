import asyncio
import logging
import secrets
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import quote

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.config import STORAGE_DIR, get_base_url
from bot.storage import file_path
from bot.i18n import t
from bot.storage import add_file, get_owned_file
from bot.advanced import account_can_upload, log_activity

PLUGIN_NAME = "Advanced file tools"
router = Router(name="advanced_tools")
log = logging.getLogger("filetolink.advanced_tools")


def _new_output(user_id, source, filename, mime):
    size = source.stat().st_size
    quota = account_can_upload(user_id, size)
    if not quota["ok"]:
        source.unlink(missing_ok=True)
        raise ValueError("quota")
    token = secrets.token_urlsafe(18)
    destination = file_path(token, filename, create=True)
    source.replace(destination)
    add_file(token, user_id, filename, size, mime)
    log_activity(user_id, "tool_output", filename)
    base = get_base_url()
    return f"{base}/d/{token}/{quote(filename)}" if base else token


@router.message(Command("extractzip"))
async def extract_zip(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(t(message.from_user.id, "extract_usage"))
        return
    record = get_owned_file(parts[1].strip(), message.from_user.id)
    if not record:
        await message.answer(t(message.from_user.id, "zip_missing"))
        return
    source = file_path(record["token"], record["filename"])
    output = STORAGE_DIR / (secrets.token_urlsafe(12) + ".zip")
    try:
        def extract_to_archive():
            total = 0
            with zipfile.ZipFile(source) as incoming, zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as outgoing:
                for item in incoming.infolist():
                    if item.is_dir():
                        continue
                    name = Path(item.filename.replace("\\", "/"))
                    mode = (item.external_attr >> 16) & 0o170000
                    if name.is_absolute() or ".." in name.parts or mode == 0o120000:
                        continue
                    total += item.file_size
                    if total > 512 * 1024**2:
                        raise ValueError("too_large")
                    with incoming.open(item, "r") as source_stream, outgoing.open(str(name), "w") as target_stream:
                        while True:
                            block = source_stream.read(1024 * 1024)
                            if not block:
                                break
                            target_stream.write(block)
        await asyncio.to_thread(extract_to_archive)
        filename = Path(record["filename"]).stem + "_extracted.zip"
        url = _new_output(message.from_user.id, output, filename, "application/zip")
        await message.answer(t(message.from_user.id, "extract_done", url=url))
    except (zipfile.BadZipFile, ValueError):
        output.unlink(missing_ok=True)
        await message.answer(t(message.from_user.id, "extract_bad"))
    except Exception:
        output.unlink(missing_ok=True)
        log.exception("ZIP extraction failed")
        await message.answer(t(message.from_user.id, "zip_failed"))


@router.message(Command("convert"))
async def convert_file(message: Message):
    parts = (message.text or "").split()
    if len(parts) != 3:
        await message.answer(t(message.from_user.id, "convert_usage"))
        return
    record = get_owned_file(parts[1], message.from_user.id)
    target = parts[2].lower().lstrip(".")
    if not record or target not in {"jpg", "jpeg", "png", "webp", "mp4", "mp3"}:
        await message.answer(t(message.from_user.id, "convert_failed"))
        return
    source = file_path(record["token"], record["filename"])
    output = STORAGE_DIR / (secrets.token_urlsafe(12) + "." + target)
    try:
        def run_conversion():
            suffix = Path(record["filename"]).suffix.lower()
            if target in {"jpg", "jpeg", "png", "webp"}:
                from PIL import Image
                with Image.open(source) as image:
                    if target in {"jpg", "jpeg"}:
                        image.convert("RGB").save(output, "JPEG", quality=92)
                    elif target == "png":
                        image.save(output, "PNG", optimize=True)
                    else:
                        image.save(output, "WEBP", quality=90)
            else:
                codec = ["-vn", "-c:a", "libmp3lame", "-b:a", "192k"] if target == "mp3" else ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-c:a", "aac"]
                subprocess.run(["ffmpeg", "-y", "-i", str(source), *codec, str(output)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await asyncio.to_thread(run_conversion)
        filename = Path(record["filename"]).stem + "." + target
        mime = {"jpg":"image/jpeg","jpeg":"image/jpeg","png":"image/png","webp":"image/webp","mp4":"video/mp4","mp3":"audio/mpeg"}[target]
        url = _new_output(message.from_user.id, output, filename, mime)
        await message.answer(t(message.from_user.id, "convert_done", url=url))
    except Exception:
        output.unlink(missing_ok=True)
        log.exception("File conversion failed")
        await message.answer(t(message.from_user.id, "convert_failed"))


@router.message(Command("thumbnail"))
async def video_thumbnail(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer(t(message.from_user.id, "convert_usage"))
        return
    record = get_owned_file(parts[1].strip(), message.from_user.id)
    if not record:
        await message.answer(t(message.from_user.id, "zip_missing"))
        return
    output = STORAGE_DIR / (secrets.token_urlsafe(12) + ".jpg")
    try:
        await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-ss", "00:00:02", "-i", str(file_path(record["token"], record["filename"])), "-frames:v", "1", "-q:v", "3", str(output)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        url = _new_output(message.from_user.id, output, Path(record["filename"]).stem + "_thumbnail.jpg", "image/jpeg")
        await message.answer(t(message.from_user.id, "thumb_done", url=url))
    except Exception:
        output.unlink(missing_ok=True)
        log.exception("Thumbnail generation failed")
        await message.answer(t(message.from_user.id, "thumb_failed"))
