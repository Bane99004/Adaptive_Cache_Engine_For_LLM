"""
L4 — Agent Response Schema
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ChatResponse:
    """Standard response returned by Agent.chat(msg)."""

    answer: str
    tool: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    hit: bool = False
    latency_ms: float = 0.0
    match_type: str = "miss"
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
