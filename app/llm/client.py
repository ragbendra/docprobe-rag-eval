"""The only module that talks to a model: timeouts, retries with backoff, token counting
and a fake mode all live here."""
from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass, field

import httpx

from app.config import Settings
from app.llm import fake


class LLMError(Exception):
    """A clean, user-safe error after retries are used up."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON text; the agent validates it


@dataclass
class LLMResponse:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class LLMClient:
    RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504}

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None, sleep=time.sleep):
        self.s = settings
        self.sleep = sleep
        self.offline = settings.llm_mode == "fake"
        if not self.offline and not (settings.llm_base_url and settings.llm_model):
            raise LLMError("LLM_MODE=real needs LLM_BASE_URL and LLM_MODEL (and usually LLM_API_KEY).")
        self._http = None if self.offline else httpx.Client(timeout=settings.llm_timeout, transport=transport)

    def chat(self, messages: list[dict], tools: list[dict] | None = None, *, task: str = "agent",
             model: str | None = None, json_mode: bool = False) -> LLMResponse:
        if self.offline:
            out = fake.respond(task, messages, tools)
            out.input_tokens = estimate_tokens(json.dumps(messages))
            out.output_tokens = estimate_tokens(out.content + "".join(c.arguments for c in out.tool_calls))
            return out

        body: dict = {"model": model or self.s.llm_model, "messages": messages, "temperature": 0}
        if tools:
            body["tools"] = tools
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        data = self._post(body)
        try:
            msg = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("The model API returned an unexpected response shape.") from exc
        usage = data.get("usage") or {}
        return LLMResponse(
            content=msg.get("content") or "",
            tool_calls=[ToolCall(c["id"], c["function"]["name"], c["function"].get("arguments") or "{}")
                        for c in (msg.get("tool_calls") or [])],
            input_tokens=usage.get("prompt_tokens") or estimate_tokens(json.dumps(messages)),
            output_tokens=usage.get("completion_tokens") or estimate_tokens(msg.get("content") or ""),
        )

    def _post(self, body: dict) -> dict:
        url = self.s.llm_base_url.rstrip("/") + "/chat/completions"
        headers = {"Authorization": f"Bearer {self.s.llm_api_key}"} if self.s.llm_api_key else {}
        last = "unknown error"
        for attempt in range(self.s.llm_retries + 1):
            wait = 2 ** attempt + random.random()
            try:
                r = self._http.post(url, json=body, headers=headers)
                if r.status_code == 200:
                    return r.json()
                last = f"HTTP {r.status_code}"
                if r.status_code not in self.RETRY_STATUS:
                    break
                retry_after = r.headers.get("retry-after", "")
                if retry_after.replace(".", "", 1).isdigit():
                    wait = min(float(retry_after), 60.0)
            except httpx.TimeoutException:
                last = "timeout"
            except (httpx.TransportError, ValueError) as exc:
                last = type(exc).__name__
            if attempt < self.s.llm_retries:
                self.sleep(wait)
        kind = "rate limit" if last == "HTTP 429" else last
        raise LLMError(f"The model API call failed ({kind}).")
