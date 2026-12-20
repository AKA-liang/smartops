import { NextRequest, NextResponse } from "next/server";
import { SignJWT } from "jose";
import { compare } from "bcryptjs";
import { getJWTSecret, isCookieSecure } from "@/lib/auth";
import { prisma } from "@/lib/prisma";

export async function POST(req: NextRequest) {
  const { username, password } = await req.json();

  const user = await prisma.user.findUnique({ where: { username } });
  if (!user) {
    return NextResponse.json({ error: "用户名或密码错误" }, { status: 401 });
  }

  const valid = await compare(password, user.passwordHash);
  if (!valid) {
    return NextResponse.json({ error: "用户名或密码错误" }, { status: 401 });
  }

  const accessToken = await new SignJWT({ sub: String(user.id), role: user.role })
    .setProtectedHeader({ alg: "HS256" })
    .setExpirationTime("1h")
    .sign(getJWTSecret());

  const refreshToken = await new SignJWT({ sub: String(user.id), role: user.role })
    .setProtectedHeader({ alg: "HS256" })
    .setExpirationTime("7d")
    .sign(getJWTSecret());

  const resp = NextResponse.json({
    user: { id: String(user.id), username: user.username, displayName: user.displayName, role: user.role },
    accessToken,
  });

  resp.cookies.set("access_token", accessToken, {
    httpOnly: true,
    secure: isCookieSecure(),
    sameSite: "lax",
    maxAge: 3600,
  });
  resp.cookies.set("refresh_token", refreshToken, {
    httpOnly: true,
    secure: isCookieSecure(),
    sameSite: "lax",
    maxAge: 7 * 24 * 3600,
  });

  return resp;
}
