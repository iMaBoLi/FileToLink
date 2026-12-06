"""Scheduled off-volume backups to an S3-compatible object store."""
import json
import os
import sqlite3
import subprocess
import tarfile
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from bot.config import DATABASE_URL, DATABASE_PATH, STORAGE_DIR
from bot.storage import _connect, _IS_POSTGRES

def _backup_enabled():
    return bool(os.getenv("BACKUP_S3_BUCKET", "").strip())

def run_backup():
    bucket = os.getenv("BACKUP_S3_BUCKET", "").strip()
    if not bucket:
        return {"ok": False, "skipped": True, "reason": "BACKUP_S3_BUCKET is not configured"}
    started = datetime.now(timezone.utc)
    with tempfile.TemporaryDirectory(prefix="filetolink-backup-") as temp_name:
        temp = Path(temp_name)
        database_dump = temp / ("database.dump" if _IS_POSTGRES else "database.sqlite3")
        archive = temp / "filetolink-backup.tar.gz"
        if _IS_POSTGRES:
            subprocess.run(["pg_dump", "--no-owner", "--no-acl", "--format=custom", "--file", str(database_dump), DATABASE_URL], check=True, timeout=900, capture_output=True)
        else:
            source = sqlite3.connect(str(DATABASE_PATH))
            target = sqlite3.connect(str(database_dump))
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
        metadata = {"created_at": started.isoformat(), "database": "postgresql" if _IS_POSTGRES else "sqlite", "format_version": 1}
        (temp / "backup-metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(database_dump, arcname="database/" + database_dump.name)
            tar.add(temp / "backup-metadata.json", arcname="backup-metadata.json")
            for item in STORAGE_DIR.iterdir():
                if item.resolve() in {database_dump.resolve(), archive.resolve(), (temp / "backup-metadata.json").resolve()}:
                    continue
                if item.name in {"filetolink.sqlite3", "filetolink.sqlite3-wal", "filetolink.sqlite3-shm"}:
                    continue
                if item.is_file() and not item.is_symlink():
                    tar.add(item, arcname="files/" + item.name, recursive=False)
        import boto3
        region = os.getenv("AWS_REGION") or os.getenv("BACKUP_S3_REGION") or None
        endpoint = os.getenv("S3_ENDPOINT_URL") or None
        client = boto3.client("s3", region_name=region, endpoint_url=endpoint)
        key = "backups/" + started.strftime("%Y/%m/%d/FileToLink-%H%M%S.tar.gz")
        client.upload_file(str(archive), bucket, key)
        retention_days = max(1, int(os.getenv("BACKUP_RETENTION_DAYS", "14")))
        cutoff = started - timedelta(days=retention_days)
        paginator = client.get_paginator("list_objects_v2")
        stale = []
        for page in paginator.paginate(Bucket=bucket, Prefix="backups/"):
            for obj in page.get("Contents", []):
                if obj.get("LastModified") and obj["LastModified"].replace(tzinfo=timezone.utc) < cutoff:
                    stale.append({"Key": obj["Key"]})
            if len(stale) >= 900:
                client.delete_objects(Bucket=bucket, Delete={"Objects": stale[:900]})
                stale = stale[900:]
        if stale:
            client.delete_objects(Bucket=bucket, Delete={"Objects": stale})
        with _connect() as db:
            db.execute("INSERT INTO backup_runs(status,details,created_at) VALUES (?,?,?)", ("success", key, started.isoformat()))
        return {"ok": True, "key": key, "bucket": bucket}

def record_backup_failure(error):
    with _connect() as db:
        db.execute("INSERT INTO backup_runs(status,details,created_at) VALUES (?,?,?)", ("failed", str(error)[:1000], datetime.now(timezone.utc).isoformat()))

async def backup_loop(logger):
    import asyncio
    interval_hours = max(1, int(os.getenv("BACKUP_INTERVAL_HOURS", "24")))
    while True:
        if _backup_enabled():
            try:
                result = await asyncio.to_thread(run_backup)
                logger.info("Backup completed: %s", result.get("key", "skipped"))
            except Exception as exc:
                logger.exception("Off-volume backup failed")
                try:
                    await asyncio.to_thread(record_backup_failure, exc)
                except Exception:
                    logger.exception("Could not record backup failure")
        await asyncio.sleep(interval_hours * 3600)
