"""定时推送：统计任务/缺陷进度，生成 Markdown 表格日报推送钉钉。

报表结构（任务、缺陷各一段）：
- 摘要行：今日完成 / 剩余未完成 / 快过期
- 负责人汇总 Markdown 表格（总数、待处理、处理中、已解决、已关闭）
- 剩余未完成明细 Markdown 表格（快过期合并进「提醒」列，不重复列出）

统计口径：
- 完成判定：statusStageId == "4"（完成/关闭阶段）
- 今日完成：已完成且 updateStatusAt 落在今天
- 剩余未完成：未到完成阶段，且非「已取消/暂不修复/无效缺陷/重复缺陷」
- 快过期：剩余未完成且计划完成时间 <= 今天 + expire_days 天（含已逾期）

注意：Markdown 管道表格在钉钉手机端可能渲染异常（客户端限制），PC 端正常。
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
from . import name_filter

# 完成阶段
_DONE_STAGE = "4"
# 非完成的「终态」状态名：不计入剩余未完成
_CLOSED_NON_DONE = {"已取消", "暂不修复", "无效缺陷", "重复缺陷"}
# 截止日期字段名关键字（在 customFieldValues 里识别）
_DUE_NAME_KEYS = ("计划完成", "截止", "期望完成", "到期", "deadline", "due")
_DT_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")

CATEGORY_LABELS = {"Task": "📋 任务", "Bug": "🐞 缺陷"}
_UNASSIGNED = "未分配"
_MAX_DETAIL_ITEMS = 20
_MAX_TITLE_LEN = 40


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


def _assignee_name(item: dict[str, Any]) -> str:
    a = item.get("assignedTo")
    name = a.get("name") if isinstance(a, dict) else a
    name = str(name).strip() if name else ""
    return name or _UNASSIGNED


def _item_key(item: dict[str, Any]) -> str:
    return str(item.get("identifier") or item.get("serialNumber") or "")


def _cell(text: Any, *, truncate: int | None = None) -> str:
    s = str(text or "").replace("|", "/").replace("\n", " ").strip()
    if truncate and len(s) > truncate:
        return s[: truncate - 1] + "…"
    return s


def _cell_title(text: Any) -> str:
    return _cell(text, truncate=_MAX_TITLE_LEN)


def _md_table(
    headers: list[str],
    rows: list[list[str]],
    aligns: list[str] | None = None,
) -> list[str]:
    """生成标准 Markdown 管道表格（表头 / 分隔 / 数据行）。"""
    if not headers:
        return []
    aligns = aligns or ["l"] * len(headers)
    sep_parts: list[str] = []
    for a in aligns:
        if a == "r":
            sep_parts.append("---:")
        elif a == "c":
            sep_parts.append(":---:")
        else:
            sep_parts.append(":---")

    lines = [
        "| " + " | ".join(_cell(h) for h in headers) + " |",
        "| " + " | ".join(sep_parts) + " |",
    ]
    for row in rows:
        padded = row + [""] * (len(headers) - len(row))
        lines.append("| " + " | ".join(_cell(c) for c in padded[: len(headers)]) + " |")
    return lines


def aggregate_by_assignee(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按负责人汇总各状态阶段计数（stage 1–4 分桶，5/未知仅计入总数）。"""
    buckets: dict[str, dict[str, Any]] = {}
    for it in items:
        name = _assignee_name(it)
        if name not in buckets:
            buckets[name] = {
                "name": name,
                "total": 0,
                "pending": 0,
                "doing": 0,
                "resolved": 0,
                "closed": 0,
            }
        row = buckets[name]
        row["total"] += 1
        stage = str(it.get("statusStageId") or "")
        if stage == "1":
            row["pending"] += 1
        elif stage == "2":
            row["doing"] += 1
        elif stage == "3":
            row["resolved"] += 1
        elif stage == "4":
            row["closed"] += 1
    return sorted(buckets.values(), key=lambda x: (-x["total"], x["name"]))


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


def _format_assignee_stats(stats: list[dict[str, Any]]) -> list[str]:
    if not stats:
        return []
    headers = ["负责人", "总数", "待处理", "处理中", "已解决", "已关闭"]
    rows = [
        [
            _cell(row["name"]),
            str(row["total"]),
            str(row["pending"]),
            str(row["doing"]),
            str(row["resolved"]),
            str(row["closed"]),
        ]
        for row in stats
    ]
    return ["", "**按负责人统计**", ""] + _md_table(
        headers, rows, ["l", "r", "r", "r", "r", "r"]
    )


def _detail_row(
    item: dict[str, Any],
    *,
    tz: ZoneInfo,
    now: datetime,
    show_due: bool,
    due: datetime | None,
    expiring: bool,
) -> list[str]:
    num = _cell(item.get("serialNumber", ""))
    assignee = _cell(_assignee_name(item))
    subject = _cell_title(item.get("subject", "(无标题)"))
    if show_due:
        due_str = due.strftime("%m-%d") if due else "—"
        urgency = f"⚠️{_due_label(due, now)}" if expiring and due else ""
        return [num, assignee, due_str, urgency, subject]
    status = _cell(_status_name(item))
    return [num, assignee, status, subject]


def _format_detail_section(
    title: str,
    headers: list[str],
    items: list[dict[str, Any]],
    *,
    tz: ZoneInfo,
    now: datetime,
    show_due: bool,
    expiring_due: dict[str, datetime],
) -> list[str]:
    if not items:
        return []
    rows: list[list[str]] = []
    for it in items[:_MAX_DETAIL_ITEMS]:
        key = _item_key(it)
        due = expiring_due.get(key) or (_due_dt(it, tz) if show_due else None)
        expiring = key in expiring_due
        rows.append(
            _detail_row(
                it,
                tz=tz,
                now=now,
                show_due=show_due,
                due=due,
                expiring=expiring,
            )
        )
    lines = ["", f"**{title}**", ""] + _md_table(headers, rows)
    if len(items) > _MAX_DETAIL_ITEMS:
        lines.append(f"…… 还有 {len(items) - _MAX_DETAIL_ITEMS} 条")
    return lines


def build_markdown(title: str, scope_note: str, blocks: list[dict[str, Any]], tz: ZoneInfo) -> str:
    now = datetime.now(tz)
    lines = [f"### {title}", f"> {scope_note} ｜ {now:%Y-%m-%d %H:%M}", ""]

    for b in blocks:
        label = CATEGORY_LABELS.get(b["category"], b["category"])
        nd, nr, ne = len(b["today_done"]), len(b["remaining"]), len(b["expiring"])
        lines.append(f"**{label}**  今日完成 {nd} ｜ 剩余 {nr} ｜ 快过期 {ne}")

        lines.extend(_format_assignee_stats(b.get("assignee_stats") or []))

        if b["today_done"]:
            lines.extend(
                _format_detail_section(
                    f"今日完成（{nd}）",
                    ["编号", "负责人", "状态", "标题"],
                    b["today_done"],
                    tz=tz,
                    now=b["now"],
                    show_due=False,
                    expiring_due={},
                )
            )

        show_due = b["due_total"] > 0
        if not show_due and nr > 0:
            lines.append("·（未填写计划完成时间，快过期不可用）")

        expiring_due = {_item_key(it): it["_due"] for it in b["expiring"]}
        if b["remaining"]:
            remaining_headers = (
                ["编号", "负责人", "截止", "提醒", "标题"]
                if show_due
                else ["编号", "负责人", "状态", "标题"]
            )
            lines.extend(
                _format_detail_section(
                    f"剩余未完成（{nr}）",
                    remaining_headers,
                    b["remaining"],
                    tz=tz,
                    now=b["now"],
                    show_due=show_due,
                    expiring_due=expiring_due,
                )
            )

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
        block = _collect(items, category=cat, expire_days=expire_days, tz=tz)
        block["assignee_stats"] = aggregate_by_assignee(items)
        blocks.append(block)
    return blocks


def collect_blocks_from_cache(
    db: Session,
    *,
    space_identifier: str,
    parent_identifier: str = "",
    track_task: bool = True,
    track_bug: bool = True,
    expire_days: int = 3,
    name_filters: dict[str, Any] | None = None,
    tz: ZoneInfo,
) -> list[dict[str, Any]]:
    """缓存版：从 workitem_cache 读取，按需求 + 名称过滤后分桶。"""
    blocks = []
    for cat in _categories(track_task, track_bug):
        stmt = select(WorkitemCache).where(
            WorkitemCache.space_id == space_identifier,
            WorkitemCache.category == cat,
        )
        if parent_identifier:
            stmt = stmt.where(WorkitemCache.parent_id == parent_identifier)
        stmt = name_filter.apply_name_filters(stmt, name_filters)
        rows = db.scalars(stmt).all()
        items = [r.raw for r in rows if r.raw is not None]
        block = _collect(items, category=cat, expire_days=expire_days, tz=tz)
        block["assignee_stats"] = aggregate_by_assignee(items)
        blocks.append(block)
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
    name_filters: dict[str, Any] | None = None,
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
        name_filters=name_filters,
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
