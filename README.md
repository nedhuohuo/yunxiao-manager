# 云效管理工具 (yunxiao-manager)

面向个人或小团队的 **阿里云云效（DevOps）** 内部 Web 工具：批量创建工作项、本地缓存与同步、任务/缺陷浏览，以及按规则生成 **Markdown 表格日报** 推送到钉钉群。

## 功能概览

| 模块 | 说明 |
|------|------|
| **任务/缺陷** | 基于本地缓存浏览工作项，支持按状态/负责人/关键词筛选、排序、分页；状态彩色标签对齐云效 UI |
| **工作项同步** | 首次全量 + 按 `gmtModified` 增量同步 + 每日全量对账；推送与列表均读本地缓存，减少云效 API 调用 |
| **批量创建** | 可视化模板定义多层级工作项树，填变量后一键创建，可挂到已有需求/任务下 |
| **模板管理** | 维护带占位符的工作项模板（需求 / 任务 / 缺陷） |
| **推送规则** | Cron 定时或手动试推；按项目空间、需求范围、任务/缺陷类型及**名称化过滤**（负责人、状态、迭代、优先级）统计并推送 |
| **钉钉日报** | Markdown **管道表格**：负责人汇总（总数/待处理/处理中/已解决/已关闭）+ 剩余未完成明细（含快过期提醒） |
| **执行日志** | 记录批量创建、推送、同步等运行结果 |
| **设置** | 云效令牌、组织 ID、钉钉 Webhook 等可写入数据库，无需重启即可生效 |

## 技术栈

| 层 | 选型 |
|----|------|
| 后端 | Python 3.12 + FastAPI |
| 调度 | APScheduler（进程内 Cron） |
| 存储 | SQLite + SQLAlchemy |
| HTTP | httpx（云效 OpenAPI / 钉钉机器人） |
| 前端 | Vite + Vue 3 + TypeScript + Element Plus |
| 部署 | Docker / docker-compose，或 systemd + uvicorn |

## 目录结构

```
yunxiao-manager/
├── backend/
│   ├── app/
│   │   ├── main.py           # 入口：API + 静态前端 + 调度器
│   │   ├── config.py         # 环境变量配置
│   │   ├── db.py             # 数据库与迁移
│   │   ├── models.py         # ORM 模型
│   │   ├── schemas.py        # Pydantic 模型
│   │   ├── clients/          # 云效、钉钉客户端
│   │   ├── services/         # 同步、推送、批量创建、调度等
│   │   └── api/              # REST 路由
│   ├── tests/                # 单元测试（如推送 Markdown 排版）
│   └── requirements.txt
├── frontend/                 # Vue 3 管理后台
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## 快速开始

### 1. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，至少填写：

| 变量 | 说明 |
|------|------|
| `YUNXIAO_TOKEN` | 云效个人访问令牌（请求头 `x-yunxiao-token`） |
| `YUNXIAO_ORG_ID` | 组织 ID（`organizationId`） |
| `DINGTALK_WEBHOOK` | 钉钉自定义机器人 Webhook（可选，推送时需要） |
| `DINGTALK_SECRET` | 钉钉加签密钥（SEC 开头，可选） |

> **云效令牌**：个人设置 → 个人访问令牌，建议勾选「工作项 读写」「项目 只读」。  
> **钉钉机器人**：群设置 → 智能群助手 → 自定义机器人 → 安全设置选「加签」。

也可在 Web **设置** 页写入上述配置（存数据库，覆盖环境变量）。

### 2. 本地开发

**后端：**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- API 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/api/health>

**前端：**

```bash
cd frontend
npm install
npm run dev    # 默认 http://localhost:5173，代理到后端 8000
```

### 3. Docker 部署

```bash
docker compose up -d --build
```

访问 <http://<服务器IP>:8000>。SQLite 数据持久化在 `./data` 卷。

### 4. 生产构建（前后端一体）

```bash
cd frontend && npm install && npm run build
cp -r dist ../backend/static
cd ../backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 使用说明

### 工作项同步

- 应用启动后调度器会按 `SYNC_INTERVAL_MINUTES`（默认 10 分钟）做增量同步。
- 每日 `FULL_SYNC_CRON`（默认 03:00）全量对账。
- 也可调用 `POST /api/sync/run?full=true|false` 手动触发。

首次使用前建议手动全量同步一次，以便任务/缺陷页与推送规则有完整数据。

### 推送规则

1. 在 **推送规则** 页新建规则，填写**项目空间 ID**（云效 `spaceIdentifier`）。
2. 可选：指定父需求 ID、勾选统计任务/缺陷、设置快过期天数。
3. **名称过滤**（多选）：负责人、状态、迭代、优先级——均使用**显示名称**，无需手写 JSON 或云效 ID。
4. 配置 Cron（如 `0 18 * * 1-5` 工作日 18:00）及钉钉 Webhook。
5. 点击 **立即试推** 预览 Markdown 报表。

### 钉钉日报格式

每个类别（任务 / 缺陷）包含：

1. 摘要：今日完成 / 剩余 / 快过期  
2. **按负责人统计** Markdown 表格  
3. **剩余未完成** Markdown 表格（快过期项在「提醒」列标注，不重复列出）

> 钉钉 **手机端** 对 Markdown 管道表格支持有限，PC 端显示最佳。若手机效果不理想，可考虑后续改为图片表格方案。

## 主要 API

| 路径 | 说明 |
|------|------|
| `GET /api/workitems` | 分页查询本地缓存工作项 |
| `GET /api/workitems/options` | 筛选下拉选项（状态、负责人、迭代、优先级等） |
| `GET/POST/PUT/DELETE /api/push-rules` | 推送规则 CRUD |
| `POST /api/push-rules/{id}/test` | 立即试推（返回 Markdown 预览） |
| `POST /api/sync/run` | 手动同步 |
| `GET/POST /api/templates` | 模板管理 |
| `POST /api/batch/create` | 按模板批量创建 |
| `GET /api/logs` | 执行日志 |

## 环境变量参考

见 [`.env.example`](.env.example)。常用项：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DATABASE_URL` | `sqlite:///./data/app.db` | 数据库连接 |
| `TZ` | `Asia/Shanghai` | 时区（Cron 与日报时间） |
| `SYNC_INTERVAL_MINUTES` | `10` | 增量同步间隔（分钟） |
| `FULL_SYNC_CRON` | `0 3 * * *` | 每日全量对账 Cron |

## 开发

```bash
# 后端语法检查
python3 -m py_compile backend/app/services/push.py

# 推送排版单元测试（需安装依赖）
cd backend && PYTHONPATH=. pytest tests/test_push_markdown.py -v
```

## 许可证

MIT（如无特殊说明，可按团队需要调整。）
