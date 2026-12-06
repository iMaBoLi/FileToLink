import re
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse

from config import STORAGE_DIR
from storage import get_file, increment_download, resolve_short_link

web = FastAPI(title="FileToLink", docs_url=None, redoc_url=None)


class FastFileResponse(FileResponse):
    # Larger streaming chunks reduce per-chunk overhead on large downloads.
    chunk_size = 1024 * 1024


@web.get("/")
async def home():
    return {"name": "FileToLink", "status": "ok", "message": "File hosting is online"}


@web.get("/s/{slug}")
async def short_download(slug: str):
    token = resolve_short_link(slug)
    if not token:
        raise HTTPException(status_code=404, detail="Link not found")
    record = get_file(token)
    if not record or not (STORAGE_DIR / token).is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return RedirectResponse(url="/d/" + token + "/" + quote(record["filename"]), status_code=307)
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
