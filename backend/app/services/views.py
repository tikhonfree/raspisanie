"""Данные для экранов: ученики со статистикой, расписание, главная."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import DutyDate, Exclusion, SchoolClass, Student
from .common import today, tracking_start
from .schedule import load_input, run_engine


def class_dict(c: SchoolClass) -> dict:
    return {
        "id": c.id, "name": c.name, "weekdays": c.weekdays, "seats": c.seats,
        "duties_per_absence": c.duties_per_absence, "max_consecutive": c.max_consecutive,
        "max_debt": c.max_debt, "auto_substitute": c.auto_substitute,
    }


async def classes(session: AsyncSession) -> list[SchoolClass]:
    return list((await session.scalars(
        select(SchoolClass).where(SchoolClass.archived.is_(False)).order_by(SchoolClass.id))).all())


def _date_dict(dd: DutyDate, names: dict[int, str], t: date) -> dict:
    is_fact = dd.status in ("done", "cancelled") or dd.date < t or any(s.attendance != "pending" for s in dd.slots)
    return {
        "id": dd.id, "class_id": dd.class_id, "date": dd.date.isoformat(), "status": dd.status,
        "seats": dd.seats, "cancel_reason": dd.cancel_reason, "locked": dd.locked,
        "is_past": dd.date < t, "is_today": dd.date == t,
        "needs_mark": dd.status == "planned" and dd.date <= t,
        "forecast": not is_fact and not dd.locked and dd.date > t,
        "slots": [{
            "id": s.id, "seat_no": s.seat_no,
            "planned": s.planned_student_id, "planned_name": names.get(s.planned_student_id, ""),
            "planned_kind": s.planned_kind, "attendance": s.attendance,
            "actual": s.actual_student_id, "actual_name": names.get(s.actual_student_id, ""),
            "actual_kind": s.actual_kind, "pinned": s.pinned,
        } for s in dd.slots],
        "unavailable": [u.student_id for u in dd.unavailable],
    }


async def all_names(session: AsyncSession) -> dict[int, str]:
    return {s.id: s.full_name for s in (await session.scalars(select(Student))).all()}


async def date_view(session: AsyncSession, dd: DutyDate) -> dict:
    await session.refresh(dd)
    return _date_dict(dd, await all_names(session), await today(session))


async def schedule(session: AsyncSession, date_from: date | None, date_to: date | None,
                   class_id: int | None) -> dict:
    q = select(DutyDate).order_by(DutyDate.date, DutyDate.class_id)
    if date_from:
        q = q.where(DutyDate.date >= date_from)
    if date_to:
        q = q.where(DutyDate.date <= date_to)
    if class_id:
        q = q.where(DutyDate.class_id == class_id)
    active = {c.id for c in await classes(session)}
    names = await all_names(session)
    t = await today(session)
    return {"today": t.isoformat(),
            "dates": [_date_dict(dd, names, t) for dd in (await session.scalars(q)).all() if dd.class_id in active]}


async def students_view(session: AsyncSession, cls: SchoolClass) -> list[dict]:
    inp = await load_input(session, cls)
    res = run_engine(inp)
    t = inp.today
    duties, absences, makeups, subs = Counter(), Counter(), Counter(), Counter()
    for dd in inp.duty_dates:
        if dd.date not in res.past_kinds or dd.status == "cancelled":
            continue
        for slot, kind in zip(dd.slots, res.past_kinds[dd.date]):
            who = slot.actual_student_id if slot.attendance == "absent" else (slot.actual_student_id or slot.planned_student_id)
            if slot.attendance == "absent" and slot.planned_student_id:
                absences[slot.planned_student_id] += 1
            if who:
                duties[who] += 1
                if kind == "makeup":
                    makeups[who] += 1
                if who != slot.planned_student_id:
                    subs[who] += 1
    next_duty: dict[int, str] = {}
    for d, seats in sorted(res.future.items()):
        for seat in seats:
            next_duty.setdefault(seat.student, d.isoformat())
    excl = defaultdict(list)
    ids = [s.id for s in inp.students]
    if ids:
        for e in (await session.scalars(select(Exclusion).where(Exclusion.student_id.in_(ids)))).all():
            if e.date_to is None or e.date_to >= t:
                excl[e.student_id].append({"id": e.id, "date_from": e.date_from.isoformat(),
                                           "date_to": e.date_to.isoformat() if e.date_to else None,
                                           "reason": e.reason})
    return [{
        "id": s.id, "full_name": s.full_name, "position": s.position,
        "debt": res.debt.get(s.id, 0), "credit": res.credit.get(s.id, 0),
        "served_in_round": s.id in res.served,
        "duties": duties[s.id], "absences": absences[s.id], "makeups": makeups[s.id], "substitutions": subs[s.id],
        "next_duty": next_duty.get(s.id), "exclusions": excl.get(s.id, []),
    } for s in inp.students if s.archived_at is None]


async def dashboard(session: AsyncSession) -> dict:
    t = await today(session)
    start = await tracking_start(session)
    names = await all_names(session)
    out_classes = []
    upcoming, to_mark, warnings = [], [], []
    totals = Counter()
    for cls in await classes(session):
        inp = await load_input(session, cls)
        res = run_engine(inp)
        active = [s for s in inp.students if s.archived_at is None]
        avail = [s for s in active if any(i.id == s.id and i.available(t) for i in inp.infos)]
        out_classes.append({
            **class_dict(cls), "students": len(active),
            "served_in_round": len([s for s in avail if s.id in res.served]), "available": len(avail),
            "debt_total": sum(res.debt.values()),
        })
        for w in res.warnings:
            if w.startswith("not_enough"):
                warnings.append(f"{cls.name}: не хватает учеников на все места ({w.split(':')[1]})")
        for dd in inp.duty_dates:
            if dd.date < start:
                continue
            if dd.status == "planned" and dd.date <= t:
                to_mark.append(_date_dict(dd, names, t))
            if dd.status == "done" or (dd.date < t and dd.status == "planned"):
                totals["duties"] += sum(1 for s in dd.slots if s.actual_student_id or s.attendance != "absent")
                totals["absences"] += sum(1 for s in dd.slots if s.attendance == "absent")
        nxt = [dd for dd in inp.duty_dates if dd.date >= t and dd.status == "planned"]
        nxt = [dd for dd in nxt if not (dd.date == t and any(s.attendance != "pending" for s in dd.slots))]
        upcoming += [_date_dict(dd, names, t) for dd in nxt[:2]]
        totals["debt"] += sum(res.debt.values())
        if not active:
            warnings.append(f"В классе {cls.name} нет учеников — добавьте их на вкладке «Ученики»")
    upcoming.sort(key=lambda x: (x["date"], x["class_id"]))
    return {
        "today": t.isoformat(), "classes": out_classes, "upcoming": upcoming[:4],
        "to_mark": sorted(to_mark, key=lambda x: x["date"]), "stats": dict(totals), "warnings": warnings,
    }
