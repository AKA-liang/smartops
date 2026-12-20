"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Clock3,
  FileText,
  Flame,
  Heart,
  LayoutGrid,
  ListTodo,
  MessageCircle,
  PackageSearch,
  PenLine,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Star,
  Store,
  TrendingUp,
  Users,
  XCircle,
  ArrowLeftRight,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { FeedbackCard } from "@/components/feedback-card";
import { getUser } from "@/lib/auth";
import { cn } from "@/lib/utils";

type ToolItem = {
  href: string;
  label: string;
  description: string;
  icon: LucideIcon;
  tone: "primary" | "cyan" | "emerald" | "amber" | "violet";
  keywords: string[];
  adminOnly?: boolean;
};

type HealthState = "loading" | "normal" | "attention" | "unavailable";

type HealthItem = {
  label: string;
  href: string;
  status: HealthState;
  detail: string;
};

const RECENT_KEY = "smartops:home:recent-tools";

const PRIMARY_TOOLS: ToolItem[] = [
  {
    href: "/chat",
    label: "选品谈判",
    description: "检索商品，分析行情，生成谈判话术",
    icon: MessageCircle,
    tone: "primary",
    keywords: ["选品", "谈判", "商品", "chat"],
  },
  {
    href: "/products",
    label: "商品详情",
    description: "输入商品 ID，提取完整商品信息",
    icon: PackageSearch,
    tone: "cyan",
    keywords: ["商品", "详情", "复制", "id"],
  },
  {
    href: "/daily-report",
    label: "选品日报",
    description: "每日结论、异常提醒和行动建议",
    icon: FileText,
    tone: "emerald",
    keywords: ["日报", "报告", "结论", "行动"],
  },
  {
    href: "/trends",
    label: "热点趋势",
    description: "深挖类目增长、爆品和高佣机会",
    icon: TrendingUp,
    tone: "amber",
    keywords: ["趋势", "热点", "类目", "爆品", "高佣"],
  },
  {
    href: "/chanmama",
    label: "蝉妈妈热销",
    description: "查看商品、视频、直播和达人榜单",
    icon: Flame,
    tone: "amber",
    keywords: ["蝉妈妈", "热销", "直播", "视频", "达人"],
  },
  {
    href: "/selection",
    label: "选品池",
    description: "管理候选商品和跟进状态",
    icon: ListTodo,
    tone: "emerald",
    keywords: ["选品池", "候选", "跟进"],
  },
  {
    href: "/match",
    label: "达人匹配",
    description: "管理达人画像，匹配潜力商品",
    icon: Users,
    tone: "violet",
    keywords: ["达人", "匹配", "画像"],
  },
  {
    href: "/data",
    label: "数据分析",
    description: "查看商品数据洞察和趋势分析",
    icon: BarChart3,
    tone: "primary",
    keywords: ["数据", "分析", "看板"],
  },
];

const MORE_TOOLS: ToolItem[] = [
  {
    href: "/review",
    label: "违禁词审核",
    description: "检测并替换风险词",
    icon: ShieldCheck,
    tone: "emerald",
    keywords: ["违禁词", "审核", "合规"],
  },
  {
    href: "/script",
    label: "话术生成",
    description: "生成直播和短视频话术",
    icon: PenLine,
    tone: "cyan",
    keywords: ["话术", "直播", "脚本"],
  },
  {
    href: "/copywriter",
    label: "文案生成",
    description: "生成多平台营销文案",
    icon: Sparkles,
    tone: "violet",
    keywords: ["文案", "营销", "生成"],
  },
  {
    href: "/compare",
    label: "商品对比",
    description: "对比多商品核心维度",
    icon: ArrowLeftRight,
    tone: "primary",
    keywords: ["对比", "商品", "差异"],
  },
  {
    href: "/favorites",
    label: "收藏夹",
    description: "管理收藏商品",
    icon: Star,
    tone: "amber",
    keywords: ["收藏", "收藏夹"],
  },
  {
    href: "/shops",
    label: "店铺查询",
    description: "查询店铺和相似店铺",
    icon: Store,
    tone: "cyan",
    keywords: ["店铺", "查询"],
  },
  {
    href: "/similar",
    label: "相似推荐",
    description: "寻找相似商品机会",
    icon: Sparkles,
    tone: "violet",
    keywords: ["相似", "推荐"],
  },
  {
    href: "/insights",
    label: "榜单洞察",
    description: "查看榜单和样品机会",
    icon: LayoutGrid,
    tone: "primary",
    keywords: ["榜单", "洞察"],
  },
  {
    href: "/settings",
    label: "系统设置",
    description: "配置工具、权限和日志",
    icon: Settings,
    tone: "primary",
    keywords: ["设置", "系统", "权限"],
    adminOnly: true,
  },
];

const QUICK_ACTIONS = [
  { href: "/selection", label: "进入选品池", icon: ListTodo },
  { href: "/daily-report", label: "查看日报", icon: FileText },
  { href: "/trends", label: "看热点", icon: TrendingUp },
];

const TONE_CLASS: Record<ToolItem["tone"], string> = {
  primary: "bg-primary/10 text-primary border-primary/15",
  cyan: "bg-sky-500/10 text-sky-300 border-sky-500/15",
  emerald: "bg-emerald-500/10 text-emerald-300 border-emerald-500/15",
  amber: "bg-amber-500/10 text-amber-300 border-amber-500/15",
  violet: "bg-violet-500/10 text-violet-300 border-violet-500/15",
};

function visibleTools(role: string | null) {
  return [...PRIMARY_TOOLS, ...MORE_TOOLS].filter((item) => {
    if (!item.adminOnly) return true;
    return role === "admin" || role === "superadmin";
  });
}

function formatDateLabel() {
  return new Intl.DateTimeFormat("zh-CN", {
    month: "long",
    day: "numeric",
    weekday: "long",
  }).format(new Date());
}

function healthTone(status: HealthState) {
  if (status === "normal") return "text-emerald-300 bg-emerald-500/10 border-emerald-500/20";
  if (status === "attention") return "text-amber-300 bg-amber-500/10 border-amber-500/20";
  if (status === "loading") return "text-muted-foreground bg-muted/30 border-border/40";
  return "text-rose-300 bg-rose-500/10 border-rose-500/20";
}

function healthText(status: HealthState) {
  if (status === "normal") return "正常";
  if (status === "attention") return "需关注";
  if (status === "loading") return "检查中";
  return "不可用";
}

function ToolIcon({ item, compact = false }: { item: ToolItem; compact?: boolean }) {
  const Icon = item.icon;
  return (
    <span
      className={cn(
        "flex shrink-0 items-center justify-center rounded-lg border",
        compact ? "size-8" : "size-10",
        TONE_CLASS[item.tone],
      )}
    >
      <Icon className={compact ? "size-4" : "size-5"} />
    </span>
  );
}

function ToolLink({
  item,
  onVisit,
  variant = "primary",
}: {
  item: ToolItem;
  onVisit: (href: string) => void;
  variant?: "primary" | "secondary" | "recent";
}) {
  if (variant === "recent") {
    return (
      <Link
        href={item.href}
        onClick={() => onVisit(item.href)}
        className="group flex items-center gap-3 rounded-lg px-2.5 py-2 transition-colors hover:bg-muted/30"
      >
        <ToolIcon item={item} compact />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-foreground">{item.label}</span>
          <span className="block truncate text-xs text-muted-foreground">{item.description}</span>
        </span>
        <ArrowRight className="size-3.5 text-muted-foreground/50 transition-colors group-hover:text-primary" />
      </Link>
    );
  }

  return (
    <Link
      href={item.href}
      onClick={() => onVisit(item.href)}
      className={cn(
        "group flex items-center gap-3 rounded-xl border border-border/50 transition-all hover:border-primary/25 hover:bg-muted/25",
        variant === "primary" ? "min-h-[86px] p-4" : "min-h-[68px] p-3",
      )}
    >
      <ToolIcon item={item} compact={variant === "secondary"} />
      <span className="min-w-0 flex-1">
        <span className="flex items-center gap-2">
          <span className="truncate text-sm font-semibold text-foreground">{item.label}</span>
        </span>
        <span className="mt-1 block truncate text-xs text-muted-foreground">{item.description}</span>
      </span>
      <ArrowRight className="size-4 shrink-0 text-muted-foreground/35 transition-colors group-hover:text-primary" />
    </Link>
  );
}

function SectionTitle({ title, description }: { title: string; description?: string }) {
  return (
    <div>
      <h3 className="text-sm font-semibold text-foreground">{title}</h3>
      {description && <p className="mt-1 text-xs text-muted-foreground">{description}</p>}
    </div>
  );
}

export default function Home() {
  const [role, setRole] = useState<string | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [today, setToday] = useState("");
  const [query, setQuery] = useState("");
  const [recentHrefs, setRecentHrefs] = useState<string[]>([]);
  const [health, setHealth] = useState<HealthItem[]>([
    { label: "选品日报", href: "/daily-report", status: "loading", detail: "检查中" },
    { label: "热点趋势", href: "/trends", status: "loading", detail: "检查中" },
    { label: "数据同步", href: "/data", status: "loading", detail: "检查中" },
  ]);

  useEffect(() => {
    setToday(formatDateLabel());
    getUser()
      .then(async (u) => {
        if (u) return u;
        const resp = await fetch("/api/auth/me");
        return resp.ok ? resp.json() : null;
      })
      .then((u) => {
        setRole(u?.role || null);
        setDisplayName(u?.displayName || "");
      })
      .catch(() => {
        setRole(null);
        setDisplayName("");
      });
    try {
      const raw = localStorage.getItem(RECENT_KEY);
      if (raw) setRecentHrefs(JSON.parse(raw));
    } catch {
      setRecentHrefs([]);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function checkHealth() {
      const next: HealthItem[] = [];

      try {
        const resp = await fetch("/api/daily-report/latest");
        if (!resp.ok) throw new Error("daily report failed");
        const data = await resp.json();
        const stamp = data?.date || data?.report_date || data?.generatedAt || data?.generated_at;
        next.push({
          label: "选品日报",
          href: "/daily-report",
          status: stamp ? "normal" : "attention",
          detail: stamp ? `最近 ${String(stamp).slice(0, 10)}` : "暂无最新日报",
        });
      } catch {
        next.push({ label: "选品日报", href: "/daily-report", status: "unavailable", detail: "暂不可用" });
      }

      try {
        const resp = await fetch("/api/trends/snapshot-time");
        if (!resp.ok) throw new Error("trends failed");
        const data = await resp.json();
        const stamp = data?.latest_snapshot;
        const hasSnapshot = stamp && stamp !== "暂无数据";
        next.push({
          label: "热点趋势",
          href: "/trends",
          status: hasSnapshot ? "normal" : "attention",
          detail: hasSnapshot ? `快照 ${String(stamp).slice(0, 16)}` : "暂无快照",
        });
      } catch {
        next.push({ label: "热点趋势", href: "/trends", status: "unavailable", detail: "暂不可用" });
      }

      try {
        const resp = await fetch("/api/admin/dashboard");
        if (!resp.ok) throw new Error("dashboard failed");
        const data = await resp.json();
        const worker = data?.sync_worker || {};
        const status = worker?.error ? "attention" : worker?.status === "no_data" ? "attention" : "normal";
        next.push({
          label: "数据同步",
          href: "/data",
          status,
          detail: worker?.error ? "需检查同步" : worker?.status === "no_data" ? "暂无状态" : "状态稳定",
        });
      } catch {
        next.push({ label: "数据同步", href: "/data", status: "unavailable", detail: "暂不可用" });
      }

      if (!cancelled) setHealth(next);
    }

    checkHealth();
    return () => {
      cancelled = true;
    };
  }, []);

  const allTools = useMemo(() => visibleTools(role), [role]);
  const primaryTools = useMemo(
    () => PRIMARY_TOOLS.filter((item) => allTools.some((tool) => tool.href === item.href)),
    [allTools],
  );
  const moreTools = useMemo(
    () => MORE_TOOLS.filter((item) => allTools.some((tool) => tool.href === item.href)),
    [allTools],
  );
  const recentTools = useMemo(() => {
    const byHref = new Map(allTools.map((item) => [item.href, item]));
    return recentHrefs.map((href) => byHref.get(href)).filter(Boolean).slice(0, 4) as ToolItem[];
  }, [allTools, recentHrefs]);

  const searchResults = useMemo(() => {
    const text = query.trim().toLowerCase();
    if (!text) return [];
    return allTools.filter((item) => {
      const haystack = [item.label, item.description, ...item.keywords].join(" ").toLowerCase();
      return haystack.includes(text);
    });
  }, [allTools, query]);

  const recordVisit = useCallback((href: string) => {
    setRecentHrefs((prev) => {
      const next = [href, ...prev.filter((item) => item !== href)].slice(0, 6);
      try {
        localStorage.setItem(RECENT_KEY, JSON.stringify(next));
      } catch {
        // Local storage is optional for the home page.
      }
      return next;
    });
  }, []);

  const welcomeName = displayName ? `${displayName}，欢迎回来` : "欢迎回来";

  return (
    <div className="mx-auto w-full max-w-[1500px] px-5 py-6 sm:px-8 lg:px-10">
      <div className="mb-6 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="text-xs text-muted-foreground">{today || "今日工作台"}</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-normal text-foreground">{welcomeName}</h1>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            SmartOps 把常用工具收在这里。少一点打扰，多一点清楚。
          </p>
        </div>
        <div className="relative w-full max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索工具，例如 日报、趋势、达人"
            className="h-10 w-full rounded-xl border border-border/60 bg-muted/25 pl-9 pr-3 text-sm text-foreground outline-none transition focus:border-primary/50 focus:bg-background/70 focus:ring-2 focus:ring-primary/15"
          />
        </div>
      </div>

      {query.trim() && (
        <div className="mb-6 rounded-xl border border-border/50 bg-card/50 p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-medium text-muted-foreground">搜索结果</span>
            <span className="text-xs text-muted-foreground">{searchResults.length} 个工具</span>
          </div>
          {searchResults.length > 0 ? (
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {searchResults.map((item) => (
                <ToolLink key={item.href} item={item} onVisit={recordVisit} variant="secondary" />
              ))}
            </div>
          ) : (
            <div className="rounded-lg bg-muted/20 px-3 py-6 text-center text-sm text-muted-foreground">
              没找到匹配工具，换个关键词试试。
            </div>
          )}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px] xl:items-start">
        <main className="space-y-6">
          <section className="rounded-2xl border border-border/50 bg-card/45 p-4 sm:p-5">
            <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <SectionTitle title="常用入口" description="把每天最常用的功能放在前面，其他工具收在下方。" />
              <div className="flex flex-wrap gap-2">
                {QUICK_ACTIONS.map((action) => {
                  const Icon = action.icon;
                  return (
                    <Link
                      key={action.href}
                      href={action.href}
                      onClick={() => recordVisit(action.href)}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border/50 bg-muted/25 px-3 text-xs font-medium text-muted-foreground transition-colors hover:border-primary/25 hover:text-foreground"
                    >
                      <Icon className="size-3.5" />
                      {action.label}
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              {primaryTools.map((item) => (
                <ToolLink key={item.href} item={item} onVisit={recordVisit} />
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-border/50 bg-card/35 p-4 sm:p-5">
            <div className="mb-4">
              <SectionTitle title="更多工具" description="低频工具放在这里，需要时也能快速进入。" />
            </div>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {moreTools.map((item) => (
                <ToolLink key={item.href} item={item} onVisit={recordVisit} variant="secondary" />
              ))}
            </div>
          </section>
        </main>

        <aside className="space-y-4 xl:sticky xl:top-20">
          <section className="rounded-2xl border border-border/50 bg-card/45 p-4">
            <div className="mb-3 flex items-center justify-between">
              <SectionTitle title="最近使用" />
              <Clock3 className="size-4 text-muted-foreground" />
            </div>
            {recentTools.length > 0 ? (
              <div className="space-y-1">
                {recentTools.map((item) => (
                  <ToolLink key={item.href} item={item} onVisit={recordVisit} variant="recent" />
                ))}
              </div>
            ) : (
              <div className="rounded-xl bg-muted/20 px-3 py-5 text-sm text-muted-foreground">
                还没有最近使用记录。点过的工具会自动出现在这里。
              </div>
            )}
          </section>

          <section className="rounded-2xl border border-border/50 bg-card/45 p-4">
            <div className="mb-3 flex items-center justify-between">
              <SectionTitle title="数据健康" />
              <Heart className="size-4 text-muted-foreground" />
            </div>
            <div className="space-y-2">
              {health.map((item) => {
                const Icon = item.status === "unavailable" ? XCircle : CheckCircle2;
                return (
                  <Link
                    key={item.label}
                    href={item.href}
                    onClick={() => recordVisit(item.href)}
                    className="flex items-center gap-3 rounded-xl border border-border/40 bg-muted/15 px-3 py-2.5 transition-colors hover:bg-muted/25"
                  >
                    <span className={cn("flex size-8 items-center justify-center rounded-lg border", healthTone(item.status))}>
                      <Icon className="size-4" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium text-foreground">{item.label}</span>
                        <span className={cn("shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium", healthTone(item.status))}>
                          {healthText(item.status)}
                        </span>
                      </span>
                      <span className="mt-0.5 block truncate text-xs text-muted-foreground">{item.detail}</span>
                    </span>
                  </Link>
                );
              })}
            </div>
          </section>

          <FeedbackCard />
        </aside>
      </div>
    </div>
  );
}
