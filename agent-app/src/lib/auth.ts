export function getJWTSecret(): Uint8Array {
  const secret = process.env.JWT_SECRET;
  if (!secret) {
    if (process.env.NODE_ENV === "production") {
      throw new Error("JWT_SECRET environment variable is required in production");
    }
    return new TextEncoder().encode("dev-secret-change-me");
  }
  return new TextEncoder().encode(secret);
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("access_token");
}

export function setToken(token: string) {
  localStorage.setItem("access_token", token);
}

export function clearToken() {
  localStorage.removeItem("access_token");
}

export async function getUser(): Promise<{ id: string; username: string; displayName: string; role: string } | null> {
  const token = getToken();
  if (!token) return null;
  try {
    const resp = await fetch("/api/auth/me", {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!resp.ok) return null;
    return await resp.json();
  } catch {
    return null;
  }
}

export function setUserInfo(user: { id: string; username: string; displayName: string; role: string }) {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem("user_info", JSON.stringify(user));
  } catch { /* ignore */ }
}

export function getUserInfo(): { id: string; username: string; displayName: string; role: string } | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("user_info");
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

export function getUserRole(): string | null {
  return getUserInfo()?.role || null;
}

export function clearUserInfo() {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem("user_info");
  } catch { /* ignore */ }
}

export function isCookieSecure(): boolean {
  const val = process.env.COOKIE_SECURE;
  if (val !== undefined) return val !== "false";
  return process.env.NODE_ENV === "production";
}
