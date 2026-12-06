"""Авторизация запросов мини-приложения."""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session
from ..models import Admin
from ..services.common import AppError
from ..telegram_auth import InitDataError, validate_init_data


async def current_admin(request: Request, session: AsyncSession = Depends(get_session)) -> Admin:
    s = get_settings()
    header = request.headers.get("Authorization", "")
    if s.dev_user_id and header == "dev":
        uid, name = s.dev_user_id, ""
    else:
        if not header.startswith("tma "):
            raise AppError("Откройте приложение через Telegram-бота", 401, "no_auth")
        try:
            user = validate_init_data(header[4:], s.bot_token, s.init_data_max_age)
        except InitDataError as e:
            raise AppError(f"Ошибка входа: {e}", 401, "bad_auth") from e
        uid = int(user["id"])
        name = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x)
    admin = await session.get(Admin, uid)
    if admin is None:
        raise AppError(
            f"Нет доступа. Ваш Telegram ID: {uid}. Попросите руководителя прислать вам приглашение.",
            403, "not_admin")
    if name and admin.name != name:
        admin.name = name
        await session.commit()
    return admin


async def owner(admin: Admin = Depends(current_admin)) -> Admin:
    if admin.role != "owner":
        raise AppError("Это может сделать только руководитель", 403, "not_owner")
    return admin
