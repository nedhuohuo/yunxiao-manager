from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import runtime_config as rconf
from ..db import get_db
from ..schemas import SettingsIn, SettingsOut

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=SettingsOut)
def get_settings_view(db: Session = Depends(get_db)):
    return SettingsOut(
        yunxiao_org_id=rconf.resolve(db, "yunxiao_org_id"),
        yunxiao_token_set=bool(rconf.resolve(db, "yunxiao_token")),
        dingtalk_webhook_set=bool(rconf.resolve(db, "dingtalk_webhook")),
        dingtalk_secret_set=bool(rconf.resolve(db, "dingtalk_secret")),
    )


@router.put("", response_model=SettingsOut)
def update_settings(payload: SettingsIn, db: Session = Depends(get_db)):
    for key, value in payload.model_dump(exclude_none=True).items():
        rconf.set_value(db, key, value)
    return get_settings_view(db)
