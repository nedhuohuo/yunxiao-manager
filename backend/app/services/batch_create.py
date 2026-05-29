"""批量创建：把模板树自顶向下递归创建到云效。"""

from __future__ import annotations

from typing import Any

from ..clients.yunxiao import YunxiaoClient, YunxiaoError
from ..models import Template, TemplateNode
from . import template as tmpl


def _node_to_dict(node: TemplateNode) -> dict[str, Any]:
    return {
        "subject": node.subject,
        "category": node.category,
        "workitem_type_identifier": node.workitem_type_identifier,
        "space_identifier": node.space_identifier,
        "assigned_to": node.assigned_to,
        "description": node.description,
        "field_values": node.field_values or [],
        "children": [_node_to_dict(c) for c in node.children],
    }


def _roots(template: Template) -> list[dict[str, Any]]:
    return [_node_to_dict(n) for n in template.nodes if n.parent_id is None]


async def run(
    *,
    client: YunxiaoClient | None,
    template: Template,
    variables: dict[str, str],
    parent_workitem_id: str | None,
    default_space: str | None,
    dry_run: bool,
) -> tuple[str, list[dict[str, Any]]]:
    """返回 (整体状态, 节点结果列表)。"""
    results: list[dict[str, Any]] = []
    roots = _roots(template)

    async def walk(node: dict[str, Any], parent_id: str | None) -> None:
        rendered = tmpl.render_node(node, variables)
        space = rendered.get("space_identifier") or default_space or ""
        record: dict[str, Any] = {
            "subject": rendered["subject"],
            "category": rendered["category"],
            "parent_id": parent_id,
            "workitem_id": None,
            "status": "preview",
            "error": None,
        }

        if dry_run or client is None:
            record["status"] = "preview"
            results.append(record)
            wid = None
        else:
            try:
                wid = await client.create_workitem(
                    subject=rendered["subject"],
                    category=rendered["category"],
                    workitem_type_identifier=rendered["workitem_type_identifier"],
                    space_identifier=space,
                    assigned_to=rendered["assigned_to"],
                    description=rendered.get("description", ""),
                    parent_identifier=parent_id,
                    field_values=rendered.get("field_values") or None,
                )
                record["workitem_id"] = wid
                record["status"] = "created"
            except YunxiaoError as e:
                record["status"] = "failed"
                record["error"] = str(e)
                results.append(record)
                return  # 父节点失败，子节点跳过
            results.append(record)

        for child in node.get("children", []):
            await walk(child, wid)

    for root in roots:
        await walk(root, parent_workitem_id)

    if dry_run:
        status = "preview"
    elif any(r["status"] == "failed" for r in results):
        status = "partial" if any(r["status"] == "created" for r in results) else "failed"
    else:
        status = "success"
    return status, results
