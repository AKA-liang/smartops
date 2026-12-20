"use client";

import { getToken } from "@/lib/auth";

export async function logActivity(module: string, action: string, detail?: string) {
  const token = getToken();
  if (!token) return;
  try {
    await fetch("/api/admin/logs/activity", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ module, action, detail }),
    });
  } catch {
    // 日志失败不影响主流程
  }
}
