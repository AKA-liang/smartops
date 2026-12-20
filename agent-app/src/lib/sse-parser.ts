export type SSECallback = {
  onToken?: (content: string) => void;
  onToolCall?: (tools: string[]) => void;
  onToolResult?: (tool: string, summary: string) => void;
  onStatus?: (message: string) => void;
  onError?: (message: string) => void;
  onDone?: (sessionId: string) => void;
};

export async function streamChat(
  message: string,
  callbacks: SSECallback,
  sessionId?: string
): Promise<void> {
  const token = localStorage.getItem("access_token");
  const resp = await fetch("/api/chat", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ message, session_id: sessionId || null }),
  });

  if (!resp.body) throw new Error("No response body");

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const line of lines) {
      if (line.startsWith("event: ")) {
        currentEvent = line.slice(7).trim();
      } else if (line.startsWith("data: ") && currentEvent) {
        try {
          const data = JSON.parse(line.slice(6));

          switch (currentEvent) {
            case "token":
              callbacks.onToken?.(data.content || "");
              break;
            case "tool_call":
              callbacks.onToolCall?.(data.tools || []);
              break;
            case "tool_result":
              callbacks.onToolResult?.(data.tool || "", data.summary || "");
              break;
            case "status":
              callbacks.onStatus?.(data.message || data.node || "");
              break;
            case "error":
              callbacks.onError?.(data.message || "未知错误");
              break;
            case "done":
              callbacks.onDone?.(data.session_id || "");
              break;
          }
        } catch {
          // Skip invalid JSON
        }
      }
    }
  }
}
