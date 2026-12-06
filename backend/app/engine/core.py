"""Ядро алгоритма распределения дежурств.

Состояние очереди не хранится в базе: оно каждый раз вычисляется проигрыванием
фактов (кто был назначен, кто пришёл, кто заменил) с начала учёта. Поэтому
правка прошлого автоматически и предсказуемо меняет будущее, а одинаковые входные
данные всегда дают одинаковое расписание.

Понятия:
* круг — каждый доступный ученик выполняет одно очередное дежурство;
* долг — число штрафных отработок за пропуски;
* кредит — внеочередное дежурство (ученик вышел, хотя в круге уже дежурил),
  засчитывается в следующем круге;
* серия — сколько дат подряд ученик дежурил (для ограничения «не больше N подряд»).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

REGULAR = "regular"  # очередное
MAKEUP = "makeup"  # отработка пропуска
EXTRA = "extra"  # внеочередное (даёт кредит)
MANUAL = "manual"  # подсказка: назначено вручную
SUB = "sub"  # подсказка: вышел на замену

PENDING, PRESENT, ABSENT = "pending", "present", "absent"
PLANNED, DONE, CANCELLED = "planned", "done", "cancelled"


@dataclass(frozen=True)
class StudentInfo:
    id: int
    position: int
    active_from: date | None = None
    archived_at: date | None = None
    exclusions: tuple[tuple[date, date | None], ...] = ()

    def available(self, d: date) -> bool:
        if self.active_from and d < self.active_from:
            return False
        if self.archived_at and d >= self.archived_at:
            return False
        for start, end in self.exclusions:
            if start <= d and (end is None or d <= end):
                return False
        return True


@dataclass(frozen=True)
class Rules:
    seats: int = 2
    duties_per_absence: int = 2
    max_consecutive: int | None = None
    max_debt: int | None = None


@dataclass
class SlotFact:
    planned: int | None
    planned_kind: str = REGULAR
    attendance: str = PENDING
    actual: int | None = None
    pinned: bool = False


@dataclass
class DateFact:
    date: date
    status: str = PLANNED
    seats: int | None = None
    slots: list[SlotFact] = field(default_factory=list)
    locked: bool = False

    def is_fact(self, today: date) -> bool:
        """Дата уже произошла (или отмечена) — её состав не пересчитывается."""
        if self.status in (DONE, CANCELLED):
            return True
        if self.date < today:
            return True
        return any(s.attendance != PENDING for s in self.slots)


@dataclass(frozen=True)
class Adjustment:
    date: date
    student: int
    kind: str  # debt | credit | served
    delta: int


@dataclass
class PlannedSeat:
    student: int
    kind: str
    pinned: bool = False


@dataclass
class EngineResult:
    past_kinds: dict[date, list[str | None]]
    future: dict[date, list[PlannedSeat]]
    debt: dict[int, int]
    credit: dict[int, int]
    served: set[int]
    round_no: int
    warnings: list[str]


class Engine:
    def __init__(self, students: Iterable[StudentInfo], rules: Rules):
        self.students = sorted(students, key=lambda s: (s.position, s.id))
        self.by_id = {s.id: s for s in self.students}
        self.pos = {s.id: i for i, s in enumerate(self.students)}
        self.rules = rules
        self.served: set[int] = set()
        self.debt: dict[int, int] = defaultdict(int)
        self.debt_since: dict[int, date] = {}
        self.credit: dict[int, int] = defaultdict(int)
        self.streak: dict[int, int] = defaultdict(int)
        self.round_no = 1
        self.warnings: list[str] = []

    # ------------------------------------------------------------------ базовые операции
    def available(self, d: date) -> list[int]:
        return [s.id for s in self.students if s.available(d)]

    def ensure_round(self, d: date) -> None:
        """Если все доступные ученики отдежурили в круге — начать новый круг."""
        for _ in range(len(self.students) + 1):
            avail = self.available(d)
            if not avail or not all(s in self.served for s in avail):
                return
            self.served = set()
            self.round_no += 1
            for s in self.students:
                if self.credit[s.id] > 0 and s.available(d):
                    self.credit[s.id] -= 1
                    self.served.add(s.id)

    def _add_debt(self, s: int, n: int, d: date) -> None:
        if n <= 0:
            return
        if self.debt[s] == 0:
            self.debt_since[s] = d
        self.debt[s] += n

    def _pay_debt(self, s: int) -> None:
        self.debt[s] -= 1
        if self.debt[s] <= 0:
            self.debt[s] = 0
            self.debt_since.pop(s, None)

    def credit_duty(self, s: int, hint: str, d: date) -> str:
        """Ученик s отдежурил (или поставлен в прогноз). Возвращает тип зачёта."""
        self.ensure_round(d)
        if hint == MAKEUP and self.debt[s] > 0:
            self._pay_debt(s)
            return MAKEUP
        if hint == REGULAR and s not in self.served:
            self.served.add(s)
            return REGULAR
        if self.debt[s] > 0:
            self._pay_debt(s)
            return MAKEUP
        if s not in self.served:
            self.served.add(s)
            return REGULAR
        self.credit[s] += 1
        return EXTRA

    def register_absence(self, s: int, d: date) -> None:
        """Назначенный ученик не пришёл. Невыполненная обязанность остаётся за ним."""
        add = max(0, self.rules.duties_per_absence - 1)
        if self.rules.max_debt is not None:
            allowed = max(0, self.rules.max_debt - self.debt[s])
            if add > allowed:
                self.warnings.append(f"debt_limit:{s}")
                add = allowed
        self._add_debt(s, add, d)

    def apply_adjustment(self, a: Adjustment) -> None:
        if a.kind == "debt":
            if a.delta > 0:
                self._add_debt(a.student, a.delta, a.date)
            else:
                for _ in range(-a.delta):
                    if self.debt[a.student] > 0:
                        self._pay_debt(a.student)
        elif a.kind == "credit":
            self.credit[a.student] = max(0, self.credit[a.student] + a.delta)
        elif a.kind == "served":
            if a.delta > 0:
                self.served.add(a.student)
            else:
                self.served.discard(a.student)

    def _ok(self, s: int) -> bool:
        m = self.rules.max_consecutive
        return m is None or m <= 0 or self.streak[s] < m

    def pick(self, d: date, taken: set[int]) -> tuple[int, str] | None:
        """Кого поставить на свободное место даты d."""
        candidates = [s for s in self.available(d) if s not in taken]
        if not candidates:
            return None
        for strict in (True, False):  # лимит «подряд» мягкий: снимается, если иначе некого
            ok = self._ok if strict else (lambda _s: True)
            debtors = [s for s in candidates if self.debt[s] > 0 and ok(s)]
            if debtors:
                s = min(debtors, key=lambda x: (self.debt_since.get(x, d), self.pos[x]))
                return s, MAKEUP
            self.ensure_round(d)
            regular = [s for s in candidates if s not in self.served and ok(s)]
            if regular:
                return min(regular, key=self.pos.__getitem__), REGULAR
            extra = [s for s in candidates if ok(s)]
            if extra:
                return min(extra, key=self.pos.__getitem__), EXTRA
        return None

    def _update_streak(self, served_today: set[int]) -> None:
        for s in self.by_id:
            self.streak[s] = self.streak[s] + 1 if s in served_today else 0

    # ------------------------------------------------------------------ даты
    def apply_fact(self, f: DateFact) -> list[str | None]:
        if f.status == CANCELLED:
            return [None] * len(f.slots)
        kinds: list[str | None] = []
        served_today: set[int] = set()
        for slot in f.slots:
            if slot.planned is not None and slot.attendance == ABSENT:
                self.register_absence(slot.planned, f.date)
        for slot in f.slots:
            if slot.attendance == ABSENT:
                who = slot.actual
            else:
                who = slot.actual if slot.actual is not None else slot.planned
            if who is None or who in served_today:
                kinds.append(None)
                continue
            hint = slot.planned_kind if (who == slot.planned and not slot.pinned) else SUB
            kinds.append(self.credit_duty(who, hint, f.date))
            served_today.add(who)
        self._update_streak(served_today)
        return kinds

    def project(self, d: date, seats: int, fixed: list[tuple[int, str, bool]]) -> list[PlannedSeat]:
        out: list[PlannedSeat] = []
        taken: set[int] = set()
        pinned_count = sum(1 for _, _, p in fixed if p)
        limit = max(seats, pinned_count)
        for s, hint, pinned in sorted(fixed, key=lambda x: not x[2]):
            if s in taken or s not in self.by_id or len(out) >= limit:
                continue
            if not self.by_id[s].available(d):
                self.warnings.append(f"unavailable_fixed:{s}:{d.isoformat()}")
                continue
            out.append(PlannedSeat(s, self.credit_duty(s, hint, d), pinned))
            taken.add(s)
        while len(out) < seats:
            r = self.pick(d, taken)
            if r is None:
                self.warnings.append(f"not_enough:{d.isoformat()}")
                break
            s, kind = r
            out.append(PlannedSeat(s, self.credit_duty(s, kind, d)))
            taken.add(s)
        self._update_streak(taken)
        return out

    # ------------------------------------------------------------------ полный прогон
    def run(
        self,
        timeline: Iterable[date],
        facts: dict[date, DateFact],
        adjustments: Iterable[Adjustment],
        today: date,
        stop_before: date | None = None,
    ) -> EngineResult:
        timeline_set = set(timeline)
        fact_dates = {d for d, f in facts.items() if f.is_fact(today)}
        all_dates = sorted(timeline_set | fact_dates)
        adj = sorted(adjustments, key=lambda a: a.date)
        ai = 0
        past: dict[date, list[str | None]] = {}
        future: dict[date, list[PlannedSeat]] = {}
        snapshot = None

        def take_snapshot():
            return (dict(self.debt), dict(self.credit), set(self.served), self.round_no)

        for d in all_dates:
            if stop_before is not None and d >= stop_before:
                break
            while ai < len(adj) and adj[ai].date <= d:
                self.apply_adjustment(adj[ai])
                ai += 1
            f = facts.get(d)
            if d in fact_dates:
                past[d] = self.apply_fact(f)
                continue
            if snapshot is None:
                self.ensure_round(d)  # если круг завершён, на экране он уже новый
                snapshot = take_snapshot()
            fixed: list[tuple[int, str, bool]] = []
            if f:
                for slot in f.slots:
                    if slot.planned is None:
                        continue
                    if slot.pinned:
                        fixed.append((slot.planned, MANUAL, True))
                    elif f.locked or d <= today:
                        fixed.append((slot.planned, slot.planned_kind, False))
            seats = f.seats if (f and f.seats) else self.rules.seats
            future[d] = self.project(d, seats, fixed)

        if snapshot is None:
            limit = stop_before if stop_before is not None else today
            while ai < len(adj) and adj[ai].date <= limit:
                self.apply_adjustment(adj[ai])
                ai += 1
            snapshot = take_snapshot()

        debt, credit, served, round_no = snapshot
        return EngineResult(
            past_kinds=past,
            future=future,
            debt={k: v for k, v in debt.items() if v},
            credit={k: v for k, v in credit.items() if v},
            served=served,
            round_no=round_no,
            warnings=list(dict.fromkeys(self.warnings)),
        )


def suggest_substitute(
    students: Iterable[StudentInfo],
    rules: Rules,
    timeline: Iterable[date],
    facts: dict[date, DateFact],
    adjustments: Iterable[Adjustment],
    d: date,
    present: list[tuple[int, str]],
    absent: list[int],
    taken: set[int],
) -> int | None:
    """Кого поставить вместо отсутствующего на дату d.

    present — кто уже дежурит в этот день (ученик, тип), absent — отсутствующие
    назначенные, taken — все, кого нельзя ставить (уже стоят на дате или их нет в школе).
    """
    eng = Engine(students, rules)
    eng.run(timeline, {k: v for k, v in facts.items() if k != d}, adjustments, d, stop_before=d)
    for a in adjustments:
        if a.date == d:
            eng.apply_adjustment(a)
    for s, kind in present:
        eng.credit_duty(s, kind, d)
    for s in absent:
        eng.register_absence(s, d)
    r = eng.pick(d, set(taken))
    return r[0] if r else None
