from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Template(Base):
    """批量创建模板：一棵带占位符的工作项树。"""

    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    # 模板可声明的变量，如 ["feature_name", "frontend_owner"]
    variables: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_now, onupdate=_now
    )

    nodes: Mapped[list["TemplateNode"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        order_by="TemplateNode.order_index",
    )


class TemplateNode(Base):
    """模板里的一个工作项节点，self-referencing 构成树。"""

    __tablename__ = "template_nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    template_id: Mapped[int] = mapped_column(
        ForeignKey("templates.id", ondelete="CASCADE")
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("template_nodes.id", ondelete="CASCADE"), nullable=True
    )
    order_index: Mapped[int] = mapped_column(Integer, default=0)

    # 工作项字段（支持 {占位符}）
    subject: Mapped[str] = mapped_column(String(512))
    category: Mapped[str] = mapped_column(String(32))  # Req / Bug / Task / Topic
    workitem_type_identifier: Mapped[str] = mapped_column(String(128), default="")
    space_identifier: Mapped[str] = mapped_column(String(128), default="")
    assigned_to: Mapped[str] = mapped_column(String(128), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # 额外字段值 [{fieldIdentifier, value}]
    field_values: Mapped[list] = mapped_column(JSON, default=list)

    template: Mapped["Template"] = relationship(back_populates="nodes")
    parent: Mapped["TemplateNode | None"] = relationship(
        back_populates="children",
        remote_side=[id],
    )
    children: Mapped[list["TemplateNode"]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
        order_by="TemplateNode.order_index",
    )


class PushRule(Base):
    """定时推送规则。"""

    __tablename__ = "push_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    # 查询范围
    space_identifier: Mapped[str] = mapped_column(String(128))
    # 可选：只统计该需求（父工作项）下的任务/缺陷
    parent_identifier: Mapped[str] = mapped_column(String(128), default="")
    # 统计哪些工作项类型
    track_task: Mapped[bool] = mapped_column(Boolean, default=True)
    track_bug: Mapped[bool] = mapped_column(Boolean, default=True)
    # 快过期阈值（天）：未完成且截止日 <= 今天+N 天（含已逾期）
    expire_days: Mapped[int] = mapped_column(Integer, default=3)
    # 已废弃：旧版 ID 型 conditions，推送逻辑不再使用
    conditions: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # 名称化过滤：{"assignees":[],"statuses":[],"sprints":[],"priorities":[]}
    name_filters: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # 调度：标准 5 段 cron 表达式，如 "0 18 * * 1-5"
    cron: Mapped[str] = mapped_column(String(64), default="0 18 * * 1-5")

    # 推送目标（留空则用全局 .env 配置）
    dingtalk_webhook: Mapped[str] = mapped_column(String(512), default="")
    dingtalk_secret: Mapped[str] = mapped_column(String(256), default="")
    title: Mapped[str] = mapped_column(String(128), default="云效任务进度日报")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_now, onupdate=_now
    )


class Setting(Base):
    """运行时键值配置（覆盖 .env），如云效令牌、钉钉密钥。"""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class RunLog(Base):
    """执行记录：批量创建批次 / 推送结果 / 同步。"""

    __tablename__ = "run_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))  # batch_create / push / sync
    status: Mapped[str] = mapped_column(String(16))  # success / partial / failed
    summary: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class WorkitemCache(Base):
    """云效工作项本地缓存：定时同步后，推送报表直接读这里。"""

    __tablename__ = "workitem_cache"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # 云效工作项 id
    space_id: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(32), index=True)  # Task/Bug/Req
    serial_number: Mapped[str] = mapped_column(String(64), default="")
    subject: Mapped[str] = mapped_column(Text, default="")
    status_name: Mapped[str] = mapped_column(String(64), default="")
    status_stage: Mapped[str] = mapped_column(String(16), default="")  # statusStageId
    assignee_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    assignee_name: Mapped[str] = mapped_column(String(128), default="")
    parent_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    id_path: Mapped[str] = mapped_column(Text, default="")
    sprint_id: Mapped[str] = mapped_column(String(64), default="")
    sprint_name: Mapped[str] = mapped_column(String(128), default="")
    priority_name: Mapped[str] = mapped_column(String(64), default="")
    due_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # 计划完成时间 ms
    update_status_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    gmt_modified: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    gmt_create: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 完整字段，供本地条件过滤
    synced_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class SyncState(Base):
    """每个 (space, category) 的同步水位线与状态。"""

    __tablename__ = "sync_state"
    __table_args__ = (UniqueConstraint("space_id", "category", name="uq_sync_space_cat"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    space_id: Mapped[str] = mapped_column(String(64), index=True)
    category: Mapped[str] = mapped_column(String(32))
    last_modified_ms: Mapped[int] = mapped_column(BigInteger, default=0)  # 增量水位线
    last_incremental_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_full_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    item_count: Mapped[int] = mapped_column(Integer, default=0)
