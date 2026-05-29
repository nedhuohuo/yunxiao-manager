"""任务/缺陷查看：基于本地缓存的列表查询（筛选 + 排序 + 分页）。"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import asc, desc, distinct, func, or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import SyncState, WorkitemCache

router = APIRouter(prefix="/api/workitems", tags=["workitems"])

# 非完成的「终态」状态名：算作「已结束但非完成」，不计入未完成
_CLOSED_NON_DONE = ("已取消", "暂不修复", "无效缺陷", "重复缺陷")
_DONE_STAGE = "4"

_SORT_COLUMNS = {
    "gmt_modified": WorkitemCache.gmt_modified,
    "gmt_create": WorkitemCache.gmt_create,
    "due_at": WorkitemCache.due_at,
    "serial_number": WorkitemCache.serial_number,
    "status_stage": WorkitemCache.status_stage,
    "subject": WorkitemCache.subject,
}


def _today_range_ms(tz_name: str) -> tuple[int, int]:
    tz = ZoneInfo(tz_name)
    start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000), int((start + timedelta(days=1)).timestamp() * 1000)


def _deadline_ms(tz_name: str, expire_days: int) -> int:
    tz = ZoneInfo(tz_name)
    start = datetime.now(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    return int((start + timedelta(days=expire_days + 1)).timestamp() * 1000)


@router.get("/options")
def options(
    space_id: str = Query(""),
    category: str = Query(""),
    db: Session = Depends(get_db),
):
    """筛选下拉项：可选项目、状态、负责人。"""
    spaces = [
        {"space_id": s.space_id, "category": s.category, "item_count": s.item_count}
        for s in db.scalars(select(SyncState).order_by(SyncState.space_id)).all()
    ]
    space_ids = sorted({s["space_id"] for s in spaces})
    if not space_id and space_ids:
        space_id = space_ids[0]

    base = select(WorkitemCache).where(WorkitemCache.space_id == space_id)
    if category:
        base = base.where(WorkitemCache.category == category)

    statuses = db.scalars(
        base.with_only_columns(distinct(WorkitemCache.status_name)).order_by(
            WorkitemCache.status_name
        )
    ).all()
    assignees = db.scalars(
        base.with_only_columns(distinct(WorkitemCache.assignee_name)).order_by(
            WorkitemCache.assignee_name
        )
    ).all()
    sprints = db.scalars(
        base.with_only_columns(distinct(WorkitemCache.sprint_name)).order_by(
            WorkitemCache.sprint_name
        )
    ).all()
    priorities = db.scalars(
        base.with_only_columns(distinct(WorkitemCache.priority_name)).order_by(
            WorkitemCache.priority_name
        )
    ).all()
    return {
        "space_ids": space_ids,
        "spaces": spaces,
        "statuses": [s for s in statuses if s],
        "assignees": [a for a in assignees if a],
        "sprints": [s for s in sprints if s],
        "priorities": [p for p in priorities if p],
    }


@router.get("")
def list_workitems(
    space_id: str = Query(""),
    category: str = Query("", description="Task / Bug，留空为全部"),
    status: str = Query("", description="逗号分隔的状态名，支持多选"),
    assignee: str = Query(""),
    parent_id: str = Query(""),
    keyword: str = Query(""),
    bucket: str = Query("", description="done/remaining/expiring/today_done，留空为全部"),
    expire_days: int = Query(3, ge=0, le=60),
    sort_by: str = Query("gmt_modified"),
    order: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    if not space_id:
        first = db.scalar(select(SyncState.space_id).order_by(SyncState.space_id))
        space_id = first or ""

    tz_name = get_settings().tz
    today_start, today_end = _today_range_ms(tz_name)
    deadline = _deadline_ms(tz_name, expire_days)

    conds = [WorkitemCache.space_id == space_id]
    if category:
        conds.append(WorkitemCache.category == category)
    if status:
        names = [s.strip() for s in status.split(",") if s.strip()]
        if names:
            conds.append(WorkitemCache.status_name.in_(names))
    if assignee:
        conds.append(WorkitemCache.assignee_name == assignee)
    if parent_id:
        conds.append(WorkitemCache.parent_id == parent_id)
    if keyword:
        like = f"%{keyword}%"
        conds.append(
            or_(
                WorkitemCache.subject.ilike(like),
                WorkitemCache.serial_number.ilike(like),
            )
        )

    if bucket == "done":
        conds.append(WorkitemCache.status_stage == _DONE_STAGE)
    elif bucket == "today_done":
        conds.append(WorkitemCache.status_stage == _DONE_STAGE)
        conds.append(WorkitemCache.update_status_at >= today_start)
        conds.append(WorkitemCache.update_status_at < today_end)
    elif bucket == "remaining":
        conds.append(WorkitemCache.status_stage != _DONE_STAGE)
        conds.append(WorkitemCache.status_name.notin_(_CLOSED_NON_DONE))
    elif bucket == "expiring":
        conds.append(WorkitemCache.status_stage != _DONE_STAGE)
        conds.append(WorkitemCache.status_name.notin_(_CLOSED_NON_DONE))
        conds.append(WorkitemCache.due_at.is_not(None))
        conds.append(WorkitemCache.due_at < deadline)

    total = db.scalar(
        select(func.count()).select_from(WorkitemCache).where(*conds)
    ) or 0

    col = _SORT_COLUMNS.get(sort_by, WorkitemCache.gmt_modified)
    direction = asc if order == "asc" else desc
    # NULL 排到最后
    stmt = (
        select(WorkitemCache)
        .where(*conds)
        .order_by(col.is_(None), direction(col), desc(WorkitemCache.gmt_modified))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.scalars(stmt).all()

    items = [
        {
            "id": r.id,
            "serial_number": r.serial_number,
            "subject": r.subject,
            "category": r.category,
            "status_name": r.status_name,
            "status_stage": r.status_stage,
            "assignee_name": r.assignee_name,
            "parent_id": r.parent_id,
            "due_at": r.due_at,
            "update_status_at": r.update_status_at,
            "gmt_modified": r.gmt_modified,
            "gmt_create": r.gmt_create,
            "done": r.status_stage == _DONE_STAGE,
            "expiring": (
                r.status_stage != _DONE_STAGE
                and r.status_name not in _CLOSED_NON_DONE
                and r.due_at is not None
                and r.due_at < deadline
            ),
        }
        for r in rows
    ]
    return {"total": total, "page": page, "page_size": page_size, "items": items}
