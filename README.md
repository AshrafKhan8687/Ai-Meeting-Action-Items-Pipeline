# AI Meeting-to-Action-Items Pipeline for SMBs

An AI-powered pipeline that converts meeting transcripts into structured, verified action items. A human reviews and approves each task, and approved tasks can be dispatched to external tools such as Slack (Trello and Notion are simulated).

## Features

- **Transcript input** with a built-in sample transcript
- **Task extraction** in two modes:
  - **AI mode** using the Gemini API (optional)
  - **Demo mode** using rule-based pattern matching (always available)
- **Structured output**: task, assignee, due date, priority, and evidence (the source sentence)
- **Date normalization**: weekday deadlines such as "Friday" are converted to `YYYY-MM-DD`
- **Validation**: missing assignee or due date is flagged, and AI evidence that is not found in the transcript is removed
- **Human review**: edit, save, approve, or reject each task. Only approved tasks can be dispatched
- **Dispatch**: Slack webhook (real when configured, simulated otherwise), Trello and Notion (simulated)
- **Audit trail** of every action
- **User accounts**: register, login, logout. Each user sees only their own tasks

## Architecture

```
Meeting Transcript
  -> Extraction (AI or rule-based)
  -> Validation and date normalization
  -> Human review (edit / approve / reject)
  -> SQLite database (per user)
  -> Dispatch (Slack / Trello / Notion)
```

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, SQLite (standard library `sqlite3`)
- **Frontend:** React, Vite
- **AI:** Google Gemini REST API (optional)
- **Security:** PBKDF2-SHA256 password hashing, token-based sessions (7 days)

## Project Structure

```
ai/
├── backend/
│   ├── main.py              # FastAPI app and all API endpoints
│   ├── db.py                # SQLite tables and queries
│   ├── auth.py              # Password hashing and tokens
│   ├── requirements.txt
│   └── core/
│       ├── extraction.py    # Demo (regex) and AI extraction, date normalization
│       ├── validation.py    # Required-field checks
│       └── integrations.py  # Slack, Trello, Notion dispatchers
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.jsx          # UI: login, transcript, tasks, JSON, dispatch, audit
        ├── api.js           # Backend API calls
        ├── main.jsx
        └── styles.css
```

## Setup

### Prerequisites

- Python 3.11 or newer
- Node.js 18 or newer

### 1. Backend

```bash
cd backend
pip install -r requirements.txt
```

Optional environment variables (set them in the same terminal that runs the server):

```powershell
$env:OPENAI_API_KEY="YOUR_GEMINI_API_KEY"     # enables AI mode
$env:OPENAI_MODEL="gemini-3.5-flash"          # Gemini model name
$env:SLACK_WEBHOOK_URL="YOUR_SLACK_WEBHOOK"   # enables real Slack messages
```

Without these variables the app still works in demo mode, and Slack dispatch is simulated.

Start the server:

```bash
uvicorn main:app --reload --port 8000
```

API documentation is available at `http://127.0.0.1:8000/docs`.

### 2. Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in the browser.

## Usage

1. Register a new account (the first account becomes admin), or login.
2. Paste a transcript, or click **Load sample transcript**.
3. Tick **Use AI extraction** if the backend has an API key, then click **Extract Action Items**.
4. Review each task:
   - Fix missing or wrong fields, then **Save edits**.
   - Tasks with validation issues cannot be approved.
   - **Reject** tasks that are not real action items.
5. Click **Approve** on valid tasks, then send them to Slack, Trello, or Notion.
6. Check the **Audit Trail**, or click **Reset session** to clear your tasks.

### Example transcript

```
Ahmed will fix the login bug by Friday.
Sara will prepare the client presentation by Monday, and it is urgent.
Ali should review the project report by Wednesday.
We need to update the client about the delay next week.
```

The last line has no assignee and no date, so it is flagged for review.

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create an account |
| POST | `/api/auth/login` | Login and get a token |
| POST | `/api/auth/logout` | Logout |
| GET | `/api/auth/me` | Current user |
| POST | `/api/extract` | Extract tasks from a transcript |
| GET | `/api/tasks` | List tasks with validation results |
| PUT | `/api/tasks/{id}` | Edit a task |
| POST | `/api/tasks/{id}/approve` | Approve a task |
| POST | `/api/tasks/{id}/reject` | Reject a task |
| POST | `/api/tasks/{id}/dispatch/{tool}` | Send to Slack, Trello, or Notion |
| GET | `/api/audit` | Audit trail |
| POST | `/api/reset` | Clear your tasks |
| GET | `/api/admin/users` | List users (admin only) |

## Known Limitations

- Trello and Notion integrations are simulated. Only Slack can send real messages.
- Demo mode understands simple sentence patterns. It may miss unusual phrasing, which is why AI mode exists.
- Relative dates such as "next week" are not converted. The due date is left empty for the user to fill in.
- Weekday deadlines are resolved to the next occurrence after today.
- Automated tests are not included yet. The app was tested manually in the browser.

## Future Work

- Real Trello and Notion integration through MCP
- Conversion of relative dates such as "next week"
- Transcript file upload and meeting platform exports (Zoom, Google Meet)
- Automated backend tests and evaluation on labeled transcripts
- PostgreSQL for production use

## Author

Ashraf Khan