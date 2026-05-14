# InsightAgent AI Streamlit Demo

InsightAgent AI 是一个面向电商卖家的 RAG-powered customer feedback insight demo，覆盖从评论导入、问题整理、证据查看到建议落地的完整工作台流程：

1. 创建或选择样例项目
2. 粘贴评论、上传 CSV/TXT/Excel，或加载本地样例评论
3. 自动清洗反馈：切分、去重、粗略情绪识别、粗略主题识别
4. 自动生成 Insight Clusters
5. 选择洞察后自动进入 Evidence View
6. 基于原始证据生成商品页、FAQ、客服建议
7. 导出 Markdown 报告
8. 生成行动清单、保存报告、持续更新商品画像、查看设置与审计记录
9. 在任务工作台中保存并切换历史任务，继续追加评论和更新画像

核心产品规则：

- 每个洞察和建议都必须引用原始评论证据。
- 如果证据不足，系统显示 `Evidence insufficient`，不做确定性结论。
- 侧边栏只作为流程进度和回看入口，主路径会在用户完成当前动作后自动进入下一步。
- 视觉风格回到轻量 SaaS 工作台：以 `#F5EBE0`、`#EDEDE9` 为浅色背景，保留 `#D6CCC2`、`#E3D5CA`、`#D5BDAF` 做辅助层次，并优先保证信息清晰和操作顺手。

## 项目结构

```text
insightagent_mvp/
  app.py
  requirements.txt
  .env.example
  README.md
  core/
    cleaning.py
    insights.py
    models.py
    profile_intelligence.py
    recommendations.py
    report.py
    storage.py
    vector_index.py
  sample_data/
    sample_reviews_portable_blender.csv
  storage/
    tasks/
    product_profiles/
    profile_history/
```

## 快速开始

```bash
cd insightagent_mvp
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

如果 `8501` 已被占用，可改用：

```bash
streamlit run app.py --server.address 127.0.0.1 --server.port 8502
```

如果没有安装 Streamlit：

```bash
pip install streamlit
```

## API 配置

Demo 默认不依赖 OpenAI 或 Gemini。没有 API Key 时，系统使用本地规则和模板生成 evidence-grounded 建议。

如需后续接入模型，可在环境变量中配置：

```bash
export OPENAI_API_KEY="your-key"
export GEMINI_API_KEY="your-key"
```

当前版本只读取这些环境变量用于状态显示，建议生成仍默认使用本地模板，保证 demo 稳定可跑。

## 样例数据

本地样例文件：

```text
sample_data/sample_reviews_portable_blender.csv
```

字段：

- `review_id`
- `review_text`
- `rating`
- `platform`
- `date`
- `product`
- `source_type`

样例主题包括：电池续航、清洗困难、漏水密封、搅拌力不足、包装物流、客服售后、便携容量、噪音震动、耐用质量、性价比正向。

## 工作台能力

- Task Workspace：保存并切换历史任务，继续追加评论、更新洞察和商品画像。
- Action Plan：把建议拆成任务、优先级、原因和观察指标。
- Report Center：保存并下载当前分析报告。
- Product Profile：基于历史评论和新增评论更新商品定位、卖点、风险表达和变化记录。
- Comment Map：用跨中英文主题特征 + 轻量 PCA/K-means 把相似评论放到同一张地图里，辅助发现新问题或持续问题。
- Settings & Audit：提供角色模式、平台导入入口和操作记录。

## 当前限制

- 不是完整 SaaS；角色、连接器、审计和行动清单是本地演示能力。
- 平台 connector 和 OCR 是入口/流程演示，不连接真实平台 API。
- 向量检索使用简单 in-memory fallback，不依赖 Chroma/FAISS。
- 评论地图使用本地轻量机器学习，不依赖云端模型；当前会优先按业务主题聚类，避免中英文评论被单纯按语言分开。
- 情绪、主题和严重度为规则粗分，适合 demo，不适合作为生产级模型。
- Recommendations 使用 evidence-grounded 模板生成，避免无证据幻觉。
