import os
import json
import asyncio
import httpx
import structlog
from volcenginesdkarkruntime import Ark
from typing import AsyncGenerator, Any, TypedDict, Literal, NotRequired

logger = structlog.get_logger()

# ---------- 类型定义 ----------

class ToolDef(TypedDict):
    type: Literal["function"]
    function: dict

class Message(TypedDict):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None
    name: NotRequired[str]
    tool_calls: NotRequired[list]
    tool_call_id: NotRequired[str]

class ChatOptions(TypedDict, total=False):
    temperature: float
    max_tokens: int
    thinking: bool

class StreamChunk(TypedDict):
    type: Literal["token", "thinking", "tool_calls", "done", "error"]
    content: NotRequired[str]
    tool_calls: NotRequired[list]
    message: NotRequired[str]

# ---------- 配置 ----------

class ModelConfig:
    VOLCANO_BASE = "https://ark.cn-beijing.volces.com/api/v3"
    VOLCANO_CHAT_MODEL = "doubao-seed-2-0-pro-260215"
    VOLCANO_EMBED_MODEL = "doubao-embedding-vision-251215"
    MINIMAX_BASE = "https://api.minimaxi.com/v1"
    MINIMAX_MODEL = "MiniMax-M2.7"

    SCENARIOS = {
        "intent":       {"temperature": 0.0, "max_tokens": 256},
        "tool_calling": {"temperature": 0.1, "max_tokens": 1024},
        "negotiation":  {"temperature": 0.7, "max_tokens": 4096},
        "summary":      {"temperature": 0.3, "max_tokens": 2048},
        "copywriter":   {"temperature": 0.30, "max_tokens": 2048},
        "script":      {"temperature": 0.45, "max_tokens": 2048},
    }

    RETRY_CONFIG = {
        429: {"base_delay": 1.0, "max_retries": 3, "backoff": 2.0},
        500: {"base_delay": 1.0, "max_retries": 2, "backoff": 1.0},
        502: {"base_delay": 1.0, "max_retries": 2, "backoff": 1.0},
        503: {"base_delay": 1.0, "max_retries": 2, "backoff": 1.0},
    }


# ---------- 基础 HTTP 客户端 ----------

class _BaseClient:
    """单例 keep-alive HTTP 客户端"""

    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0):
        self.base_url = base_url
        self._headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        self._timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=self._headers,
                timeout=httpx.Timeout(self._timeout),
                limits=limits,
            )
        return self._client

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _retry_request(
        self, client: httpx.AsyncClient, method: str, url: str, json_data: dict
    ) -> httpx.Response:
        last_status = 0
        for attempt in range(4):
            try:
                resp = await client.request(method, url, json=json_data)
                if resp.status_code < 400:
                    return resp
                last_status = resp.status_code
                cfg = ModelConfig.RETRY_CONFIG.get(resp.status_code)
                if cfg and attempt < cfg["max_retries"]:
                    delay = cfg["base_delay"] * (cfg["backoff"] ** attempt)
                    logger.warning("llm_retry", status=resp.status_code, attempt=attempt, delay=delay)
                    await asyncio.sleep(delay)
                else:
                    return resp
            except httpx.TimeoutException:
                logger.error("llm_timeout", attempt=attempt)
                return resp if 'resp' in dir() else None
        return resp if 'resp' in dir() else None


# ---------- 火山引擎客户端 ----------

class VolcanoClient(_BaseClient):
    def __init__(self, api_key: str | None = None):
        key = api_key or os.environ.get("ARK_API_KEY")
        if not key:
            raise RuntimeError("ARK_API_KEY environment variable is required")
        super().__init__(base_url=ModelConfig.VOLCANO_BASE, api_key=key)
        self._ark = Ark(base_url=ModelConfig.VOLCANO_BASE, api_key=key)

    async def chat_stream(
        self, messages: list[Message], tools: list[ToolDef] | None = None,
        options: ChatOptions | None = None
    ) -> AsyncGenerator[StreamChunk, None]:
        client = await self._get_client()
        payload = self._build_payload(messages, tools, options)
        payload["stream"] = True

        resp = await self._retry_request(client, "POST", "/chat/completions", payload)
        if resp is None or resp.status_code >= 400:
            body = resp.text[:300] if resp else "no response"
            yield {"type": "error", "message": f"Volcano API error {resp.status_code if resp else 'timeout'}: {body}"}
            return

        async for chunk in self._parse_sse(resp):
            yield chunk

    async def embedding(self, texts: list[str]) -> list[list[float]]:
        loop = asyncio.get_running_loop()
        results = []
        for text in texts:
            resp = await loop.run_in_executor(
                None,
                lambda t=text: self._ark.multimodal_embeddings.create(
                    model=ModelConfig.VOLCANO_EMBED_MODEL,
                    input=[{"type": "text", "text": t}],
                ),
            )
            results.append(list(resp.data.embedding))
        return results

    def _build_payload(
        self, messages: list[Message], tools: list[ToolDef] | None,
        options: ChatOptions | None
    ) -> dict:
        payload: dict[str, Any] = {
            "model": ModelConfig.VOLCANO_CHAT_MODEL,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if options:
            if "temperature" in options:
                payload["temperature"] = options["temperature"]
            if "max_tokens" in options:
                payload["max_tokens"] = options["max_tokens"]
        return payload

    async def _parse_sse(self, resp: httpx.Response) -> AsyncGenerator[StreamChunk, None]:
        accumulated_content = ""
        accumulated_tool_calls: list[dict] = []
        in_fc_block = False
        fc_buffer = ""

        async for line in resp.aiter_lines():
            if not line or not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                continue

            data = json.loads(data_str)
            choice = data.get("choices", [{}])[0]
            delta = choice.get("delta", {})

            if "reasoning_content" in delta:
                yield {"type": "thinking", "content": delta["reasoning_content"]}

            if "content" in delta and delta["content"]:
                text = delta["content"]

                if in_fc_block or "<|FunctionCallBegin|>" in text:
                    in_fc_block = True
                    fc_buffer += text

                    if "<|FunctionCallEnd|>" in fc_buffer:
                        in_fc_block = False
                        validated = self._parse_doubao_fc(fc_buffer)
                        fc_buffer = ""
                        if validated:
                            yield {"type": "tool_calls", "tool_calls": validated}
                            return
                    continue

                accumulated_content += text
                yield {"type": "token", "content": text}

            if "tool_calls" in delta:
                for tc in delta["tool_calls"]:
                    idx = tc.get("index", 0)
                    while len(accumulated_tool_calls) <= idx:
                        accumulated_tool_calls.append({"name": "", "arguments": ""})
                    if "function" in tc:
                        if "name" in tc["function"]:
                            accumulated_tool_calls[idx]["name"] = tc["function"]["name"]
                        if "arguments" in tc["function"]:
                            accumulated_tool_calls[idx]["arguments"] += tc["function"]["arguments"]

            if choice.get("finish_reason"):
                if accumulated_tool_calls:
                    validated = self._validate_tool_calls(accumulated_tool_calls)
                    if validated:
                        yield {"type": "tool_calls", "tool_calls": validated}
                        return

        if accumulated_content:
            yield {"type": "done", "content": accumulated_content}

    @staticmethod
    def _parse_doubao_fc(text: str) -> list[dict] | None:
        import re
        m = re.search(r"<\|FunctionCallBegin\|>\s*(.*?)\s*<\|FunctionCallEnd\|>", text, re.DOTALL)
        if not m:
            return None
        raw = m.group(1).strip()
        if not raw:
            return None
        try:
            tools = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(tools, list):
            tools = [tools]
        result = []
        for i, t in enumerate(tools):
            name = t.get("name", "")
            params = t.get("parameters", t.get("arguments", {}))
            if isinstance(params, str):
                try:
                    params = json.loads(params)
                except json.JSONDecodeError:
                    pass
            args_str = json.dumps(params, ensure_ascii=False) if isinstance(params, dict) else str(params)
            result.append({
                "id": f"call_{name}_{i}",
                "name": name,
                "args": params if isinstance(params, dict) else {},
            })
        return result if result else None

    def _validate_tool_calls(self, raw: list[dict]) -> list[dict] | None:
        validated = []
        for tc in raw:
            if not tc["name"]:
                continue
            try:
                args = json.loads(tc["arguments"])
            except json.JSONDecodeError:
                logger.warning("tool_args_parse_fail", name=tc["name"], args=tc["arguments"])
                continue
            validated.append({
                "id": f"call_{tc['name']}",
                "name": tc["name"],
                "args": args,
            })
        return validated if validated else None


# ---------- MiniMax 客户端 (降级) ----------

class MiniMaxClient(_BaseClient):
    def __init__(self, api_key: str | None = None):
        key = api_key or os.environ.get("MINIMAX_API_KEY", "")
        super().__init__(base_url=ModelConfig.MINIMAX_BASE, api_key=key)

    async def chat_stream(
        self, messages: list[Message], tools: list[ToolDef] | None = None,
        options: ChatOptions | None = None
    ) -> AsyncGenerator[StreamChunk, None]:
        client = await self._get_client()
        payload = {
            "model": ModelConfig.MINIMAX_MODEL,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        if options and "temperature" in options:
            payload["temperature"] = options["temperature"]
        if options and "max_tokens" in options:
            payload["max_tokens"] = options["max_tokens"]

        resp = await self._retry_request(client, "POST", "/chat/completions", payload)
        if resp is None or resp.status_code >= 400:
            yield {"type": "error", "message": f"MiniMax API error: {resp.status_code if resp else 'timeout'}"}
            return

        async for chunk in self._parse_sse(resp):
            yield chunk

    async def _parse_sse(self, resp: httpx.Response) -> AsyncGenerator[StreamChunk, None]:
        accumulated_content = ""
        accumulated_tool_calls: list[dict] = []

        async for line in resp.aiter_lines():
            if not line or not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                continue

            data = json.loads(data_str)
            choice = data.get("choices", [{}])[0]
            delta = choice.get("delta", {})

            if "content" in delta and delta["content"]:
                accumulated_content += delta["content"]
                yield {"type": "token", "content": delta["content"]}

            if "tool_calls" in delta:
                for tc in delta["tool_calls"]:
                    idx = tc.get("index", 0)
                    while len(accumulated_tool_calls) <= idx:
                        accumulated_tool_calls.append({"name": "", "arguments": ""})
                    func = tc.get("function", {})
                    if "name" in func:
                        accumulated_tool_calls[idx]["name"] = func["name"]
                    if "arguments" in func:
                        accumulated_tool_calls[idx]["arguments"] += func["arguments"]

            if choice.get("finish_reason"):
                if accumulated_tool_calls:
                    validated = self._validate_calls(accumulated_tool_calls)
                    if validated:
                        yield {"type": "tool_calls", "tool_calls": validated}
                        return

        if accumulated_content:
            yield {"type": "done", "content": accumulated_content}

    def _validate_calls(self, raw: list[dict]) -> list[dict] | None:
        validated = []
        for tc in raw:
            if not tc["name"]:
                continue
            try:
                args = json.loads(tc["arguments"])
            except json.JSONDecodeError:
                continue
            validated.append({
                "id": f"call_{tc['name']}",
                "type": "function",
                "function": {"name": tc["name"], "arguments": json.dumps(args, ensure_ascii=False)},
            })
        return validated if validated else None


# ---------- 降级 LLM 客户端 ----------

class LLMClient:
    def __init__(self):
        self._primary: VolcanoClient | None = None
        self._fallback: MiniMaxClient | None = None

    async def _ensure_clients(self):
        if self._primary is None:
            self._primary = VolcanoClient()
        if self._fallback is None:
            self._fallback = MiniMaxClient()

    async def chat_stream(
        self, messages: list[Message], tools: list[ToolDef] | None = None,
        scenario: str = "summary", max_tokens: int | None = None
    ) -> AsyncGenerator[StreamChunk, None]:
        await self._ensure_clients()
        options = ChatOptions(**ModelConfig.SCENARIOS.get(scenario, ModelConfig.SCENARIOS["summary"]))
        if max_tokens is not None:
            options["max_tokens"] = max_tokens

        primary_error = False
        primary_msg = ""
        async for chunk in self._primary.chat_stream(messages, tools, options):
            if chunk["type"] == "error":
                primary_error = True
                primary_msg = chunk.get("message", "")
                logger.warning("llm_primary_failed", fallback="minimax", error=primary_msg)
                break
            yield chunk

        if primary_error:
            async for chunk in self._fallback.chat_stream(messages, tools, options):
                if chunk["type"] == "error":
                    yield {"type": "error", "message": f"所有 LLM 服务不可用。主: {primary_msg}, 备: {chunk.get('message','')}"}
                    return
                yield chunk

    async def embedding(self, texts: list[str]) -> list[list[float]]:
        await self._ensure_clients()
        return await self._primary.embedding(texts)

    async def close(self):
        for client in (self._primary, self._fallback):
            if client:
                await client.close()
