from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import runtime_config as rconf
from ..clients.dingtalk import DingTalkClient
from ..db import get_db
from ..models import PushRule
from ..schemas import PushRuleIn, PushRuleOut
from ..services import push as push_service
from ..services import scheduler
from .deps import build_yunxiao

router = APIRouter(prefix="/api/push-rules", tags=["push-rules"])


@router.get("", response_model=list[PushRuleOut])
def list_rules(db: Session = Depends(get_db)):
    return db.query(PushRule).all()


@router.post("", response_model=PushRuleOut)
def create_rule(payload: PushRuleIn, db: Session = Depends(get_db)):
    rule = PushRule(**payload.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    scheduler.schedule_rule(rule)
    return rule


@router.put("/{rule_id}", response_model=PushRuleOut)
def update_rule(rule_id: int, payload: PushRuleIn, db: Session = Depends(get_db)):
    rule = db.get(PushRule, rule_id)
    if not rule:
        raise HTTPException(404, "规则不存在")
    for k, v in payload.model_dump().items():
        setattr(rule, k, v)
    db.commit()
    db.refresh(rule)
    scheduler.schedule_rule(rule)
    return rule


@router.delete("/{rule_id}")
def delete_rule(rule_id: int, db: Session = Depends(get_db)):
    rule = db.get(PushRule, rule_id)
    if not rule:
        raise HTTPException(404, "规则不存在")
    db.delete(rule)
    db.commit()
    scheduler.unschedule_rule(rule_id)
    return {"ok": True}


@router.post("/{rule_id}/test")
async def test_rule(rule_id: int, db: Session = Depends(get_db)):
    """立即按规则试推一次。"""
    rule = db.get(PushRule, rule_id)
    if not rule:
        raise HTTPException(404, "规则不存在")

    yx = build_yunxiao(db)
    webhook = rule.dingtalk_webhook or rconf.resolve(db, "dingtalk_webhook")
    secret = rule.dingtalk_secret or rconf.resolve(db, "dingtalk_secret")
    from ..config import get_settings

    has_webhook = bool(webhook)
    try:
        dingtalk = DingTalkClient(webhook or "", secret or "")
        result = await push_service.run_push(
            yx=yx,
            dingtalk=dingtalk,
            title=rule.title,
            space_identifier=rule.space_identifier,
            parent_identifier=rule.parent_identifier or "",
            track_task=rule.track_task,
            track_bug=rule.track_bug,
            expire_days=rule.expire_days,
            conditions=rule.conditions,
            tz_name=get_settings().tz,
            send=has_webhook,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"试推失败: {e}") from e
    return {"ok": True, "sent": has_webhook, **result}
