from __future__ import annotations

import os
from textwrap import shorten

from .models import EvidenceResult, InsightCluster


def _evidence_lines(evidence: list[EvidenceResult]) -> str:
    lines = []
    for idx, item in enumerate(evidence, start=1):
        quote = shorten(item.quote, width=120, placeholder="...")
        lines.append(f"E{idx}（{item.platform or 'Unknown'} {item.date or 'N/A'}）：{quote}")
    return "\n".join(lines)


def _local_recommendations(insight: InsightCluster, evidence: list[EvidenceResult]) -> str:
    if len(evidence) < 2 or insight.evidence_status == "insufficient":
        return "评论证据不足：当前相关评论太少，暂时不能生成可靠建议。建议补充更多评论，或先查看出现次数更多的问题。"

    topic = insight.topic
    citations = "、".join(f"E{i}" for i in range(1, min(len(evidence), 3) + 1))

    topic_actions = {
        "电池续航": (
            "商品页需明确单次充电可支持的使用次数和适用条件，避免过度承诺续航。",
            "FAQ 应解释首次充电、充电指示灯、不同食材对耗电的影响。",
            "客服话术应先确认充电时长、食材硬度和使用频率，再判断是否需要换货。"
        ),
        "清洗困难": (
            "商品页应增加刀头/杯底清洗步骤图，强调适合快速冲洗的使用场景和限制。",
            "FAQ 应加入去味、清洗死角、是否可拆洗、是否可放洗碗机等问题。",
            "客服话术应提供温水+少量洗洁精自清洁步骤，并提醒用户避免长时间残留果肉。"
        ),
        "漏水密封": (
            "商品页需突出密封圈安装方式和最大水位线，避免把产品描述成无条件可倒置携带。",
            "FAQ 应说明密封圈拆洗后如何复位、漏水排查步骤和不建议过量装液体。",
            "客服话术应先确认密封圈位置、杯盖是否拧紧、是否超过水位线，再提供补发密封圈或换盖方案。"
        ),
        "搅拌力不足": (
            "商品页需明确适用食材：软水果、蛋白粉、牛奶饮品；弱化冰块和冷冻水果场景。",
            "FAQ 应写清楚食材切块大小、加液体比例和禁止连续高负载使用。",
            "客服话术应引导用户减少硬质食材、增加液体，并区分使用限制和机器故障。"
        ),
        "客服售后": (
            "商品页和售后说明应提前写清退换货条件、配件补发和常见故障处理路径。",
            "FAQ 应增加漏水、电池、缺配件、无法启动等售后问题。",
            "客服话术应减少模板化回复，先复述用户问题，再给出明确下一步。"
        ),
        "包装物流": (
            "商品页可增加包装保护说明，送礼场景需谨慎承诺包装完整。",
            "FAQ 应说明缺配件、运输破损和补发处理方式。",
            "客服话术应快速收集照片和订单信息，并给出补发/换货时效。"
        ),
    }
    default_actions = (
        "商品页应把该主题对应的真实使用边界讲清楚，减少用户预期落差。",
        "FAQ 应围绕用户重复提问补充 3-5 个高频问题。",
        "客服话术应基于用户原始抱怨给出具体排查步骤和补救方案。"
    )
    product_page, faq, service = topic_actions.get(topic, default_actions)

    return f"""### 为什么这样建议
下面的建议只参考当前找到的买家原话：{citations}。

### 商品详情页可以这样改
- {product_page}
- 在卖点文案旁增加“适用场景 / 不适用场景”，降低用户预期偏差。
- 图片建议：增加一张真实使用步骤或问题排查图，直接回应「{topic}」相关疑虑。

### 常见问题可以补这些
1. 问：这个产品在「{topic}」方面需要注意什么？
   答：请参考商品页标注的适用条件，并按说明使用；如果出现异常，可先按排查步骤确认。
2. 问：如果使用后仍然遇到类似问题怎么办？
   答：请保留订单号、照片或视频，联系客服进行配件补发、换货或进一步排查。
3. 问：这个问题是否代表产品故障？
   答：不一定。部分情况与使用方式、食材、清洗或安装有关；若排查后仍异常，可按售后流程处理。

### 客服可以这样回复
- “您好，我们看到您反馈的是「{topic}」相关问题。为了更快判断原因，麻烦您确认使用场景和操作步骤，我们会根据结果提供补发配件、换货或使用指导。”
- “这个问题我们会优先处理。请您提供一张产品状态照片或一段短视频，我们会在确认后给出明确解决方案。”
"""


def generate_recommendations(insight: InsightCluster, evidence: list[EvidenceResult]) -> str:
    """Generate recommendations. Uses local grounded templates by default.

    OPENAI_API_KEY or GEMINI_API_KEY can be added later for polishing, but the
    core MVP keeps deterministic evidence-grounded output so it always works.
    """
    # Keep the MVP reliable: only produce grounded local recommendations unless
    # the caller explicitly extends this function. Env vars are read so the app
    # can show whether model keys are configured.
    _ = os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY")
    return _local_recommendations(insight, evidence)


def recommendation_prompt_context(insight: InsightCluster, evidence: list[EvidenceResult]) -> str:
    return f"""当前问题：{insight.topic}
系统整理出的说明：{insight.summary}
处理优先级：{insight.severity}
差评占比：{insight.negative_ratio:.0%}

参考的买家原话：
{_evidence_lines(evidence)}
"""
