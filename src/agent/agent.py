"""
L4 — Trip Planner Agent (Gemini Primary + OpenAI Fallback)
"""

from __future__ import annotations

import inspect
import json
import os
import time
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from openai import OpenAI

from src.agent.schemas import ChatResponse
from src.tools import TOOLS

load_dotenv()

_SYSTEM_PROMPT = (
    "You are a fast Trip Planner assistant.\n"
    "Strict tool-calling rules:\n"
    "1. If the user names a landmark or monument (e.g. 'Gateway of India', 'Eiffel Tower'), "
    "resolve it to its city name (e.g. 'Mumbai', 'Paris') for `get_weather(city)`.\n"
    "2. Call `get_weather(city)` AT MOST ONCE with only the city name.\n"
    "3. Call `scrape_web(query_or_url)` AT MOST ONCE with a short query like '<City or Place> tourism'.\n"
    "4. Request both tools together in your first response, and NEVER call either tool a second time.\n"
    "5. As soon as tool outputs arrive, immediately write a concise trip plan "
    "(weather summary, packing/timing tips, and top places to visit)."
)

_OPENAI_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": fn.__name__,
            "description": (fn.__doc__ or "").strip(),
            "parameters": {
                "type": "object",
                "properties": {k: {"type": "string"} for k in inspect.signature(fn).parameters},
                "required": list(inspect.signature(fn).parameters),
            },
        },
    }
    for fn in TOOLS
]


class Agent:
    """Trip Planner agent using Gemini with automatic fallback to OpenAI."""

    def __init__(self, model: str = "gemini-3.5-flash-lite", openai_model: str = "gpt-4o-mini") -> None:
        self.model = model
        self.openai_model = openai_model
        self._tools = {fn.__name__: fn for fn in TOOLS}

        gemini_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        oai_key = os.getenv("OPENAI_API_KEY")
        if not gemini_key and not oai_key:
            raise ValueError("Set GOOGLE_API_KEY/GEMINI_API_KEY or OPENAI_API_KEY in .env.")

        self._client = genai.Client(api_key=gemini_key) if gemini_key else None
        self._openai_client = OpenAI(api_key=oai_key) if oai_key else None

    def _call_tool(self, name: str, args: dict[str, Any], calls: list[dict[str, Any]]) -> Any:
        fn = self._tools[name]
        result = fn(**args)
        calls.append({
            "tool": name, "args": args,
            "hit": getattr(fn, "_last_hit", False),
            "match_type": getattr(fn, "_last_match_type", "miss"),
            "similarity": getattr(fn, "_last_similarity", 0.0),
        })
        return result

    def _run_gemini(self, msg: str) -> tuple[str, list[dict[str, Any]]]:
        contents: list[Any] = [{"role": "user", "parts": [{"text": msg}]}]
        cfg = types.GenerateContentConfig(
            system_instruction=_SYSTEM_PROMPT, tools=TOOLS,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            temperature=0.0,
        )
        calls: list[dict[str, Any]] = []
        resp = None
        for _ in range(5):
            resp = self._client.models.generate_content(model=self.model, contents=contents, config=cfg)  # type: ignore[union-attr]
            if not resp.function_calls:
                break
            contents.append(resp.candidates[0].content)
            parts = [
                types.Part.from_function_response(
                    name=c.name, response={"result": self._call_tool(c.name, dict(c.args or {}), calls)}
                )
                for c in resp.function_calls
            ]
            contents.append({"role": "user", "parts": parts})
        return (resp.text or "") if resp else "", calls

    def _run_openai(self, msg: str) -> tuple[str, list[dict[str, Any]]]:
        msgs: list[Any] = [{"role": "system", "content": _SYSTEM_PROMPT}, {"role": "user", "content": msg}]
        calls: list[dict[str, Any]] = []
        for _ in range(5):
            resp = self._openai_client.chat.completions.create(  # type: ignore[union-attr]
                model=self.openai_model, messages=msgs, tools=_OPENAI_TOOLS, temperature=0.0
            )
            m = resp.choices[0].message
            if not m.tool_calls:
                return m.content or "", calls
            msgs.append(m)
            for tc in m.tool_calls:
                out = self._call_tool(tc.function.name, json.loads(tc.function.arguments or "{}"), calls)
                msgs.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(out, default=str)})
        return "", calls

    def chat(self, msg: str) -> ChatResponse:
        """Process a trip prompt through Gemini, falling back to OpenAI on error."""
        start = time.perf_counter()
        if self._client is not None and self.model:
            try:
                answer, calls = self._run_gemini(msg)
            except Exception as exc:
                if self._openai_client is None:
                    raise exc
                print(f"[Agent] Gemini failed ({exc}); falling back to {self.openai_model}.")
                answer, calls = self._run_openai(msg)
        elif self._openai_client is not None:
            answer, calls = self._run_openai(msg)
        else:
            raise ValueError("Set a valid Gemini model/key or OPENAI_API_KEY in .env.")

        latency_ms = (time.perf_counter() - start) * 1000.0
        if not calls:
            return ChatResponse(answer=answer, latency_ms=latency_ms)

        types_seen = {c["match_type"] for c in calls}
        return ChatResponse(
            answer=answer,
            tool=", ".join(c["tool"] for c in calls),
            args=calls[0]["args"] if len(calls) == 1 else {c["tool"]: c["args"] for c in calls},
            hit=all(c["hit"] for c in calls),
            latency_ms=latency_ms,
            match_type=next(iter(types_seen)) if len(types_seen) == 1 else "mixed",
            tool_calls=calls,
        )
