"""Помощник для тестов: имитирует реальную работу учителя неделя за неделей.

Каждую неделю движок строит прогноз на «сегодня», затем применяется событие
(все пришли / кто-то не пришёл и его заменили / дежурство отменено), и оно
сохраняется как факт. Так проверяется ровно тот путь, по которому идёт приложение.
"""

from __future__ import annotations

from datetime import date, timedelta

from app.engine import DateFact, Engine, Rules, SlotFact, StudentInfo
from app.engine.core import ABSENT, CANCELLED, DONE, PRESENT, suggest_substitute

START = date(2026, 9, 3)  # четверг


def make_students(names, **extra):
    return [StudentInfo(id=i + 1, position=i, **extra.get(n, {})) for i, n in enumerate(names)]


class Sim:
    def __init__(self, names, rules=Rules(seats=1, duties_per_absence=2), students=None, adjustments=()):
        self.names = list(names)
        self.ids = {n: i + 1 for i, n in enumerate(self.names)}
        self.by_id = {v: k for k, v in self.ids.items()}
        self.rules = rules
        self.students = students or make_students(self.names)
        self.adjustments = list(adjustments)
        self.facts: dict[date, DateFact] = {}
        self.week = 0
        self.timeline = [START + timedelta(weeks=i) for i in range(60)]
        self.log: list[list[tuple[str, str]]] = []  # фактические дежурные и типы

    def engine(self):
        return Engine(self.students, self.rules)

    def today(self):
        return self.timeline[self.week]

    def plan(self, today=None):
        today = today or self.today()
        res = self.engine().run(self.timeline, self.facts, self.adjustments, today)
        return res

    def planned_names(self):
        seats = self.plan().future[self.today()]
        return [self.by_id[s.student] for s in seats]

    def forecast(self, n):
        res = self.plan()
        out = []
        for d in self.timeline[self.week:self.week + n]:
            out.append([self.by_id[s.student] for s in res.future.get(d, [])])
        return out

    def step(self, absent=(), subs=None, cancelled=False, unavailable=()):
        """Провести одну дату. absent — кто из назначенных не пришёл.
        subs — {отсутствующий: заменивший}; если не задан — берётся автоподбор."""
        d = self.today()
        seats = self.plan().future[d]
        slots = [SlotFact(planned=s.student, planned_kind=s.kind, pinned=s.pinned) for s in seats]
        if cancelled:
            self.facts[d] = DateFact(d, CANCELLED, slots=slots)
            self.log.append([])
            self.week += 1
            return
        subs = dict(subs or {})
        taken = {s.planned for s in slots} | {self.ids[n] for n in unavailable}
        for sl in slots:
            name = self.by_id[sl.planned]
            if name in absent:
                sl.attendance = ABSENT
                if name in subs:
                    sl.actual = self.ids[subs[name]] if subs[name] else None
                else:
                    sl.actual = self.suggest(d, slots, sl, taken)
                if sl.actual:
                    taken.add(sl.actual)
            else:
                sl.attendance = PRESENT
                sl.actual = sl.planned
        self.facts[d] = DateFact(d, DONE, slots=slots)
        kinds = self.plan(d + timedelta(days=1)).past_kinds[d]
        self.log.append([(self.by_id[s.actual], k) for s, k in zip(slots, kinds) if s.actual])
        self.week += 1

    def suggest(self, d, slots, slot, taken):
        present = [(o.planned, o.planned_kind) for o in slots if o.attendance != ABSENT and o is not slot]
        absent = [o.planned for o in slots if o.attendance == ABSENT]
        return suggest_substitute(self.students, self.rules, self.timeline, self.facts,
                                  self.adjustments, d, present, absent, taken)

    def served_names(self):
        return [[n for n, _ in day] for day in self.log]
