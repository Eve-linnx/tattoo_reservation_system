# Rezervační systém – Tetovací studio

Tým: Tetovačky
Členové: Česlárová, Rechbergová, Běčáková, Veselá 
Repozitář: https://github.com/Eve-linnx/tattoo_reservation_system.git

## O projektu
Systém podporuje více tatérů (resources). Klienti si při vytváření žádosti volí konkrétního tatéra, u kterého si rezervují časový slot. Detailní popis domény je v [docs/intent-and-change.md](docs/intent-and-change.md).

## Stack
- **Backend:** Python 3.11+, FastAPI (API vrstva), SQLAlchemy + SQLite (persistence)
- **Frontend:** React (Vite), JavaScript
- **Testování:** pytest

Zdůvodnění výběru stacku je v [docs/architecture-and-decisions.md](docs/architecture-and-decisions.md).

## Instalace a spuštění (Lokální vývoj)

Projekt se skládá ze dvou oddělených částí, které musí běžet současně: backend API a frontendové UI.

### 1. Spuštění Backend API (FastAPI)
Z kořenové složky projektu nainstalujte závislosti, přejděte do složky src a spusťte uvicorn server:

    pip install -r requirements.txt
    cd src
    uvicorn main:app --reload

API poběží na http://localhost:8000 (dokumentace k API je dostupná na http://localhost:8000/docs).
Při prvním spuštění se automaticky vytvoří databáze tattoo_studio.db.

### 2. Spuštění Frontendu (React)
Přejděte do složky frontend, nainstalujte balíčky a spusťte vývojový server:

    cd frontend
    npm install
    npm run dev

Aplikace poběží typicky na http://localhost:5173 (přesný port vypíše konzole).

### 3. Spuštění automatizovaných testů (C03, C05, C06, C08, C09, C10)
Aplikace obsahuje sadu unit, architektonických a regresních testů napsaných v knihovně `pytest`:

- `test_reservation_service.py` – unit testy odvozené z C05 DD + architektonický test (C03),
- `test_c06_regression.py` – regresní testy k nálezům C06 F1–F3 (souběžné schválení, přechody stavů při zrušení, časová báze API).
- `test_c08_cases.py` – krokované test cases C08 (TC-C08-01/02) přes API a skutečnou persistenci; výpis kroků: `pytest -v -s test_c08_cases.py`.
- `test_c09_cases.py` – nové integrační testy expirace z C09 (AC-01 až AC-05).
- `test_c10_cases.py` – provozní situace C10 (úspěch, zamítnutá kolize, porucha DB, restart) včetně kontroly logů; výpis: `pytest -v -s test_c10_cases.py`.

Závislosti se instalují z kořenové složky projektu (krok 1), testy se spouští ze složky `src`:
```bash
pip install -r requirements.txt
cd src
pytest -v
```

### 4. Demo skript (Spike / Baseline v0.2)
Pro spuštění demonstračního skriptu (ověření persistence), použijte:

    cd src
    python test_spike.py

Skript vytvoří testovací SQLite databázi, uloží do ní rezervace, ověří business pravidla a načte data zpět z DB. Data jsou relativní k aktuálnímu datu. Detaily a výsledky jsou zapsané v [docs/evidence-and-evolution.md](docs/evidence-and-evolution.md).

## Logování a konfigurace (C10)
- Logger `tattoo` píše na stderr; volitelně i do souboru: `LOG_FILE=tattoo.log uvicorn main:app`.
- Databázi lze přepsat proměnnou `DATABASE_URL` (výchozí `sqlite:///./tattoo_studio.db`).
- Co se loguje (a proč) je v [docs/evidence-and-evolution.md](docs/evidence-and-evolution.md) § C10. Při nedostupné DB API vrací HTTP 503.

## Struktura repozitáře

    README.md
    docs/
      intent-and-change.md          # Project Frame
      architecture-and-decisions.md # Architektura, C03 AS-IS a rozhodnutí
      evidence-and-evolution.md     # Spike evidence a evoluce
      diagrams.md                   # Diagramy případů užití a stavů
      spec/                         # Detailní textové specifikace OP-01 až OP-05
    frontend/                       # React SPA klient (UI)
    src/
      main.py                       # FastAPI aplikace (Controller/API)
      logging_config.py             # Nastavení logování (C10)
      models.py                     # SQLAlchemy modely (Resource, Reservation)
      reservation_service.py        # Business logika (create/approve/cancel/availability)
      test_reservation_service.py   # Unit + architektonické testy (C03, C05)
      test_c06_regression.py        # Regresní testy k nálezům C06 (F1–F3)
      test_c08_cases.py             # C08 test cases TC-C08-01/02 (API + persistence)
      test_c10_cases.py             # C10 provozní situace a logy
      test_spike.py                 # Demo / Spike A - ověření persistence

## CP1 walking skeleton

Následující end-to-end cesta je plně funkční a runnable pro CP1:

1. **Uživatelská akce:** Klient v React UI vybere tatéra, časový slot a odešle formulář.
2. **API volání:** Frontend odešle POST /reservations na běžící FastAPI backend.
3. **Validace a business logika:** Backend zkontroluje formát, pracovní dobu a ověří databázové kolize vůči již potvrzeným rezervacím.
4. **Persistence:** Systém uloží novou rezervaci do databáze (tattoo_studio.db) s výchozím stavem PENDING_APPROVAL.
5. **Odpověď a UI:** Backend vrátí HTTP 200/201 s ID rezervace. Frontend uživateli zobrazí potvrzení o zaevidování žádosti.