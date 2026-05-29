"""缓存同步状态与手动触发。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import SyncState
from ..services import sync as sync_service
from .deps import build_yunxiao

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.get("/state")
def sync_state(db: Session = Depends(get_db)):
    rows = db.scalars(select(SyncState).order_by(SyncState.space_id, SyncState.category)).all()
    return [
        {
            "space_id": r.space_id,
            "category": r.category,
            "item_count": r.item_count,
            "last_modified_ms": r.last_modified_ms,
            "last_incremental_at": r.last_incremental_at,
            "last_full_at": r.last_full_at,
        }
        for r in rows
    ]


@router.post("/run")
async def run_sync(
    full: bool = Query(False, description="是否强制全量"),
    db: Session = Depends(get_db),
):
    """手动触发：同步所有启用规则涉及的 (space, categories)。"""
    yx = build_yunxiao(db)
    plan = sync_service.targets(db)
    if not plan:
        raise HTTPException(400, "没有启用的推送规则，无需同步")
    results = []
    for space, cats in plan.items():
        results.extend(
            await sync_service.sync_space(yx, db, space, sorted(cats), force_full=full)
        )
    return {"ok": True, "full": full, "results": results}
