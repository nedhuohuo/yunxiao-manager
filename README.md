# 云效管理工具 (yunxiao-manager)

一个面向个人 / 单团队的内部 Web 工具，用于管理阿里云云效（Alibaba Cloud DevOps）：

1. **按层级批量创建工作项**：基于可视化模板，在某个需求/任务下一键创建多层级工作项树。
2. **定时推送任务状态到钉钉**：按可配置的过滤条件定时拉取工作项完成情况，渲染 Markdown 推送到钉钉群。

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python + FastAPI |
| 调度 | APScheduler（进程内 cron） |
| 存储 | SQLite + SQLAlchemy |
| HTTP | httpx（调云效 / 钉钉） |
| 前端 | Vite + Vue 3 + Element Plus |
| 部署 | Docker + docker-compose |

## 目录结构

```
yunxiao-manager/
├── backend/                # FastAPI 后端
│   ├── app/
│   │   ├── main.py         # 入口：挂载 API + 静态前端 + 启动调度器
│   │   ├── config.py       # 配置（读 .env）
│   │   ├── db.py           # SQLAlchemy 引擎/会话
│   │   ├── models.py       # ORM 模型
│   │   ├── schemas.py      # Pydantic 模型
│   │   ├── clients/        # 云效 & 钉钉客户端
│   │   ├── services/       # 模板渲染 / 批量创建 / 推送 / 调度
│   │   └── api/            # 路由
│   └── requirements.txt
├── frontend/               # Vue3 管理后台
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## 快速开始

### 1. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env，填入云效令牌、组织 ID、钉钉 webhook + secret
```

> 云效令牌：云效个人设置 → 个人访问令牌，需勾选「工作项 读写」「项目 只读」权限。
> 钉钉：群设置 → 智能群助手 → 添加自定义机器人 → 安全设置选「加签」。

### 2. 本地开发

后端：

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API 文档：http://localhost:8000/docs

前端：

```bash
cd frontend
npm install
npm run dev     # 默认 5173，已配置代理到后端 8000
```

### 3. Docker 部署

```bash
docker compose up -d --build
# 访问 http://<服务器IP>:8000
```

## 核心机制

### 批量创建（树遍历）

云效用 `parentIdentifier` 建立工作项父子关系。批量创建是一次自顶向下的递归：
创建父节点 → 拿到返回的 `workitemIdentifier` → 作为子节点的 `parentIdentifier` → 递归到叶子。

模板用「带占位符的工作项树」描述，运行时用变量渲染后执行创建，可挂到已有需求/任务下。

### 定时推送

APScheduler 按规则的 cron 触发 → 用过滤条件调 `ListWorkitems`（翻页拉全）→ 统计完成/进行中 → 渲染 Markdown → 钉钉加签（HmacSHA256）推送。

## 接口参考

- 云效 CreateWorkitemV2：`POST /organization/{orgId}/workitem`
- 云效 ListWorkitems：`GET /organization/{orgId}/listWorkitems`
- 钉钉自定义机器人：`POST https://oapi.dingtalk.com/robot/send?access_token=...&timestamp=...&sign=...`
