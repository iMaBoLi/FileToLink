"""Advanced account, sharing, security and activity storage for FileToLink."""
import hashlib
import hmac
from datetime import datetime, timezone

from bot.storage import _connect


def _now():
    return datetime.now(timezone.utc)


def initialize_advanced_storage(db, postgres=False):
    db.execute("""CREATE TABLE IF NOT EXISTS user_accounts (
        user_id BIGINT PRIMARY KEY, plan TEXT NOT NULL DEFAULT 'free',
        storage_limit BIGINT NOT NULL DEFAULT 1073741824,
        file_size_limit BIGINT NOT NULL DEFAULT 209715200,
        file_count_limit BIGINT NOT NULL DEFAULT 20,
        custom_slug TEXT UNIQUE, referred_by BIGINT, created_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS coupons (
        code TEXT PRIMARY KEY, discount_percent INTEGER NOT NULL,
        max_uses INTEGER NOT NULL DEFAULT 0, used_count INTEGER NOT NULL DEFAULT 0,
        expires_at TEXT, active INTEGER NOT NULL DEFAULT 1
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS coupon_redemptions (
        id BIGSERIAL PRIMARY KEY, code TEXT NOT NULL, user_id BIGINT NOT NULL,
        request_id BIGINT, discount_percent INTEGER NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(code, user_id)
    )""" if postgres else """CREATE TABLE IF NOT EXISTS coupon_redemptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL, user_id BIGINT NOT NULL,
        request_id BIGINT, discount_percent INTEGER NOT NULL, created_at TEXT NOT NULL,
        UNIQUE(code, user_id)
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS referrals (
        inviter_id BIGINT NOT NULL, invitee_id BIGINT PRIMARY KEY,
        reward_granted INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS activity_logs (
        id BIGSERIAL PRIMARY KEY, user_id BIGINT, action TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
    )""" if postgres else """CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id BIGINT, action TEXT NOT NULL,
        details TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS file_reports (
        id BIGSERIAL PRIMARY KEY, token TEXT NOT NULL, reporter_id BIGINT,
        reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL
    )""" if postgres else """CREATE TABLE IF NOT EXISTS file_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT NOT NULL, reporter_id BIGINT,
        reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS blocked_users (
        user_id BIGINT PRIMARY KEY, reason TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS rate_limits (
        bucket TEXT PRIMARY KEY, hits INTEGER NOT NULL, window_start TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS backup_runs (
        id BIGSERIAL PRIMARY KEY, status TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
    )""" if postgres else """CREATE TABLE IF NOT EXISTS backup_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
    )""")
    for name, kind in [
        ("password_hash", "TEXT"), ("max_downloads", "BIGINT"),
        ("description", "TEXT NOT NULL DEFAULT ''"), ("sha256", "TEXT"),
        ("public_slug", "TEXT"), ("mime_details", "TEXT NOT NULL DEFAULT ''"),
        ("metadata_json", "TEXT NOT NULL DEFAULT '{}'")
    ]:
        if postgres:
            db.execute(f"ALTER TABLE files ADD COLUMN IF NOT EXISTS {name} {kind}")
        else:
            try:
                db.execute(f"ALTER TABLE files ADD COLUMN {name} {kind}")
            except Exception:
                pass


def ensure_account(user_id):
    with _connect() as db:
        db.execute("""INSERT INTO user_accounts(user_id, created_at) VALUES (?, ?)
            ON CONFLICT(user_id) DO NOTHING""", (int(user_id), _now().isoformat()))
        row = db.execute("SELECT * FROM user_accounts WHERE user_id = ?", (int(user_id),)).fetchone()
        return dict(row)


def account_usage(user_id):
    with _connect() as db:
        row = db.execute("SELECT COUNT(*) AS count, COALESCE(SUM(size),0) AS bytes FROM files WHERE owner_id = ?", (int(user_id),)).fetchone()
        return dict(row)


def account_can_upload(user_id, size):
    account = ensure_account(user_id)
    usage = account_usage(user_id)
    ok = (usage["bytes"] + int(size) <= account["storage_limit"]
          and int(size) <= account["file_size_limit"]
          and usage["count"] < account["file_count_limit"])
    return {"ok": ok, "usage": usage, "account": account}


def set_account_plan(user_id, plan, storage_limit, file_size_limit, file_count_limit):
    ensure_account(user_id)
    with _connect() as db:
        db.execute("""UPDATE user_accounts SET plan=?, storage_limit=?, file_size_limit=?,
            file_count_limit=? WHERE user_id=?""",
            (plan, int(storage_limit), int(file_size_limit), int(file_count_limit), int(user_id)))


def validate_file_password(password):
    value = password or ""
    if len(value) < 10 or len(value) > 128:
        return False
    return any(char.isalpha() for char in value) and any(char.isdigit() for char in value)


def _hash_file_password(password):
    import secrets
    salt = secrets.token_bytes(16)
    rounds = 600000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    return "pbkdf2-sha256$" + str(rounds) + "$" + salt.hex() + "$" + digest.hex()


def set_file_options(token, owner_id, expires_at=None, password=None,
                     max_downloads=None, description=None, public_slug=None):
    if password and not validate_file_password(password):
        raise ValueError("password_policy")
    password_hash = _hash_file_password(password) if password else None
    with _connect() as db:
        return db.execute("""UPDATE files SET expires_at=?, password_hash=?, max_downloads=?,
            description=?, public_slug=? WHERE token=? AND owner_id=?""",
            (expires_at, password_hash, max_downloads, description or "", public_slug,
             token, int(owner_id))).rowcount > 0


def update_file_settings(token, owner_id, expires_at, max_downloads,
                         password=None, change_password=False, clear_password=False):
    with _connect() as db:
        row = db.execute("SELECT password_hash FROM files WHERE token=? AND owner_id=?",
                         (token, int(owner_id))).fetchone()
        if not row:
            return False
        password_hash = row["password_hash"]
        if clear_password:
            password_hash = None
        elif change_password:
            if not validate_file_password(password):
                raise ValueError("password_policy")
            password_hash = _hash_file_password(password)
        return db.execute("""UPDATE files SET expires_at=?, max_downloads=?, password_hash=?
            WHERE token=? AND owner_id=?""",
            (expires_at, max_downloads, password_hash, token, int(owner_id))).rowcount > 0


def verify_file_password(record, password):
    expected = record.get("password_hash")
    if not expected:
        return True
    try:
        if expected.startswith("pbkdf2-sha256$"):
            _, rounds, salt_hex, digest_hex = expected.split("$", 3)
            iterations = int(rounds)
        elif expected.startswith("pbkdf2$"):
            _, salt_hex, digest_hex = expected.split("$", 2)
            iterations = 310000
        else:
            actual = hashlib.sha256((password or "").encode()).hexdigest()
            return hmac.compare_digest(expected, actual)
        actual = hashlib.pbkdf2_hmac("sha256", (password or "").encode(),
                                     bytes.fromhex(salt_hex), iterations).hex()
        return hmac.compare_digest(digest_hex, actual)
    except (ValueError, TypeError):
        return False


def can_download(record):
    maximum = record.get("max_downloads")
    return maximum is None or int(maximum) <= 0 or int(record.get("downloads") or 0) < int(maximum)


def log_activity(user_id, action, details="", ip=""):
    with _connect() as db:
        db.execute("INSERT INTO activity_logs(user_id,action,details,ip,created_at) VALUES (?,?,?,?,?)",
                   (user_id, action[:80], details[:1000], ip[:80], _now().isoformat()))


def is_blocked(user_id):
    with _connect() as db:
        return db.execute("SELECT 1 FROM blocked_users WHERE user_id=?", (int(user_id),)).fetchone() is not None


def block_user(user_id, reason=""):
    with _connect() as db:
        db.execute("""INSERT INTO blocked_users(user_id,reason,created_at) VALUES (?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET reason=excluded.reason""",
            (int(user_id), reason[:500], _now().isoformat()))


def unblock_user(user_id):
    with _connect() as db:
        return db.execute("DELETE FROM blocked_users WHERE user_id=?", (int(user_id),)).rowcount > 0


def rate_limit(key, maximum=30, seconds=60):
    now = _now()
    with _connect() as db:
        row = db.execute("SELECT hits,window_start FROM rate_limits WHERE bucket=?", (key,)).fetchone()
        if row:
            start = datetime.fromisoformat(row["window_start"])
            if (now - start).total_seconds() < seconds:
                if int(row["hits"]) >= maximum:
                    return False
                db.execute("UPDATE rate_limits SET hits=hits+1 WHERE bucket=?", (key,))
                return True
        db.execute("""INSERT INTO rate_limits(bucket,hits,window_start) VALUES (?,?,?)
            ON CONFLICT(bucket) DO UPDATE SET hits=excluded.hits,window_start=excluded.window_start""",
            (key, 1, now.isoformat()))
        return True


def report_file(token, reporter_id, reason):
    with _connect() as db:
        db.execute("INSERT INTO file_reports(token,reporter_id,reason,created_at) VALUES (?,?,?,?)",
                   (token, reporter_id, reason[:500], _now().isoformat()))


def create_coupon(code, discount_percent, max_uses=0, expires_at=None):
    with _connect() as db:
        db.execute("""INSERT INTO coupons(code,discount_percent,max_uses,expires_at) VALUES (?,?,?,?)
            ON CONFLICT(code) DO UPDATE SET discount_percent=excluded.discount_percent,
            max_uses=excluded.max_uses,expires_at=excluded.expires_at,active=1""",
            (code.upper(), int(discount_percent), int(max_uses), expires_at))


def redeem_coupon(code):
    with _connect() as db:
        row = db.execute("SELECT * FROM coupons WHERE code=? AND active=1", (code.upper(),)).fetchone()
        if not row:
            return None
        item = dict(row)
        if item["max_uses"] and item["used_count"] >= item["max_uses"]:
            return None
        if item["expires_at"] and datetime.fromisoformat(item["expires_at"]) <= _now():
            return None
        db.execute("UPDATE coupons SET used_count=used_count+1 WHERE code=?", (code.upper(),))
        return item


def set_public_slug(token, owner_id, slug):
    with _connect() as db:
        try:
            return db.execute("UPDATE files SET public_slug=? WHERE token=? AND owner_id=?",
                              (slug, token, int(owner_id))).rowcount > 0
        except Exception:
            return False



def register_referral(inviter_id, invitee_id):
    inviter_id, invitee_id = int(inviter_id), int(invitee_id)
    if inviter_id == invitee_id or inviter_id <= 0 or invitee_id <= 0:
        return False
    ensure_account(inviter_id)
    ensure_account(invitee_id)
    with _connect() as db:
        cursor = db.execute("""INSERT INTO referrals(inviter_id,invitee_id,reward_granted,created_at)
            VALUES (?,?,0,?) ON CONFLICT(invitee_id) DO NOTHING""",
            (inviter_id, invitee_id, _now().isoformat()))
        if cursor.rowcount:
            db.execute("UPDATE user_accounts SET referred_by=? WHERE user_id=? AND referred_by IS NULL",
                       (inviter_id, invitee_id))
            return True
    return False


def reward_referral_on_first_upload(invitee_id, bonus_bytes=100 * 1024 * 1024):
    with _connect() as db:
        row = db.execute("SELECT inviter_id,reward_granted FROM referrals WHERE invitee_id=?",
                         (int(invitee_id),)).fetchone()
        if not row or row["reward_granted"]:
            return False
        inviter_id = int(row["inviter_id"])
        db.execute("UPDATE user_accounts SET storage_limit=storage_limit+? WHERE user_id IN (?,?)",
                   (int(bonus_bytes), inviter_id, int(invitee_id)))
        db.execute("UPDATE referrals SET reward_granted=1 WHERE invitee_id=? AND reward_granted=0",
                   (int(invitee_id),))
        return True



def list_pending_reports(limit=30):
    with _connect() as db:
        rows = db.execute("SELECT * FROM file_reports WHERE status='pending' ORDER BY created_at ASC LIMIT ?",
                          (int(limit),)).fetchall()
        return [dict(row) for row in rows]


def update_report_status(report_id, status):
    if status not in {"reviewed", "rejected"}:
        return False
    with _connect() as db:
        return db.execute("UPDATE file_reports SET status=? WHERE id=?",
                          (status, int(report_id))).rowcount > 0


def create_subscription_request_with_coupon(user_id, username, full_name, coupon_code=None):
    """Create a subscription request and redeem its coupon atomically."""
    from bot.storage import _IS_POSTGRES

    user_id = int(user_id)
    ensure_account(user_id)
    now = _now().isoformat()
    code = (coupon_code or "").strip().upper() or None
    with _connect() as db:
        discount = 0
        if code:
            coupon = db.execute(
                "SELECT discount_percent FROM coupons WHERE code=? AND active=1",
                (code,)
            ).fetchone()
            if not coupon:
                return {"ok": False, "reason": "invalid"}
            discount = int(coupon["discount_percent"])
            updated = db.execute(
                """UPDATE coupons SET used_count=used_count+1
                   WHERE code=? AND active=1
                   AND (max_uses=0 OR used_count<max_uses)
                   AND (expires_at IS NULL OR expires_at>?)""",
                (code, now)
            )
            if updated.rowcount != 1:
                return {"ok": False, "reason": "expired_or_used"}
            try:
                db.execute(
                    """INSERT INTO coupon_redemptions
                       (code,user_id,request_id,discount_percent,created_at)
                       VALUES (?,?,NULL,?,?)""",
                    (code, user_id, discount, now)
                )
            except Exception as exc:
                raise ValueError("coupon_already_used") from exc

        query = """INSERT INTO subscription_requests
                   (user_id,username,full_name,status,created_at,coupon_code,discount_percent)
                   VALUES (?,?,?,'pending',?,?,?)"""
        params = (user_id, username or "", full_name or "", now, code, discount)
        if _IS_POSTGRES:
            request_id = int(db.execute(query + " RETURNING id", params).fetchone()["id"])
        else:
            request_id = int(db.execute(query, params).lastrowid)
        if code:
            db.execute(
                "UPDATE coupon_redemptions SET request_id=? WHERE code=? AND user_id=?",
                (request_id, code, user_id)
            )
        return {"ok": True, "request_id": request_id, "coupon_code": code,
                "discount_percent": discount}


def list_backup_runs(limit=10):
    with _connect() as db:
        rows = db.execute(
            "SELECT id,status,details,created_at FROM backup_runs ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 50)),)
        ).fetchall()
        return [dict(row) for row in rows]


def list_activity_logs(user_id=None, limit=20):
    limit = max(1, min(int(limit), 50))
    with _connect() as db:
        if user_id is None:
            rows = db.execute(
                "SELECT id,user_id,action,details,ip,created_at FROM activity_logs ORDER BY id DESC LIMIT ?",
                (limit,)
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT id,user_id,action,details,ip,created_at FROM activity_logs WHERE user_id=? ORDER BY id DESC LIMIT ?",
                (int(user_id), limit)
            ).fetchall()
        return [dict(row) for row in rows]
