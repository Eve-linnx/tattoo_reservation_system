"""
C10 – Provozní situace a logy: úspěch, doménové zamítnutí, technická porucha, restart.

Úroveň: systémová – skutečné HTTP API (FastAPI TestClient nad main.app) + souborová SQLite.
Správnost stavu se ověřuje NEZÁVISLE přímým SQL dotazem (modul sqlite3), ne přes API ani log:
log říká, jak aplikace reagovala, ne jaký je stav databáze.

U každé situace je očekávaný výsledek zapsán PŘED provedením (komentář „Expected“),
skutečná reakce a relevantní řádky logu se vypisují (pytest -v -s test_c10_cases.py)
a patří do docs/evidence-and-evolution.md § C10.

Poruchu DB simuluje zamčená SQLite (jiné spojení drží BEGIN EXCLUSIVE) na izolované
testovací databázi; po uvolnění zámku se DB „obnoví“. Nic se nemaže ani neopakuje naslepo.
"""

import logging
import sqlite3
import sys
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main
from models import Base

DAY = (datetime.now() + timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
SECRET_NAME = "Tajne Jmeno Klienta"  # osobní údaj – nesmí se objevit v žádném logu


def log(msg):
    """Výpis odolný vůči kódování konzole."""
    enc = sys.stdout.encoding or "utf-8"
    print(msg.encode(enc, "backslashreplace").decode(enc))


def at(hour, minute=0):
    return DAY.replace(hour=hour, minute=minute)


@pytest.fixture(autouse=True)
def _tattoo_log_level(caplog):
    caplog.set_level(logging.INFO, logger="tattoo")


def app_logs(caplog):
    """Záznamy loggeru aplikace jako 'ÚROVEŇ text'."""
    return [f"{r.levelname} {r.getMessage()}" for r in caplog.records if r.name == "tattoo"]


class Instance:
    """Izolovaná instance aplikace: vlastní soubor DB, vlastní engine, API klient."""

    def __init__(self, db_path, monkeypatch, lock_timeout=5.0):
        self.db_path = str(db_path)
        self.monkeypatch = monkeypatch
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False, "timeout": lock_timeout},
            hide_parameters=True,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autocommit=False, autoflush=False)
        # lifespan (start/stop, seed tatérů) i get_db musí používat tuto testovací DB, ne ./tattoo_studio.db
        monkeypatch.setattr(main, "engine", self.engine)
        monkeypatch.setattr(main, "SessionLocal", self.Session)
        self.client = None

    # --- „proces“ aplikace ---
    def start(self):
        self.client = TestClient(main.app, raise_server_exceptions=False)
        self.client.__enter__()  # spustí lifespan → záznam app_start

    def stop(self):
        self.client.__exit__(None, None, None)  # ukončí lifespan → záznam app_stop
        self.client = None
        self.engine.dispose()

    # --- API ---
    def create(self, name, start, end, expect=200):
        r = self.client.post("/reservations", json={
            "resource_id": 1, "client_name": name,
            "start_time": start.isoformat(), "end_time": end.isoformat(),
        })
        assert r.status_code == expect, r.text
        return r

    def approve(self, res_id):
        return self.client.post(f"/reservations/{res_id}/approve", json={"is_approved": True})

    # --- nezávislý oracle ---
    def persisted(self):
        con = sqlite3.connect(self.db_path)
        try:
            rows = con.execute(
                "SELECT id, start_time, end_time, status FROM reservations ORDER BY id"
            ).fetchall()
        finally:
            con.close()
        return [(i, s[11:16], e[11:16], st) for i, s, e, st in rows]


def test_C10_1_successful_confirmation(tmp_path, monkeypatch, caplog):
    """
    Expected (před během): vytvoření → 200 PENDING_APPROVAL; schválení → 200 CONFIRMED;
    DB obsahuje právě jednu CONFIRMED [10:00,11:00). Běžný úspěch nezanechává záznam v aplikačním logu.
    """
    inst = Instance(tmp_path / "c10_success.db", monkeypatch)
    inst.start()
    try:
        caplog.clear()  # zahodit app_start; zajímá nás jen operace
        created = inst.create(SECRET_NAME, at(10), at(11))
        log(f"\n[C10-1] POST /reservations -> {created.status_code} {created.json()}")
        assert created.json()["status"] == "PENDING_APPROVAL"
        res_id = created.json()["id"]

        approved = inst.approve(res_id)
        log(f"[C10-1] POST /reservations/{res_id}/approve -> {approved.status_code} {approved.json()}")
        assert approved.status_code == 200
        assert approved.json()["status"] == "CONFIRMED"

        state = inst.persisted()
        log(f"[C10-1] uložený stav (sqlite3): {state}")
        assert state == [(res_id, "10:00", "11:00", "CONFIRMED")]

        logs = app_logs(caplog)
        log(f"[C10-1] záznamy aplikačního logu: {logs}")
        assert logs == []  # rozhodnutí: úspěch se neloguje, důkaz = odpověď + stav DB
    finally:
        inst.stop()


def test_C10_2_conflict_rejected(tmp_path, monkeypatch, caplog):
    """
    Expected (před během): schválení překrývající se žádosti B2 [10:30,11:30) → 400 „čas už je obsazen“;
    B1 zůstává CONFIRMED, B2 zůstává PENDING_APPROVAL. Vytvoření nové překrývající žádosti → 400.
    Log: každé zamítnutí = jeden INFO řádek business_rejection (ne WARNING/ERROR), bez jména klienta.
    """
    inst = Instance(tmp_path / "c10_conflict.db", monkeypatch)
    inst.start()
    try:
        b1 = inst.create(SECRET_NAME, at(10), at(11)).json()["id"]
        b2 = inst.create(SECRET_NAME, at(10, 30), at(11, 30)).json()["id"]  # create kontroluje jen CONFIRMED
        assert inst.approve(b1).status_code == 200
        caplog.clear()

        resp = inst.approve(b2)
        log(f"\n[C10-2] POST /reservations/{b2}/approve -> {resp.status_code} {resp.json()}")
        assert resp.status_code == 400
        assert "obsazen" in resp.json()["detail"]

        state = inst.persisted()
        log(f"[C10-2] uložený stav (sqlite3): {state}")
        assert state == [(b1, "10:00", "11:00", "CONFIRMED"), (b2, "10:30", "11:30", "PENDING_APPROVAL")]

        resp2 = inst.create(SECRET_NAME, at(10, 15), at(10, 45), expect=400)
        log(f"[C10-2] POST /reservations (překryv s B1) -> {resp2.status_code} {resp2.json()}")
        assert len(inst.persisted()) == 2  # nová žádost se neuložila

        logs = app_logs(caplog)
        for line in logs:
            log(f"[C10-2] log: {line}")
        assert len(logs) == 2
        assert all(l.startswith("INFO ") and "business_rejection" in l and "reason=conflict" in l for l in logs)
        assert not any(SECRET_NAME in l for l in logs)
        assert not any(r.levelno >= logging.WARNING for r in caplog.records if r.name == "tattoo")
    finally:
        inst.stop()


def test_C10_3_technical_failure_and_recovery(tmp_path, monkeypatch, caplog):
    """
    Expected (před během): zatímco jiné spojení drží výhradní zámek DB (DB nedostupná):
      - POST approve → HTTP 503 (ne neošetřených 500), stav žádosti se nezměnil;
      - přesně jeden ERROR řádek technical_failure: komponenta database, operace „POST /reservations/<id>/approve“,
        typ chyby OperationalError „database is locked“, write_outcome=unknown…; bez jména klienta a SQL parametrů.
    Po uvolnění zámku: nezávislé ověření stavu (stále PENDING_APPROVAL) → teprve pak opakování → 200 CONFIRMED.
    """
    inst = Instance(tmp_path / "c10_failure.db", monkeypatch, lock_timeout=0.3)
    inst.start()
    lock = None
    try:
        res_id = inst.create(SECRET_NAME, at(10), at(11)).json()["id"]
        caplog.clear()

        # --- porucha: DB „nedostupná“ ---
        lock = sqlite3.connect(inst.db_path, isolation_level=None)
        lock.execute("BEGIN EXCLUSIVE")
        failed_at = datetime.now()
        resp = inst.approve(res_id)
        log(f"\n[C10-3] {failed_at:%H:%M:%S} POST /reservations/{res_id}/approve (DB zamčená) -> {resp.status_code} {resp.json()}")
        assert resp.status_code == 503

        # --- obnova DB ---
        lock.execute("ROLLBACK")
        lock.close()
        lock = None

        state = inst.persisted()
        log(f"[C10-3] uložený stav po obnově (sqlite3): {state}")
        assert state == [(res_id, "10:00", "11:00", "PENDING_APPROVAL")]  # výsledek neznámý → ověřeno, ne předpokládáno

        logs = app_logs(caplog)
        for line in logs:
            log(f"[C10-3] log: {line}")
        assert len(logs) == 1
        line = logs[0]
        assert line.startswith("ERROR ")
        for fragment in ("technical_failure", "component=database", f"POST /reservations/{res_id}/approve",
                         "OperationalError", "database is locked", "write_outcome=unknown"):
            assert fragment in line, fragment
        assert SECRET_NAME not in line and "SELECT" not in line and "UPDATE" not in line

        # --- obnova provozu: bezpečné opakování až po ověření stavu ---
        retry = inst.approve(res_id)
        log(f"[C10-3] opakování po obnově -> {retry.status_code} {retry.json()}")
        assert retry.status_code == 200 and retry.json()["status"] == "CONFIRMED"
        assert inst.persisted() == [(res_id, "10:00", "11:00", "CONFIRMED")]
    finally:
        if lock is not None:
            lock.close()
        inst.stop()


def test_C10_4_restart_and_recovery(tmp_path, monkeypatch, caplog):
    """
    Expected (před během): po zastavení a novém startu (nový engine nad stejným souborem DB)
    zůstává dříve CONFIRMED rezervace uložená beze změny a lze vytvořit i potvrdit další.
    Log: app_start → app_stop → app_start (v tomto pořadí); při násilném ukončení (kill -9) záznam app_stop nevznikne.
    """
    db_path = tmp_path / "c10_restart.db"

    # --- běh 1 ---
    inst = Instance(db_path, monkeypatch)
    inst.start()
    first = inst.create(SECRET_NAME, at(10), at(11)).json()["id"]
    assert inst.approve(first).status_code == 200
    before = inst.persisted()
    log(f"\n[C10-4] stav před zastavením: {before}")
    inst.stop()

    # --- běh 2: „nový proces“ ---
    inst2 = Instance(db_path, monkeypatch)
    inst2.start()
    try:
        after = inst2.persisted()
        log(f"[C10-4] stav po novém startu: {after}")
        assert after == before == [(first, "10:00", "11:00", "CONFIRMED")]

        second = inst2.create(SECRET_NAME, at(12), at(13)).json()["id"]
        resp = inst2.approve(second)
        log(f"[C10-4] další operace po restartu: approve -> {resp.status_code} {resp.json()}")
        assert resp.status_code == 200
        assert inst2.persisted() == [(first, "10:00", "11:00", "CONFIRMED"), (second, "12:00", "13:00", "CONFIRMED")]
    finally:
        inst2.stop()

    events = app_logs(caplog)
    for line in events:
        log(f"[C10-4] log: {line}")
    names = [l.split(" ")[1] for l in events]
    assert names == ["app_start", "app_stop", "app_start", "app_stop"]
    assert not any(SECRET_NAME in l for l in events)
