"""AETHER AI's first safe agent core: task planning and lightweight memory.

This module plans and records work. It deliberately does not execute shell commands,
place trades, publish posts, spend money, or call external services.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB = os.environ.get("AETHER_DB_PATH", "aether_ai.db")

APPROVAL_TERMS = (
    "trade", "buy", "sell", "transfer", "payment", "pay ", "purchase",
    "post ", "publish", "delete", "send message", "email", "dm ",
    "change password", "withdraw", "subscribe",
)

SECRET_PATTERN = re.compile(
    r"(?i)(?:\b(api[_ -]?key|password|passwd|access[_ -]?token|"
    r"refresh[_ -]?token|secret|private[_ -]?key)\b"
    r"\s*(?:[:=]|\bis\b)\s*\S+|\bbearer\s+\S+)"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_user_role_column(conn: sqlite3.Connection) -> None:
    """Add the role column safely to databases created by older versions."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "role" not in columns:
        conn.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'")


@contextmanager
def _connect(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Open the database and apply safe, idempotent schema migrations."""
    path = db_path or DEFAULT_DB
    if path != ":memory:":
        Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    user_nickname TEXT NOT NULL DEFAULT '',
                    ai_nickname TEXT NOT NULL DEFAULT 'AETHER AI',
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'user'
                )
            """)
            _ensure_user_role_column(conn)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    request TEXT NOT NULL,
                    status TEXT NOT NULL,
                    requires_approval INTEGER NOT NULL,
                    steps_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    user_id TEXT
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS task_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_task_events_user_created ON task_events(user_id, id DESC)"
            )

            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    user_id TEXT
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_preferences (
                    user_id TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, key),
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'recorded_not_scheduled',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                )
            """)

            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_preferences_user_id ON user_preferences(user_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_reminders_user_id ON reminders(user_id)"
            )

            # Migrate existing databases without changing legacy ownership.
            task_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(tasks)")
            }
            if "user_id" not in task_columns:
                conn.execute("ALTER TABLE tasks ADD COLUMN user_id TEXT")

            memory_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(memories)")
            }
            if "user_id" not in memory_columns:
                conn.execute("ALTER TABLE memories ADD COLUMN user_id TEXT")

            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tasks_user_id ON tasks(user_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_user_id ON memories(user_id)"
            )

            yield conn
    finally:
        conn.close()


def _steps_for(request: str) -> list[str]:
    return [
        "Understand the request and identify the desired outcome.",
        "Check which connected tools and information sources are available.",
        "Prepare a step-by-step plan and identify any risks or missing inputs.",
        "Carry out only permitted, read-only or reversible preparation work.",
        "Present the result and ask for approval before any external side effect.",
    ]


def _require_user(conn: sqlite3.Connection, user_id: str) -> None:
    """Reject missing or unknown profile identities."""
    if not isinstance(user_id, str) or not user_id.strip():
        raise ValueError("An authenticated user profile is required.")
    row = conn.execute(
        "SELECT 1 FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row is None:
        raise ValueError("Authenticated user profile not found.")


def plan_task(
    request: str, db_path: str | None = None, *, user_id: str | None = None
) -> dict[str, Any]:
    request = " ".join((request or "").split())
    if not request:
        raise ValueError("Please provide a task description.")
    if len(request) > 4000:
        raise ValueError("Task description must be 4,000 characters or fewer.")
    if SECRET_PATTERN.search(request):
        raise ValueError(
            "For safety, do not store passwords, API keys, or access tokens in task descriptions."
        )

    lowered = request.lower()
    needs_approval = any(term in lowered for term in APPROVAL_TERMS)
    task_id = str(uuid.uuid4())
    status = "awaiting_approval" if needs_approval else "planned"
    steps = _steps_for(request)
    now = _now()

    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        conn.execute(
            """INSERT INTO tasks
               (id, request, status, requires_approval, steps_json,
                created_at, updated_at, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (task_id, request, status, int(needs_approval),
             json.dumps(steps), now, now, user_id),
        )
        conn.execute(
            """INSERT INTO task_events
               (task_id, user_id, event_type, details_json, created_at)
               VALUES (?, ?, 'task_created', ?, ?)""",
            (task_id, user_id, json.dumps({
                "status": status,
                "requires_approval": needs_approval,
                "request": request,
            }), now),
        )

    return {
        "task_id": task_id, "request": request, "status": status,
        "requires_approval": needs_approval, "steps": steps,
        "created_at": now,
        "note": "This creates a plan only; it does not execute external actions.",
    }


def _task_result(row: sqlite3.Row) -> dict[str, Any]:
    result = dict(row)
    result["requires_approval"] = bool(result["requires_approval"])
    result["steps"] = json.loads(result.pop("steps_json"))
    return result


def get_task(
    task_id: str, db_path: str | None = None, *, user_id: str | None = None
) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        ).fetchone()
        return _task_result(row) if row is not None else None


def approve_task(
    task_id: str, db_path: str | None = None, *, user_id: str | None = None
) -> dict[str, Any]:
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        ).fetchone()
        if row is None:
            raise ValueError("Task not found.")
        if row["status"] != "awaiting_approval":
            raise ValueError(
                f"Task cannot be approved from status: {row['status']}"
            )
        now = _now()
        conn.execute(
            """UPDATE tasks SET status = ?, updated_at = ?
               WHERE id = ? AND user_id = ?""",
            ("approved_for_next_step", now, task_id, user_id),
        )
        updated = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        ).fetchone()
        result = _task_result(updated)
        conn.execute(
            """INSERT INTO task_events
               (task_id, user_id, event_type, details_json, created_at)
               VALUES (?, ?, 'approval_recorded', ?, ?)""",
            (task_id, user_id, json.dumps({
                "status": "approved_for_next_step",
                "external_action_executed": False,
            }), now),
        )

    result["note"] = "Approval recorded only. No external action has been executed."
    return result


def cancel_task(
    task_id: str, db_path: str | None = None, *, user_id: str | None = None
) -> dict[str, Any]:
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("A valid task ID is required.")
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        ).fetchone()
        if row is None:
            return {"cancelled": False, "status": "not_found", "task_id": task_id}
        if row["status"] not in {"planned", "awaiting_approval"}:
            return {
                "cancelled": False,
                "status": "not_cancellable",
                "task_id": task_id,
                "current_task_status": row["status"],
                "reason": "Only planned or awaiting-approval tasks can be cancelled.",
            }
        now = _now()
        conn.execute(
            """UPDATE tasks SET status = 'cancelled', updated_at = ?
               WHERE id = ? AND user_id = ?""",
            (now, task_id, user_id),
        )
        conn.execute(
            """INSERT INTO task_events
               (task_id, user_id, event_type, details_json, created_at)
               VALUES (?, ?, 'task_cancelled', ?, ?)""",
            (task_id, user_id, json.dumps({
                "previous_status": row["status"],
                "status": "cancelled",
                "external_action_executed": False,
            }), now),
        )
    return {
        "cancelled": True,
        "status": "cancelled",
        "task_id": task_id,
        "note": "Task cancelled. No external action was executed.",
    }


def get_task_history(
    limit: int = 20, db_path: str | None = None, *, user_id: str | None = None
) -> list[dict[str, Any]]:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("History limit must be an integer.")
    limit = max(1, min(limit, 100))
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        rows = conn.execute(
            """SELECT id, task_id, event_type, details_json, created_at
               FROM task_events WHERE user_id = ?
               ORDER BY id DESC LIMIT ?""",
            (user_id, limit),
        ).fetchall()
    return [
        {
            "event_id": row["id"],
            "task_id": row["task_id"],
            "event_type": row["event_type"],
            "details": json.loads(row["details_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def remember(
    content: str, category: str = "general", db_path: str | None = None,
    *, user_id: str | None = None
) -> dict[str, Any]:
    content = " ".join((content or "").split())
    category = " ".join((category or "general").split())[:80] or "general"
    if not content:
        raise ValueError("Please provide something to remember.")
    if len(content) > 2000:
        raise ValueError("Memory must be 2,000 characters or fewer.")
    if SECRET_PATTERN.search(content):
        raise ValueError(
            "For safety, do not store passwords, API keys, or access tokens in memory."
        )

    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        cursor = conn.execute(
            """INSERT INTO memories (category, content, created_at, user_id)
               VALUES (?, ?, ?, ?)""",
            (category, content, _now(), user_id),
        )
        memory_id = cursor.lastrowid

    return {"memory_id": memory_id, "category": category, "saved": True}


def recall(
    query: str = "", limit: int = 10, db_path: str | None = None,
    *, user_id: str | None = None
) -> list[dict[str, Any]]:
    query = " ".join((query or "").split())
    limit = max(1, min(int(limit), 25))
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        if query:
            rows = conn.execute(
                """SELECT id, category, content, created_at FROM memories
                   WHERE user_id = ? AND (content LIKE ? OR category LIKE ?)
                   ORDER BY id DESC LIMIT ?""",
                (user_id, f"%{query}%", f"%{query}%", limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT id, category, content, created_at FROM memories
                   WHERE user_id = ? ORDER BY id DESC LIMIT ?""",
                (user_id, limit),
            ).fetchall()
    return [dict(row) for row in rows]




def set_preference(
    key: str, value: str, db_path: str | None = None, *,
    user_id: str | None = None
) -> dict[str, Any]:
    if not isinstance(key, str):
        raise ValueError("Preference key must be text.")
    key = " ".join(key.split()).lower()
    if not key or len(key) > 80:
        raise ValueError("Preference key must contain 1-80 characters.")
    if any(term in key for term in ("password", "token", "secret", "api_key", "credential")):
        raise ValueError("Secret information cannot be stored as a preference.")
    if not isinstance(value, str) or not value.strip() or len(value) > 2000:
        raise ValueError("Preference value must contain 1-2,000 characters.")
    if SECRET_PATTERN.search(value):
        raise ValueError("Secret information cannot be stored as a preference.")

    now = _now()
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        conn.execute(
            """INSERT INTO user_preferences (user_id, key, value, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id, key) DO UPDATE SET
               value = excluded.value, updated_at = excluded.updated_at""",
            (user_id, key, value.strip(), now),
        )
    return {"key": key, "saved": True, "updated_at": now}


def get_preferences(
    key: str = "", db_path: str | None = None, *,
    user_id: str | None = None
) -> list[dict[str, Any]]:
    if not isinstance(key, str):
        raise ValueError("Preference key must be text.")
    key = " ".join(key.split()).lower()
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        if key:
            rows = conn.execute(
                """SELECT key, value, updated_at FROM user_preferences
                   WHERE user_id = ? AND key = ? ORDER BY key""",
                (user_id, key),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT key, value, updated_at FROM user_preferences
                   WHERE user_id = ? ORDER BY key""",
                (user_id,),
            ).fetchall()
    return [dict(row) for row in rows]


def _validate_reminder_datetime(due_at: str) -> str:
    if not isinstance(due_at, str) or len(due_at) > 100:
        raise ValueError("Provide a valid timezone-aware ISO 8601 date and time.")
    try:
        parsed = datetime.fromisoformat(due_at.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("Provide a valid timezone-aware ISO 8601 date and time.") from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("Reminder date and time must include a timezone.")
    return parsed.isoformat()


def create_reminder(
    title: str, due_at: str, note: str = "",
    db_path: str | None = None, *, user_id: str | None = None
) -> dict[str, Any]:
    if not isinstance(title, str) or not isinstance(note, str):
        raise ValueError("Reminder title and note must be text.")
    title = " ".join(title.split())
    note = " ".join(note.split())
    if not title or len(title) > 160:
        raise ValueError("Reminder title must contain 1-160 characters.")
    if len(note) > 1000:
        raise ValueError("Reminder note must be 1,000 characters or fewer.")
    due_at = _validate_reminder_datetime(due_at)
    reminder_id = str(uuid.uuid4())
    now = _now()

    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        conn.execute(
            """INSERT INTO reminders
               (id, user_id, title, due_at, note, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, 'recorded_not_scheduled', ?, ?)""",
            (reminder_id, user_id, title, due_at, note, now, now),
        )
    return {
        "reminder_id": reminder_id,
        "title": title,
        "due_at": due_at,
        "status": "recorded_not_scheduled",
        "note": "Recorded only. No notification has been scheduled.",
    }


def get_reminders(
    limit: int = 25, db_path: str | None = None, *,
    user_id: str | None = None
) -> list[dict[str, Any]]:
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Reminder limit must be a valid integer.") from None
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        rows = conn.execute(
            """SELECT id, title, due_at, note, status, created_at, updated_at
               FROM reminders WHERE user_id = ?
               ORDER BY created_at DESC LIMIT ?""",
            (user_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def update_reminder(
    reminder_id: str, title: str | None = None,
    due_at: str | None = None, note: str | None = None,
    db_path: str | None = None, *, user_id: str | None = None
) -> dict[str, Any]:
    if not isinstance(reminder_id, str) or not reminder_id.strip():
        raise ValueError("A valid reminder ID is required.")
    changes = {}
    if title is not None:
        if not isinstance(title, str):
            raise ValueError("Reminder title must be text.")
        title = " ".join(title.split())
        if not title or len(title) > 160:
            raise ValueError("Reminder title must contain 1-160 characters.")
        changes["title"] = title
    if due_at is not None:
        changes["due_at"] = _validate_reminder_datetime(due_at)
    if note is not None:
        if not isinstance(note, str):
            raise ValueError("Reminder note must be text.")
        note = " ".join(note.split())
        if len(note) > 1000:
            raise ValueError("Reminder note must be 1,000 characters or fewer.")
        changes["note"] = note
    if not changes:
        raise ValueError("Provide at least one reminder field to update.")

    changes["updated_at"] = _now()
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        assignments = ", ".join(f"{field} = ?" for field in changes)
        cursor = conn.execute(
            f"UPDATE reminders SET {assignments} WHERE id = ? AND user_id = ? AND status != 'cancelled'",
            (*changes.values(), reminder_id, user_id),
        )
        if cursor.rowcount == 0:
            return {"updated": False, "reason": "Reminder not found or already cancelled."}
    return {"updated": True, "reminder_id": reminder_id}


def cancel_reminder(
    reminder_id: str, db_path: str | None = None, *,
    user_id: str | None = None
) -> dict[str, Any]:
    if not isinstance(reminder_id, str) or not reminder_id.strip():
        raise ValueError("A valid reminder ID is required.")
    now = _now()
    with _connect(db_path) as conn:
        _require_user(conn, user_id)
        cursor = conn.execute(
            """UPDATE reminders SET status = 'cancelled', updated_at = ?
               WHERE id = ? AND user_id = ? AND status != 'cancelled'""",
            (now, reminder_id, user_id),
        )
    return {
        "cancelled": cursor.rowcount == 1,
        "reminder_id": reminder_id,
        "note": "Record retained in history; no scheduled notification was cancelled.",
    }

def _ensure_profile_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            user_nickname TEXT NOT NULL DEFAULT '',
            ai_nickname TEXT NOT NULL DEFAULT 'AETHER AI',
            token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user'
        )
    """)
    _ensure_user_role_column(conn)


def create_profile(display_name: str,
                   db_path: str | None = None) -> dict[str, Any]:
    """Create a user profile and return its one-time access token."""
    import hashlib
    import secrets

    display_name = " ".join((display_name or "").split())
    if not display_name:
        raise ValueError("Please provide a display name.")
    if len(display_name) > 80:
        raise ValueError("Display name must be 80 characters or fewer.")

    user_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    now = _now()

    with _connect(db_path) as conn:
        _ensure_profile_table(conn)
        conn.execute(
            """
            INSERT INTO users (
                user_id, display_name, user_nickname, ai_nickname,
                token_hash, created_at, updated_at, role
            ) VALUES (?, ?, '', 'AETHER AI', ?, ?, ?, 'user')
            """,
            (user_id, display_name, token_hash, now, now),
        )

    return {
        "user_id": user_id,
        "display_name": display_name,
        "access_token": access_token,
    }


def authenticate_profile(access_token: str,
                         db_path: str | None = None) -> dict[str, Any] | None:
    """Authenticate a profile token without returning the stored hash."""
    import hashlib

    if not isinstance(access_token, str) or not access_token:
        return None

    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()

    with _connect(db_path) as conn:
        _ensure_profile_table(conn)
        row = conn.execute(
            """
            SELECT user_id, display_name, user_nickname,
                   ai_nickname, created_at, updated_at, role
            FROM users WHERE token_hash = ?
            """,
            (token_hash,),
        ).fetchone()

    return dict(row) if row is not None else None


def get_profile(user_id: str,
                db_path: str | None = None) -> dict[str, Any] | None:
    """Retrieve profile details by internal user ID."""
    with _connect(db_path) as conn:
        _ensure_profile_table(conn)
        row = conn.execute(
            """
            SELECT user_id, display_name, user_nickname,
                   ai_nickname, created_at, updated_at, role
            FROM users WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

    return dict(row) if row is not None else None


def update_profile(user_id: str,
                   user_nickname: str | None = None,
                   ai_nickname: str | None = None,
                   db_path: str | None = None) -> dict[str, Any]:
    """Update the nicknames belonging to one internal profile."""
    if user_nickname is None and ai_nickname is None:
        raise ValueError("Provide at least one nickname to update.")

    updates = {}
    for field, value in (
        ("user_nickname", user_nickname),
        ("ai_nickname", ai_nickname),
    ):
        if value is not None:
            if not isinstance(value, str):
                raise ValueError("Nicknames must be strings.")
            value = " ".join(value.split())
            if len(value) > 40:
                raise ValueError("Nicknames must be 40 characters or fewer.")
            updates[field] = value

    with _connect(db_path) as conn:
        _ensure_profile_table(conn)
        row = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            raise ValueError("Profile not found.")

        assignments = ", ".join(f"{field} = ?" for field in updates)
        values = list(updates.values()) + [_now(), user_id]
        conn.execute(
            f"UPDATE users SET {assignments}, updated_at = ? WHERE user_id = ?",
            values,
        )

    return get_profile(user_id, db_path) or {}


def bootstrap_first_admin(
    display_name: str,
    bootstrap_secret: str,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Create the first admin using a trusted local bootstrap secret."""
    import hashlib
    import secrets

    expected = os.environ.get("AETHER_ADMIN_BOOTSTRAP_SECRET", "")
    if (
        not expected
        or not isinstance(bootstrap_secret, str)
        or not secrets.compare_digest(expected, bootstrap_secret)
    ):
        raise ValueError("Invalid or missing admin bootstrap secret.")

    display_name = " ".join((display_name or "").split())
    if not display_name or len(display_name) > 80:
        raise ValueError("Display name must contain 1-80 characters.")

    user_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    now = _now()

    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_profile_table(conn)

        existing = conn.execute(
            "SELECT 1 FROM users WHERE role = 'admin' LIMIT 1"
        ).fetchone()
        if existing:
            raise ValueError("An admin profile already exists.")

        conn.execute(
            """
            INSERT INTO users (
                user_id, display_name, user_nickname, ai_nickname,
                token_hash, created_at, updated_at, role
            ) VALUES (?, ?, '', 'AETHER AI', ?, ?, ?, 'admin')
            """,
            (user_id, display_name, token_hash, now, now),
        )

    return {
        "user_id": user_id,
        "display_name": display_name,
        "role": "admin",
        "access_token": access_token,
    }


def create_profile_as_admin(
    display_name: str,
    actor_user_id: str,
    db_path: str | None = None,
) -> dict[str, Any]:
    """Allow an existing admin to provision a regular user profile."""
    import hashlib
    import secrets

    display_name = " ".join((display_name or "").split())
    if not display_name or len(display_name) > 80:
        raise ValueError("Display name must contain 1-80 characters.")
    if not isinstance(actor_user_id, str) or not actor_user_id.strip():
        raise ValueError("An authenticated admin profile is required.")

    user_id = str(uuid.uuid4())
    access_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(access_token.encode("utf-8")).hexdigest()
    now = _now()

    with _connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        _ensure_profile_table(conn)

        actor = conn.execute(
            "SELECT role FROM users WHERE user_id = ?",
            (actor_user_id,),
        ).fetchone()
        if actor is None or actor["role"] != "admin":
            raise ValueError("Admin privileges are required.")

        conn.execute(
            """
            INSERT INTO users (
                user_id, display_name, user_nickname, ai_nickname,
                token_hash, created_at, updated_at, role
            ) VALUES (?, ?, '', 'AETHER AI', ?, ?, ?, 'user')
            """,
            (user_id, display_name, token_hash, now, now),
        )

    return {
        "user_id": user_id,
        "display_name": display_name,
        "role": "user",
        "access_token": access_token,
    }
