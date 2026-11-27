"""
db.py — SQLite database (backend/pipeline.db).
Har table mein user_id hai, taake har user sirf apna data dekh sake.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import List, Optional

from core.extraction import Task

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipeline.db"))
SESSION_DAYS = 7


@contextmanager
def _db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def init_db() -> None:
    with _db() as conn:
        # Purana database (login se pehle wala) ho to tasks wale tables reset ho jate hain.
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()]
        if cols and "user_id" not in cols:
            conn.executescript("DROP TABLE IF EXISTS tasks; DROP TABLE IF EXISTS audit;")

        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                last_mode TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                position INTEGER NOT NULL,
                task TEXT NOT NULL DEFAULT '',
                assignee TEXT NOT NULL DEFAULT '',
                due_date TEXT NOT NULL DEFAULT '',
                priority TEXT NOT NULL DEFAULT 'Medium',
                evidence TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                dispatched_to TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                time TEXT NOT NULL,
                task_id TEXT NOT NULL,
                event TEXT NOT NULL
            );
            """
        )


# ---------------------------------------------------------------- USERS / SESSIONS

def count_users() -> int:
    with _db() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]


def create_user(username: str, password_hash: str, role: str) -> int:
    with _db() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, role, created_at) VALUES (?, ?, ?, ?)",
            (username, password_hash, role, _now()),
        )
        return cur.lastrowid


def get_user_by_username(username: str) -> Optional[dict]:
    with _db() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return dict(row) if row else None


def create_session(token: str, user_id: int) -> None:
    with _db() as conn:
        conn.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)", (token, user_id, _now()))


def get_user_by_token(token: str) -> Optional[dict]:
    cutoff = (datetime.now() - timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds")
    with _db() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.role
            FROM sessions s JOIN users u ON u.id = s.user_id
            WHERE s.token = ? AND s.created_at >= ?
            """,
            (token, cutoff),
        ).fetchone()
    return dict(row) if row else None


def delete_session(token: str) -> None:
    with _db() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def list_all_users() -> List[dict]:
    with _db() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.username, u.role, COUNT(t.id) AS task_count
            FROM users u LEFT JOIN tasks t ON t.user_id = u.id
            GROUP BY u.id ORDER BY u.id
            """
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- TASKS (per user)

def _row_to_task(row: sqlite3.Row) -> Task:
    return Task(
        id=row["id"],
        task=row["task"],
        assignee=row["assignee"],
        due_date=row["due_date"],
        priority=row["priority"],
        evidence=row["evidence"],
        status=row["status"],
        dispatched_to=json.loads(row["dispatched_to"]),
    )


def list_tasks(user_id: int) -> List[Task]:
    with _db() as conn:
        rows = conn.execute("SELECT * FROM tasks WHERE user_id = ? ORDER BY position", (user_id,)).fetchall()
    return [_row_to_task(r) for r in rows]


def get_task(user_id: int, task_id: str) -> Optional[Task]:
    with _db() as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)).fetchone()
    return _row_to_task(row) if row else None


def save_task(user_id: int, task: Task) -> None:
    with _db() as conn:
        conn.execute(
            """
            UPDATE tasks SET task = ?, assignee = ?, due_date = ?, priority = ?,
                             evidence = ?, status = ?, dispatched_to = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                task.task, task.assignee, task.due_date, task.priority,
                task.evidence, task.status, json.dumps(task.dispatched_to),
                task.id, user_id,
            ),
        )


def replace_tasks(user_id: int, tasks: List[Task]) -> None:
    with _db() as conn:
        conn.execute("DELETE FROM tasks WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM audit WHERE user_id = ?", (user_id,))
        for position, t in enumerate(tasks):
            conn.execute(
                """
                INSERT INTO tasks (id, user_id, position, task, assignee, due_date, priority,
                                   evidence, status, dispatched_to)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    t.id, user_id, position, t.task, t.assignee, t.due_date, t.priority,
                    t.evidence, t.status, json.dumps(t.dispatched_to),
                ),
            )


def log_event(user_id: int, task_id: str, event: str) -> None:
    with _db() as conn:
        conn.execute(
            "INSERT INTO audit (user_id, time, task_id, event) VALUES (?, ?, ?, ?)",
            (user_id, datetime.now().strftime("%H:%M:%S"), task_id, event),
        )


def list_audit(user_id: int) -> List[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT time, task_id, event FROM audit WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def set_mode(user_id: int, mode: Optional[str]) -> None:
    with _db() as conn:
        conn.execute("UPDATE users SET last_mode = ? WHERE id = ?", (mode, user_id))


def get_mode(user_id: int) -> Optional[str]:
    with _db() as conn:
        row = conn.execute("SELECT last_mode FROM users WHERE id = ?", (user_id,)).fetchone()
    return row["last_mode"] if row else None


def reset_all(user_id: int) -> None:
    with _db() as conn:
        conn.execute("DELETE FROM tasks WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM audit WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE users SET last_mode = NULL WHERE id = ?", (user_id,))
