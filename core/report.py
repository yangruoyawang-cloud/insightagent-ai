from __future__ import annotations

from .models import EvidenceResult, FeedbackItem, InsightCluster


def build_markdown_report(
    project: dict,
    items: list[FeedbackItem],
    insights: list[InsightCluster],
    selected_insight: InsightCluster | None,
    evidence: list[EvidenceResult],
    recommendations: str,
) -> str:
    lines = [
        "# InsightAgent AI 反馈洞察报告",
        "",
        f"- 产品：{project.get('product_name', '未命名项目')}",
        f"- 平台：{project.get('platform', '未填写')}",
        f"- 品类：{project.get('category', '未填写')}",
        f"- 样本量：{len(items)} 条反馈",
        "",
        "## Top Insight Clusters",
    ]
    for insight in insights[:8]:
        evidence_note = "证据充足" if insight.evidence_status == "sufficient" else "Evidence insufficient"
        lines.extend(
            [
                f"### {insight.topic}",
                f"- 数量：{insight.count}",
                f"- 负面比例：{insight.negative_ratio:.0%}",
                f"- 严重度：{insight.severity}",
                f"- 置信度：{insight.confidence:.2f}",
                f"- 证据状态：{evidence_note}",
                f"- 摘要：{insight.summary}",
                "",
            ]
        )

    if selected_insight:
        lines.extend(
            [
                "## Evidence View",
                f"当前洞察：{selected_insight.topic}",
                "",
            ]
        )
        for idx, item in enumerate(evidence, start=1):
            lines.append(
                f"- E{idx} [{item.platform} {item.date or 'N/A'} | relevance={item.relevance_score}] {item.quote}"
            )
        lines.extend(["", "## Recommendations", recommendations])
    return "\n".join(lines)
