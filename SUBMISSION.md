# Final project submission / Závěrečné odevzdání

## 1. Identification / Identifikace

- Project / reservation domain: Rezervační systém tetovacího studia (tatéři = resources, klient podává žádost, tatér schvaluje) – `docs/intent-and-change.md` § Reservation domain
- Team / exercise group: Tetovačky / `DOPLNIT skupinu cvičení`
- Members (name, student ID): Česlárová, Rechbergová, Běčáková, Veselá – `DOPLNIT celá jména a osobní čísla`
- Repository URL: https://github.com/Eve-linnx/tattoo_reservation_system
- Final submitted commit/tag (note any differences from ZIP): `DOPLNIT: git rev-parse --short HEAD po posledním commitu` (ZIP = tento commit; kód aplikace se po `baa8fce` (C10) nezměnil, pozdější commity mění dokumentaci)
- Build, run, test instructions (path and section): `README.md` § Instalace a spuštění (kroky 1–3); testy: `cd src && python -m pytest -q` (28 testů); závislosti pevně připnuté v `requirements.txt`
- Test data/configuration instructions: databáze `tattoo_studio.db` se vytvoří při startu a obsahuje tatéry Jan Novák (id 1) a Elena Křížová (id 2); testy používají izolované soubory v `tmp_path`; `DATABASE_URL` a `LOG_FILE` – `README.md` § Logování a konfigurace

## 2. Product status / Stav produktu

| Function / rule | Specified | Designed | Implemented | Verified | Evidence or known gap |
|---|---|---|---|---|---|
| Create Reservation | YES | YES | YES | PARTLY | OP-01, REQ-01: `docs/spec/reservation-create.md`; `reservation_service.create_reservation`, `POST /reservations`; testy `test_create_outside_working_hours_throws_error`, `test_create_overlapping_confirmed_reservation_throws_error`, C10-2. Mezera: bez testů pro pauzu 29 min, `end<=start`, minulost, neznámého tatéra (I-03, `docs/evidence-and-evolution.md` § Risk Assessment) |
| Check Availability | YES | YES | PARTLY | NO | OP-02, REQ-02: `docs/spec/reservation-check-availability.md`; `reservation_service.check_availability` existuje, ale **nemá API endpoint** a není testován; dostupnost počítá frontend jinou logikou (`architecture-and-decisions.md` § N, I-02) |
| Confirm Reservation | YES | YES | YES (jako Approve) | YES | OP-03 je ve v0.2 nahrazena OP-05 (`docs/spec/reservation-confirm.md`, `reservation-approve.md`); viz řádek Approval workflow |
| Cancel Reservation | YES | YES | PARTLY | PARTLY | OP-04, REQ-05, BR-03: `reservation_service.cancel_reservation`, `POST /reservations/{id}/cancel`; testy `test_F2_*`, `test_F3_*` (`src/test_c06_regression.py`). **UI nemá ovládací prvek pro zrušení** |
| Approval workflow (C02 v0.2) | YES | YES | YES | YES | OP-05, REQ-04/06/07/08: `docs/spec/reservation-approve.md`; `approve_reservation` + zámek tatéra (ADR-01); testy `test_approve_*`, `test_F1_*`, TC-C08-01/02, `test_AC01..AC05` (C09), C10; `docs/diagrams.md` 9b, 9c OP-05 |
| Relevant business rules / invariant | YES | YES | YES | PARTLY | `docs/spec/reservation-rules.md` BR-01…BR-05; BR-02 (žádný překryv) ověřen F1 + TC-C08-02; BR-03 ověřen F2/F3; BR-04 (pauza 30 min) ověřen jen TC-C08-01 (přesně 30 min), kratší pauza bez testu; BR-05 `test_create_outside_working_hours_throws_error` |

## 3. Declared completed functionality / Deklarovaná dokončená funkcionalita

- Selected functionality (at least one; ideally the C03/C05/C07 thread): **Approve Reservation (OP-05)** – tatér schválí/zamítne čekající žádost
- User goal, scope and success outcome (1–3 sentences): Tatér rozhodne o žádosti `PENDING_APPROVAL`; schválení se provede jen bez kolize a bez porušení pauzy, vypršelá žádost (24 h) se označí `EXPIRED`, souběžná schválení kolidujících žádostí nechají `CONFIRMED` nejvýše jednu. Rozsah: backend API + agenda v UI; bez autentizace (demo PIN) a bez notifikací klientovi.
- Relevant main and alternative/failure scenario IDs: hlavní – schválení → `CONFIRMED` (TC-C08-01); chybové – kolize/překryv (TC-C08-02, BR-02), souběh (F1), expirace (AC-02/AC-03), nedostupná DB (C10-3)

| Existing artifact / claim | Exact path + locator (section, ID, diagram, class, method, test) |
|---|---|
| Requirements, scenarios and acceptance conditions | `docs/spec/reservation-approve.md` (OP-05, REQ-04/06/07/08); `docs/intent-and-change.md` § C08 / CR-01 (AC-01…AC-06) |
| Use case, activity and state views; business rules/invariants | `docs/diagrams.md` 9a, 9b (stavový diagram), 9c OP-05; `docs/spec/reservation-rules.md` BR-02, BR-04 |
| Architecture (ownership, interfaces, static/runtime view), relevant ADR | `docs/architecture-and-decisions.md` § C03 G (TO-BE architektura), H (sekvence Approve), ADR-01 + revize po C06 (F1) |
| Design sequence and class diagram | `docs/architecture-and-decisions.md` § C1 (doménový třídní model), § H (Approve Reservation Sequence) |
| Detailed design (unit, contract, significant logic and branches) | `docs/architecture-and-decisions.md` § C05 Detailed Design |
| Actual implementation and persistent state handling | `src/reservation_service.py`: `approve_reservation`, `_lock_resource`, `_is_expired`, `_overlaps`, `_too_close`; `src/main.py`: `api_approve_reservation`; `src/models.py`: `Reservation`, `ReservationStatus` |
| Verification cases (positive + relevant negative/boundary) | `src/test_reservation_service.py` (`test_approve_reservation_changes_state_to_confirmed`); `src/test_c08_cases.py` (TC-C08-01 pauza 30 min, TC-C08-02 překryv); `src/test_c06_regression.py` (`test_F1_*` souběh); `src/test_c09_cases.py` (AC-01 23:59 → `CONFIRMED`, AC-02/03 24:00/24:01 → `EXPIRED`) |
| Executed test results / oracle / tested version | `docs/evidence-and-evolution.md` § C05, § C08 (`230c45b`, nezávislý `sqlite3` oracle), § C09 (`24 passed`), § C10 (`baa8fce`, celá sada 28 passed, čistý venv 2026-12-09) |
| Related findings, changes and relevant operational/validation evidence (if applicable) | C06 F1–F3 (`docs/evidence-and-evolution.md` § C06); CR-01 (`docs/intent-and-change.md`); provoz: § C10 (log konfliktu, 503 při poruše DB, restart); validace: § C11 plán, § C12 **NOT RUN** |

- Known limitations / unverified claims within this scope: uživatelská validace (C12) neproběhla, takže srozumitelnost schvalování pro uživatele není ověřena; ověřeno jen na SQLite (na PostgreSQL NOT VERIFIED); konflikt jen kvůli pauze `_too_close` při schvalování nemá vlastní test; peer review CR-01 a clean checkout druhým členem NOT RUN (§ C09); bez autentizace (R-06, přijato).

## 4. Index of existing deliverables / Index existujících výstupů

| Assignment | Existing artifact locations, version / evidence / gap |
|---|---|
| C01 — Project Frame, review, engineering spike, walking skeleton | `docs/intent-and-change.md` (Project Frame); `docs/evidence-and-evolution.md` § C01 Engineering Spike A; `src/test_spike.py`; `README.md` § CP1 walking skeleton |
| C02 — Specification v0.1/v0.2, approval change, behavior verification | `docs/spec/*.md`, `docs/diagrams.md`; `docs/architecture-and-decisions.md` § Dopad změny C02; `docs/evidence-and-evolution.md` § C02 |
| C03–C04 — AS-IS, architecture, decisions, design, implementation/conformance | `docs/architecture-and-decisions.md` § C03 A (AS-IS), B–N (TO-BE, ADR-01, delta); `docs/evidence-and-evolution.md` § C03 Architecture Evidence (`test_architecture_service_does_not_depend_on_web_layer`). Samostatná C04 se nevyžaduje |
| C05 — Detailed design, derived tests, execution and DD/code consistency | `docs/architecture-and-decisions.md` § C05 Detailed Design; `docs/evidence-and-evolution.md` § C05 DD Verification Evidence; tag `v1.0-C05` (`592ec1b`) |
| C06 — Assessment of another team, received findings and owner disposition | `docs/evidence-and-evolution.md` § C06 (F1–F3, opravy `78c4c87`); `src/test_c06_regression.py` |
| C07/C08 (CP1) — A Technical Review, B Risks, C Six-slide Status Report | B Risks: `docs/evidence-and-evolution.md` § C07/C08 — B. Risk Assessment (R-01…R-07, I-01…I-04); ověření čistého spuštění: § C07/C08 (P4). **A Technical Review a C Status Report: v repozitáři nejsou, `DOPLNIT přiložením souborů nebo uvést NOT AVAILABLE`** |
| C08 — Controlled Change, baseline tests, impact/options and decision | `docs/intent-and-change.md` § C08 / CR-01; `docs/evidence-and-evolution.md` § C08 Controlled Change (TC-C08-01/02, baseline `230c45b`); `src/test_c08_cases.py`; tag `v1.1-C08` |
| C09 — Change outcome, review, integration/regression, build/CI, clean checkout, release | `docs/evidence-and-evolution.md` § C09 (Navazující ověření pro CR-01: implementace, `24 passed`); `src/test_c09_cases.py`. **Peer review, clean checkout druhým členem a release tag: NOT RUN, rozhodnutí HOLD** (viz tamtéž) |
| C10 — Four operational situations, observed outcomes and logs | `docs/evidence-and-evolution.md` § C10 (4× PASS, ukázky logu, závěr); `src/test_c10_cases.py`; `src/logging_config.py`; commit `baa8fce`. Skutečný restart `uvicorn`/`kill -9` NOT RUN |
| C11 — All four validation plans A–D | `docs/evidence-and-evolution.md` § C11 (společný základ + A, B, C, D, kontrola připravenosti); commit `144c522` |
| C12 — Executed validation, findings and conclusion | `docs/evidence-and-evolution.md` § C12 – **NOT RUN / BLOCKED** (nebyl zajištěn externí účastník); připravený postup `scripts/c12_helper.py` |

## 5. Final engineering conclusion / Závěrečné technické zhodnocení

- What can actually be delivered and demonstrated? Which evidence supports that claim? Lze předvést tok klient → žádost `PENDING_APPROVAL` → schválení/zamítnutí tatérem přes React UI a FastAPI s trvalým stavem v SQLite; schválení je chráněno proti kolizi, pauze, expiraci a souběhu. Důkaz: 28 automatizovaných testů (`cd src && python -m pytest -q`, čistý venv) a nezávislé čtení SQLite v C08/C10.
- Most important engineering decision and its trade-off (link to existing ADR/decision): ADR-01 (revize) – serializace schvalování zámkem řádku tatéra v databázi (`_lock_resource`). Výhoda: konzistence nezávisle na počtu instancí; cena: ověřeno jen na SQLite, jiná DB vyžaduje zopakovat test F1 (`docs/architecture-and-decisions.md` § ADR-01).
- What is still incomplete, failed, blocked or not verified? What risk or practical limitation follows? C12 validace neproběhla (BLOCKED), takže není ověřeno, že uživatel správně chápe rozdíl žádost/potvrzení. Check Availability nemá API endpoint ani test a UI má vlastní odlišnou logiku; Cancel nemá ovládání v UI; chybí autentizace (demo PIN), notifikace klientovi, peer review/clean checkout C09 a verze release; pauza `_too_close` má jen částečné testy.
- Release decision (READY / CONDITIONAL / HOLD) for the stated scope, with reasons and evidence references: **CONDITIONAL** pro lokální demo scope „žádost + schválení“: automatizovaná verifikace prošla (§ C09, § C10), ale podmínkou pro další vydání je provést validaci C12, doplnit peer review a clean checkout (§ C09) a vyřešit zjištěné mezery výše.
