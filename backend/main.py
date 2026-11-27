"""
========================================================================
main.py — BACKEND (FastAPI) + SQLite + login
========================================================================
RUN:
    cd backend
    uvicorn main:app --reload --port 8000
Swagger docs: http://127.0.0.1:8000/docs
========================================================================
"""

from __future__ import annotations

import os
import sqlite3
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from auth import hash_password, verify_password, new_token
from core import extraction as extraction_module
from core.extraction import extract_tasks, Task
from core.validation import validate_task
from core.integrations import DISPATCHERS
from db import (
    init_db,
    count_users,
    create_user,
    get_user_by_username,
    create_session,
    get_user_by_token,
    delete_session,
    list_all_users,
    list_tasks,
    get_task,
    save_task,
    replace_tasks,
    log_event,
    list_audit,
    set_mode,
    get_mode,
    reset_all,
)

app = FastAPI(title="AI Meeting-to-Action-Items Pipeline — Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


# ==========================================================================
# REQUEST MODELS
# ==========================================================================

class AuthRequest(BaseModel):
    username: str = Field(min_length=3, max_length=30)
    password: str = Field(min_length=6, max_length=100)


class ExtractRequest(BaseModel):
    transcript: str
    use_ai: bool = False


class TaskUpdateRequest(BaseModel):
    task: Optional[str] = None
    assignee: Optional[str] = None
    due_date: Optional[str] = None
    priority: Optional[str] = None
    evidence: Optional[str] = None


# ==========================================================================
# LOGIN HELPERS
# ==========================================================================

def _bearer(authorization: Optional[str]) -> str:
    if authorization and authorization.startswith("Bearer "):
        return authorization[7:].strip()
    return ""


def current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """Har protected endpoint isko Depends karta hai. Token nahi to 401."""
    token = _bearer(authorization)
    user = get_user_by_token(token) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="Please log in first.")
    return user


def _new_session(user_id: int) -> str:
    token = new_token()
    create_session(token, user_id)
    return token


def _require_task(user_id: int, task_id: str) -> Task:
    task = get_task(user_id, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return task


# ==========================================================================
# AUTH ENDPOINTS
# ==========================================================================

@app.post("/api/auth/register")
def api_register(body: AuthRequest):
    """Pehla user admin banta hai, baaqi sab normal user."""
    username = body.username.strip()
    if get_user_by_username(username):
        raise HTTPException(status_code=400, detail="Username already taken.")

    role = "admin" if count_users() == 0 else "user"
    try:
        user_id = create_user(username, hash_password(body.password), role)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="Username already taken.")

    return {"token": _new_session(user_id), "username": username, "role": role}


@app.post("/api/auth/login")
def api_login(body: AuthRequest):
    row = get_user_by_username(body.username.strip())
    if row is None or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Wrong username or password.")

    return {"token": _new_session(row["id"]), "username": row["username"], "role": row["role"]}


@app.post("/api/auth/logout")
def api_logout(authorization: Optional[str] = Header(default=None)):
    token = _bearer(authorization)
    if token:
        delete_session(token)
    return {"status": "logged out"}


@app.get("/api/auth/me")
def api_me(user: dict = Depends(current_user)):
    return {"username": user["username"], "role": user["role"]}


@app.get("/api/admin/users")
def api_admin_users(user: dict = Depends(current_user)):
    """Sirf admin dekh sakta hai: kaun se users hain aur kitne tasks hain."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only admin can view this.")
    return {"users": list_all_users()}


# ==========================================================================
# EXTRACT
# ==========================================================================

@app.post("/api/extract")
def api_extract(body: ExtractRequest, user: dict = Depends(current_user)):
    if not body.transcript.strip():
        raise HTTPException(status_code=400, detail="Transcript is empty.")

    new_tasks, mode_used = extract_tasks(body.transcript, prefer_ai=body.use_ai)
    replace_tasks(user["id"], new_tasks)
    set_mode(user["id"], mode_used)
    for t in new_tasks:
        log_event(user["id"], t.id, "Extracted")

    ai_error = extraction_module.LAST_AI_ERROR if (body.use_ai and mode_used == "demo") else None
    return {"mode": mode_used, "ai_error": ai_error, "tasks": [t.to_dict() for t in new_tasks]}


# ==========================================================================
# LIST / EDIT / APPROVE / REJECT
# ==========================================================================

@app.get("/api/tasks")
def api_list_tasks(user: dict = Depends(current_user)):
    tasks = list_tasks(user["id"])
    return {
        "mode": get_mode(user["id"]),
        "tasks": [t.to_dict() for t in tasks],
        "validation": {t.id: validate_task(t) for t in tasks},
    }


@app.put("/api/tasks/{task_id}")
def api_update_task(task_id: str, body: TaskUpdateRequest, user: dict = Depends(current_user)):
    task = _require_task(user["id"], task_id)

    if task.dispatched_to:
        raise HTTPException(
            status_code=409,
            detail=f"Task already sent to {', '.join(task.dispatched_to)}. It cannot be edited.",
        )

    was_approved = task.status == "approved"

    if body.task is not None:
        task.task = body.task
    if body.assignee is not None:
        task.assignee = body.assignee
    if body.due_date is not None:
        task.due_date = body.due_date
    if body.priority is not None:
        task.priority = body.priority
    if body.evidence is not None:
        task.evidence = body.evidence

    if was_approved:
        task.status = "pending"
        log_event(user["id"], task.id, "Edited (approval reset, needs re-approval)")
    else:
        log_event(user["id"], task.id, "Edited")

    save_task(user["id"], task)
    return {"task": task.to_dict(), "validation": validate_task(task)}


@app.post("/api/tasks/{task_id}/approve")
def api_approve_task(task_id: str, user: dict = Depends(current_user)):
    task = _require_task(user["id"], task_id)
    if task.status == "approved":
        raise HTTPException(status_code=400, detail="Task is already approved.")

    problems = validate_task(task)
    if problems:
        raise HTTPException(
            status_code=400,
            detail={"message": "Cannot approve, validation failed.", "problems": problems},
        )

    task.status = "approved"
    save_task(user["id"], task)
    log_event(user["id"], task.id, "Approved")
    return {"task": task.to_dict()}


@app.post("/api/tasks/{task_id}/reject")
def api_reject_task(task_id: str, user: dict = Depends(current_user)):
    task = _require_task(user["id"], task_id)
    if task.dispatched_to:
        raise HTTPException(
            status_code=409,
            detail=f"Task already sent to {', '.join(task.dispatched_to)}. It cannot be rejected now.",
        )

    task.status = "rejected"
    save_task(user["id"], task)
    log_event(user["id"], task.id, "Rejected")
    return {"task": task.to_dict()}


# ==========================================================================
# DISPATCH (abhi mock; Phase 5 mein real hoga)
# ==========================================================================

@app.post("/api/tasks/{task_id}/dispatch/{tool}")
def api_dispatch_task(task_id: str, tool: str, user: dict = Depends(current_user)):
    task = _require_task(user["id"], task_id)

    if task.status != "approved":
        raise HTTPException(status_code=400, detail="Only approved tasks can be dispatched.")
    if tool not in DISPATCHERS:
        raise HTTPException(status_code=400, detail=f"Unknown tool '{tool}'. Use Trello, Notion, or Slack.")
    if tool in task.dispatched_to:
        raise HTTPException(status_code=409, detail=f"Task was already sent to {tool}. Duplicate blocked.")

    try:
        result = DISPATCHERS[tool](task)
    except Exception as exc:
        log_event(user["id"], task.id, f"Dispatch to {tool} FAILED: {exc}")
        raise HTTPException(status_code=502, detail=f"Dispatch to {tool} failed: {exc}")

    task.dispatched_to.append(tool)
    save_task(user["id"], task)
    log_event(user["id"], task.id, f"Dispatched to {tool} (simulated)")
    return result


# ==========================================================================
# AUDIT + RESET
# ==========================================================================

@app.get("/api/audit")
def api_audit_log(user: dict = Depends(current_user)):
    return {"log": list_audit(user["id"])}


@app.post("/api/reset")
def api_reset(user: dict = Depends(current_user)):
    reset_all(user["id"])
    return {"status": "reset"}


@app.get("/api/ai-check")
def api_ai_check():
    """
    Browser mein http://127.0.0.1:8000/api/ai-check kholein.
    AI ka asli error dikhata hai. API key kabhi nahi dikhata.
    """
    result = extraction_module.extract_tasks_ai("Ahmed will fix the login bug by Friday.")
    return {
        "key_set": bool(os.environ.get("OPENAI_API_KEY")),
        "base_url": os.environ.get("OPENAI_BASE_URL", "(not set)"),
        "model": os.environ.get("OPENAI_MODEL", "(not set, default gpt-4o-mini)"),
        "ai_worked": result is not None,
        "tasks_found": len(result) if result else 0,
        "error": extraction_module.LAST_AI_ERROR,
    }


@app.get("/")
def root():
    """Login ki zaroorat nahi, sirf check ke liye."""
    return {
        "status": "Backend is running.",
        "docs": "/docs",
        "note": "Open the frontend/index.html separately (e.g. via Live Server) to use the app.",
    }
