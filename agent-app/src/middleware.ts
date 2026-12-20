import { NextRequest, NextResponse } from "next/server";
import { jwtVerify, SignJWT } from "jose";
import { getJWTSecret, isCookieSecure } from "@/lib/auth";

const PUBLIC_PATHS = ["/api/auth/login", "/api/auth/refresh", "/api/auth/logout"];
const ADMIN_PATHS = ["/settings", "/api/admin"];

export async function middleware(req: NextRequest) {
  const path = req.nextUrl.pathname;

  if (path.startsWith("/login")) {
    return NextResponse.next();
  }

  if (path.startsWith("/_next/") || path.startsWith("/favicon")) {
    return NextResponse.next();
  }

  if (PUBLIC_PATHS.some((p) => path.startsWith(p))) {
    return NextResponse.next();
  }

  const token =
    req.headers.get("authorization")?.replace("Bearer ", "") ||
    req.cookies.get("access_token")?.value;

  if (!token) {
    return await tryRefreshOrRedirect(req, path);
  }

  try {
    const { payload } = await jwtVerify(token, getJWTSecret());
    return proceed(req, payload.sub as string, (payload.role as string) || "purchaser", path);
  } catch {
    return await tryRefreshOrRedirect(req, path);
  }
}

async function tryRefreshOrRedirect(req: NextRequest, path: string) {
  const refreshToken = req.cookies.get("refresh_token")?.value;
  if (!refreshToken) {
    if (path.startsWith("/api/")) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    return NextResponse.redirect(new URL("/login", req.url));
  }

  try {
    const { payload } = await jwtVerify(refreshToken, getJWTSecret());
    const sub = payload.sub as string;
    const role = (payload.role as string) || "purchaser";
    if (!payload.role) {
      console.warn(`refresh token missing role for user ${sub}, defaulting to purchaser`);
    }

    const newAccessToken = await new SignJWT({ sub, role })
      .setProtectedHeader({ alg: "HS256" })
      .setExpirationTime("1h")
      .sign(getJWTSecret());

    const resp = proceed(req, sub, role, path);
    resp.cookies.set("access_token", newAccessToken, {
      httpOnly: true,
      secure: isCookieSecure(),
      sameSite: "lax",
      maxAge: 3600,
    });
    return resp;
  } catch {
    if (path.startsWith("/api/")) {
      return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
    }
    return NextResponse.redirect(new URL("/login", req.url));
  }
}

function proceed(req: NextRequest, userId: string, role: string, path: string) {
  // Allow purchaser role to access dashboard (read-only monitoring)
  const isDashboard = path.startsWith("/api/admin/dashboard") || path.startsWith("/data");
  if (ADMIN_PATHS.some((p) => path.startsWith(p)) && role === "purchaser" && !isDashboard) {
    if (path.startsWith("/api/")) {
      return NextResponse.json({ error: "Forbidden" }, { status: 403 });
    }
    return NextResponse.redirect(new URL("/chat", req.url));
  }

  const headers = new Headers(req.headers);
  headers.set("x-user-id", userId);
  headers.set("x-user-role", role);
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};


