import { useEffect, useState } from "react";
import { apiCall } from "./api.js";

const TOOLS = ["Trello", "Notion", "Slack"];

const SAMPLE = `Ahmed will fix the login bug by Friday.
Sara will prepare the presentation by Monday.
Ali will review the project report by Wednesday.`;

function formatMode(mode) {
  if (mode === "ai") return "🤖 AI extraction";
  if (mode === "demo") return "🧩 Demo (rule-based) extraction";
  return "";
}

function toDraft(task) {
  return {
    task: task.task,
    assignee: task.assignee,
    due_date: task.due_date,
    priority: task.priority,
    evidence: task.evidence,
  };
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("authToken") || "");
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(true);
  const [backendOk, setBackendOk] = useState(null);

  const [authMode, setAuthMode] = useState("login");
  const [authUsername, setAuthUsername] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [authError, setAuthError] = useState("");

  const [transcript, setTranscript] = useState("");
  const [useAI, setUseAI] = useState(false);
  const [modeLabel, setModeLabel] = useState("");
  const [extractError, setExtractError] = useState("");

  const [tasks, setTasks] = useState([]);
  const [validation, setValidation] = useState({});
  const [audit, setAudit] = useState([]);
  const [dispatchResults, setDispatchResults] = useState({});
  const [actionError, setActionError] = useState("");

  function logout() {
    localStorage.removeItem("authToken");
    setToken("");
    setUser(null);
    setTasks([]);
    setValidation({});
    setAudit([]);
    setDispatchResults({});
    setModeLabel("");
  }

  // API call with the token. Logs out automatically if the token has expired.
  async function callApi(path, options = {}) {
    try {
      return await apiCall(path, token, options);
    } catch (err) {
      if (err.status === 401) logout();
      throw err;
    }
  }

  async function loadData(tok) {
    const [taskRes, auditRes] = await Promise.all([
      apiCall("/api/tasks", tok),
      apiCall("/api/audit", tok),
    ]);
    setTasks(taskRes.tasks);
    setValidation(taskRes.validation);
    setModeLabel(formatMode(taskRes.mode));
    setAudit(auditRes.log);
  }

  // On page load: check the backend, then load data if the user is logged in.
  useEffect(() => {
    apiCall("/", "")
      .then(() => setBackendOk(true))
      .catch(() => setBackendOk(false));

    if (!token) {
      setChecking(false);
      return;
    }
    apiCall("/api/auth/me", token)
      .then((me) => {
        setUser(me);
        return loadData(token);
      })
      .catch(() => logout())
      .finally(() => setChecking(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function submitAuth() {
    setAuthError("");
    if (!authUsername.trim() || !authPassword) {
      setAuthError("Please enter both username and password.");
      return;
    }
    try {
      const path = authMode === "login" ? "/api/auth/login" : "/api/auth/register";
      const data = await apiCall(path, "", {
        method: "POST",
        body: JSON.stringify({ username: authUsername.trim(), password: authPassword }),
      });
      localStorage.setItem("authToken", data.token);
      setToken(data.token);
      setUser({ username: data.username, role: data.role });
      setAuthPassword("");
      await loadData(data.token);
    } catch (err) {
      setAuthError(err.message);
    }
  }

  async function handleLogout() {
    try {
      await apiCall("/api/auth/logout", token, { method: "POST" });
    } catch (err) {
      // Logs out locally even if the backend is down.
    }
    logout();
  }

  async function handleExtract() {
    setExtractError("");
    if (!transcript.trim()) {
      setExtractError("Please paste a transcript first.");
      return;
    }
    try {
      const data = await callApi("/api/extract", {
        method: "POST",
        body: JSON.stringify({ transcript, use_ai: useAI }),
      });
      setDispatchResults({});
      await loadData(token);
      const base = formatMode(data.mode);
      setModeLabel(data.ai_error ? `${base} — AI error: ${data.ai_error}` : base);
    } catch (err) {
      setExtractError(err.message);
    }
  }

  async function runAction(fn) {
    setActionError("");
    try {
      await fn();
      await loadData(token);
    } catch (err) {
      setActionError(err.message);
    }
  }

  function saveTask(id, patch) {
    return runAction(() =>
      callApi(`/api/tasks/${id}`, { method: "PUT", body: JSON.stringify(patch) })
    );
  }

  function approveTask(id) {
    return runAction(() => callApi(`/api/tasks/${id}/approve`, { method: "POST" }));
  }

  function rejectTask(id) {
    return runAction(() => callApi(`/api/tasks/${id}/reject`, { method: "POST" }));
  }

  function dispatchTask(id, tool) {
    return runAction(async () => {
      const result = await callApi(`/api/tasks/${id}/dispatch/${tool}`, { method: "POST" });
      setDispatchResults((prev) => ({ ...prev, [`${id}:${tool}`]: result }));
    });
  }

  async function handleReset() {
    if (!window.confirm("Reset the session? All tasks will be removed.")) return;
    setDispatchResults({});
    setExtractError("");
    await runAction(() => callApi("/api/reset", { method: "POST" }));
    setModeLabel("");
  }

  const jsonText = JSON.stringify(
    tasks.map((t) => ({
      task: t.task,
      assignee: t.assignee,
      due_date: t.due_date,
      priority: t.priority,
      evidence: t.evidence,
      status: t.status,
    })),
    null,
    2
  );

  return (
    <>
      <header className="app-header">
        <h1>✅ AI Meeting-to-Action-Items Pipeline for SMBs</h1>
        <p className="subtitle">
          Paste a meeting transcript, extract action items, review and approve them,
          then dispatch to Trello, Notion, or Slack.
        </p>
        {backendOk === null && <div className="status-pill status-checking">Checking backend…</div>}
        {backendOk === true && <div className="status-pill status-ok">Backend connected ✓</div>}
        {backendOk === false && <div className="status-pill status-error">Backend NOT reachable</div>}
        {user && (
          <div className="user-bar">
            <span>Logged in as {user.username}</span>
            <button className="btn-secondary btn-small" onClick={handleLogout}>Logout</button>
          </div>
        )}
      </header>

      <main>
        {checking && <p className="hint-text center">Loading…</p>}

        {!checking && !user && (
          <section className="card auth-card">
            <h2>{authMode === "login" ? "Login" : "Register"}</h2>
            <div className="field-grid">
              <div>
                <label>Username</label>
                <input
                  type="text"
                  value={authUsername}
                  onChange={(e) => setAuthUsername(e.target.value)}
                  autoComplete="username"
                />
              </div>
              <div>
                <label>Password</label>
                <input
                  type="password"
                  value={authPassword}
                  onChange={(e) => setAuthPassword(e.target.value)}
                  autoComplete={authMode === "login" ? "current-password" : "new-password"}
                  onKeyDown={(e) => e.key === "Enter" && submitAuth()}
                />
              </div>
            </div>
            {authMode === "register" && (
              <p className="hint-text">Username must be 3 to 30 characters. Password must be at least 6 characters.</p>
            )}
            <div className="row">
              <button className="btn-primary" onClick={submitAuth}>
                {authMode === "login" ? "Login" : "Register"}
              </button>
            </div>
            <p className="hint-text">
              {authMode === "login" ? "Don't have an account?" : "Already have an account?"}{" "}
              <a
                href="#"
                onClick={(e) => {
                  e.preventDefault();
                  setAuthError("");
                  setAuthMode(authMode === "login" ? "register" : "login");
                }}
              >
                {authMode === "login" ? "Register here" : "Login here"}
              </a>
            </p>
            {authError && <p className="error-text">{authError}</p>}
          </section>
        )}

        {user && (
          <>
            <section className="card">
              <h2>1. Meeting Transcript</h2>
              <textarea
                rows={6}
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
                placeholder={SAMPLE}
              />
              <div className="row">
                <button className="btn-secondary" onClick={() => setTranscript(SAMPLE)}>
                  Load sample transcript
                </button>
                <label className="checkbox-label">
                  <input type="checkbox" checked={useAI} onChange={(e) => setUseAI(e.target.checked)} />
                  Use AI extraction (only works if backend has OPENAI_API_KEY set)
                </label>
              </div>
              <button className="btn-primary" onClick={handleExtract}>🔍 Extract Action Items</button>
              {modeLabel && <p className="mode-label">Last run used: {modeLabel}</p>}
              {extractError && <p className="error-text">{extractError}</p>}
            </section>

            <section className="card">
              <h2>2. Review &amp; Approve Tasks</h2>
              {actionError && <p className="error-text">{actionError}</p>}
              {tasks.length === 0 && (
                <p className="empty-hint">No tasks yet. Extract action items from a transcript above.</p>
              )}
              {tasks.map((task) => (
                <TaskCard
                  key={task.id}
                  task={task}
                  problems={validation[task.id] || []}
                  getResult={(tool) => dispatchResults[`${task.id}:${tool}`]}
                  onSave={(patch) => saveTask(task.id, patch)}
                  onApprove={() => approveTask(task.id)}
                  onReject={() => rejectTask(task.id)}
                  onDispatch={(tool) => dispatchTask(task.id, tool)}
                />
              ))}
            </section>

            <section className="card">
              <h2>3. Structured JSON Output</h2>
              <pre className="json-box">{tasks.length ? jsonText : "JSON output will appear here after extraction."}</pre>
            </section>

            <section className="card">
              <h2>4. Dispatch to External Tools (simulated)</h2>
              <p className="hint-text">
                Trello and Notion are still mocked. Slack sends a real message when the webhook is set.
                Only approved tasks can be dispatched.
              </p>
            </section>

            <section className="card">
              <h2>5. Audit Trail</h2>
              {audit.length === 0 && <p className="empty-hint">No activity yet.</p>}
              {audit.length > 0 && (
                <pre className="json-box audit-box">
                  {audit.map((a) => `[${a.time}] ${a.event} — task id: ${a.task_id}`).join("\n")}
                </pre>
              )}
            </section>

            <div className="row">
              <button className="btn-danger" onClick={handleReset}>🗑️ Reset session</button>
            </div>
          </>
        )}
      </main>
    </>
  );
}

function TaskCard({ task, problems, getResult, onSave, onApprove, onReject, onDispatch }) {
  const [draft, setDraft] = useState(toDraft(task));
  useEffect(() => {
    setDraft(toDraft(task));
  }, [task]);

  const locked = task.dispatched_to.length > 0;
  const approved = task.status === "approved";

  function field(name, label, input) {
    return (
      <div>
        <label>{label}</label>
        {input}
      </div>
    );
  }

  return (
    <div className={`task-card task-${task.status}`}>
      <div className="task-header">
        <strong>{task.task || "(empty task)"}</strong>
        <span className="badge">{task.status.toUpperCase()}</span>
      </div>

      <div className="field-grid">
        {field("task", "Task",
          <input value={draft.task} disabled={locked}
            onChange={(e) => setDraft({ ...draft, task: e.target.value })} />)}
        {field("assignee", "Assignee",
          <input value={draft.assignee} disabled={locked}
            onChange={(e) => setDraft({ ...draft, assignee: e.target.value })} />)}
        {field("due_date", "Due date",
          <input value={draft.due_date} disabled={locked}
            onChange={(e) => setDraft({ ...draft, due_date: e.target.value })} />)}
        {field("priority", "Priority",
          <select value={draft.priority} disabled={locked}
            onChange={(e) => setDraft({ ...draft, priority: e.target.value })}>
            <option>High</option>
            <option>Medium</option>
            <option>Low</option>
          </select>)}
      </div>
      <div>
        <label>Evidence (source sentence)</label>
        <input value={draft.evidence} disabled={locked}
          onChange={(e) => setDraft({ ...draft, evidence: e.target.value })} />
      </div>

      {problems.length > 0 ? (
        <p className="error-text">Validation issues: {problems.join("; ")}</p>
      ) : (
        <p className="ok-text">Validation passed — all required fields present.</p>
      )}

      <div className="row">
        <button className="btn-primary" disabled={problems.length > 0 || approved} onClick={onApprove}>
          ✓ Approve
        </button>
        <button className="btn-danger" disabled={locked} onClick={onReject}>
          ✕ Reject
        </button>
        <button className="btn-secondary" disabled={locked} onClick={() => onSave(draft)}>
          💾 Save edits
        </button>
      </div>

      {locked && <p className="hint-text">Already sent to: {task.dispatched_to.join(", ")}</p>}

      {approved && (
        <div className="dispatch-box">
          <p className="hint-text">Send to:</p>
          <div className="row">
            {TOOLS.map((tool) => {
              const done = task.dispatched_to.includes(tool);
              return (
                <button key={tool} className="btn-secondary btn-small" disabled={done}
                  onClick={() => onDispatch(tool)}>
                  {done ? `${tool} ✓` : `Send to ${tool}`}
                </button>
              );
            })}
          </div>
          {TOOLS.map((tool) => {
            const result = getResult(tool);
            if (!result) return null;
            return (
              <div key={tool} className="result-box">
                <strong>{result.message}</strong>
                <pre className="json-box">{JSON.stringify(result.details, null, 2)}</pre>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}