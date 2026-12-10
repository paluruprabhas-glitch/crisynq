const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

export function getStoredToken(): string | null {
  return localStorage.getItem("crisynq_token");
}

export function setStoredToken(token: string | null) {
  if (token) {
    localStorage.setItem("crisynq_token", token);
  } else {
    localStorage.removeItem("crisynq_token");
  }
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errJson = await res.json();
      if (errJson?.detail) {
        message = typeof errJson.detail === "string" ? errJson.detail : JSON.stringify(errJson.detail);
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(message);
  }

  if (res.status === 204) {
    return {} as T;
  }
  return res.json() as Promise<T>;
}
