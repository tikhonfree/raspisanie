"""Telegram-бот: открытие мини-приложения, приглашения помощников, напоминания."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)
from sqlalchemy import select

from . import db
from .config import get_settings
from .models import Admin, DutyDate, Invite, SchoolClass, SentNotification, Student
from .services import attendance as att
from .services.common import (
    KIND_RU,
    AppError,
    commit,
    fmt_date,
    get_setting,
    now_local,
    set_sender,
)

log = logging.getLogger("bot")
router = Router()
_bot: Bot | None = None
_username: str | None = None


def open_button(text: str = "📋 Открыть график") -> InlineKeyboardMarkup | None:
    url = get_settings().webapp_url
    if not url:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, web_app=WebAppInfo(url=url))]])


async def bot_username() -> str | None:
    return _username


async def send_text(chat_id: int, text: str, markup=None) -> None:
    if _bot:
        await _bot.send_message(chat_id, text, reply_markup=markup)


async def send_document(chat_id: int, filename: str, data: bytes) -> bool:
    if not _bot:
        return False
    try:
        await _bot.send_document(chat_id, BufferedInputFile(data, filename), caption="Готово ✅")
        return True
    except Exception:
        log.exception("send_document")
        return False


# ----------------------------------------------------------------------------- команды
@router.message(CommandStart())
async def start(message: Message, command: CommandObject):
    uid = message.from_user.id
    name = message.from_user.full_name
    async with db.SessionLocal() as session:
        arg = (command.args or "").strip()
        if arg.startswith("inv_"):
            inv = await session.get(Invite, arg[4:])
            now = datetime.now(timezone.utc)
            exp = inv.expires_at if inv else None
            if exp is not None and exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if not inv or inv.used_by or exp < now:
                await message.answer("Приглашение недействительно или уже использовано. Попросите новое.")
                return
            if not await session.get(Admin, uid):
                session.add(Admin(telegram_id=uid, name=name, role="assistant"))
            inv.used_by, inv.used_at = uid, now
            await commit(session)
            await message.answer("Готово! Теперь у вас есть доступ к графику дежурств 🎉",
                                 reply_markup=open_button())
            for a in (await session.scalars(select(Admin).where(Admin.telegram_id != uid))).all():
                try:
                    await send_text(a.telegram_id, f"👤 {name} принял(а) приглашение и стал(а) помощником.")
                except Exception:
                    pass
            return
        admin = await session.get(Admin, uid)
    if not admin:
        await message.answer(
            f"Здравствуйте! Это бот графика дежурств.\n\nУ вас пока нет доступа. Ваш Telegram ID: <code>{uid}</code>\n"
            "Попросите руководителя прислать вам приглашение.")
        return
    markup = open_button()
    text = "Здравствуйте! 👋\nНажмите кнопку, чтобы открыть график дежурств."
    if not markup:
        text += "\n\n⚠️ Адрес приложения не настроен (WEBAPP_URL)."
    await message.answer(text + "\n\nКоманды:\n/today — кто дежурит сегодня и завтра\n/id — ваш Telegram ID",
                         reply_markup=markup)


@router.message(Command("id"))
async def my_id(message: Message):
    await message.answer(f"Ваш Telegram ID: <code>{message.from_user.id}</code>")


async def _is_admin(uid: int) -> bool:
    async with db.SessionLocal() as session:
        return await session.get(Admin, uid) is not None


def _people_line(dd: DutyDate, names: dict[int, str]) -> str:
    out = []
    for s in dd.slots:
        n = names.get(s.planned_student_id, "?")
        out.append(f"{n} ({KIND_RU.get(s.planned_kind, '')})" if s.planned_kind == "makeup" else n)
    return ", ".join(out) or "никого"


@router.message(Command("today"))
async def today_cmd(message: Message):
    if not await _is_admin(message.from_user.id):
        await message.answer("Нет доступа.")
        return
    async with db.SessionLocal() as session:
        t = (await now_local(session)).date()
        names = {s.id: s.full_name for s in (await session.scalars(select(Student))).all()}
        classes = {c.id: c for c in (await session.scalars(select(SchoolClass))).all()}
        rows = (await session.scalars(
            select(DutyDate).where(DutyDate.date >= t, DutyDate.date <= t + timedelta(days=1))
            .order_by(DutyDate.date))).all()
    lines = [f"<b>{'Сегодня' if dd.date == t else 'Завтра'}, {classes[dd.class_id].name}</b>: "
             f"{'отменено' if dd.status == 'cancelled' else _people_line(dd, names)}"
             for dd in rows if dd.class_id in classes and not classes[dd.class_id].archived]
    await message.answer("\n".join(lines) or "Сегодня и завтра дежурств нет.", reply_markup=open_button())


@router.callback_query(F.data.startswith("allok:"))
async def all_present_cb(cb: CallbackQuery):
    if not await _is_admin(cb.from_user.id):
        await cb.answer("Нет доступа", show_alert=True)
        return
    date_id = int(cb.data.split(":")[1])
    async with db.SessionLocal() as session:
        admin = await session.get(Admin, cb.from_user.id)
        try:
            dd = await att.complete(session, admin, date_id, all_present=True)
            await commit(session)
        except AppError as e:
            await cb.answer(e.message, show_alert=True)
            return
    await cb.answer("Отмечено ✅")
    await cb.message.edit_text(cb.message.html_text + f"\n\n✅ Отмечено: все пришли ({fmt_date(dd.date, False)})")


# ----------------------------------------------------------------------------- напоминания
async def _once(session, key: str) -> bool:
    """True, если уведомление с таким ключом ещё не отправлялось (и сразу помечает его)."""
    if await session.get(SentNotification, key):
        return False
    session.add(SentNotification(key=key))
    await session.commit()
    return True


def _due(now: datetime, hhmm: str) -> bool:
    h, m = (int(x) for x in hhmm.split(":"))
    return (now.hour, now.minute) >= (h, m)


async def check_reminders() -> None:
    async with db.SessionLocal() as session:
        now = await now_local(session)
        t = now.date()
        eve_time = await get_setting(session, "remind_eve_time", "18:00")
        mark_time = await get_setting(session, "remind_mark_time", "15:00")
        eve_on = await get_setting(session, "remind_eve", True)
        mark_on = await get_setting(session, "remind_mark", True)
        admins = (await session.scalars(select(Admin))).all()
        names = {s.id: s.full_name for s in (await session.scalars(select(Student))).all()}
        classes = {c.id: c for c in (await session.scalars(
            select(SchoolClass).where(SchoolClass.archived.is_(False)))).all()}
        rows = (await session.scalars(select(DutyDate).where(
            DutyDate.date >= t - timedelta(days=1), DutyDate.date <= t + timedelta(days=1),
            DutyDate.status == "planned"))).all()
        for dd in rows:
            cls = classes.get(dd.class_id)
            if not cls:
                continue
            msgs = []
            if eve_on and dd.date == t + timedelta(days=1) and _due(now, eve_time) and await _once(session, f"eve:{dd.id}"):
                dd.locked = True  # после напоминания состав не меняется молча
                await session.commit()
                msgs.append((f"📅 Завтра, {fmt_date(dd.date)}, дежурит <b>{cls.name}</b>:\n{_people_line(dd, names)}",
                             open_button()))
            mark_markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Все пришли", callback_data=f"allok:{dd.id}")],
                *(open_button("Отметить в приложении").inline_keyboard if open_button() else []),
            ])
            if mark_on and dd.date == t and _due(now, mark_time) and await _once(session, f"mark:{dd.id}"):
                msgs.append((f"✍️ Отметьте дежурство <b>{cls.name}</b> за сегодня:\n{_people_line(dd, names)}",
                             mark_markup))
            if mark_on and dd.date == t - timedelta(days=1) and _due(now, mark_time) and await _once(session, f"mark2:{dd.id}"):
                msgs.append((f"⏰ Не отмечено дежурство <b>{cls.name}</b> за вчера, {fmt_date(dd.date, False)}:\n"
                             f"{_people_line(dd, names)}", mark_markup))
            for text, markup in msgs:
                for a in admins:
                    try:
                        await send_text(a.telegram_id, text, markup)
                    except Exception:
                        log.warning("не удалось отправить сообщение %s", a.telegram_id)


async def reminders_loop() -> None:
    while True:
        try:
            await check_reminders()
        except Exception:
            log.exception("reminders")
        await asyncio.sleep(30)


# ----------------------------------------------------------------------------- запуск
async def run_bot() -> None:
    global _bot, _username
    s = get_settings()
    if not s.bot_token:
        log.warning("BOT_TOKEN не задан — бот не запущен")
        return
    _bot = Bot(s.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher()
    dp.include_router(router)
    for attempt in range(1000):
        try:
            me = await _bot.get_me()
            _username = me.username
            await _bot.delete_webhook(drop_pending_updates=False)
            await _bot.set_my_commands([
                BotCommand(command="start", description="Открыть график"),
                BotCommand(command="today", description="Кто дежурит сегодня и завтра"),
                BotCommand(command="id", description="Мой Telegram ID"),
            ])
            if s.webapp_url:
                await _bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
                    text="График", web_app=WebAppInfo(url=s.webapp_url)))
            break
        except Exception:
            log.exception("Не удалось подключиться к Telegram, повтор через 10 секунд")
            await asyncio.sleep(10)

    async def sender(chat_id: int, text: str) -> None:
        await send_text(chat_id, text, open_button())

    set_sender(sender)
    asyncio.create_task(reminders_loop())
    log.info("Бот @%s запущен", _username)
    await dp.start_polling(_bot, handle_signals=False)
