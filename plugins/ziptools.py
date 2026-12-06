import asyncio
import logging
import secrets
import zipfile
from pathlib import Path

from aiogram import F, Router
from aiogram.types import CallbackQuery, FSInputFile

from config import MAX_FILE_SIZE_MB, STORAGE_DIR, get_base_url
from storage import add_file, get_owned_file, get_setting

PLUGIN_NAME = "ZIP archive tools"
router = Router(name="ziptools")
log = logging.getLogger("filetolink.zip")
_selected = {}


def _safe_arcname(name: str) -> str:
    clean = Path(name or "file").name.replace("\\", "_").replace("/", "_")
    return clean[:180] or "file"


@router.callback_query(F.data.startswith("zip:add:"))
async def add_to_zip(callback: CallbackQuery):
    token = callback.data.rsplit(":", 1)[1]
    record = get_owned_file(token, callback.from_user.id)
    if not record or not (STORAGE_DIR / token).is_file():
        await callback.answer("فایل پیدا نشد یا متعلق به تو نیست.", show_alert=True)
        return
    selected = _selected.setdefault(callback.from_user.id, [])
    if token in selected:
        selected.remove(token)
        message = "از انتخاب ZIP حذف شد."
    else:
        if len(selected) >= 50:
            await callback.answer("حداکثر ۵۰ فایل می‌تونی انتخاب کنی.", show_alert=True)
            return
        selected.append(token)
        message = f"به ZIP اضافه شد؛ {len(selected)} فایل انتخاب شده."
    await callback.answer(message)


@router.callback_query(F.data == "zip:clear")
async def clear_zip(callback: CallbackQuery):
    _selected.pop(callback.from_user.id, None)
    await callback.answer("انتخاب‌ها پاک شد.")


@router.callback_query(F.data == "zip:make")
async def make_zip(callback: CallbackQuery):
    tokens = list(dict.fromkeys(_selected.get(callback.from_user.id, [])))
    if not tokens:
        await callback.answer("اول حداقل یک فایل انتخاب کن.", show_alert=True)
        return
    records = []
    for token in tokens:
        record = get_owned_file(token, callback.from_user.id)
        source = STORAGE_DIR / token
        if record and source.is_file():
            records.append((source, record["filename"]))
    if not records:
        _selected.pop(callback.from_user.id, None)
        await callback.answer("فایل‌های انتخاب‌شده دیگر موجود نیستند.", show_alert=True)
        return

    await callback.answer("ساخت ZIP شروع شد.")
    status = await callback.message.answer(f"⏳ در حال ساخت ZIP از {len(records)} فایل...")
    archive_token = secrets.token_urlsafe(18)
    destination = STORAGE_DIR / archive_token
    max_size_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    max_bytes = max_size_mb * 1024 * 1024
    try:
        def build_archive():
            total = sum(path.stat().st_size for path, _ in records)
            if total > max_bytes:
                raise ValueError(f"حجم فایل‌های انتخابی بیش از سقف {max_size_mb} مگابایت است.")
            with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
                used_names = set()
                for path, name in records:
                    arcname = _safe_arcname(name)
                    stem, suffix = Path(arcname).stem, Path(arcname).suffix
                    candidate = arcname
                    index = 2
                    while candidate.casefold() in used_names:
                        candidate = f"{stem}_{index}{suffix}"
                        index += 1
                    used_names.add(candidate.casefold())
                    archive.write(path, arcname=candidate)
        await asyncio.to_thread(build_archive)
        size = destination.stat().st_size
        filename = f"FileToLink_{len(records)}_files.zip"
        add_file(archive_token, callback.from_user.id, filename, size, "application/zip")
        base_url = get_base_url()
        if base_url:
            await status.edit_text(
                f"✅ آرشیو ZIP آماده شد!\n\n📦 فایل‌ها: {len(records)}\n"
                f"💾 حجم ZIP: {size / (1024 * 1024):.2f} MB\n"
                f"🔗 لینک دانلود:\n{base_url}/d/{archive_token}/{filename}\n"
                f"شناسه: {archive_token}"
            )
        else:
            await callback.bot.send_document(callback.from_user.id, document=FSInputFile(destination), caption="آرشیو ZIP آماده شد.")
            await status.edit_text(f"✅ ZIP ساخته شد و ارسال شد. شناسه: {archive_token}")
        _selected.pop(callback.from_user.id, None)
    except ValueError as exc:
        destination.unlink(missing_ok=True)
        await status.edit_text(f"⚠️ {exc}")
    except Exception:
        destination.unlink(missing_ok=True)
        log.exception("ZIP creation failed for user %s", callback.from_user.id)
        await status.edit_text("❌ ساخت ZIP ناموفق بود؛ فایل‌های اصلی بدون تغییر باقی موندند.")
