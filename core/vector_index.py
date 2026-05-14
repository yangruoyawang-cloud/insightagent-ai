from __future__ import annotations

import math
import re
from collections import Counter

from .models import EvidenceResult, FeedbackItem


def _tokens(text: str) -> list[str]:
    lowered = text.lower()
    latin = re.findall(r"[a-z0-9]+", lowered)
    chinese = re.findall(r"[\u4e00-\u9fff]", text)
    chinese_bigrams = [a + b for a, b in zip(chinese, chinese[1:])]
    return latin + chinese + chinese_bigrams


def _vectorize(text: str) -> dict[str, float]:
    counts = Counter(_tokens(text))
    norm = math.sqrt(sum(v * v for v in counts.values())) or 1.0
    return {k: v / norm for k, v in counts.items()}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(value * b.get(key, 0.0) for key, value in a.items())


class SimpleVectorIndex:
    """Tiny in-memory fallback used when Chroma/FAISS are not installed."""

    def __init__(self, items: list[FeedbackItem]):
        self.items = items
        self.vectors = {item.feedback_id: _vectorize(item.review_text) for item in items}

    def search(self, query: str, top_k: int = 5, topic: str | None = None) -> list[EvidenceResult]:
        qv = _vectorize(query)
        scored: list[tuple[float, FeedbackItem]] = []
        for item in self.items:
            if topic and item.topic != topic:
                continue
            score = _cosine(qv, self.vectors[item.feedback_id])
            scored.append((score, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        results: list[EvidenceResult] = []
        for score, item in scored[:top_k]:
            results.append(
                EvidenceResult(
                    feedback_id=item.feedback_id,
                    quote=item.review_text,
                    platform=item.platform,
                    date=item.date,
                    rating=item.rating,
                    sentiment=item.sentiment,
                    severity=item.severity,
                    relevance_score=round(float(score), 3),
                )
            )
        return results
