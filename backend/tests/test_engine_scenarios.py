"""Сценарии из docs/01-analysis.md, раздел 6, и граничные случаи."""

from datetime import timedelta

from app.engine import DateFact, Rules, SlotFact, StudentInfo
from app.engine.core import EXTRA, MAKEUP, REGULAR

from .engine_helpers import Sim

Q = ["Иванов", "Петров", "Сидоров", "Смирнов"]


def one(rules_kwargs=None):
    return Rules(**{"seats": 1, "duties_per_absence": 2, **(rules_kwargs or {})})


def test_normal_queue():
    s = Sim(Q, one())
    for _ in range(5):
        s.step()
    assert s.served_names() == [["Иванов"], ["Петров"], ["Сидоров"], ["Смирнов"], ["Иванов"]]


def test_single_absence_penalty_matches_spec():
    """Пример из ТЗ: Петров, Иванов (отработка), Иванов (очередное), Сидоров, Смирнов."""
    s = Sim(Q, one())
    s.step(absent=["Иванов"])
    for _ in range(5):
        s.step()
    assert s.served_names() == [["Петров"], ["Иванов"], ["Иванов"], ["Сидоров"], ["Смирнов"], ["Иванов"]]
    assert s.log[1] == [("Иванов", MAKEUP)]
    assert s.log[2] == [("Иванов", REGULAR)]


def test_single_absence_without_penalty_is_swap():
    s = Sim(Q, one({"duties_per_absence": 1}))
    s.step(absent=["Иванов"])
    for _ in range(3):
        s.step()
    assert s.served_names() == [["Петров"], ["Иванов"], ["Сидоров"], ["Смирнов"]]


def test_substitute_also_absent_gets_no_penalty():
    s = Sim(Q, one())
    s.step(absent=["Иванов"], unavailable=["Петров"])
    for _ in range(4):
        s.step()
    assert s.served_names() == [["Сидоров"], ["Иванов"], ["Иванов"], ["Петров"], ["Смирнов"]]
    assert s.plan().debt.get(s.ids["Петров"], 0) == 0


def test_repeated_absence_with_consecutive_limit():
    s = Sim(Q, one({"max_consecutive": 2}))
    s.step(absent=["Иванов"])  # Петров вместо
    assert s.plan().debt[s.ids["Иванов"]] == 1
    s.step(absent=["Иванов"])  # снова не пришёл на отработку, вместо него Сидоров
    assert s.plan().debt[s.ids["Иванов"]] == 2
    for _ in range(4):
        s.step()
    assert s.served_names() == [
        ["Петров"], ["Сидоров"], ["Иванов"], ["Иванов"], ["Смирнов"], ["Иванов"],
    ]


def test_debt_limit():
    s = Sim(Q, one({"max_debt": 1}))
    s.step(absent=["Иванов"])
    s.step(absent=["Иванов"])
    res = s.plan()
    assert res.debt[s.ids["Иванов"]] == 1
    assert any(w.startswith("debt_limit") for w in s.engine().run(s.timeline, s.facts, [], s.today()).warnings)


def test_two_different_absentees():
    s = Sim(Q, one())
    s.step(absent=["Иванов"])
    s.step()
    s.step()
    s.step(absent=["Сидоров"])
    for _ in range(3):
        s.step()
    assert s.served_names() == [
        ["Петров"], ["Иванов"], ["Иванов"], ["Смирнов"], ["Сидоров"], ["Сидоров"], ["Иванов"],
    ]


def test_manual_pin_is_swap():
    s = Sim(Q, one())
    d2 = s.timeline[1]
    s.facts[d2] = DateFact(d2, slots=[SlotFact(planned=s.ids["Сидоров"], pinned=True)])
    for _ in range(4):
        s.step()
    assert s.served_names() == [["Иванов"], ["Сидоров"], ["Петров"], ["Смирнов"]]


def test_pin_of_already_served_student_gives_credit():
    s = Sim(Q, one())
    d2 = s.timeline[1]
    s.facts[d2] = DateFact(d2, slots=[SlotFact(planned=s.ids["Иванов"], pinned=True)])
    for _ in range(6):
        s.step()
    # Иванов отдежурил внеочередно на 2-й неделе — в следующем круге его пропускают
    assert s.served_names() == [["Иванов"], ["Иванов"], ["Петров"], ["Сидоров"], ["Смирнов"], ["Петров"]]
    assert s.log[1] == [("Иванов", EXTRA)]


def test_holiday_does_not_shift_queue():
    s = Sim(Q, one())
    s.timeline.pop(1)  # вторая неделя — каникулы
    for _ in range(3):
        s.step()
    assert s.served_names() == [["Иванов"], ["Петров"], ["Сидоров"]]


def test_cancelled_duty_keeps_student():
    s = Sim(Q, one())
    s.step()
    s.step(cancelled=True)
    s.step()
    assert s.served_names() == [["Иванов"], [], ["Петров"]]


def test_temporary_exclusion_and_return():
    from .engine_helpers import START

    students = [
        StudentInfo(1, 0), StudentInfo(2, 1),
        StudentInfo(3, 2, exclusions=((START + timedelta(weeks=2), START + timedelta(weeks=4)),)),
        StudentInfo(4, 3),
    ]
    s = Sim(Q, one(), students=students)
    for _ in range(6):
        s.step()
    assert s.served_names() == [["Иванов"], ["Петров"], ["Смирнов"], ["Иванов"], ["Петров"], ["Сидоров"]]


def test_two_seats_round():
    s = Sim(Q, Rules(seats=2))
    for _ in range(3):
        s.step()
    assert s.served_names() == [["Иванов", "Петров"], ["Сидоров", "Смирнов"], ["Иванов", "Петров"]]


def test_two_seats_round_crosses_boundary():
    names = ["А", "Б", "В", "Г", "Д"]
    s = Sim(names, Rules(seats=2))
    for _ in range(4):
        s.step()
    assert s.served_names() == [["А", "Б"], ["В", "Г"], ["Д", "А"], ["Б", "В"]]


def test_two_seats_absence():
    names = ["А", "Б", "В", "Г"]
    s = Sim(names, Rules(seats=2, duties_per_absence=2))
    s.step(absent=["А"])
    s.step()
    s.step()
    assert s.served_names() == [["В", "Б"], ["А", "Г"], ["А", "Б"]]


def test_three_seats_with_small_class():
    s = Sim(["А", "Б"], Rules(seats=3))
    s.step()
    assert s.served_names() == [["А", "Б"]]
    assert any(w.startswith("not_enough") for w in s.engine().run(s.timeline, s.facts, [], s.today()).warnings)


def test_retro_edit_changes_only_future():
    s = Sim(Q, one())
    for _ in range(3):
        s.step()
    before = s.plan()
    # учитель исправил: на первой неделе Иванов на самом деле не пришёл, дежурил Смирнов
    d1 = s.timeline[0]
    s.facts[d1].slots[0].attendance = "absent"
    s.facts[d1].slots[0].actual = s.ids["Смирнов"]
    after = s.plan()
    assert set(before.past_kinds) == set(after.past_kinds)
    assert before.future != after.future
    assert after.debt[s.ids["Иванов"]] == 1


def test_baseline_adjustments_continue_queue():
    from app.engine import Adjustment
    from .engine_helpers import START

    adj = [Adjustment(START, 1, "served", 1), Adjustment(START, 2, "served", 1), Adjustment(START, 4, "debt", 1)]
    s = Sim(Q, one(), adjustments=adj)
    for _ in range(4):
        s.step()
    # Смирнов должен отработку → первым; затем первый не дежуривший — Сидоров
    assert s.served_names() == [["Смирнов"], ["Сидоров"], ["Смирнов"], ["Иванов"]]


def test_deterministic():
    s = Sim(Q, Rules(seats=2))
    s.step(absent=["Иванов"])
    a = s.plan()
    b = s.plan()
    assert a.future == b.future and a.debt == b.debt
