"""Тесты API на настоящей схеме БД (SQLite в памяти) с подписанным initData."""

import json
import time
from datetime import date, timedelta

import pytest
from httpx import ASGITransport, AsyncClient

TOKEN = "123456:TEST"
OWNER = 1001


@pytest.fixture
async def client(monkeypatch, tmp_path):
    monkeypatch.setenv("BOT_TOKEN", TOKEN)
    monkeypatch.setenv("ADMIN_IDS", str(OWNER))
    monkeypatch.setenv("RUN_BOT", "false")
    monkeypatch.setenv("STATIC_DIR", str(tmp_path / "none"))
    from app.config import get_settings

    get_settings.cache_clear()
    from app import db

    import os

    db.configure(os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path}/t.db")
    from app.models import Base

    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    from app.main import app, ensure_owners

    await ensure_owners()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        c.headers["Authorization"] = auth(OWNER)
        yield c
    await db.engine.dispose()


def auth(uid, first="Мария", age=0):
    from app.telegram_auth import sign_init_data

    return "tma " + sign_init_data({
        "auth_date": str(int(time.time()) - age),
        "user": json.dumps({"id": uid, "first_name": first}, ensure_ascii=False),
    }, TOKEN)


async def onboard(c, start=None, served=(), debts=None, names=None):
    r = await c.post("/api/onboarding", json={
        "tracking_start": start,
        "classes": [{"name": "8А", "weekdays": [4], "seats": 2, "students": names or
                     ["Иванов", "Петров", "Сидоров", "Смирнов", "Кузнецов", "Попов"],
                     "served": list(served), "debts": debts or {}},
                    {"name": "9А", "weekdays": [5], "seats": 2,
                     "students": ["Орлов", "Павлова", "Романов", "Соколова"]}],
    })
    assert r.status_code == 200, r.text
    return r


async def test_auth_rejects_bad_signature(client):
    r = await client.get("/api/me", headers={"Authorization": "tma user=%7B%22id%22%3A1001%7D&auth_date=1&hash=00"})
    assert r.status_code == 401
    r = await client.get("/api/me", headers={"Authorization": auth(OWNER, age=10 ** 8)})
    assert r.status_code == 401
    r = await client.get("/api/me", headers={"Authorization": auth(555)})
    assert r.status_code == 403 and "555" in r.json()["error"]["message"]
    r = await client.get("/api/me")
    assert r.status_code == 200 and r.json()["role"] == "owner" and r.json()["name"] == "Мария"


async def test_onboarding_builds_schedule(client):
    await onboard(client, served=[0, 1], debts={"3": 1})
    sched = (await client.get("/api/schedule")).json()
    dates8 = [d for d in sched["dates"] if d["class_id"] == 1]
    assert dates8 and all(date.fromisoformat(d["date"]).isoweekday() == 4 for d in dates8)
    first = [s["planned_name"] for s in dates8[0]["slots"]]
    assert first == ["Смирнов", "Сидоров"]  # долг Смирнова первым, затем первый не дежуривший
    students = (await client.get("/api/classes/1/students")).json()
    assert [s["debt"] for s in students] == [0, 0, 0, 1, 0, 0]
    assert (await client.post("/api/onboarding", json={"classes": [{"name": "x", "weekdays": [1]}]})).status_code == 400


async def test_absence_auto_substitute_and_history(client):
    start = (date.today() - timedelta(days=21)).isoformat()
    await onboard(client, start=start)
    dash = (await client.get("/api/dashboard")).json()
    assert dash["to_mark"], "прошедшие дежурства должны ждать отметки"
    d = [x for x in dash["to_mark"] if x["class_id"] == 1][0]
    slot = d["slots"][0]
    r = await client.post(f"/api/slots/{slot['id']}/absent")
    assert r.status_code == 200, r.text
    s0 = r.json()["slots"][0]
    assert s0["attendance"] == "absent" and s0["actual"] and s0["actual"] not in (x["planned"] for x in d["slots"])
    first_sub = s0["actual"]
    r = await client.post(f"/api/slots/{slot['id']}/unavailable")
    s0 = r.json()["slots"][0]
    assert s0["actual"] != first_sub and first_sub in r.json()["unavailable"]
    r = await client.post(f"/api/dates/{d['id']}/complete", json={})
    assert r.json()["status"] == "done"
    students = {s["full_name"]: s for s in (await client.get("/api/classes/1/students")).json()}
    absent_name = slot["planned_name"]
    assert students[absent_name]["absences"] == 1
    assert students[absent_name]["debt"] >= 1 or students[absent_name]["duties"] > 0
    hist = (await client.get("/api/history")).json()
    assert any("не пришёл" in h["text"] for h in hist)


async def test_pin_cancel_seats_and_students(client):
    await onboard(client)
    sched = (await client.get("/api/schedule", params={"class_id": 1})).json()["dates"]
    future = [d for d in sched if d["forecast"]]
    d = future[1]
    students = (await client.get("/api/classes/1/students")).json()
    target = [s for s in students if s["id"] not in [x["planned"] for x in d["slots"]]][-1]
    r = await client.put(f"/api/slots/{d['slots'][0]['id']}/pin", json={"student_id": target["id"]})
    assert r.status_code == 200, r.text
    assert any(s["planned"] == target["id"] and s["pinned"] for s in r.json()["slots"])
    r = await client.put(f"/api/dates/{d['id']}/seats", json={"seats": 3})
    assert len(r.json()["slots"]) == 3
    r = await client.post(f"/api/dates/{future[2]['id']}/cancel", json={"reason": "экскурсия"})
    assert r.json()["status"] == "cancelled"
    # добавление, переименование, порядок, исключение, удаление
    r = await client.post("/api/classes/1/students", json={"names": ["1. Новиков Павел", "Иванов"]})
    assert r.json() == {"added": ["Новиков Павел"], "skipped": ["Иванов"]}
    students = (await client.get("/api/classes/1/students")).json()
    ids = [s["id"] for s in students][::-1]
    assert (await client.put("/api/classes/1/order", json={"ids": ids})).status_code == 200
    sid = ids[0]
    assert (await client.post(f"/api/students/{sid}/exclusions",
                              json={"date_from": date.today().isoformat()})).status_code == 200
    assert (await client.put(f"/api/students/{sid}/debt", json={"debt": 2, "reason": "тест"})).status_code == 200
    s = [x for x in (await client.get("/api/classes/1/students")).json() if x["id"] == sid][0]
    assert s["debt"] == 2 and s["exclusions"]
    assert (await client.delete(f"/api/students/{sid}")).status_code == 200
    assert sid not in [x["id"] for x in (await client.get("/api/classes/1/students")).json()]


async def test_rules_and_holidays(client):
    await onboard(client)
    r = await client.put("/api/classes/1", json={"weekdays": [2], "seats": 1, "duties_per_absence": 1,
                                                  "max_consecutive": 2})
    assert r.status_code == 200
    dates = (await client.get("/api/schedule", params={"class_id": 1})).json()["dates"]
    assert all(date.fromisoformat(d["date"]).isoweekday() == 2 and len(d["slots"]) == 1 for d in dates)
    n = len(dates)
    assert (await client.post("/api/holidays/preset")).status_code == 200
    assert len((await client.get("/api/schedule", params={"class_id": 1})).json()["dates"]) < n


async def test_assistant_invite_and_owner_only(client):
    from app import db
    from app.models import Admin

    async with db.SessionLocal() as s:
        s.add(Admin(telegram_id=2002, role="assistant"))
        await s.commit()
    r = await client.post("/api/invites", headers={"Authorization": auth(2002)})
    assert r.status_code == 403
    r = await client.post("/api/invites")
    assert r.status_code == 200 and r.json()["code"]
    assert (await client.delete("/api/admins/2002")).status_code == 200


async def test_export_builds_files(client):
    await onboard(client)
    from app import db
    from app.services.export import build_export

    async with db.SessionLocal() as s:
        name, data = await build_export(s, "xlsx", None, None, None)
        assert name.endswith(".xlsx") and data[:2] == b"PK"
        name, data = await build_export(s, "pdf", 1, None, None)
        assert data[:4] == b"%PDF"


async def test_reset(client):
    await onboard(client)
    assert (await client.post("/api/reset", json={"confirm": "нет"})).status_code == 400
    assert (await client.post("/api/reset", json={"confirm": "УДАЛИТЬ"})).status_code == 200
    assert (await client.get("/api/classes")).json() == []
    await onboard(client)
