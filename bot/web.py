import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qsl
from urllib.parse import quote

from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from bot.config import BOT_TOKEN, MAX_FILE_SIZE_MB, MAX_FILES_PER_USER, STORAGE_DIR, get_base_url
from bot.storage import add_file, count_user_files, get_file, get_setting, increment_download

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
        return user_id
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=401, detail="Telegram authentication failed.")


@web.get("/api/config")
async def upload_config():
    limit = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    return {"max_file_size_mb": limit}


@web.post("/api/upload")
async def miniapp_upload(file: UploadFile = File(...), x_telegram_init_data: str = Header(default="")):
    owner_id = _telegram_user(x_telegram_init_data)
    limit_mb = int(get_setting("max_file_size_mb", str(MAX_FILE_SIZE_MB)))
    user_limit = int(get_setting("max_files_per_user", str(MAX_FILES_PER_USER)))
    if user_limit and count_user_files(owner_id) >= user_limit:
        raise HTTPException(status_code=429, detail="Your file limit has been reached.")
    filename = Path(file.filename or "upload.bin").name
    filename = re.sub(r"[\\/\x00-\x1f]", "_", filename).strip(" .")[:180] or "upload.bin"
    extension = Path(filename).suffix.lower()
    allowed = get_setting("allowed_extensions", "*")
    if allowed != "*" and extension not in {item for item in allowed.split(",") if item}:
        raise HTTPException(status_code=415, detail="This file format is not allowed.")
    token = secrets.token_urlsafe(18)
    destination = STORAGE_DIR / token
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
        add_file(token, owner_id, filename, size, file.content_type)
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
    path = STORAGE_DIR / token
    if not record or not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    increment_download(token)
    return FastFileResponse(
        path,
        filename=record["filename"],
        media_type="application/octet-stream",
        headers={"Cache-Control": "no-store"},
    )
