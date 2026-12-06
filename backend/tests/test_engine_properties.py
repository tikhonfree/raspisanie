"""Проверка инвариантов на тысячах случайных последовательностей событий (Hypothesis)."""

from collections import Counter

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.engine import Rules

from .engine_helpers import Sim

NAMES = [f"Ученик{i}" for i in range(8)]

event = st.one_of(
    st.just(("ok",)),
    st.just(("cancel",)),
    st.tuples(st.just("absent"), st.integers(0, 2), st.booleans()),
)


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    n=st.integers(2, 8),
    seats=st.integers(1, 3),
    k=st.integers(1, 3),
    max_row=st.sampled_from([None, 2, 3]),
    max_debt=st.sampled_from([None, 2, 4]),
    events=st.lists(event, min_size=1, max_size=14),
)
def test_invariants(n, seats, k, max_row, max_debt, events):
    names = NAMES[:n]
    s = Sim(names, Rules(seats=seats, duties_per_absence=k, max_consecutive=max_row, max_debt=max_debt))
    prev_past = None
    for ev in events:
        planned = s.planned_names()
        # 1. один ученик не стоит дважды на одной дате; мест не больше, чем учеников
        assert len(planned) == len(set(planned)) == min(seats, n)
        if ev[0] == "cancel":
            s.step(cancelled=True)
        elif ev[0] == "absent":
            who = planned[ev[1] % len(planned)]
            s.step(absent=[who], unavailable=[planned[(ev[1] + 1) % len(planned)]] if ev[2] and len(planned) > 1 else ())
        else:
            s.step()
        res = s.plan()
        # 2. долг и кредит неотрицательны, долг не выше лимита
        assert all(v >= 0 for v in res.debt.values())
        assert all(v >= 0 for v in res.credit.values())
        if max_debt is not None:
            assert all(v <= max_debt for v in res.debt.values())
        # 3. прошлое не меняется от пересчёта
        if prev_past is not None:
            for d, kinds in prev_past.items():
                assert res.past_kinds[d] == kinds
        prev_past = res.past_kinds
        # 4. в каждой фактической дате нет повторов
        for day in s.log:
            people = [p for p, _ in day]
            assert len(people) == len(set(people))

    # 5. никто не потерян: в ближайшем прогнозе каждый появляется
    res = s.plan()
    # круг + долги + по кругу на каждый кредит (ученик с кредитом законно пропускает круги)
    horizon = n + sum(res.debt.values()) + n * (max(res.credit.values(), default=0) + 1)
    seen = Counter()
    for d in s.timeline[s.week:s.week + horizon]:
        for seat in res.future.get(d, []):
            seen[seat.student] += 1
    for sid in s.ids.values():
        assert seen[sid] >= 1, f"ученик {sid} пропал из очереди"

    # 6. детерминированность
    again = s.plan()
    assert again.future == res.future and again.debt == res.debt


@settings(max_examples=150, deadline=None)
@given(n=st.integers(2, 8), seats=st.integers(1, 3), weeks=st.integers(1, 20))
def test_fairness_without_absences(n, seats, weeks):
    """Без пропусков за любой отрезок количество дежурств у учеников отличается не больше чем на 1."""
    s = Sim(NAMES[:n], Rules(seats=min(seats, n)))
    for _ in range(weeks):
        s.step()
    c = Counter(p for day in s.log for p, _ in day)
    counts = [c[name] for name in NAMES[:n]]
    assert max(counts) - min(counts) <= 1
