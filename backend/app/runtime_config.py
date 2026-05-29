"""运行时配置解析：数据库 settings 表的值优先于 .env。"""

from sqlalchemy.orm import Session

from .config import get_settings
from .models import Setting

_KEYS = (
    "yunxiao_token",
    "yunxiao_org_id",
    "dingtalk_webhook",
    "dingtalk_secret",
)


def _db_value(db: Session, key: str) -> str | None:
    row = db.get(Setting, key)
    return row.value if row and row.value else None


def resolve(db: Session, key: str) -> str:
    """取某个配置，数据库覆盖环境变量。"""
    env = get_settings()
    return _db_value(db, key) or getattr(env, key, "") or ""


def set_value(db: Session, key: str, value: str) -> None:
    if key not in _KEYS:
        raise ValueError(f"unknown setting key: {key}")
    row = db.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=value)
        db.add(row)
    else:
        row.value = value
    db.commit()
