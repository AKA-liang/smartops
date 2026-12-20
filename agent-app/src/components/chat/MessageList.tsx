import { ChatMessage } from "./ChatWindow";

type Props = { messages: ChatMessage[] };

export function MessageList({ messages }: Props) {
  if (messages.length === 0) {
    return (
      <div className="text-center text-muted-foreground mt-20">
        <p className="text-lg font-medium">谈判助手</p>
        <p className="text-sm mt-2">输入商品关键词，开始查询分析</p>
      </div>
    );
  }

  return (
    <>
      {messages.map((msg) => (
        <div key={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
          <div
            className={`max-w-[85%] rounded-lg px-4 py-2.5 ${
              msg.role === "user"
                ? "bg-primary text-primary-foreground"
                : msg.role === "system"
                ? "bg-muted text-muted-foreground text-sm"
                : "bg-muted"
            }`}
          >
            {msg.content && <div className="whitespace-pre-wrap text-sm leading-relaxed">{msg.content}</div>}

            {msg.toolCalls && msg.toolCalls.length > 0 && (
              <div className="mt-2 text-xs text-muted-foreground border-t pt-1.5">
                调用工具: {msg.toolCalls.join(", ")}
              </div>
            )}

            {msg.meta && (
              <div className="mt-2 text-[11px] text-muted-foreground/60 border-t pt-1.5 flex items-center gap-3">
                <span>⏱ {(msg.meta.durationMs / 1000).toFixed(1)}s</span>
                <span>📊 {msg.meta.msgCount} 条消息</span>
                {msg.meta.toolCount > 0 && <span>🔧 {msg.meta.toolCount} 个工具</span>}
              </div>
            )}
          </div>
        </div>
      ))}
    </>
  );
}
