import hashlib
import asyncio
import hmac
import json
import re
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qsl
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from bot.config import BOT_TOKEN, MAX_FILE_SIZE_MB, MAX_FILES_PER_USER, STORAGE_DIR, get_base_url
from bot.storage import add_file, count_user_files, get_file, get_setting, increment_download, find_file_by_sha256, set_file_sha256, try_increment_download, set_file_metadata, file_path, upsert_user_profile, list_user_files, get_user_dashboard_stats, delete_file, rename_file
from bot.metadata import extract_metadata
from bot.advanced import (account_can_upload, can_download, ensure_account, is_blocked,
    log_activity, rate_limit, set_file_options, verify_file_password, reward_referral_on_first_upload, validate_file_password, update_file_settings)
from datetime import datetime, timedelta, timezone

web = FastAPI(title="FileToLink", docs_url=None, redoc_url=None)
MINIAPP_DIR = Path(__file__).resolve().parent / "miniapp"


class FastFileResponse(FileResponse):
    # Larger streaming chunks reduce per-chunk overhead on large downloads.
    chunk_size = 1024 * 1024


@web.get("/", response_class=HTMLResponse)
@web.get("/app", response_class=HTMLResponse)
async def home():
    return FileResponse(MINIAPP_DIR / "index.html")


def _telegram_user(init_data: str) -> int:
    if not BOT_TOKEN or not init_data:
        raise HTTPException(status_code=401, detail="Open this mini app from the Telegram bot.")
    try:
        values = dict(parse_qsl(init_data, keep_blank_values=True))
        supplied_hash = values.pop("hash", "")
        auth_date = int(values.get("auth_date", "0"))
        if not supplied_hash or time.time() - auth_date > 86400 or auth_date > time.time() + 60:
            raise ValueError("expired")
        check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, supplied_hash):
            raise ValueError("invalid signature")
        user = json.loads(values["user"])
        user_id = int(user["id"])
        if user_id <= 0:
            raise ValueError("invalid user")
        upsert_user_profile(user_id, user.get("username", ""), user.get("first_name", ""),
                            user.get("last_name", ""), user.get("language_code", ""),
                            user.get("is_premium", False))
        return user_id
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=401, detail="Telegram authentication failed.")


@web.get("/api/config")
async def upload_config():
    limit = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    return {"max_file_size_mb": limit}


@web.post("/api/upload")
async def miniapp_upload(
    file: UploadFile = File(...),
    expiry_seconds: int = Form(default=3600),
    max_downloads: str = Form(default=""),
    password: str = Form(default=""),
    x_telegram_init_data: str = Header(default="")
):
    owner_id = _telegram_user(x_telegram_init_data)
    limit_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    user_limit = int(get_setting("max_files_per_user", str(MAX_FILES_PER_USER)))
    if is_blocked(owner_id):
        raise HTTPException(status_code=403, detail="This account is blocked.")
    if not rate_limit(f"upload:{owner_id}", 20, 60):
        raise HTTPException(status_code=429, detail="Too many upload requests.")
    account = ensure_account(owner_id)
    limit_mb = min(limit_mb, max(1, account["file_size_limit"] // (1024 * 1024)))
    usage_check = account_can_upload(owner_id, 0)
    if usage_check["usage"]["count"] >= account["file_count_limit"]:
        raise HTTPException(status_code=429, detail="Your plan file-count limit has been reached.")
    if user_limit and count_user_files(owner_id) >= user_limit:
        raise HTTPException(status_code=429, detail="Your file limit has been reached.")
    filename = Path(file.filename or "upload.bin").name
    filename = re.sub(r"[\\/\x00-\x1f]", "_", filename).strip(" .")[:180] or "upload.bin"
    extension = Path(filename).suffix.lower()
    allowed = get_setting("allowed_extensions", "*")
    if allowed != "*" and extension not in {item for item in allowed.split(",") if item}:
        raise HTTPException(status_code=415, detail="This file format is not allowed.")
    token = secrets.token_urlsafe(18)
    destination = file_path(token, filename, create=True)
    size = 0
    try:
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as output:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > limit_mb * 1024 * 1024:
                    raise HTTPException(status_code=413, detail=f"Maximum file size is {limit_mb} MB.")
                output.write(chunk)
        if not size:
            raise HTTPException(status_code=400, detail="The selected file is empty.")
        account_check = account_can_upload(owner_id, size)
        if not account_check["ok"]:
            raise HTTPException(status_code=413, detail="Your plan storage or per-file size limit was exceeded.")
        digest_state = hashlib.sha256()
        with destination.open("rb") as saved:
            for block in iter(lambda: saved.read(1024 * 1024), b""):
                digest_state.update(block)
        digest = digest_state.hexdigest()
        duplicate_token = find_file_by_sha256(digest)
        if duplicate_token and file_path(duplicate_token).is_file():
            destination.unlink(missing_ok=True)
            try:
                import os
                os.link(file_path(duplicate_token), destination)
            except OSError:
                import shutil
                shutil.copy2(file_path(duplicate_token), destination)
        add_file(token, owner_id, filename, size, file.content_type)
        set_file_sha256(token, digest)
        set_file_metadata(token, extract_metadata(destination, filename))
        expiry = None if expiry_seconds == 0 else (datetime.now(timezone.utc) + timedelta(seconds=max(60, min(expiry_seconds, 31536000)))).isoformat()
        maximum = int(max_downloads) if max_downloads.strip().isdigit() else None
        set_file_options(token, owner_id, expiry, password.strip() or None, maximum)
        log_activity(owner_id, "upload", f"{filename} ({size} bytes)")
        reward_referral_on_first_upload(owner_id)
        base = get_base_url()
        url = f"{base}/d/{token}/{quote(filename)}" if base else f"/d/{token}/{quote(filename)}"
        return {"ok": True, "token": token, "filename": filename, "size": size, "url": url}
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@web.get("/d/{token}/{requested_name:path}")
async def download_file(token: str, requested_name: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token):
        raise HTTPException(status_code=404, detail="File not found")
    record = get_file(token)
    path = file_path(token, record['filename']) if record else STORAGE_DIR / token
    if not record or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    if not can_download(record):
        raise HTTPException(status_code=410, detail="Download limit reached.")
    if record.get("password_hash"):
        return HTMLResponse("<!doctype html><meta charset=utf-8><form method=post style='max-width:360px;margin:15vh auto;font:16px sans-serif'><h2>This file is password protected</h2><input name=password type=password required placeholder='Password' style='padding:12px;width:100%;box-sizing:border-box'><button style='padding:12px;margin-top:12px'>Download</button></form>")
    if not try_increment_download(token):
        raise HTTPException(status_code=410, detail="Download limit reached.")
    log_activity(record["owner_id"], "download", token)
    return FastFileResponse(path, filename=record["filename"], media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})


@web.post("/d/{token}/{requested_name:path}")
async def protected_download(token: str, requested_name: str, password: str = Form(...)):
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token):
        raise HTTPException(status_code=404, detail="File not found")
    record = get_file(token)
    path = STORAGE_DIR / token
    if not record or not path.is_file() or not can_download(record):
        raise HTTPException(status_code=404, detail="File not found or download limit reached")
    if not verify_file_password(record, password):
        raise HTTPException(status_code=401, detail="Incorrect password")
    if not try_increment_download(token):
        raise HTTPException(status_code=410, detail="Download limit reached.")
    log_activity(record["owner_id"], "download", token)
    return FastFileResponse(path, filename=record["filename"], media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})
