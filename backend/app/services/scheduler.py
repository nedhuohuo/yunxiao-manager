"""APScheduler 调度器：把启用的推送规则注册成 cron 任务。"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from ..clients.dingtalk import DingTalkClient
from ..clients.yunxiao import YunxiaoClient
from ..config import get_settings
from ..db import SessionLocal
from ..models import PushRule, RunLog
from . import push as push_service

logger = logging.getLogger("scheduler")

_scheduler: AsyncIOScheduler | None = None


def get_scheduler() -> AsyncIOScheduler:
    global _scheduler
    if _scheduler is None:
        settings = get_settings()
        _scheduler = AsyncIOScheduler(timezone=settings.tz)
    return _scheduler


async def _execute_rule(rule_id: int) -> None:
    """调度触发时执行一条推送规则。"""
    from .. import runtime_config as rconf

    settings = get_settings()
    db = SessionLocal()
    try:
        rule = db.get(PushRule, rule_id)
        if rule is None or not rule.enabled:
            return

        token = rconf.resolve(db, "yunxiao_token")
        org_id = rconf.resolve(db, "yunxiao_org_id")
        webhook = rule.dingtalk_webhook or rconf.resolve(db, "dingtalk_webhook")
        secret = rule.dingtalk_secret or rconf.resolve(db, "dingtalk_secret")

        try:
            yx = YunxiaoClient(token, org_id, settings.yunxiao_base_url)
            dingtalk = DingTalkClient(webhook, secret)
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
                tz_name=settings.tz,
            )
            log = RunLog(
                kind="push",
                status="success",
                summary=f"规则[{rule.name}] 推送成功",
                detail=result,
            )
        except Exception as e:  # noqa: BLE001
            log = RunLog(
                kind="push",
                status="failed",
                summary=f"规则[{rule.name}] 推送失败: {e}",
                detail={"error": str(e)},
            )
            logger.exception("push rule %s failed", rule_id)
        db.add(log)
        db.commit()
    finally:
        db.close()


def _job_id(rule_id: int) -> str:
    return f"push_rule_{rule_id}"


def schedule_rule(rule: PushRule) -> None:
    """注册/更新一条规则的定时任务。"""
    scheduler = get_scheduler()
    job_id = _job_id(rule.id)
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)
    if not rule.enabled:
        return
    try:
        trigger = CronTrigger.from_crontab(rule.cron, timezone=get_settings().tz)
    except ValueError:
        logger.error("规则 %s 的 cron 表达式非法: %s", rule.id, rule.cron)
        return
    scheduler.add_job(
        _execute_rule,
        trigger=trigger,
        id=job_id,
        args=[rule.id],
        replace_existing=True,
    )


def unschedule_rule(rule_id: int) -> None:
    scheduler = get_scheduler()
    job_id = _job_id(rule_id)
    if scheduler.get_job(job_id):
        scheduler.remove_job(job_id)


def reload_all() -> None:
    """从数据库重新加载所有启用的规则。"""
    db = SessionLocal()
    try:
        for rule in db.query(PushRule).all():
            schedule_rule(rule)
    finally:
        db.close()


def start() -> None:
    scheduler = get_scheduler()
    if not scheduler.running:
        scheduler.start()
    reload_all()
