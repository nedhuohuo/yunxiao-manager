"""模板渲染：把带 {占位符} 的模板节点用变量渲染成具体值。"""

from __future__ import annotations

import re
from typing import Any

_PLACEHOLDER = re.compile(r"\{([a-zA-Z0-9_]+)\}")


def render_text(text: str, variables: dict[str, str]) -> str:
    if not text:
        return text

    def repl(m: re.Match[str]) -> str:
        key = m.group(1)
        return variables.get(key, m.group(0))

    return _PLACEHOLDER.sub(repl, text)


def extract_variables(text: str) -> set[str]:
    return set(_PLACEHOLDER.findall(text or ""))


def render_node(node: dict[str, Any], variables: dict[str, str]) -> dict[str, Any]:
    """渲染单个节点的可替换字段。"""
    rendered = dict(node)
    for field in ("subject", "assigned_to", "description"):
        if field in rendered:
            rendered[field] = render_text(rendered[field], variables)
    # field_values 的 value 也支持占位符
    fvs = []
    for fv in rendered.get("field_values") or []:
        fvs.append(
            {
                "fieldIdentifier": fv["fieldIdentifier"],
                "value": render_text(fv.get("value", ""), variables),
            }
        )
    rendered["field_values"] = fvs
    return rendered
