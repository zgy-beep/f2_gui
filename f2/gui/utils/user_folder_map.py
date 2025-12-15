from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional

# 映射持久化文件，放在 GUI 目录下，避免影响核心
MAP_FILE = Path(__file__).parent.parent / "download_history.json"


def _load_json(path: Path) -> Dict:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f) or {}
    except Exception:
        return {}


def _save_json(path: Path, data: Dict) -> None:
    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        # GUI 层工具，失败时忽略持久化，不影响核心下载
        pass


def load_mapping() -> Dict[str, str]:
    """
    加载稳定ID到当前昵称的映射。
    返回结构: {"douyin": {sec_user_id: nickname}, "tiktok": {...}, ...}
    """
    data = _load_json(MAP_FILE)
    return data.get("user_folder_map", {})


def save_mapping(mapping: Dict[str, Dict[str, str]]) -> None:
    data = _load_json(MAP_FILE)
    data["user_folder_map"] = mapping
    _save_json(MAP_FILE, data)


def update_nickname(platform: str, stable_id: str, nickname: str) -> None:
    mapping = load_mapping()
    platform_map = mapping.get(platform) or {}
    # 姓名变更时直接覆盖为最新昵称
    platform_map[stable_id] = nickname
    mapping[platform] = platform_map
    save_mapping(mapping)


def get_display_nickname(
    platform: str, stable_id: str, fallback: Optional[str] = None
) -> str:
    mapping = load_mapping()
    platform_map = mapping.get(platform) or {}
    return platform_map.get(stable_id) or (fallback or stable_id)
