"""Отметка посещаемости, автозамена, отмена дежурства, ручные назначения."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Admin, DutyDate, DutySlot, DutyUnavailable, SchoolClass, Student
from .common import AppError, audit, fmt_date, today
from .schedule import recompute, suggest_for_slot


async def _date_and_class(session: AsyncSession, duty_date_id: int) -> tuple[DutyDate, SchoolClass]:
    dd = await session.get(DutyDate, duty_date_id)
    if dd is None:
        raise AppError("Дежурство не найдено", 404, "not_found")
    return dd, await session.get(SchoolClass, dd.class_id)


async def _slot(session: AsyncSession, slot_id: int) -> tuple[DutySlot, DutyDate, SchoolClass]:
    slot = await session.get(DutySlot, slot_id)
    if slot is None:
        raise AppError("Место не найдено", 404, "not_found")
    dd, cls = await _date_and_class(session, slot.duty_date_id)
    return slot, dd, cls


async def _ensure_markable(session: AsyncSession, dd: DutyDate) -> None:
    if dd.date > await today(session):
        raise AppError("Отмечать посещаемость можно в день дежурства или позже")
    if dd.status == "cancelled":
        raise AppError("Дежурство отменено. Сначала верните его")


async def _name(session: AsyncSession, sid: int | None) -> str:
    if not sid:
        return "—"
    st = await session.get(Student, sid)
    return st.full_name if st else "—"


async def _check_student(session: AsyncSession, cls: SchoolClass, sid: int) -> Student:
    st = await session.get(Student, sid)
    if st is None or st.class_id != cls.id or st.archived_at is not None:
        raise AppError("Ученик не найден в этом классе")
    return st


async def mark_present(session: AsyncSession, actor: Admin, slot_id: int) -> DutyDate:
    slot, dd, cls = await _slot(session, slot_id)
    await _ensure_markable(session, dd)
    slot.attendance = "present"
    slot.actual_student_id = slot.planned_student_id
    await session.flush()
    await recompute(session, cls.id, actor)
    return dd


async def mark_absent(session: AsyncSession, actor: Admin, slot_id: int) -> DutyDate:
    slot, dd, cls = await _slot(session, slot_id)
    await _ensure_markable(session, dd)
    slot.attendance = "absent"
    slot.actual_student_id = None
    await session.flush()
    sub = await suggest_for_slot(session, dd, slot) if cls.auto_substitute else None
    slot.actual_student_id = sub
    await session.flush()
    await audit(session, actor, "absent",
                f"{cls.name} · {fmt_date(dd.date)}: {await _name(session, slot.planned_student_id)} не пришёл"
                + (f", заменил(а) {await _name(session, sub)} (автоматически)" if sub else ""), cls.id)
    await recompute(session, cls.id, actor)
    return dd


async def set_substitute(session: AsyncSession, actor: Admin, slot_id: int, student_id: int | None) -> DutyDate:
    slot, dd, cls = await _slot(session, slot_id)
    await _ensure_markable(session, dd)
    if slot.attendance != "absent":
        raise AppError("Сначала отметьте, что назначенный ученик не пришёл")
    if student_id is not None:
        await _check_student(session, cls, student_id)
        busy = {s.planned_student_id for s in dd.slots if s.attendance != "absent"} | {
            s.actual_student_id for s in dd.slots if s is not slot}
        if student_id in busy or student_id == slot.planned_student_id:
            raise AppError("Этот ученик уже стоит на дежурстве в этот день")
    slot.actual_student_id = student_id
    await session.flush()
    await audit(session, actor, "substitute",
                f"{cls.name} · {fmt_date(dd.date)}: вместо {await _name(session, slot.planned_student_id)} "
                f"дежурил(а) {await _name(session, student_id)} (выбрано вручную)", cls.id)
    await recompute(session, cls.id, actor)
    return dd


async def substitute_unavailable(session: AsyncSession, actor: Admin, slot_id: int) -> DutyDate:
    """Предложенной замены тоже нет в школе — берём следующего. Штрафа ей нет."""
    slot, dd, cls = await _slot(session, slot_id)
    await _ensure_markable(session, dd)
    if slot.attendance != "absent" or not slot.actual_student_id:
        raise AppError("Для этого места замена не назначена")
    gone = slot.actual_student_id
    dd.unavailable.append(DutyUnavailable(duty_date_id=dd.id, student_id=gone))
    slot.actual_student_id = None
    await session.flush()
    slot.actual_student_id = await suggest_for_slot(session, dd, slot)
    await session.flush()
    await audit(session, actor, "unavailable",
                f"{cls.name} · {fmt_date(dd.date)}: {await _name(session, gone)} тоже нет в школе"
                + (f", замена — {await _name(session, slot.actual_student_id)}" if slot.actual_student_id
                   else ", свободных учеников не осталось"), cls.id)
    await recompute(session, cls.id, actor)
    return dd


async def complete(session: AsyncSession, actor: Admin, duty_date_id: int, all_present: bool = False) -> DutyDate:
    dd, cls = await _date_and_class(session, duty_date_id)
    await _ensure_markable(session, dd)
    for s in dd.slots:
        if all_present or s.attendance == "pending":
            s.attendance = "present"
            s.actual_student_id = s.planned_student_id
    dd.status = "done"
    await session.flush()
    absent = [s for s in dd.slots if s.attendance == "absent"]
    text = f"{cls.name} · {fmt_date(dd.date)}: " + (
        "все пришли" if not absent else f"отмечено, не пришли: {len(absent)}")
    await audit(session, actor, "complete", text, cls.id)
    await recompute(session, cls.id, actor)
    return dd


async def reopen(session: AsyncSession, actor: Admin, duty_date_id: int) -> DutyDate:
    """Вернуть дежурство к отметке (исправить ошибку)."""
    dd, cls = await _date_and_class(session, duty_date_id)
    dd.status = "planned"
    await audit(session, actor, "reopen", f"{cls.name} · {fmt_date(dd.date)}: отметка открыта для исправления", cls.id)
    await session.flush()
    await recompute(session, cls.id, actor)
    return dd


async def cancel(session: AsyncSession, actor: Admin, duty_date_id: int, reason: str) -> DutyDate:
    dd, cls = await _date_and_class(session, duty_date_id)
    if dd.status == "done":
        raise AppError("Дежурство уже проведено")
    dd.status = "cancelled"
    dd.cancel_reason = reason[:300]
    for s in dd.slots:
        s.attendance = "pending"
        s.actual_student_id = None
    await session.flush()
    await audit(session, actor, "cancel",
                f"{cls.name} · {fmt_date(dd.date)}: дежурство отменено" + (f" ({reason})" if reason else ""), cls.id)
    await recompute(session, cls.id, actor, "дежурство отменено")
    return dd


async def restore(session: AsyncSession, actor: Admin, duty_date_id: int) -> DutyDate:
    dd, cls = await _date_and_class(session, duty_date_id)
    dd.status = "planned"
    dd.cancel_reason = ""
    await session.flush()
    await audit(session, actor, "restore", f"{cls.name} · {fmt_date(dd.date)}: дежурство возвращено", cls.id)
    await recompute(session, cls.id, actor)
    return dd


async def set_seats(session: AsyncSession, actor: Admin, duty_date_id: int, seats: int | None) -> DutyDate:
    dd, cls = await _date_and_class(session, duty_date_id)
    if dd.date < await today(session) or dd.status != "planned":
        raise AppError("Число дежурных меняется только у будущих дежурств")
    if seats is not None and not 1 <= seats <= 6:
        raise AppError("Дежурных может быть от 1 до 6")
    dd.seats = seats if seats != cls.seats else None
    await session.flush()
    await audit(session, actor, "seats", f"{cls.name} · {fmt_date(dd.date)}: дежурных — {seats or cls.seats}", cls.id)
    await recompute(session, cls.id, actor)
    return dd


async def pin(session: AsyncSession, actor: Admin, slot_id: int, student_id: int) -> DutyDate:
    """Поставить на будущее место конкретного ученика (закрепление)."""
    slot, dd, cls = await _slot(session, slot_id)
    if dd.date < await today(session) or dd.status != "planned" or slot.attendance != "pending":
        raise AppError("Заменить можно только в будущем или сегодняшнем неотмеченном дежурстве")
    st = await _check_student(session, cls, student_id)
    if any(s.planned_student_id == student_id for s in dd.slots if s is not slot):
        raise AppError(f"{st.full_name} уже стоит на эту дату")
    old = slot.planned_student_id
    slot.planned_student_id = student_id
    slot.pinned = True
    await session.flush()
    await audit(session, actor, "pin",
                f"{cls.name} · {fmt_date(dd.date)}: {await _name(session, old)} → {st.full_name} (вручную)", cls.id)
    await recompute(session, cls.id, actor, "ручное назначение")
    return dd


async def unpin(session: AsyncSession, actor: Admin, slot_id: int) -> DutyDate:
    slot, dd, cls = await _slot(session, slot_id)
    slot.pinned = False
    await session.flush()
    await audit(session, actor, "unpin", f"{cls.name} · {fmt_date(dd.date)}: ручное назначение снято", cls.id)
    await recompute(session, cls.id, actor)
    return dd
