"""推送日报 Markdown 排版单元测试。"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.push import aggregate_by_assignee, build_markdown

TZ = ZoneInfo("Asia/Shanghai")


def _item(
    *,
    serial: str,
    assignee: str = "霍永刚",
    stage: str = "1",
    status: str = "待处理",
    subject: str = "测试标题",
) -> dict:
    return {
        "identifier": serial,
        "serialNumber": serial,
        "subject": subject,
        "statusStageId": stage,
        "status": {"name": status},
        "assignedTo": {"name": assignee},
    }


def test_aggregate_by_assignee_stages():
    items = [
        _item(serial="A1", stage="1"),
        _item(serial="A2", stage="2"),
        _item(serial="A3", stage="3"),
        _item(serial="A4", stage="4"),
        _item(serial="B1", assignee="赵伯超", stage="1"),
        _item(serial="B2", assignee="赵伯超", stage="5", status="已取消"),
        {"serialNumber": "C1", "statusStageId": "1", "status": {"name": "待处理"}},
    ]
    stats = aggregate_by_assignee(items)
    by_name = {s["name"]: s for s in stats}

    assert by_name["霍永刚"] == {
        "name": "霍永刚",
        "total": 4,
        "pending": 1,
        "doing": 1,
        "resolved": 1,
        "closed": 1,
    }
    assert by_name["赵伯超"]["total"] == 2
    assert by_name["赵伯超"]["pending"] == 1
    assert by_name["赵伯超"]["closed"] == 0
    assert by_name["未分配"]["total"] == 1


def test_build_markdown_md_tables_and_no_duplicate_ids():
    now = datetime(2026, 5, 29, 18, 0, tzinfo=TZ)
    blocks = [
        {
            "category": "Task",
            "today_done": [],
            "remaining": [
                _item(serial="WEYI-3875", subject="排班问题修复"),
                _item(serial="WEYI-2186", subject="阿姨面试", stage="2", status="处理中"),
            ],
            "expiring": [
                {
                    **_item(serial="WEYI-3875", subject="排班问题修复"),
                    "_due": datetime(2026, 5, 29, tzinfo=TZ),
                },
                {
                    **_item(serial="WEYI-2186", subject="阿姨面试", stage="2", status="处理中"),
                    "_due": datetime(2026, 5, 29, tzinfo=TZ),
                },
            ],
            "due_total": 2,
            "now": now,
            "assignee_stats": [
                {
                    "name": "霍永刚",
                    "total": 6,
                    "pending": 2,
                    "doing": 2,
                    "resolved": 0,
                    "closed": 2,
                }
            ],
        },
        {
            "category": "Bug",
            "today_done": [],
            "remaining": [
                _item(serial="WEYI-3856", subject="面试消息异常"),
            ],
            "expiring": [],
            "due_total": 0,
            "now": now,
            "assignee_stats": [
                {
                    "name": "霍永刚",
                    "total": 4,
                    "pending": 4,
                    "doing": 0,
                    "resolved": 0,
                    "closed": 0,
                }
            ],
        },
    ]

    text = build_markdown("云效任务进度日报", "项目 test", blocks, TZ)

    assert "**按负责人统计**" in text
    assert "| 负责人 | 总数 | 待处理 | 处理中 | 已解决 | 已关闭 |" in text
    assert "| :--- | ---: | ---: | ---: | ---: | ---: |" in text
    assert "| 霍永刚 | 6 | 2 | 2 | 0 | 2 |" in text
    assert "📋 任务" in text
    assert "🐞 缺陷" in text
    assert "**剩余未完成（2）**" in text
    assert "| 编号 | 负责人 | 截止 | 提醒 | 标题 |" in text
    assert "| 编号 | 负责人 | 状态 | 标题 |" in text
    assert "⚠️今天截止" in text
    assert text.count("WEYI-3875") == 1
    assert text.count("WEYI-2186") == 1
