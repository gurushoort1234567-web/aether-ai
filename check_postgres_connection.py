"""Non-destructive smoke test for AETHER's Neon/PostgreSQL backend.

Run only after setting DATABASE_URL in the target environment:
    python check_postgres_connection.py

The test creates temporary rows inside a SAVEPOINT and rolls them back.
It never prints the connection URL, username, password, or token.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import sys
import uuid
from datetime import datetime, timezone

from agent_core import _connect


REQUIRED_TABLES = {
    "users",
    "tasks",
    "task_events",
    "memories",
    "user_preferences",
    "reminders",
}


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "").strip()
    if not database_url:
        print("FAIL: DATABASE_URL is not set.")
        return 2
    if not database_url.startswith(("postgresql://", "postgres://")):
        print("FAIL: DATABASE_URL must use a PostgreSQL URL.")
        return 2

    now = datetime.now(timezone.utc).isoformat()
    suffix = uuid.uuid4().hex
    user_id = f"smoke-{suffix}"
    task_id = f"smoke-task-{suffix}"
    reminder_id = f"smoke-reminder-{suffix}"
    token_hash = hashlib.sha256(secrets.token_bytes(32)).hexdigest()

    try:
        with _connect() as conn:
            info = conn.execute(
                """SELECT current_database() AS database_name,
                          current_schema() AS schema_name,
                          current_setting('server_version') AS server_version"""
            ).fetchone()
            table_rows = conn.execute(
                """SELECT table_name FROM information_schema.tables
                   WHERE table_schema = current_schema()
                     AND table_type = 'BASE TABLE'"""
            ).fetchall()
            found_tables = {row["table_name"] for row in table_rows}
            missing = sorted(REQUIRED_TABLES - found_tables)
            if missing:
                print("FAIL: required AETHER tables are missing: " + ", ".join(missing))
                return 1

            conn.execute("SAVEPOINT aether_connection_smoke")
            try:
                conn.execute(
                    """INSERT INTO users
                       (user_id, display_name, user_nickname, ai_nickname,
                        token_hash, created_at, updated_at, role)
                       VALUES (?, ?, '', 'AETHER AI', ?, ?, ?, 'user')""",
                    (user_id, "AETHER connection smoke test", token_hash, now, now),
                )
                conn.execute(
                    """INSERT INTO tasks
                       (id, request, status, requires_approval, steps_json,
                        created_at, updated_at, user_id)
                       VALUES (?, ?, 'planned', 0, '[]', ?, ?, ?)""",
                    (task_id, "temporary database smoke test", now, now, user_id),
                )
                conn.execute(
                    """INSERT INTO task_events
                       (task_id, user_id, event_type, details_json, created_at)
                       VALUES (?, ?, 'smoke_test', '{}', ?)""",
                    (task_id, user_id, now),
                )
                memory = conn.execute(
                    """INSERT INTO memories (category, content, created_at, user_id)
                       VALUES ('smoke', 'temporary test row', ?, ?) RETURNING id""",
                    (now, user_id),
                ).fetchone()
                conn.execute(
                    """INSERT INTO user_preferences (user_id, key, value, updated_at)
                       VALUES (?, 'smoke_test', 'ok', ?)""",
                    (user_id, now),
                )
                conn.execute(
                    """INSERT INTO reminders
                       (id, user_id, title, due_at, note, status, created_at, updated_at)
                       VALUES (?, ?, 'temporary smoke test', ?, '', 
                               'recorded_not_scheduled', ?, ?)""",
                    (reminder_id, user_id, now, now, now),
                )

                checks = {
                    "profile": conn.execute(
                        "SELECT 1 FROM users WHERE user_id = ?", (user_id,)
                    ).fetchone(),
                    "task": conn.execute(
                        "SELECT 1 FROM tasks WHERE id = ? AND user_id = ?",
                        (task_id, user_id),
                    ).fetchone(),
                    "audit event": conn.execute(
                        "SELECT 1 FROM task_events WHERE task_id = ? AND user_id = ?",
                        (task_id, user_id),
                    ).fetchone(),
                    "memory ID": memory and memory["id"],
                    "preference": conn.execute(
                        "SELECT 1 FROM user_preferences WHERE user_id = ? AND key = 'smoke_test'",
                        (user_id,),
                    ).fetchone(),
                    "reminder": conn.execute(
                        "SELECT 1 FROM reminders WHERE id = ? AND user_id = ?",
                        (reminder_id, user_id),
                    ).fetchone(),
                }
                failed = [name for name, result in checks.items() if not result]
                if failed:
                    raise RuntimeError("Smoke checks failed: " + ", ".join(failed))
            finally:
                conn.execute("ROLLBACK TO SAVEPOINT aether_connection_smoke")
                conn.execute("RELEASE SAVEPOINT aether_connection_smoke")

        print("PASS: PostgreSQL connection and AETHER schema verified.")
        print("Database:", info["database_name"])
        print("Schema:", info["schema_name"])
        print("PostgreSQL:", info["server_version"])
        print("AETHER tables:", ", ".join(sorted(REQUIRED_TABLES)))
        print("PASS: temporary profile/task/audit/memory/preference/reminder writes rolled back.")
        print("Credentials were not printed.")
        return 0
    except Exception as exc:
        # Avoid printing exception text: driver errors can include connection details.
        print("FAIL: PostgreSQL smoke test raised " + type(exc).__name__ + ".")
        print("Check the private DATABASE_URL, network access, and database permissions.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
