from __future__ import annotations

import csv
import io
import re
from collections import OrderedDict
from typing import Iterable

from .models import FeedbackItem


TOPIC_KEYWORDS: dict[str, list[str]] = {
    "电池续航": [
        "电池", "续航", "充电", "没电", "battery", "charge", "charging", "dies", "drains",
        "indicator",
    ],
    "清洗困难": [
        "清洗", "洗", "刀头", "刀片下面", "味道", "残留", "clean", "cleaning", "wash",
        "smell", "pulp", "blade area",
    ],
    "漏水密封": [
        "漏", "渗水", "密封", "密封圈", "杯盖", "盖子", "leak", "leaked", "lid",
        "seal", "rubber",
    ],
    "搅拌力不足": [
        "打不动", "冰块", "冷冻", "功率", "电机", "搅拌", "果块", "blade", "motor",
        "powerful", "frozen", "stuck", "chunks", "smoothie",
    ],
    "包装物流": [
        "包装", "物流", "快递", "外箱", "破损", "划痕", "delivery", "shipping",
        "package", "packaging", "box", "arrived",
    ],
    "客服售后": [
        "客服", "售后", "退换", "补发", "回复", "return", "replacement", "support",
        "customer service", "seller",
    ],
    "便携容量": [
        "便携", "容量", "办公室", "包", "车杯架", "小巧", "portable", "carry",
        "desk", "cup holder", "size",
    ],
    "噪音震动": [
        "声音", "噪音", "震动", "吵", "noise", "loud", "rattles", "vibration",
        "high-pitched",
    ],
    "耐用质量": [
        "坏", "耐用", "质量", "接触不良", "塑料", "裂", "防水", "broke", "stopped",
        "durability", "fragile", "quality", "loose",
    ],
    "性价比正向": [
        "性价比", "价格", "满意", "好看", "方便", "不错", "value", "satisfied",
        "great", "good", "like", "cute", "works well",
    ],
}

NEGATIVE_WORDS = [
    "差", "不好", "麻烦", "失望", "坏", "漏", "慢", "不耐用", "不行", "担心", "尴尬",
    "disappointing", "annoying", "weak", "leak", "leaked", "broke", "stopped", "cheap",
    "not", "no response", "hard", "difficult", "failed",
]

POSITIVE_WORDS = [
    "好", "不错", "满意", "方便", "喜欢", "漂亮", "快", "great", "good", "perfect",
    "satisfied", "like", "friendly", "works", "value",
]

HIGH_SEVERITY_WORDS = [
    "漏", "坏", "不能用", "接触不良", "防水", "退货", "no response", "stopped working",
    "leaked", "leak", "broke", "return", "replacement", "motor issue",
]


def normalize_text(text: str) -> str:
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    return text


def split_raw_reviews(raw_text: str) -> list[str]:
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    chunks = re.split(r"\n+|(?:Review\s*\d+\s*[:：])|(?:评论\s*\d+\s*[:：])", text)
    reviews: list[str] = []
    for chunk in chunks:
        item = normalize_text(chunk.strip(" -•\t"))
        if len(item) >= 5:
            reviews.append(item)
    return reviews


def _safe_int(value: str | int | float | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return max(1, min(5, int(float(value))))
    except (TypeError, ValueError):
        return None


def detect_sentiment(text: str, rating: int | None = None) -> str:
    if rating is not None:
        if rating <= 2:
            return "negative"
        if rating >= 4:
            return "positive"
        return "neutral"

    lowered = text.lower()
    neg_score = sum(1 for word in NEGATIVE_WORDS if word.lower() in lowered)
    pos_score = sum(1 for word in POSITIVE_WORDS if word.lower() in lowered)
    if neg_score > pos_score:
        return "negative"
    if pos_score > neg_score:
        return "positive"
    return "neutral"


def assign_topic(text: str) -> str:
    lowered = text.lower()
    scores: dict[str, int] = {}
    for topic, keywords in TOPIC_KEYWORDS.items():
        scores[topic] = sum(1 for kw in keywords if kw.lower() in lowered)
    best_topic, best_score = max(scores.items(), key=lambda x: x[1])
    return best_topic if best_score > 0 else "其他反馈"


def assign_severity(text: str, sentiment: str, rating: int | None = None) -> str:
    lowered = text.lower()
    high_hit = any(word.lower() in lowered for word in HIGH_SEVERITY_WORDS)
    if rating == 1 or (sentiment == "negative" and high_hit):
        return "high"
    if sentiment == "negative" or rating == 2:
        return "medium"
    return "low"


def clean_feedback_rows(rows: Iterable[dict[str, str]], default_product: str = "") -> list[FeedbackItem]:
    deduped: OrderedDict[str, dict[str, str]] = OrderedDict()
    for idx, row in enumerate(rows, start=1):
        text = normalize_text(
            row.get("review_text")
            or row.get("text")
            or row.get("feedback_text")
            or row.get("comment")
            or ""
        )
        if not text:
            continue
        key = re.sub(r"\W+", "", text.lower())
        if key not in deduped:
            deduped[key] = {**row, "_source_row": str(idx), "review_text": text}

    items: list[FeedbackItem] = []
    for idx, row in enumerate(deduped.values(), start=1):
        rating = _safe_int(row.get("rating"))
        text = row["review_text"]
        sentiment = detect_sentiment(text, rating)
        topic = assign_topic(text)
        severity = assign_severity(text, sentiment, rating)
        items.append(
            FeedbackItem(
                feedback_id=row.get("review_id") or f"FB-{idx:04d}",
                review_text=text,
                rating=rating,
                platform=row.get("platform") or "Unknown",
                date=row.get("date") or "",
                product=row.get("product") or default_product,
                source_type=row.get("source_type") or "review",
                sentiment=sentiment,
                topic=topic,
                severity=severity,
                source_row=_safe_int(row.get("_source_row")),
            )
        )
    return items


def parse_csv_bytes(data: bytes, default_product: str = "") -> list[FeedbackItem]:
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    return clean_feedback_rows(reader, default_product=default_product)


def parse_txt_bytes(data: bytes, default_product: str = "") -> list[FeedbackItem]:
    text = data.decode("utf-8-sig", errors="replace")
    rows = [{"review_text": review, "product": default_product, "source_type": "review"} for review in split_raw_reviews(text)]
    return clean_feedback_rows(rows, default_product=default_product)


def parse_excel_bytes(data: bytes, default_product: str = "") -> list[FeedbackItem]:
    try:
        import pandas as pd
    except ImportError as exc:
        raise RuntimeError("当前环境缺少 Excel 解析组件，请先上传 CSV/TXT。") from exc

    try:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None)
    except Exception as exc:
        raise RuntimeError("Excel 解析失败，请确认文件中包含评论文本列。") from exc

    rows: list[dict[str, str]] = []
    for sheet_name, frame in sheets.items():
        frame = frame.fillna("")
        for row in frame.to_dict(orient="records"):
            normalized = {str(key).strip(): str(value).strip() for key, value in row.items()}
            normalized.setdefault("source_type", f"excel:{sheet_name}")
            rows.append(normalized)
    return clean_feedback_rows(rows, default_product=default_product)


def parse_raw_text(raw_text: str, default_product: str = "") -> list[FeedbackItem]:
    rows = [{"review_text": review, "product": default_product, "source_type": "review"} for review in split_raw_reviews(raw_text)]
    return clean_feedback_rows(rows, default_product=default_product)
