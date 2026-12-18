"""
L5 — API Schemas

Pydantic v2 request and response models for the REST API.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.config.cache_config import CachePolicy, MatchMode


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)


class ChatResponseSchema(BaseModel):
    answer: str
    tool: str | None = None
    args: dict[str, Any] = Field(default_factory=dict)
    hit: bool = False
    latency_ms: float
    match_type: str = "miss"
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)


class ConfigUpdateRequest(BaseModel):
    capacity: int | None = Field(None, ge=1)
    ttl_seconds: float | None = Field(None, ge=0.0)
    window_size: int | None = Field(None, ge=1)
    hit_rate_threshold: float | None = Field(None, ge=0.0, le=1.0)
    tool_delay_seconds: float | None = Field(None, ge=0.0)
    policy: CachePolicy | None = None
    match_mode: MatchMode | None = None
    similarity_threshold: float | None = Field(None, ge=0.0, le=1.0)


class ConfigResponseSchema(BaseModel):
    status: str
    config: dict[str, Any]


class FunctionStatsSchema(BaseModel):
    ttl_seconds: float | None = None
    match_mode: str = "exact"
    similarity_threshold: float | None = None
    hits: int = 0
    exact_hits: int = 0
    semantic_hits: int = 0
    misses: int = 0
    total: int = 0
    hit_rate: float = 0.0
    cached_entries: int = 0


class StatsResponseSchema(BaseModel):
    model_config = ConfigDict(extra="allow")
    policy: str
    active_policy: str
    match_mode: str = "exact"
    similarity_threshold: float = 0.75
    capacity: int
    size: int
    ttl_seconds: float
    hits: int
    exact_hits: int = 0
    semantic_hits: int = 0
    misses: int
    evictions: int
    total: int
    hit_rate: float
    shadow_stats: dict[str, float] | None = None
    switch_history_count: int | None = None
    functions: dict[str, FunctionStatsSchema] = Field(default_factory=dict)


class CacheClearResponseSchema(BaseModel):
    status: str
    message: str


class BenchmarkRequest(BaseModel):
    workload: str = "all"
    iterations: int = Field(default=100, ge=1, le=10000)


class BenchmarkResponseSchema(BaseModel):
    status: str
    message: str
    results: Any | None = None


class HealthResponseSchema(BaseModel):
    status: str = "ok"
    version: str = "1.0.0"
    active_policy: str
