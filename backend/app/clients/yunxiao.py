"""云效（Alibaba Cloud DevOps）OpenAPI 客户端（oapi/v1/projex 风格）。

认证：请求头 x-yunxiao-token（个人访问令牌 pt-...）。
Host：https://openapi-rdc.aliyuncs.com

主要接口：
- 搜索工作项：POST /oapi/v1/projex/organizations/{org}/workitems:search
- 工作项详情：GET  /oapi/v1/projex/organizations/{org}/workitems/{id}
- 创建工作项：POST /oapi/v1/projex/organizations/{org}/workitems
"""

from __future__ import annotations

from typing import Any

import httpx


class YunxiaoError(RuntimeError):
    pass


class YunxiaoClient:
    def __init__(self, token: str, org_id: str, base_url: str):
        if not token or not org_id:
            raise YunxiaoError("云效令牌或组织 ID 未配置")
        self._token = token
        self._org_id = org_id
        self._base_url = base_url.rstrip("/")

    @property
    def _headers(self) -> dict[str, str]:
        return {"x-yunxiao-token": self._token, "Content-Type": "application/json"}

    def _url(self, path: str) -> str:
        return f"{self._base_url}/oapi/v1/projex/organizations/{self._org_id}{path}"

    async def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            resp = await client.request(method, url, headers=self._headers, **kwargs)
        if resp.status_code >= 400:
            raise YunxiaoError(
                f"云效接口 {method} {url} 返回 {resp.status_code}: {resp.text[:300]}"
            )
        return resp

    @staticmethod
    def _check_error(data: Any) -> None:
        if isinstance(data, dict) and data.get("success") is False:
            raise YunxiaoError(
                f"云效接口失败: {data.get('errorCode')} "
                f"{data.get('errorMessage') or data.get('errorMsg')}"
            )

    async def iter_pages(
        self,
        *,
        space_identifier: str,
        category: str = "Req",
        conditions: dict[str, Any] | None = None,
        order_by: str | None = None,
        sort: str = "desc",
        per_page: int = 200,
        max_pages: int = 200,
    ):
        """按页生成工作项（异步生成器），便于增量同步时提前停止翻页。"""
        import json as _json

        page = 1
        url = self._url("/workitems:search")
        while page <= max_pages:
            body: dict[str, Any] = {
                "spaceId": space_identifier,
                "category": category,
                "page": page,
                "perPage": per_page,
            }
            if conditions:
                body["conditions"] = _json.dumps(conditions, ensure_ascii=False)
            if order_by:
                body["orderBy"] = order_by
                body["sort"] = sort
            resp = await self._request("POST", url, content=_json.dumps(body))
            data = resp.json()
            self._check_error(data)
            if not isinstance(data, list) or not data:
                break
            yield data
            next_page = resp.headers.get("x-next-page")
            if not next_page:
                break
            try:
                page = int(next_page)
            except ValueError:
                break

    async def search_workitems(
        self,
        *,
        space_identifier: str,
        category: str = "Req",
        conditions: dict[str, Any] | None = None,
        order_by: str | None = None,
        sort: str = "desc",
        per_page: int = 200,
        max_pages: int = 200,
    ) -> list[dict[str, Any]]:
        """搜索工作项，自动翻页拉全部。返回 oapi 风格的工作项对象列表。"""
        items: list[dict[str, Any]] = []
        async for page_items in self.iter_pages(
            space_identifier=space_identifier,
            category=category,
            conditions=conditions,
            order_by=order_by,
            sort=sort,
            per_page=per_page,
            max_pages=max_pages,
        ):
            items.extend(page_items)
        return items

    # 兼容旧调用名
    async def list_workitems(
        self,
        *,
        space_identifier: str,
        category: str = "Req",
        conditions: dict[str, Any] | None = None,
        **_: Any,
    ) -> list[dict[str, Any]]:
        return await self.search_workitems(
            space_identifier=space_identifier,
            category=category,
            conditions=conditions,
        )

    async def get_workitem(self, workitem_id: str) -> dict[str, Any]:
        resp = await self._request("GET", self._url(f"/workitems/{workitem_id}"))
        data = resp.json()
        self._check_error(data)
        return data.get("workitem", data) if isinstance(data, dict) else data

    async def create_workitem(
        self,
        *,
        subject: str,
        category: str,
        workitem_type_identifier: str,
        space_identifier: str,
        assigned_to: str,
        description: str = "",
        parent_identifier: str | None = None,
        field_values: list[dict[str, str]] | None = None,
    ) -> str:
        """创建工作项，返回新工作项 id。"""
        import json as _json

        body: dict[str, Any] = {
            "spaceId": space_identifier,
            "subject": subject,
            "categoryId": category,
            "workitemTypeId": workitem_type_identifier,
            "assignedTo": assigned_to,
        }
        if description:
            body["description"] = description
        if parent_identifier:
            body["parentId"] = parent_identifier
        if field_values:
            body["customFieldValues"] = field_values

        resp = await self._request(
            "POST", self._url("/workitems"), content=_json.dumps(body, ensure_ascii=False)
        )
        data = resp.json()
        self._check_error(data)
        if isinstance(data, dict):
            wid = data.get("id") or data.get("workitemIdentifier") or (
                data.get("workitem", {}) if isinstance(data.get("workitem"), dict) else {}
            ).get("id")
        else:
            wid = data
        if not wid:
            raise YunxiaoError(f"创建成功但未返回工作项 ID: {str(data)[:200]}")
        return str(wid)

    async def list_workitem_types(
        self, space_identifier: str, category: str = "Req"
    ) -> list[dict[str, Any]]:
        """获取项目下的工作项类型。"""
        resp = await self._request(
            "GET",
            self._url("/workitemTypes"),
            params={"spaceId": space_identifier, "category": category},
        )
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("workitemTypes") or data.get("result") or []


def build_conditions(
    parent_identifier: str | None,
    extra: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """合并「父需求过滤」与用户额外条件，生成 search 的 conditions。

    结构：{"conditionGroups": [[filterObject, ...]]}（组内 AND，组间 OR）。
    """
    parent_filter = None
    if parent_identifier:
        parent_filter = {
            "fieldIdentifier": "parentIdentifier",
            "operator": "EQUALS",
            "value": [parent_identifier],
            "toValue": None,
            "className": "string",
            "format": "input",
        }

    groups: list[list[dict[str, Any]]] = []
    if extra and isinstance(extra.get("conditionGroups"), list) and extra["conditionGroups"]:
        groups = [list(g) for g in extra["conditionGroups"]]

    if parent_filter:
        if groups:
            for g in groups:
                g.append(parent_filter)
        else:
            groups = [[parent_filter]]

    if not groups:
        return extra or None
    return {"conditionGroups": groups}
