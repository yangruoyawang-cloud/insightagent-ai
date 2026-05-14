from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class FeedbackItem:
    feedback_id: str
    review_text: str
    rating: int | None = None
    platform: str = "Unknown"
    date: str = ""
    product: str = ""
    source_type: str = "review"
    sentiment: str = "neutral"
    topic: str = "other"
    severity: str = "low"
    source_row: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InsightCluster:
    topic: str
    count: int
    negative_ratio: float
    severity: str
    summary: str
    confidence: float
    evidence_ids: list[str] = field(default_factory=list)

    @property
    def evidence_status(self) -> str:
        return "sufficient" if len(self.evidence_ids) >= 3 else "insufficient"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence_status"] = self.evidence_status
        return data


@dataclass
class EvidenceResult:
    feedback_id: str
    quote: str
    platform: str
    date: str
    rating: int | None
    sentiment: str
    severity: str
    relevance_score: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
