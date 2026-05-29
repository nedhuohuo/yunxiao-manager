"""定时推送：统计「今日完成 / 剩余未完成 / 快过期」的任务与缺陷，推送钉钉。

基于云效 oapi 工作项数据：
- 完成判定：statusStageId == "4"（完成/关闭阶段，如「已完成」「已关闭」）。
- 今日完成：已完成 且 updateStatusAt（状态更新时间）落在今天。
- 剩余未完成：未到完成阶段，且状态不属于「已取消/暂不修复/无效缺陷/重复缺陷」等终态。
- 快过期：剩余未完成 且 计划完成时间 <= 今天 + expire_days 天（含已逾期）。
  截止日期直接取搜索返回里内联的 customFieldValues（fieldName=「计划完成时间」）。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clients.dingtalk import DingTalkClient
from ..clients.yunxiao import YunxiaoClient, build_conditions
from ..models import WorkitemCache
from . import condition_eval

# 完成阶段
_DONE_STAGE = "4"
# 非完成的「终态」状态名：不计入剩余未完成
_CLOSED_NON_DONE = {"已取消", "暂不修复", "无效缺陷", "重复缺陷"}
# 截止日期字段名关键字（在 customFieldValues 里识别）
_DUE_NAME_KEYS = ("计划完成", "截止", "期望完成", "到期", "deadline", "due")
_DT_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")

CATEGORY_LABELS = {"Task": "📋 任务", "Bug": "🐞 缺陷"}


def _to_ms(v: Any) -> int | None:
    try:
        n = int(v)
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def _parse_dt(value: str, tz: ZoneInfo) -> datetime | None:
    value = (value or "").strip()
    if not value:
        return None
    if value.isdigit():
        return datetime.fromtimestamp(int(value) / 1000, tz)
    for fmt in _DT_FORMATS:
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=tz)
        except ValueError:
            continue
    return None


def _status_name(item: dict[str, Any]) -> str:
    st = item.get("status")
    if isinstance(st, dict):
        return st.get("name") or st.get("displayName") or ""
    return str(st or "")


def _is_done(item: dict[str, Any]) -> bool:
    return str(item.get("statusStageId") or "") == _DONE_STAGE


def _assignee(item: dict[str, Any]) -> str:
    a = item.get("assignedTo")
    name = a.get("name") if isinstance(a, dict) else a
    return f" @{name}" if name else ""


def _due_dt(item: dict[str, Any], tz: ZoneInfo) -> datetime | None:
    """从内联 customFieldValues 取计划完成时间。"""
    for f in item.get("customFieldValues") or []:
        name = (f.get("fieldName") or "")
        if any(k in name for k in _DUE_NAME_KEYS) or f.get("fieldId") == "80":
            vals = f.get("values") or []
            if vals:
                raw = vals[0].get("identifier") or vals[0].get("displayValue") or ""
                dt = _parse_dt(raw, tz)
                if dt:
                    return dt
    return None


def _collect(
    items: list[dict[str, Any]],
    *,
    category: str,
    expire_days: int,
    tz: ZoneInfo,
) -> dict[str, Any]:
    now = datetime.now(tz)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_start_ms = int(today_start.timestamp() * 1000)
    today_end_ms = int((today_start + timedelta(days=1)).timestamp() * 1000)
    expire_deadline = today_start + timedelta(days=expire_days + 1)  # 含第 N 天全天

    today_done: list[dict[str, Any]] = []
    remaining: list[dict[str, Any]] = []
    expiring: list[dict[str, Any]] = []
    due_total = 0

    for it in items:
        if _is_done(it):
            upd = _to_ms(it.get("updateStatusAt")) or _to_ms(it.get("gmtModified"))
            if upd and today_start_ms <= upd < today_end_ms:
                today_done.append(it)
            continue
        if _status_name(it) in _CLOSED_NON_DONE:
            continue
        remaining.append(it)
        due = _due_dt(it, tz)
        if due:
            due_total += 1
            if due < expire_deadline:
                expiring.append({**it, "_due": due})

    expiring.sort(key=lambda x: x["_due"])
    return {
        "category": category,
        "today_done": today_done,
        "remaining": remaining,
        "expiring": expiring,
        "due_total": due_total,
        "now": now,
    }


def _due_label(due: datetime, now: datetime) -> str:
    days = (due.date() - now.date()).days
    if days < 0:
        return "已逾期"
    if days == 0:
        return "今天截止"
    return f"{days}天内"


def build_markdown(title: str, scope_note: str, blocks: list[dict[str, Any]], tz: ZoneInfo) -> str:
    now = datetime.now(tz)
    lines = [f"### {title}", f"> {scope_note} ｜ {now:%Y-%m-%d %H:%M}", ""]

    for b in blocks:
        label = CATEGORY_LABELS.get(b["category"], b["category"])
        nd, nr, ne = len(b["today_done"]), len(b["remaining"]), len(b["expiring"])
        lines.append(f"**{label}**  今日完成 {nd} ｜ 剩余 {nr} ｜ 快过期 {ne}")

        if b["expiring"]:
            for it in b["expiring"][:20]:
                due: datetime = it["_due"]
                num = it.get("serialNumber", "")
                prefix = f"{num} " if num else ""
                lines.append(
                    f"  ⚠️ {_due_label(due, b['now'])} {prefix}{it.get('subject', '(无标题)')}"
                    f"{_assignee(it)}（截止 {due:%m-%d}）"
                )
            if ne > 20:
                lines.append(f"  - …… 还有 {ne - 20} 条快过期")
        elif b["due_total"] == 0:
            lines.append("  ·（本类工作项未填写计划完成时间，快过期不可用）")

        if b["remaining"]:
            lines.append(f"  剩余未完成清单（{nr}）：")
            for it in b["remaining"][:20]:
                num = it.get("serialNumber", "")
                prefix = f"{num} " if num else ""
                lines.append(
                    f"  - {prefix}{it.get('subject', '(无标题)')}{_assignee(it)}"
                )
            if nr > 20:
                lines.append(f"  - …… 还有 {nr - 20} 条")
        lines.append("")

    return "\n".join(lines).rstrip()


def _categories(track_task: bool, track_bug: bool) -> list[str]:
    categories: list[str] = []
    if track_task:
        categories.append("Task")
    if track_bug:
        categories.append("Bug")
    return categories or ["Task"]


async def collect_blocks(
    yx: YunxiaoClient,
    *,
    space_identifier: str,
    parent_identifier: str = "",
    track_task: bool = True,
    track_bug: bool = True,
    expire_days: int = 3,
    conditions: dict[str, Any] | None = None,
    tz: ZoneInfo,
) -> list[dict[str, Any]]:
    """实时版（直接打云效）。保留用于校验/兜底。"""
    merged = build_conditions(parent_identifier or None, conditions)
    blocks = []
    for cat in _categories(track_task, track_bug):
        items = await yx.search_workitems(
            space_identifier=space_identifier,
            category=cat,
            conditions=merged,
        )
        blocks.append(_collect(items, category=cat, expire_days=expire_days, tz=tz))
    return blocks


def collect_blocks_from_cache(
    db: Session,
    *,
    space_identifier: str,
    parent_identifier: str = "",
    track_task: bool = True,
    track_bug: bool = True,
    expire_days: int = 3,
    conditions: dict[str, Any] | None = None,
    tz: ZoneInfo,
) -> list[dict[str, Any]]:
    """缓存版：从 workitem_cache 读取，按需求 + 本地条件过滤后分桶。"""
    blocks = []
    for cat in _categories(track_task, track_bug):
        stmt = select(WorkitemCache).where(
            WorkitemCache.space_id == space_identifier,
            WorkitemCache.category == cat,
        )
        if parent_identifier:
            stmt = stmt.where(WorkitemCache.parent_id == parent_identifier)
        rows = db.scalars(stmt).all()
        items = [
            r.raw
            for r in rows
            if r.raw is not None and condition_eval.match(r.raw, conditions)
        ]
        blocks.append(_collect(items, category=cat, expire_days=expire_days, tz=tz))
    return blocks


async def run_push(
    *,
    db: Session,
    dingtalk: DingTalkClient | None,
    title: str,
    space_identifier: str,
    parent_identifier: str = "",
    track_task: bool = True,
    track_bug: bool = True,
    expire_days: int = 3,
    conditions: dict[str, Any] | None = None,
    tz_name: str = "Asia/Shanghai",
    send: bool = True,
) -> dict[str, Any]:
    tz = ZoneInfo(tz_name)
    blocks = collect_blocks_from_cache(
        db,
        space_identifier=space_identifier,
        parent_identifier=parent_identifier,
        track_task=track_task,
        track_bug=track_bug,
        expire_days=expire_days,
        conditions=conditions,
        tz=tz,
    )

    scope_note = f"项目 {space_identifier}"
    if parent_identifier:
        scope_note += f" ｜ 需求 {parent_identifier}"
    text = build_markdown(title, scope_note, blocks, tz)
    if send and dingtalk is not None:
        await dingtalk.send_markdown(title, text)

    return {
        "title": title,
        "markdown": text,
        "summary": {
            b["category"]: {
                "today_done": len(b["today_done"]),
                "remaining": len(b["remaining"]),
                "expiring": len(b["expiring"]),
            }
            for b in blocks
        },
    }
