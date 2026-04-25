# Hlavní třída TinyStack — spojuje vše dohromady.
#
# TinyStack = TinyAPI router + TinyORM session + templates + auth + config
#
# Je to jako dirigent orchestru:
# Sám nehraje žádný nástroj, ale říká každému co a kdy hrát.
#
# Životní cyklus requestu v TinyStack:
#
#   HTTP request
#       |
#       v
#   WSGI server přijme request
#       |
#       v
#   DatabaseMiddleware otevře Session, uloží do contextvars
#       |
#       v
#   AuthMiddleware načte token, nastaví current_user
#       |
#       v
#   Router najde handler
#       |
#       v
#   Params resolver naplní argumenty handleru
#       |
#       v
#   Handler se zavolá -> vrátí dict/HTMLResponse/Response
#       |
#       v
#   TinyStack zabalí výsledek do Response
#       |
#       v
#   DatabaseMiddleware zavře Session
#       |
#       v
#   HTTP response

import asyncio

from .auth import AuthMiddleware, create_token, verify_token
from .config import Settings, settings as default_settings
from .context import reset
from .database import DatabaseMiddleware
from .http import Request, Response, Router, resolve_params
from .orm import Session
from .templates import HTMLResponse, Template


class Depends:
    """Marker pro dependency injection — stejný jako v TinyAPI."""

    def __init__(self, dependency):
        self.dependency = dependency


class TinyStack:
    """
    Hlavní třída frameworku.

    Použití:
        app = TinyStack(db_path="blog.db")

        @app.get("/")
        def index(db=Depends(get_db)):
            return {"status": "ok"}

        app.run()
    """

    def __init__(self, db_path: str = ":memory:", settings: Settings = None):
        # Nastavení — použijeme předané nebo načteme z .env
        self.settings = settings or default_settings
        self.settings.db_path = db_path

        # Router pro URL -> handler mapování
        self.router = Router()

        # Middleware stack — spustí se před každým requestem
        self._middleware = []

        # Přidáme DatabaseMiddleware jako první
        self._db_middleware = DatabaseMiddleware(db_path)
        self._middleware.append(self._db_middleware)

        # Přidáme AuthMiddleware
        self._auth_middleware = AuthMiddleware(self.settings.secret_key)
        self._middleware.append(self._auth_middleware)

        # Zkratky pro dekorátory
        self.get = self.router.get
        self.post = self.router.post
        self.put = self.router.put
        self.delete = self.router.delete
        self.patch = self.router.patch

        # Registrované modely pro automatické create_tables
        self._models = []

        # Custom error handlery
        self._error_handlers: dict = {}

    def register_models(self, *models):
        """Zaregistruje modely pro automatické vytvoření tabulek."""
        self._models.extend(models)

    def on_error(self, status_code: int):
        """
        Dekorátor pro custom error handlery.
        Použití:
            @app.on_error(404)
            def not_found():
                return HTMLResponse("<h1>Stránka nenalezena</h1>", 404)
        """

        def decorator(func):
            self._error_handlers[status_code] = func
            return func

        return decorator

    def create_token(self, username: str) -> str:
        """Vytvoří autentizační token pro uživatele."""
        return create_token(username, self.settings.secret_key)

    def verify_token(self, token: str) -> str | None:
        """Ověří token a vrátí username nebo None."""
        return verify_token(token, self.settings.secret_key)

    def _setup_db(self):
        """Vytvoří tabulky pro všechny registrované modely."""
        if self._models:
            with Session(self.settings.db_path) as s:
                s.create_tables(*self._models)

    async def handle_request(self, request: Request) -> Response:
        """Zpracuje jeden HTTP request."""
        # 1. Spusť middleware
        tokens = []
        for mw in self._middleware:
            if asyncio.iscoroutinefunction(mw):
                await mw(request)
            else:
                mw(request)
            # Uložíme token pokud middleware nastavil session
            if hasattr(request, "_db_token"):
                tokens.append(request._db_token)
                del request._db_token

        # 2. Najdi handler
        route, path_params = self.router.resolve(request.path, request.method)

        if route is None:
            response = self._handle_error(404, request)
        else:
            # 3. Vyřeš parametry a zavolej handler
            try:
                kwargs = await resolve_params(route.handler, request, path_params, Depends)
            except TypeError as e:
                response = Response({"chyba": str(e)}, status_code=422)
            else:
                try:
                    if asyncio.iscoroutinefunction(route.handler):
                        result = await route.handler(**kwargs)
                    else:
                        result = route.handler(**kwargs)
                except PermissionError as e:
                    response = Response({"chyba": str(e)}, status_code=403)
                except Exception as e:
                    response = self._handle_error(500, request)
                    if self.settings.debug:
                        response = Response({"chyba": str(e)}, status_code=500)
                else:
                    response = self._wrap_result(result)

        # 4. Zavři DB session
        if hasattr(request, "_db_session"):
            request._db_session.close()

        # 5. Resetuj contextvars
        for token in tokens:
            reset(token)

        return response

    def _wrap_result(self, result) -> Response:
        """Zabalí výsledek handleru do Response objektu."""
        if isinstance(result, Response):
            return result
        if isinstance(result, HTMLResponse):
            return result.to_response()
        if isinstance(result, Template):
            html = result.render()
            return Response(html, headers={"Content-Type": "text/html; charset=utf-8"})
        return Response(result)

    def _handle_error(self, status_code: int, request: Request) -> Response:
        """Zavolá custom error handler nebo vrátí výchozí chybu."""
        if status_code in self._error_handlers:
            handler = self._error_handlers[status_code]
            result = handler()
            return self._wrap_result(result)

        messages = {404: "Stránka nenalezena", 500: "Interní chyba serveru"}
        return Response({"chyba": messages.get(status_code, "Chyba")}, status_code=status_code)

    def middleware(self, func):
        """Dekorátor pro registraci middleware."""
        self._middleware.append(func)
        return func

    def run(self, host: str = None, port: int = None):
        """Spustí HTTP server."""
        host = host or self.settings.host
        port = port or self.settings.port

        # Vytvoříme tabulky před spuštěním serveru
        self._setup_db()

        from .server import run_server

        run_server(self, host, port)

    def __repr__(self):
        return f"TinyStack(db={self.settings.db_path!r}, routes={len(self.router.routes)})"
