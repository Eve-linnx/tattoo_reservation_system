"""
Minimální logování aplikace (C10).

Zásady (viz docs/evidence-and-evolution.md § C10):
- logujeme události, které pomáhají diagnostice nebo auditu: start/stop procesu,
  technické poruchy závislostí (DB) a doménová zamítnutí, která mění stav nebo
  vypovídají o pokusu o double booking (konflikt, expirace);
- běžný úspěch a validační chyby klienta (špatný vstup) nelogujeme – stačí odpověď API
  a access log serveru;
- do logu nikdy nepatří jména klientů, kontakty, SQL parametry ani hesla/tokeny.

Formát řádku:  <čas> <úroveň> <logger> <událost> klíč=hodnota ...
Volitelně se loguje i do souboru: proměnná prostředí LOG_FILE.
"""

import logging
import os
import sys

LOGGER_NAME = "tattoo"
_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)s %(name)s %(message)s"
_DATEFMT = "%Y-%m-%dT%H:%M:%S"


def setup_logging() -> logging.Logger:
    """Idempotentně nastaví logger 'tattoo' (stderr + volitelně soubor)."""
    logger = logging.getLogger(LOGGER_NAME)
    if getattr(logger, "_tattoo_configured", False):
        return logger

    logger.setLevel(logging.INFO)
    formatter = logging.Formatter(_FORMAT, datefmt=_DATEFMT)

    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(formatter)
    logger.addHandler(stream)

    log_file = os.getenv("LOG_FILE")
    if log_file:
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger._tattoo_configured = True
    return logger
