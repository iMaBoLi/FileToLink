import os
from pathlib import Path

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
# Railway injects RAILWAY_VOLUME_MOUNT_PATH when a Volume is attached.
STORAGE_DIR = Path(
    os.getenv("STORAGE_DIR")
    or os.getenv("RAILWAY_VOLUME_MOUNT_PATH")
    or "./storage"
)
# Set DATABASE_URL to a Railway PostgreSQL service URL to use managed Postgres.
# If it is empty, the app falls back to SQLite in STORAGE_DIR.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DATABASE_PATH = STORAGE_DIR / "filetolink.sqlite3"
MAX_FILE_SIZE_MB = max(1, int(os.getenv("MAX_FILE_SIZE_MB", "200")))
MAX_FILE_SIZE = MAX_FILE_SIZE_MB * 1024 * 1024
MAX_FILES_PER_USER = max(0, int(os.getenv("MAX_FILES_PER_USER", "0")))
ADMIN_ID = int(os.getenv("ADMIN_ID", "6565468407"))
TELEGRAM_API_BASE = os.getenv("TELEGRAM_API_BASE", "").strip().rstrip("/")
SUPPORT_CHANNEL_ID = os.getenv("SUPPORT_CHANNEL_ID", "").strip()
SHRINKME_API_TOKEN = os.getenv("SHRINKME_API_TOKEN", "").strip()


def get_base_url() -> str:
    base_url = os.getenv("BASE_URL", "").strip().rstrip("/")
    if base_url:
        return base_url
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    return f"https://{domain}" if domain else ""
