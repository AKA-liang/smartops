"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { MessageList } from "@/components/chat/MessageList";
import { MessageInput } from "@/components/chat/MessageInput";
import { ConversationList } from "@/components/chat/ConversationList";
import { PanelLeftOpen } from "lucide-react";
import { getToken } from "@/lib/auth";
import { logActivity } from "@/lib/activity-logger";

export type ChatMessage = {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  toolCalls?: string[];
  meta?: { durationMs: number; msgCount: number; toolCount: number };
};

type ConvItem = { id: string; sessionId: string; title: string; createdAt: string };

export function ChatWindow() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [statusText, setStatusText] = useState("");
  const [currentConv, setCurrentConv] = useState<ConvItem | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [initialized, setInitialized] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const assistantContentRef = useRef("");

  const createTitle = (text: string) => text.length > 20 ? text.slice(0, 20) + "..." : text;

  const newConversation = async () => {
    setMessages([]);
    setCurrentConv(null);
    setSidebarOpen(true);
  };

  const selectConversation = async (conv: ConvItem) => {
    setCurrentConv(conv);
    try {
      const r = await fetch(`/api/conversations/${conv.id}`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (r.ok) {
        const msgs = await r.json();
        setMessages(msgs.map((m: { role: string; content: string; toolCalls?: unknown }, i: number) => ({
          id: `hist_${i}`,
          role: m.role as ChatMessage["role"],
          content: m.content || "",
          toolCalls: undefined,
        })));
      }
    } catch { /* ignore */ }
  };

  const deleteConversation = async (id: string) => {
    if (currentConv?.id === id) {
      setMessages([]);
      setCurrentConv(null);
    }
  };

  // -- Auto-restore last session on mount --
  useEffect(() => {
    if (initialized) return;
    (async () => {
      try {
        const r = await fetch(`/api/conversations`, {
          headers: { Authorization: `Bearer ${getToken()}` },
        });
        if (!r.ok) return;
        const convs: ConvItem[] = await r.json();
        if (convs.length > 0) {
          selectConversation(convs[0]);
        }
    } catch (e) { console.error("加载会话失败:", e); }
      setInitialized(true);
    })();
  }, [initialized]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const sendMessage = useCallback(async (text: string) => {
    const userMsg: ChatMessage = { id: crypto.randomUUID(), role: "user", content: text };
    const assistantMsg: ChatMessage = { id: crypto.randomUUID(), role: "assistant", content: "" };
    assistantContentRef.current = "";

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setIsLoading(true);
    setStatusText("");
    logActivity("chat", "send_message", text.slice(0, 100));

    const controller = new AbortController();
    abortRef.current = controller;

    const startTime = performance.now();
    let toolCount = 0;
    let sessionId = currentConv?.sessionId || null;

    try {
      const token = getToken();
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ message: text, session_id: sessionId }),
        signal: controller.signal,
      });

      if (!resp.body) throw new Error("No response body");

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (let i = 0; i < lines.length; i++) {
          const line = lines[i];
          if (line.startsWith("event: ")) {
            const eventType = line.slice(7);
            const nextLine = lines[i + 1];
            if (!nextLine || !nextLine.startsWith("data: ")) continue;

            const data = JSON.parse(nextLine.slice(6));

            if (eventType === "token") {
              assistantContentRef.current += data.content;
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsg.id ? { ...m, content: m.content + data.content } : m
                )
              );
            } else if (eventType === "tool_call") {
              toolCount = data.tools?.length || 0;
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsg.id ? { ...m, toolCalls: data.tools } : m
                )
              );
            } else if (eventType === "tool_result") {
              setStatusText(`工具 ${data.tool} 执行完成`);
            } else if (eventType === "status") {
              setStatusText(data.message || data.node || "");
            } else if (eventType === "error") {
              assistantContentRef.current = data.message || "请求失败";
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsg.id ? { ...m, content: data.message || "请求失败" } : m
                )
              );
            } else if (eventType === "done") {
              sessionId = data.session_id;
              const durationMs = Math.round(performance.now() - startTime);

              setMessages((prev) =>
                prev.map((m) =>
                  m.id === assistantMsg.id
                    ? { ...m, meta: { durationMs, msgCount: prev.length, toolCount } }
                    : m
                )
              );

              let targetConv = currentConv;

              if (!targetConv) {
                const r = await fetch("/api/conversations", {
                  method: "POST",
                  headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
                  body: JSON.stringify({ title: createTitle(text), session_id: sessionId }),
                });
                if (r.ok) {
                  targetConv = await r.json();
                  setCurrentConv(targetConv);
                }
              }

              if (targetConv) {
                // The conversation endpoint appends rows. Send only this turn.
                const turn = [
                  userMsg,
                  { ...assistantMsg, content: assistantContentRef.current },
                ];
                await fetch(`/api/conversations/${targetConv.id}`, {
                  method: "POST",
                  headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
                  body: JSON.stringify({ messages: turn }),
                });
              }
            }
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name !== "AbortError") {
        const errorContent = `请求失败: ${(err as Error).message}`;
        assistantContentRef.current = errorContent;
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsg.id
              ? { ...m, content: errorContent }
              : m
          )
        );
      }
    } finally {
      setIsLoading(false);
      setStatusText("");
    }
  }, [currentConv]);

  return (
    <div className="flex h-full">
      <ConversationList
        activeId={currentConv?.id || null}
        onSelect={selectConversation}
        onNew={newConversation}
        onDelete={deleteConversation}
        collapsed={!sidebarOpen}
        onToggle={() => setSidebarOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        {!sidebarOpen && (
          <div className="px-3 pt-2">
            <button
              onClick={() => setSidebarOpen(true)}
              className="p-1.5 rounded hover:bg-muted transition-colors"
              title="展开会话列表"
            >
              <PanelLeftOpen className="size-4 text-muted-foreground" />
            </button>
          </div>
        )}

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          <MessageList messages={messages} />
          <div ref={messagesEndRef} />
        </div>
        <div className="border-t p-3">
          {statusText && (
            <div className="text-xs text-muted-foreground mb-2 animate-pulse">
              {statusText}
            </div>
          )}
          <MessageInput onSend={sendMessage} disabled={isLoading} />
        </div>
      </div>
    </div>
  );
}