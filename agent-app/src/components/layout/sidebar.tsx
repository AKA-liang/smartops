"use client";

import { useState, useEffect } from "react";
import { usePathname } from "next/navigation";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { MessageCircle, BarChart3, Settings, ChevronLeft, ShieldCheck, PackageSearch, Sparkles, ArrowLeftRight, TrendingUp, Star, Newspaper, PenLine, Users, ListTodo, BarChartHorizontal, Store, Flame } from "lucide-react";
import { getUserRole } from "@/lib/auth";

const navItems = [
  { href: "/chat", label: "选品谈判", icon: MessageCircle },
  { href: "/products", label: "商品详情", icon: PackageSearch },
  { href: "/data", label: "数据分析", icon: BarChart3 },
  { href: "/daily-report", label: "选品日报", icon: Newspaper },
  { href: "/review", label: "违禁词审核", icon: ShieldCheck },
  { href: "/script", label: "话术生成", icon: PenLine },
  { href: "/copywriter", label: "文案生成", icon: Sparkles },
  { href: "/compare", label: "商品对比", icon: ArrowLeftRight },
  { href: "/match", label: "达人匹配", icon: Users },
  { href: "/trends", label: "热点趋势", icon: TrendingUp },
  { href: "/chanmama", label: "蝉妈妈热销", icon: Flame },
  { href: "/favorites", label: "收藏夹", icon: Star },
  { href: "/selection", label: "选品池", icon: ListTodo },
  { href: "/insights", label: "榜单洞察", icon: BarChartHorizontal },
  { href: "/shops", label: "店铺查询", icon: Store },
  { href: "/similar", label: "相似推荐", icon: Sparkles },
  { href: "/settings", label: "系统设置", icon: Settings, adminOnly: true },
];

export function Sidebar() {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [role, setRole] = useState<string | null>(null);

  useEffect(() => {
    setRole(getUserRole());
  }, []);

  const visibleItems = navItems.filter((item) => {
    if (item.adminOnly && role !== "admin" && role !== "superadmin") return false;
    return true;
  });

  return (
    <aside
      className={cn(
        "flex flex-col border-r border-border bg-sidebar transition-all duration-200",
        collapsed ? "w-14" : "w-14 md:w-56",
      )}
    >
      <Link
        href="/"
        className={cn(
          "flex h-14 items-center border-b border-sidebar-hover",
          collapsed ? "justify-center px-0" : "justify-center px-0 md:justify-start md:px-4",
        )}
      >
        {!collapsed && (
          <div className="flex items-center gap-2.5">
            <div className="size-7 rounded-lg bg-primary flex items-center justify-center">
              <span className="text-primary-foreground text-xs font-bold">智</span>
            </div>
            <span className="hidden font-semibold text-sm text-sidebar-fg md:inline">智营 SmartOps</span>
          </div>
        )}
        {collapsed && (
          <div className="size-7 rounded-lg bg-primary flex items-center justify-center">
            <span className="text-primary-foreground text-xs font-bold">智</span>
          </div>
        )}
      </Link>

      <nav className="flex-1 py-3 px-2 space-y-0.5">
        {visibleItems.map((item) => {
          const isActive = pathname.startsWith(item.href);
          const Icon = item.icon;


          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors",
                isActive
                  ? "bg-primary/15 text-primary font-medium"
                  : "text-sidebar-fg/70 hover:bg-sidebar-hover hover:text-sidebar-fg",
                collapsed ? "justify-center px-0" : "justify-center px-0 md:justify-start md:px-3",
              )}
            >
              <Icon className="size-4 shrink-0" />
              {!collapsed && <span className="hidden md:inline">{item.label}</span>}
            </Link>
          );
        })}
      </nav>

      <button
        onClick={() => setCollapsed(!collapsed)}
        className="hidden h-10 items-center justify-center border-t border-sidebar-hover text-sidebar-fg/50 transition-colors hover:text-sidebar-fg md:flex"
      >
        <ChevronLeft className={cn("size-4 transition-transform", collapsed && "rotate-180")} />
      </button>
    </aside>
  );
}
