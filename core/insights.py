from __future__ import annotations

import math
from collections import Counter, defaultdict

from .models import FeedbackItem, InsightCluster
from .vector_index import SimpleVectorIndex


SUMMARY_TEMPLATES = {
    "电池续航": "用户主要反馈电池续航不稳定、充满电后可用次数低于预期，可能影响便携场景体验。",
    "清洗困难": "用户集中提到刀头、杯底或残留味道难清洗，说明清洁便利性与卫生感知是关键痛点。",
    "漏水密封": "用户反馈杯盖、密封圈或倒置携带时存在漏水风险，会直接削弱便携卖点。",
    "搅拌力不足": "用户认为产品适合软水果或蛋白粉，但对冰块、冷冻水果和浓稠果昔处理能力不足。",
    "包装物流": "用户提到包装破损、缺少配件或运输磨损，影响开箱体验和送礼场景。",
    "客服售后": "用户反馈售后响应慢、模板化回复或退换流程不清晰，影响问题恢复体验。",
    "便携容量": "用户认可轻便和办公室使用，但也提到容量偏小或初次操作说明不清晰。",
    "噪音震动": "部分用户认为机器噪音和震动高于预期，可能影响办公室或清晨使用。",
    "耐用质量": "用户担心按钮、电机、充电口、杯盖等耐用性，质量一致性需要重点关注。",
    "性价比正向": "用户对外观、价格和简单饮品场景较满意，可作为正向卖点提炼。",
    "其他反馈": "反馈主题较分散，需要更多样本确认是否形成稳定洞察。",
}

SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3}


def _wilson_score_interval_95(n: int, k: int) -> tuple[float, float]:
    """Wilson score interval for Binomial(n, p) with k successes, approximate 95% (z=1.96)."""
    if n <= 0:
        return (0.0, 1.0)
    k = max(0, min(n, k))
    z = 1.96
    z2 = z * z
    phat = k / n
    denom = 1.0 + z2 / n
    centre = (phat + z2 / (2.0 * n)) / denom
    rad = z * math.sqrt((phat * (1.0 - phat) + z2 / (4.0 * n)) / n) / denom
    return max(0.0, centre - rad), min(1.0, centre + rad)


def _topic_confidence(count: int, negative_count: int) -> float:
    """
    可信度（0.05–0.95）：以该主题内样本量 count 为主，辅以差评占比的 Wilson 95% 置信区间宽度。

    - 样本量：用 1 - exp(-count / τ) 刻画，count 越大越接近 1（τ 控制「多少条算比较稳」）。
    - 估计精度：在同一主题内，把差评视为二项计数，Wilson 区间越窄说明在现有 n 下
      对「差评占比」的统计不确定性越小。

    这不是假设检验的 p 值，而是把「样本够不够 + 比例估计有多稳」压成一个便于排序的标量。
    """
    if count <= 0:
        return 0.05
    tau = 14.0
    sample_weight = min(1.0, 1.0 - math.exp(-count / tau))
    lo, hi = _wilson_score_interval_95(count, negative_count)
    width = max(0.0, hi - lo)
    precision = max(0.0, 1.0 - min(1.0, width / 0.95))
    # 更偏重样本量：样本项权重大于 Wilson 精度项
    blend = 0.65 * sample_weight + 0.35 * (sample_weight * precision)
    return max(0.05, min(0.95, 0.05 + 0.9 * blend))


def _cluster_severity(items: list[FeedbackItem], negative_ratio: float) -> str:
    max_severity = max((SEVERITY_RANK.get(item.severity, 1) for item in items), default=1)
    if max_severity >= 3 or negative_ratio >= 0.65:
        return "high"
    if negative_ratio >= 0.35:
        return "medium"
    return "low"


def generate_insights(items: list[FeedbackItem], top_n: int = 10) -> list[InsightCluster]:
    grouped: dict[str, list[FeedbackItem]] = defaultdict(list)
    for item in items:
        grouped[item.topic].append(item)

    index = SimpleVectorIndex(items)
    clusters: list[InsightCluster] = []
    for topic, topic_items in grouped.items():
        count = len(topic_items)
        negative_count = sum(1 for item in topic_items if item.sentiment == "negative")
        negative_ratio = negative_count / count if count else 0.0
        severity = _cluster_severity(topic_items, negative_ratio)
        confidence = _topic_confidence(count, negative_count)
        query = f"{topic} {SUMMARY_TEMPLATES.get(topic, '')}"
        evidence = index.search(query, top_k=5, topic=topic)
        evidence_ids = [item.feedback_id for item in evidence[:3]]
        if count < 3:
            summary = "Evidence insufficient：该主题样本少于 3 条，暂不生成确定性结论。"
            confidence = min(confidence, 0.35)
        else:
            summary = SUMMARY_TEMPLATES.get(topic, "该主题存在一定反馈集中度，需要进一步查看证据。")

        clusters.append(
            InsightCluster(
                topic=topic,
                count=count,
                negative_ratio=round(negative_ratio, 3),
                severity=severity,
                summary=summary,
                confidence=round(confidence, 3),
                evidence_ids=evidence_ids,
            )
        )

    def sort_key(cluster: InsightCluster) -> tuple[int, float, int]:
        severity_score = SEVERITY_RANK.get(cluster.severity, 1)
        return (severity_score, cluster.negative_ratio, cluster.count)

    return sorted(clusters, key=sort_key, reverse=True)[:top_n]


def topic_distribution(items: list[FeedbackItem]) -> dict[str, int]:
    return dict(Counter(item.topic for item in items))
