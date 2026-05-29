from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


# ---------- 模板节点 ----------
class FieldValue(BaseModel):
    fieldIdentifier: str
    value: str


class TemplateNodeBase(BaseModel):
    subject: str
    category: str = "Task"
    workitem_type_identifier: str = ""
    space_identifier: str = ""
    assigned_to: str = ""
    description: str = ""
    field_values: list[FieldValue] = Field(default_factory=list)


class TemplateNodeIn(TemplateNodeBase):
    """创建/更新模板时传入的节点，含嵌套子节点。"""

    children: list["TemplateNodeIn"] = Field(default_factory=list)


class TemplateNodeOut(TemplateNodeBase):
    id: int
    children: list["TemplateNodeOut"] = Field(default_factory=list)

    model_config = {"from_attributes": True}


# ---------- 模板 ----------
class TemplateBase(BaseModel):
    name: str
    description: str = ""
    variables: list[str] = Field(default_factory=list)


class TemplateIn(TemplateBase):
    nodes: list[TemplateNodeIn] = Field(default_factory=list)


class TemplateOut(TemplateBase):
    id: int
    nodes: list[TemplateNodeOut] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------- 批量创建 ----------
class BatchCreateRequest(BaseModel):
    template_id: int
    # 占位符变量值，如 {"feature_name": "登录优化"}
    variables: dict[str, str] = Field(default_factory=dict)
    # 若提供，整棵树挂到该已有工作项下
    parent_workitem_id: str | None = None
    # 默认项目空间（可被节点上的 space_identifier 覆盖）
    space_identifier: str | None = None
    # 仅预览渲染结果，不真正创建
    dry_run: bool = False


class CreatedNode(BaseModel):
    subject: str
    category: str
    workitem_id: str | None = None
    parent_id: str | None = None
    status: str  # created / failed / preview
    error: str | None = None


class BatchCreateResult(BaseModel):
    status: str
    nodes: list[CreatedNode]


# ---------- 推送规则 ----------
class NameFilters(BaseModel):
    assignees: list[str] = Field(default_factory=list)
    statuses: list[str] = Field(default_factory=list)
    sprints: list[str] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)


class PushRuleBase(BaseModel):
    name: str
    enabled: bool = True
    space_identifier: str
    parent_identifier: str = ""
    track_task: bool = True
    track_bug: bool = True
    expire_days: int = 3
    name_filters: NameFilters = Field(default_factory=NameFilters)
    cron: str = "0 18 * * 1-5"
    dingtalk_webhook: str = ""
    dingtalk_secret: str = ""
    title: str = "云效任务进度日报"

    @field_validator("name_filters", mode="before")
    @classmethod
    def coerce_name_filters(cls, v: Any) -> Any:
        if v is None or v == {}:
            return NameFilters()
        if isinstance(v, NameFilters):
            return v
        if isinstance(v, dict):
            return NameFilters(**v)
        return NameFilters()


class PushRuleIn(PushRuleBase):
    pass


class PushRuleOut(PushRuleBase):
    id: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------- 设置 ----------
class SettingsIn(BaseModel):
    yunxiao_token: str | None = None
    yunxiao_org_id: str | None = None
    dingtalk_webhook: str | None = None
    dingtalk_secret: str | None = None


class SettingsOut(BaseModel):
    yunxiao_org_id: str = ""
    yunxiao_token_set: bool = False
    dingtalk_webhook_set: bool = False
    dingtalk_secret_set: bool = False


# ---------- 日志 ----------
class RunLogOut(BaseModel):
    id: int
    kind: str
    status: str
    summary: str
    detail: dict[str, Any] | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


TemplateNodeIn.model_rebuild()
TemplateNodeOut.model_rebuild()
