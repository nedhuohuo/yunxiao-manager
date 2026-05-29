"""推送规则：按名称过滤工作项缓存（同维度 OR、跨维度 AND）。"""

from __future__ import annotations

from typing import Any

from ..models import WorkitemCache

_FILTER_KEYS = {
    "assignees": WorkitemCache.assignee_name,
    "statuses": WorkitemCache.status_name,
    "sprints": WorkitemCache.sprint_name,
    "priorities": WorkitemCache.priority_name,
}


def normalize_name_filters(filters: dict[str, Any] | None) -> dict[str, list[str]]:
    empty = {"assignees": [], "statuses": [], "sprints": [], "priorities": []}
    if not filters or not isinstance(filters, dict):
        return empty
    out = {}
    for key in empty:
        raw = filters.get(key) or []
        if isinstance(raw, str):
            raw = [raw]
        out[key] = [str(x).strip() for x in raw if str(x).strip()]
    return out


def apply_name_filters(stmt, filters: dict[str, Any] | None):
    """在 SQLAlchemy Select 上追加名称过滤条件。"""
    nf = normalize_name_filters(filters)
    for key, col in _FILTER_KEYS.items():
        values = nf[key]
        if values:
            stmt = stmt.where(col.in_(values))
    return stmt
