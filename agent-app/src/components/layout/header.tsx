"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogIn, LogOut, User } from "lucide-react";

import { ThemeToggle } from "@/components/theme-toggle";
import { clearToken, clearUserInfo, getUserInfo } from "@/lib/auth";

const pageTitles: Record<string, string> = {
  "/chat": "选品谈判助手",
  "/data": "数据分析",
  "/reports": "报表中心",
  "/settings": "系统设置",
};

export function Header() {
  const pathname = usePathname();
  const router = useRouter();
  const [userInfo, setUserInfo] = useState<{ displayName: string; role: string } | null>(null);

  useEffect(() => {
    const info = getUserInfo();
    if (info) setUserInfo({ displayName: info.displayName, role: info.role });
  }, []);

  const title = Object.entries(pageTitles).find(([k]) => pathname.startsWith(k))?.[1];

  const handleLogout = async () => {
    if (!confirm("确定退出登录？")) return;
    clearToken();
    clearUserInfo();
    await fetch("/api/auth/logout", { method: "POST", credentials: "include" });
    router.push("/login");
  };

  return (
    <header className="sticky top-0 z-50 flex h-14 items-center justify-between border-b border-border px-4 glass-card md:px-6">
      <div className="flex min-w-0 items-center gap-3">
        {pathname !== "/" && title && (
          <>
            <Link href="/" className="text-sm text-muted-foreground transition-colors hover:text-foreground">
              首页
            </Link>
            <span className="text-muted-foreground/50">/</span>
            <span className="truncate text-sm font-medium">{title}</span>
          </>
        )}
        {pathname === "/" && <span className="truncate text-sm font-medium">智营 SmartOps</span>}
      </div>

      <div className="flex shrink-0 items-center gap-2 md:gap-3">
        {userInfo && (
          <div className="hidden items-center gap-2 text-sm text-muted-foreground sm:flex">
            <User className="size-3.5" />
            <span>{userInfo.displayName}</span>
            <span className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
              {userInfo.role === "admin" ? "管理员" : "员工"}
            </span>
          </div>
        )}
        <ThemeToggle />
        {userInfo ? (
          <button
            onClick={handleLogout}
            className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive"
            title="退出登录"
            aria-label="退出登录"
          >
            <LogOut className="size-4" />
            <span className="hidden sm:inline">退出</span>
          </button>
        ) : (
          <Link
            href="/login"
            className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-primary transition-colors hover:bg-primary/10"
            aria-label="登录"
          >
            <LogIn className="size-4" />
            <span className="hidden sm:inline">登录</span>
          </Link>
        )}
      </div>
    </header>
  );
}
