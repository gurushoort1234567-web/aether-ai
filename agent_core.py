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


@contextmanager
def _connect(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a database connection and always close it after the operation."""
    path = db_path or DEFAULT_DB
    if path != ":memory:":
        Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    request TEXT NOT NULL,
                    status TEXT NOT NULL,
                    requires_approval INTEGER NOT NULL,
                    steps_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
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


def plan_task(request: str, db_path: str | None = None) -> dict[str, Any]:
    request = " ".join((request or "").split())
    if not request:
        raise ValueError("Please provide a task description.")
    if len(request) > 4000:
        raise ValueError("Task description must be 4,000 characters or fewer.")

    lowered = request.lower()
    needs_approval = any(term in lowered for term in APPROVAL_TERMS)
    task_id = str(uuid.uuid4())
    status = "awaiting_approval" if needs_approval else "planned"
    steps = _steps_for(request)
    now = _now()

    with _connect(db_path) as conn:
        conn.execute(
            "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?, ?)",
            (task_id, request, status, int(needs_approval),
             json.dumps(steps), now, now),
        )

    return {
        "task_id": task_id,
        "request": request,
        "status": status,
        "requires_approval": needs_approval,
        "steps": steps,
        "created_at": now,
        "note": "This creates a plan only; it does not execute external actions.",
    }


def get_task(task_id: str, db_path: str | None = None) -> dict[str, Any] | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        return None
    result = dict(row)
    result["requires_approval"] = bool(result["requires_approval"])
    result["steps"] = json.loads(result.pop("steps_json"))
    return result


def approve_task(task_id: str, db_path: str | None = None) -> dict[str, Any]:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise ValueError("Task not found.")
        if row["status"] != "awaiting_approval":
            raise ValueError(f"Task cannot be approved from status: {row['status']}")
        now = _now()
        conn.execute(
            "UPDATE tasks SET status = ?, updated_at = ? WHERE id = ?",
            ("approved_for_next_step", now, task_id),
        )
    result = get_task(task_id, db_path)
    result["note"] = "Approval recorded only. No external action has been executed."
    return result


def remember(content: str, category: str = "general",
             db_path: str | None = None) -> dict[str, Any]:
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
        cursor = conn.execute(
            "INSERT INTO memories (category, content, created_at) VALUES (?, ?, ?)",
            (category, content, _now()),
        )
        memory_id = cursor.lastrowid
    return {"memory_id": memory_id, "category": category, "saved": True}


def recall(query: str = "", limit: int = 10,
           db_path: str | None = None) -> list[dict[str, Any]]:
    query = " ".join((query or "").split())
    limit = max(1, min(int(limit), 25))
    with _connect(db_path) as conn:
        if query:
            rows = conn.execute(
                "SELECT id, category, content, created_at FROM memories "
                "WHERE content LIKE ? OR category LIKE ? ORDER BY id DESC LIMIT ?",
                (f"%{query}%", f"%{query}%", limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, category, content, created_at FROM memories "
                "ORDER BY id DESC LIMIT ?", (limit,),
            ).fetchall()
    return [dict(row) for row in rows]
