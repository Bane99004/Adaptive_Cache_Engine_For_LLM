"""
L5 — Chat Router
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
import traceback

from src.agent import Agent
from src.api.dependencies import get_agent
from src.api.schemas import ChatRequest, ChatResponseSchema

router = APIRouter(tags=["Chat"])


@router.post("/chat", response_model=ChatResponseSchema)
def chat_endpoint(
    payload: ChatRequest,
    agent: Agent = Depends(get_agent),
) -> ChatResponseSchema:
    """Process a user prompt through the Gemini Agent and cached tools."""
    try:
        response = agent.chat(payload.message)
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return ChatResponseSchema(
        answer=response.answer,
        tool=response.tool,
        args=response.args,
        hit=response.hit,
        latency_ms=response.latency_ms,
        match_type=response.match_type,
        tool_calls=response.tool_calls,
    )