import os
from contextlib import asynccontextmanager
from datetime import datetime, time

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker, Session

from logging_config import setup_logging
from models import Base, Resource, Reservation, ReservationStatus
from reservation_service import (
    create_reservation,
    approve_reservation,
    cancel_reservation,
    check_availability,
    ReservationConflictError,
    ReservationExpiredError,
    OutsideWorkingHoursError,
)

logger = setup_logging()

# C10: URL databáze jde přepsat proměnnou prostředí (testovací instance, neplatná konfigurace).
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./tattoo_studio.db")
# hide_parameters: hodnoty SQL parametrů (např. jméno klienta) se nikdy nedostanou do textu výjimek/logů.
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    hide_parameters=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _describe_db_error(exc: SQLAlchemyError) -> str:
    """Bezpečný krátký popis DB chyby: jen text původní DBAPI výjimky, bez SQL a parametrů."""
    orig = getattr(exc, "orig", None)
    if orig is None:
        return "n/a"
    return f"{type(orig).__name__}: {orig}".replace("\n", " ")[:200]


def _init_database() -> None:
    """Vytvoří schéma a výchozí tatéry. Selhání se zaloguje a aplikace nastartuje v degradovaném režimu."""
    try:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            if not db.query(Resource).filter(Resource.id == 1).first():
                db.add(Resource(id=1, name="Jan Novák", work_start=time(9, 0), work_end=time(18, 0)))
            if not db.query(Resource).filter(Resource.id == 2).first():
                db.add(Resource(id=2, name="Elena Křížová", work_start=time(9, 0), work_end=time(18, 0)))
            db.commit()
        finally:
            db.close()
    except SQLAlchemyError as exc:
        logger.error(
            "technical_failure component=database operation=startup_init error_type=%s detail=%s outcome=app_started_without_db_init",
            type(exc).__name__, _describe_db_error(exc),
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    _init_database()
    logger.info(
        "app_start pid=%s db=%s",
        os.getpid(), engine.url.render_as_string(hide_password=True),
    )
    try:
        yield
    finally:
        logger.info("app_stop pid=%s", os.getpid())


app = FastAPI(title="Tattoo Reservation System API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(SQLAlchemyError)
async def database_failure_handler(request: Request, exc: SQLAlchemyError):
    """
    C10: technická porucha DB → ERROR log (kdy = čas řádku, kde = operace, co = typ chyby,
    výsledek = write_outcome) a srozumitelná odpověď 503 místo neošetřeného 500.
    Zápis se po této chybě nesmí slepě opakovat – výsledek transakce nemusí být znám.
    """
    is_write = request.method not in ("GET", "HEAD", "OPTIONS")
    logger.error(
        "technical_failure component=database operation=%s %s error_type=%s detail=%s write_outcome=%s",
        request.method, request.url.path, type(exc).__name__, _describe_db_error(exc),
        "unknown_verify_db_state_before_retry" if is_write else "not_applicable",
    )
    return JSONResponse(
        status_code=503,
        content={"detail": "Služba je dočasně nedostupná (databáze). Zkuste to prosím později."},
    )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/resources")
def api_get_resources(db: Session = Depends(get_db)):
    resources = db.query(Resource).all()
    return [{"id": r.id, "name": r.name, "work_start": str(r.work_start), "work_end": str(r.work_end)} for r in resources]

class ReservationCreateSchema(BaseModel):
    resource_id: int = 1
    client_name: str
    start_time: datetime
    end_time: datetime

class ApproveSchema(BaseModel):
    is_approved: bool

@app.post("/reservations")
def api_create_reservation(data: ReservationCreateSchema, db: Session = Depends(get_db)):
    try:
        res = create_reservation(db, data.resource_id, data.client_name, data.start_time, data.end_time)
        return {"id": res.id, "status": res.status.value, "client_name": res.client_name}
    except ReservationConflictError as err:
        # Doménové zamítnutí (ne technická chyba) → INFO, bez jména klienta.
        logger.info("business_rejection operation=create_reservation reason=conflict resource_id=%s", data.resource_id)
        raise HTTPException(status_code=400, detail=str(err))
    except (OutsideWorkingHoursError, ValueError) as err:
        raise HTTPException(status_code=400, detail=str(err))

@app.get("/reservations")
def api_list_reservations(db: Session = Depends(get_db)):
    items = db.query(Reservation).order_by(Reservation.start_time.asc()).all()
    return [
        {
            "id": r.id,
            "client_name": r.client_name,
            "start_time": r.start_time.isoformat(),
            "end_time": r.end_time.isoformat(),
            "status": r.status.value,
        }
        for r in items
    ]

@app.post("/reservations/{res_id}/approve")
def api_approve_reservation(res_id: int, data: ApproveSchema, db: Session = Depends(get_db)):
    try:
        res = approve_reservation(db, res_id, data.is_approved, datetime.now())
        return {"id": res.id, "status": res.status.value}
    except ReservationConflictError as err:
        logger.info("business_rejection operation=approve_reservation reason=conflict reservation_id=%s", res_id)
        raise HTTPException(status_code=400, detail=str(err))
    except ReservationExpiredError as err:
        # Při expiraci se mění uložený stav (→ EXPIRED), proto má záznam v logu smysl.
        logger.info("business_rejection operation=approve_reservation reason=expired new_status=EXPIRED reservation_id=%s", res_id)
        raise HTTPException(status_code=400, detail=str(err))
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))

@app.post("/reservations/{res_id}/cancel")
def api_cancel_reservation(res_id: int, db: Session = Depends(get_db)):
    try:
        # Lokální čas – stejná časová báze jako start_time (F3, BR-03)
        res = cancel_reservation(db, res_id, datetime.now())
        return {"id": res.id, "status": res.status.value}
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))
