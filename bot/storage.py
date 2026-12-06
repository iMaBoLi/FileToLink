import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot.config import DATABASE_URL, DATABASE_PATH, STORAGE_DIR

_IS_POSTGRES = bool(DATABASE_URL)


class _Connection:
    def __init__(self, connection, postgres: bool):
        self.connection = connection
        self.postgres = postgres

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, exc_type, exc, traceback):
        return self.connection.__exit__(exc_type, exc, traceback)

    def execute(self, query, params=()):
        if self.postgres:
            query = query.replace("?", "%s")
        return self.connection.execute(query, params)


def _connect():
    if _IS_POSTGRES:
        import psycopg
        from psycopg.rows import dict_row
        url = DATABASE_URL
        if url.startswith("postgres://"):
            url = "postgresql://" + url[len("postgres://"):]
        return _Connection(psycopg.connect(url, row_factory=dict_row), True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return _Connection(connection, False)


def initialize_storage():
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    with _connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS files (
            token TEXT PRIMARY KEY, owner_id BIGINT NOT NULL, filename TEXT NOT NULL,
            size BIGINT NOT NULL, mime_type TEXT, created_at TEXT NOT NULL,
            downloads BIGINT NOT NULL DEFAULT 0, expires_at TEXT
        )""")
        if _IS_POSTGRES:
            db.execute("ALTER TABLE files ADD COLUMN IF NOT EXISTS expires_at TEXT")
        else:
            try:
                db.execute("ALTER TABLE files ADD COLUMN expires_at TEXT")
            except sqlite3.OperationalError:
                pass
        legacy_rows = db.execute("SELECT token, created_at FROM files WHERE expires_at IS NULL").fetchall()
        for legacy in legacy_rows:
            try:
                created = datetime.fromisoformat(legacy["created_at"])
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                expiry = (created + timedelta(hours=1)).isoformat()
                db.execute("UPDATE files SET expires_at = ? WHERE token = ?", (expiry, legacy["token"]))
            except (TypeError, ValueError):
                db.execute("UPDATE files SET expires_at = ? WHERE token = ?", (datetime.now(timezone.utc).isoformat(), legacy["token"]))
        db.execute("CREATE INDEX IF NOT EXISTS idx_files_owner ON files(owner_id, created_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_files_expiry ON files(expires_at)")
        db.execute("""CREATE TABLE IF NOT EXISTS bot_settings (
            key TEXT PRIMARY KEY, value TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS user_preferences (
            user_id BIGINT PRIMARY KEY, language TEXT NOT NULL DEFAULT 'fa'
        )""")
        request_id_type = "BIGSERIAL PRIMARY KEY" if _IS_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
        db.execute(f"""CREATE TABLE IF NOT EXISTS subscription_requests (
            id {request_id_type}, user_id BIGINT NOT NULL, username TEXT NOT NULL DEFAULT '',
            full_name TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL
        )""")
        if _IS_POSTGRES:
            db.execute("ALTER TABLE subscription_requests ADD COLUMN IF NOT EXISTS coupon_code TEXT")
            db.execute("ALTER TABLE subscription_requests ADD COLUMN IF NOT EXISTS discount_percent INTEGER NOT NULL DEFAULT 0")
        else:
            for column, definition in [("coupon_code", "TEXT"), ("discount_percent", "INTEGER NOT NULL DEFAULT 0")]:
                try:
                    db.execute(f"ALTER TABLE subscription_requests ADD COLUMN {column} {definition}")
                except sqlite3.OperationalError:
                    pass
        db.execute("""CREATE TABLE IF NOT EXISTS channel_saved_files (
            code TEXT PRIMARY KEY, owner_id BIGINT NOT NULL, filename TEXT NOT NULL,
            file_id TEXT NOT NULL, message_id BIGINT, created_at TEXT NOT NULL
        )""")
        from bot.advanced import initialize_advanced_storage
        initialize_advanced_storage(db, _IS_POSTGRES)


def add_file(token, owner_id, filename, size, mime_type):
    created = datetime.now(timezone.utc)
    expiry = created + timedelta(seconds=max(60, int(get_setting("file_ttl_seconds", "3600"))))
    with _connect() as db:
        db.execute(
            "INSERT INTO files(token, owner_id, filename, size, mime_type, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (token, owner_id, filename, size, mime_type, created.isoformat(), expiry.isoformat()),
        )


def _expired(record):
    value = record.get("expires_at")
    if not value:
        return False
    try:
        expiry = datetime.fromisoformat(value)
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        return expiry <= datetime.now(timezone.utc)
    except (TypeError, ValueError):
        return False

def get_file(token):
    with _connect() as db:
        row = db.execute("SELECT * FROM files WHERE token = ?", (token,)).fetchone()
        record = dict(row) if row else None
    if record and _expired(record):
        delete_file(token)
        return None
    return record


def list_user_files(owner_id, limit=10):
    with _connect() as db:
        rows = db.execute("SELECT * FROM files WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?", (owner_id, limit)).fetchall()
        return [dict(row) for row in rows]


def get_owned_file(token, owner_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM files WHERE token = ? AND owner_id = ?", (token, owner_id)).fetchone()
        record = dict(row) if row else None
    if record and _expired(record):
        delete_file(token)
        return None
    return record


def rename_file(token, owner_id, filename):
    with _connect() as db:
        return db.execute("UPDATE files SET filename = ? WHERE token = ? AND owner_id = ?", (filename, token, owner_id)).rowcount > 0


def count_user_files(owner_id):
    with _connect() as db:
        row = db.execute("SELECT COUNT(*) AS count FROM files WHERE owner_id = ?", (owner_id,)).fetchone()
        return int(row["count"])


def user_stats(owner_id):
    with _connect() as db:
        row = db.execute("SELECT COUNT(*) AS count, COALESCE(SUM(size), 0) AS bytes, COALESCE(SUM(downloads), 0) AS downloads FROM files WHERE owner_id = ?", (owner_id,)).fetchone()
        return dict(row)


def delete_file(token, owner_id=None):
    with _connect() as db:
        if owner_id is None:
            row = db.execute("SELECT token FROM files WHERE token = ?", (token,)).fetchone()
            if not row:
                return False
            db.execute("DELETE FROM files WHERE token = ?", (token,))
        else:
            row = db.execute("SELECT token FROM files WHERE token = ? AND owner_id = ?", (token, owner_id)).fetchone()
            if not row:
                return False
            db.execute("DELETE FROM files WHERE token = ? AND owner_id = ?", (token, owner_id))
    (STORAGE_DIR / token).unlink(missing_ok=True)
    return True


def list_expired_files(now=None, limit=500):
    now = (now or datetime.now(timezone.utc)).isoformat()
    with _connect() as db:
        rows = db.execute("SELECT token FROM files WHERE expires_at IS NOT NULL AND expires_at <= ? LIMIT ?", (now, limit)).fetchall()
        return [row["token"] for row in rows]


def increment_download(token):
    with _connect() as db:
        db.execute("UPDATE files SET downloads = downloads + 1 WHERE token = ?", (token,))


def get_setting(key, default=""):
    with _connect() as db:
        row = db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key, value):
    with _connect() as db:
        db.execute("INSERT INTO bot_settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))


def create_subscription_request(user_id, username, full_name):
    with _connect() as db:
        query = "INSERT INTO subscription_requests(user_id, username, full_name, status, created_at) VALUES (?, ?, ?, 'pending', ?)"
        params = (user_id, username, full_name, datetime.now(timezone.utc).isoformat())
        if _IS_POSTGRES:
            return int(db.execute(query + " RETURNING id", params).fetchone()["id"])
        return int(db.execute(query, params).lastrowid)


def get_subscription_request(request_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM subscription_requests WHERE id = ?", (request_id,)).fetchone()
        return dict(row) if row else None


def update_subscription_request(request_id, status):
    with _connect() as db:
        return db.execute("UPDATE subscription_requests SET status = ? WHERE id = ?", (status, request_id)).rowcount > 0


def get_admin_stats():
    with _connect() as db:
        row = db.execute("SELECT COUNT(*) AS files, COALESCE(SUM(size), 0) AS bytes, COALESCE(SUM(downloads), 0) AS downloads, COUNT(DISTINCT owner_id) AS users FROM files").fetchone()
        return dict(row)


def update_file_metadata(token, owner_id, filename, size):
    with _connect() as db:
        return db.execute("UPDATE files SET filename = ?, size = ? WHERE token = ? AND owner_id = ?", (filename, size, token, owner_id)).rowcount > 0


def save_channel_file(code, owner_id, filename, file_id, message_id=None):
    with _connect() as db:
        db.execute("INSERT INTO channel_saved_files(code, owner_id, filename, file_id, message_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                   (code, owner_id, filename, file_id, message_id, datetime.now(timezone.utc).isoformat()))


def get_channel_file(code, owner_id=None):
    with _connect() as db:
        if owner_id is None:
            row = db.execute("SELECT * FROM channel_saved_files WHERE code = ?", (code,)).fetchone()
        else:
            row = db.execute("SELECT * FROM channel_saved_files WHERE code = ? AND owner_id = ?", (code, owner_id)).fetchone()
        return dict(row) if row else None


def delete_channel_file(code, owner_id=None):
    with _connect() as db:
        if owner_id is None:
            return db.execute("DELETE FROM channel_saved_files WHERE code = ?", (code,)).rowcount > 0
        return db.execute("DELETE FROM channel_saved_files WHERE code = ? AND owner_id = ?", (code, owner_id)).rowcount > 0


def get_user_language(user_id):
    with _connect() as db:
        row = db.execute("SELECT language FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone()
        return row["language"] if row and row["language"] in {"fa", "en"} else "fa"


def set_user_language(user_id, language):
    if language not in {"fa", "en"}:
        return False
    with _connect() as db:
        db.execute("INSERT INTO user_preferences(user_id, language) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET language = excluded.language", (user_id, language))
    return True



def find_file_by_sha256(sha256):
    with _connect() as db:
        row = db.execute("SELECT token FROM files WHERE sha256 = ? LIMIT 1", (sha256,)).fetchone()
        return row["token"] if row else None


def set_file_sha256(token, sha256):
    with _connect() as db:
        return db.execute("UPDATE files SET sha256 = ? WHERE token = ?", (sha256, token)).rowcount > 0



def try_increment_download(token):
    with _connect() as db:
        return db.execute("""UPDATE files SET downloads = downloads + 1
            WHERE token = ? AND (max_downloads IS NULL OR max_downloads <= 0 OR downloads < max_downloads)""",
            (token,)).rowcount == 1


def set_file_metadata(token, metadata):
    import json
    payload = json.dumps(metadata or {}, ensure_ascii=False, separators=(",", ":"))
    with _connect() as db:
        return db.execute("UPDATE files SET metadata_json=? WHERE token=?",
                          (payload, token)).rowcount > 0
