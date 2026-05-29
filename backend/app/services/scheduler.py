"""APScheduler 调度器：把启用的推送规则注册成 cron 任务。"""

from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from .. import runtime_config as rconf
from ..clients.dingtalk import DingTalkClient
from ..clients.yunxiao import YunxiaoClient
from ..config import get_settings
from ..db import SessionLocal
from ..models import PushRule, RunLog
from . import push as push_service
from . import sync as sync_service

_SYNC_INCREMENTAL_JOB = "sync_incremental"
_SYNC_FULL_JOB = "sync_full"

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

        webhook = rule.dingtalk_webhook or rconf.resolve(db, "dingtalk_webhook")
        secret = rule.dingtalk_secret or rconf.resolve(db, "dingtalk_secret")

        try:
            dingtalk = DingTalkClient(webhook, secret)
            result = await push_service.run_push(
                db=db,
                dingtalk=dingtalk,
                title=rule.title,
                space_identifier=rule.space_identifier,
                parent_identifier=rule.parent_identifier or "",
                track_task=rule.track_task,
                track_bug=rule.track_bug,
                expire_days=rule.expire_days,
                name_filters=rule.name_filters,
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


async def _run_sync(force_full: bool) -> None:
    """同步所有启用规则涉及的 (space, categories)。"""
    settings = get_settings()
    db = SessionLocal()
    try:
        token = rconf.resolve(db, "yunxiao_token")
        org_id = rconf.resolve(db, "yunxiao_org_id")
        if not token or not org_id:
            logger.info("跳过同步：云效凭证未配置")
            return
        yx = YunxiaoClient(token, org_id, settings.yunxiao_base_url)
        plan = sync_service.targets(db)
        results = []
        for space, cats in plan.items():
            results.extend(
                await sync_service.sync_space(yx, db, space, sorted(cats), force_full=force_full)
            )
        if results:
            errors = [r for r in results if r.get("error")]
            db.add(
                RunLog(
                    kind="sync",
                    status="failed" if errors else "success",
                    summary=f"{'全量' if force_full else '增量'}同步 {len(results)} 项，"
                    f"失败 {len(errors)}",
                    detail={"results": results},
                )
            )
            db.commit()
    except Exception as e:  # noqa: BLE001
        logger.exception("sync job failed")
        db.add(RunLog(kind="sync", status="failed", summary=f"同步任务异常: {e}"))
        db.commit()
    finally:
        db.close()


async def _run_incremental() -> None:
    await _run_sync(force_full=False)


async def _run_full() -> None:
    await _run_sync(force_full=True)


def _schedule_sync_jobs() -> None:
    """注册增量(interval) + 全量(cron) 同步任务。"""
    scheduler = get_scheduler()
    settings = get_settings()
    scheduler.add_job(
        _run_incremental,
        trigger=IntervalTrigger(minutes=max(1, settings.sync_interval_minutes)),
        id=_SYNC_INCREMENTAL_JOB,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    try:
        full_trigger = CronTrigger.from_crontab(settings.full_sync_cron, timezone=settings.tz)
    except ValueError:
        logger.error("full_sync_cron 非法: %s，回退每日 03:00", settings.full_sync_cron)
        full_trigger = CronTrigger(hour=3, minute=0, timezone=settings.tz)
    scheduler.add_job(
        _run_full,
        trigger=full_trigger,
        id=_SYNC_FULL_JOB,
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )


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
    _schedule_sync_jobs()
    # 启动后立即做一次同步（首次为全量），不阻塞启动
    try:
        scheduler.add_job(
            _run_incremental,
            id="sync_startup",
            replace_existing=True,
            max_instances=1,
            misfire_grace_time=300,
        )
    except Exception:  # noqa: BLE001
        logger.exception("初始同步任务调度失败")
