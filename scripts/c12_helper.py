"""
C12 – pomocník pro moderátora validační studie (jen stdlib, nepředává se účastníkovi).

  python c12_helper.py seed      # připraví úlohu A2: jedna PENDING_APPROVAL žádost u Jana Nováka přes skutečné API
  python c12_helper.py readback  # nezávislé přečtení SQLite (id, tatér, čas, stav; bez jmen a kontaktů)

Proměnné prostředí: API_URL (výchozí http://127.0.0.1:8000),
DB_FILE (výchozí /tmp/tattoo-reservation-c11-ac7c328.sqlite3).
"""
import json
import os
import sqlite3
import sys
import urllib.request
from datetime import datetime, timedelta

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
DB_FILE = os.getenv("DB_FILE", "/tmp/tattoo-reservation-c11-ac7c328.sqlite3")


def next_workday(min_days_ahead=3):
    d = datetime.now() + timedelta(days=min_days_ahead)
    while d.weekday() >= 5:  # So/Ne přeskočit
        d += timedelta(days=1)
    return d.replace(hour=0, minute=0, second=0, microsecond=0)


def seed():
    day = next_workday()
    body = {
        "resource_id": 1,
        "client_name": "C11 Test Klient [Kontakt: c11@example.invalid] [Jan Novák - Střední sezení]",
        "start_time": day.replace(hour=13).isoformat(),
        "end_time": day.replace(hour=16).isoformat(),
    }
    req = urllib.request.Request(
        f"{API_URL}/reservations", data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req) as r:
        print("HTTP", r.status, r.read().decode("utf-8"))
    print(f"Seed: Jan Novák, {day:%Y-%m-%d} 13:00-16:00. Zapište ID a čas do protokolu.")


def readback():
    con = sqlite3.connect(DB_FILE)
    try:
        rows = con.execute(
            "SELECT id, resource_id, start_time, end_time, status FROM reservations ORDER BY id"
        ).fetchall()
    finally:
        con.close()
    print(f"{datetime.now():%H:%M:%S} SQLite {DB_FILE}")
    for row in rows:
        print(row)
    if not rows:
        print("(žádné rezervace)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "seed":
        seed()
    elif cmd == "readback":
        readback()
    else:
        sys.exit(__doc__)
