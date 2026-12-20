import { NextResponse } from "next/server";

export async function POST() {
  const resp = NextResponse.json({ success: true });
  resp.cookies.set("access_token", "", { httpOnly: true, sameSite: "lax" as const, maxAge: 0, path: "/" });
  resp.cookies.set("refresh_token", "", { httpOnly: true, sameSite: "lax" as const, maxAge: 0, path: "/" });
  return resp;
}
