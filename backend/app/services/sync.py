"""工作项缓存同步：首次全量、之后按更新时间游标增量。

云效 oapi search 不支持按更新时间做服务端过滤，但支持 orderBy=gmtModified desc。
增量策略：按更新时间倒序翻页，遇到 gmt_modified < 水位线 即停止。
删除/归档项增量拉不到，靠每日全量同步 prune 已不存在的缓存行。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clients.yunxiao import YunxiaoClient
from ..config import get_settings
from ..models import PushRule, SyncState, WorkitemCache

logger = logging.getLogger("sync")

_DUE_NAME_KEYS = ("计划完成", "截止", "期望完成", "到期", "deadline", "due")
_DT_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")
# 距上次全量超过该秒数则下次同步强制全量（兜底对账）
_FULL_INTERVAL_SEC = 24 * 3600


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _to_ms(v: Any) -> int | None:
    try:
        n = int(v)
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def _parse_due_ms(value: str, tz: ZoneInfo) -> int | None:
    value = (value or "").strip()
    if not value:
        return None
    if value.isdigit():
        return int(value)
    for fmt in _DT_FORMATS:
        try:
            dt = datetime.strptime(value, fmt).replace(tzinfo=tz)
            return int(dt.timestamp() * 1000)
        except ValueError:
            continue
    return None


def _due_ms_from_item(item: dict[str, Any], tz: ZoneInfo) -> int | None:
    for f in item.get("customFieldValues") or []:
        name = f.get("fieldName") or ""
        if any(k in name for k in _DUE_NAME_KEYS) or f.get("fieldId") == "80":
            vals = f.get("values") or []
            if vals:
                raw = vals[0].get("identifier") or vals[0].get("displayValue") or ""
                ms = _parse_due_ms(raw, tz)
                if ms:
                    return ms
    return None


def _obj_field(item: dict[str, Any], key: str, sub: str) -> str:
    v = item.get(key)
    if isinstance(v, dict):
        return str(v.get(sub) or "")
    return str(v or "")


def _priority_name_from_item(item: dict[str, Any]) -> str:
    for f in item.get("customFieldValues") or []:
        if f.get("fieldName") == "优先级" or f.get("fieldId") == "priority":
            vals = f.get("values") or []
            if vals:
                return str(vals[0].get("displayValue") or vals[0].get("identifier") or "")
    return ""


def _to_cache(item: dict[str, Any], space_id: str, category: str, tz: ZoneInfo) -> dict[str, Any]:
    return {
        "id": str(item.get("id") or ""),
        "space_id": space_id,
        "category": item.get("categoryId") or category,
        "serial_number": item.get("serialNumber") or "",
        "subject": item.get("subject") or "",
        "status_name": _obj_field(item, "status", "name"),
        "status_stage": str(item.get("statusStageId") or ""),
        "assignee_id": _obj_field(item, "assignedTo", "id"),
        "assignee_name": _obj_field(item, "assignedTo", "name"),
        "parent_id": str(item.get("parentId") or ""),
        "id_path": item.get("idPath") or "",
        "sprint_id": _obj_field(item, "sprint", "id"),
        "sprint_name": _obj_field(item, "sprint", "name"),
        "priority_name": _priority_name_from_item(item),
        "due_at": _due_ms_from_item(item, tz),
        "update_status_at": _to_ms(item.get("updateStatusAt")),
        "gmt_modified": _to_ms(item.get("gmtModified")),
        "gmt_create": _to_ms(item.get("gmtCreate")),
        "raw": item,
        "synced_at": _now(),
    }


def _upsert(db: Session, fields: dict[str, Any]) -> None:
    if not fields["id"]:
        return
    row = db.get(WorkitemCache, fields["id"])
    if row is None:
        db.add(WorkitemCache(**fields))
    else:
        for k, v in fields.items():
            setattr(row, k, v)


def _get_state(db: Session, space_id: str, category: str) -> SyncState:
    state = db.scalar(
        select(SyncState).where(
            SyncState.space_id == space_id, SyncState.category == category
        )
    )
    if state is None:
        state = SyncState(space_id=space_id, category=category, last_modified_ms=0)
        db.add(state)
        db.flush()
    return state


async def full_sync(yx: YunxiaoClient, db: Session, space_id: str, category: str) -> dict[str, Any]:
    tz = ZoneInfo(get_settings().tz)
    seen: set[str] = set()
    max_ms = 0
    items = await yx.search_workitems(
        space_identifier=space_id,
        category=category,
        order_by="gmtModified",
        sort="desc",
    )
    for item in items:
        fields = _to_cache(item, space_id, category, tz)
        if not fields["id"]:
            continue
        seen.add(fields["id"])
        max_ms = max(max_ms, fields["gmt_modified"] or 0)
        _upsert(db, fields)

    # prune：删除本次全量未出现的旧缓存行（已删除/归档）
    existing = db.scalars(
        select(WorkitemCache.id).where(
            WorkitemCache.space_id == space_id, WorkitemCache.category == category
        )
    ).all()
    pruned = 0
    for wid in existing:
        if wid not in seen:
            obj = db.get(WorkitemCache, wid)
            if obj is not None:
                db.delete(obj)
                pruned += 1

    state = _get_state(db, space_id, category)
    if max_ms:
        state.last_modified_ms = max_ms
    state.last_full_at = _now()
    state.last_incremental_at = _now()
    state.item_count = len(seen)
    db.commit()
    return {"mode": "full", "space": space_id, "category": category,
            "fetched": len(seen), "pruned": pruned}


async def incremental_sync(
    yx: YunxiaoClient, db: Session, space_id: str, category: str
) -> dict[str, Any]:
    state = _get_state(db, space_id, category)
    watermark = state.last_modified_ms or 0
    if watermark <= 0:
        return await full_sync(yx, db, space_id, category)

    updated = 0
    max_ms = watermark
    stop = False
    async for page in yx.iter_pages(
        space_identifier=space_id,
        category=category,
        order_by="gmtModified",
        sort="desc",
    ):
        for item in page:
            gm = _to_ms(item.get("gmtModified")) or 0
            if gm < watermark:
                stop = True
                break
            fields = _to_cache(item, space_id, category, ZoneInfo(get_settings().tz))
            if not fields["id"]:
                continue
            max_ms = max(max_ms, gm)
            _upsert(db, fields)
            updated += 1
        if stop:
            break

    state.last_modified_ms = max_ms
    state.last_incremental_at = _now()
    state.item_count = (
        db.scalar(
            select(func.count())
            .select_from(WorkitemCache)
            .where(
                WorkitemCache.space_id == space_id,
                WorkitemCache.category == category,
            )
        )
        or 0
    )
    db.commit()
    return {"mode": "incremental", "space": space_id, "category": category, "updated": updated}


async def sync_space(
    yx: YunxiaoClient,
    db: Session,
    space_id: str,
    categories: list[str],
    *,
    force_full: bool = False,
) -> list[dict[str, Any]]:
    results = []
    for cat in categories:
        state = _get_state(db, space_id, cat)
        need_full = force_full or state.last_modified_ms <= 0 or state.last_full_at is None
        if not need_full and state.last_full_at is not None:
            ref = state.last_full_at
            if ref.tzinfo is None:
                ref = ref.replace(tzinfo=timezone.utc)
            if (_now() - ref).total_seconds() > _FULL_INTERVAL_SEC:
                need_full = True
        try:
            if need_full:
                results.append(await full_sync(yx, db, space_id, cat))
            else:
                results.append(await incremental_sync(yx, db, space_id, cat))
        except Exception as e:  # noqa: BLE001
            logger.exception("sync %s/%s failed", space_id, cat)
            results.append({"space": space_id, "category": cat, "error": str(e)})
    return results


def targets(db: Session) -> dict[str, set[str]]:
    """从启用的推送规则推出需要同步的 {space_id: {categories}}。"""
    out: dict[str, set[str]] = {}
    for rule in db.scalars(select(PushRule).where(PushRule.enabled.is_(True))).all():
        space = rule.space_identifier
        if not space:
            continue
        cats = out.setdefault(space, set())
        if rule.track_task:
            cats.add("Task")
        if rule.track_bug:
            cats.add("Bug")
        if not rule.track_task and not rule.track_bug:
            cats.add("Task")
    return out
