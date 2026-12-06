import hashlib
import html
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
    return {"max_file_size_mb": limit, "allowed_extensions": get_setting("allowed_extensions", "*")}


@web.post("/api/upload")
async def miniapp_upload(
    file: UploadFile = File(...),
    expiry_seconds: int = Form(default=3600),
    max_downloads: str = Form(default=""),
    password: str = Form(default=""),
    password_confirm: str = Form(default=""),
    x_telegram_init_data: str = Header(default="")
):
    owner_id = _telegram_user(x_telegram_init_data)
    if expiry_seconds != 0 and not 60 <= expiry_seconds <= 31536000:
        raise HTTPException(status_code=422, detail="Invalid expiry value.")
    if max_downloads.strip() and not max_downloads.strip().isdigit():
        raise HTTPException(status_code=422, detail="Invalid download limit.")
    if password:
        if password != password_confirm:
            raise HTTPException(status_code=422, detail="Password confirmation does not match.")
        if not validate_file_password(password):
            raise HTTPException(status_code=422, detail="Password must be 10–128 characters and contain letters and numbers.")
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
        try:
            set_file_options(token, owner_id, expiry, password or None, maximum)
        except ValueError:
            raise HTTPException(status_code=422, detail="Password must be 10–128 characters and contain letters and numbers.")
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


def password_prompt_page(filename, error=False):
    name = html.escape(filename or 'Protected file')
    error_html = '<div class="error">رمز واردشده صحیح نیست. دوباره تلاش کن.</div>' if error else ''
    page = (
        '<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#090b13">'
        '<title>Protected download · FileToLink</title><style>'
        '*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:22px;background:radial-gradient(circle at 15% 10%,#7562ff45,transparent 35%),radial-gradient(circle at 90% 90%,#31c5a42b,transparent 35%),#090b13;color:#f6f7ff;font-family:system-ui,sans-serif}'
        '.card{width:min(100%,420px);padding:30px;border:1px solid #ffffff20;border-radius:26px;background:linear-gradient(145deg,#1b2134ed,#111625f2);box-shadow:0 24px 80px #0008;backdrop-filter:blur(18px)}'
        '.logo{width:58px;height:58px;border-radius:19px;display:grid;place-items:center;font-size:25px;background:linear-gradient(145deg,#a99aff,#6350d7);box-shadow:0 12px 30px #7563ff40}'
        '.tag{margin-top:22px;color:#b7aaff;font-size:10px;font-weight:800;letter-spacing:2px}.title{font-size:24px;font-weight:850;margin:8px 0}.desc{font-size:13px;color:#a8b1c9;line-height:1.9}'
        '.filename{margin:18px 0;padding:12px;border:1px solid #ffffff14;border-radius:13px;background:#ffffff08;font-size:12px;word-break:break-word}'
        'label{display:block;margin:16px 0 7px;font-size:12px;color:#c6cce0}input{width:100%;padding:14px;border-radius:13px;border:1px solid #ffffff20;background:#090f1d;color:white;font-size:15px;outline:none}input:focus{border-color:#a294ff;box-shadow:0 0 0 4px #9d8cff18}'
        'button{width:100%;margin-top:13px;padding:14px;border:0;border-radius:13px;background:linear-gradient(110deg,#a294ff,#6d5be8);color:white;font-size:14px;font-weight:800;cursor:pointer}'
        '.error{margin:12px 0;padding:10px;border-radius:11px;background:#ff718b18;color:#ff9bad;font-size:12px}.foot{text-align:center;color:#69738d;font-size:10px;margin-top:20px}'
        '</style></head><body><main class="card"><div class="logo">⌑</div><div class="tag">FILETOLINK · SECURE ACCESS</div>'
        '<div class="title">این فایل رمزگذاری شده است</div><div class="desc">برای دانلود، رمز عبوری را که صاحب فایل تعیین کرده وارد کن.</div>'
        '<div class="filename">' + name + '</div>' + error_html +
        '<form method="post"><label for="password">رمز عبور</label><input id="password" name="password" type="password" required autofocus autocomplete="current-password" placeholder="رمز فایل را وارد کن">'
        '<button type="submit">تأیید و دانلود فایل</button></form><div class="foot">Protected by FileToLink</div></main></body></html>'
    )
    return HTMLResponse(page, status_code=401 if error else 200)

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
        return password_prompt_page(record["filename"])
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
    path = file_path(token, record['filename']) if record else STORAGE_DIR / token
    if not record or not path.is_file() or not can_download(record):
        raise HTTPException(status_code=404, detail="File not found or download limit reached")
    if not verify_file_password(record, password):
        return password_prompt_page(record["filename"], error=True)
    if not try_increment_download(token):
        raise HTTPException(status_code=410, detail="Download limit reached.")
    log_activity(record["owner_id"], "download", token)
    return FastFileResponse(path, filename=record["filename"], media_type="application/octet-stream",
                            headers={"Cache-Control": "no-store"})



def _api_owner(init_data):
    owner_id = _telegram_user(init_data)
    if is_blocked(owner_id):
        raise HTTPException(status_code=403, detail="This account is blocked.")
    ensure_account(owner_id)
    return owner_id


def _public_file_record(record):
    item = dict(record)
    item.pop("password_hash", None)
    item.pop("sha256", None)
    return item


@web.get("/api/dashboard")
async def api_dashboard(x_telegram_init_data: str = Header(default="")):
    owner_id = _api_owner(x_telegram_init_data)
    data = get_user_dashboard_stats(owner_id)
    account = data["account"]
    usage = data["files"]
    return {
        "ok": True,
        "user_id": owner_id,
        "profile": data["profile"],
        "plan": account.get("plan", "free"),
        "storage_limit": int(account.get("storage_limit", 0)),
        "file_size_limit": int(account.get("file_size_limit", 0)),
        "file_count_limit": int(account.get("file_count_limit", 0)),
        "files": int(usage.get("count", 0)),
        "bytes": int(usage.get("bytes", 0)),
        "downloads": int(usage.get("downloads", 0)),
        "by_type": data["by_type"],
        "max_file_size_mb": int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB))),
        "allowed_extensions": get_setting("allowed_extensions", "*"),
    }


@web.get("/api/files")
async def api_list_files(search: str = "", extension: str = "", limit: int = 100,
                         offset: int = 0, x_telegram_init_data: str = Header(default="")):
    owner_id = _api_owner(x_telegram_init_data)
    rows = list_user_files(owner_id, limit, search or None, extension or None, offset)
    base = get_base_url()
    result = []
    for row in rows:
        item = _public_file_record(row)
        item["url"] = (base + "/d/" + item["token"] + "/" + quote(item["filename"])) if base else ("/d/" + item["token"] + "/" + quote(item["filename"]))
        result.append(item)
    return {"ok": True, "items": result, "count": len(result)}


@web.get("/api/files/{token}")
async def api_file_details(token: str, x_telegram_init_data: str = Header(default="")):
    owner_id = _api_owner(x_telegram_init_data)
    if not re.fullmatch(r"[A-Za-z0-9_-]{10,80}", token):
        raise HTTPException(status_code=404, detail="File not found.")
    from bot.storage import get_owned_file
    record = get_owned_file(token, owner_id)
    if not record:
        raise HTTPException(status_code=404, detail="File not found.")
    item = _public_file_record(record)
    item["has_password"] = bool(record.get("password_hash"))
    item["url"] = (get_base_url() + "/d/" + token + "/" + quote(item["filename"])) if get_base_url() else ("/d/" + token + "/" + quote(item["filename"]))
    return item


@web.post("/api/files/{token}/rename")
async def api_rename_file(token: str, filename: str = Form(...),
                          x_telegram_init_data: str = Header(default="")):
    owner_id = _api_owner(x_telegram_init_data)
    filename = Path(filename or "").name
    filename = re.sub(r"[\\/\x00-\x1f]", "_", filename).strip(" .")[:180]
    if not filename:
        raise HTTPException(status_code=422, detail="Enter a valid filename.")
    from bot.storage import get_owned_file
    if not get_owned_file(token, owner_id):
        raise HTTPException(status_code=404, detail="File not found.")
    if not rename_file(token, owner_id, filename):
        raise HTTPException(status_code=400, detail="Could not rename this file.")
    log_activity(owner_id, "file_renamed", token + " -> " + filename)
    return {"ok": True, "filename": filename}


@web.post("/api/files/{token}/settings")
async def api_file_settings(token: str, expiry_seconds: int = Form(default=3600),
                            max_downloads: str = Form(default=""),
                            password: str = Form(default=""),
                            password_confirm: str = Form(default=""),
                            clear_password: str = Form(default="false"),
                            x_telegram_init_data: str = Header(default="")):
    owner_id = _api_owner(x_telegram_init_data)
    if expiry_seconds < 0 or expiry_seconds > 31536000:
        raise HTTPException(status_code=422, detail="Invalid expiry value.")
    if max_downloads.strip() and not max_downloads.strip().isdigit():
        raise HTTPException(status_code=422, detail="Invalid download limit.")
    maximum = int(max_downloads) if max_downloads.strip() else 0
    change_password = bool(password)
    if change_password and password != password_confirm:
        raise HTTPException(status_code=422, detail="Password confirmation does not match.")
    if change_password and not validate_file_password(password):
        raise HTTPException(status_code=422, detail="Password must be 10–128 characters and contain letters and numbers.")
    expiry = None if expiry_seconds == 0 else (datetime.now(timezone.utc) + timedelta(seconds=max(60, expiry_seconds))).isoformat()
    try:
        ok = update_file_settings(token, owner_id, expiry, maximum, password or None,
                                  change_password, clear_password.lower() == "true")
    except ValueError:
        raise HTTPException(status_code=422, detail="Password must be 10–128 characters and contain letters and numbers.")
    if not ok:
        raise HTTPException(status_code=404, detail="File not found.")
    log_activity(owner_id, "file_settings_updated", token)
    return {"ok": True}


@web.post("/api/files/{token}/delete")
async def api_delete_file(token: str, x_telegram_init_data: str = Header(default="")):
    owner_id = _api_owner(x_telegram_init_data)
    if not delete_file(token, owner_id):
        raise HTTPException(status_code=404, detail="File not found.")
    log_activity(owner_id, "file_deleted", token)
    return {"ok": True}
