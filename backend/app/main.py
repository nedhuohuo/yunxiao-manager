import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import batch, meta, push_rules, settings, sync, templates, workitems
from .db import init_db
from .services import scheduler

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    scheduler.start()
    yield
    sched = scheduler.get_scheduler()
    if sched.running:
        sched.shutdown(wait=False)


app = FastAPI(title="云效管理工具", version="0.1.0", lifespan=lifespan)

# 开发期允许前端 dev server 跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(templates.router)
app.include_router(batch.router)
app.include_router(push_rules.router)
app.include_router(settings.router)
app.include_router(meta.router)
app.include_router(sync.router)
app.include_router(workitems.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# 生产环境托管前端静态产物（Docker 构建时拷到 ./static）
_STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if os.path.isdir(_STATIC_DIR):
    _assets_dir = os.path.join(_STATIC_DIR, "assets")
    if os.path.isdir(_assets_dir):
        app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/")
    def spa_index():
        return FileResponse(os.path.join(_STATIC_DIR, "index.html"))

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        """Vue history 模式：非 API、非静态文件路径均回退 index.html。"""
        if full_path.startswith("api/"):
            raise HTTPException(404)
        candidate = os.path.join(_STATIC_DIR, full_path)
        if os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(_STATIC_DIR, "index.html"))
