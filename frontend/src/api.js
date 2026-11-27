// Backend ka address. Agar kabhi badalna ho to .env file mein VITE_BACKEND_URL set karein.
export const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "http://127.0.0.1:8000";

// Har API call yahan se hoti hai. Token ho to Authorization header khud lag jata hai.
export async function apiCall(path, token, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;

  const response = await fetch(BACKEND_URL + path, { ...options, headers });
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    let message = (data.detail && data.detail.message) || data.detail || "Request failed.";
    if (data.detail && Array.isArray(data.detail.problems)) {
      message += " " + data.detail.problems.join("; ");
    }
    if (Array.isArray(message)) {
      message = message.map((d) => d.msg).join("; ");
    } else if (typeof message !== "string") {
      message = JSON.stringify(message);
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return data;
}
