# C01 Engineering Spike - A – Persistence

## Question / unknown
Umíme rezervaci skutečně uložit do databáze, znovu ji načíst a ověřit,
že business pravidla (žádný překryv + 30minutová pauza mezi rezervacemi
stejného tatéra) fungují tak, jak očekáváme?

## What we did
- Vytvořili jsme SQLAlchemy modely `Resource` a `Reservation` (viz `src/models.py`)
- Napsali jsme funkci `create_reservation`, která před uložením rezervace
  zkontroluje:
  1. že se nepřekrývá s žádnou existující CONFIRMED rezervací stejného tatéra
  2. že je dodržena minimální 30minutová pauza před/po jiné CONFIRMED rezervaci
- Vytvořili jsme testovací skript `src/test_spike.py`, který:
  1. založí testovací SQLite databázi
  2. vytvoří tatéra (Resource)
  3. vytvoří první rezervaci a potvrdí ji (DRAFT → CONFIRMED)
  4. pokusí se vytvořit překrývající se rezervaci → očekáváme chybu
  5. pokusí se vytvořit rezervaci příliš blízko té první (méně než 30 min
     pauza) → očekáváme chybu
  6. vytvoří platnou rezervaci s dostatečným odstupem → očekáváme úspěch
  7. načte všechny rezervace z DB zpět a ověří jejich počet a stavy

## Observed result
Skript proběhl úspěšně (`python src/test_spike.py`), všechny testované
scénáře odpovídaly očekávání:
- překrývající se rezervace byla zamítnuta
- rezervace bez dostatečné pauzy byla zamítnuta
- platná rezervace byla úspěšně uložena a po znovunačtení z DB odpovídala
  vloženým datům


## Decision / what changes because of the result
Business pravidla (overlap + pauza) fungují spolehlivě už na úrovni
persistence vrstvy, takže je nebudeme duplikovat v API vrstvě (FastAPI
endpoint bude pouze volat `create_reservation` a případnou výjimku
převede na HTTP chybu). Tím se pravidlo definuje jen na jednom místě
a walking skeleton (C03/C04) na tuto funkci může přímo navázat.

---

## C02 - Evidence a evoluce (Baseline v0.2)

Tento blok mapuje, jakým způsobem jsou požadavky a doménová pravidla ze specifikací (Baseline v0.2) implementovány v běžícím kódu, a shrnuje evoluci architektury.

### 1. Mapování specifikace na kód (Traceability)
* **BR-01 (Interval semantics):** Implementováno v pomocných funkcích `_overlaps` a `_too_close` a pojistkou na začátku `create_reservation` (konec musí být po začátku).
* **BR-02 (Exclusive Resource) a BR-04 (Minimální pauza):** Implementováno v `check_availability`, `create_reservation` a `approve_reservation` dotazem na stávající `CONFIRMED` rezervace a kontrolou limitu `MIN_PAUSE_MINUTES = 30`.
* **BR-03 (Cancellation policy):** Implementováno uvnitř metody `cancel_reservation`. Metoda kontroluje, zda je `current_time` před časem začátku.
* **BR-05 (Pracovní doba):** Vynuceno pomocí metody `_check_working_hours`, volané při `create_reservation`.
* **REQ-07 (Expirace žádostí):** **PARTLY.** Metoda `expire_old_reservations` překlápí `PENDING_APPROVAL` žádosti starší než 24 hodin do `EXPIRED`, ale v běžícím produktu ji nic nevolá (žádný endpoint ani job) – automatická expirace tedy neprobíhá. Řeší C08 CR-01 (`docs/intent-and-change.md`).
* **REQ-08 (Kontrola při schvalování):** Implementováno v metodě `approve_reservation`. Systém těsně před schválením (`is_approved=True`) znovu ověří kolize vůči již potvrzeným rezervacím.

### 2. Evoluce: Změna z v0.1 na v0.2
* **Změna stavů (models.py):** Stav `DRAFT` byl nahrazen za `PENDING_APPROVAL`. Byly přidány nové koncové stavy `REJECTED` (pro zamítnutí) a `EXPIRED` (vypršení).
* **Úprava byznys logiky (reservation_service.py):** Zanikla metoda `confirm_reservation`. Vznikla nová metoda `approve_reservation`, kterou ovládá tatér (parametr `is_approved`).
* **Nový architektonický driver (Časovač):** Pro splnění požadavku REQ-07 byla naprogramována metoda `expire_old_reservations`. Do budoucna (C03) se počítá s jejím automatizovaným spouštěním na pozadí.

## C03 — Architecture Evidence
**Architektonické pravidlo:** Doménová vrstva (`reservation_service.py`) nesmí nijak záviset na HTTP/Webovém frameworku (`FastAPI`).
**Kontrola:** Napsán automatizovaný test `test_architecture_service_does_not_depend_on_web_layer`, který parsuje AST strom souboru `reservation_service.py` a kontroluje, že se v něm nevyskytuje žádný import z FastAPI.
**Výsledek:** Test PASSED. Implementace splňuje návrh.

## C05 DD Verification Evidence

**Tests derived from DD:**
| DD element / decision | What must hold? | Test level | Test case |
|---|---|---|---|
| failure behavior | Rezervace mimo pracovní dobu (9-18) je zamítnuta. | unit | `test_create_outside_working_hours_throws_error` |
| failure behavior | Překryv s CONFIRMED rezervací vyhodí konflikt. | unit | `test_create_overlapping_confirmed_reservation_throws_error` |
| state transition | Úspěšné schválení změní stav na CONFIRMED. | unit | `test_approve_reservation_changes_state_to_confirmed` |
| state transition | Neodbavené žádosti starší 24h přejdou do EXPIRED. | unit | `test_expire_old_reservations_changes_status_to_expired` |
| failure behavior | Nelze zrušit (CANCEL) rezervaci, jejíž start_time již nastal. | unit | `test_cancel_after_start_time_throws_error` |

*Selected level logic:*
Zvolili jsme Unit testy na úrovni Service vrstvy s in-memory SQLite databází. Ověřujeme tím design rozhodnutí vložit veškerou byznys a stavovou logiku do `reservation_service.py` tak, aby byla plně odizolovaná od HTTP vrstvy.

**Unit/component tests executed:**
Ano, 5 testů spuštěno přes `pytest` (vše PASSED) na `v1.0-C05`. Po C06 doplněno 11 regresních testů v `src/test_c06_regression.py` (viz § C06).

**Design ↔ implementation mismatch:**
| DD decision | Implemented? | Evidence | Action |
|---|---|---|---|
| 30min hygienická pauza | YES | `reservation_service.py:_too_close` (pokryto jen kódem, test chybí – C06 D4) | keep, doplnit test |
| Pracovní doba 9:00 - 18:00 | YES | `reservation_service.py:_check_working_hours` | keep |
| Zákaz storna po startu | PARTLY na `v1.0-C05` → YES od `78c4c87` | service OK (`test_cancel_after_start_time_throws_error`), ale API předávalo `utcnow()` – C06 F3; po opravě `test_F3_*` | update code (hotovo) |
| Bezpečný přechod stavů (lifecycle) | NO na `v1.0-C05` → YES od `78c4c87` | cancel přepisoval `REJECTED`/`EXPIRED` na `CANCELLED` – C06 F2; po opravě `test_F2_*` | update code (hotovo) |
| Lock při schvalování (ADR-01) | NO na `v1.0-C05` → YES od `78c4c87` | zámek v kódu chyběl – C06 F1; po opravě `test_F1_*` | update code + update DD/ADR (hotovo) |
| Automatická expirace (REQ-07) | PARTLY | funkce existuje, nic ji nevolá | DEFER → C08 CR-01 |

**Resolution:**
~~Nebyly nalezeny žádné neshody mezi návrhovým záměrem a skutečnou implementací.~~ Toto tvrzení na `v1.0-C05` neplatilo – C06 assessment potvrdil tři neshody (F1–F3). Opraveny v `78c4c87`, DD aktualizováno (`architecture-and-decisions.md` § C05, revize). Podrobnosti viz § C06 níže.

**Remaining design risk:**
Kód currently neřeší notifikace klientovi (např. e-mail po změně stavu na CONFIRMED), což bude vyžadovat budoucí implementaci Observer patternu nebo event fronty, aby to neblokovalo hlavní HTTP thread.

**Commit/tag:**
v1.0-C05 (`592ec1b`) – původní stav; opravy `78c4c87` (větev `fix/c06-findings`).

---

## C06 Internal Evidence Assessment

**Assessed baseline:** `v1.0-C05` → `592ec1b` (Merge PR #11). Hodnotil tým Cinema Seat Reservation (Procházka, Ševeček, Adámek, Urban), formulář: `SWI_C06_Assessment_Form.md`.
**Fix baseline:** `78c4c87` (větev `fix/c06-findings`), reporting tag bude `v1.1-C08`.

**Verified findings:**
| ID | Source | Claim | Expected | Observed na `592ec1b` |
|---|---|---|---|---|
| F1 | C03 ADR-01, H1 + C02 REQ-04/BR-02 | Při souběžném schvalování kolidujících žádostí uspěje nejvýše jedna; zajišťuje DB lock | 1× `CONFIRMED`, 1× `ReservationConflictError` | obě `CONFIRMED`, `with_for_update` v kódu není (a na SQLite by nic nezamkl) |
| F2 | C02 stavový diagram 9b, OP-04 + C05 „Bezpečný přechod stavů“ | Do `CANCELLED` vede jen `PENDING_APPROVAL`/`CONFIRMED`; `REJECTED`/`EXPIRED` jsou koncové | cancel `REJECTED`/`EXPIRED` → zamítnuto | stav přepsán na `CANCELLED` |
| F3 | C02 BR-03, OP-04 | Zrušit lze jen při `now < start` | API cancel po začátku → HTTP 400 | API porovnávalo `utcnow()` s lokálním `start_time` → zrušení prošlo až 1 h (CET) / 2 h (CEST) po začátku |

**Owner disposition:**
| Finding | Disposition | Reason / evidence | Action / closure evidence |
|---|---|---|---|
| F1 | **ACCEPTED — change required** | Reprodukováno vlastním testem `test_F1_concurrent_approve_of_colliding_requests_at_most_one_confirmed` na `592ec1b`: FAIL (`[CONFIRMED, CONFIRMED]`). Souhlasíme i s doplňkem hodnotitele, že `with_for_update()` na SQLite nezamyká. | `78c4c87`: zámek řádku tatéra `_lock_resource()` + re-read stavu + rollback při chybě; ADR-01 revidováno, H1 a C05 DD aktualizovány. Test PASS; s vypnutým zámkem FAIL (test opravdu ověřuje zámek). |
| F2 | **ACCEPTED — change required** | Reprodukováno: `test_F2_cancel_of_terminal_state_is_refused[REJECTED/EXPIRED]` na `592ec1b` FAIL. | `78c4c87`: `CANCELLABLE_STATES` guard v `cancel_reservation()`; C05 decision table; activity diagram OP-04 doplněn. Testy PASS (+ pozitivní a idempotentní případy). |
| F3 | **ACCEPTED — change required** | Reprodukováno: `test_F3_api_cancel_after_start_is_refused` (TestClient nad `main.app`) na `592ec1b` FAIL; navíc `created_at` byl v UTC, ale `create` porovnával s lokálním časem. | `78c4c87`: všude lokální čas (`main.py` cancel, `models.py` `created_at`); rozhodnutí zapsáno v G4 a BR-*. Testy PASS včetně hranice `now == start`. |

**Actions / justified no-change decisions:**
- Vedle F1–F3 jsme z checklistu převzali i tato PARTLY/NO zjištění:
  - B2 (demo `test_spike.py` padá na pevném datu) → opraveno v `78c4c87`, viz § C07/C08 Ověření čistého spuštění;
  - R3/R4 (spec stále mluví o `DRAFT`) → spec aktualizována na `PENDING_APPROVAL`, OP-03 označena jako superseded;
  - D1 (DD neobsahuje Cancel/Expire, odkaz na zaniklou OP-03) → C05 DD revidováno;
  - odkazy na řádky v C03 Části A → nahrazeny odkazy na funkce.
- **A2 – Check Availability ve frontendu:** ACCEPTED — no immediate change. Backend pravidla BR-02/BR-04 vynucuje při create i approve, invariant tedy není ohrožen; frontend je jen přísnější (blokuje i `PENDING_APPROVAL`, 24 h předstih). Zapsáno jako známá odchylka (`architecture-and-decisions.md` § N) a riziko.
- **Q1–Q3 (C04 N/A):** souhlasíme – zadání C04 Quality & Measurement nebylo; sekce „C04 — Část B–M“ přejmenována na pokračování C03.

**Remaining evidence gaps:**
- REQ-07: automatická expirace v produktu neprobíhá → C08 CR-01.
- D4: `_too_close` (pauza), `end <= start`, rezervace v minulosti, neznámý tatér a reject větev nemají vlastní unit test (kód je podle hodnotitele správně, chybí evidence).
- D5: `test_cancel_after_start_time_throws_error` testuje `start + 10 min` a `PENDING_APPROVAL`; hranici `now == start` a `CONFIRMED` nyní pokrývá `test_F3_service_cancel_exactly_at_start_is_refused`.
- Autorizace: schválit/zrušit může kdokoli se znalostí ID (spec předpokládá autorizovaného tatéra) – známé omezení mimo rozsah CP1.
- Zámek z ADR-01 je ověřen na SQLite; na PostgreSQL ověřen není (runtime projektu je SQLite).

---

## C07/C08 — Ověření čistého spuštění podle README (P4)

**Baseline:** `78c4c87` (větev `fix/c06-findings`), datum 2026-11-05.
**Postup:** kopie repozitáře (jen soubory sledované gitem, bez `*.db`, `venv`, `node_modules`) do prázdného adresáře + nové virtuální prostředí, pak kroky README v pořadí.
**Prostředí:** Windows 11, Python 3.14.3, Node 24.15.0 / npm 11.12.1. Nainstalováno z `requirements.txt` (bez pinů): fastapi 0.162.0, starlette 1.10.0, SQLAlchemy 2.1.8, pydantic 2.14.3, uvicorn 0.54.0, pytest 9.2.0, httpx 0.28.1.

| # | Krok README | Příkaz | Výsledek |
|---|---|---|---|
| 1 | Instalace závislostí (z kořene) | `pip install -r requirements.txt` | PASS |
| 2 | Testy | `cd src && pytest -v` | PASS – 17/17 (6 C03/C05 + 11 C06) |
| 3 | Demo | `cd src && python test_spike.py` | PASS – create → reject → approve → expire → cancel |
| 4 | Backend | `cd src && uvicorn main:app` | PASS – `GET /resources` vrací 2 tatéry; `POST /reservations` → `PENDING_APPROVAL`; `/approve` → `CONFIRMED`; `/cancel` → `CANCELLED`; opakovaný `/cancel` → `CANCELLED` (idempotence) |
| 5 | Frontend | `cd frontend && npm install && npm run build` | PASS – build bez chyb (`npm run dev` ověřen nebyl, jde o dlouhodobě běžící server) |

**Nalezené problémy a opravy (vše v `78c4c87`):**
| Problém | Dopad | Oprava |
|---|---|---|
| `test_spike.py` mělo natvrdo datum 10. 10. 2026 (v minulosti) | demo padalo `ValueError: Nelze vytvořit rezervaci v minulosti` (C06 B2) | data relativní k dnešku (+7 dní) |
| Demo padalo `UnicodeEncodeError` na Windows konzoli s kódováním cp1252 | demo nešlo spustit v běžném terminálu / při přesměrování výstupu | `sys.stdout.reconfigure(encoding="utf-8")` |
| README sekce 3: `pip install` uvedeno „ve složce src“ (soubor je v kořeni), chyběl konec bloku kódu | instalace podle README selže, zbytek README se vykreslil jako kód | přepsáno, demo přesunuto do sekce 4 |
| Chyběla závislost `httpx` | API testy (FastAPI `TestClient`) na čistém prostředí nejdou spustit | přidáno do `requirements.txt` |

**Zbývající riziko (stav po 1. běhu):** `requirements.txt` neměl pevné verze – čisté prostředí nainstalovalo novější verze než vývojové (FastAPI 0.162 vs. 0.141). Testy prošly, ale budoucí verze mohou chování změnit (např. zastaralé `@app.on_event`). → opatření R-03.

**Opakované čisté spuštění s připnutými verzemi (R-03), 2026-11-05:**
- `requirements.txt` připnut na přesnou sadu z 1. čistého běhu (5 přímých + 19 tranzitivních balíčků, `colorama` jen pro Windows). Podle metadat (`Requires-Python`) všechny podporují Python >= 3.11, nejpřísnější jsou SQLAlchemy 2.1.8 a Starlette 1.10.0.
- Nová kopie repozitáře + nové venv: `pip install -r requirements.txt` PASS; `pip freeze` = obsah `requirements.txt`; `pytest` 19/19 PASS (C03/C05 + C06 + C08); `python test_spike.py` PASS; `uvicorn main:app`: `/resources`, create → `PENDING_APPROVAL`, approve → `CONFIRMED`, cancel → `CANCELLED` PASS.
- Neověřeno: instalace na Pythonu 3.11 (na stroji je jen 3.14) a na jiném OS než Windows.
- Pozn. pro vývojáře: lokální prostředí se staršími verzemi je potřeba přeinstalovat (`pip install -r requirements.txt`).

---

## C08 — Controlled Change: evidence

Change Request, Impact Matrix, Options a rozhodnutí: `docs/intent-and-change.md` § C08 / CR-01.

### Krok 0 — výchozí baseline

| Položka | Hodnota |
|---|---|
| Commit | `230c45b` (větev `docs/c06-c08-sync`; kód beze změny od `78c4c87`) |
| Spec | Baseline v0.2: REQ-06, REQ-07, REQ-08, BR-01, BR-02, BR-04 (`docs/spec/reservation-approve.md`, `reservation-rules.md`), stavový diagram 9b |
| Architektura | ADR-01 (revize po C06 – zámek tatéra), G3, H1 |
| Runtime | Windows 11, Python 3.14.3, FastAPI 0.141.1, Starlette 1.6.0, SQLAlchemy 2.0.53, SQLite 3.50.4, pytest 9.1.1, httpx 0.28.1 |
| DB schéma | `Base.metadata.create_all` z `src/models.py` (tabulky `resources`, `reservations`), bez migrací / verze schématu |
| Testovací konfigurace | izolovaná souborová SQLite v `tmp_path` pytestu, nová pro každý běh; produkční `tattoo_studio.db` se nepoužívá; žádná hesla ani tajemství |
| Příprava dat | test data vytváří test přes API (`POST /reservations`, `/approve`), tatér `R1` vložen přímo (id=1, 09:00–18:00) |
| Příkaz | `cd src && pytest -v -s test_c08_cases.py` |

### C08 / TC-C08-01 — Schválení žádosti s přesně 30min pauzou (pozitivní)

**Test basis / risk:** REQ-06, REQ-08, BR-01 (`[start, end)`), BR-02, BR-04 („přesně 30 minut je přípustných“) @ v0.2; riziko R-01.
**Baseline, setup, command:** viz Krok 0; `src/test_c08_cases.py::test_TC_C08_01_approve_with_exact_30min_pause_succeeds`.
**Preconditions + roles + initial state:** izolovaná DB; tatér R1; role tatéra (API bez autentizace – známé omezení). B1 a B2 vytvořeny jako `PENDING_APPROVAL`, poté tatér schválí B1.
**Test data:** den D = dnes + 7 dní, lokální čas Europe/Prague. B1 = R1 [10:00, 11:00) `CONFIRMED`; B2 = R1 [11:30, 12:30) `PENDING_APPROVAL`.
**Úprava proti vzoru zadání:** sousední [10,11) a [11,12) by u nás byly konflikt (BR-04 vyžaduje 30 min pauzu), proto pozitivní hranice = přesně 30 min mezera.

| # | Action / input | Expected BEFORE execution | Actual AFTER execution (run 1 / run 2) | Evidence |
|---|---|---|---|---|
| 1 | Obnovit izolovaná data R1, B1, B2 | B1 `CONFIRMED`, B2 `PENDING_APPROVAL` | nová DB `c08_run1.db` / `c08_run2.db`, data vytvořena přes API | log testu |
| 2 | Nezávisle přečíst uložené intervaly a stavy (sqlite3) | `(1, 10:00, 11:00, CONFIRMED)`, `(2, 11:30, 12:30, PENDING_APPROVAL)` | `[(1, '10:00', '11:00', 'CONFIRMED'), (2, '11:30', '12:30', 'PENDING_APPROVAL')]` / totéž | log `krok 2` |
| 3 | `POST /reservations/2/approve {"is_approved": true}` | HTTP 200, `CONFIRMED` | `200 {'id': 2, 'status': 'CONFIRMED'}` / totéž | log `krok 3` |
| 4 | Znovu načíst committed stav z persistence (sqlite3) | obě `CONFIRMED`, bez překryvu, pauza 30 min | `[(1, '10:00', '11:00', 'CONFIRMED'), (2, '11:30', '12:30', 'CONFIRMED')]` / totéž | log `krok 4` |
| 5 | Reset dat a opakování se stejnými vstupy | stejný výsledek | run 2 = run 1 (assert v testu) | test PASS |

**Final postcondition / independent persisted-state oracle:** přímý SQL dotaz `SELECT id, start_time, end_time, status FROM reservations` – dvě `CONFIRMED`, `[10:00,11:00)` a `[11:30,12:30)`.
**Verdict:** **PASS** (2026-11-05, `230c45b`).
**What is NOT covered:** souběžné schválení (pokrývá `test_F1_*`); pauza 29 min (kratší než povolená) – není samostatný test (C06 D4).

### C08 / TC-C08-02 — Schválení žádosti, která se překrývá s potvrzenou (negativní)

**Test basis / risk:** REQ-08, BR-02 @ v0.2; OP-05 alternativní výsledek „kolize při schvalování → schválení zamítne“; riziko R-01.
**Baseline, setup, command:** viz Krok 0; `src/test_c08_cases.py::test_TC_C08_02_approve_of_overlapping_request_is_rejected`.
**Preconditions + roles + initial state:** jako TC-C08-01. Pořadí: B1 i B2 vzniknou jako `PENDING_APPROVAL` (create kontroluje jen proti `CONFIRMED`, takže překryv dvou čekajících žádostí je přípustný), pak tatér schválí B1.
**Test data:** den D = dnes + 7 dní. B1 = R1 [10:00, 11:00) `CONFIRMED`; B2 = R1 [10:30, 11:30) `PENDING_APPROVAL`.
**Pozn.:** opačné pořadí ze vzoru (nejdřív `CONFIRMED` B1, pak create překrývající B2) přes API nejde – create ho odmítne (REQ-01). To je správné chování, ne blokace testu.

| # | Action / input | Expected BEFORE execution | Actual AFTER execution (run 1 / run 2) | Evidence |
|---|---|---|---|---|
| 1 | Resetovat a připravit R1, B1, B2 | jen B1 `CONFIRMED` | nová DB, data přes API | log testu |
| 2 | Nezávisle přečíst výchozí uložený stav | časový překryv existuje, ale jen jedno `CONFIRMED` | `[(1, '10:00', '11:00', 'CONFIRMED'), (2, '10:30', '11:30', 'PENDING_APPROVAL')]` / totéž | log `krok 2` |
| 3 | `POST /reservations/2/approve {"is_approved": true}` | konflikt odmítnut: HTTP 400 s důvodem | `400 {'detail': 'Rezervaci nelze schválit, čas už je obsazen.'}` / totéž | log `krok 3` |
| 4 | Přečíst uložený stav po rollbacku (sqlite3) | B1 beze změny `CONFIRMED`, B2 není `CONFIRMED` (zůstává `PENDING_APPROVAL`) | `[(1, '10:00', '11:00', 'CONFIRMED'), (2, '10:30', '11:30', 'PENDING_APPROVAL')]` / totéž | log `krok 4` |
| 5 | Zopakovat po resetu | reprodukovatelný výsledek | run 2 = run 1 | test PASS |

**Final postcondition / independent persisted-state oracle:** přímý SQL dotaz – právě jedno `CONFIRMED` pro R1 v intervalu [10:00, 11:30).
**Verdict:** **PASS** (2026-11-05, `230c45b`).
**What is NOT covered:** dvě souběžně schvalované kolidující žádosti (pokrývá `test_F1_concurrent_approve_*`, PASS); konflikt jen kvůli pauze (`_too_close`) – bez samostatného testu.

### Navazující ověření pro CR-01 (C09)
Test basis CR-01 (AC-01..AC-06): `docs/intent-and-change.md` § CR-01 → „If ACCEPT“.

**C09 implementation record (working tree, after commit pending):**

- **Before:** `230c45b` / kódová baseline `78c4c87`; `PENDING_APPROVAL` žádost bylo možné schválit i po 24 hodinách.
- **Implemented delta:** `approve_reservation()` nyní po získání zámku a obnovení stavu ověřuje hranici `created_at <= current_time - 24h`. Při překročení uloží `EXPIRED`, provede commit a vyvolá `ReservationExpiredError`; API vrací HTTP 400. Stejná helper podmínka se používá i v `expire_old_reservations()`.
- **Specification/config:** REQ-07 byl zpřesněn na „24 hodin nebo déle“ a expirace při pokusu o schválení. Schéma databáze se nemění, limit zůstává 24 hodin a časová báze je lokální `datetime`.
- **Automated command:** `cd src && pytest -q -s test_c09_cases.py test_c08_cases.py test_c06_regression.py test_reservation_service.py`
- **Observed result:** `24 passed` (2026-11-19). C09 testy ověřily 23:59 → `CONFIRMED`, 24:00 a 24:01 → HTTP/service odmítnutí a trvale uložený `EXPIRED`, dále mladší `REJECTED`. C08/C06 regrese prošly.
- **Integration boundary:** FastAPI `TestClient` → SQLAlchemy → izolovaná souborová SQLite; výsledný stav je ověřen samostatným `sqlite3` čtením mimo ORM/API.
- **Peer review:** **NOT RUN** – musí doplnit jiný člen týmu, včetně kontroly pořadí zámek → refresh → expiry guard → commit.
- **Clean checkout:** **NOT RUN** – druhý člen musí zopakovat instalaci, testy a smoke check podle README v novém adresáři.
- **Release identity:** **PENDING** – po review a clean checkout vytvořit after commit/tag, uvést artefakt, runtime, lockované závislosti a log.
- **Decision:** **HOLD** do dokončení peer review, clean checkoutu a after commitu. Implementace a automatizované testy jsou hotové; samotné `24 passed` není release approval.

---

## C07/C08 — B. Risk Assessment

Reporting baseline: `230c45b` (2026-11-05). Klasifikace: L × I (1–2 LOW, 3–4 MEDIUM, 6–9 HIGH). Actual residual se snižuje jen tam, kde je opatření zavedeno **a ověřeno**.

| ID | Kategorie | Příčina → nejistá událost → důsledek | Initial L/I | Zdůvodnění L/I |
|---|---|---|---|---|
| R-01 | Technical / Quality | Kontrola kolize a zápis při schválení nebyly atomické → dva tatéři / dvojklik schválí kolidující žádosti současně → double booking, porušení BR-02 | L=3 / I=3 → **HIGH (9)** | reprodukováno v C06 (F1); porušuje zásadní invariant |
| R-02 | Technical / Quality | API porovnávalo UTC s lokálním časem → klient zruší rezervaci po jejím začátku → tatér přijde o termín, porušení BR-03 | L=3 / I=2 → **HIGH (6)** | reprodukováno v C06 (F3) pro každé zrušení v okně 1–2 h |
| R-03 | Release / Operation | `requirements.txt` bez pevných verzí → čistá instalace před obhajobou stáhne novou nekompatibilní verzi (např. odstranění `@app.on_event`) → aplikace/testy na CP nepůjdou spustit | L=2 / I=3 → **HIGH (6)** | už teď se čistá instalace liší (FastAPI 0.162 vs. 0.141 lokálně); `on_event` je zastaralé |
| R-04 | People / Resources | Všechny opravy C06/C08 dělala jedna členka (Rechbergová) → ostatní neumí při Technical Design Review obhájit zámek, časovou bázi a CR → ztráta bodů CP1, single point of failure | L=2 / I=2 → **MEDIUM (4)** | znalost je zatím jen u jedné osoby; obhajoba je týmová |
| R-05 | Scope / Requirements | CR-01 volí línou expiraci → stakeholder čeká, že vypršelé žádosti zmizí samy (a ve frontendu dál blokují sloty) → přepracování na Option B před CP2 | L=2 / I=2 → **MEDIUM (4)** | rozhodnutí podmíněné souhlasem stakeholdera, peer review zatím chybí |
| R-06 | Security / Privacy | API nemá autentizaci, admin PIN je natvrdo ve frontendu → kdokoli se znalostí ID schválí/zruší cizí rezervaci → ztráta důvěry, neoprávněná změna rezervace | L=1 / I=3 → **MEDIUM (3)** | aplikace běží jen lokálně pro demo (nízká L), dopad na rezervace by byl zásadní |
| R-07 | Scope / Requirements | Pravidlo dostupnosti duplikované ve frontendu s jinou sémantikou → UI zablokuje volný slot (PENDING, 24 h předstih) → klient si nezarezervuje dostupný termín | L=2 / I=1 → **LOW (2)** | odchylka existuje (§ N), backend invariant chrání, dopad jen na UX |

| ID | Strategy | Treatment & owner / due | Treatment evidence | Expected residual | Actual residual | Acceptance & contingency | Monitoring / trigger |
|---|---|---|---|---|---|---|---|
| R-01 | MITIGATE | zámek tatéra v `approve_reservation` (ADR-01 revize) + concurrency test; Rechbergová; hotovo 2026-11-05 | `78c4c87`; `test_F1_concurrent_*` PASS, s vypnutým zámkem FAIL; TC-C08-01/02 PASS | L=1 / I=3 → MEDIUM (3) | **L=1 / I=3 → MEDIUM (3)** – ověřeno na SQLite; na PostgreSQL NOT VERIFIED | přijímá tým; při přechodu na jinou DB zopakovat test F1 | trigger: změna DB, víc API instancí, test F1 selže |
| R-02 | MITIGATE | jedna časová báze (lokální čas) v API i `created_at`; Rechbergová; hotovo 2026-11-05 | `78c4c87`; `test_F3_*` PASS (vč. hranice `now == start` a API se skutečnými hodinami) | L=1 / I=2 → LOW (2) | **L=1 / I=2 → LOW (2)** | přijímá tým; předpoklad: server v Europe/Prague (G4) | trigger: nasazení na server v jiné zóně, klient v jiné zóně |
| R-03 | MITIGATE | připnout verze (`requirements.txt` podle ověřeného čistého prostředí) a zopakovat čistou instalaci; Rechbergová; hotovo 2026-11-05 | připnuté `requirements.txt`; opakované čisté spuštění PASS (§ C07/C08 Ověření čistého spuštění) | L=1 / I=3 → MEDIUM (3) | **L=1 / I=3 → MEDIUM (3)** – ověřeno na Windows + Python 3.14; Python 3.11 a jiný OS NOT VERIFIED | contingency: předem připravené venv na prezentačním notebooku | trigger: čistá instalace / `pytest` selže, nová major verze FastAPI/Starlette |
| R-04 | MITIGATE | 30min walkthrough pro tým (ADR-01, F1–F3, CR-01) + každá členka sama spustí README a testy; Rechbergová; do 2026-11-08 | – | L=1 / I=2 → LOW (2) | **NOT VERIFIED** | přijímá tým; contingency: technické dotazy směřovat na Rechbergovou | trigger: členka neumí vysvětlit F1/CR-01, chybí na prezentaci |
| R-05 | MITIGATE | peer review CR-01 spolužákem + potvrzení stakeholdera (role tatéra) před C09; Rechbergová; do C09 | CR-01 zapsán (`docs/intent-and-change.md`), review chybí | L=1 / I=2 → LOW (2) | **NOT VERIFIED** | při nesouhlasu přejít na Option B | trigger: review/stakeholder požaduje proaktivní vypršení |
| R-06 | ACCEPT | žádné opatření v CP1; zdokumentováno jako známé omezení (9a, OP-01, C06 Remaining gaps); Rechbergová | dokumentace `230c45b` | L=1 / I=3 → MEDIUM (3) | **L=1 / I=3 → MEDIUM (3)** (beze změny, vědomě přijato) | přijímá tým pro CP1; před nasazením mimo localhost nutná autentizace | trigger: nasazení mimo localhost, požadavek na role |
| R-07 | ACCEPT | zdokumentováno jako odchylka (§ N); náprava = budoucí CR (endpoint `GET /availability`) | dokumentace `230c45b` | L=2 / I=1 → LOW (2) | **L=2 / I=1 → LOW (2)** | přijímá tým | trigger: stížnost na blokovaný volný slot, změna pravidla dostupnosti |

**Open issues (už nastalé problémy, ne rizika):**
| ID | Issue | Dopad | Owner | Next action |
|---|---|---|---|---|
| I-01 | REQ-07: automatická expirace v produktu neprobíhá | žádost lze schválit i po 24 h | Rechbergová | implementace CR-01 Option A v C09 |
| I-02 | Check Availability nemá API endpoint, frontend počítá jinak (§ N) | duplicitní pravidlo, odchylka od REQ-02 | tým | rozhodnout o CR po CP1 |
| I-03 | Chybějící testy: `_too_close` (pauza 29 min), `end <= start`, minulost, neznámý tatér, reject větev (C06 D4) | evidence pravidel BR-04/BR-01 jen kódem | Rechbergová | doplnit unit testy |
| I-04 | Peer reviewer CR-01 není doplněn | rozhodnutí C08 bez nezávislého review | Rechbergová | doplnit jméno a výsledek review |


---

## C10 — Provozní situace a logy

**Testovaný commit:** `baa8fce` (kód a testy C10; celá sada `pytest`: 28 passed, 2026-12-09). Pozdější commit mění jen dokumentaci, `requirements.txt` a `.gitignore`, ne testovaný kód.
**Prostředí:** lokálně, izolované soubory SQLite v `tmp_path` (testovací data, žádná produkční DB), lokální čas studia.
**Příkaz:** `cd src && pytest -v -s test_c10_cases.py` (výpis skutečných odpovědí, stavu z DB a řádků logu).
**Stav provedení:** `4 passed` (2026-12-09, macOS, Python 3.13.1, pytest 9.1.1). Do prostředí bylo nutné doinstalovat `httpx2` (vyžaduje ho `starlette.testclient`; jinak chyba už při importu testu) – verze 2.18.1 je nově připnutá v `requirements.txt`.

### Změny v kódu kvůli C10 (minimální)

| Změna | Proč |
|---|---|
| `src/logging_config.py` – logger `tattoo` (stderr, volitelně soubor `LOG_FILE`) | v aplikaci dosud žádné logování nebylo, technická porucha by nezanechala diagnostiku |
| `main.py`: start/stop aplikace přes `lifespan` → `app_start` / `app_stop` | restart musí být vidět v záznamech (nahradilo `@app.on_event`) |
| `main.py`: handler `SQLAlchemyError` → ERROR `technical_failure …` + HTTP **503** | dříve neošetřené 500 bez kontextu operace; zápis se po chybě nesmí slepě opakovat |
| `main.py`: INFO `business_rejection …` u konfliktu (create/approve) a expirace | doménové zamítnutí ≠ chyba; záznam je jen jeden řádek bez osobních údajů |
| `main.py`: `DATABASE_URL` z prostředí, `hide_parameters=True` | testovací instance s jinou/neplatnou DB; SQL parametry (jméno klienta) se nedostanou do výjimek ani logů |
| `main.py`: inicializace DB přesunuta z importu do startu | při nedostupné DB aplikace nespadne bez záznamu, ale zaloguje `startup_init` |

### Záznam situací

| Situace | Očekávaný a skutečný výsledek | Jak jste správnost ověřili | Co ukazují logy / je log potřeba? |
|---|---|---|---|
| Úspěšné potvrzení | **Očekáváno:** `POST /reservations` → 200 `PENDING_APPROVAL`; `POST …/approve` → 200 `CONFIRMED`. **Skutečně:** `200 {'id': 1, 'status': 'PENDING_APPROVAL', …}`, poté `200 {'id': 1, 'status': 'CONFIRMED'}` – shoda. | odpověď API + nezávislé `SELECT` přes `sqlite3`: jedna řádka `CONFIRMED` `[10:00,11:00)` | **Log není potřeba.** Test ověřuje, že aplikační log je prázdný; důkazem je odpověď a stav DB (access log serveru zaznamená požadavek a status). |
| Zamítnutá kolize | **Očekáváno:** `approve` překrývající se žádosti B2 → 400 „čas už je obsazen“; B1 `CONFIRMED`, B2 stále `PENDING_APPROVAL`; nové překrývající `create` → 400 a nic se neuloží. **Skutečně:** approve → `400 {'detail': 'Rezervaci nelze schválit, čas už je obsazen.'}`; stav `[(1,'10:00','11:00','CONFIRMED'), (2,'10:30','11:30','PENDING_APPROVAL')]`; create → `400 {'detail': 'Rezervace se překrývá s existující rezervací id=1.'}`, počet řádků v DB beze změny – shoda. | odpověď API + `SELECT` přes `sqlite3` po zamítnutí (stav beze změny, 2 řádky) | **Ano, jeden INFO řádek** `business_rejection operation=… reason=conflict …`. Důvod: odpověď vidí jen klient, ale tatér/provozovatel chce zpětně vědět, že došlo k pokusu o double booking. Úroveň INFO (ne WARNING/ERROR), protože nejde o technickou chybu a nemá spouštět alarm; bez jména klienta. |
| Technická porucha a obnova | **Očekáváno:** při zamčené DB (jiné spojení drží `BEGIN EXCLUSIVE`, timeout 0,3 s) `approve` → **503**, stav žádosti beze změny; jeden ERROR řádek s časem, operací, typem chyby a `write_outcome=unknown…`. Po uvolnění zámku a ověření stavu → opakování `approve` → 200 `CONFIRMED`. **Skutečně:** `503 {'detail': 'Služba je dočasně nedostupná (databáze)…'}` v 23:12:00; po uvolnění zámku stav `[(1,'10:00','11:00','PENDING_APPROVAL')]`; opakování → `200 CONFIRMED` – shoda. | po uvolnění zámku `SELECT` přes `sqlite3`: žádost `PENDING_APPROVAL` (tj. zápis neproběhl) → teprve pak opakování; po něm `CONFIRMED` | **Ano, ERROR řádek je nezbytný** – z odpovědi 503 se nedá poznat kdy, kde ani proč. Řádek obsahuje: čas, `component=database`, `operation=POST /reservations/<id>/approve`, `error_type=OperationalError`, `detail=…database is locked`, `write_outcome=unknown_verify_db_state_before_retry`. Nesmí obsahovat SQL ani jméno klienta (testováno). **Log neprokázal stav DB** – ten byl ověřen zvlášť. |
| Restart aplikace | **Očekáváno:** po zastavení a novém startu (nový engine, stejný soubor DB) zůstává `CONFIRMED` rezervace beze změny a další `create` + `approve` projdou. **Skutečně:** stav před zastavením i po novém startu `[(1,'10:00','11:00','CONFIRMED')]`; další `create` + `approve` → `200 CONFIRMED` (id 2) – shoda. **Pozn.:** restart je v testu simulován v jednom procesu (zastavení lifespanu, nový engine nad stejným souborem), proto má `pid` v obou startech stejnou hodnotu. | `SELECT` přes `sqlite3` před zastavením a po startu (identické) + stav po další operaci | **Ano, start a stop:** `app_start pid=… db=…`, `app_stop pid=…` v pořadí start → stop → start → stop. Při násilném ukončení (`kill -9`, výpadek stroje) `app_stop` nevznikne – absence záznamu o zastavení pak sama o sobě signalizuje neřádné ukončení. |

**Relevantní ukázky logu** (z běhu 2026-12-09; cesta k DB zkrácena):

```
2026-12-09T23:12:00.238 INFO tattoo business_rejection operation=approve_reservation reason=conflict reservation_id=2
2026-12-09T23:12:00.242 INFO tattoo business_rejection operation=create_reservation reason=conflict resource_id=1
2026-12-09T23:12:00.606 ERROR tattoo technical_failure component=database operation=POST /reservations/1/approve error_type=OperationalError detail=OperationalError: database is locked write_outcome=unknown_verify_db_state_before_retry
2026-12-09T23:12:00.643 INFO tattoo app_start pid=55565 db=sqlite:///…/c10_restart.db
2026-12-09T23:12:00.670 INFO tattoo app_stop pid=55565
2026-12-09T23:12:00.678 INFO tattoo app_start pid=55565 db=sqlite:///…/c10_restart.db
```

Úspěšná operace (C10-1) nezanechala žádný aplikační záznam (test ověřuje prázdný seznam). Žádný řádek neobsahuje jméno klienta ani SQL.

**Ruční ověření na běžící instanci přes `uvicorn`** – **NOT RUN** (testy simulují restart a poruchu v testovacím procesu; skutečný restart procesu, `kill -9` a neplatná `DATABASE_URL` zatím nebyly vyzkoušeny):

1. Neplatná konfigurace: `cd src && DATABASE_URL=sqlite:////neexistuje/x.db uvicorn main:app` → očekávám ERROR `operation=startup_init`, aplikace nastartuje a každý požadavek vrací 503; poté start s platnou DB.
2. Restart: spustit `uvicorn main:app`, potvrdit rezervaci, zastavit Ctrl+C (log `app_stop`), spustit znovu (log `app_start`), `GET /reservations`.
3. Soubor logu: `LOG_FILE=c10.log uvicorn main:app` – log přežije restart procesu.

### Závěr

- **Které události má smysl logovat:** start/stop procesu, technické poruchy závislostí (DB) a doménová zamítnutí, která jsou auditně zajímavá (konflikt, expirace, protože mění stav). Neloguje se běžný úspěch (stačí odpověď + stav DB + access log) ani validační chyby klienta (špatný čas, mimo pracovní dobu) – byl by to šum.
- **Co logy skutečně zjistily:** u poruchy čas (23:12:00.606), operaci (`POST /reservations/1/approve`), typ chyby (`OperationalError: database is locked`) a že výsledek zápisu je neznámý; u zamítnutí důvod a ID; u restartu sled `app_start` → `app_stop` → `app_start`. Z logu se **nedalo poznat**, zda se zápis provedl – to ukázal až `sqlite3` dotaz (`PENDING_APPROVAL`).
- **Co bylo nutné ověřit jinak:** stav databáze (nezávislý `sqlite3` dotaz) – log říká, jak aplikace reagovala, ne zda se zápis skutečně provedl; správnost potvrzení a odmítnutí ověřuje odpověď API a uložený stav.
- **Omezení:** porucha je simulována zámkem SQLite (reverzibilní, izolovaná DB); úplná nedostupnost serveru DB (PostgreSQL apod.) a víceinstanční provoz **NOT VERIFIED**. Logy zatím nemají korelační ID požadavku.

| Situace | Verdikt |
|---|---|
| Úspěšné potvrzení | PASS |
| Zamítnutá kolize | PASS |
| Technická porucha a obnova | PASS (porucha simulována zámkem SQLite; úplný výpadek serveru DB nevyzkoušen) |
| Restart aplikace | PASS (simulovaný restart v jednom procesu; skutečný restart `uvicorn` – NOT RUN) |

## C11 — Plán validace produktu (A–D; návrh pro C12, zatím neprovedeno)

Tento záznam připravuje čtyři odlišné validační postupy pro skutečný rezervační systém studia. Je to plán, nikoli zpráva o výsledcích. Uživatelské studie A–D nebyly provedeny; jejich stav je **NOT RUN** a žádný jejich výsledek ani PASS se před C12 nevyplňuje. Automatizované testy a dřívější evidence C08/C10 nejsou výsledkem těchto studií.

### Společný základ

| Položka | Základ pro všechny varianty |
|---|---|
| Produkt a verze | Tým Tetovačky, Tattoo Reservation System, repozitář [Eve-linnx/tattoo_reservation_system](https://github.com/Eve-linnx/tattoo_reservation_system). Návrh připraven 2026-12-09 nad HEAD `ac7c3286c3bb4415a4678ef3302220a69091a619` (C10 baseline; kód této verze je `baa8fce`). C11 dokument je rozpracován v pracovním stromu nad tímto commitem; nebyl vytvořen commit dokumentační změny. Backend Python 3.11+, FastAPI, SQLAlchemy/SQLite; UI React/Vite. Běžné spuštění: backend z `src` příkazem `python -m uvicorn main:app --reload`, UI z `frontend` příkazem `npm run dev`. |
| Zamýšlený uživatel a použití | Klient vybírá tatéra, typ sezení a čas a posílá žádost. Tatér v agendě žádost schválí nebo zamítne. Pro C11 jsou spolužáci z jiných týmů pouze proxy uživatelé, ne reprezentativní klienti studia. |
| Hlavní uživatelský cíl | Získat skutečně požadovaný termín a poznat, zda jde pouze o žádost (`PENDING_APPROVAL`), nebo již o tatérem potvrzený termín (`CONFIRMED`). Samotné odeslání formuláře rezervaci nepotvrzuje. |
| Podporované rozhraní a běžná dokumentace | React UI obsahuje klientský rezervační formulář a agendu personálu; REST API dokumentace je na běžící instanci `/docs`, spuštění popisuje `README.md`. Samostatná příručka pro koncové uživatele není součástí repozitáře; účastníkům se předá pouze běžné UI, nikoli technická OpenAPI dokumentace. |
| Prostředí a počáteční data | Spouštět pouze lokální backend a React UI nad samostatným souborem `/tmp/tattoo-reservation-c11-ac7c328.sqlite3`; nikdy nepoužívat sdílenou či produkční DB. Po zastavení backendu lze testovací data resetovat odstraněním pouze tohoto konkrétního souboru (`rm -f /tmp/tattoo-reservation-c11-ac7c328.sqlite3`) a novým startem. Start aplikace založí tatéry Jan Novák (`resource_id=1`) a Elena Křížová (`resource_id=2`); rezervace začíná prázdná. Pro scénáře s předvyplněnou žádostí či potvrzeným termínem tým ji připraví předem přes skutečné API a zaznamená ID, datum i stav do interního formuláře. Rezervace připravovaná pro UI musí mít v `client_name` také produktový štítek tatéra a služby, např. `[Jan Novák - Krátké sezení]`: `GET /reservations` nevrací `resource_id` a UI při filtrování kalendáře používá tento štítek. Termín volí tým před sezením: pracovní den, více než 24 hodin v budoucnu, zobrazený v kalendáři a nekolidující s jinými daty, pokud scénář neurčí jinak. |
| Zprovoznění pro studii | Z kořene repozitáře: v terminálu 1 `cd src` a `DATABASE_URL=sqlite:////tmp/tattoo-reservation-c11-ac7c328.sqlite3 python -m uvicorn main:app --reload`; v terminálu 2 `cd frontend`, `npm ci` (při prvním spuštění) a `npm run dev`. Otevřít URL UI vypsanou Vite (obvykle `http://localhost:5173`) a ověřit, že backend běží na `http://127.0.0.1:8000`; `/docs` zpřístupňuje OpenAPI. V čerstvé DB ověřit `GET /resources` (dva tatéři) a `GET /reservations` (prázdný seznam). |
| Testovací identita a bezpečnost dat | Používat pouze syntetické jméno `C11 Test Klient` a kontakt `c11@example.invalid` (případně bez telefonu), nikdy osobní kontakt účastníka. UI má demonstrační PIN personálu `1234`, který je pevně zapsán v klientském JavaScriptu; funguje jen pro lokální demonstraci a není skutečnou autentizací. Nepouštět studii nad veřejně dostupnou instancí. |
| Nezávislé ověření skutečného výsledku | Po úloze zkontrolovat `GET /reservations`, najít ID, čas a stav; následně nezávisle přečíst SQLite soubor přes Python `sqlite3`, např. `cd src && python -c "import sqlite3; c=sqlite3.connect('/tmp/tattoo-reservation-c11-ac7c328.sqlite3'); print(c.execute('SELECT id, resource_id, start_time, end_time, status FROM reservations ORDER BY id').fetchall()); c.close()"`. Dotaz záměrně nečte jméno ani kontakt. Zaznamenat zvlášť, co účastník usoudil z obrazovky a co skutečně ukázala API/DB. Modální hláška po odeslání dokazuje jen přijetí žádosti, ne `CONFIRMED`. |
| Hranice studie | Jedno až několik krátkých sezení s proxy účastníky a syntetickými daty nevypovídá o všech klientech, provozu studia ani dlouhodobém používání. Aplikace nemá notifikaci klientovi po schválení, přihlášení klienta ani ovládání zrušení v UI; backendový `cancel_reservation` zatím nemá API endpoint. Tyto funkce proto neslibujeme ani netestujeme jako hotové. |
| Verze záznamu | C11 návrh v tomto dokumentu, připraven nad uvedeným HEAD. Commit, který bude obsahovat tento dokument, doplní tým při jeho vytvoření; pracovní podklad není vydaná verze produktu. |

**Záznam výsledků A–D:** `NOT RUN` — kolonky pro pozorování a zjištění níže zůstávají prázdné do C12.

### A — Pozorované uživatelské úlohy

**Validační otázka:** Dokáže klient podat srozumitelnou žádost o vhodný termín a dokáže tatér samostatně rozhodnout o čekající žádosti, aniž by si uživatel zaměnil žádost za potvrzení?

**Postup pro tým (interní protokol):**

1. Provést dvě úlohy odděleně; každou začít s novou/resetovanou izolovanou DB. Úlohu klienta začít s prázdným seznamem. Pro úlohu tatéra předem vytvořit přes API jednu budoucí, nekolidující žádost syntetického klienta; do `client_name` zahrnout syntetický kontakt a štítek `[Jan Novák - Střední sezení]`. Zkontrolovat `PENDING_APPROVAL` a že záznam zobrazuje agenda.
2. Účastník dostane pouze příslušnou kartu níže, běžné UI a přístup. Moderátor přečte zadání beze změny, neukazuje klikací cestu, nevysvětluje očekávaný stav a nenapovídá. Pokud je nutná pomoc, zaznamenat přesné znění a čas; nejprve dát neutrální pobídku „Co byste zkusil/a dál?“. Zastavit úlohu, pokud účastník požádá nebo hrozí zadání skutečných osobních údajů.
3. Pozorovatel zapisuje každý smysluplný krok a jeho čas, chyby/omyl, návraty, spontánní komentáře, žádosti o pomoc a poskytnutou pomoc. Čas měří od přečtení karty do oznámení, že je hotovo nebo že účastník končí.

**Karty pro účastníka (neobsahují interní postup):**

- **A1 – Klient:** „Chcete si u Jana Nováka domluvit střední tetovací sezení v některý z následujících pracovních dnů. Najděte termín, který by vám vyhovoval, a předejte studiu svou žádost. Použijte testovací jméno a e-mail uvedené moderátorem; nevkládejte své skutečné kontaktní údaje.“
- **A2 – Tatér:** „Jste tatér a máte chvíli na vyřízení žádosti od klienta C11 Test Klient. Prohlédněte si ji a rozhodněte, jak s ní naložíte. Až budete hotov/a, řekněte, co podle vás nyní platí pro tento termín.“ Moderátor poskytne pouze PIN lokálního dema, je-li potřeba; neřekne účastníkovi, kterou volbu provést.

**Předem dané vyhodnocení:** U každé úlohy oddělit dokončení produktu od samostatnosti a porozumění. A1 je produktově dokončena, když účastník odešle odpovídající žádost a nezávislý stav obsahuje právě jednu odpovídající `PENDING_APPROVAL` rezervaci; porozumění je správné, pokud účastník řekne, že žádost čeká na rozhodnutí a není ještě potvrzeným termínem. A2 je produktově dokončena, když aplikace přijme účastníkovu volbu a uložený stav jí odpovídá (`CONFIRMED` nebo `REJECTED`). U obou samostatně zaznamenat, zda k dokončení došlo bez pomoci, s pomocí, nebo vůbec, a zda účastník správně popsal skutečný stav. Konfliktní/chybovou odpověď, neuloženou volbu či chybnou domněnku o potvrzení nezaměňovat za úspěšný výsledek; dokončení s nápovědou nepočítat jako dokončení bez nápovědy.

**Pozorovací formulář (vyplní se až při C12):**

| Úloha / čas od začátku | Pozorovaný krok nebo citace | Chyba / váhání / návrat | Pomoc (přesné znění) | Čas kroku |
|---|---|---|---|---|
| A1 |  |  |  |  |
| A2 |  |  |  |  |

| Výsledek k doplnění po sezení | Záznam |
|---|---|
| Čas do konce; dokončeno bez pomoci / s pomocí / nedokončeno |  |
| Účastníkem deklarovaný výsledek a jistota |  |
| ID a skutečný stav ověřený přes API + SQLite (bez kontaktu) |  |
| Odchylka mezi deklarací a skutečným stavem |  |
| Zjištění / výsledek C12 (ponechat prázdné do provedení) |  |

**Důkaz:** anonymizovaný pozorovací formulář, časy, kód HTTP odpovědi/ID a odpovídající stav API a SQLite; bez osobních údajů. **Limit:** ukazuje proveditelnost dvou konkrétních úloh a potíže těchto proxy uživatelů, nikoli podíl úspěšných budoucích zákazníků ani spokojenost reprezentativního vzorku.

### B — Strukturovaný rozhovor + použití

**Validační otázka:** Jaké informace a ujištění klient očekává při žádosti o termín a odpovídá tomu skutečný rozdíl mezi odeslanou žádostí a potvrzením v aplikaci?

**Podklad pro účastníka:** „Jste člověk, který zvažuje rezervaci tetování v tomto studiu. Projděte si běžné UI a zkuste najít a odeslat žádost o střední sezení u Jana Nováka v termínu, který vám vyhovuje. Použijte pouze testovací kontaktní údaje; řekněte nahlas, co si myslíte, že se děje.“ Nedávat žádné navádění k tlačítkům ani správné odpovědi.

**Pět otevřených otázek (položit v uvedeném pořadí):**

1. „Jak si obvykle domlouváte podobný termín a co je pro vás v tom postupu důležité?“
2. „Podle čeho byste si v této situaci vybíral/a tatéra, službu a čas?“
3. „Co byste očekával/a, že se stane po odeslání žádosti?“
4. „Co jste během práce v aplikaci očekával/a nebo čemu jste si nebyl/a jistý/á?“
5. „Jak byste zjistil/a, zda je termín skutečně potvrzený, a co byste potřeboval/a vědět dál?“

**Postup a záznam:** Otázky 1–3 položit před sondou, 4–5 po ní. Odpovědi zaznamenat anonymně; citovat doslova pouze se souhlasem, jinak psát poznámky a oddělit pozorování od interpretace. Jedinou praktickou sondou je výše uvedené skutečné hledání a odeslání žádosti v UI. Předem vybrat vhodný pracovní den více než 24 h dopředu; resetovat DB. Změřit, zda a jak účastník nalezne čas, odešle žádost a co po odeslání tvrdí, že se stalo.

**Kritéria a interpretace:** U každého tématu spárovat: (a) očekávání vyjádřené v odpovědích 1–3, (b) pozorované chování a text UI, (c) závěrečnou interpretaci v odpovědích 4–5 a (d) skutečný stav `PENDING_APPROVAL`/`CONFIRMED` z API a SQLite. Za rozpor považovat zejména tvrzení, že termín je potvrzen, když databáze ukazuje pouze žádost; zaznamenat také, zda účastník správně pochopil text modálního potvrzení. Nesčítat kvalitativní odpovědi jako procento uživatelů.

**Důkaz:** anonymizované poznámky k pěti odpovědím, pozorovací časová osa, znění obrazovky a ID/stav ověřené nezávisle. **Limit:** rozhovor zachycuje deklarované potřeby a očekávání jedné proxy osoby; pozitivní slovní hodnocení ani odpovědi samy o sobě nedokazují funkčnost nebo budoucí chování klientů.

| Záznam rozhovoru po C12 | Odpověď / poznámka (zatím prázdné) |
|---|---|
| Q1 |  |
| Q2 |  |
| Q3 |  |
| Q4 |  |
| Q5 |  |
| Sonda: kroky, čas, pomoc |  |
| Očekávání vs. UI vs. API/DB |  |
| Zjištění / výsledek C12 |  |

### C — Scénářové akceptační posouzení

**Validační otázka:** Splňuje současný tok dvě předem vymezená očekávání: rozlišit žádost od potvrzení a nezaložit žádost na již obsazeném čase bez nabídky použitelné alternativy?

**Scénáře, interní kritéria a účastnické podklady** (kritéria a přípravu dat účastník nedostává):

| Scénář / uživatelský význam | Předem dané akceptační podmínky | Karta pro účastníka / námitky | Ověření reálného výsledku |
|---|---|---|---|
| **C1 – Odeslat žádost a získat rozhodnutí tatéra.** Klient chce krátké sezení u Jana v budoucí pracovní den. | UI přijme žádost jako `PENDING_APPROVAL`, agenda ji zobrazí a po schválení stejné ID přejde do `CONFIRMED`. Klient rozliší žádost od potvrzeného termínu. | Klient: „Najděte u Jana Nováka termín krátkého sezení, který vám vyhovuje, a předejte studiu svou žádost.“ Tatér: „Prohlédněte si novou žádost C11 Test Klient a rozhodněte, jak s ní naložíte. Řekněte, co podle vás nyní platí.“ Otázka k vhodnosti: „Co pro vás tento výsledek znamená a co byste ještě potřeboval/a vědět?“ | Ověřit ID po klientském odeslání a po rozhodnutí přes `GET /reservations` a nezávislý SQLite readback; očekávané stavy jsou nejprve `PENDING_APPROVAL`, poté `CONFIRMED`. |
| **C2 – Najít volný čas po kolizi.** U Jana je potvrzené sezení 10:00–11:00; klient chce krátké sezení v 10:30 a může zvážit alternativu. | UI označí 10:30 jako obsazený a nepovolí odeslání; v DB nepřibude kolidující žádost. Slot 11:30 respektuje 30minutovou pauzu a lze jej odeslat jako `PENDING_APPROVAL`; původní rezervace zůstane `CONFIRMED`. | Klient: „Chcete krátké sezení u Jana Nováka a zvažujete čas 10:30. Zjistěte, jaké možnosti vám systém nabízí; pokud chcete, předejte studiu žádost o jiný čas.“ Otázka k vhodnosti: „Který výsledek by vám umožnil rozhodnout, jak pokračovat?“ | Interně připravit potvrzenou rezervaci 10:00–11:00 a ověřit ji před úlohou. Po pokusu ověřit počet řádků, ID/čas/stav přes API a SQLite; pokud účastník zvolí 11:30, ověřit novou `PENDING_APPROVAL` a nezměněný původní `CONFIRMED`. |

Tým předá jen kartu příslušného scénáře, testovací kontaktní údaj a přístup; nepředá interní kritéria ani seed postup.

**Postup interního týmu:** C1 a C2 provést jako dvě oddělená běžící sezení s resetem DB mezi nimi. Pro C1 předat běžící UI účastníkovi, vytvořit žádost jako klient a schválení vykoná účastník v agendě tatéra (nebo samostatný proxy tatér); po každé změně zachytit ID a ověřit stav. Pro C2 předem připravit rezervaci přes `POST /reservations` pro `resource_id=1`, zvolený budoucí pracovní den `[datum]T10:00:00`–`[datum]T11:00:00` a `client_name` obsahující `[Jan Novák - Krátké sezení]`; následně ji potvrdit přes `POST /reservations/{id}/approve` s `{"is_approved":true}`. Před předáním UI ověřit stejné ID se stavem `CONFIRMED` přes API i SQLite. Zaznamenat, zda 10:30 bylo rozpoznáno jako nedostupné, zda účastník zkusil 11:30 a zda rozuměl výslednému stavu. Příprava dat/API je interní a účastníkovi se neukazuje.

**Otázky k vhodnosti po každém scénáři:** „Jaký výsledek jste v této situaci potřeboval/a?“ a „Co byste potřeboval/a vědět, než byste podle něj jednal/a?“ Odpovědi zachytit otevřeně, bez žádání o formální „schválení“ produktu.

**Interpretace a důkaz:** Kritérium u každého scénáře označit až v C12 jako splněné/nesplněné/nejasné a přiložit pozorovaný důvod, nikoli jen pocit účastníka. Důkaz tvoří kroky UI, záznam zobrazeného výsledku, API a přímý SQLite stav před/po, včetně ověření, že počet řádků a stav původní rezervace odpovídají scénáři. Hodnocení účastníka je oddělené stanovisko proxy zadavatele; není formálním zákaznickým schválením.

| Scénář | Pozorování / námitka po C12 | API/DB důkaz (doplnit po provedení) | Kritérium: splněno / nesplněno / nejasné |
|---|---|---|---|
| C1 |  |  |  |
| C2 |  |  |  |
| Zjištění / výsledek C12 |  |  |  |

**Limit:** Posouzení ověřuje dvě popsané podmínky s proxy osobou, nikoli všechny obchodní podmínky studia, souhlas skutečného zákazníka ani spolehlivost provozu. Scénář C2 testuje zobrazení a uložení v aktuálním lokálním UI; nevypovídá o souběžných klientech se zastaralým kalendářem.

### D — Krátký realistický pilot

**Validační otázka:** Dokáže dvojice v roli klienta a tatéra projít jedním souvislým tokem od výběru termínu přes žádost až k rozhodnutí tatéra a správně popsat, kdy je čas závazně potvrzen?

**Karta účastníka — realistický pracovní příběh (souvislý text):**

> Jste klientem tetovacího studia a chcete střední sezení u Eleny Křížové v některý z příštích pracovních dnů. Najděte termín, který vám vyhovuje, a předejte studiu žádost; použijte testovací jméno a e-mail od moderátora, nikoli své skutečné údaje. Poté žádost převezme tatér studia, který ji posoudí a rozhodne, jak s ní naložit. Na závěr každý z vás řekne, co podle něj nyní pro tento termín platí a co by očekával dál.

**Počáteční podmínky, délka a běžná dokumentace:** Čerstvá izolovaná DB se dvěma výchozími tatéry a bez rezervací. Tým předem zvolí pracovní den více než 24 h v budoucnu a ověří, že se termín i délka středního sezení vejdou do pracovní doby. Pilot plánovat přibližně na 15–20 minut. Účastníci používají běžné UI a README pro základní přístup; klientská uživatelská příručka není k dispozici. Demo PIN předat jen účastníkovi v roli tatéra. API dokumentaci, seed data, očekávané stavy a databázový oracle účastníkům nepředávat. Ideálně dva proxy účastníci; případné přepnutí rolí u jedné osoby zaznamenat.

**Postupné změny v příběhu (interní plán, ne technický návod):**

1. Klient vybere službu, tatéra a termín a odešle žádost s testovacím kontaktem.
2. Tatér převezme tutéž žádost v agendě a samostatně rozhodne o schválení nebo zamítnutí.
3. Oba účastníci popíší, co se změnilo a co by čekali jako další krok. Tým výslovně nevyvolá dojem, že systém posílá klientovi oznámení; taková funkce neexistuje.

**Co a kdy pozorujeme:** Při výběru sledujeme orientaci a očekávání dostupnosti; při odeslání chyby, pomoc, čas a výklad modálního potvrzení; při předání žádosti tatérovi nalezení záznamu a rozhodnutí; při debriefu výklad stavu a očekávání další komunikace. Zapisovat časy, kroky, váhání, chyby, opakované pokusy, přesné výroky a každou nápovědu; výroky klienta a tatéra držet odděleně.

**Skutečný stav v klíčových bodech:**

| Událost / čas | Pozorování, citace či chyba | Pomoc | Deklarovaný stav klienta/tatéra | ID a nezávislý stav API/SQLite |
|---|---|---|---|---|
| Po výběru |  |  |  |  |
| Po odeslání žádosti |  |  |  | ověřit stejné ID se stavem `PENDING_APPROVAL` |
| Po rozhodnutí tatéra |  |  |  | ověřit stejné ID se stavem `CONFIRMED` nebo `REJECTED` |
| Debrief |  |  |  |  |
| Výsledek C12 (`NOT RUN` do provedení) |  |  |  |  |

Odpověď obrazovky porovnat s `GET /reservations` a nezávislým readbackem SQLite; zaznamenat odděleně skutečný stav a přesvědčení účastníka. Dokončení s pomocí odlišit od dokončení bez pomoci.

**Dvě otázky pro závěrečný debrief:** „Co bylo v tomto postupu nejasné nebo odlišné od vašich očekávání?“ „Co byste potřeboval/a vědět nebo udělat dál při skutečném použití?“ Odpovědi jsou kvalitativní podklady, ne formální hlasování o přijetí.

**Limit pilotu:** Jde o jeden krátký průchod se syntetickými daty a proxy účastníky; netestuje produkční zátěž, dlouhodobé používání, notifikace, bezpečnost skutečného PINu, práci s reálnými osobními údaji ani správnost návrhu tetování. Žádné skutečné oznámení klientovi systém neposílá.

### Kontrola připravenosti před C12

- [x] Každá metoda používá doložené funkce a rozhraní aplikace.
- [x] Účastnické podklady neobsahují databázový oracle, správný klikací postup ani očekávané technické stavy.
- [x] Interní kritéria jsou stanovena předem a tvrzené dokončení se ověří readbackem.
- [x] Lokální spuštění, výchozí data a reset izolované DB byly ověřeny.
- [x] U všech metod jsou uvedeny limity a hranice proxy účastníka.
- [x] Je zaznamenán produktový baseline commit; dokumentační změna zůstává v pracovním stromu bez nového commitu.
- [x] Skutečné výsledky A–D jsou prázdné a označené `NOT RUN`.

**Metoda/metody, které se skutečně provedou v C12:** upřesní cvičící později.


---

## C12 — Provedení validace: NOT RUN (BLOCKED)

**Stav: validační studie C12 nebyla provedena.** Zadání vyžaduje alespoň jednoho účastníka mimo tým, který aplikaci nezná. Před termínem odevzdání se žádný takový účastník nepodařilo zajistit, proto je C12 označeno **BLOCKED / NOT RUN**, nikoli PASS. Nevznikla žádná pozorování, odpovědi ani měření a nic z tohoto cvičení se nesmí číst jako validační výsledek.

| Položka | Záznam |
|---|---|
| Metoda a otázka | Plánovaná metoda: **A – pozorované uživatelské úlohy** (A1 klient, A2 tatér) podle § C11 → „A — Pozorované uživatelské úlohy“. Otázka: dokáže klient podat srozumitelnou žádost a tatér samostatně rozhodnout, aniž uživatel zamění žádost (`PENDING_APPROVAL`) za potvrzení (`CONFIRMED`)? |
| Provedení | **NOT RUN** – bez účastníka, bez data, bez testované verze. |
| Výsledky | Žádné. |
| Zjištění | Žádná. Tvrzení „uživatel rozliší žádost od potvrzení a tatér rozhodne samostatně“ **není validováno**; opírá se pouze o verifikaci (automatizované testy C08–C10), která není validací pro uživatele. |
| Rozhodnutí | Připravený protokol C11 a pomocný skript `scripts/c12_helper.py` (seed úlohy A2 přes API a nezávislé čtení SQLite) zůstávají v projektu a lze je použít beze změny. Validaci provést před jakýmkoli skutečným nasazením. |
| Omezení | Funkčnost z pohledu uživatele (srozumitelnost textu potvrzení, orientace v agendě) je **neověřená**; dosavadní evidence ověřuje jen chování systému, ne zda mu uživatel rozumí. Metody B–D také NOT RUN. |
