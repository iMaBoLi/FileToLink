import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import DATABASE_URL, DATABASE_PATH, STORAGE_DIR

_IS_POSTGRES = bool(DATABASE_URL)


class _Connection:
    """Small adapter so the storage layer works with SQLite and PostgreSQL."""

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
        connection = psycopg.connect(url, row_factory=dict_row)
        return _Connection(connection, postgres=True)

    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    return _Connection(connection, postgres=False)


def initialize_storage():
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    with _connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS files (
                token TEXT PRIMARY KEY,
                owner_id BIGINT NOT NULL,
                filename TEXT NOT NULL,
                size BIGINT NOT NULL,
                mime_type TEXT,
                created_at TEXT NOT NULL,
                downloads BIGINT NOT NULL DEFAULT 0
            )
        """)
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_files_owner ON files(owner_id, created_at)"
        )
        db.execute("""
            CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        request_id_type = "BIGSERIAL PRIMARY KEY" if _IS_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
        db.execute(f"""
            CREATE TABLE IF NOT EXISTS subscription_requests (
                id {request_id_type},
                user_id BIGINT NOT NULL,
                username TEXT NOT NULL DEFAULT '',
                full_name TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
        """)


def add_file(token: str, owner_id: int, filename: str, size: int, mime_type: str | None):
    with _connect() as db:
        db.execute(
            "INSERT INTO files(token, owner_id, filename, size, mime_type, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (token, owner_id, filename, size, mime_type, datetime.now(timezone.utc).isoformat()),
        )


def get_file(token: str):
    with _connect() as db:
        row = db.execute("SELECT * FROM files WHERE token = ?", (token,)).fetchone()
        return dict(row) if row else None


def list_user_files(owner_id: int, limit: int = 10):
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM files WHERE owner_id = ? ORDER BY created_at DESC LIMIT ?",
            (owner_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]


def get_owned_file(token: str, owner_id: int):
    with _connect() as db:
        row = db.execute(
            "SELECT * FROM files WHERE token = ? AND owner_id = ?",
            (token, owner_id),
        ).fetchone()
        return dict(row) if row else None


def rename_file(token: str, owner_id: int, filename: str) -> bool:
    with _connect() as db:
        cursor = db.execute(
            "UPDATE files SET filename = ? WHERE token = ? AND owner_id = ?",
            (filename, token, owner_id),
        )
        return cursor.rowcount > 0


def count_user_files(owner_id: int) -> int:
    with _connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS count FROM files WHERE owner_id = ?", (owner_id,)
        ).fetchone()
        return int(row["count"])


def user_stats(owner_id: int):
    with _connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS count, COALESCE(SUM(size), 0) AS bytes, "
            "COALESCE(SUM(downloads), 0) AS downloads FROM files WHERE owner_id = ?",
            (owner_id,),
        ).fetchone()
        return dict(row)


def delete_file(token: str, owner_id: int) -> bool:
    with _connect() as db:
        row = db.execute(
            "SELECT token FROM files WHERE token = ? AND owner_id = ?",
            (token, owner_id),
        ).fetchone()
        if not row:
            return False
        db.execute(
            "DELETE FROM files WHERE token = ? AND owner_id = ?",
            (token, owner_id),
        )
    (STORAGE_DIR / token).unlink(missing_ok=True)
    return True


def increment_download(token: str):
    with _connect() as db:
        db.execute(
            "UPDATE files SET downloads = downloads + 1 WHERE token = ?",
            (token,),
        )


def get_setting(key: str, default: str = "") -> str:
    with _connect() as db:
        row = db.execute("SELECT value FROM bot_settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str):
    with _connect() as db:
        db.execute(
            "INSERT INTO bot_settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )


def create_subscription_request(user_id: int, username: str, full_name: str) -> int:
    with _connect() as db:
        query = (
            "INSERT INTO subscription_requests(user_id, username, full_name, status, created_at) "
            "VALUES (?, ?, ?, 'pending', ?)"
        )
        params = (user_id, username, full_name, datetime.now(timezone.utc).isoformat())
        if _IS_POSTGRES:
            row = db.execute(query + " RETURNING id", params).fetchone()
            return int(row["id"])
        cursor = db.execute(query, params)
        return int(cursor.lastrowid)


def get_subscription_request(request_id: int):
    with _connect() as db:
        row = db.execute(
            "SELECT * FROM subscription_requests WHERE id = ?", (request_id,)
        ).fetchone()
        return dict(row) if row else None


def update_subscription_request(request_id: int, status: str) -> bool:
    with _connect() as db:
        cursor = db.execute(
            "UPDATE subscription_requests SET status = ? WHERE id = ?",
            (status, request_id),
        )
        return cursor.rowcount > 0


def get_admin_stats():
    with _connect() as db:
        row = db.execute(
            "SELECT COUNT(*) AS files, COALESCE(SUM(size), 0) AS bytes, "
            "COALESCE(SUM(downloads), 0) AS downloads, COUNT(DISTINCT owner_id) AS users "
            "FROM files"
        ).fetchone()
        return dict(row)


def update_file_metadata(token: str, owner_id: int, filename: str, size: int) -> bool:
    with _connect() as db:
        cursor = db.execute(
            "UPDATE files SET filename = ?, size = ? WHERE token = ? AND owner_id = ?",
            (filename, size, token, owner_id),
        )
        return cursor.rowcount > 0
