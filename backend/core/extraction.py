"""
========================================================================
extraction.py — Transcript se tasks nikalne ka ASLI LOGIC (AI ka dimagh)
========================================================================
Yeh file backend ke andar hai — frontend ko iske andar ki koi detail
maloom nahi hoti, frontend sirf API call karta hai aur JSON jawab leta hai.

DO MODES:
1) DEMO MODE  -> Regex (pattern matching) se tasks nikalta hai. Bina API
   key/internet ke chalta hai. Yeh hamesha available rehta hai.
2) AI MODE    -> Agar OPENAI_API_KEY environment variable set hai, to
   asli LLM se tasks nikalwata hai. Fail ho to demo mode par wapas.
========================================================================
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import urllib.error
import urllib.request
import traceback
import uuid
from dataclasses import dataclass, field, asdict
from typing import List, Optional


# ==========================================================================
# DATA MODEL
# ==========================================================================

@dataclass
class Task:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    task: str = ""
    assignee: str = ""
    due_date: str = ""
    priority: str = "Medium"
    evidence: str = ""
    status: str = "pending"          # pending -> approved / rejected
    dispatched_to: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        """Poora object dictionary mein — API responses ke liye (sab fields)."""
        return asdict(self)

    def to_json_dict(self) -> dict:
        """Sirf woh 5 fields jo assignment ne 'structured JSON output' ke liye manga tha."""
        return {
            "task": self.task,
            "assignee": self.assignee,
            "due_date": self.due_date,
            "priority": self.priority,
            "evidence": self.evidence,
        }


# ==========================================================================
# PART A: DEMO MODE (regex-based, no API key needed)
# ==========================================================================

_MODAL = r"(?:will|needs?\s+to|should|has\s+to|is\s+going\s+to|must)"

# Naam: sirf capital letter se shuru hone wala lafz (case-sensitive rakha hai
# taake "meeting will" jaise lines mein "meeting" naam na ban jaye).
_NAME = r"[A-Z][a-z]+"

# "Ahmed will fix the login bug by Friday."
_ASSIGNED_PATTERN = re.compile(  # search() use hota hai, is liye ^ nahi
    rf"\b(?P<assignee>{_NAME})\s+{_MODAL}\s+"
    r"(?P<action>.+?)"
    r"(?:\s+(?:by|before)\s+(?P<deadline>[^.!?,;]+?))?"
    r"\s*(?:[,;].*)?[.!?]?$"
)

# "Everyone should submit the report by Monday." (naam nahi hai)
_UNASSIGNED_PATTERN = re.compile(
    rf"^(?:\S+\s+)*?{_MODAL}\s+"
    r"(?P<action>.+?)"
    r"(?:\s+(?:by|before)\s+(?P<deadline>[^.!?,;]+?))?"
    r"\s*(?:[,;].*)?[.!?]?$",
    re.IGNORECASE,
)

# Yeh lafz naam ki jagah aaye to woh assignee nahi hain
_NOT_A_NAME = {
    "the", "we", "i", "you", "they", "it", "this", "that", "there", "everyone",
    "someone", "somebody", "team", "meeting", "all", "anyone", "nobody", "ok",
}

_HIGH_PRIORITY_HINTS = ("urgent", "asap", "critical", "immediately", "bug", "blocker", "outage")
_LOW_PRIORITY_HINTS = ("when possible", "no rush", "eventually", "low priority", "nice to have")

# Ek sentence mein do log ho sakte hain: "X will ... by Friday and Y will ... by Monday"
_CLAUSE_SPLIT = re.compile(rf"\s+and\s+(?=[A-Z][a-z]+\s+{_MODAL}\s)")


_WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalize_due_date(text: str, today: Optional[_dt.date] = None) -> str:
    """
    Deadline ko YYYY-MM-DD mein badalta hai.
    'Friday' -> agla Friday (aaj ke baad). 'today', 'tomorrow' bhi handle hote hain.
    Jo samajh na aaye (jaise 'next week') us ke liye khaali string, taake user khud date likhe.
    """
    value = (text or "").strip().lower().rstrip(".")
    if not value:
        return ""
    if _ISO_DATE.match(value):
        return value
    today = today or _dt.date.today()
    if value == "today":
        return today.isoformat()
    if value == "tomorrow":
        return (today + _dt.timedelta(days=1)).isoformat()
    words = value.split()
    if len(words) == 2 and words[0] in ("next", "this"):
        words = words[1:]
    if len(words) == 1 and words[0] in _WEEKDAYS:
        ahead = (_WEEKDAYS[words[0]] - today.weekday()) % 7 or 7  # 0 ho to agle hafte
        return (today + _dt.timedelta(days=ahead)).isoformat()
    return ""


def _split_sentences(transcript: str) -> List[str]:
    text = re.sub(r"\s+", " ", transcript.strip())
    raw_sentences = re.split(r"(?<=[.!?])\s+", text)
    result: List[str] = []
    for sentence in raw_sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        # "X will A by Friday and Y will B by Monday" ko do clauses mein todo
        result.extend(part.strip() for part in _CLAUSE_SPLIT.split(sentence) if part.strip())
    return result


def _guess_priority(sentence: str) -> str:
    lowered = sentence.lower()
    if any(hint in lowered for hint in _HIGH_PRIORITY_HINTS):
        return "High"
    if any(hint in lowered for hint in _LOW_PRIORITY_HINTS):
        return "Low"
    return "Medium"


def _clean_action(action: str) -> str:
    action = action.strip().rstrip(".")
    if not action:
        return action
    return action[0].upper() + action[1:]


def _is_real_action(action: str) -> bool:
    # "be", "ok" jaise ek lafz wale actions asal kaam nahi hote
    return len(action.split()) >= 2


def extract_tasks_demo(transcript: str) -> List[Task]:
    """
    Sentence-by-sentence regex match karke Task objects banata hai.
    Ab deadline na ho to bhi task bante hain (due_date khaali), taake
    woh gayab na ho — validation baad mein user ko batati hai.
    """
    tasks: List[Task] = []
    for sentence in _split_sentences(transcript):
        assignee = ""
        match = _ASSIGNED_PATTERN.search(sentence)
        if match and match.group("assignee").lower() not in _NOT_A_NAME:
            assignee = match.group("assignee").strip()
        else:
            match = _UNASSIGNED_PATTERN.search(sentence)
        if not match:
            continue

        action = _clean_action(match.group("action"))
        if not _is_real_action(action):
            continue

        deadline = (match.group("deadline") or "").strip().rstrip(".")
        tasks.append(
            Task(
                task=action,
                assignee=assignee,
                due_date=normalize_due_date(deadline),
                priority=_guess_priority(sentence),
                evidence=sentence.strip(),
            )
        )
    return tasks


# ==========================================================================
# PART B: AI MODE (optional)
# ==========================================================================

LAST_AI_ERROR: Optional[str] = None  # AI fail hone ka asli reason yahan save hota hai

_SYSTEM_PROMPT = """You extract action items from meeting transcripts.
Return ONLY a JSON array. Each element must have exactly these fields:
task (string, short imperative phrase), assignee (string), due_date (string,
copy the deadline phrase used in the transcript, e.g. "Friday"), priority
(one of "High", "Medium", "Low"), evidence (verbatim sentence from the
transcript that this task was extracted from). Do not include any text
outside the JSON array."""


def _parse_ai_items(raw_text: str) -> List[dict]:
    """
    AI ka jawab parse karta hai. Gemini kabhi array ki jagah
    {"tasks": [...]} jaisa object bhi bhej deta hai, is liye dono handle hote hain.
    """
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip())
    data = json.loads(content)
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        if not lists:
            raise ValueError(f"AI ne object bheja jisme list nahi mili: {content[:200]}")
        data = lists[0]
    if not isinstance(data, list):
        raise ValueError(f"AI ka jawab list nahi tha: {content[:200]}")
    return [item for item in data if isinstance(item, dict)]


_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def _call_gemini_rest(transcript: str) -> str:
    """
    Gemini ko seedha REST API se call karta hai (openai library ke bina).
    Key OPENAI_API_KEY variable se aati hai, model OPENAI_MODEL se.
    """
    api_key = os.environ["OPENAI_API_KEY"]
    model = os.environ.get("OPENAI_MODEL", "gemini-3.8-flash").replace("models/", "")
    body = {
        "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": transcript}]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        _GEMINI_URL.format(model=model),
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}: {detail}")
    return data["candidates"][0]["content"]["parts"][0]["text"]


# AI kabhi "Unassigned", "N/A" jaise placeholder bhej deta hai. Ye sab khaali maane jayenge.
_NO_VALUE = {"", "unassigned", "none", "n/a", "na", "tbd", "unknown", "not specified", "not mentioned", "null", "-"}


def _clean_value(value) -> str:
    text = str(value or "").strip()
    return "" if text.lower() in _NO_VALUE else text


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _evidence_in_transcript(evidence: str, transcript: str) -> bool:
    """AI ki evidence line transcript mein hai ya nahi. Nahi to woh AI ne bana di hogi."""
    if not evidence:
        return False
    return _normalize_text(evidence).rstrip(".") in _normalize_text(transcript)


def _api_key_available() -> bool:
    return bool(os.environ.get("OPENAI_API_KEY"))


def extract_tasks_ai(transcript: str) -> Optional[List[Task]]:
    global LAST_AI_ERROR
    if not _api_key_available():
        LAST_AI_ERROR = "OPENAI_API_KEY is not set in this terminal."
        return None
    try:
        raw_items = _parse_ai_items(_call_gemini_rest(transcript))

        tasks = []
        for item in raw_items:
            evidence = _clean_value(item.get("evidence"))
            if not _evidence_in_transcript(evidence, transcript):
                evidence = ""  # validation isay "empty" dikhayega, user dekh kar theek karega
            tasks.append(
                Task(
                    task=str(item.get("task", "")).strip(),
                    assignee=_clean_value(item.get("assignee")),
                    due_date=normalize_due_date(_clean_value(item.get("due_date"))),
                    priority=str(item.get("priority", "Medium")).strip().title() or "Medium",
                    evidence=evidence,
                )
            )
        LAST_AI_ERROR = None
        return tasks
    except Exception as exc:
        LAST_AI_ERROR = f"{type(exc).__name__}: {exc}"
        return None


def extract_tasks(transcript: str, prefer_ai: bool = False) -> tuple[List[Task], str]:
    """Main entry point — backend/main.py isko call karta hai."""
    if prefer_ai and _api_key_available():
        ai_tasks = extract_tasks_ai(transcript)
        if ai_tasks is not None:
            return ai_tasks, "ai"
    return extract_tasks_demo(transcript), "demo"