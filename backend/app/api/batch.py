from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import RunLog, Template
from ..schemas import BatchCreateRequest, BatchCreateResult
from ..services import batch_create
from .deps import build_yunxiao

router = APIRouter(prefix="/api/batch", tags=["batch"])


@router.post("/create", response_model=BatchCreateResult)
async def create(payload: BatchCreateRequest, db: Session = Depends(get_db)):
    template = db.get(Template, payload.template_id)
    if not template:
        raise HTTPException(404, "模板不存在")

    client = None if payload.dry_run else build_yunxiao(db)

    status, results = await batch_create.run(
        client=client,
        template=template,
        variables=payload.variables,
        parent_workitem_id=payload.parent_workitem_id,
        default_space=payload.space_identifier,
        dry_run=payload.dry_run,
    )

    if not payload.dry_run:
        created = sum(1 for r in results if r["status"] == "created")
        failed = sum(1 for r in results if r["status"] == "failed")
        db.add(
            RunLog(
                kind="batch_create",
                status=status,
                summary=f"模板[{template.name}]：成功 {created}，失败 {failed}",
                detail={"nodes": results},
            )
        )
        db.commit()

    return {"status": status, "nodes": results}
