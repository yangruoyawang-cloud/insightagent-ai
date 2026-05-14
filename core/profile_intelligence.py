from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from .cleaning import TOPIC_KEYWORDS
from .models import FeedbackItem, InsightCluster


TOPIC_POSITIONING = {
    "便携容量": "轻便、适合随身携带和办公室使用",
    "性价比正向": "适合价格敏感、希望快速上手的入门用户",
    "搅拌力不足": "更适合软水果、蛋白粉等轻量饮品，不适合作为强力破壁机替代品",
    "清洗困难": "需要把清洗便利性讲清楚，否则会影响复购和推荐",
    "漏水密封": "便携卖点需要谨慎表达，重点说明正确安装和携带边界",
    "电池续航": "适合短时、轻量使用场景，不宜过度承诺续航",
}

TOPIC_RISK_CLAIMS = {
    "漏水密封": "避免直接承诺“完全不漏水”，应说明密封圈安装和携带方式。",
    "电池续航": "避免夸大续航和单次充电可用次数。",
    "搅拌力不足": "避免强调强力碎冰或浓稠食材处理能力。",
    "清洗困难": "避免只说“非常好洗”，应补充刀头和杯底清洁方法。",
    "耐用质量": "避免暗示长期高强度使用无风险。",
    "客服售后": "避免模糊售后承诺，应写清楚补发、换货和排查流程。",
}

SCENARIO_KEYWORDS = {
    "办公室用户": ["办公室", "办公", "desk", "office"],
    "健身/蛋白粉用户": ["健身", "蛋白粉", "protein", "gym"],
    "旅行/通勤用户": ["旅行", "通勤", "包里", "carry", "travel", "portable"],
    "宿舍/小空间用户": ["宿舍", "小巧", "dorm", "small kitchen"],
    "送礼用户": ["送礼", "礼物", "gift"],
}


def feedback_key(item: FeedbackItem) -> str:
    text = re.sub(r"\W+", "", item.review_text.lower())
    return text[:220]


def merge_feedback_items(
    existing_items: list[FeedbackItem],
    incoming_items: list[FeedbackItem],
) -> tuple[list[FeedbackItem], list[FeedbackItem], int]:
    seen = {feedback_key(item) for item in existing_items}
    used_ids = {item.feedback_id for item in existing_items}
    merged = list(existing_items)
    added: list[FeedbackItem] = []
    duplicate_count = 0
    for item in incoming_items:
        key = feedback_key(item)
        if key in seen:
            duplicate_count += 1
            continue
        seen.add(key)
        if item.feedback_id in used_ids:
            item.feedback_id = f"FB-{len(merged) + 1:04d}"
        used_ids.add(item.feedback_id)
        merged.append(item)
        added.append(item)
    return merged, added, duplicate_count


def topic_counts(items: list[FeedbackItem]) -> dict[str, int]:
    return dict(Counter(item.topic for item in items))


def sentiment_counts(items: list[FeedbackItem]) -> dict[str, int]:
    return dict(Counter(item.sentiment for item in items))


def _short_quote(text: str, limit: int = 86) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _example_quotes(items: list[FeedbackItem], topic: str, limit: int = 2) -> list[str]:
    topic_items = [item for item in items if item.topic == topic]
    topic_items.sort(key=lambda item: (item.sentiment != "negative", item.rating or 3))
    return [_short_quote(item.review_text) for item in topic_items[:limit]]


def _infer_target_users(items: list[FeedbackItem]) -> list[str]:
    text_blob = " ".join(item.review_text.lower() for item in items)
    users = [label for label, words in SCENARIO_KEYWORDS.items() if any(word.lower() in text_blob for word in words)]
    return users[:4] or ["需要更多场景证据"]


def _format_strengths(items: list[FeedbackItem]) -> list[dict[str, Any]]:
    grouped: dict[str, list[FeedbackItem]] = defaultdict(list)
    for item in items:
        grouped[item.topic].append(item)

    candidates = []
    for topic, topic_items in grouped.items():
        positive_count = sum(1 for item in topic_items if item.sentiment == "positive")
        neutral_count = sum(1 for item in topic_items if item.sentiment == "neutral")
        score = positive_count + 0.35 * neutral_count
        if score <= 0:
            continue
        candidates.append((score, topic, positive_count, len(topic_items)))
    candidates.sort(reverse=True)

    strengths = []
    for _, topic, positive_count, count in candidates[:4]:
        if topic in {"其他反馈", "客服售后"} and positive_count == 0:
            continue
        strengths.append(
            {
                "卖点": topic,
                "说明": TOPIC_POSITIONING.get(topic, f"买家对「{topic}」有一定正向或中性反馈，可作为候选卖点继续验证。"),
                "证据": _example_quotes(items, topic, limit=2),
                "样本": count,
            }
        )
    return strengths or [
        {
            "卖点": "Evidence insufficient",
            "说明": "当前正向证据还不够稳定，暂不建议提炼明确卖点。",
            "证据": [],
            "样本": 0,
        }
    ]


def _format_pain_points(insights: list[InsightCluster], items: list[FeedbackItem]) -> list[dict[str, Any]]:
    pain_points = []
    for insight in insights[:5]:
        if insight.topic == "性价比正向" and insight.negative_ratio < 0.25:
            continue
        pain_points.append(
            {
                "问题": insight.topic,
                "提到次数": insight.count,
                "差评占比": round(insight.negative_ratio, 3),
                "处理优先级": {"high": "先处理", "medium": "要关注", "low": "先观察"}.get(insight.severity, insight.severity),
                "证据": _example_quotes(items, insight.topic, limit=2),
            }
        )
    return pain_points


def _infer_positioning(strengths: list[dict[str, Any]], pain_points: list[dict[str, Any]], total: int) -> str:
    if total < 8:
        return "Evidence insufficient：评论样本还不够，暂不建议形成稳定商品定位。"

    strength_labels = [item["卖点"] for item in strengths if item["卖点"] != "Evidence insufficient"]
    pain_labels = [item["问题"] for item in pain_points]
    direction_parts = [TOPIC_POSITIONING[label] for label in strength_labels[:2] if label in TOPIC_POSITIONING]
    boundary_parts = [TOPIC_POSITIONING[label] for label in pain_labels[:2] if label in TOPIC_POSITIONING]

    if direction_parts and boundary_parts:
        return f"当前更适合定位为：{direction_parts[0]}。同时需要明确边界：{boundary_parts[0]}。"
    if direction_parts:
        return f"当前更适合定位为：{direction_parts[0]}。"
    if boundary_parts:
        return f"当前定位仍需更多正向证据，但必须先说明边界：{boundary_parts[0]}。"
    return "当前评论能支撑基础使用反馈，但商品定位还需要更多高质量评论继续确认。"


def _profile_change_notes(
    previous_profile: dict[str, Any] | None,
    current_counts: dict[str, int],
    new_items: list[FeedbackItem],
) -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    previous_counts = (previous_profile or {}).get("topic_counts", {})
    new_counts = topic_counts(new_items)

    if not previous_counts:
        notes.append(
            {
                "类型": "首次画像",
                "结论": "已基于当前评论生成第一版商品画像，后续新增评论会用于追踪定位变化。",
                "证据": [],
            }
        )
        return notes

    for topic, count in sorted(new_counts.items(), key=lambda item: item[1], reverse=True)[:4]:
        old_count = int(previous_counts.get(topic, 0))
        if old_count == 0 and count >= 2:
            notes.append(
                {
                    "类型": "新出现的问题/卖点",
                    "结论": f"新增评论中开始集中出现「{topic}」，建议查看证据确认是否需要调整页面表达。",
                    "证据": _example_quotes(new_items, topic, limit=2),
                }
            )
        elif count >= 2:
            notes.append(
                {
                    "类型": "持续存在",
                    "结论": f"「{topic}」在新增评论中仍被反复提到，说明它仍然影响用户判断。",
                    "证据": _example_quotes(new_items, topic, limit=2),
                }
            )

    deltas = []
    for topic, current_count in current_counts.items():
        old_count = int(previous_counts.get(topic, 0))
        delta = current_count - old_count
        if abs(delta) >= 2:
            deltas.append((delta, topic, old_count, current_count))
    deltas.sort(key=lambda row: abs(row[0]), reverse=True)
    for delta, topic, old_count, current_count in deltas[:3]:
        direction = "增加" if delta > 0 else "减少"
        notes.append(
            {
                "类型": "主题变化",
                "结论": f"「{topic}」累计提到次数从 {old_count} 到 {current_count}，{direction} {abs(delta)} 条。",
                "证据": _example_quotes(new_items, topic, limit=1),
            }
        )

    return notes[:5] or [
        {
            "类型": "变化不明显",
            "结论": "新增评论暂时没有明显改变商品画像，建议继续观察。",
            "证据": [],
        }
    ]


def build_product_profile(
    project: dict[str, Any],
    items: list[FeedbackItem],
    insights: list[InsightCluster],
    new_items: list[FeedbackItem] | None = None,
    previous_profile: dict[str, Any] | None = None,
    knowledge_base: dict[str, str] | None = None,
) -> dict[str, Any]:
    new_items = new_items or []
    counts = topic_counts(items)
    strengths = _format_strengths(items)
    pain_points = _format_pain_points(insights, items)
    risk_claims = [
        TOPIC_RISK_CLAIMS[point["问题"]]
        for point in pain_points
        if point["问题"] in TOPIC_RISK_CLAIMS
    ][:5]
    if not risk_claims:
        risk_claims = ["Evidence insufficient：当前还没有足够证据形成明确风险承诺清单。"]

    profile = {
        "product_name": project.get("product_name", "未命名商品"),
        "platform": project.get("platform", "未填写"),
        "category": project.get("category", "未填写"),
        "sample_size": len(items),
        "new_sample_size": len(new_items),
        "last_updated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "positioning": _infer_positioning(strengths, pain_points, len(items)),
        "target_users": _infer_target_users(items),
        "strengths": strengths,
        "pain_points": pain_points,
        "risk_claims": risk_claims,
        "topic_counts": counts,
        "sentiment_counts": sentiment_counts(items),
        "change_notes": _profile_change_notes(previous_profile, counts, new_items),
        "knowledge_base": knowledge_base or {},
    }
    return profile


def _business_feature_matrix(items: list[FeedbackItem]) -> np.ndarray:
    """
    Build language-light features for the comment map.

    Raw TF-IDF made Chinese and English reviews separate by language, not by business meaning.
    This matrix instead uses bilingual topic keyword hits, assigned topic, sentiment, severity,
    rating, and text length so the map groups feedback by issue such as leak, battery, or cleaning.
    """
    topic_names = list(TOPIC_KEYWORDS) + ["其他反馈"]
    topic_index = {topic: idx for idx, topic in enumerate(topic_names)}
    sentiment_index = {"negative": 0, "neutral": 1, "positive": 2}
    severity_index = {"low": 0, "medium": 1, "high": 2}
    topic_width = len(topic_names)
    matrix = np.zeros((len(items), topic_width * 2 + 8), dtype=float)

    for row_idx, item in enumerate(items):
        lowered = item.review_text.lower()
        for topic, keywords in TOPIC_KEYWORDS.items():
            hit_count = sum(1 for keyword in keywords if keyword.lower() in lowered)
            if hit_count:
                matrix[row_idx, topic_index[topic]] = hit_count / max(1.0, math.sqrt(len(keywords)))

        assigned_topic = item.topic if item.topic in topic_index else "其他反馈"
        matrix[row_idx, topic_width + topic_index[assigned_topic]] = 2.8

        sentiment_col = topic_width * 2 + sentiment_index.get(item.sentiment, 1)
        matrix[row_idx, sentiment_col] = 0.75
        severity_col = topic_width * 2 + 3 + severity_index.get(item.severity, 0)
        matrix[row_idx, severity_col] = 0.55

        rating = item.rating or 3
        matrix[row_idx, topic_width * 2 + 6] = (rating - 3) / 2
        matrix[row_idx, topic_width * 2 + 7] = min(1.0, math.log1p(len(item.review_text)) / 7)

    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


def _pca_2d(matrix: np.ndarray) -> np.ndarray:
    if len(matrix) == 0:
        return np.zeros((0, 2))
    centered = matrix - matrix.mean(axis=0, keepdims=True)
    if np.allclose(centered, 0):
        return np.zeros((len(matrix), 2))
    u, s, _ = np.linalg.svd(centered, full_matrices=False)
    coords = u[:, :2] * s[:2]
    if coords.shape[1] == 1:
        coords = np.column_stack([coords[:, 0], np.zeros(len(coords))])
    scale = np.std(coords, axis=0, keepdims=True)
    return coords / np.where(scale == 0, 1, scale)


def _kmeans(
    matrix: np.ndarray,
    k: int,
    iterations: int = 35,
    initial_centers: np.ndarray | None = None,
) -> np.ndarray:
    n = len(matrix)
    if n == 0:
        return np.array([], dtype=int)
    k = max(1, min(k, n))
    if initial_centers is not None and len(initial_centers) >= k:
        centers = initial_centers[:k].copy()
    else:
        init_indices = np.linspace(0, n - 1, k, dtype=int)
        centers = matrix[init_indices].copy()
    labels = np.zeros(n, dtype=int)
    for _ in range(iterations):
        distances = ((matrix[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        new_labels = distances.argmin(axis=1)
        if np.array_equal(labels, new_labels):
            break
        labels = new_labels
        for cluster_id in range(k):
            members = matrix[labels == cluster_id]
            if len(members):
                centers[cluster_id] = members.mean(axis=0)
    return labels


def build_feedback_map(
    items: list[FeedbackItem],
    new_item_ids: set[str] | None = None,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    if len(items) < 4:
        return pd.DataFrame(), []
    new_item_ids = new_item_ids or set()
    matrix = _business_feature_matrix(items)
    coords = _pca_2d(matrix)
    topic_counter = Counter(item.topic for item in items)
    major_topics = [topic for topic, count in topic_counter.most_common(10) if count >= 3]
    cluster_count = min(10, max(2, len(major_topics) or round(math.sqrt(len(items) / 2))))
    initial_centers = None
    if major_topics:
        centers = []
        for topic in major_topics[:cluster_count]:
            topic_rows = np.array([idx for idx, item in enumerate(items) if item.topic == topic])
            centers.append(matrix[topic_rows].mean(axis=0))
        initial_centers = np.vstack(centers)
    labels = _kmeans(matrix, cluster_count, initial_centers=initial_centers)

    label_to_name = {}
    used_names: Counter[str] = Counter()
    for label in sorted(set(labels)):
        cluster_items = [item for item, item_label in zip(items, labels, strict=False) if item_label == label]
        top_topic = Counter(item.topic for item in cluster_items).most_common(1)[0][0]
        used_names[top_topic] += 1
        label_to_name[int(label)] = f"{top_topic}区" if used_names[top_topic] == 1 else f"{top_topic}区 {used_names[top_topic]}"

    rows = []
    for item, coord, label in zip(items, coords, labels, strict=False):
        rows.append(
            {
                "x": float(coord[0]),
                "y": float(coord[1]),
                "区域": label_to_name[int(label)],
                "主题": item.topic,
                "情感": {"negative": "差评", "neutral": "中性", "positive": "好评"}.get(item.sentiment, item.sentiment),
                "是否新增": "新增评论" if item.feedback_id in new_item_ids else "已有评论",
                "评论": _short_quote(item.review_text, limit=96),
                "评分": item.rating or "未知",
            }
        )
    frame = pd.DataFrame(rows)

    summaries = []
    for label in sorted(set(labels)):
        cluster_items = [item for item, item_label in zip(items, labels, strict=False) if item_label == label]
        top_topic = Counter(item.topic for item in cluster_items).most_common(1)[0][0]
        negative_count = sum(1 for item in cluster_items if item.sentiment == "negative")
        summaries.append(
            {
                "区域": label_to_name[int(label)],
                "主要主题": top_topic,
                "评论数": len(cluster_items),
                "差评占比": round(negative_count / len(cluster_items), 3) if cluster_items else 0,
                "代表评论": _example_quotes(cluster_items, top_topic, limit=2),
            }
        )
    summaries.sort(key=lambda item: (item["评论数"], item["差评占比"]), reverse=True)
    return frame, summaries
