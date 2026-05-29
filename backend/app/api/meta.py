from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..clients.yunxiao import YunxiaoError
from ..db import get_db
from ..models import RunLog
from ..schemas import RunLogOut
from .deps import build_yunxiao

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/workitem-types")
async def workitem_types(
    space_identifier: str = Query(...),
    category: str = Query("Req"),
    db: Session = Depends(get_db),
):
    """拉取项目下的工作项类型，供前端配模板时选择。"""
    yx = build_yunxiao(db)
    try:
        return await yx.list_workitem_types(space_identifier, category)
    except YunxiaoError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/logs", response_model=list[RunLogOut])
def logs(
    kind: str | None = Query(None),
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(RunLog).order_by(RunLog.id.desc())
    if kind:
        q = q.filter(RunLog.kind == kind)
    return q.limit(limit).all()
