# AI Meeting-to-Action-Items Pipeline for SMBs

Ab yeh project **do alag hisson** mein hai — jaisa demand tha:

```
meeting-pipeline-v2/
├── backend/            ← Python API server (FastAPI). No UI here.
│   ├── main.py
│   ├── core/
│   │   ├── extraction.py     (demo rule-based + optional AI extraction)
│   │   ├── validation.py
│   │   └── integrations.py   (mocked Trello/Notion/Slack)
│   └── requirements.txt
│
└── frontend/           ← Plain HTML/CSS/JS. No Python here.
    ├── index.html
    ├── style.css
    └── script.js
```

Backend aur Frontend **do alag programs** hain, **do alag terminals**
mein chalte hain, aur sirf HTTP requests (JSON) ke zariye baat karte hain.
Koi Streamlit nahi — yeh asli, standard backend/frontend architecture hai.

---

## Kaise chalayein (step-by-step)

### Terminal 1 — Backend chalao

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Terminal mein yeh dikhna chahiye:
```
Uvicorn running on http://127.0.0.1:8000
```

Yeh terminal **band nahi karni** — jab tak app use karni hai, yeh chalti rehni chahiye.

Check karne ke liye browser mein kholo: `http://127.0.0.1:8000` — agar
`{"status": "Backend is running."}` dikhe to backend theek chal raha hai.
Sab endpoints ki list (Swagger docs): `http://127.0.0.1:8000/docs`

### Terminal 2 / VS Code — Frontend kholo

`frontend/index.html` par **right-click -> "Open with Live Server"**.

Ya koi bhi static server:
```bash
cd frontend
python -m http.server 5500
```
phir browser mein `http://127.0.0.1:5500` kholo.

**Zaroori:** Backend (Terminal 1) chalti rehni chahiye jab frontend use
kar rahe ho — page load hote hi top par "Backend connected ✓" ya
"Backend NOT reachable" dikhega. Agar "NOT reachable" dikhe, matlab
Terminal 1 mein uvicorn nahi chal raha.

---

## App kaise use karein (demo script)

1. "Load sample transcript" button dabao (ya apna transcript paste karo).
2. "🔍 Extract Action Items" dabao — yeh backend ke `/api/extract`
   endpoint ko call karta hai, jo rule-based extraction se 3 tasks
   nikaal kar JSON mein wapas deta hai.
3. Har task ka card editable hai — field badlo, "💾 Save edits" dabao.
   "✅ Approve" ya "❌ Reject" karo. Invalid task (khaali field) Approve
   nahi ho sakta — button disabled rahega.
4. "Structured JSON Output" section mein live JSON dikhega.
5. Approved task ke neeche "Send to Trello / Notion / Slack" buttons
   milenge — yeh **mocked/simulated** hain (koi real account contact
   nahi hota), realistic success response dikhayenge.
6. "Audit Trail" mein har step (Extracted, Edited, Approved, Dispatched)
   history mein dikhta hai.

---

## Backend aur Frontend ek dusre se kaise baat karte hain

Frontend ka `script.js` browser ke andar `fetch()` use karke backend ko
HTTP requests bhejta hai:

| Frontend action        | Backend endpoint                         |
|-------------------------|-------------------------------------------|
| Extract button          | `POST /api/extract`                       |
| Page load / refresh     | `GET  /api/tasks`                         |
| Save edits               | `PUT  /api/tasks/{id}`                    |
| Approve                 | `POST /api/tasks/{id}/approve`            |
| Reject                  | `POST /api/tasks/{id}/reject`             |
| Send to Trello/etc.      | `POST /api/tasks/{id}/dispatch/{tool}`    |
| Audit trail              | `GET  /api/audit`                         |
| Reset                    | `POST /api/reset`                         |

Backend `CORS` middleware use karta hai (`main.py` mein) taake browser
frontend ke origin (`127.0.0.1:5500`) se backend ke origin
(`127.0.0.1:8000`) ko call karne de — normally browser yeh block kar
deta hai agar CORS allow na ho.

---

## Optional: AI extraction (real LLM)

Default mein koi API key nahi chahiye — rule-based "Demo Mode" hamesha
kaam karta hai. Agar real LLM use karna ho:

```bash
export OPENAI_API_KEY="sk-..."
uvicorn main:app --reload --port 8000
```

Frontend mein "Use AI extraction" checkbox tick karo before extracting.
Agar API call fail ho (no key, no internet) to backend automatically
demo mode par wapas chala jata hai — crash nahi hota.

---

## Troubleshooting

- **"Backend NOT reachable"** — Terminal 1 check karo, `uvicorn main:app
  --reload --port 8000` chal raha hona chahiye. Agar band ho gaya ho to
  dobara chalao.
- **`ModuleNotFoundError: No module named 'fastapi'`** — `pip install
  -r requirements.txt` backend folder ke andar se chalao.
- **CORS error browser console mein** — backend restart karo; `main.py`
  mein `CORSMiddleware` allow_origins already `"*"` set hai, is se
  normally fix ho jata hai.
- **Extract karne par kuch nahi hota** — browser console kholo
  (F12 -> Console tab) aur error dekho; zyada tar wajah backend band
  hona hoti hai.
