"""
L2 — Semantic Similarity Matcher (Google GenAI SDK)

Uses `google-genai` (`gemini-embedding-001`) with `GOOGLE_API_KEY` or `GEMINI_API_KEY`
to generate embeddings and compute cosine similarity.
"""

from __future__ import annotations

import os
from typing import Any, Sequence

import numpy as np
from dotenv import load_dotenv
from google import genai

load_dotenv()

def args_to_text(args: dict[str, Any] | None) -> str:
    """Convert tool arguments into a plain string for embedding."""
    if not args:
        return ""
    return " ".join(str(v).strip() for _, v in sorted(args.items()) if v is not None).strip()

def cosine_similarity(v1: Sequence[float], v2: Sequence[float]) -> float:
    """Compute cosine similarity in [0.0, 1.0] between two vectors."""
    a = np.asarray(v1, dtype=np.float64)
    b = np.asarray(v2, dtype=np.float64)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return max(0.0, min(1.0, float(np.dot(a, b) / denom))) if denom > 0.0 else 0.0


class SemanticMatcher:
    """Generates Google Gemini embeddings and scores cosine similarity."""

    def __init__(self, api_key: str | None = None, model: str = "gemini-embedding-001") -> None:
        self._api_key = api_key
        self._model = model
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client | None:
        if self._client is None:
            key = self._api_key or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
            if key:
                self._client = genai.Client(api_key=key)
        return self._client

    def embed(self, args: dict[str, Any] | None) -> list[float] | None:
        """Generate an embedding vector for *args* via Google GenAI, or None if unavailable."""
        text = args_to_text(args)
        client = self._get_client()
        if not text or client is None:
            return None

        try:
            result = client.models.embed_content(model=self._model, contents=text)
            if result.embeddings and result.embeddings[0].values is not None:
                return list(result.embeddings[0].values)
        except Exception:
            pass
        return None

    @staticmethod
    def score(vec_a: Sequence[float] | None, vec_b: Sequence[float] | None) -> float:
        """Compute cosine similarity between two embeddings."""
        if vec_a is None or vec_b is None:
            return 0.0
        return cosine_similarity(vec_a, vec_b)
