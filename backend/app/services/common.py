"""Общие функции: сегодняшняя дата, настройки, журнал, уведомления."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import Admin, AuditLog, Setting

WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]
WEEKDAYS_FULL = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MONTHS_GEN = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
              "сентября", "октября", "ноября", "декабря"]
KIND_RU = {"regular": "очередное", "makeup": "отработка", "extra": "внеочередное"}


class AppError(Exception):
    """Ошибка, понятная пользователю (текст показывается в приложении)."""

    def __init__(self, message: str, status: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.message, self.status, self.code = message, status, code


async def get_setting(session: AsyncSession, key: str, default=None):
    row = await session.get(Setting, key)
    return row.value if row else default


async def set_setting(session: AsyncSession, key: str, value) -> None:
    row = await session.get(Setting, key)
    if row:
        row.value = value
    else:
        session.add(Setting(key=key, value=value))


async def get_timezone(session: AsyncSession) -> ZoneInfo:
    tz = await get_setting(session, "timezone", get_settings().timezone)
    try:
        return ZoneInfo(tz)
    except Exception:
        return ZoneInfo("Europe/Moscow")


async def now_local(session: AsyncSession) -> datetime:
    return datetime.now(await get_timezone(session))


async def today(session: AsyncSession) -> date:
    return (await now_local(session)).date()


def default_year(d: date) -> tuple[date, date]:
    start_year = d.year if d.month >= 7 else d.year - 1
    return date(start_year, 9, 1), date(start_year + 1, 5, 31)


async def school_year(session: AsyncSession) -> tuple[date, date]:
    t = await today(session)
    ds, de = default_year(t)
    s = await get_setting(session, "year_start")
    e = await get_setting(session, "year_end")
    return (date.fromisoformat(s) if s else ds, date.fromisoformat(e) if e else de)


async def tracking_start(session: AsyncSession) -> date:
    v = await get_setting(session, "tracking_start")
    if v:
        return date.fromisoformat(v)
    return (await school_year(session))[0]


def fmt_date(d: date, weekday: bool = True) -> str:
    s = f"{d.day} {MONTHS_GEN[d.month - 1]}"
    return f"{WEEKDAYS_FULL[d.weekday()]}, {s}" if weekday else s


async def audit(session: AsyncSession, actor: Admin | None, action: str, text: str,
                class_id: int | None = None, details=None) -> None:
    session.add(AuditLog(
        actor_id=actor.telegram_id if actor else None,
        actor_name=(actor.name if actor else "Система") or "Учитель",
        action=action, class_id=class_id, text=text, details=details,
    ))


async def admins(session: AsyncSession) -> list[Admin]:
    return list((await session.scalars(select(Admin))).all())


# Отправка сообщений учителям. Подключается ботом при запуске; без бота сообщения не отправляются.
Sender = Callable[[int, str], Awaitable[None]]
_sender: Sender | None = None


def set_sender(fn: Sender | None) -> None:
    global _sender
    _sender = fn


async def notify_admins(session: AsyncSession, text: str, exclude: int | None = None) -> None:
    if _sender is None:
        return
    for a in await admins(session):
        if a.telegram_id != exclude:
            try:
                await _sender(a.telegram_id, text)
            except Exception:  # учитель мог заблокировать бота — это не ошибка приложения
                pass


async def commit(session: AsyncSession) -> None:
    """Сохранить изменения и затем разослать накопленные уведомления об изменениях расписания."""
    notes = session.info.pop("notify", [])
    await session.commit()
    if notes and await get_setting(session, "notify_changes", True):
        for text, exclude in notes:
            await notify_admins(session, text, exclude)
