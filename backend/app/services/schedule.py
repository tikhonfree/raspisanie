"""Пересчёт расписания класса: данные из БД → движок → сохранение прогноза."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..engine import Adjustment as EAdj
from ..engine import DateFact, Engine, EngineResult, Rules, SlotFact, StudentInfo, suggest_substitute
from ..models import Adjustment, Admin, DutyDate, DutySlot, Exclusion, Holiday, SchoolClass, Student
from .common import audit, fmt_date, school_year, today, tracking_start

CHANGE_HORIZON_DAYS = 14


@dataclass
class ClassInput:
    cls: SchoolClass
    students: list[Student]
    infos: list[StudentInfo]
    rules: Rules
    duty_dates: list[DutyDate]
    facts: dict[date, DateFact]
    adjustments: list[EAdj]
    timeline: list[date]
    today: date

    @property
    def names(self) -> dict[int, str]:
        return {s.id: s.full_name for s in self.students}


def rules_of(cls: SchoolClass) -> Rules:
    return Rules(
        seats=cls.seats,
        duties_per_absence=cls.duties_per_absence,
        max_consecutive=cls.max_consecutive or None,
        max_debt=cls.max_debt if cls.max_debt is not None else None,
    )


async def class_timeline(session: AsyncSession, cls: SchoolClass) -> list[date]:
    ys, ye = await school_year(session)
    start = max(ys, await tracking_start(session))
    holidays = (await session.scalars(
        select(Holiday).where((Holiday.class_id.is_(None)) | (Holiday.class_id == cls.id))
    )).all()
    weekdays = set(cls.weekdays or [])
    out = []
    d = start
    while d <= ye:
        if d.isoweekday() in weekdays and not any(h.date_from <= d <= h.date_to for h in holidays):
            out.append(d)
        d += timedelta(days=1)
    return out


async def load_input(session: AsyncSession, cls: SchoolClass) -> ClassInput:
    students = list((await session.scalars(
        select(Student).where(Student.class_id == cls.id).order_by(Student.position, Student.id)
    )).all())
    ids = [s.id for s in students]
    excl: dict[int, list[tuple[date, date | None]]] = {}
    adjustments: list[EAdj] = []
    if ids:
        for e in (await session.scalars(select(Exclusion).where(Exclusion.student_id.in_(ids)))).all():
            excl.setdefault(e.student_id, []).append((e.date_from, e.date_to))
        for a in (await session.scalars(
            select(Adjustment).where(Adjustment.student_id.in_(ids)).order_by(Adjustment.id)
        )).all():
            adjustments.append(EAdj(a.effective_date, a.student_id, a.kind, a.delta))
    infos = [
        StudentInfo(s.id, s.position, s.active_from, s.archived_at, tuple(excl.get(s.id, ())))
        for s in students
    ]
    duty_dates = list((await session.scalars(
        select(DutyDate).where(DutyDate.class_id == cls.id).order_by(DutyDate.date)
    )).all())
    facts = {
        dd.date: DateFact(
            dd.date, dd.status, dd.seats,
            [SlotFact(s.planned_student_id, s.planned_kind, s.attendance, s.actual_student_id, s.pinned)
             for s in dd.slots],
            dd.locked,
        )
        for dd in duty_dates
    }
    return ClassInput(cls, students, infos, rules_of(cls), duty_dates, facts, adjustments,
                      await class_timeline(session, cls), await today(session))


def run_engine(inp: ClassInput) -> EngineResult:
    return Engine(inp.infos, inp.rules).run(inp.timeline, inp.facts, inp.adjustments, inp.today)


async def recompute(session: AsyncSession, class_id: int, actor: Admin | None = None,
                    reason: str = "") -> EngineResult | None:
    """Полный пересчёт класса. Прошлое не меняется, будущее перестраивается."""
    cls = await session.get(SchoolClass, class_id, with_for_update=True)
    if cls is None or cls.archived:
        return None
    inp = await load_input(session, cls)
    res = run_engine(inp)
    names = inp.names
    existing = {dd.date: dd for dd in inp.duty_dates}

    for dd in inp.duty_dates:  # типы зачёта прошедших дежурств — для истории и статистики
        kinds = res.past_kinds.get(dd.date)
        if kinds is not None:
            for slot, kind in zip(dd.slots, kinds):
                slot.actual_kind = kind

    changes = []
    for d, seats in sorted(res.future.items()):
        dd = existing.get(d)
        if dd is None:
            dd = DutyDate(class_id=cls.id, date=d)
            session.add(dd)
            dd.slots = []
        old = [s.planned_student_id for s in dd.slots]
        new = [s.student for s in seats]
        if sorted(old) == sorted(new) and len(old) == len(new):
            # те же ученики (возможно, в другом порядке) — это не изменение расписания
            by_student = {s.student: s for s in seats}
            for slot in dd.slots:
                seat = by_student[slot.planned_student_id]
                slot.planned_kind, slot.pinned = seat.kind, seat.pinned
            continue
        dd.slots.clear()
        await session.flush()
        dd.slots.extend(
            DutySlot(seat_no=i, planned_student_id=s.student, planned_kind=s.kind, pinned=s.pinned)
            for i, s in enumerate(seats)
        )
        if old and (d - inp.today).days <= CHANGE_HORIZON_DAYS:
            changes.append((d, old, new))

    for dd in inp.duty_dates:  # даты, которые выпали (каникулы, сменился день недели)
        if dd.date not in res.future and dd.date not in res.past_kinds and dd.status == "planned":
            await session.delete(dd)
    await session.flush()

    if changes:
        lines = [
            f"• {fmt_date(d)}: {', '.join(names.get(i, '?') for i in old)} → "
            f"{', '.join(names.get(i, '?') for i in new)}"
            for d, old, new in changes
        ]
        text = f"Расписание {cls.name} изменилось" + (f" ({reason})" if reason else "") + ":\n" + "\n".join(lines)
        await audit(session, None, "recompute", text, cls.id)
        session.info.setdefault("notify", []).append((text, actor.telegram_id if actor else None))
    return res


async def recompute_all(session: AsyncSession, actor: Admin | None = None, reason: str = "") -> None:
    for cls in (await session.scalars(select(SchoolClass).where(SchoolClass.archived.is_(False)))).all():
        await recompute(session, cls.id, actor, reason)


async def suggest_for_slot(session: AsyncSession, dd: DutyDate, slot: DutySlot) -> int | None:
    """Подобрать замену для отсутствующего на этом месте."""
    cls = await session.get(SchoolClass, dd.class_id)
    inp = await load_input(session, cls)
    present, absent, taken = [], [], set()
    for s in dd.slots:
        taken.update(x for x in (s.planned_student_id, s.actual_student_id) if x)
        if s.attendance == "absent":
            if s.planned_student_id:
                absent.append(s.planned_student_id)
            if s.actual_student_id and s is not slot:
                present.append((s.actual_student_id, "sub"))
        elif s.planned_student_id and s is not slot:
            present.append((s.planned_student_id, s.planned_kind))
    taken.update(u.student_id for u in dd.unavailable)
    return suggest_substitute(inp.infos, inp.rules, inp.timeline, inp.facts, inp.adjustments,
                              dd.date, present, absent, taken)
