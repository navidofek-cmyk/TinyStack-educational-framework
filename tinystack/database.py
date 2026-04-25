# Tento soubor řeší PER-REQUEST DB SESSION — každý request dostane svou session.
#
# Problém bez per-request session:
# Sdílená globální session by způsobila chaos při souběžných requestech.
# (Jako když dva kuchaři sdílí jeden nůž — jeden ho má, druhý čeká.)
#
# Řešení: Každý request dostane SVOU session.
# Na konci requestu se session uzavře (commit nebo rollback).
#
# Jak to funguje s TinyStack:
# 1. Request přijde
# 2. Middleware otevře novou Session a uloží do context.py
# 3. Handler dostane session přes Depends(get_db)
# 4. Po requestu middleware session zavře

from .orm import Session
from . import context


def get_db() -> Session:
    """
    Dependency funkce — vrátí aktuální DB session pro tento request.

    Použití:
        @app.get("/posts")
        def list_posts(db=Depends(get_db)):
            return db.query(Post).all()

    Session je uložena v context.py (ContextVar) — každé vlákno/
    každý async task vidí svou vlastní session.
    """
    session = context.get_session()
    if session is None:
        raise RuntimeError(
            "DB session není dostupná. "
            "Ujisti se že používáš TinyStack app.run() nebo nastavíš session ručně."
        )
    return session


class DatabaseMiddleware:
    """
    Middleware který otevře DB session před každým requestem
    a zavře ji po requestu.

    Je to jako číšník který prostře stůl před hostem (open session)
    a uklidí po odchodu (close session).
    """

    def __init__(self, db_path: str):
        self.db_path = db_path

    def __call__(self, request):
        # Otevřeme novou session pro tento request
        session = Session(self.db_path)

        # Uložíme do contextvars — dostupná přes get_db()
        token = context.set_session(session)

        # Uložíme token pro pozdější reset
        request._db_session = session
        request._db_token = token
