"""依赖：构建已配置好的云效客户端。"""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .. import runtime_config as rconf
from ..clients.yunxiao import YunxiaoClient, YunxiaoError
from ..config import get_settings


def build_yunxiao(db: Session) -> YunxiaoClient:
    settings = get_settings()
    token = rconf.resolve(db, "yunxiao_token")
    org_id = rconf.resolve(db, "yunxiao_org_id")
    try:
        return YunxiaoClient(token, org_id, settings.yunxiao_base_url)
    except YunxiaoError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
