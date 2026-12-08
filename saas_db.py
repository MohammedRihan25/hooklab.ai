"""
HookLab SaaS - SQLite Database, Multi-User Accounts & Minute Quota Engine
Handles user accounts, subscription plans (Free / Creator / Pro),
monthly minute quotas, and per-user clip usage tracking.
"""

import sqlite3
import datetime
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "output" / "hooklab_saas.db"

PLANS = {
    "free": {
        "id": "free",
        "name": "Starter Trial",
        "price_usd": 0,
        "price_inr": 0,
        "minutes_quota": 30,
        "max_clips_per_video": 3,
        "watermark": True,
        "features": [
            "30 processing mins / month",
            "Up to 3 AI clips per video",
            "Opus Hormozi & Kinetic captions",
            "HookLab watermark",
        ],
    },
    "creator": {
        "id": "creator",
        "name": "Creator",
        "price_usd": 15,
        "price_inr": 999,
        "minutes_quota": 150,
        "max_clips_per_video": 8,
        "watermark": False,
        "features": [
            "150 processing mins / month",
            "Up to 8 AI clips per video",
            "No watermark + All caption presets",
            "2-Speaker Auto Split-Screen",
            "YouTube Shorts & IG Reels scheduler",
        ],
    },
    "pro": {
        "id": "pro",
        "name": "Pro Studio",
        "price_usd": 39,
        "price_inr": 2499,
        "minutes_quota": 500,
        "max_clips_per_video": 15,
        "watermark": False,
        "features": [
            "500 processing mins / month",
            "Up to 15 AI clips per video",
            "Custom brand watermark & fonts",
            "Priority rendering & A/B Title Reviver",
            "Multi-channel management",
        ],
    },
}


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            plan_id TEXT NOT NULL DEFAULT 'free',
            minutes_quota INTEGER NOT NULL DEFAULT 30,
            minutes_used REAL NOT NULL DEFAULT 0.0,
            billing_cycle_start TEXT NOT NULL,
            subscription_status TEXT NOT NULL DEFAULT 'active',
            razorpay_customer_id TEXT DEFAULT '',
            stripe_customer_id TEXT DEFAULT '',
            prefs_json TEXT DEFAULT '{}',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            provider TEXT NOT NULL,
            provider_sub_id TEXT NOT NULL,
            plan_id TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            currency TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS usage_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            job_type TEXT NOT NULL,
            source_url TEXT DEFAULT '',
            minutes_deducted REAL NOT NULL,
            clips_generated INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS billing_orders (
            order_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            plan_id TEXT NOT NULL,
            provider TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            currency TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'created',
            payment_id TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS processed_webhooks (
            event_id TEXT PRIMARY KEY,
            provider TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    cols = [r[1] for r in cur.execute("PRAGMA table_info(users)").fetchall()]
    if "prefs_json" not in cols:
        cur.execute("ALTER TABLE users ADD COLUMN prefs_json TEXT DEFAULT '{}'")
    conn.commit()
    conn.close()


init_db()


def create_user(email: str, name: str, password: str, role: str = "user", plan_id: str = "free") -> dict:
    email_clean = (email or "").strip().lower()
    if not email_clean or "@" not in email_clean:
        raise ValueError("Valid email is required.")
    if not password or len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    plan = PLANS.get(plan_id, PLANS["free"])
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    pw_hash = generate_password_hash(password)

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO users (email, name, password_hash, role, plan_id, minutes_quota, minutes_used, billing_cycle_start, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0.0, ?, ?)
            """,
            (email_clean, (name or email_clean.split("@")[0]).strip(), pw_hash, role, plan["id"], plan["minutes_quota"], now, now),
        )
        conn.commit()
        user_id = cur.lastrowid
        return get_user_by_id(user_id)
    except sqlite3.IntegrityError:
        raise ValueError("An account with this email already exists.")
    finally:
        conn.close()


def authenticate_user(email: str, password: str):
    email_clean = (email or "").strip().lower()
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE email = ?", (email_clean,)).fetchone()
    conn.close()
    if not row:
        return None
    if not check_password_hash(row["password_hash"], password or ""):
        return None
    return _row_to_user(row)


def get_user_by_id(user_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return _row_to_user(row) if row else None


def _row_to_user(row) -> dict:
    d = dict(row)
    d.pop("password_hash", None)
    d["plan"] = PLANS.get(d["plan_id"], PLANS["free"])
    d["minutes_remaining"] = max(0.0, round(float(d["minutes_quota"]) - float(d["minutes_used"]), 2))
    return d


def check_quota(user_id: int, minutes_needed: float = 1.0) -> tuple[bool, str]:
    user = get_user_by_id(user_id)
    if not user:
        return False, "User not found."
    if user["role"] == "owner":
        return True, "Owner unlimited access"
    if user["minutes_remaining"] < minutes_needed:
        return False, f"Monthly quota reached ({user['minutes_used']:.1f}/{user['minutes_quota']} mins used). Upgrade your plan at /pricing."
    return True, "OK"


def record_usage(user_id: int, minutes_used: float, job_type: str = "clip", source_url: str = "", clips_generated: int = 1):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    mins = max(0.1, round(float(minutes_used), 2))
    conn = get_conn()
    conn.execute(
        "UPDATE users SET minutes_used = minutes_used + ? WHERE id = ?",
        (mins, user_id),
    )
    conn.execute(
        """
        INSERT INTO usage_logs (user_id, job_type, source_url, minutes_deducted, clips_generated, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, job_type, source_url[:300], mins, int(clips_generated), now),
    )
    conn.commit()
    conn.close()


def reserve_quota(user_id: int, minutes_needed: float, job_type: str = "clip", source_url: str = "", clips_generated: int = 1) -> tuple[bool, str]:
    """Atomically checks remaining quota and deducts minutes in a single transaction."""
    mins = max(0.1, round(float(minutes_needed), 2))
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT role, minutes_quota, minutes_used FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            conn.rollback()
            return False, "User not found."
        if row["role"] != "owner":
            remaining = round(float(row["minutes_quota"]) - float(row["minutes_used"]), 2)
            if remaining < mins:
                conn.rollback()
                return False, f"Monthly quota reached ({float(row['minutes_used']):.1f}/{row['minutes_quota']} mins used). Upgrade your plan at /pricing."
        conn.execute(
            "UPDATE users SET minutes_used = ROUND(minutes_used + ?, 2) WHERE id = ?",
            (mins, user_id),
        )
        conn.execute(
            """
            INSERT INTO usage_logs (user_id, job_type, source_url, minutes_deducted, clips_generated, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, job_type, (source_url or "")[:300], mins, int(clips_generated), now),
        )
        conn.commit()
        return True, "OK"
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def refund_usage(user_id: int, minutes_to_refund: float, reason: str = "job_failed", source_url: str = "", clips_generated: int = 0) -> float:
    mins = round(max(0.0, float(minutes_to_refund or 0.0)), 2)
    if not user_id or mins <= 0:
        return 0.0
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    conn = get_conn()
    row = conn.execute("SELECT minutes_used FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        conn.close()
        return 0.0
    actual_refund = round(min(float(row["minutes_used"]), mins), 2)
    if actual_refund <= 0:
        conn.close()
        return 0.0
    conn.execute(
        "UPDATE users SET minutes_used = MAX(0.0, ROUND(minutes_used - ?, 2)) WHERE id = ?",
        (actual_refund, user_id),
    )
    conn.execute(
        """
        INSERT INTO usage_logs (user_id, job_type, source_url, minutes_deducted, clips_generated, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, f"refund:{reason}"[:60], (source_url or "")[:300], -actual_refund, int(clips_generated), now),
    )
    conn.commit()
    conn.close()
    return actual_refund


def upgrade_user_plan(user_id: int, plan_id: str, provider: str = "sandbox", provider_sub_id: str = "", currency: str = "INR") -> dict:
    if plan_id not in PLANS:
        raise ValueError(f"Unknown plan: {plan_id}")
    plan = PLANS[plan_id]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    amount_cents = (plan["price_inr"] * 100) if currency.upper() == "INR" else (plan["price_usd"] * 100)

    conn = get_conn()
    conn.execute(
        """
        UPDATE users
        SET plan_id = ?, minutes_quota = ?, minutes_used = 0.0,
            billing_cycle_start = ?, subscription_status = 'active'
        WHERE id = ?
        """,
        (plan["id"], plan["minutes_quota"], now, user_id),
    )
    conn.execute(
        """
        INSERT INTO subscriptions (user_id, provider, provider_sub_id, plan_id, amount_cents, currency, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'active', ?)
        """,
        (user_id, provider, provider_sub_id or f"{provider}_{user_id}_{plan_id}", plan["id"], amount_cents, currency.upper(), now),
    )
    conn.commit()
    conn.close()
    return get_user_by_id(user_id)


def create_billing_order(order_id: str, user_id: int, plan_id: str, provider: str, amount_cents: int, currency: str):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    conn = get_conn()
    conn.execute(
        """
        INSERT OR REPLACE INTO billing_orders (order_id, user_id, plan_id, provider, amount_cents, currency, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'created', ?)
        """,
        (order_id, int(user_id), plan_id, provider, int(amount_cents), currency.upper(), now),
    )
    conn.commit()
    conn.close()


def claim_billing_order(order_id: str, user_id: int, payment_id: str) -> dict:
    conn = get_conn()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM billing_orders WHERE order_id = ?", (order_id,)).fetchone()
        if not row:
            raise ValueError("Unknown billing order.")
        if int(row["user_id"]) != int(user_id):
            raise ValueError("Billing order does not belong to this account.")
        if row["status"] == "paid":
            raise ValueError("This payment order has already been redeemed.")
        dup = conn.execute("SELECT 1 FROM billing_orders WHERE payment_id = ? AND status = 'paid'", (payment_id,)).fetchone()
        if dup:
            raise ValueError("This payment ID has already been redeemed.")
        conn.execute(
            "UPDATE billing_orders SET status = 'paid', payment_id = ? WHERE order_id = ?",
            (payment_id, order_id),
        )
        conn.commit()
        return dict(row)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def mark_webhook_processed(event_id: str, provider: str) -> bool:
    if not event_id:
        return True
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    conn = get_conn()
    try:
        conn.execute(
            "INSERT INTO processed_webhooks (event_id, provider, created_at) VALUES (?, ?, ?)",
            (event_id, provider, now),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def get_user_prefs(user_id: int) -> dict:
    import json
    conn = get_conn()
    row = conn.execute("SELECT prefs_json FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if not row or not row["prefs_json"]:
        return {}
    try:
        return json.loads(row["prefs_json"]) or {}
    except Exception:
        return {}


def update_user_prefs(user_id: int, updates: dict) -> dict:
    import json
    allowed_keys = {
        "subtitle_preset", "caption_language", "caption_task",
        "enable_auto_jump_cuts", "enable_kinetic_zoom",
        "brand_watermark", "brand_color", "aspect_ratio",
        "schedule_slots", "schedule_slots_ist", "shorts_per_day",
        "timezone_offset_minutes", "timezone_label", "llm_byok",
    }
    prefs = get_user_prefs(user_id)
    for k, v in (updates or {}).items():
        if k in allowed_keys:
            prefs[k] = v
    conn = get_conn()
    conn.execute("UPDATE users SET prefs_json = ? WHERE id = ?", (json.dumps(prefs), user_id))
    conn.commit()
    conn.close()
    return prefs
