"""REST API мини-приложения. Все пути начинаются с /api и требуют авторизации учителя."""

from __future__ import annotations

import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session
from ..models import Adjustment, Admin, AuditLog, Exclusion, Holiday, Invite, SchoolClass, Student
from ..services import attendance as att
from ..services import views
from ..services.common import AppError, audit, commit, get_setting, school_year, set_setting, today, tracking_start
from ..services.schedule import load_input, recompute, recompute_all, run_engine
from .deps import current_admin, owner

router = APIRouter(prefix="/api")
Session = Depends(get_session)
Me = Depends(current_admin)


# ----------------------------------------------------------------------------- схемы
class ClassIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    weekdays: list[int] = Field(min_length=1)
    seats: int = Field(2, ge=1, le=6)
    duties_per_absence: int = Field(2, ge=1, le=3)
    max_consecutive: int | None = Field(None, ge=1, le=10)
    max_debt: int | None = Field(None, ge=0, le=20)
    auto_substitute: bool = True


class ClassPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=40)
    weekdays: list[int] | None = None
    seats: int | None = Field(None, ge=1, le=6)
    duties_per_absence: int | None = Field(None, ge=1, le=3)
    max_consecutive: int | None = Field(None, ge=0, le=10)
    max_debt: int | None = Field(None, ge=-1, le=20)
    auto_substitute: bool | None = None


class NamesIn(BaseModel):
    names: list[str] = Field(min_length=1, max_length=100)


class NameIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)


class OrderIn(BaseModel):
    ids: list[int]


class ExclusionIn(BaseModel):
    date_from: date
    date_to: date | None = None
    reason: str = Field("", max_length=300)


class DebtIn(BaseModel):
    debt: int = Field(ge=0, le=50)
    reason: str = Field("", max_length=300)


class OnboardClass(ClassIn):
    students: list[str] = Field(default_factory=list)
    served: list[int] = Field(default_factory=list)  # индексы учеников, уже дежуривших в круге
    debts: dict[int, int] = Field(default_factory=dict)  # индекс → число отработок


class OnboardIn(BaseModel):
    tracking_start: date | None = None
    classes: list[OnboardClass] = Field(min_length=1, max_length=10)


class SettingsIn(BaseModel):
    timezone: str | None = None
    year_start: date | None = None
    year_end: date | None = None
    remind_eve_time: str | None = Field(None, pattern=r"^\d{2}:\d{2}$")
    remind_mark_time: str | None = Field(None, pattern=r"^\d{2}:\d{2}$")
    notify_changes: bool | None = None
    remind_eve: bool | None = None
    remind_mark: bool | None = None


class HolidayIn(BaseModel):
    date_from: date
    date_to: date
    title: str = Field("", max_length=200)
    class_id: int | None = None


class ReasonIn(BaseModel):
    reason: str = Field("", max_length=300)


class SeatsIn(BaseModel):
    seats: int = Field(ge=1, le=6)


class StudentRef(BaseModel):
    student_id: int | None = None


class CompleteIn(BaseModel):
    all_present: bool = False


class ExportIn(BaseModel):
    format: str = Field(pattern="^(pdf|xlsx)$")
    class_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None


# ----------------------------------------------------------------------------- профиль и настройки
SETTING_DEFAULTS = {"remind_eve_time": "18:00", "remind_mark_time": "15:00", "notify_changes": True,
                    "remind_eve": True, "remind_mark": True}


async def settings_view(session: AsyncSession) -> dict:
    ys, ye = await school_year(session)
    out = {k: await get_setting(session, k, v) for k, v in SETTING_DEFAULTS.items()}
    out.update({
        "timezone": await get_setting(session, "timezone", get_settings().timezone),
        "year_start": ys.isoformat(), "year_end": ye.isoformat(),
        "tracking_start": (await tracking_start(session)).isoformat(),
        "onboarded": bool(await get_setting(session, "onboarded", False)),
    })
    return out


@router.get("/me")
async def me(admin: Admin = Me, session: AsyncSession = Session):
    return {"id": admin.telegram_id, "name": admin.name, "role": admin.role,
            "today": (await today(session)).isoformat(), "settings": await settings_view(session)}


@router.get("/settings")
async def get_settings_ep(admin: Admin = Me, session: AsyncSession = Session):
    return await settings_view(session)


@router.put("/settings")
async def put_settings(body: SettingsIn, admin: Admin = Me, session: AsyncSession = Session):
    data = body.model_dump(exclude_none=True)
    if "timezone" in data:
        from zoneinfo import ZoneInfo
        try:
            ZoneInfo(data["timezone"])
        except Exception as e:
            raise AppError("Неизвестный часовой пояс") from e
    for k, v in data.items():
        await set_setting(session, k, v.isoformat() if isinstance(v, date) else v)
    ys, ye = await school_year(session)
    if ys >= ye:
        raise AppError("Начало учебного года должно быть раньше конца")
    await audit(session, admin, "settings", "Изменены общие настройки")
    if {"timezone", "year_start", "year_end"} & data.keys():
        await recompute_all(session, admin, "изменены даты учебного года")
    await commit(session)
    return await settings_view(session)


# ----------------------------------------------------------------------------- главная и расписание
@router.get("/dashboard")
async def dashboard(admin: Admin = Me, session: AsyncSession = Session):
    return await views.dashboard(session)


@router.get("/schedule")
async def schedule(date_from: date | None = None, date_to: date | None = None, class_id: int | None = None,
                   admin: Admin = Me, session: AsyncSession = Session):
    return await views.schedule(session, date_from, date_to, class_id)


# ----------------------------------------------------------------------------- классы
async def _class(session: AsyncSession, class_id: int) -> SchoolClass:
    cls = await session.get(SchoolClass, class_id)
    if cls is None or cls.archived:
        raise AppError("Класс не найден", 404, "not_found")
    return cls


def _check_weekdays(days: list[int]) -> list[int]:
    days = sorted(set(days))
    if not days or any(d < 1 or d > 7 for d in days):
        raise AppError("Выберите хотя бы один день недели")
    return days


@router.get("/classes")
async def list_classes(admin: Admin = Me, session: AsyncSession = Session):
    return [views.class_dict(c) for c in await views.classes(session)]


@router.post("/classes")
async def create_class(body: ClassIn, admin: Admin = Me, session: AsyncSession = Session):
    cls = SchoolClass(**{**body.model_dump(), "weekdays": _check_weekdays(body.weekdays)})
    session.add(cls)
    await session.flush()
    await audit(session, admin, "class", f"Добавлен класс {cls.name}", cls.id)
    await recompute(session, cls.id, admin)
    await commit(session)
    return views.class_dict(cls)


@router.put("/classes/{class_id}")
async def update_class(class_id: int, body: ClassPatch, admin: Admin = Me, session: AsyncSession = Session):
    cls = await _class(session, class_id)
    data = body.model_dump(exclude_unset=True)
    if "weekdays" in data:
        data["weekdays"] = _check_weekdays(data["weekdays"] or [])
    if data.get("max_consecutive") == 0:
        data["max_consecutive"] = None
    if data.get("max_debt") == -1:
        data["max_debt"] = None
    for k, v in data.items():
        setattr(cls, k, v)
    await session.flush()
    await audit(session, admin, "class", f"Изменены правила класса {cls.name}", cls.id, data)
    await recompute(session, cls.id, admin, "изменены правила класса")
    await commit(session)
    return views.class_dict(cls)


@router.delete("/classes/{class_id}")
async def delete_class(class_id: int, admin: Admin = Me, session: AsyncSession = Session):
    cls = await _class(session, class_id)
    cls.archived = True
    await audit(session, admin, "class", f"Класс {cls.name} убран в архив", cls.id)
    await commit(session)
    return {"ok": True}


# ----------------------------------------------------------------------------- ученики
async def _student(session: AsyncSession, student_id: int) -> Student:
    st = await session.get(Student, student_id)
    if st is None or st.archived_at is not None:
        raise AppError("Ученик не найден", 404, "not_found")
    return st


def _clean_names(names: list[str]) -> list[str]:
    out = []
    for n in names:
        n = " ".join(n.replace("\t", " ").split()).strip(" .,;-0123456789)")
        if n and n not in out:
            out.append(n[:200])
    return out


@router.get("/classes/{class_id}/students")
async def list_students(class_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await views.students_view(session, await _class(session, class_id))


@router.post("/classes/{class_id}/students")
async def add_students(class_id: int, body: NamesIn, admin: Admin = Me, session: AsyncSession = Session):
    cls = await _class(session, class_id)
    existing = (await session.scalars(
        select(Student).where(Student.class_id == cls.id, Student.archived_at.is_(None)))).all()
    have = {s.full_name.lower() for s in existing}
    pos = max((s.position for s in existing), default=-1) + 1
    t = await today(session)
    started = await get_setting(session, "onboarded", False)
    added, skipped = [], []
    for n in _clean_names(body.names):
        if n.lower() in have:
            skipped.append(n)
            continue
        session.add(Student(class_id=cls.id, full_name=n, position=pos, active_from=t if started else None))
        have.add(n.lower())
        added.append(n)
        pos += 1
    await session.flush()
    if added:
        await audit(session, admin, "students", f"{cls.name}: добавлены ученики ({len(added)}): {', '.join(added)}", cls.id)
        await recompute(session, cls.id, admin, "добавлены ученики")
    await commit(session)
    return {"added": added, "skipped": skipped}


@router.put("/classes/{class_id}/order")
async def reorder(class_id: int, body: OrderIn, admin: Admin = Me, session: AsyncSession = Session):
    cls = await _class(session, class_id)
    students = {s.id: s for s in (await session.scalars(
        select(Student).where(Student.class_id == cls.id, Student.archived_at.is_(None)))).all()}
    if set(body.ids) != set(students):
        raise AppError("Список учеников изменился, обновите страницу")
    for i, sid in enumerate(body.ids):
        students[sid].position = i
    await session.flush()
    await audit(session, admin, "order", f"{cls.name}: изменён порядок очереди", cls.id)
    await recompute(session, cls.id, admin, "изменён порядок очереди")
    await commit(session)
    return {"ok": True}


@router.put("/students/{student_id}")
async def rename_student(student_id: int, body: NameIn, admin: Admin = Me, session: AsyncSession = Session):
    st = await _student(session, student_id)
    old, st.full_name = st.full_name, " ".join(body.full_name.split())
    await audit(session, admin, "rename", f"ФИО изменено: {old} → {st.full_name}", st.class_id)
    await commit(session)
    return {"ok": True}


@router.delete("/students/{student_id}")
async def remove_student(student_id: int, admin: Admin = Me, session: AsyncSession = Session):
    st = await _student(session, student_id)
    st.archived_at = await today(session)
    await session.flush()
    await audit(session, admin, "remove", f"{st.full_name} убран(а) из класса (история сохранена)", st.class_id)
    await recompute(session, st.class_id, admin, "ученик убран из класса")
    await commit(session)
    return {"ok": True}


@router.post("/students/{student_id}/exclusions")
async def add_exclusion(student_id: int, body: ExclusionIn, admin: Admin = Me, session: AsyncSession = Session):
    st = await _student(session, student_id)
    if body.date_to and body.date_to < body.date_from:
        raise AppError("Дата окончания раньше даты начала")
    session.add(Exclusion(student_id=st.id, date_from=body.date_from, date_to=body.date_to, reason=body.reason))
    await session.flush()
    until = f"по {body.date_to.strftime('%d.%m.%Y')}" if body.date_to else "до отмены"
    await audit(session, admin, "exclude",
                f"{st.full_name} временно исключён(а) с {body.date_from.strftime('%d.%m.%Y')} {until}"
                + (f" ({body.reason})" if body.reason else ""), st.class_id)
    await recompute(session, st.class_id, admin, "временное исключение")
    await commit(session)
    return {"ok": True}


@router.delete("/exclusions/{exclusion_id}")
async def end_exclusion(exclusion_id: int, admin: Admin = Me, session: AsyncSession = Session):
    e = await session.get(Exclusion, exclusion_id)
    if e is None:
        raise AppError("Не найдено", 404, "not_found")
    st = await session.get(Student, e.student_id)
    t = await today(session)
    if e.date_from >= t:
        await session.delete(e)
    else:
        e.date_to = t - timedelta(days=1)
    await session.flush()
    await audit(session, admin, "include", f"{st.full_name} снова в очереди", st.class_id)
    await recompute(session, st.class_id, admin, "ученик вернулся в очередь")
    await commit(session)
    return {"ok": True}


@router.put("/students/{student_id}/debt")
async def set_debt(student_id: int, body: DebtIn, admin: Admin = Me, session: AsyncSession = Session):
    st = await _student(session, student_id)
    cls = await _class(session, st.class_id)
    current = run_engine(await load_input(session, cls)).debt.get(st.id, 0)
    delta = body.debt - current
    if delta:
        session.add(Adjustment(student_id=st.id, effective_date=await today(session), kind="debt", delta=delta,
                               reason=body.reason, author_id=admin.telegram_id))
        await session.flush()
        await audit(session, admin, "debt", f"{st.full_name}: долг изменён вручную {current} → {body.debt}"
                    + (f" ({body.reason})" if body.reason else ""), cls.id)
        await recompute(session, cls.id, admin, "изменён долг")
    await commit(session)
    return {"ok": True}


# ----------------------------------------------------------------------------- мастер первой настройки
@router.post("/onboarding")
async def onboarding(body: OnboardIn, admin: Admin = Me, session: AsyncSession = Session):
    if await views.classes(session):
        raise AppError("Первая настройка уже пройдена. Чтобы начать заново, сбросьте данные в настройках")
    t = await today(session)
    start = body.tracking_start or t
    await set_setting(session, "tracking_start", start.isoformat())
    for c in body.classes:
        cls = SchoolClass(**{**c.model_dump(exclude={"students", "served", "debts"}),
                             "weekdays": _check_weekdays(c.weekdays)})
        session.add(cls)
        await session.flush()
        names = _clean_names(c.students)
        studs = [Student(class_id=cls.id, full_name=n, position=i) for i, n in enumerate(names)]
        session.add_all(studs)
        await session.flush()
        for i in c.served:
            if 0 <= i < len(studs):
                session.add(Adjustment(student_id=studs[i].id, effective_date=start, kind="served", delta=1,
                                       reason="первая настройка", author_id=admin.telegram_id))
        for i, n in c.debts.items():
            if 0 <= int(i) < len(studs) and n > 0:
                session.add(Adjustment(student_id=studs[int(i)].id, effective_date=start, kind="debt", delta=n,
                                       reason="первая настройка", author_id=admin.telegram_id))
        await audit(session, admin, "onboarding",
                    f"Класс {cls.name}: {len(studs)} учеников, уже дежурили {len(c.served)}", cls.id)
    await set_setting(session, "onboarded", True)
    await session.flush()
    await recompute_all(session, admin)
    await commit(session)
    return {"ok": True}


# ----------------------------------------------------------------------------- каникулы
@router.get("/holidays")
async def list_holidays(admin: Admin = Me, session: AsyncSession = Session):
    rows = (await session.scalars(select(Holiday).order_by(Holiday.date_from))).all()
    return [{"id": h.id, "date_from": h.date_from.isoformat(), "date_to": h.date_to.isoformat(),
             "title": h.title, "class_id": h.class_id} for h in rows]


@router.post("/holidays")
async def add_holiday(body: HolidayIn, admin: Admin = Me, session: AsyncSession = Session):
    if body.date_to < body.date_from:
        raise AppError("Дата окончания раньше даты начала")
    session.add(Holiday(**body.model_dump()))
    await session.flush()
    await audit(session, admin, "holiday", f"Добавлен период без дежурств: {body.title or 'без названия'} "
                f"({body.date_from.strftime('%d.%m')}–{body.date_to.strftime('%d.%m.%Y')})")
    await recompute_all(session, admin, "каникулы")
    await commit(session)
    return {"ok": True}


@router.post("/holidays/preset")
async def holiday_preset(admin: Admin = Me, session: AsyncSession = Session):
    """Типовые каникулы и праздники учебного года (примерные — учитель проверяет даты)."""
    ys, _ = await school_year(session)
    y = ys.year
    preset = [
        (date(y, 10, 26), date(y, 11, 4), "Осенние каникулы"),
        (date(y, 12, 29), date(y + 1, 1, 11), "Зимние каникулы"),
        (date(y + 1, 2, 23), date(y + 1, 2, 23), "День защитника Отечества"),
        (date(y + 1, 3, 8), date(y + 1, 3, 9), "Международный женский день"),
        (date(y + 1, 3, 23), date(y + 1, 3, 31), "Весенние каникулы"),
        (date(y + 1, 5, 1), date(y + 1, 5, 1), "Праздник Весны и Труда"),
        (date(y + 1, 5, 9), date(y + 1, 5, 11), "День Победы"),
    ]
    have = {(h.date_from, h.date_to) for h in (await session.scalars(select(Holiday))).all()}
    for a, b, title in preset:
        if (a, b) not in have:
            session.add(Holiday(date_from=a, date_to=b, title=title))
    await session.flush()
    await audit(session, admin, "holiday", "Добавлены типовые каникулы и праздники")
    await recompute_all(session, admin, "каникулы")
    await commit(session)
    return {"ok": True}


@router.delete("/holidays/{holiday_id}")
async def delete_holiday(holiday_id: int, admin: Admin = Me, session: AsyncSession = Session):
    h = await session.get(Holiday, holiday_id)
    if h is None:
        raise AppError("Не найдено", 404, "not_found")
    await session.delete(h)
    await session.flush()
    await audit(session, admin, "holiday", f"Удалён период без дежурств: {h.title}")
    await recompute_all(session, admin, "каникулы")
    await commit(session)
    return {"ok": True}


# ----------------------------------------------------------------------------- дежурства и отметки
async def _done(session: AsyncSession, dd) -> dict:
    await commit(session)
    return await views.date_view(session, dd)


@router.post("/dates/{date_id}/complete")
async def complete(date_id: int, body: CompleteIn, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.complete(session, admin, date_id, body.all_present))


@router.post("/dates/{date_id}/reopen")
async def reopen(date_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.reopen(session, admin, date_id))


@router.post("/dates/{date_id}/cancel")
async def cancel(date_id: int, body: ReasonIn, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.cancel(session, admin, date_id, body.reason))


@router.post("/dates/{date_id}/restore")
async def restore(date_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.restore(session, admin, date_id))


@router.put("/dates/{date_id}/seats")
async def seats(date_id: int, body: SeatsIn, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.set_seats(session, admin, date_id, body.seats))


@router.post("/slots/{slot_id}/present")
async def present(slot_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.mark_present(session, admin, slot_id))


@router.post("/slots/{slot_id}/absent")
async def absent(slot_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.mark_absent(session, admin, slot_id))


@router.post("/slots/{slot_id}/unavailable")
async def unavailable(slot_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.substitute_unavailable(session, admin, slot_id))


@router.put("/slots/{slot_id}/substitute")
async def substitute(slot_id: int, body: StudentRef, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.set_substitute(session, admin, slot_id, body.student_id))


@router.put("/slots/{slot_id}/pin")
async def pin(slot_id: int, body: StudentRef, admin: Admin = Me, session: AsyncSession = Session):
    if body.student_id is None:
        raise AppError("Выберите ученика")
    return await _done(session, await att.pin(session, admin, slot_id, body.student_id))


@router.delete("/slots/{slot_id}/pin")
async def unpin(slot_id: int, admin: Admin = Me, session: AsyncSession = Session):
    return await _done(session, await att.unpin(session, admin, slot_id))


# ----------------------------------------------------------------------------- история
@router.get("/history")
async def history(class_id: int | None = None, before_id: int | None = None, limit: int = 50,
                  admin: Admin = Me, session: AsyncSession = Session):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(max(limit, 1), 200))
    if class_id:
        q = q.where(AuditLog.class_id == class_id)
    if before_id:
        q = q.where(AuditLog.id < before_id)
    return [{"id": r.id, "created_at": r.created_at.isoformat(), "actor": r.actor_name, "action": r.action,
             "class_id": r.class_id, "text": r.text} for r in (await session.scalars(q)).all()]


# ----------------------------------------------------------------------------- доступ
@router.get("/admins")
async def list_admins(admin: Admin = Me, session: AsyncSession = Session):
    rows = (await session.scalars(select(Admin).order_by(Admin.created_at))).all()
    return [{"id": a.telegram_id, "name": a.name, "role": a.role, "me": a.telegram_id == admin.telegram_id}
            for a in rows]


@router.post("/invites")
async def create_invite(admin: Admin = Depends(owner), session: AsyncSession = Session):
    code = secrets.token_urlsafe(9)
    session.add(Invite(code=code, created_by=admin.telegram_id,
                       expires_at=datetime.now(timezone.utc) + timedelta(hours=48)))
    await commit(session)
    from ..bot import bot_username
    username = await bot_username()
    return {"code": code, "link": f"https://t.me/{username}?start=inv_{code}" if username else f"inv_{code}"}


@router.delete("/admins/{telegram_id}")
async def remove_admin(telegram_id: int, admin: Admin = Depends(owner), session: AsyncSession = Session):
    target = await session.get(Admin, telegram_id)
    if target is None:
        raise AppError("Не найдено", 404, "not_found")
    if target.role == "owner":
        raise AppError("Руководителя удалить нельзя (он задаётся при установке)")
    await session.delete(target)
    await audit(session, admin, "access", f"Помощник {target.name or target.telegram_id} лишён доступа")
    await commit(session)
    return {"ok": True}


# ----------------------------------------------------------------------------- экспорт
@router.post("/export")
async def export(body: ExportIn, admin: Admin = Me, session: AsyncSession = Session):
    from ..bot import send_document
    from ..services.export import build_export

    filename, data = await build_export(session, body.format, body.class_id, body.date_from, body.date_to)
    ok = await send_document(admin.telegram_id, filename, data)
    if not ok:
        raise AppError("Не удалось отправить файл: бот не запущен или вы не начали с ним диалог")
    return {"ok": True, "filename": filename}


# ----------------------------------------------------------------------------- сброс данных
class ResetIn(BaseModel):
    confirm: str


@router.post("/reset")
async def reset_all(body: ResetIn, admin: Admin = Depends(owner), session: AsyncSession = Session):
    """Удалить классы, учеников, расписание и каникулы, чтобы пройти первую настройку заново."""
    if body.confirm != "УДАЛИТЬ":
        raise AppError("Для подтверждения введите слово УДАЛИТЬ")
    from sqlalchemy import delete

    from ..models import DutyDate, DutySlot, DutyUnavailable, Setting, SentNotification

    for model in (DutyUnavailable, DutySlot, DutyDate, Adjustment, Exclusion, Student, Holiday, SchoolClass,
                  SentNotification):
        await session.execute(delete(model))
    await session.execute(delete(Setting).where(Setting.key.in_(["onboarded", "tracking_start"])))
    await audit(session, admin, "reset", "Все классы, ученики и расписание удалены (сброс)")
    await commit(session)
    return {"ok": True}
