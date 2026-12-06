"""Точка входа: API, раздача мини-приложения и запуск бота."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db
from .api.routes import router
from .config import get_settings
from .models import Admin
from .services.common import AppError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("app")


async def ensure_owners() -> None:
    """Руководители из ADMIN_IDS получают доступ при каждом запуске."""
    ids = get_settings().admin_id_list
    async with db.SessionLocal() as session:
        for uid in ids:
            a = await session.get(Admin, uid)
            if a is None:
                session.add(Admin(telegram_id=uid, role="owner"))
            elif a.role != "owner":
                a.role = "owner"
        await session.commit()
    if not ids:
        log.warning("ADMIN_IDS пуст — никто не сможет войти в приложение")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await ensure_owners()
    task = None
    if get_settings().run_bot:
        from .bot import run_bot

        task = asyncio.create_task(run_bot())
    yield
    if task:
        task.cancel()


app = FastAPI(title="График дежурств", lifespan=lifespan, docs_url=None, redoc_url=None)
app.include_router(router)


@app.exception_handler(AppError)
async def app_error(_: Request, e: AppError):
    return JSONResponse({"error": {"code": e.code, "message": e.message}}, status_code=e.status)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, e: RequestValidationError):
    return JSONResponse({"error": {"code": "validation", "message": "Проверьте введённые данные",
                                   "details": [str(x.get("msg")) for x in e.errors()]}}, status_code=422)


@app.get("/health")
async def health():
    return {"ok": True}


static = get_settings().static_dir
if os.path.isdir(static):
    assets = os.path.join(static, "assets")
    if os.path.isdir(assets):
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        file = os.path.join(static, path)
        if path and os.path.isfile(file) and os.path.realpath(file).startswith(os.path.realpath(static)):
            return FileResponse(file)
        return FileResponse(os.path.join(static, "index.html"), headers={"Cache-Control": "no-cache"})
