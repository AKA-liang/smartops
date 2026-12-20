"use client";

import { useState, useCallback } from "react";
import { ShieldCheck, Copy, Check, AlertTriangle, Info, X, RefreshCw, Sparkles, Search } from "lucide-react";

interface LexiconMatch {
  keyword: string;
  category: string;
  level: "high" | "medium" | "low";
  start: number;
  end: number;
}

interface LLMIssue {
  original: string;
  category: string;
  severity: "high" | "medium" | "low";
  reason: string;
  suggestion: string;
}

interface CensorResponse {
  mode: string;
  word_lib_size: number;
  has_violation: boolean;
  lexicon?: {
    has_sensitive: boolean;
    stats: { high: number; medium: number; low: number };
    word_count: number;
    matches: LexiconMatch[];
  };
  llm?: {
    has_violation: boolean;
    summary: string;
    issue_count: number;
    issues: LLMIssue[];
  };
}

const SEV_LABEL: Record<string, { label: string; color: string; bg: string; border: string; dot: string }> = {
  high: { label: "高风险", color: "text-red-400", bg: "bg-red-500/10", border: "border-red-500/30", dot: "bg-red-500" },
  medium: { label: "中风险", color: "text-amber-400", bg: "bg-amber-500/10", border: "border-amber-500/30", dot: "bg-amber-500" },
  low: { label: "低风险", color: "text-emerald-400", bg: "bg-emerald-500/10", border: "border-emerald-500/30", dot: "bg-emerald-500" },
};

export default function ReviewPage() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<CensorResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [ignoredLex, setIgnoredLex] = useState<Set<number>>(new Set());
  const [acceptedLLM, setAcceptedLLM] = useState<Set<number>>(new Set());

  const handleCheck = useCallback(async () => {
    if (!text.trim()) return;
    setLoading(true);
    setError(null);
    setIgnoredLex(new Set());
    setAcceptedLLM(new Set());
    try {
      const resp = await fetch("/api/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, mode: "full" }),
      });
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({ error: "未知错误" }));
        throw new Error(errData.error || "审核服务异常");
      }
      const data: CensorResponse = await resp.json();
      setResult(data);
      if (data.llm?.issues) {
        setAcceptedLLM(new Set(data.llm.issues.map((_, i) => i)));
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "请求失败");
    } finally {
      setLoading(false);
    }
  }, [text]);

  const toggleLexIgnore = (index: number) => {
    setIgnoredLex((prev) => {
      const n = new Set(prev);
      if (n.has(index)) n.delete(index); else n.add(index);
      return n;
    });
  };

  const toggleLLMAccept = (index: number) => {
    setAcceptedLLM((prev) => {
      const n = new Set(prev);
      if (n.has(index)) n.delete(index); else n.add(index);
      return n;
    });
  };

  const getCleanedText = (): string => {
    if (!result) return text;
    let output = text;
    if (result.llm?.issues) {
      const accepted = result.llm.issues.filter((_, i) => acceptedLLM.has(i));
      const sorted = [...accepted].sort((a, b) => b.original.length - a.original.length);
      for (const issue of sorted) {
        output = output.replace(issue.original, issue.suggestion);
      }
    }
    if (result.lexicon?.matches) {
      const active = result.lexicon.matches.filter((_, i) => !ignoredLex.has(i));
      const chars = [...output];
      for (const m of active) {
        for (let i = m.start; i < m.end; i++) {
          if (i < chars.length) chars[i] = "*";
        }
      }
      output = chars.join("");
    }
    return output;
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(getCleanedText());
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const activeLexMatches = result?.lexicon?.matches.filter((_, i) => !ignoredLex.has(i)) ?? [];
  const lexTotal = result?.lexicon?.word_count ?? 0;
  const llmTotal = result?.llm?.issue_count ?? 0;

  return (
    <div className="max-w-4xl mx-auto p-6 space-y-6">
      <div className="flex items-center gap-3">
        <div className="flex size-9 items-center justify-center rounded-lg bg-primary/10">
          <ShieldCheck className="size-5 text-primary" />
        </div>
        <div>
          <h1 className="text-lg font-bold text-foreground">违禁词审核</h1>
          <p className="text-xs text-muted-foreground">词库匹配 + AI 语义审核，基于抖音平台规则，支持智能改写</p>
        </div>
      </div>

      <div className="glass-card rounded-xl p-4">
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="输入需要审核的文本内容（如商品描述、直播话术、营销文案）..."
          rows={6}
          className="w-full bg-transparent text-sm text-foreground placeholder:text-muted-foreground/50 resize-none outline-none"
        />
        <div className="flex items-center justify-between mt-3 pt-3 border-t border-border/50">
          <span className="text-xs text-muted-foreground">{text.length} 字</span>
          <button
            onClick={handleCheck}
            disabled={loading || !text.trim()}
            className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-40 transition-opacity"
          >
            {loading ? (
              <><RefreshCw className="size-3.5 animate-spin" /> AI 审核中...</>
            ) : (
              <><Sparkles className="size-3.5" /> 开始审核</>
            )}
          </button>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg bg-red-500/10 border border-red-500/30 px-4 py-3 text-sm text-red-400">
          <AlertTriangle className="size-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <>
          <div className="glass-card rounded-xl p-4">
            <div className="flex items-center gap-2 mb-3">
              <Info className="size-4 text-muted-foreground" />
              <span className="text-sm font-medium text-foreground">审核结果</span>
              {result.word_lib_size > 0 && (
                <span className="text-xs text-muted-foreground ml-auto">词库 {result.word_lib_size.toLocaleString()} 词条</span>
              )}
            </div>
            {!result.has_violation ? (
              <div className="flex items-center gap-2 text-sm text-emerald-400">
                <Check className="size-4" /> 未检测到违规内容，文本安全
              </div>
            ) : (
              <div className="space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  {lexTotal > 0 && (
                    <span className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-full bg-primary/10 text-primary">
                      <Search className="size-3" /> 词库命中 {lexTotal} 个
                    </span>
                  )}
                  {llmTotal > 0 && (
                    <span className="inline-flex items-center gap-1 text-xs px-2 py-1 rounded-full bg-purple-500/10 text-purple-400">
                      <Sparkles className="size-3" /> AI 检测 {llmTotal} 个
                    </span>
                  )}
                </div>
                {result.llm?.summary && (
                  <p className="text-xs text-muted-foreground">{result.llm.summary}</p>
                )}
              </div>
            )}
          </div>

          {result.llm && result.llm.issues.length > 0 && (
            <div className="glass-card rounded-xl p-4 space-y-3">
              <div className="flex items-center gap-2">
                <Sparkles className="size-4 text-purple-400" />
                <h3 className="text-sm font-medium text-foreground">AI 语义检测与智能改写</h3>
                <span className="text-xs text-muted-foreground">基于抖音平台规则</span>
              </div>
              {result.llm.issues.map((issue, i) => {
                const cfg = SEV_LABEL[issue.severity] || SEV_LABEL.low;
                const accepted = acceptedLLM.has(i);
                return (
                  <div key={i} className={`rounded-lg border p-3 transition-colors ${accepted ? cfg.bg + " " + cfg.border : "border-border/30 opacity-50"}`}>
                    <div className="flex items-start gap-2 mb-2">
                      <span className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-medium shrink-0 ${cfg.bg} ${cfg.color} border ${cfg.border}`}>
                        <span className={`size-1.5 rounded-full ${cfg.dot}`} /> {cfg.label}
                      </span>
                      <span className="text-xs text-muted-foreground">{issue.category}</span>
                      <button
                        onClick={() => toggleLLMAccept(i)}
                        className={`ml-auto shrink-0 p-1 rounded-md transition-colors ${accepted ? "text-emerald-400 hover:text-emerald-300 hover:bg-emerald-500/10" : "text-muted-foreground hover:text-foreground hover:bg-foreground/10"}`}
                        title={accepted ? "已接受改写" : "拒绝改写"}
                      >
                        {accepted ? <Check className="size-3.5" /> : <X className="size-3.5" />}
                      </button>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <div className="rounded-md bg-red-500/5 border border-red-500/15 px-3 py-2">
                        <div className="text-[10px] text-muted-foreground mb-0.5">违规原文</div>
                        <div className="text-sm text-red-300 line-through">{issue.original}</div>
                      </div>
                      <div className="rounded-md bg-emerald-500/5 border border-emerald-500/15 px-3 py-2">
                        <div className="text-[10px] text-muted-foreground mb-0.5">建议改写</div>
                        <div className="text-sm text-emerald-300">{issue.suggestion}</div>
                      </div>
                    </div>
                    <p className="text-xs text-muted-foreground mt-2 leading-relaxed">{issue.reason}</p>
                  </div>
                );
              })}
            </div>
          )}

          {result.lexicon && result.lexicon.matches.length > 0 && (
            <div className="glass-card rounded-xl p-4 space-y-2">
              <div className="flex items-center gap-2 mb-1">
                <Search className="size-4 text-muted-foreground" />
                <h3 className="text-sm font-medium text-foreground">词库命中 ({result.lexicon.matches.length})</h3>
              </div>
              {result.lexicon.matches.map((m, i) => {
                const cfg = SEV_LABEL[m.level] || SEV_LABEL.low;
                const ignored = ignoredLex.has(i);
                return (
                  <div key={i} className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${ignored ? "opacity-40" : ""} ${cfg.bg} border ${cfg.border}`}>
                    <span className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[11px] font-medium shrink-0 ${cfg.bg} ${cfg.color} border ${cfg.border}`}>
                      <span className={`size-1.5 rounded-full ${cfg.dot}`} /> {cfg.label}
                    </span>
                    <code className="text-foreground font-medium">&ldquo;{m.keyword}&rdquo;</code>
                    <span className="text-xs text-muted-foreground">{m.category}</span>
                    <span className="text-xs text-muted-foreground/60 ml-auto">pos {m.start}-{m.end}</span>
                    <button
                      onClick={() => toggleLexIgnore(i)}
                      className={`shrink-0 p-1 rounded-md transition-colors ${ignored ? "text-muted-foreground hover:text-foreground hover:bg-foreground/10" : "text-emerald-400 hover:text-emerald-300 hover:bg-emerald-500/10"}`}
                      title={ignored ? "保留此词" : "替换此词"}
                    >
                      {ignored ? <X className="size-3.5" /> : <Check className="size-3.5" />}
                    </button>
                  </div>
                );
              })}
            </div>
          )}

          {result.has_violation && (
            <div className="glass-card rounded-xl p-4">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-medium text-foreground">
                  处理后文本
                  <span className="text-xs text-muted-foreground ml-2">
                    （词库替换 {activeLexMatches.length}/{lexTotal} · AI 改写 {acceptedLLM.size}/{llmTotal}）
                  </span>
                </h3>
                <button
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-primary/10 hover:bg-primary/20 px-3 py-1.5 text-xs font-medium text-primary transition-colors"
                >
                  {copied ? <><Check className="size-3" /> 已复制</> : <><Copy className="size-3" /> 复制结果</>}
                </button>
              </div>
              <div className="rounded-lg bg-muted/30 border border-border/50 p-4">
                <p className="text-sm text-foreground leading-relaxed whitespace-pre-wrap break-all">{getCleanedText()}</p>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
