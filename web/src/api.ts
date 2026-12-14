export interface User {
  username: string;
  employee_code: string;
  employee_name: string;
  role: string;
  phone: string | null;
}
export interface AuthResponse { authenticated: boolean; user: User; permissions: string[]; csrf_cookie_name?: string; }
interface ApiErrorBody { detail?: string; }

let csrfCookieName = "bookstore_csrf";

function readCookie(name: string): string | null {
  const prefix = encodeURIComponent(name) + "=";
  const item = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : null;
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(typeof FormData !== "undefined" && init.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  const method = (init.method || "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = readCookie(csrfCookieName);
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  let response: Response;
  try {
    response = await fetch(path, { ...init, method, headers, credentials: "include" });
  } catch {
    throw new Error("Không thể kết nối backend. Hãy kiểm tra FastAPI và thử lại.");
  }
  const payload = await response.json().catch(() => ({})) as ApiErrorBody & T;
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/api/v1/auth/") && typeof window !== "undefined") {
      window.dispatchEvent(new Event("bookstore:session-expired"));
    }
    const error = new Error(typeof payload.detail === "string" ? payload.detail : "Yêu cầu thất bại (" + response.status + ").") as Error & { status?: number };
    error.status = response.status;
    throw error;
  }
  return payload;
}

function rememberCsrfCookieName(result: AuthResponse): AuthResponse {
  if (result.csrf_cookie_name?.trim()) csrfCookieName = result.csrf_cookie_name;
  return result;
}

export const api = {
  login: async (username: string, password: string) => rememberCsrfCookieName(await apiRequest<AuthResponse>("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ username, password }) })),
  me: async () => rememberCsrfCookieName(await apiRequest<AuthResponse>("/api/v1/auth/me")),
  logout: () => apiRequest<{ authenticated: false }>("/api/v1/auth/logout", { method: "POST" }),
  changePassword: (current_password: string, new_password: string, confirm_password: string) => apiRequest<{ changed: true; message: string }>("/api/v1/auth/change-password", { method: "POST", body: JSON.stringify({ current_password, new_password, confirm_password }) }),
};
