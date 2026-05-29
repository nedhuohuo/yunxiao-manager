"""在本地缓存的工作项 raw 上求值云效 conditions。

conditions 结构：{"conditionGroups": [[filter, ...], ...]}
- 组间 OR、组内 AND。
- filter: {fieldIdentifier, operator, value:[...], toValue, className, format}

只覆盖常用字段与操作符；遇到未识别的字段/操作符，记日志并默认放行（保守，避免漏报）。
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("condition_eval")

# 集合型操作符（成员判断）
_IN_OPS = {"CONTAINS", "EQUALS", "IN", "BELONG"}
_NOT_IN_OPS = {"NOT_CONTAINS", "NOT_EQUALS", "NOT_IN", "NOT_BELONG"}
# 区间/比较型
_CMP_OPS = {"GT", "LT", "GE", "LE", "BETWEEN"}


def _values_of(raw: dict[str, Any], field: str) -> list[str]:
    """把某字段的值抽取成字符串集合（统一用 id/identifier 比较）。"""
    if field in ("status",):
        st = raw.get("status")
        return [str(st.get("id"))] if isinstance(st, dict) and st.get("id") else []
    if field in ("assignedTo", "assignee"):
        a = raw.get("assignedTo")
        return [str(a.get("id"))] if isinstance(a, dict) and a.get("id") else []
    if field in ("sprint", "iteration"):
        sp = raw.get("sprint")
        return [str(sp.get("id"))] if isinstance(sp, dict) and sp.get("id") else []
    if field in ("parentIdentifier", "parentId"):
        return [str(raw.get("parentId"))] if raw.get("parentId") else []
    if field in ("label", "labels", "tag", "tags"):
        labels = raw.get("labels") or []
        return [str(x.get("id")) for x in labels if isinstance(x, dict) and x.get("id")]
    if field in ("creator",):
        c = raw.get("creator")
        return [str(c.get("id"))] if isinstance(c, dict) and c.get("id") else []
    # 自定义字段 / priority 等：在 customFieldValues 里按 fieldId 匹配
    for f in raw.get("customFieldValues") or []:
        if str(f.get("fieldId")) == field or f.get("fieldName") == field:
            return [
                str(v.get("identifier") or v.get("displayValue"))
                for v in (f.get("values") or [])
                if v.get("identifier") or v.get("displayValue")
            ]
    return []


def _num_of(raw: dict[str, Any], field: str) -> float | None:
    vals = _values_of(raw, field)
    if not vals:
        return None
    try:
        return float(vals[0])
    except (TypeError, ValueError):
        return None


def _match_filter(raw: dict[str, Any], flt: dict[str, Any]) -> bool:
    field = flt.get("fieldIdentifier") or ""
    op = (flt.get("operator") or "").upper()
    target = [str(x) for x in (flt.get("value") or [])]

    if op in _IN_OPS:
        have = set(_values_of(raw, field))
        return bool(have & set(target))
    if op in _NOT_IN_OPS:
        have = set(_values_of(raw, field))
        return not (have & set(target))
    if op in _CMP_OPS:
        cur = _num_of(raw, field)
        if cur is None:
            return False
        try:
            nums = [float(x) for x in target]
        except (TypeError, ValueError):
            return True  # 无法比较则放行
        if op == "GT":
            return cur > nums[0]
        if op == "LT":
            return cur < nums[0]
        if op == "GE":
            return cur >= nums[0]
        if op == "LE":
            return cur <= nums[0]
        if op == "BETWEEN" and len(nums) >= 2:
            lo, hi = sorted(nums[:2])
            return lo <= cur <= hi
        return True

    logger.warning("未识别的条件操作符 %s（字段 %s），默认放行", op, field)
    return True


def match(raw: dict[str, Any], conditions: dict[str, Any] | None) -> bool:
    """raw 是否满足 conditions。conditions 为空恒真。"""
    if not conditions:
        return True
    groups = conditions.get("conditionGroups")
    if not isinstance(groups, list) or not groups:
        return True
    # 组间 OR
    for group in groups:
        if not isinstance(group, list) or not group:
            continue
        # 组内 AND
        if all(_match_filter(raw, flt) for flt in group if isinstance(flt, dict)):
            return True
    return False
