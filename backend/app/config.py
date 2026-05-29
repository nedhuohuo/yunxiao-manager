from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置，优先从环境变量 / .env 读取。

    注意：云效令牌和钉钉密钥既可以放在这里（环境变量），
    也可以在运行时通过「设置」页面写入数据库（settings 表）。
    数据库中的值会覆盖环境变量，方便不重启即时生效。
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 云效
    yunxiao_token: str = ""
    yunxiao_org_id: str = ""
    yunxiao_base_url: str = "https://openapi-rdc.aliyuncs.com"

    # 钉钉
    dingtalk_webhook: str = ""
    dingtalk_secret: str = ""

    # 应用
    database_url: str = "sqlite:///./data/app.db"
    tz: str = "Asia/Shanghai"
    app_port: int = 8000

    # 缓存同步
    sync_interval_minutes: int = 10  # 增量同步间隔
    full_sync_cron: str = "0 3 * * *"  # 每日全量对账


@lru_cache
def get_settings() -> Settings:
    return Settings()
