"""
validation.py — task ke required fields khaali to nahi, check karta hai.
Backend isko approve karne se PEHLE call karta hai (main.py mein).
"""

from __future__ import annotations
from typing import List
from .extraction import Task

_VALID_PRIORITIES = {"High", "Medium", "Low"}
_REQUIRED_TEXT_FIELDS = ("task", "assignee", "due_date", "evidence")


def validate_task(task: Task) -> List[str]:
    problems: List[str] = []
    for field_name in _REQUIRED_TEXT_FIELDS:
        value = getattr(task, field_name, "")
        if not value or not str(value).strip():
            problems.append(f"'{field_name}' is empty.")
    if task.priority not in _VALID_PRIORITIES:
        problems.append(f"'priority' must be one of {sorted(_VALID_PRIORITIES)}, got '{task.priority}'.")
    return problems


def is_valid(task: Task) -> bool:
    return len(validate_task(task)) == 0
