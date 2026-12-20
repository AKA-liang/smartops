import { NextRequest, NextResponse } from "next/server";
import { jwtVerify, SignJWT } from "jose";
import { getJWTSecret, isCookieSecure } from "@/lib/auth";
import { prisma } from "@/lib/prisma";

/**
 * Explicit token refresh endpoint.
 * Only needed for SPA scenarios where credentials: "omit" prevents
 * cookie-based auto-refresh. Normal usage: middleware's tryRefreshOrRedirect()
 * handles refresh transparently via httpOnly cookies.
 */
export async function POST(req: NextRequest) {
  const refreshToken = req.cookies.get("refresh_token")?.value;
  if (!refreshToken) {
    return NextResponse.json({ error: "No refresh token" }, { status: 401 });
  }

  try {
    const { payload } = await jwtVerify(refreshToken, getJWTSecret());
    const userId = payload.sub as string;

    const user = await prisma.user.findUnique({ where: { id: BigInt(userId) } });
    if (!user) {
      return NextResponse.json({ error: "User not found" }, { status: 401 });
    }

    const accessToken = await new SignJWT({ sub: String(user.id), role: user.role })
      .setProtectedHeader({ alg: "HS256" })
      .setExpirationTime("1h")
      .sign(getJWTSecret());

    const resp = NextResponse.json({ accessToken });
    resp.cookies.set("access_token", accessToken, {
      httpOnly: true,
      secure: isCookieSecure(),
      sameSite: "lax",
      maxAge: 3600,
    });
    return resp;
  } catch {
    return NextResponse.json({ error: "Invalid refresh token" }, { status: 401 });
  }
}
