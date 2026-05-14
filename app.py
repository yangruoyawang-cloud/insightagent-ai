from __future__ import annotations

import os
from datetime import datetime
from html import escape
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from core.cleaning import parse_csv_bytes, parse_excel_bytes, parse_raw_text, parse_txt_bytes
from core.insights import generate_insights, topic_distribution
from core.models import EvidenceResult, FeedbackItem, InsightCluster
from core.profile_intelligence import (
    build_feedback_map,
    build_product_profile,
    merge_feedback_items,
)
from core.recommendations import generate_recommendations, recommendation_prompt_context
from core.report import build_markdown_report
from core.storage import (
    append_profile_history,
    delete_task_state,
    load_feedback,
    load_product_profile,
    load_profile_history,
    list_task_states,
    load_task_state,
    save_feedback,
    save_product_profile,
    save_task_state,
    task_id_from_project,
)
from core.vector_index import SimpleVectorIndex


APP_DIR = Path(__file__).resolve().parent
SAMPLE_CSV = APP_DIR / "sample_data" / "sample_reviews_portable_blender.csv"
STEPS = [
    "1 Project Setup",
    "2 Data Intake",
    "3 Insight Clusters",
    "4 Evidence View",
    "5 Recommendations",
]
STEP_TITLES = {
    "1 Project Setup": "1. 创建任务",
    "2 Data Intake": "2. 导入评论",
    "3 Insight Clusters": "3. 主要问题",
    "4 Evidence View": "4. 原始评论",
    "5 Recommendations": "5. 修改建议",
}
SHORT_STEP_TITLES = {
    "1 Project Setup": "任务",
    "2 Data Intake": "评论",
    "3 Insight Clusters": "问题",
    "4 Evidence View": "原话",
    "5 Recommendations": "建议",
}
V2_PAGES = [
    "V2 Dashboard",
    "V2 Action Plan",
    "V2 Reports",
    "V2 Knowledge Base",
    "V2 Settings",
]
V2_TITLES = {
    "V2 Dashboard": "总览",
    "V2 Action Plan": "行动清单",
    "V2 Reports": "报告中心",
    "V2 Knowledge Base": "商品画像",
    "V2 Settings": "设置与审计",
}
NAV_TITLES = {
    "V2 Dashboard": "总览",
    "1 Project Setup": "创建任务",
    "2 Data Intake": "导入评论",
    "3 Insight Clusters": "主要问题",
    "4 Evidence View": "原始评论",
    "5 Recommendations": "修改建议",
    "V2 Action Plan": "行动清单",
    "V2 Reports": "报告中心",
    "V2 Knowledge Base": "商品画像",
    "V2 Settings": "设置",
}
IMPORT_MODE_REPLACE = "作为新的完整分析"
IMPORT_MODE_APPEND = "追加到当前商品画像"
IMPORT_MODE_MERGE = "自动合并旧评论和新评论"
IMPORT_MODES = [IMPORT_MODE_REPLACE, IMPORT_MODE_APPEND, IMPORT_MODE_MERGE]


st.set_page_config(
    page_title="InsightAgent AI",
    page_icon="🔎",
    layout="wide",
)


def apply_warm_theme() -> None:
    st.markdown(
        """
        <style>
        :root {
            --ia-bg: #F7F3EE;
            --ia-surface: #FFFDF9;
            --ia-surface-soft: #F0ECE6;
            --ia-border: #DDD2C7;
            --ia-border-strong: #CBBDB0;
            --ia-sage: #AFC1A8;
            --ia-sage-soft: #E1E9DC;
            --ia-sage-hover: #9EAF98;
            --ia-clay: #C9A38F;
            --ia-clay-soft: #F1DDD2;
            --ia-ink: #2E2B26;
            --ia-muted: #6F6860;
            --ia-bluegray: #66747C;
            --ia-shadow: 0 16px 38px rgba(62, 50, 41, 0.08);
        }

        @keyframes iaPageIn {
            from {
                opacity: 0;
                transform: translateY(8px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }

        html, body, [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(circle at 8% 0%, rgba(175, 193, 168, 0.22), transparent 32%),
                radial-gradient(circle at 92% 8%, rgba(201, 163, 143, 0.16), transparent 28%),
                linear-gradient(180deg, #F7F3EE 0%, #F0ECE6 46%, #FFFDF9 100%);
            color: var(--ia-ink);
        }

        [data-testid="stAppViewContainer"] .main .block-container {
            max-width: 1180px;
            padding-top: 2.25rem;
            padding-bottom: 3rem;
            animation: iaPageIn 320ms ease-out;
        }

        [data-testid="stHeader"] {
            background: rgba(247, 243, 238, 0.76);
            backdrop-filter: blur(12px);
        }

        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #F6F0EA 0%, #ECE7DF 100%);
            border-right: 1px solid var(--ia-border-strong);
        }

        [data-testid="stSidebar"] * {
            color: var(--ia-ink);
        }

        h1, h2, h3 {
            color: var(--ia-ink);
            letter-spacing: 0;
        }

        p, label, span, div {
            letter-spacing: 0;
        }

        .ia-flow-stepper {
            align-items: center;
            display: grid;
            gap: 0.55rem;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            margin: 0.25rem 0 0.85rem;
        }

        .ia-step-pill {
            align-items: center;
            background: rgba(255, 253, 249, 0.72);
            border: 1px solid var(--ia-border);
            border-radius: 999px;
            color: var(--ia-muted);
            display: flex;
            gap: 0.45rem;
            min-height: 2.25rem;
            padding: 0.42rem 0.65rem;
            transition: background-color 220ms ease, border-color 220ms ease, box-shadow 220ms ease;
            white-space: nowrap;
        }

        .ia-step-pill.current {
            background: var(--ia-sage-soft);
            border-color: var(--ia-sage);
            box-shadow: 0 8px 20px rgba(93, 111, 84, 0.12);
            color: var(--ia-ink);
        }

        .ia-step-pill.done {
            background: rgba(255, 253, 249, 0.86);
            border-color: rgba(175, 193, 168, 0.78);
            color: var(--ia-bluegray);
        }

        .ia-step-pill.locked {
            opacity: 0.58;
        }

        .ia-step-number {
            align-items: center;
            background: rgba(255, 253, 249, 0.9);
            border: 1px solid var(--ia-border);
            border-radius: 999px;
            box-sizing: border-box;
            display: inline-flex;
            flex-shrink: 0;
            font-size: 0.78rem;
            font-weight: 700;
            height: 1.35rem;
            justify-content: center;
            line-height: 1;
            min-height: 1.35rem;
            min-width: 1.35rem;
            padding: 0;
            width: 1.35rem;
        }

        .ia-step-pill.current .ia-step-number {
            background: var(--ia-sage);
            border-color: var(--ia-sage-hover);
            color: #1F261E;
        }

        .ia-step-intro {
            background: rgba(255, 253, 249, 0.82);
            border: 1px solid var(--ia-border);
            border-radius: 8px;
            box-shadow: var(--ia-shadow);
            margin: 0.35rem 0 1.35rem;
            padding: 0.95rem 1.05rem;
        }

        .ia-step-kicker {
            color: var(--ia-muted);
            display: block;
            font-size: 0.86rem;
            font-weight: 650;
            margin-bottom: 0.25rem;
        }

        .ia-step-intro p {
            color: var(--ia-ink);
            margin: 0;
        }

        div[data-testid="stMetric"] {
            background: rgba(255, 253, 249, 0.86);
            border: 1px solid var(--ia-border);
            border-radius: 8px;
            box-shadow: 0 10px 24px rgba(62, 50, 41, 0.05);
            padding: 0.95rem 1rem;
        }

        div[data-testid="stMetricLabel"] p {
            color: var(--ia-muted);
        }

        div[data-testid="stMetricValue"] {
            color: var(--ia-ink);
        }

        div[data-testid="stDataFrame"],
        div[data-testid="stTable"] {
            border: 1px solid var(--ia-border);
            border-radius: 8px;
            box-shadow: 0 10px 24px rgba(62, 50, 41, 0.05);
            overflow: hidden;
        }

        div[data-testid="stVerticalBlockBorderWrapper"] {
            background: rgba(255, 253, 249, 0.86);
            border-color: var(--ia-border) !important;
            border-radius: 8px !important;
            box-shadow: 0 10px 24px rgba(62, 50, 41, 0.05);
        }

        .ia-table-wrap {
            background: rgba(255, 253, 249, 0.88);
            border: 1px solid var(--ia-border);
            border-radius: 10px;
            box-shadow: var(--ia-shadow);
            overflow-x: auto;
            overflow-y: hidden;
        }

        .ia-insight-table {
            border-collapse: separate;
            border-spacing: 0;
            color: var(--ia-ink);
            font-size: 0.95rem;
            min-width: 940px;
            width: 100%;
        }

        .ia-insight-table thead th {
            background: #F8F6F1;
            border-bottom: 1px solid var(--ia-border);
            color: var(--ia-bluegray);
            font-size: 0.82rem;
            font-weight: 700;
            padding: 0.86rem 0.9rem;
            text-align: left;
        }

        .ia-insight-table tbody td {
            background: rgba(255, 253, 249, 0.9);
            border-bottom: 1px solid #EEE7DF;
            padding: 0.9rem;
            vertical-align: top;
        }

        .ia-insight-table tbody tr:hover td {
            background: #F8FAF5;
        }

        .ia-insight-table tbody tr:last-child td {
            border-bottom: 0;
        }

        .ia-topic-cell {
            color: var(--ia-ink);
            font-weight: 760;
        }

        .ia-summary-cell {
            color: #3F3A34;
            line-height: 1.58;
            min-width: 360px;
        }

        .ia-number-cell {
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
        }

        .ia-badge {
            border-radius: 999px;
            display: inline-flex;
            font-size: 0.78rem;
            font-weight: 700;
            line-height: 1;
            padding: 0.42rem 0.62rem;
            white-space: nowrap;
        }

        .ia-badge-high {
            background: #F1DDD2;
            color: #7A4634;
        }

        .ia-badge-medium {
            background: #F5E8C8;
            color: #725A28;
        }

        .ia-badge-low {
            background: #E1E9DC;
            color: #3F5B3A;
        }

        .ia-badge-evidence {
            background: #E7EEF0;
            color: #425962;
        }

        .stTabs [data-baseweb="tab-list"] {
            background: rgba(240, 236, 230, 0.72);
            border: 1px solid var(--ia-border);
            border-radius: 8px;
            gap: 0.25rem;
            padding: 0.25rem;
        }

        .stTabs [data-baseweb="tab"] {
            border-radius: 7px;
            color: var(--ia-muted);
            padding: 0.55rem 0.9rem;
            transition: background-color 180ms ease, color 180ms ease, box-shadow 180ms ease;
        }

        .stTabs [aria-selected="true"] {
            background: var(--ia-surface);
            color: var(--ia-ink);
            box-shadow: 0 4px 14px rgba(62, 50, 41, 0.08);
        }

        .stButton > button,
        .stDownloadButton > button,
        button[kind="secondary"] {
            background: rgba(255, 253, 249, 0.9) !important;
            border: 1px solid var(--ia-border-strong) !important;
            border-radius: 8px !important;
            color: var(--ia-ink) !important;
            font-weight: 650 !important;
            min-height: 2.55rem;
            transition: background-color 180ms ease, border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover,
        button[kind="secondary"]:hover {
            background: #F7F3EE !important;
            border-color: var(--ia-sage-hover) !important;
            box-shadow: 0 8px 18px rgba(62, 50, 41, 0.10);
            color: var(--ia-ink) !important;
            transform: translateY(-1px);
        }

        .stButton > button[kind="primary"],
        button[kind="primary"] {
            background: var(--ia-sage-soft) !important;
            border: 1px solid var(--ia-sage) !important;
            color: #24301F !important;
            box-shadow: 0 10px 22px rgba(93, 111, 84, 0.13);
        }

        .stButton > button[kind="primary"]:hover,
        button[kind="primary"]:hover {
            background: #D4E1CC !important;
            color: #1F2A1C !important;
        }

        .stButton > button:disabled,
        button:disabled {
            background: rgba(221, 210, 199, 0.34) !important;
            border-color: rgba(203, 189, 176, 0.55) !important;
            color: rgba(46, 43, 38, 0.45) !important;
            box-shadow: none;
            transform: none;
        }

        input, textarea, [data-baseweb="select"] > div {
            background: rgba(255, 253, 249, 0.94) !important;
            border-color: var(--ia-border-strong) !important;
            border-radius: 8px !important;
            color: var(--ia-ink) !important;
        }

        input:focus, textarea:focus, [data-baseweb="select"] > div:focus-within {
            border-color: var(--ia-sage-hover) !important;
            box-shadow: 0 0 0 3px rgba(175, 193, 168, 0.24) !important;
        }

        [data-baseweb="tag"] {
            background: var(--ia-sage-soft) !important;
            border: 1px solid var(--ia-sage) !important;
            border-radius: 999px !important;
            color: #263321 !important;
            margin: 0.2rem 0.25rem !important;
        }

        [data-baseweb="tag"] span,
        [data-baseweb="tag"] svg {
            color: #263321 !important;
            fill: #263321 !important;
        }

        .stMultiSelect input,
        [data-baseweb="select"] input {
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            caret-color: var(--ia-bluegray) !important;
            color: var(--ia-ink) !important;
            outline: none !important;
        }

        .stMultiSelect [data-baseweb="select"] [data-baseweb="base-input"],
        .stMultiSelect [data-baseweb="select"] div:has(input) {
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
        }

        .stMultiSelect [data-baseweb="select"] input {
            min-width: 0.4rem !important;
            padding: 0 !important;
        }

        [data-testid="stProgress"] > div > div > div > div {
            background-color: var(--ia-sage) !important;
        }

        [data-testid="stAlert"] {
            border-radius: 8px;
            border-color: var(--ia-border);
        }

        code {
            background: #F7F3EE !important;
            border: 1px solid var(--ia-border);
            border-radius: 6px;
            color: var(--ia-ink) !important;
        }

        /* Final art direction: warm editorial blocks using the five-color palette. */
        html, body, [data-testid="stAppViewContainer"] {
            background: #EDEDE9 !important;
            color: #2F2924;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", Georgia, serif;
        }

        [data-testid="stAppViewContainer"] .main .block-container {
            max-width: 1120px;
            padding-top: 2.35rem;
        }

        [data-testid="stHeader"] {
            background: #EDEDE9 !important;
            backdrop-filter: blur(10px);
        }

        [data-testid="stSidebar"] {
            background: #D6CCC2 !important;
            border-right: 0 !important;
        }

        h1, h2, h3 {
            color: #2F2924;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", "Source Han Serif SC", Georgia, serif;
            font-weight: 650;
        }

        h1 {
            font-size: clamp(2.1rem, 4vw, 3.35rem);
            line-height: 1.18;
        }

        p, label, span, div {
            letter-spacing: 0;
        }

        .ia-flow-stepper {
            gap: 0.7rem;
            margin: 0.15rem 0 1.05rem;
        }

        .ia-step-pill {
            background: #F5EBE0 !important;
            border: 0 !important;
            border-radius: 18px;
            box-shadow: 0 14px 34px rgba(62, 50, 41, 0.07);
            color: #4B413A;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
            min-height: 2.35rem;
            padding: 0.48rem 0.72rem;
        }

        .ia-step-pill.current {
            background: #D5BDAF !important;
            color: #2F2924;
        }

        .ia-step-pill.done {
            background: #E3D5CA !important;
            color: #3F3731;
        }

        .ia-step-pill.locked {
            background: #EDEDE9 !important;
            box-shadow: none;
            opacity: 0.72;
        }

        .ia-step-number {
            align-items: center;
            background: #EDEDE9 !important;
            border: 0 !important;
            border-radius: 999px !important;
            box-sizing: border-box;
            color: #2F2924;
            display: inline-flex;
            flex-shrink: 0;
            font-size: 0.76rem;
            font-weight: 760;
            height: 1.35rem;
            justify-content: center;
            line-height: 1;
            min-height: 1.35rem;
            min-width: 1.35rem;
            padding: 0 !important;
            width: 1.35rem;
        }

        .ia-step-pill.current .ia-step-number {
            background: #F5EBE0 !important;
            border: 0 !important;
            color: #2F2924;
        }

        .ia-step-intro,
        [data-testid="stForm"],
        [data-testid="stFileUploaderDropzone"],
        div[data-testid="stMetric"],
        div[data-testid="stVerticalBlockBorderWrapper"],
        div[data-testid="stDataFrame"],
        div[data-testid="stTable"] {
            background: #F5EBE0 !important;
            border: 0 !important;
            border-radius: 18px !important;
            box-shadow: 0 16px 38px rgba(62, 50, 41, 0.08);
        }

        [data-testid="stForm"],
        [data-testid="stFileUploaderDropzone"] {
            padding: 1rem;
        }

        [data-testid="stExpander"] details,
        [data-testid="stExpander"] summary {
            background: #F5EBE0 !important;
            border: 0 !important;
            border-radius: 18px !important;
            box-shadow: 0 12px 26px rgba(62, 50, 41, 0.06);
        }

        hr {
            display: none !important;
        }

        .ia-step-intro {
            margin: 0.25rem 0 1.45rem;
            padding: 1.05rem 1.2rem;
        }

        .ia-step-kicker,
        div[data-testid="stMetricLabel"] p {
            color: #6F625A;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
        }

        .ia-table-wrap {
            background: #F5EBE0 !important;
            border: 0 !important;
            border-radius: 20px;
            box-shadow: 0 16px 38px rgba(62, 50, 41, 0.08);
            padding: 0.5rem;
        }

        .ia-insight-table {
            border-collapse: separate;
            border-spacing: 0 0.38rem;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
            min-width: 960px;
        }

        .ia-insight-table thead th {
            background: #D6CCC2 !important;
            border: 0 !important;
            color: #3A332F;
            font-size: 0.88rem;
            padding: 0.85rem 0.95rem;
        }

        .ia-insight-table thead th:first-child {
            border-radius: 14px 0 0 14px;
        }

        .ia-insight-table thead th:last-child {
            border-radius: 0 14px 14px 0;
        }

        .ia-insight-table tbody td {
            background: #EDEDE9 !important;
            border: 0 !important;
            padding: 0.92rem 0.95rem;
        }

        .ia-insight-table tbody tr:nth-child(even) td {
            background: #E3D5CA !important;
        }

        .ia-insight-table tbody tr:hover td {
            background: #D5BDAF !important;
        }

        .ia-insight-table tbody td:first-child {
            border-radius: 14px 0 0 14px;
        }

        .ia-insight-table tbody td:last-child {
            border-radius: 0 14px 14px 0;
        }

        .ia-topic-cell {
            color: #2F2924;
            font-weight: 750;
        }

        .ia-summary-cell {
            color: #3A332F;
            line-height: 1.62;
        }

        .ia-badge {
            border: 0 !important;
            border-radius: 999px;
            font-family: "PingFang SC", "Hiragino Sans GB", sans-serif;
        }

        .ia-badge-high {
            background: #D5BDAF !important;
            color: #2F2924;
        }

        .ia-badge-medium {
            background: #E3D5CA !important;
            color: #2F2924;
        }

        .ia-badge-low,
        .ia-badge-evidence {
            background: #F5EBE0 !important;
            color: #2F2924;
        }

        .stTabs [data-baseweb="tab-list"] {
            background: #D6CCC2 !important;
            border: 0 !important;
            border-radius: 18px;
            padding: 0.35rem;
        }

        .stTabs [data-baseweb="tab"] {
            border-radius: 14px;
            color: #4B413A;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
        }

        .stTabs [aria-selected="true"] {
            background: #F5EBE0 !important;
            box-shadow: 0 10px 24px rgba(62, 50, 41, 0.08);
            color: #2F2924 !important;
        }

        .stButton > button,
        .stDownloadButton > button,
        button[kind="secondary"] {
            background: #E3D5CA !important;
            border: 0 !important;
            border-radius: 16px !important;
            box-shadow: 0 12px 26px rgba(62, 50, 41, 0.08);
            color: #2F2924 !important;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
            transition: transform 180ms ease, background-color 180ms ease, box-shadow 180ms ease;
        }

        .stButton > button:hover,
        .stDownloadButton > button:hover,
        button[kind="secondary"]:hover {
            background: #D6CCC2 !important;
            box-shadow: 0 16px 32px rgba(62, 50, 41, 0.12);
            transform: translateY(-1px);
        }

        .stButton > button[kind="primary"],
        button[kind="primary"] {
            background: #D5BDAF !important;
            border: 0 !important;
            color: #2F2924 !important;
        }

        .stButton > button[kind="primary"]:hover,
        button[kind="primary"]:hover {
            background: #D6CCC2 !important;
        }

        .stButton > button:disabled,
        button:disabled {
            background: #EDEDE9 !important;
            box-shadow: none;
            color: rgba(47, 41, 36, 0.46) !important;
        }

        input, textarea, [data-baseweb="select"] > div {
            background: #F5EBE0 !important;
            border: 0 !important;
            border-radius: 16px !important;
            box-shadow: 0 10px 24px rgba(62, 50, 41, 0.05);
            color: #2F2924 !important;
            font-family: "Songti SC", "STSong", "Noto Serif CJK SC", Georgia, serif;
        }

        input:focus, textarea:focus, [data-baseweb="select"] > div:focus-within {
            border: 0 !important;
            box-shadow: 0 0 0 4px rgba(213, 189, 175, 0.32) !important;
        }

        [data-baseweb="tag"] {
            background: #D5BDAF !important;
            border: 0 !important;
            border-radius: 999px !important;
            color: #2F2924 !important;
        }

        [data-baseweb="tag"] span,
        [data-baseweb="tag"] svg {
            color: #2F2924 !important;
            fill: #2F2924 !important;
        }

        .stMultiSelect input,
        [data-baseweb="select"] input,
        .stMultiSelect [data-baseweb="select"] [data-baseweb="base-input"],
        .stMultiSelect [data-baseweb="select"] div:has(input) {
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
        }

        [data-testid="stProgress"] > div {
            background: #EDEDE9 !important;
        }

        [data-testid="stProgress"] > div > div > div > div {
            background-color: #D5BDAF !important;
        }

        [data-testid="stAlert"] {
            background: #F5EBE0 !important;
            border: 0 !important;
            border-radius: 18px;
            color: #2F2924;
        }

        code {
            background: #E3D5CA !important;
            border: 0 !important;
            border-radius: 10px;
            color: #2F2924 !important;
        }

        @media (max-width: 900px) {
            .ia-flow-stepper {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }
        }

        @media (max-width: 560px) {
            .ia-flow-stepper {
                grid-template-columns: 1fr;
            }
        }

        @media (prefers-reduced-motion: reduce) {
            * {
                scroll-behavior: auto !important;
                transition: none !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def apply_clean_product_theme() -> None:
    st.markdown("""<style>
@import url("https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@400;500;600;700&display=swap");
:root {
    --cream: #F5EBE0;
    --paper: #FFFDF8;
    --mist: #EDEDE9;
    --stone: #D6CCC2;
    --shell: #E3D5CA;
    --clay: #D5BDAF;
    --ink: #2F2B27;
    --muted: #756D66;
    --deep: #6E5B4E;
    --shadow: 0 18px 44px rgba(72, 58, 48, 0.10);
    --soft-shadow: 0 10px 26px rgba(72, 58, 48, 0.07);
    --ia-font-serif: "Noto Serif SC", "Source Han Serif SC", "Noto Serif CJK SC", "Songti SC", "STSong", serif;
}

@keyframes iaPageIn {
    from {
        opacity: 0;
        transform: translateY(8px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

html, body, [data-testid="stAppViewContainer"] {
    background: linear-gradient(180deg, var(--cream) 0%, #FAF7F2 46%, var(--mist) 100%) !important;
    color: var(--ink) !important;
    font-family: var(--ia-font-serif) !important;
}

[data-testid="stHeader"] {
    background: rgba(245, 235, 224, 0.92) !important;
    backdrop-filter: blur(14px);
}

[data-testid="stToolbar"] {
    visibility: hidden;
}

[data-testid="stElementToolbar"] {
    display: none !important;
}

div[data-testid="stVegaLiteChart"] {
    background: rgba(255, 253, 248, 0.42);
    border-radius: 22px;
    box-shadow: var(--soft-shadow);
    margin-top: 0.45rem;
    overflow: hidden;
}

/* 展开/收起在 stToolbar 内；隐藏工具栏时仍保留侧栏「拉手」可点 */
[data-testid="stToolbar"] [data-testid="stExpandSidebarButton"],
[data-testid="stToolbar"] [data-testid="stSidebarCollapseButton"],
[data-testid="stToolbar"] [data-testid="collapsedControl"] {
    visibility: visible !important;
}

[data-testid="stAppViewContainer"] .main .block-container {
    animation: iaPageIn 260ms ease-out;
    max-width: 1160px;
    padding: 2rem 2.3rem 3rem;
}

[data-testid="stSidebar"] {
    background: var(--mist) !important;
    border-right: 0 !important;
    box-shadow: 10px 0 30px rgba(72, 58, 48, 0.05);
}

[data-testid="stSidebar"] * {
    color: var(--ink) !important;
}

[data-testid="stSidebar"] .stButton > button {
    background: var(--shell) !important;
    border-radius: 18px !important;
    box-shadow: 0 10px 24px rgba(72, 58, 48, 0.06);
    min-height: 3.05rem;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: var(--stone) !important;
    box-shadow: 0 14px 30px rgba(72, 58, 48, 0.10);
}

.ia-sidebar-current {
    background: var(--clay);
    border-radius: 18px;
    box-shadow: 0 16px 34px rgba(72, 58, 48, 0.14);
    color: var(--ink);
    line-height: 1.15;
    margin: 0.25rem 0 0.58rem;
    padding: 0.84rem 0.9rem;
    text-align: center;
}

.ia-sidebar-current .ia-sidebar-status {
    color: var(--deep);
    display: block;
    font-size: 0.78rem;
    font-weight: 760;
    margin-bottom: 0.18rem;
}

.ia-sidebar-current .ia-sidebar-label {
    color: var(--ink);
    display: block;
    font-size: 1rem;
    font-weight: 780;
}

.ia-sidebar-note {
    color: var(--muted);
    font-size: 0.82rem;
    line-height: 1.5;
    margin: -0.15rem 0 0.55rem;
}

h1, h2, h3 {
    color: var(--ink) !important;
    letter-spacing: 0 !important;
}

h1 {
    font-family: var(--ia-font-serif) !important;
    font-size: clamp(2rem, 3.3vw, 2.9rem) !important;
    font-weight: 560 !important;
    line-height: 1.18 !important;
    margin-bottom: 0.9rem !important;
}

h2, h3 {
    font-family: var(--ia-font-serif) !important;
    font-weight: 680 !important;
}

p, label, span, div {
    letter-spacing: 0 !important;
}

.ia-flow-stepper {
    display: flex !important;
    flex-wrap: wrap;
    gap: 0.55rem;
    margin: 0.15rem 0 1rem;
}

.ia-step-pill {
    align-items: center;
    background: var(--paper) !important;
    border: 0 !important;
    border-radius: 999px !important;
    box-shadow: var(--soft-shadow);
    color: var(--muted) !important;
    display: inline-flex;
    font-family: var(--ia-font-serif) !important;
    gap: 0.45rem;
    min-height: 2.25rem;
    padding: 0.42rem 0.72rem;
}

.ia-step-pill.current {
    background: var(--clay) !important;
    color: var(--ink) !important;
}

.ia-step-pill.done {
    background: var(--shell) !important;
    color: var(--ink) !important;
}

.ia-step-pill.locked {
    background: var(--mist) !important;
    box-shadow: none;
    opacity: 0.76;
}

.ia-step-number {
    align-items: center;
    background: rgba(255, 253, 248, 0.7) !important;
    border: 0 !important;
    border-radius: 999px !important;
    box-sizing: border-box;
    color: var(--ink) !important;
    display: inline-flex;
    flex-shrink: 0;
    font-size: 0.76rem;
    font-weight: 760;
    height: 1.35rem;
    justify-content: center;
    line-height: 1;
    min-height: 1.35rem;
    min-width: 1.35rem;
    padding: 0 !important;
    width: 1.35rem;
}

.ia-step-intro,
[data-testid="stForm"],
[data-testid="stFileUploaderDropzone"],
div[data-testid="stMetric"],
div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stExpander"] details {
    background: var(--paper) !important;
    border: 0 !important;
    border-radius: 18px !important;
    box-shadow: var(--soft-shadow);
}

[data-testid="stForm"],
[data-testid="stFileUploaderDropzone"] {
    padding: 1.1rem !important;
}

.ia-step-intro {
    margin: 0.2rem 0 1.4rem;
    padding: 1rem 1.1rem;
}

.ia-step-kicker {
    color: var(--deep) !important;
    font-size: 0.86rem;
    font-weight: 760;
}

.ia-step-intro p {
    color: var(--ink) !important;
    font-size: 0.98rem;
    line-height: 1.7;
}

div[data-testid="stMetric"] {
    padding: 0.95rem 1rem !important;
}

div[data-testid="stMetricLabel"] p {
    color: var(--muted) !important;
    font-size: 0.84rem !important;
}

div[data-testid="stMetricValue"] {
    color: var(--ink) !important;
    font-size: 1.55rem !important;
}

.stTabs [data-baseweb="tab-list"] {
    background: var(--shell) !important;
    border: 0 !important;
    border-radius: 16px !important;
    gap: 0.25rem;
    padding: 0.3rem !important;
}

.stTabs [data-baseweb="tab"] {
    border-radius: 12px !important;
    color: var(--deep) !important;
    font-weight: 650;
    padding: 0.55rem 0.9rem !important;
}

.stTabs [aria-selected="true"] {
    background: var(--paper) !important;
    box-shadow: var(--soft-shadow);
    color: var(--ink) !important;
}

.stButton > button,
.stDownloadButton > button,
button[kind="secondary"] {
    background: var(--shell) !important;
    border: 0 !important;
    border-radius: 14px !important;
    box-shadow: 0 8px 20px rgba(72, 58, 48, 0.08);
    color: var(--ink) !important;
    font-family: var(--ia-font-serif) !important;
    font-weight: 720 !important;
    min-height: 2.55rem;
    transition: transform 160ms ease, box-shadow 160ms ease, background-color 160ms ease;
}

.stButton > button:hover,
.stDownloadButton > button:hover,
button[kind="secondary"]:hover {
    background: var(--stone) !important;
    box-shadow: 0 12px 26px rgba(72, 58, 48, 0.12);
    transform: translateY(-1px);
}

.stButton > button[kind="primary"],
button[kind="primary"] {
    background: var(--deep) !important;
    color: #FFFDF8 !important;
}

.stButton > button[kind="primary"]:hover,
button[kind="primary"]:hover {
    background: #5E4D42 !important;
}

.stButton > button:disabled,
button:disabled {
    background: var(--mist) !important;
    box-shadow: none !important;
    color: rgba(47, 43, 39, 0.42) !important;
}

[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"],
[data-baseweb="input"] > div,
[data-baseweb="textarea"] > div,
input, textarea, [data-baseweb="select"] > div {
    background: var(--paper) !important;
    border: 1px solid var(--shell) !important;
    border-radius: 18px !important;
    box-shadow: none !important;
    color: var(--ink) !important;
    font-family: var(--ia-font-serif) !important;
}

input, textarea {
    border: 0 !important;
}

.stTextInput,
.stTextArea,
.stSelectbox,
.stMultiSelect {
    background: transparent !important;
}

[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"]:focus-within,
input:focus, textarea:focus, [data-baseweb="select"] > div:focus-within {
    border-color: var(--clay) !important;
    box-shadow: 0 0 0 4px rgba(213, 189, 175, 0.18) !important;
}

[data-baseweb="tag"] {
    background: var(--clay) !important;
    border: 0 !important;
    border-radius: 999px !important;
    color: var(--ink) !important;
}

.stMultiSelect input,
[data-baseweb="select"] input,
.stMultiSelect [data-baseweb="select"] [data-baseweb="base-input"],
.stMultiSelect [data-baseweb="select"] div:has(input) {
    background: transparent !important;
    border: 0 !important;
    box-shadow: none !important;
}

.ia-table-wrap {
    background: var(--paper) !important;
    border: 0 !important;
    border-radius: 18px !important;
    box-shadow: var(--shadow);
    overflow-x: auto;
    padding: 0.55rem;
}

.ia-insight-table {
    border-collapse: separate;
    border-spacing: 0 0.42rem;
    color: var(--ink);
    font-family: var(--ia-font-serif) !important;
    font-size: 0.92rem;
    min-width: 980px;
    width: 100%;
}

.ia-insight-table thead th {
    background: var(--mist) !important;
    border: 0 !important;
    color: var(--deep) !important;
    font-size: 0.78rem;
    font-weight: 780;
    padding: 0.78rem 0.9rem;
    text-align: left;
}

.ia-insight-table thead th:first-child,
.ia-insight-table tbody td:first-child {
    border-radius: 12px 0 0 12px;
}

.ia-insight-table thead th:last-child,
.ia-insight-table tbody td:last-child {
    border-radius: 0 12px 12px 0;
}

.ia-insight-table tbody td {
    background: #FFFDF8 !important;
    border: 0 !important;
    padding: 0.86rem 0.9rem;
    vertical-align: top;
}

.ia-insight-table tbody tr:nth-child(even) td {
    background: #FAF2EA !important;
}

.ia-insight-table tbody tr:hover td {
    background: var(--shell) !important;
}

.ia-topic-cell {
    color: var(--ink) !important;
    font-weight: 760;
}

.ia-summary-cell {
    color: #433B34 !important;
    line-height: 1.58;
    min-width: 360px;
}

.ia-badge {
    border: 0 !important;
    border-radius: 999px;
    display: inline-flex;
    font-size: 0.75rem;
    font-weight: 760;
    padding: 0.36rem 0.58rem;
    white-space: nowrap;
}

.ia-badge-high {
    background: var(--clay) !important;
    color: var(--ink) !important;
}

.ia-badge-medium {
    background: var(--shell) !important;
    color: var(--ink) !important;
}

.ia-badge-low,
.ia-badge-evidence {
    background: var(--mist) !important;
    color: var(--deep) !important;
}

.ia-evidence-list {
    display: grid;
    gap: 0.75rem;
}

.ia-evidence-card {
    background: var(--paper);
    border: 0;
    border-radius: 18px;
    box-shadow: var(--soft-shadow);
    padding: 1rem 1.1rem;
}

.ia-evidence-meta {
    color: var(--deep);
    font-size: 0.82rem;
    font-weight: 760;
    margin-bottom: 0.45rem;
}

.ia-evidence-quote {
    color: var(--ink);
    font-size: 1rem;
    line-height: 1.72;
}

.ia-evidence-foot {
    color: var(--muted);
    font-size: 0.82rem;
    margin-top: 0.55rem;
}

.ia-card {
    background: var(--paper);
    border: 0;
    border-radius: 18px;
    box-shadow: var(--soft-shadow);
    padding: 1rem 1.1rem;
}

.ia-card-title {
    color: var(--ink);
    font-size: 1rem;
    font-weight: 780;
    margin-bottom: 0.35rem;
}

.ia-card-body {
    color: var(--muted);
    font-size: 0.92rem;
    line-height: 1.6;
}

.ia-mini {
    color: var(--muted);
    font-size: 0.82rem;
}

div[data-testid="stDataFrame"],
div[data-testid="stTable"] {
    background: var(--paper) !important;
    border: 0 !important;
    border-radius: 18px !important;
    box-shadow: var(--soft-shadow);
    overflow: hidden;
}

[data-testid="stProgress"] > div {
    background: var(--cream) !important;
}

[data-testid="stProgress"] > div > div > div > div {
    background-color: var(--deep) !important;
}

[data-testid="stAlert"] {
    background: var(--paper) !important;
    border: 0 !important;
    border-radius: 16px !important;
    box-shadow: var(--soft-shadow);
    color: var(--ink) !important;
}

code {
    background: var(--mist) !important;
    border: 0 !important;
    border-radius: 8px;
    color: var(--ink) !important;
}

hr {
    display: none !important;
}

@media (max-width: 900px) {
    [data-testid="stAppViewContainer"] .main .block-container {
        padding: 1.4rem 1rem 2.5rem;
    }
}
</style>""", unsafe_allow_html=True)


def apply_leaf_green_theme() -> None:
    st.markdown("""<style>
:root {
    --leaf-950: #0E2B12;
    --leaf-800: #2F5B2F;
    --leaf-600: #4F7D2D;
    --leaf-400: #8FAA56;
    --leaf-150: #EAF59A;
    --leaf-bg: #86A184;
    --leaf-paper: #FBFDEB;
    --leaf-mist: #EEF5D4;
    --leaf-line: #D8E58F;
    --leaf-text: #132214;
    --leaf-muted: #586B4C;
    --leaf-shadow: 0 18px 42px rgba(14, 43, 18, 0.16);
    --leaf-soft-shadow: 0 10px 26px rgba(14, 43, 18, 0.10);
}

html, body, [data-testid="stAppViewContainer"] {
    background-color: var(--leaf-bg) !important;
    background-image:
        linear-gradient(rgba(134, 161, 132, 0.84), rgba(134, 161, 132, 0.84)),
        url("data:image/svg+xml,%3Csvg width='260' height='260' viewBox='0 0 260 260' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' stroke='%23F7F6E8' stroke-width='3' stroke-linecap='round' opacity='0.75'%3E%3Cpath d='M40 42 C70 58 92 76 110 104'/%3E%3Cpath d='M58 55 C75 42 88 38 100 40 C92 57 79 65 58 55Z'/%3E%3Cpath d='M77 73 C96 61 111 60 126 66 C113 82 97 88 77 73Z'/%3E%3Cpath d='M160 30 C144 62 138 92 141 122'/%3E%3Cpath d='M155 55 C174 49 188 52 198 62 C180 72 166 70 155 55Z'/%3E%3Cpath d='M148 84 C169 83 183 90 193 104 C172 110 158 102 148 84Z'/%3E%3Cpath d='M42 178 C72 162 103 154 135 154'/%3E%3Cpath d='M68 170 C58 148 59 132 68 119 C82 139 82 155 68 170Z'/%3E%3Cpath d='M98 160 C93 136 99 120 113 108 C122 132 116 148 98 160Z'/%3E%3Cpath d='M188 170 C164 190 148 210 141 235'/%3E%3Cpath d='M169 188 C193 187 210 195 221 209 C197 217 181 209 169 188Z'/%3E%3Cpath d='M154 207 C177 213 190 225 196 241 C172 242 158 231 154 207Z'/%3E%3C/g%3E%3C/svg%3E");
    background-size: auto, 360px 360px;
    color: var(--leaf-text) !important;
    font-family: "Avenir Next", "Nunito Sans", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif !important;
}

[data-testid="stHeader"] {
    background: rgba(134, 161, 132, 0.74) !important;
    backdrop-filter: blur(14px);
}

[data-testid="stToolbar"] {
    visibility: hidden !important;
}

[data-testid="stToolbar"] [data-testid="stExpandSidebarButton"],
[data-testid="stToolbar"] [data-testid="stSidebarCollapseButton"],
[data-testid="stToolbar"] [data-testid="collapsedControl"] {
    visibility: visible !important;
}

[data-testid="stAppViewContainer"] .main .block-container {
    max-width: 1180px;
    padding: 2.15rem 2.3rem 3.2rem;
}

[data-testid="stSidebar"] {
    background: var(--leaf-950) !important;
    box-shadow: 12px 0 34px rgba(14, 43, 18, 0.22) !important;
}

[data-testid="stSidebar"] * {
    color: #F6FBE6 !important;
}

[data-testid="stSidebar"] .stButton > button {
    background: var(--leaf-800) !important;
    color: #F6FBE6 !important;
    box-shadow: none !important;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: var(--leaf-600) !important;
}

[data-testid="stSidebar"] [data-testid="stProgress"] > div {
    background: rgba(234, 245, 154, 0.22) !important;
}

[data-testid="stSidebar"] [data-testid="stProgress"] > div > div > div > div {
    background: var(--leaf-150) !important;
}

h1 {
    color: #F7FBE9 !important;
    font-family: "Songti SC", "STSong", "Avenir Next", "PingFang SC", serif !important;
    font-size: clamp(2.15rem, 3.5vw, 3rem) !important;
    font-weight: 650 !important;
    text-shadow: 0 2px 18px rgba(14, 43, 18, 0.24);
}

h2, h3 {
    color: var(--leaf-text) !important;
    font-family: "Avenir Next", "PingFang SC", sans-serif !important;
    font-weight: 760 !important;
}

p, label, span, div {
    letter-spacing: 0 !important;
}

.ia-flow-stepper {
    gap: 0.62rem !important;
}

.ia-step-pill {
    background: var(--leaf-paper) !important;
    color: var(--leaf-muted) !important;
    box-shadow: var(--leaf-soft-shadow) !important;
}

.ia-step-pill.current {
    background: var(--leaf-150) !important;
    color: var(--leaf-950) !important;
}

.ia-step-pill.done {
    background: var(--leaf-400) !important;
    color: var(--leaf-950) !important;
}

.ia-step-pill.locked {
    background: rgba(238, 245, 212, 0.76) !important;
    color: var(--leaf-muted) !important;
}

.ia-step-number {
    align-items: center;
    background: rgba(14, 43, 18, 0.12) !important;
    border-radius: 999px !important;
    box-sizing: border-box;
    color: var(--leaf-950) !important;
    display: inline-flex;
    flex-shrink: 0;
    font-size: 0.76rem;
    font-weight: 760;
    height: 1.35rem;
    justify-content: center;
    line-height: 1;
    min-height: 1.35rem;
    min-width: 1.35rem;
    padding: 0 !important;
    width: 1.35rem;
}

.ia-step-intro {
    background: var(--leaf-150) !important;
    color: var(--leaf-950) !important;
    box-shadow: var(--leaf-shadow) !important;
}

.ia-step-kicker {
    color: var(--leaf-800) !important;
}

.ia-step-intro p {
    color: var(--leaf-950) !important;
}

[data-testid="stForm"],
[data-testid="stFileUploaderDropzone"],
div[data-testid="stMetric"],
div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stExpander"] details,
.ia-card,
.ia-evidence-card,
div[data-testid="stDataFrame"],
div[data-testid="stTable"] {
    background: var(--leaf-paper) !important;
    border: 0 !important;
    border-radius: 20px !important;
    box-shadow: var(--leaf-shadow) !important;
}

div[data-testid="stMetric"]:nth-of-type(even),
.ia-evidence-card:nth-child(even),
.ia-card:nth-child(even) {
    background: var(--leaf-mist) !important;
}

div[data-testid="stMetricLabel"] p,
.ia-card-body,
.ia-evidence-foot,
.ia-mini {
    color: var(--leaf-muted) !important;
}

div[data-testid="stMetricValue"],
.ia-card-title,
.ia-topic-cell,
.ia-evidence-quote {
    color: var(--leaf-text) !important;
}

.stTabs [data-baseweb="tab-list"] {
    background: var(--leaf-800) !important;
    border: 0 !important;
    border-radius: 18px !important;
}

.stTabs [data-baseweb="tab"] {
    color: #F6FBE6 !important;
    border-radius: 14px !important;
}

.stTabs [aria-selected="true"] {
    background: var(--leaf-150) !important;
    color: var(--leaf-950) !important;
    box-shadow: 0 10px 24px rgba(14, 43, 18, 0.18) !important;
}

.stButton > button,
.stDownloadButton > button,
button[kind="secondary"] {
    background: var(--leaf-400) !important;
    border: 0 !important;
    border-radius: 16px !important;
    color: var(--leaf-950) !important;
    box-shadow: 0 10px 24px rgba(14, 43, 18, 0.16) !important;
    font-weight: 780 !important;
}

.stButton > button:hover,
.stDownloadButton > button:hover,
button[kind="secondary"]:hover {
    background: var(--leaf-150) !important;
    box-shadow: 0 14px 30px rgba(14, 43, 18, 0.22) !important;
    color: var(--leaf-950) !important;
    transform: translateY(-1px);
}

.stButton > button[kind="primary"],
button[kind="primary"] {
    background: var(--leaf-950) !important;
    color: #F6FBE6 !important;
}

.stButton > button[kind="primary"]:hover,
button[kind="primary"]:hover {
    background: var(--leaf-800) !important;
    color: #F6FBE6 !important;
}

.stButton > button:disabled,
button:disabled {
    background: rgba(238, 245, 212, 0.68) !important;
    color: rgba(19, 34, 20, 0.45) !important;
    box-shadow: none !important;
}

[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"],
[data-baseweb="input"] > div,
[data-baseweb="textarea"] > div,
input, textarea, [data-baseweb="select"] > div {
    background: #FBFDEB !important;
    border: 1.5px solid var(--leaf-line) !important;
    border-radius: 20px !important;
    box-shadow: none !important;
    color: var(--leaf-text) !important;
}

input, textarea {
    border: 0 !important;
}

[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"]:focus-within,
input:focus, textarea:focus, [data-baseweb="select"] > div:focus-within {
    border-color: var(--leaf-600) !important;
    box-shadow: 0 0 0 4px rgba(234, 245, 154, 0.34) !important;
}

[data-baseweb="tag"] {
    background: var(--leaf-400) !important;
    color: var(--leaf-950) !important;
    border: 0 !important;
}

[data-baseweb="tag"] span,
[data-baseweb="tag"] svg {
    color: var(--leaf-950) !important;
    fill: var(--leaf-950) !important;
}

.ia-table-wrap {
    background: var(--leaf-paper) !important;
    border-radius: 22px !important;
    box-shadow: var(--leaf-shadow) !important;
}

.ia-insight-table thead th {
    background: var(--leaf-950) !important;
    color: #F6FBE6 !important;
}

.ia-insight-table tbody td {
    background: #FBFDEB !important;
    color: var(--leaf-text) !important;
}

.ia-insight-table tbody tr:nth-child(even) td {
    background: #E7F0C0 !important;
}

.ia-insight-table tbody tr:hover td {
    background: var(--leaf-150) !important;
}

.ia-summary-cell {
    color: #243D20 !important;
}

.ia-badge-high {
    background: var(--leaf-950) !important;
    color: #F6FBE6 !important;
}

.ia-badge-medium {
    background: var(--leaf-600) !important;
    color: #F6FBE6 !important;
}

.ia-badge-low,
.ia-badge-evidence {
    background: var(--leaf-150) !important;
    color: var(--leaf-950) !important;
}

.ia-evidence-meta {
    color: var(--leaf-800) !important;
}

[data-testid="stAlert"] {
    background: var(--leaf-150) !important;
    border: 0 !important;
    color: var(--leaf-950) !important;
}

[data-testid="stProgress"] > div {
    background: rgba(234, 245, 154, 0.35) !important;
}

[data-testid="stProgress"] > div > div > div > div {
    background-color: var(--leaf-950) !important;
}

code {
    background: #E7F0C0 !important;
    color: var(--leaf-950) !important;
}

@media (max-width: 900px) {
    [data-testid="stAppViewContainer"] .main .block-container {
        padding: 1.3rem 1rem 2.5rem;
    }
}
</style>""", unsafe_allow_html=True)


def apply_soft_sage_theme() -> None:
    st.markdown("""<style>
:root {
    --base-green: #EAF59A;
    --bg-wash: #F6F9D6;
    --surface: #FFFFF6;
    --surface-green: #F1F6C7;
    --surface-sage: #DCE7A8;
    --line: #CFDA8E;
    --line-soft: #E4EAB8;
    --sage: #9CAD68;
    --moss: #657646;
    --forest: #18351E;
    --text: #1F2A1D;
    --muted: #66715A;
    --shadow: 0 18px 42px rgba(52, 72, 38, 0.11);
    --soft-shadow: 0 8px 22px rgba(52, 72, 38, 0.08);
}

@keyframes iaPageIn {
    from { opacity: 0; transform: translateY(8px); }
    to { opacity: 1; transform: translateY(0); }
}

html, body, [data-testid="stAppViewContainer"] {
    background-color: var(--base-green) !important;
    background-image:
        linear-gradient(rgba(248, 250, 218, 0.78), rgba(248, 250, 218, 0.78)),
        url("data:image/svg+xml,%3Csvg width='340' height='340' viewBox='0 0 340 340' xmlns='http://www.w3.org/2000/svg'%3E%3Cg fill='none' stroke='%23FFFFF6' stroke-width='2.4' stroke-linecap='round' opacity='0.42'%3E%3Cpath d='M54 70 C92 84 122 112 142 148'/%3E%3Cpath d='M78 82 C96 63 116 58 136 64 C122 86 102 95 78 82Z'/%3E%3Cpath d='M103 108 C128 92 151 94 170 106 C149 126 126 132 103 108Z'/%3E%3Cpath d='M246 34 C216 78 205 119 213 160'/%3E%3Cpath d='M235 68 C261 59 285 65 301 83 C276 97 253 92 235 68Z'/%3E%3Cpath d='M220 107 C249 106 270 119 283 141 C253 149 232 137 220 107Z'/%3E%3Cpath d='M38 238 C83 207 129 197 178 205'/%3E%3Cpath d='M76 220 C59 190 59 165 73 145 C94 173 96 199 76 220Z'/%3E%3Cpath d='M119 207 C111 174 121 149 145 132 C157 166 149 191 119 207Z'/%3E%3Cpath d='M250 235 C218 262 196 290 185 324'/%3E%3Cpath d='M225 260 C258 256 284 267 302 289 C268 302 244 291 225 260Z'/%3E%3Cpath d='M202 285 C232 292 251 310 260 334 C228 335 207 321 202 285Z'/%3E%3C/g%3E%3C/svg%3E");
    background-size: auto, 420px 420px;
    color: var(--text) !important;
    font-family: "Avenir Next", "Nunito Sans", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif !important;
}

[data-testid="stHeader"] {
    background: rgba(246, 249, 214, 0.8) !important;
    backdrop-filter: blur(14px);
}

[data-testid="stToolbar"] {
    visibility: hidden !important;
}

[data-testid="stToolbar"] [data-testid="stExpandSidebarButton"],
[data-testid="stToolbar"] [data-testid="stSidebarCollapseButton"],
[data-testid="stToolbar"] [data-testid="collapsedControl"] {
    visibility: visible !important;
}

[data-testid="stAppViewContainer"] .main .block-container {
    animation: iaPageIn 260ms ease-out;
    max-width: 1180px;
    padding: 2rem 2.3rem 3.2rem;
}

[data-testid="stSidebar"] {
    background: #F1F6C7 !important;
    border-right: 0 !important;
    box-shadow: 12px 0 30px rgba(52, 72, 38, 0.10) !important;
}

[data-testid="stSidebar"] * {
    color: var(--text) !important;
}

[data-testid="stSidebar"] .stButton > button {
    background: #DCE7A8 !important;
    color: var(--forest) !important;
    box-shadow: none !important;
}

[data-testid="stSidebar"] .stButton > button:hover {
    background: #CFDD8F !important;
}

h1 {
    color: var(--forest) !important;
    font-family: "Songti SC", "STSong", "Avenir Next", "PingFang SC", serif !important;
    font-size: clamp(2rem, 3.2vw, 2.85rem) !important;
    font-weight: 620 !important;
    text-shadow: none !important;
}

h2, h3 {
    color: var(--forest) !important;
    font-family: "Avenir Next", "PingFang SC", sans-serif !important;
    font-weight: 760 !important;
}

p, label, span, div {
    letter-spacing: 0 !important;
}

.ia-flow-stepper {
    gap: 0.55rem !important;
}

.ia-step-pill {
    background: var(--surface) !important;
    color: var(--muted) !important;
    border: 1px solid var(--line-soft) !important;
    box-shadow: var(--soft-shadow) !important;
}

.ia-step-pill.current {
    background: var(--forest) !important;
    color: #FFFFF6 !important;
}

.ia-step-pill.done {
    background: var(--surface-sage) !important;
    color: var(--forest) !important;
}

.ia-step-pill.locked {
    background: rgba(255, 255, 246, 0.58) !important;
    color: var(--muted) !important;
    box-shadow: none !important;
}

.ia-step-number {
    align-items: center;
    background: rgba(255, 255, 246, 0.62) !important;
    border: 0 !important;
    border-radius: 999px !important;
    box-sizing: border-box;
    color: inherit !important;
    display: inline-flex;
    flex-shrink: 0;
    font-size: 0.76rem;
    font-weight: 760;
    height: 1.35rem;
    justify-content: center;
    line-height: 1;
    min-height: 1.35rem;
    min-width: 1.35rem;
    padding: 0 !important;
    width: 1.35rem;
}

.ia-step-intro {
    background: var(--surface-green) !important;
    border: 1px solid var(--line-soft) !important;
    border-radius: 18px !important;
    box-shadow: var(--soft-shadow) !important;
}

.ia-step-kicker {
    color: var(--moss) !important;
}

.ia-step-intro p {
    color: var(--text) !important;
}

[data-testid="stForm"],
[data-testid="stFileUploaderDropzone"],
div[data-testid="stMetric"],
div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stExpander"] details,
.ia-card,
.ia-evidence-card,
div[data-testid="stDataFrame"],
div[data-testid="stTable"] {
    background: var(--surface) !important;
    border: 1px solid var(--line-soft) !important;
    border-radius: 20px !important;
    box-shadow: var(--shadow) !important;
}

div[data-testid="stMetric"]:nth-child(even),
.ia-evidence-card:nth-child(even) {
    background: var(--surface-green) !important;
}

div[data-testid="stMetricLabel"] p,
.ia-card-body,
.ia-evidence-foot,
.ia-mini {
    color: var(--muted) !important;
}

div[data-testid="stMetricValue"],
.ia-card-title,
.ia-topic-cell,
.ia-evidence-quote {
    color: var(--text) !important;
}

.stTabs [data-baseweb="tab-list"] {
    background: var(--surface-sage) !important;
    border: 1px solid var(--line) !important;
    border-radius: 18px !important;
}

.stTabs [data-baseweb="tab"] {
    color: var(--moss) !important;
    border-radius: 14px !important;
}

.stTabs [aria-selected="true"] {
    background: var(--surface) !important;
    color: var(--forest) !important;
    box-shadow: var(--soft-shadow) !important;
}

.stButton > button,
.stDownloadButton > button,
button[kind="secondary"] {
    background: var(--surface-sage) !important;
    border: 1px solid var(--line) !important;
    border-radius: 16px !important;
    box-shadow: var(--soft-shadow) !important;
    color: var(--forest) !important;
    font-weight: 760 !important;
}

.stButton > button:hover,
.stDownloadButton > button:hover,
button[kind="secondary"]:hover {
    background: var(--surface-green) !important;
    box-shadow: var(--shadow) !important;
    color: var(--forest) !important;
    transform: translateY(-1px);
}

.stButton > button[kind="primary"],
button[kind="primary"] {
    background: var(--forest) !important;
    border-color: var(--forest) !important;
    color: #FFFFF6 !important;
}

.stButton > button[kind="primary"]:hover,
button[kind="primary"]:hover {
    background: var(--moss) !important;
    border-color: var(--moss) !important;
    color: #FFFFF6 !important;
}

.stButton > button:disabled,
button:disabled {
    background: rgba(255, 255, 246, 0.62) !important;
    color: rgba(31, 42, 29, 0.42) !important;
    box-shadow: none !important;
}

[data-baseweb="input"],
[data-baseweb="textarea"],
[data-baseweb="select"],
[data-baseweb="input"] > div,
[data-baseweb="textarea"] > div,
input, textarea, [data-baseweb="select"] > div {
    background: var(--surface) !important;
    border: 1.5px solid var(--line) !important;
    border-radius: 20px !important;
    box-shadow: none !important;
    color: var(--text) !important;
}

input, textarea {
    border: 0 !important;
}

[data-baseweb="input"]:focus-within,
[data-baseweb="textarea"]:focus-within,
[data-baseweb="select"]:focus-within,
input:focus, textarea:focus, [data-baseweb="select"] > div:focus-within {
    border-color: var(--moss) !important;
    box-shadow: 0 0 0 4px rgba(156, 173, 104, 0.24) !important;
}

[data-baseweb="tag"] {
    background: var(--surface-sage) !important;
    color: var(--forest) !important;
    border: 0 !important;
}

[data-baseweb="tag"] span,
[data-baseweb="tag"] svg {
    color: var(--forest) !important;
    fill: var(--forest) !important;
}

.ia-table-wrap {
    background: var(--surface) !important;
    border: 1px solid var(--line-soft) !important;
    border-radius: 22px !important;
    box-shadow: var(--shadow) !important;
}

.ia-insight-table thead th {
    background: var(--forest) !important;
    color: #FFFFF6 !important;
}

.ia-insight-table tbody td {
    background: var(--surface) !important;
    color: var(--text) !important;
}

.ia-insight-table tbody tr:nth-child(even) td {
    background: var(--surface-green) !important;
}

.ia-insight-table tbody tr:hover td {
    background: var(--surface-sage) !important;
}

.ia-summary-cell {
    color: #31402D !important;
}

.ia-badge-high {
    background: var(--forest) !important;
    color: #FFFFF6 !important;
}

.ia-badge-medium {
    background: var(--moss) !important;
    color: #FFFFF6 !important;
}

.ia-badge-low,
.ia-badge-evidence {
    background: var(--surface-sage) !important;
    color: var(--forest) !important;
}

.ia-evidence-meta {
    color: var(--moss) !important;
}

[data-testid="stAlert"] {
    background: var(--surface-green) !important;
    border: 1px solid var(--line-soft) !important;
    color: var(--forest) !important;
}

[data-testid="stProgress"] > div {
    background: rgba(255, 255, 246, 0.72) !important;
}

[data-testid="stProgress"] > div > div > div > div {
    background-color: var(--forest) !important;
}

code {
    background: var(--surface-green) !important;
    color: var(--forest) !important;
}

@media (max-width: 900px) {
    [data-testid="stAppViewContainer"] .main .block-container {
        padding: 1.3rem 1rem 2.5rem;
    }
}
</style>""", unsafe_allow_html=True)


def init_state() -> None:
    defaults = {
        "project": {
            "product_name": "Portable Blender / 便携榨汁杯",
            "platform": "Amazon",
            "category": "小家电",
            "goal": "找出差评原因 + 优化商品详情页",
            "brand_context": "便携、平价、适合新手使用",
        },
        "items": [],
        "insights": [],
        "selected_topic": None,
        "current_evidence": [],
        "recommendations": "",
        "current_step": STEPS[0],
        "active_task_id": "",
        "action_plan": [],
        "saved_reports": [],
        "product_profile": {},
        "latest_new_item_ids": [],
        "last_import_stats": {},
        "map_view": "图表",
        "pending_delete_task_id": "",
        "appearance_mode": "日间",
        "density_mode": "舒适",
        "text_size_mode": "标准",
        "knowledge_base": {
            "brand_voice": "清楚、真诚、不夸大，适合普通消费者理解。",
            "product_rules": "不要承诺无条件防漏、无限续航或可打碎所有冰块。",
            "service_policy": "遇到漏水、缺配件、无法启动等问题，先收集照片/视频，再判断补发配件或换货。",
            "platform_notes": "不同平台标题和详情页规范不同，建议先作为内容草稿使用。",
        },
        "audit_log": [],
        "user_role": "店主/运营",
        "connector_status": {
            "Amazon Review CSV": "可导入 CSV",
            "淘宝/天猫评论": "模板演示",
            "抖音电商评论": "模板演示",
            "客服聊天记录": "TXT 演示",
            "图片 OCR": "入口预留",
        },
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def clear_downstream_analysis() -> None:
    st.session_state["insights"] = []
    st.session_state["selected_topic"] = None
    st.session_state["current_evidence"] = []
    st.session_state["recommendations"] = ""
    st.session_state["action_plan"] = []


def task_summary_label(task: dict) -> str:
    sample = task.get("sample_size", 0)
    updated = task.get("updated_at") or "未更新"
    product_name = task.get("product_name") or "未命名商品"
    platform = task.get("platform") or "未填写"
    return f"{product_name} · {platform} · {sample} 条 · {updated}"


def current_task_id() -> str:
    task_id = st.session_state.get("active_task_id")
    if task_id:
        return task_id
    task_id = task_id_from_project(st.session_state.get("project", {}))
    st.session_state["active_task_id"] = task_id
    return task_id


def serialize_evidence_results(evidence: list[EvidenceResult | dict]) -> list[dict]:
    rows = []
    for item in evidence or []:
        if hasattr(item, "to_dict"):
            rows.append(item.to_dict())
        elif isinstance(item, dict):
            rows.append(item)
    return rows


def load_evidence_results(rows: list[dict]) -> list[EvidenceResult]:
    results = []
    for row in rows or []:
        try:
            results.append(EvidenceResult(**row))
        except TypeError:
            continue
    return results


def serialize_current_task() -> dict:
    items = st.session_state.get("items", [])
    insights = st.session_state.get("insights", [])
    top_issue = insights[0].topic if insights else "暂无"
    return {
        "project": st.session_state.get("project", {}),
        "items": [item.to_dict() for item in items],
        "sample_size": len(items),
        "top_issue": top_issue,
        "selected_topic": st.session_state.get("selected_topic"),
        "current_evidence": serialize_evidence_results(st.session_state.get("current_evidence", [])),
        "recommendations": st.session_state.get("recommendations", ""),
        "current_step": st.session_state.get("current_step", STEPS[0]),
        "product_profile": st.session_state.get("product_profile", {}),
        "latest_new_item_ids": st.session_state.get("latest_new_item_ids", []),
        "last_import_stats": st.session_state.get("last_import_stats", {}),
        "knowledge_base": st.session_state.get("knowledge_base", {}),
        "action_plan": st.session_state.get("action_plan", []),
        "saved_reports": st.session_state.get("saved_reports", []),
        "user_role": st.session_state.get("user_role", "店主/运营"),
        "audit_log": st.session_state.get("audit_log", []),
    }


def save_current_task_snapshot() -> None:
    save_task_state(current_task_id(), serialize_current_task())


def load_task_snapshot(task_id: str) -> bool:
    data = load_task_state(task_id)
    if not data:
        return False
    st.session_state["active_task_id"] = task_id
    st.session_state["project"] = data.get("project", st.session_state["project"])
    st.session_state["items"] = [FeedbackItem(**row) for row in data.get("items", [])]
    st.session_state["insights"] = generate_insights(st.session_state["items"]) if st.session_state["items"] else []
    saved_topic = data.get("selected_topic")
    topics = [insight.topic for insight in st.session_state["insights"]]
    if saved_topic in topics:
        st.session_state["selected_topic"] = saved_topic
    else:
        st.session_state["selected_topic"] = topics[0] if topics else None
    st.session_state["current_evidence"] = load_evidence_results(data.get("current_evidence", []))
    st.session_state["recommendations"] = data.get("recommendations", "")
    st.session_state["product_profile"] = data.get("product_profile", {})
    st.session_state["latest_new_item_ids"] = data.get("latest_new_item_ids", [])
    st.session_state["last_import_stats"] = data.get("last_import_stats", {})
    st.session_state["knowledge_base"] = data.get("knowledge_base", st.session_state.get("knowledge_base", {}))
    st.session_state["action_plan"] = data.get("action_plan", [])
    st.session_state["saved_reports"] = data.get("saved_reports", [])
    st.session_state["user_role"] = data.get("user_role", st.session_state.get("user_role", "店主/运营"))
    st.session_state["audit_log"] = data.get("audit_log", st.session_state.get("audit_log", []))
    restored_outputs = False
    if st.session_state["items"] and st.session_state["insights"] and st.session_state["selected_topic"]:
        insight = get_selected_insight()
        if insight:
            if not st.session_state["current_evidence"]:
                index = SimpleVectorIndex(st.session_state["items"])
                st.session_state["current_evidence"] = index.search(
                    f"{insight.topic} {insight.summary}",
                    top_k=6,
                    topic=insight.topic,
                )
                restored_outputs = True
            if not st.session_state["recommendations"]:
                st.session_state["recommendations"] = generate_recommendations(
                    insight,
                    st.session_state["current_evidence"],
                )
                restored_outputs = True
            if not st.session_state["action_plan"]:
                st.session_state["action_plan"] = build_action_plan_items(
                    insight,
                    st.session_state["current_evidence"],
                )
                restored_outputs = True
    save_feedback(st.session_state["items"])
    if restored_outputs:
        save_current_task_snapshot()
    return True


def start_blank_task() -> None:
    st.session_state["project"] = {
        "product_name": "",
        "platform": "Amazon",
        "category": "",
        "goal": "整理买家评论",
        "brand_context": "",
    }
    st.session_state["items"] = []
    st.session_state["insights"] = []
    st.session_state["selected_topic"] = None
    st.session_state["current_evidence"] = []
    st.session_state["recommendations"] = ""
    st.session_state["action_plan"] = []
    st.session_state["saved_reports"] = []
    st.session_state["product_profile"] = {}
    st.session_state["latest_new_item_ids"] = []
    st.session_state["last_import_stats"] = {}
    st.session_state["active_task_id"] = ""
    st.session_state["pending_delete_task_id"] = ""
    save_feedback([])
    select_step("1 Project Setup")


def apply_view_preferences() -> None:
    appearance = st.session_state.get("appearance_mode", "日间")
    density = st.session_state.get("density_mode", "舒适")
    text_size = st.session_state.get("text_size_mode", "标准")
    if appearance == "夜间":
        palette = {
            "cream": "#24211D",
            "paper": "#312C27",
            "mist": "#1E1B18",
            "stone": "#4B4139",
            "shell": "#5A4B40",
            "clay": "#8E7564",
            "ink": "#F4EEE7",
            "muted": "#C7B9AD",
            "deep": "#D6B8A2",
            "bg": "linear-gradient(180deg, #24211D 0%, #1E1B18 52%, #2C2722 100%)",
            "header": "rgba(36, 33, 29, 0.88)",
            "shadow": "0 16px 36px rgba(0, 0, 0, 0.28)",
            "soft_shadow": "0 10px 24px rgba(0, 0, 0, 0.22)",
        }
    else:
        palette = {
            "cream": "#F5EBE0",
            "paper": "#FFFDF8",
            "mist": "#EDEDE9",
            "stone": "#D6CCC2",
            "shell": "#E3D5CA",
            "clay": "#D5BDAF",
            "ink": "#2F2B27",
            "muted": "#756D66",
            "deep": "#6E5B4E",
            "bg": "linear-gradient(180deg, #F5EBE0 0%, #FAF7F2 46%, #EDEDE9 100%)",
            "header": "rgba(245, 235, 224, 0.92)",
            "shadow": "0 18px 44px rgba(72, 58, 48, 0.10)",
            "soft_shadow": "0 10px 26px rgba(72, 58, 48, 0.07)",
        }
    gap = "1.15rem" if density == "舒适" else "0.72rem"
    card_pad = "1rem 1.1rem" if density == "舒适" else "0.78rem 0.9rem"
    metric_pad = "0.95rem 1rem" if density == "舒适" else "0.72rem 0.82rem"
    text_scale = "1.06" if text_size == "大字" else "1"
    st.markdown(
        f"""
        <style>
        :root {{
            --cream: {palette["cream"]};
            --paper: {palette["paper"]};
            --mist: {palette["mist"]};
            --stone: {palette["stone"]};
            --shell: {palette["shell"]};
            --clay: {palette["clay"]};
            --ink: {palette["ink"]};
            --muted: {palette["muted"]};
            --deep: {palette["deep"]};
            --shadow: {palette["shadow"]};
            --soft-shadow: {palette["soft_shadow"]};
            --ia-gap: {gap};
            --ia-card-pad: {card_pad};
            --ia-text-scale: {text_scale};
        }}

        html, body, [data-testid="stAppViewContainer"] {{
            background: {palette["bg"]} !important;
            color: var(--ink) !important;
        }}

        [data-testid="stHeader"] {{
            background: {palette["header"]} !important;
        }}

        [data-testid="stSidebar"] {{
            background: var(--mist) !important;
        }}

        [data-testid="stAppViewContainer"] .main .block-container {{
            font-size: calc(1rem * var(--ia-text-scale));
        }}

        [data-testid="stVerticalBlock"] {{
            gap: var(--ia-gap) !important;
        }}

        .ia-card,
        .ia-evidence-card,
        div[data-testid="stMetric"],
        div[data-testid="stDataFrame"],
        div[data-testid="stTable"],
        [data-testid="stForm"],
        [data-testid="stFileUploaderDropzone"],
        div[data-testid="stExpander"] details,
        [data-testid="stAlert"] {{
            margin-bottom: var(--ia-gap) !important;
        }}

        .ia-card,
        .ia-evidence-card {{
            padding: var(--ia-card-pad) !important;
        }}

        div[data-testid="stMetric"] {{
            padding: {metric_pad} !important;
        }}

        .ia-card + div[data-testid="stMetric"],
        .ia-card + .ia-card,
        div[data-testid="stMetric"] + .ia-card {{
            margin-top: 0.25rem !important;
        }}

        .ia-top-tools {{
            align-items: center;
            background: var(--paper);
            border-radius: 18px;
            box-shadow: var(--soft-shadow);
            color: var(--muted);
            display: flex;
            min-height: 3.1rem;
            padding: 0.85rem 1rem;
        }}

        .ia-top-tools strong {{
            color: var(--ink);
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def select_step(step: str) -> None:
    st.session_state["current_step"] = step


def add_audit(event: str, detail: str = "") -> None:
    st.session_state.setdefault("audit_log", [])
    st.session_state["audit_log"].insert(
        0,
        {
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "事件": event,
            "说明": detail,
            "角色": st.session_state.get("user_role", "店主/运营"),
        },
    )
    st.session_state["audit_log"] = st.session_state["audit_log"][:60]


def step_done(step: str) -> bool:
    if step in V2_PAGES:
        if step == "V2 Action Plan":
            return bool(st.session_state.get("action_plan"))
        if step == "V2 Reports":
            return bool(st.session_state.get("saved_reports"))
        if step == "V2 Knowledge Base":
            return bool(st.session_state.get("product_profile") or st.session_state.get("items"))
        if step == "V2 Settings":
            return True
        return bool(st.session_state.get("items"))
    project = st.session_state.get("project", {})
    if step == "1 Project Setup":
        return bool(project.get("product_name") and project.get("platform") and project.get("category"))
    if step == "2 Data Intake":
        return bool(st.session_state.get("items"))
    if step == "3 Insight Clusters":
        return bool(st.session_state.get("insights"))
    if step == "4 Evidence View":
        return bool(st.session_state.get("selected_topic") and st.session_state.get("current_evidence"))
    if step == "5 Recommendations":
        return bool(
            st.session_state.get("recommendations")
            or st.session_state.get("action_plan")
            or st.session_state.get("saved_reports")
        )
    return False


def can_access_step(step: str) -> bool:
    if step in V2_PAGES:
        if step in {"V2 Dashboard", "V2 Settings", "V2 Knowledge Base"}:
            return True
        if step == "V2 Action Plan":
            return bool(st.session_state.get("recommendations") or st.session_state.get("insights"))
        if step == "V2 Reports":
            return bool(st.session_state.get("items"))
        return True
    if step == "1 Project Setup":
        return True
    if step == "2 Data Intake":
        return step_done("1 Project Setup")
    if step == "3 Insight Clusters":
        return bool(st.session_state.get("items"))
    if step == "4 Evidence View":
        return bool(st.session_state.get("insights"))
    if step == "5 Recommendations":
        return bool(
            st.session_state.get("selected_topic")
            and (
                st.session_state.get("current_evidence")
                or st.session_state.get("recommendations")
                or st.session_state.get("action_plan")
                or st.session_state.get("saved_reports")
            )
        )
    return False


def best_available_step() -> str:
    current_step = st.session_state.get("current_step")
    if current_step in V2_PAGES and can_access_step(current_step):
        return current_step
    if can_access_step("5 Recommendations"):
        return "5 Recommendations"
    if can_access_step("4 Evidence View"):
        return "4 Evidence View"
    if can_access_step("3 Insight Clusters"):
        return "3 Insight Clusters"
    if can_access_step("2 Data Intake"):
        return "2 Data Intake"
    return "1 Project Setup"


def ensure_current_step() -> None:
    current_step = st.session_state.get("current_step", STEPS[0])
    if current_step not in STEPS + V2_PAGES or not can_access_step(current_step):
        st.session_state["current_step"] = best_available_step()


def update_product_profile(items, insights, new_items) -> None:
    product_name = st.session_state["project"].get("product_name", "未命名商品")
    previous_profile = load_product_profile(product_name) or st.session_state.get("product_profile", {})
    profile = build_product_profile(
        st.session_state["project"],
        items,
        insights,
        new_items=new_items,
        previous_profile=previous_profile,
        knowledge_base=st.session_state.get("knowledge_base", {}),
    )
    st.session_state["product_profile"] = profile
    save_product_profile(product_name, profile)
    append_profile_history(product_name, profile)


def set_items_and_generate_insights(items, import_mode: str = IMPORT_MODE_REPLACE) -> None:
    existing_items = st.session_state.get("items", [])
    if import_mode in {IMPORT_MODE_APPEND, IMPORT_MODE_MERGE} and existing_items:
        final_items, new_items, duplicate_count = merge_feedback_items(existing_items, items)
    else:
        final_items = items
        new_items = items
        duplicate_count = 0

    st.session_state["items"] = final_items
    clear_downstream_analysis()
    st.session_state["insights"] = generate_insights(final_items)
    if st.session_state["insights"]:
        st.session_state["selected_topic"] = st.session_state["insights"][0].topic
    st.session_state["latest_new_item_ids"] = [item.feedback_id for item in new_items]
    st.session_state["last_import_stats"] = {
        "导入方式": import_mode,
        "本次识别": len(items),
        "新增评论": len(new_items),
        "重复评论": duplicate_count,
        "当前总数": len(final_items),
    }
    update_product_profile(final_items, st.session_state["insights"], new_items)
    save_feedback(final_items)
    save_current_task_snapshot()
    add_audit("导入评论", f"新增 {len(new_items)} 条，当前共 {len(final_items)} 条")


def go_to_next_step(step: str) -> None:
    select_step(step)
    st.rerun()


def render_flow_stepper(current_step: str) -> str:
    cells = []
    for index, step in enumerate(STEPS, start=1):
        if step == current_step:
            state = "current"
        elif step_done(step):
            state = "done"
        elif can_access_step(step):
            state = "available"
        else:
            state = "locked"
        cells.append(
            f'<div class="ia-step-pill {state}">'
            f'<span class="ia-step-number">{index}</span>'
            f'<span>{escape(SHORT_STEP_TITLES[step])}</span>'
            f'</div>'
        )
    return f'<div class="ia-flow-stepper">{"".join(cells)}</div>'


def render_step_intro(step: str, caption: str) -> None:
    html = (
        render_flow_stepper(step)
        + '<div class="ia-step-intro">'
        + f'<span class="ia-step-kicker">当前步骤：{escape(STEP_TITLES[step])}</span>'
        + f"<p>{escape(caption)}</p>"
        + "</div>"
    )
    st.markdown(
        html,
        unsafe_allow_html=True,
    )


def metric_row(items) -> None:
    total = len(items)
    negative = sum(1 for item in items if item.sentiment == "negative")
    positive = sum(1 for item in items if item.sentiment == "positive")
    topics = len(set(item.topic for item in items))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("评论总数", total)
    c2.metric("差评", negative)
    c3.metric("好评", positive)
    c4.metric("问题类型", topics)


def render_insight_cluster_visualizations(insights: list[InsightCluster], items: list) -> None:
    """Use custom charts so labels, margins, and bubble sizing stay readable."""
    if not insights:
        return
    df = pd.DataFrame(
        {
            "主题": [c.topic for c in insights],
            "提到次数": [c.count for c in insights],
            "差评占比": [c.negative_ratio for c in insights],
            "可信度": [c.confidence for c in insights],
            "处理优先级": [
                {"high": "先处理", "medium": "要关注", "low": "先观察"}.get(c.severity, c.severity)
                for c in insights
            ],
        }
    )
    df = df.sort_values("提到次数", ascending=False).reset_index(drop=True)
    topic_order = list(df["主题"])
    chart_height = max(300, len(topic_order) * 36)
    axis_style = {
        "labelColor": "#756D66",
        "titleColor": "#6E5B4E",
        "labelFont": "Inter, Avenir Next, PingFang SC, sans-serif",
        "titleFont": "Inter, Avenir Next, PingFang SC, sans-serif",
        "labelFontSize": 12,
        "titleFontSize": 12,
    }

    topic_set = set(topic_order)
    agg = {t: {"好评": 0, "中性": 0, "差评": 0} for t in topic_order}
    for it in items:
        if it.topic not in topic_set:
            continue
        if it.sentiment == "negative":
            agg[it.topic]["差评"] += 1
        elif it.sentiment == "positive":
            agg[it.topic]["好评"] += 1
        else:
            agg[it.topic]["中性"] += 1
    stack_df = pd.DataFrame(
        [{"主题": t, **agg[t]} for t in topic_order],
    )
    stack_df["总数"] = stack_df[["差评", "中性", "好评"]].sum(axis=1)
    stack_df = stack_df.merge(df, on="主题", how="left")
    max_total = max(1, int(stack_df["总数"].max()))
    all_total = max(1, int(stack_df["总数"].sum()))
    stack_df["影响范围"] = stack_df["总数"] / all_total
    stack_df["风险分"] = stack_df["差评占比"] * 0.65 + (stack_df["总数"] / max_total) * 0.35
    stack_df["图表标注"] = stack_df.apply(
        lambda row: f'{int(row["总数"])}条',
        axis=1,
    )

    st.subheader("可视化一览")
    st.caption(
        "先用条状图看每个主题的情绪构成，再用气泡图判断哪些问题更值得优先处理。"
    )
    long_df = stack_df.melt(
        id_vars=["主题", "总数", "图表标注"],
        value_vars=["差评", "中性", "好评"],
        var_name="情感",
        value_name="条数",
    )
    long_df["主题"] = pd.Categorical(long_df["主题"], categories=topic_order, ordered=True)
    long_df["情感"] = pd.Categorical(long_df["情感"], categories=["差评", "中性", "好评"], ordered=True)
    long_df["情感顺序"] = long_df["情感"].map({"差评": 0, "中性": 1, "好评": 2})
    long_df = long_df.sort_values(["主题", "情感"])
    x_domain_max = max_total * 1.25
    st.markdown("**主题情绪结构**")
    sentiment_bar = (
        alt.Chart(long_df)
        .mark_bar(cornerRadius=7)
        .encode(
            x=alt.X(
                "条数:Q",
                stack="zero",
                title="评论条数",
                scale=alt.Scale(domain=[0, x_domain_max], nice=False),
                axis=alt.Axis(grid=False, tickMinStep=1, labelPadding=8, titlePadding=10, **axis_style),
            ),
            y=alt.Y(
                "主题:N",
                sort=topic_order,
                title=None,
                axis=alt.Axis(domain=False, ticks=False, labelPadding=18, labelLimit=170, **axis_style),
            ),
            color=alt.Color(
                "情感:N",
                title=None,
                sort=["差评", "中性", "好评"],
                scale=alt.Scale(
                    domain=["差评", "中性", "好评"],
                    range=["#9E6F5D", "#D6CCC2", "#8FA47E"],
                ),
                legend=alt.Legend(orient="top", direction="horizontal"),
            ),
            order=alt.Order("情感顺序:Q", sort="ascending"),
            tooltip=[
                alt.Tooltip("主题:N"),
                alt.Tooltip("情感:N"),
                alt.Tooltip("条数:Q"),
                alt.Tooltip("总数:Q", title="该主题评论数"),
            ],
        )
    )
    total_text = (
        alt.Chart(stack_df)
        .mark_text(
            align="left",
            baseline="middle",
            dx=10,
            color="#6E5B4E",
            fontSize=12,
            fontWeight=700,
        )
        .encode(
            x=alt.X("总数:Q"),
            y=alt.Y("主题:N", sort=topic_order),
            text=alt.Text("图表标注:N"),
        )
    )
    st.altair_chart(
        (sentiment_bar + total_text)
        .properties(height=max(340, len(topic_order) * 44), padding={"left": 36, "right": 88, "top": 10, "bottom": 28})
        .configure_view(stroke=None)
        .configure_legend(labelColor="#756D66", titleColor="#6E5B4E"),
        width="stretch",
    )

    st.markdown("**问题优先级地图**")
    st.caption(
        "横轴看覆盖范围，纵轴看差评压力。气泡越大，说明证据越稳定；右上区域通常最值得先处理。"
    )
    impact_cutoff = float(stack_df["影响范围"].median())
    pressure_cutoff = float(stack_df["差评占比"].median())
    x_max = max(0.18, float(stack_df["影响范围"].max()) + 0.04)
    y_max = min(1.0, max(0.72, float(stack_df["差评占比"].max()) + 0.10))
    label_offsets = [-18, 16, 0, -26, 24, -10, 12, -14, 20, -22]
    label_df = stack_df.sort_values(["差评占比", "影响范围"], ascending=[False, False]).reset_index(drop=True)
    label_df["标签纵移"] = [label_offsets[i % len(label_offsets)] for i in range(len(label_df))]
    label_df["标签横移"] = label_df["影响范围"].apply(lambda value: -16 if value > x_max * 0.76 else 14)
    right_label_df = label_df[label_df["标签横移"] < 0]
    left_label_df = label_df[label_df["标签横移"] >= 0]

    priority_rect_df = pd.DataFrame(
        {
            "x": [impact_cutoff],
            "x2": [x_max],
            "y": [pressure_cutoff],
            "y2": [y_max],
        }
    )
    bubble_base = alt.Chart(stack_df).encode(
        x=alt.X(
            "影响范围:Q",
            title="覆盖范围（占全部评论）",
            scale=alt.Scale(domain=[0, x_max], nice=False),
            axis=alt.Axis(format=".0%", grid=False, labelPadding=8, titlePadding=10, **axis_style),
        ),
        y=alt.Y(
            "差评占比:Q",
            title="差评压力",
            scale=alt.Scale(domain=[0, y_max], nice=False),
            axis=alt.Axis(format=".0%", grid=True, labelPadding=10, titlePadding=14, **axis_style),
        ),
    )
    bubbles = bubble_base.mark_circle(opacity=0.84, stroke="#FFFDF8", strokeWidth=2).encode(
        size=alt.Size(
            "可信度:Q",
            title="证据稳定度",
            scale=alt.Scale(range=[180, 2600]),
            legend=None,
        ),
        color=alt.Color(
            "处理优先级:N",
            title=None,
            scale=alt.Scale(
                domain=["先处理", "要关注", "先观察"],
                range=["#8F6D5D", "#C9B3A3", "#8FA47E"],
            ),
            legend=alt.Legend(
                orient="top",
                direction="horizontal",
                symbolType="circle",
                symbolSize=120,
                labelFontSize=12,
                labelFontWeight=700,
                labelColor="#6E5B4E",
            ),
        ),
        tooltip=[
            alt.Tooltip("主题:N"),
            alt.Tooltip("总数:Q", title="该主题评论数"),
            alt.Tooltip("影响范围:Q", format=".0%", title="覆盖范围"),
            alt.Tooltip("差评占比:Q", format=".0%"),
            alt.Tooltip("处理优先级:N"),
            alt.Tooltip("可信度:Q", format=".2f", title="证据稳定度"),
        ],
    )
    priority_rect = (
        alt.Chart(priority_rect_df)
        .mark_rect(color="#F5EBE0", opacity=0.76)
        .encode(x="x:Q", x2="x2:Q", y="y:Q", y2="y2:Q")
    )
    left_labels = alt.Chart(left_label_df).mark_text(
        align="left",
        baseline="middle",
        color="#2F2B27",
        fontSize=12,
        fontWeight=700,
    ).encode(
        x=alt.X("影响范围:Q"),
        y=alt.Y("差评占比:Q"),
        xOffset=alt.XOffset("标签横移:Q", scale=None),
        yOffset=alt.YOffset("标签纵移:Q", scale=None),
        text=alt.Text("主题:N"),
    )
    right_labels = alt.Chart(right_label_df).mark_text(
        align="right",
        baseline="middle",
        color="#2F2B27",
        fontSize=12,
        fontWeight=700,
    ).encode(
        x=alt.X("影响范围:Q"),
        y=alt.Y("差评占比:Q"),
        xOffset=alt.XOffset("标签横移:Q", scale=None),
        yOffset=alt.YOffset("标签纵移:Q", scale=None),
        text=alt.Text("主题:N"),
    )
    vertical_rule = alt.Chart(pd.DataFrame({"影响范围": [impact_cutoff]})).mark_rule(
        color="#CDBDAF",
        strokeDash=[6, 6],
        strokeWidth=1,
    ).encode(x="影响范围:Q")
    horizontal_rule = alt.Chart(pd.DataFrame({"差评占比": [pressure_cutoff]})).mark_rule(
        color="#CDBDAF",
        strokeDash=[6, 6],
        strokeWidth=1,
    ).encode(y="差评占比:Q")
    st.altair_chart(
        (priority_rect + vertical_rule + horizontal_rule + bubbles + left_labels + right_labels)
        .properties(height=430, padding={"left": 58, "right": 60, "top": 12, "bottom": 46})
        .configure_view(stroke=None)
        .configure_axis(gridColor="#E6DED6", gridOpacity=0.85, domain=False, tickColor="#CFC4B8")
        .configure_legend(labelColor="#6E5B4E", titleColor="#6E5B4E"),
        width="stretch",
    )

    risk_df = stack_df.copy()
    risk_df = risk_df.sort_values(["风险分", "总数"], ascending=False).head(3)
    st.markdown("**优先看这几个问题**")
    cols = st.columns(min(3, len(risk_df)), gap="medium")
    for col, row in zip(cols, risk_df.to_dict("records")):
        with col:
            st.markdown(
                f"""
                <div class="ia-card">
                    <div class="ia-card-kicker">{escape(str(row["处理优先级"]))}</div>
                    <h4>{escape(str(row["主题"]))}</h4>
                    <p>{int(row["总数"])} 条评论提到，差评占比 {float(row["差评占比"]):.0%}。</p>
                    <p class="ia-muted">可信度 {float(row["可信度"]):.2f}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_insight_table(rows: list[dict[str, str | int]]) -> None:
    severity_label = {
        "high": "先处理",
        "medium": "要关注",
        "low": "先观察",
    }
    html_rows = []
    for row in rows:
        severity = str(row["severity"])
        severity_class = severity if severity in {"high", "medium", "low"} else "low"
        evidence = str(row["evidence"])
        evidence_text = "有评论支撑" if evidence == "sufficient" else "评论较少"
        html_rows.append(
            "<tr>"
            f'<td class="ia-topic-cell">{escape(str(row["topic"]))}</td>'
            f'<td class="ia-number-cell">{escape(str(row["count"]))}</td>'
            f'<td class="ia-number-cell">{escape(str(row["negative_ratio"]))}</td>'
            f'<td><span class="ia-badge ia-badge-{severity_class}">{escape(severity_label.get(severity, severity))}</span></td>'
            f'<td class="ia-number-cell">{escape(str(row["confidence"]))}</td>'
            f'<td><span class="ia-badge ia-badge-evidence">{escape(evidence_text)}</span></td>'
            f'<td class="ia-summary-cell">{escape(str(row["summary"]))}</td>'
            "</tr>"
        )
    html = (
        '<div class="ia-table-wrap">'
        '<table class="ia-insight-table">'
        "<thead><tr>"
        "<th>大家提到的问题</th>"
        "<th>出现次数</th>"
        "<th>差评占比</th>"
        "<th>优先级</th>"
        "<th>可信度</th>"
        "<th>原始评论</th>"
        "<th>这说明什么</th>"
        "</tr></thead>"
        f'<tbody>{"".join(html_rows)}</tbody>'
        "</table>"
        "</div>"
    )
    st.markdown(
        html,
        unsafe_allow_html=True,
    )


def feedback_preview_rows(items) -> list[dict[str, str | int]]:
    sentiment_label = {
        "negative": "差评",
        "positive": "好评",
        "neutral": "中性",
    }
    rows = []
    for item in items[:30]:
        rows.append(
            {
                "评论内容": item.review_text,
                "评分": item.rating or "-",
                "平台": item.platform,
                "日期": item.date or "-",
                "系统判断": sentiment_label.get(item.sentiment, item.sentiment),
                "归类到的问题": item.topic,
            }
        )
    return rows


def render_evidence_cards(evidence) -> None:
    cards = []
    for idx, item in enumerate(evidence, start=1):
        meta = f"{item.platform} · {item.date or '日期未知'} · 相关度 {item.relevance_score}"
        cards.append(
            '<div class="ia-evidence-card">'
            f'<div class="ia-evidence-meta">评论 {idx} · {escape(meta)}</div>'
            f'<div class="ia-evidence-quote">{escape(item.quote)}</div>'
            f'<div class="ia-evidence-foot">评分 {escape(str(item.rating or "未知"))} · 系统判断 {escape(item.sentiment)} · 优先级 {escape(item.severity)}</div>'
            "</div>"
        )
    st.markdown(
        '<div class="ia-evidence-list">' + "".join(cards) + "</div>",
        unsafe_allow_html=True,
    )


def build_action_plan_items(insight, evidence) -> list[dict[str, str]]:
    if insight is None:
        return []
    evidence_count = len(evidence or [])
    topic = insight.topic
    priority = {"high": "高", "medium": "中", "low": "低"}.get(insight.severity, "中")
    return [
        {
            "优先级": priority,
            "任务": f"修改详情页中「{topic}」相关说明",
            "为什么做": f"该问题被提到 {insight.count} 次，差评占比 {insight.negative_ratio:.0%}。",
            "建议指标": "相关差评占比下降、问询量下降",
            "状态": "待处理",
        },
        {
            "优先级": priority,
            "任务": f"补充 3 条「{topic}」FAQ",
            "为什么做": "把买家反复问的问题提前写清楚，减少预期落差。",
            "建议指标": "客服重复问题减少",
            "状态": "待处理",
        },
        {
            "优先级": "中",
            "任务": "整理客服标准回复",
            "为什么做": f"当前已找到 {evidence_count} 条相关原始评论，可转成客服排查话术。",
            "建议指标": "首次回复解决率提升",
            "状态": "待处理",
        },
        {
            "优先级": "低",
            "任务": "一周后复盘新评论",
            "为什么做": "验证修改后是否真的减少同类抱怨。",
            "建议指标": "新评论中同类问题占比",
            "状态": "待复盘",
        },
    ]


def ensure_action_plan() -> list[dict[str, str]]:
    if not st.session_state.get("action_plan"):
        insight = get_selected_insight()
        evidence = st.session_state.get("current_evidence") or []
        st.session_state["action_plan"] = build_action_plan_items(insight, evidence)
    return st.session_state["action_plan"]


def save_current_report() -> str:
    items = st.session_state["items"]
    insight = get_selected_insight()
    evidence = st.session_state.get("current_evidence") or []
    report = build_markdown_report(
        st.session_state["project"],
        items,
        st.session_state["insights"],
        insight,
        evidence,
        st.session_state.get("recommendations", ""),
    )
    saved = {
        "报告名称": f"{st.session_state['project'].get('product_name', '商品')} 反馈分析",
        "生成时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "样本量": len(items),
        "当前问题": insight.topic if insight else "未选择",
        "content": report,
    }
    st.session_state.setdefault("saved_reports", [])
    st.session_state["saved_reports"].insert(0, saved)
    add_audit("生成报告", saved["报告名称"])
    save_current_task_snapshot()
    return report


def show_evidence_status(insight) -> None:
    if insight.evidence_status == "sufficient":
        st.success("这条发现有足够多的原始评论支撑，可以作为改商品或改页面的依据。")
    else:
        st.warning("相关评论还不够多，先不要急着下结论，建议再补充一些评论后确认。")


def project_setup_page() -> None:
    st.header("创建任务")
    render_step_intro("1 Project Setup", "先选择要分析的商品和平台。")

    with st.form("project_form"):
        col1, col2 = st.columns(2)
        with col1:
            product_name = st.text_input("商品名称", st.session_state["project"]["product_name"])
            platform_options = ["Amazon", "TikTok Shop", "Shopify Store", "Tmall Global", "淘宝/天猫", "京东", "抖音电商", "其他"]
            current_platform = st.session_state["project"].get("platform", "Amazon")
            platform = st.selectbox(
                "主要销售平台",
                platform_options,
                index=platform_options.index(current_platform) if current_platform in platform_options else 0,
            )
            category = st.text_input("商品类目", st.session_state["project"]["category"])
        with col2:
            goal_options = ["找出差评原因", "优化商品详情页", "补充常见问题", "改进客服回复", "发现新卖点"]
            current_goal = st.session_state["project"].get("goal", "")
            default_goals = [goal for goal in goal_options if goal in current_goal] or ["找出差评原因", "优化商品详情页"]
            goal = st.multiselect(
                "这次主要想解决什么",
                goal_options,
                default=default_goals,
            )
            brand_context = st.text_area(
                "商品定位或卖点补充（可选）",
                st.session_state["project"]["brand_context"],
                height=110,
            )
        submitted = st.form_submit_button("保存，继续导入评论")

    if submitted:
        if not product_name.strip() or not platform.strip() or not category.strip():
            st.error("请至少填写商品名称、销售平台和商品类目。")
        else:
            st.session_state["project"] = {
                "product_name": product_name.strip(),
                "platform": platform,
                "category": category.strip(),
                "goal": " + ".join(goal) if goal else "整理买家评论",
                "brand_context": brand_context.strip(),
            }
            st.session_state["active_task_id"] = task_id_from_project(st.session_state["project"])
            st.session_state["product_profile"] = load_product_profile(product_name.strip())
            save_current_task_snapshot()
            add_audit("创建任务", product_name.strip())
            go_to_next_step("2 Data Intake")

    st.subheader("没有自己的评论？先用示例体验")
    st.write("可以直接使用内置的便携榨汁杯评论，先走完整个分析流程。")
    if st.button("使用示例商品和评论", type="primary"):
        if not SAMPLE_CSV.exists():
            st.error(f"未找到样例文件：{SAMPLE_CSV}")
            return
        items = parse_csv_bytes(SAMPLE_CSV.read_bytes(), default_product=st.session_state["project"]["product_name"])
        set_items_and_generate_insights(items)
        go_to_next_step("3 Insight Clusters")


def data_intake_page() -> None:
    st.header("导入评论")
    render_step_intro("2 Data Intake", "粘贴评论或上传文件，系统会自动整理。")
    has_existing_items = bool(st.session_state.get("items"))
    default_mode_index = 1 if has_existing_items else 0
    import_mode = st.radio(
        "这批评论怎么处理",
        IMPORT_MODES,
        index=default_mode_index,
        horizontal=True,
        help="同一个商品继续分析时，建议选择追加或自动合并；系统会用评论原文去重。",
    )
    stats = st.session_state.get("last_import_stats", {})
    if stats:
        st.caption(
            f"上次导入：{stats.get('导入方式')} · 本次识别 {stats.get('本次识别', 0)} 条 · "
            f"新增 {stats.get('新增评论', 0)} 条 · 重复 {stats.get('重复评论', 0)} 条 · "
            f"当前共 {stats.get('当前总数', 0)} 条"
        )

    tabs = st.tabs(["直接粘贴", "上传文件", "使用示例", "查看已导入内容"])

    with tabs[0]:
        raw_text = st.text_area(
            "粘贴买家原话",
            placeholder="Review 1: 用了两周电池就不耐用了，清洗也有点麻烦。\nReview 2: It leaked in my backpack...\nReview 3: 外观好看，但打冰块不行。",
            height=220,
        )
        if st.button("整理评论，查看主要问题", type="primary", key="clean_pasted_feedback"):
            items = parse_raw_text(raw_text, default_product=st.session_state["project"]["product_name"])
            if not items:
                st.error("没有识别到有效评论。可以试试一行放一条评论，或多粘贴几条。")
            else:
                set_items_and_generate_insights(items, import_mode=import_mode)
                go_to_next_step("3 Insight Clusters")

    with tabs[1]:
        uploaded = st.file_uploader("上传评论文件（CSV / TXT / Excel）", type=["csv", "txt", "xlsx"])
        if uploaded is not None:
            data = uploaded.getvalue()
            if st.button("整理文件，查看主要问题", type="primary", key="clean_uploaded_feedback"):
                try:
                    if uploaded.name.lower().endswith(".csv"):
                        items = parse_csv_bytes(data, default_product=st.session_state["project"]["product_name"])
                    elif uploaded.name.lower().endswith(".xlsx"):
                        items = parse_excel_bytes(data, default_product=st.session_state["project"]["product_name"])
                    else:
                        items = parse_txt_bytes(data, default_product=st.session_state["project"]["product_name"])
                    set_items_and_generate_insights(items, import_mode=import_mode)
                    go_to_next_step("3 Insight Clusters")
                except Exception as exc:
                    st.error(f"解析失败：{exc}")

    with tabs[2]:
        st.write("示例数据：120 条便携榨汁杯买家评论")
        if st.button("使用这组示例评论"):
            if SAMPLE_CSV.exists():
                items = parse_csv_bytes(SAMPLE_CSV.read_bytes(), default_product=st.session_state["project"]["product_name"])
                set_items_and_generate_insights(items, import_mode=import_mode)
                go_to_next_step("3 Insight Clusters")
            else:
                st.error("样例文件不存在，请检查 sample_data 目录。")

    with tabs[3]:
        items = st.session_state["items"]
        if not items:
            st.info("还没有导入评论。")
        else:
            metric_row(items)
            st.subheader("整理后的评论预览")
            preview = feedback_preview_rows(items)
            st.dataframe(preview, width="stretch", hide_index=True)
            st.subheader("买家主要在提哪些问题")
            st.bar_chart(topic_distribution(items))
            if st.button("查看主要问题", type="primary"):
                st.session_state["insights"] = generate_insights(items)
                if st.session_state["insights"]:
                    st.session_state["selected_topic"] = st.session_state["insights"][0].topic
                go_to_next_step("3 Insight Clusters")


def insight_clusters_page() -> None:
    st.header("主要问题")
    render_step_intro("3 Insight Clusters", "把相似评论归成问题，先看哪些最值得处理。")
    items = st.session_state["items"]
    if not items:
        st.info("请先导入一些买家评论。")
        return
    if not st.session_state["insights"]:
        st.session_state["insights"] = generate_insights(items)

    metric_row(items)
    render_insight_cluster_visualizations(st.session_state["insights"], items)
    rows = []
    for insight in st.session_state["insights"]:
        rows.append(
            {
                "topic": insight.topic,
                "count": insight.count,
                "negative_ratio": f"{insight.negative_ratio:.0%}",
                "severity": insight.severity,
                "confidence": f"{insight.confidence:.2f}",
                "evidence": insight.evidence_status,
                "summary": insight.summary,
            }
        )
    topics = [insight.topic for insight in st.session_state["insights"]]
    table_col, action_col = st.columns([0.68, 0.32], gap="large")
    with table_col:
        st.subheader("系统整理出的主要问题")
        st.caption(
            "「可信度」以该主题的评论条数为主，并结合该主题内差评率的 Wilson 95% 置信区间宽度；"
            "用于排序参考（不是假设检验的 p 值）。"
        )
        render_insight_table(rows)
    with action_col:
        st.subheader("下一步")
        selected = st.selectbox("先看哪个问题的原始评论", topics)
        selected_insight = next(
            insight for insight in st.session_state["insights"] if insight.topic == selected
        )
        st.metric("提到次数", selected_insight.count)
        st.metric("差评占比", f"{selected_insight.negative_ratio:.0%}")
        st.write(selected_insight.summary)
        if st.button("查看相关原始评论", type="primary"):
            st.session_state["selected_topic"] = selected
            st.session_state["current_evidence"] = []
            st.session_state["recommendations"] = ""
            go_to_next_step("4 Evidence View")


def get_selected_insight():
    if not st.session_state["insights"]:
        return None
    selected_topic = st.session_state["selected_topic"] or st.session_state["insights"][0].topic
    for insight in st.session_state["insights"]:
        if insight.topic == selected_topic:
            return insight
    return st.session_state["insights"][0]


def evidence_view_page() -> None:
    st.header("原始评论")
    render_step_intro("4 Evidence View", "先看买家原话，再决定怎么改。")
    items = st.session_state["items"]
    if not items:
        st.info("请先导入一些买家评论。")
        return
    if not st.session_state["insights"]:
        st.session_state["insights"] = generate_insights(items)

    topics = [insight.topic for insight in st.session_state["insights"]]
    current_topic = st.session_state["selected_topic"] or topics[0]
    selected_topic = st.selectbox("切换查看其他问题", topics, index=topics.index(current_topic) if current_topic in topics else 0)
    st.session_state["selected_topic"] = selected_topic
    insight = get_selected_insight()
    if insight is None:
        st.info("暂时还没有整理出问题。")
        return

    st.subheader(insight.topic)
    show_evidence_status(insight)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("提到次数", insight.count)
    col2.metric("差评占比", f"{insight.negative_ratio:.0%}")
    col3.metric("处理优先级", {"high": "先处理", "medium": "要关注", "low": "先观察"}.get(insight.severity, insight.severity))
    col4.metric("可信度", f"{insight.confidence:.2f}")
    st.write(insight.summary)

    index = SimpleVectorIndex(items)
    query = f"{insight.topic} {insight.summary}"
    evidence = index.search(query, top_k=6, topic=insight.topic)
    st.session_state["current_evidence"] = evidence

    st.subheader("相关买家原话")
    if len(evidence) < 3:
        st.warning("相关评论还不够多，建议补充更多评论后再做决定。")
    render_evidence_cards(evidence)

    if st.button("根据这些评论生成修改建议", type="primary"):
        st.session_state["recommendations"] = generate_recommendations(insight, evidence)
        st.session_state["action_plan"] = build_action_plan_items(insight, evidence)
        add_audit("生成建议", insight.topic)
        save_current_task_snapshot()
        go_to_next_step("5 Recommendations")


def recommendations_page() -> None:
    st.header("修改建议")
    render_step_intro("5 Recommendations", "把买家原话转成详情页、FAQ 和客服话术建议。")
    items = st.session_state["items"]
    insight = get_selected_insight()
    if not items or insight is None:
        st.info("请先导入评论，并选择一个想分析的问题。")
        return
    evidence = st.session_state.get("current_evidence")
    if not evidence:
        index = SimpleVectorIndex(items)
        evidence = index.search(f"{insight.topic} {insight.summary}", top_k=6, topic=insight.topic)
        st.session_state["current_evidence"] = evidence

    if not st.session_state["recommendations"]:
        st.session_state["recommendations"] = generate_recommendations(insight, evidence)
        save_current_task_snapshot()

    st.subheader(f"当前问题：{insight.topic}")
    with st.expander("这些建议参考了哪些评论", expanded=True):
        st.text(recommendation_prompt_context(insight, evidence))

    st.markdown(st.session_state["recommendations"])

    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        if st.button("重新生成"):
            st.session_state["recommendations"] = generate_recommendations(insight, evidence)
            st.session_state["action_plan"] = build_action_plan_items(insight, evidence)
            add_audit("重新生成建议", insight.topic)
            save_current_task_snapshot()
            st.rerun()
    with col2:
        if st.button("查看其他问题"):
            st.session_state["recommendations"] = ""
            go_to_next_step("3 Insight Clusters")
    with col3:
        report = build_markdown_report(
            st.session_state["project"],
            items,
            st.session_state["insights"],
            insight,
            evidence,
            st.session_state["recommendations"],
        )
        st.download_button(
            "下载报告",
            data=report,
            file_name="insightagent_report.md",
            mime="text/markdown",
        )

    a1, a2 = st.columns(2)
    with a1:
        if st.button("生成行动清单", type="primary"):
            st.session_state["action_plan"] = build_action_plan_items(insight, evidence)
            add_audit("生成行动清单", insight.topic)
            save_current_task_snapshot()
            select_step("V2 Action Plan")
            st.rerun()
    with a2:
        if st.button("保存到报告中心"):
            save_current_report()
            select_step("V2 Reports")
            st.rerun()


def dashboard_page() -> None:
    st.header("任务工作台")
    items = st.session_state["items"]
    insights = st.session_state["insights"]
    project = st.session_state["project"]
    tasks = list_task_states()
    st.caption("选择一个已保存任务继续更新评论和商品画像，或新建一个分析任务。")

    if items and step_done("1 Project Setup") and current_task_id() not in {task["task_id"] for task in tasks}:
        save_current_task_snapshot()
        tasks = list_task_states()

    current_profile = st.session_state.get("product_profile", {})
    top_insight = insights[0] if insights else None
    c1, c2 = st.columns([0.55, 0.45], gap="large")
    with c1:
        st.subheader("当前任务")
        st.markdown(
            f"""
            <div class="ia-card">
                <div class="ia-card-title">{escape(project.get("product_name", "未命名商品"))}</div>
                <div class="ia-card-body">平台：{escape(project.get("platform", "未填写"))} · 类目：{escape(project.get("category", "未填写"))}<br>
                目标：{escape(project.get("goal", "整理买家评论"))}<br>
                商品定位：{escape(current_profile.get("positioning", "导入评论后自动生成商品画像"))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if items:
            metric_row(items)
        else:
            st.info("当前任务还没有评论。可以先导入评论，系统会自动生成洞察和商品画像。")
    with c2:
        st.subheader("建议先处理")
        if top_insight:
            st.markdown(
                f"""
                <div class="ia-card">
                    <div class="ia-card-title">{escape(top_insight.topic)}</div>
                    <div class="ia-card-body">提到 {top_insight.count} 次，差评占比 {top_insight.negative_ratio:.0%}。<br>{escape(top_insight.summary)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if st.button("查看原始评论", type="primary"):
                st.session_state["selected_topic"] = top_insight.topic
                select_step("4 Evidence View")
                st.rerun()
        else:
            st.markdown(
                """
                <div class="ia-card">
                    <div class="ia-card-title">等待评论数据</div>
                    <div class="ia-card-body">导入评论后，这里会显示最需要优先查看的问题。</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        action_cols = st.columns(3)
        with action_cols[0]:
            if st.button("继续导入", type="primary", width="stretch", disabled=not step_done("1 Project Setup")):
                select_step("2 Data Intake")
                st.rerun()
        with action_cols[1]:
            if st.button("商品画像", width="stretch"):
                select_step("V2 Knowledge Base")
                st.rerun()
        with action_cols[2]:
            if st.button("报告中心", width="stretch", disabled=not can_access_step("V2 Reports")):
                select_step("V2 Reports")
                st.rerun()

    st.subheader("已保存任务")
    if not tasks:
        st.info("还没有保存的任务。创建任务并导入评论后，它会出现在这里。")
        if st.button("创建第一个任务", type="primary"):
            start_blank_task()
            st.rerun()
        return

    for task in tasks[:10]:
        active = task["task_id"] == st.session_state.get("active_task_id")
        status = "当前正在查看" if active else "可继续分析"
        st.markdown(
            f"""
            <div class="ia-card">
                <div class="ia-card-title">{escape(task.get("product_name", "未命名商品"))} · {escape(status)}</div>
                <div class="ia-card-body">平台：{escape(task.get("platform", "未填写"))} · 类目：{escape(task.get("category", "未填写"))} · 评论 {task.get("sample_size", 0)} 条<br>
                主要问题：{escape(task.get("top_issue", "暂无"))}<br>
                商品定位：{escape(task.get("positioning", "暂无画像"))}<br>
                最近更新：{escape(task.get("updated_at", "未更新"))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        t1, t2, t3, t4 = st.columns([1, 1, 1, 0.8])
        with t1:
            if st.button("打开任务", key=f"open_task_{task['task_id']}", width="stretch"):
                if load_task_snapshot(task["task_id"]):
                    st.session_state["pending_delete_task_id"] = ""
                    select_step("V2 Dashboard")
                    st.rerun()
        with t2:
            if st.button("继续更新评论", key=f"import_task_{task['task_id']}", width="stretch"):
                if load_task_snapshot(task["task_id"]):
                    st.session_state["pending_delete_task_id"] = ""
                    select_step("2 Data Intake")
                    st.rerun()
        with t3:
            if st.button("查看画像", key=f"profile_task_{task['task_id']}", width="stretch"):
                if load_task_snapshot(task["task_id"]):
                    st.session_state["pending_delete_task_id"] = ""
                    select_step("V2 Knowledge Base")
                    st.rerun()
        with t4:
            if st.button("删除", key=f"delete_task_{task['task_id']}", width="stretch"):
                st.session_state["pending_delete_task_id"] = task["task_id"]
                st.rerun()
        if st.session_state.get("pending_delete_task_id") == task["task_id"]:
            st.warning(f"确认删除「{task.get('product_name', '未命名商品')}」这个任务吗？删除后不会再出现在已保存任务里。")
            confirm_col, cancel_col, _ = st.columns([1, 1, 2])
            with confirm_col:
                if st.button("确认删除", key=f"confirm_delete_{task['task_id']}", width="stretch"):
                    was_active = task["task_id"] == st.session_state.get("active_task_id")
                    if delete_task_state(task["task_id"]):
                        st.session_state["pending_delete_task_id"] = ""
                        if was_active:
                            start_blank_task()
                        st.rerun()
            with cancel_col:
                if st.button("取消", key=f"cancel_delete_{task['task_id']}", width="stretch"):
                    st.session_state["pending_delete_task_id"] = ""
                    st.rerun()


def action_plan_page() -> None:
    st.header("行动清单")
    st.caption("把洞察和建议拆成可以执行的小任务，方便后续复盘。")
    items = ensure_action_plan()
    if not items:
        st.info("请先选择一个问题并生成建议。")
        return
    st.dataframe(items, width="stretch", hide_index=True)
    st.subheader("任务说明")
    for item in items:
        st.markdown(
            f"""
            <div class="ia-card">
                <div class="ia-card-title">{escape(item["任务"])}</div>
                <div class="ia-card-body">优先级：{escape(item["优先级"])} · 状态：{escape(item["状态"])}<br>
                为什么做：{escape(item["为什么做"])}<br>
                建议观察：{escape(item["建议指标"])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    if st.button("记录已查看"):
        add_audit("查看行动清单", f"{len(items)} 个任务")
        st.success("已记录。")


def reports_page() -> None:
    st.header("报告中心")
    st.caption("保存当前分析结果，方便之后对外汇报或继续修改。")
    if not st.session_state["items"]:
        st.info("还没有可生成报告的数据。")
        return
    if st.button("保存当前报告", type="primary"):
        save_current_report()
        st.success("已保存到报告中心。")

    reports = st.session_state.get("saved_reports", [])
    if not reports:
        st.info("还没有保存的报告。")
        return
    table = [{k: v for k, v in report.items() if k != "content"} for report in reports]
    st.dataframe(table, width="stretch", hide_index=True)
    selected = st.selectbox("选择一份报告下载", [report["报告名称"] + " · " + report["生成时间"] for report in reports])
    idx = [report["报告名称"] + " · " + report["生成时间"] for report in reports].index(selected)
    st.download_button(
        "下载这份 Markdown 报告",
        data=reports[idx]["content"],
        file_name="insightagent_v2_report.md",
        mime="text/markdown",
    )


def knowledge_base_page() -> None:
    st.header("商品画像")
    st.caption("持续沉淀同一商品的定位、卖点、风险表达和反馈变化。")
    items = st.session_state.get("items", [])
    if not items:
        st.info("还没有评论数据。先导入评论后，系统会自动生成商品画像。")
        if st.button("去导入评论", type="primary"):
            select_step("2 Data Intake")
            st.rerun()
        return

    if not st.session_state.get("insights"):
        st.session_state["insights"] = generate_insights(items)
    profile = st.session_state.get("product_profile") or load_product_profile(st.session_state["project"].get("product_name", ""))
    if not profile or profile.get("sample_size") != len(items):
        update_product_profile(items, st.session_state["insights"], [])
        profile = st.session_state["product_profile"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("当前评论", profile.get("sample_size", len(items)))
    c2.metric("本次新增", profile.get("new_sample_size", 0))
    c3.metric("主要问题", len(profile.get("pain_points", [])))
    c4.metric("风险提醒", len(profile.get("risk_claims", [])))

    st.subheader("当前定位")
    st.markdown(
        f"""
        <div class="ia-card">
            <div class="ia-card-title">{escape(profile.get("product_name", "未命名商品"))}</div>
            <div class="ia-card-body">{escape(profile.get("positioning", "暂无画像"))}<br>
            平台：{escape(profile.get("platform", "未填写"))} · 类目：{escape(profile.get("category", "未填写"))}<br>
            更新时间：{escape(profile.get("last_updated", "-"))}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("可以强调的卖点")
        for strength in profile.get("strengths", [])[:4]:
            evidence = " / ".join(strength.get("证据", [])) or "Evidence insufficient"
            st.markdown(
                f"""
                <div class="ia-card">
                    <div class="ia-card-title">{escape(strength.get("卖点", ""))}</div>
                    <div class="ia-card-body">{escape(strength.get("说明", ""))}<br>
                    证据：{escape(evidence)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
    with right:
        st.subheader("需要谨慎表达")
        for claim in profile.get("risk_claims", [])[:5]:
            st.markdown(
                f'<div class="ia-card"><div class="ia-card-body">{escape(claim)}</div></div>',
                unsafe_allow_html=True,
            )

    st.subheader("新增变化")
    for note in profile.get("change_notes", [])[:5]:
        evidence = " / ".join(note.get("证据", []))
        body = escape(note.get("结论", ""))
        if evidence:
            body += f"<br>证据：{escape(evidence)}"
        st.markdown(
            f"""
            <div class="ia-card">
                <div class="ia-card-title">{escape(note.get("类型", "变化"))}</div>
                <div class="ia-card-body">{body}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.subheader("评论地图")
    st.caption(
        "相似评论会靠得更近；系统会先把中英文评论归一到同一组业务主题，再判断哪些反馈正在聚集。"
        "坐标轴没有好坏含义，重点看分组名称、点的聚集程度和新增评论落在哪些组里。"
    )
    map_df, map_summaries = build_feedback_map(items, set(st.session_state.get("latest_new_item_ids", [])))
    if map_df.empty:
        st.info("评论数量还不够，暂时无法生成评论地图。")
    else:
        st.markdown(
            """
            <div class="ia-card">
                <div class="ia-card-title">怎么看这张图</div>
                <div class="ia-card-body">
                每个点是一条评论。点越靠近，说明它们在讲相似的问题；颜色代表系统识别出的反馈分组；
                形状区分已有评论和新增评论。坐标轴只是为了把评论铺开，不代表好坏或严重程度。
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        map_view = st.radio(
            "地图显示方式",
            ["图表", "明细表"],
            index=["图表", "明细表"].index(st.session_state.get("map_view", "图表")),
            horizontal=True,
            key="map_view",
            help="想回到可视化时，选择「图表」即可。",
        )

        chart = (
            alt.Chart(map_df)
            .mark_circle(size=95, opacity=0.82, stroke="#FFFDF8", strokeWidth=1.5)
            .encode(
                x=alt.X("x:Q", title="问题相近方向 1", axis=alt.Axis(grid=False, labels=False, ticks=False)),
                y=alt.Y("y:Q", title="问题相近方向 2", axis=alt.Axis(grid=False, labels=False, ticks=False)),
                color=alt.Color(
                    "区域:N",
                    title="反馈分组",
                    scale=alt.Scale(range=["#9E6F5D", "#D5BDAF", "#8FA47E", "#D6CCC2", "#B7A596", "#6E5B4E"]),
                ),
                shape=alt.Shape("是否新增:N", title="批次"),
                tooltip=["区域:N", "主题:N", "情感:N", "是否新增:N", "评分:N", "评论:N"],
            )
            .properties(height=390, padding={"left": 24, "right": 24, "top": 18, "bottom": 28})
            .configure_view(stroke=None)
            .configure_legend(labelColor="#756D66", titleColor="#6E5B4E")
        )
        if map_view == "明细表":
            st.dataframe(
                map_df[["区域", "主题", "情感", "是否新增", "评分", "评论"]],
                width="stretch",
                hide_index=True,
            )
        else:
            st.altair_chart(chart, width="stretch")
        summary_cols = st.columns(2, gap="medium")
        for index, summary in enumerate(map_summaries[:4]):
            with summary_cols[index % 2]:
                evidence = " / ".join(summary.get("代表评论", [])) or "Evidence insufficient"
                st.markdown(
                    f"""
                    <div class="ia-card">
                        <div class="ia-card-title">{escape(summary.get("区域", ""))}</div>
                        <div class="ia-card-body">评论数：{summary.get("评论数", 0)} · 差评占比：{summary.get("差评占比", 0):.0%}<br>
                        代表评论：{escape(evidence)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    with st.expander("经营规则", expanded=False):
        st.caption("这些内容会作为人工补充，帮助后续建议更贴近店铺实际情况。")
        kb = st.session_state["knowledge_base"]
        with st.form("knowledge_base_form"):
            brand_voice = st.text_area("品牌语气", kb.get("brand_voice", ""), height=90)
            product_rules = st.text_area("商品使用边界", kb.get("product_rules", ""), height=90)
            service_policy = st.text_area("售后处理规则", kb.get("service_policy", ""), height=90)
            platform_notes = st.text_area("平台注意事项", kb.get("platform_notes", ""), height=90)
            if st.form_submit_button("保存经营规则", type="primary"):
                st.session_state["knowledge_base"] = {
                    "brand_voice": brand_voice.strip(),
                    "product_rules": product_rules.strip(),
                    "service_policy": service_policy.strip(),
                    "platform_notes": platform_notes.strip(),
                }
                update_product_profile(items, st.session_state["insights"], [])
                add_audit("更新商品画像", "经营规则")
                save_current_task_snapshot()
                st.success("已保存到商品画像。")
                st.rerun()

    history = load_profile_history(st.session_state["project"].get("product_name", ""))
    if history:
        with st.expander("画像更新记录", expanded=False):
            st.dataframe(
                [
                    {
                        "更新时间": item.get("last_updated"),
                        "评论总数": item.get("sample_size"),
                        "本次新增": item.get("new_sample_size"),
                        "定位摘要": item.get("positioning"),
                    }
                    for item in history[:8]
                ],
                width="stretch",
                hide_index=True,
            )


def settings_page() -> None:
    st.header("设置与审计")
    st.caption("管理角色、导入来源和操作记录，方便多人协作和复盘。")
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.subheader("角色模式")
        role = st.selectbox("当前角色", ["店主/运营", "客服", "只读评审", "管理员"], index=["店主/运营", "客服", "只读评审", "管理员"].index(st.session_state["user_role"]))
        if role != st.session_state["user_role"]:
            st.session_state["user_role"] = role
            add_audit("切换角色", role)
            st.rerun()
        permission_map = {
            "店主/运营": "可创建任务、导入评论、生成建议和报告。",
            "客服": "可查看问题和原始评论，重点使用客服话术。",
            "只读评审": "只能查看演示链路和报告，不修改数据。",
            "管理员": "可查看所有设置、商品画像和审计记录。",
        }
        st.info(permission_map[role])

    with c2:
        st.subheader("平台导入入口")
        connector = st.selectbox("选择数据来源", list(st.session_state["connector_status"].keys()))
        st.write(f"当前状态：{st.session_state['connector_status'][connector]}")
        if st.button("生成导入说明"):
            add_audit("查看导入说明", connector)
            st.success("建议先导出评论 CSV/TXT，再从“导入评论”页面上传。")

    st.subheader("操作记录")
    logs = st.session_state.get("audit_log", [])
    if logs:
        st.dataframe(logs, width="stretch", hide_index=True)
    else:
        st.info("还没有操作记录。")


def sidebar_status(page: str, current_step: str) -> str:
    if page == current_step:
        return "正在看"
    if page in STEPS:
        if step_done(page):
            return "已完成"
        if can_access_step(page):
            return "下一步"
        return "待完成"
    if step_done(page):
        return "已准备"
    if can_access_step(page):
        return "可查看"
    return "待生成"


def sidebar_label(page: str, status: str) -> str:
    title = NAV_TITLES.get(page, V2_TITLES.get(page, STEP_TITLES.get(page, page)))
    if page in STEPS or status in {"待生成", "待完成"}:
        return f"{status} · {title}"
    return title


def render_current_sidebar_item(page: str, status: str) -> None:
    title = NAV_TITLES.get(page, V2_TITLES.get(page, STEP_TITLES.get(page, page)))
    st.sidebar.markdown(
        f"""
        <div class="ia-sidebar-current">
            <span class="ia-sidebar-status">{escape(status)}</span>
            <span class="ia-sidebar-label">{escape(title)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_item(page: str, current_step: str) -> None:
    status = sidebar_status(page, current_step)
    if page == current_step:
        render_current_sidebar_item(page, status)
        return
    if st.sidebar.button(
        sidebar_label(page, status),
        key=f"nav_{page}",
        disabled=not can_access_step(page),
        width="stretch",
    ):
        select_step(page)
        st.rerun()


def render_top_actions() -> None:
    label_col, mode_col, density_col, text_col = st.columns([0.18, 0.18, 0.18, 0.18], gap="small")


def sidebar() -> str:
    ensure_current_step()
    st.sidebar.title("知 潮 AI")
    st.sidebar.caption("属于你的电商运营小助手～")
    if os.getenv("OPENAI_API_KEY") or os.getenv("GEMINI_API_KEY"):
        st.sidebar.caption("AI 接口已连接")
    else:
        st.sidebar.caption("当前为本地演示模式")
    completed_steps = sum(1 for step in STEPS if step_done(step))
    st.sidebar.progress(completed_steps / len(STEPS))
    st.sidebar.caption(f"已完成 {completed_steps}/{len(STEPS)} 步")
    current_step = st.session_state["current_step"]

    st.sidebar.subheader("工作台")
    st.sidebar.markdown('<div class="ia-sidebar-note">按序列分析，可随时回看已生成的内容。</div>', unsafe_allow_html=True)
    render_sidebar_item("V2 Dashboard", current_step)

    st.sidebar.subheader("分析流程")
    for step in STEPS:
        render_sidebar_item(step, current_step)

    st.sidebar.subheader("输出管理")
    for page in ["V2 Action Plan", "V2 Reports", "V2 Knowledge Base", "V2 Settings"]:
        render_sidebar_item(page, current_step)

    if st.sidebar.button("重新开始", width="stretch"):
        start_blank_task()
        st.rerun()
    return st.session_state["current_step"]


def main() -> None:
    init_state()
    apply_clean_product_theme()
    apply_view_preferences()
    if not st.session_state["items"]:
        st.session_state["items"] = load_feedback()
    if not st.session_state.get("product_profile"):
        st.session_state["product_profile"] = load_product_profile(
            st.session_state["project"].get("product_name", "")
        )
    if st.session_state.get("items") and step_done("1 Project Setup"):
        saved_task_ids = {task["task_id"] for task in list_task_states()}
        if current_task_id() not in saved_task_ids:
            save_current_task_snapshot()
    page = sidebar()
    render_top_actions()
    if page.startswith("1"):
        project_setup_page()
    elif page.startswith("2"):
        data_intake_page()
    elif page.startswith("3"):
        insight_clusters_page()
    elif page.startswith("4"):
        evidence_view_page()
    elif page.startswith("5"):
        recommendations_page()
    elif page == "V2 Dashboard":
        dashboard_page()
    elif page == "V2 Action Plan":
        action_plan_page()
    elif page == "V2 Reports":
        reports_page()
    elif page == "V2 Knowledge Base":
        knowledge_base_page()
    elif page == "V2 Settings":
        settings_page()
    else:
        dashboard_page()


if __name__ == "__main__":
    main()
