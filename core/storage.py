from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .models import FeedbackItem


STORAGE_DIR = Path(__file__).resolve().parents[1] / "storage"
LATEST_FEEDBACK_PATH = STORAGE_DIR / "latest_feedback.json"
PROFILE_DIR = STORAGE_DIR / "product_profiles"
PROFILE_HISTORY_DIR = STORAGE_DIR / "profile_history"
TASKS_DIR = STORAGE_DIR / "tasks"


def profile_slug(product_name: str) -> str:
    slug = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff]+", "-", product_name.strip().lower()).strip("-")
    return slug or "default-product"


def task_id_from_project(project: dict) -> str:
    product_name = project.get("product_name") or "default-product"
    platform = project.get("platform") or "platform"
    category = project.get("category") or "category"
    return profile_slug(f"{product_name}-{platform}-{category}")


def save_feedback(items: list[FeedbackItem]) -> None:
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_FEEDBACK_PATH.write_text(
        json.dumps([item.to_dict() for item in items], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_feedback() -> list[FeedbackItem]:
    if not LATEST_FEEDBACK_PATH.exists():
        return []
    data = json.loads(LATEST_FEEDBACK_PATH.read_text(encoding="utf-8"))
    return [FeedbackItem(**row) for row in data]


def save_product_profile(product_name: str, profile: dict) -> None:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    path = PROFILE_DIR / f"{profile_slug(product_name)}.json"
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")


def load_product_profile(product_name: str) -> dict:
    path = PROFILE_DIR / f"{profile_slug(product_name)}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def append_profile_history(product_name: str, profile: dict) -> None:
    PROFILE_HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    path = PROFILE_HISTORY_DIR / f"{profile_slug(product_name)}_updates.json"
    history = []
    if path.exists():
        history = json.loads(path.read_text(encoding="utf-8"))
    history.insert(
        0,
        {
            "last_updated": profile.get("last_updated"),
            "sample_size": profile.get("sample_size"),
            "new_sample_size": profile.get("new_sample_size"),
            "positioning": profile.get("positioning"),
            "change_notes": profile.get("change_notes", []),
        },
    )
    path.write_text(json.dumps(history[:20], ensure_ascii=False, indent=2), encoding="utf-8")


def load_profile_history(product_name: str) -> list[dict]:
    path = PROFILE_HISTORY_DIR / f"{profile_slug(product_name)}_updates.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_task_state(task_id: str, state: dict) -> None:
    TASKS_DIR.mkdir(parents=True, exist_ok=True)
    path = TASKS_DIR / f"{task_id}.json"
    existing = {}
    if path.exists():
        existing = json.loads(path.read_text(encoding="utf-8"))
    created_at = existing.get("created_at") or state.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    payload = {
        **existing,
        **state,
        "task_id": task_id,
        "created_at": created_at,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_task_state(task_id: str) -> dict:
    path = TASKS_DIR / f"{task_id}.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def delete_task_state(task_id: str) -> bool:
    path = TASKS_DIR / f"{task_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def list_task_states() -> list[dict]:
    if not TASKS_DIR.exists():
        return []
    tasks = []
    for path in TASKS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        project = data.get("project", {})
        profile = data.get("product_profile", {})
        tasks.append(
            {
                "task_id": data.get("task_id") or path.stem,
                "product_name": project.get("product_name", "未命名商品"),
                "platform": project.get("platform", "未填写"),
                "category": project.get("category", "未填写"),
                "goal": project.get("goal", "整理买家评论"),
                "sample_size": data.get("sample_size", len(data.get("items", []))),
                "top_issue": data.get("top_issue", "暂无"),
                "positioning": profile.get("positioning", "暂无画像"),
                "updated_at": data.get("updated_at", ""),
                "created_at": data.get("created_at", ""),
            }
        )
    return sorted(tasks, key=lambda item: item.get("updated_at", ""), reverse=True)
