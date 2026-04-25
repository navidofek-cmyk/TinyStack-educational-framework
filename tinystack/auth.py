# Tento soubor implementuje AUTENTIZACI — ověření identity uživatele.
#
# Jak funguje token auth?
# ========================
# 1. Uživatel pošle POST /login s jménem a heslem
# 2. Server ověří heslo a vytvoří TOKEN (podepsaný řetězec)
# 3. Uživatel posílá token v každém dalším requestu (hlavička Authorization)
# 4. Server ověří podpis tokenu a ví kdo to je
#
# Co je HMAC?
# ===========
# Hash-based Message Authentication Code.
# Je to jako pečeť na dopise — bez tajného klíče ji neopravíš.
# Server podepíše data tajným klíčem -> vznikne token.
# Při ověření znovu podepíše a porovná -> jestli sedí, token je pravý.
#
# Formát našeho tokenu: "data:hmac_podpis"
# Příklad: "user:honza:hmac_abc123"

import hashlib
import hmac


def _sign(data: str, secret: str) -> str:
    """
    Podepíše data tajným klíčem pomocí HMAC-SHA256.
    Vrátí hexadecimální řetězec podpisu.
    """
    # hmac.new() vytvoří HMAC objekt
    # key musí být bytes -> .encode()
    # msg = data k podepsání
    # digestmod = hashovací algoritmus (SHA-256)
    mac = hmac.new(
        key=secret.encode("utf-8"),
        msg=data.encode("utf-8"),
        digestmod=hashlib.sha256,
    )
    # hexdigest() vrátí hex string (64 znaků)
    return mac.hexdigest()


def create_token(username: str, secret: str) -> str:
    """
    Vytvoří autentizační token pro uživatele.
    Token = "username:podpis" (jednoduchý formát)
    """
    signature = _sign(username, secret)
    return f"{username}:{signature}"


def verify_token(token: str, secret: str) -> str | None:
    """
    Ověří token a vrátí username nebo None pokud je token neplatný.

    Bezpečnostní detail: hmac.compare_digest() místo ==
    Proč? Běžné == porovnání může být náchylné na "timing attack"
    (útočník měří čas a hádá po znacích).
    compare_digest() trvá vždy stejně dlouho.
    """
    if not token or ":" not in token:
        return None

    # Rozdělíme token na username a podpis
    # rsplit(":") s maxsplit=1 — rozdělí jen jednou zprava
    # rsplit s maxsplit=1 vždy vrátí 2 části (colon existuje — ověřeno výše)
    username, received_signature = token.rsplit(":", maxsplit=1)

    # Vypočítáme očekávaný podpis
    expected_signature = _sign(username, secret)

    # Porovnáme bezpečně (timing-safe)
    if hmac.compare_digest(expected_signature, received_signature):
        return username

    return None


class AuthMiddleware:
    """
    Middleware pro autentizaci.
    Načte token z Authorization hlavičky a nastaví current_user.

    Formát hlavičky: "Authorization: Bearer token123"
    """

    def __init__(self, secret: str):
        self.secret = secret

    def __call__(self, request):
        from . import context

        # Přečteme Authorization hlavičku
        auth_header = request.headers.get("Authorization", "")

        # Formát: "Bearer <token>"
        username = None
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]  # odstraníme "Bearer "
            username = verify_token(token, self.secret)

        # Nastavíme current_user v kontextu (None = anonymní)
        context.set_user(username)


def require_auth(func):
    """
    Dekorátor pro endpointy které vyžadují přihlášení.

    Použití:
        @app.get("/tajne")
        @require_auth
        def tajne():
            return "tajná data"
    """
    import asyncio
    import functools
    from .http import Response
    from . import context

    @functools.wraps(func)
    async def async_wrapper(*args, **kwargs):
        if context.get_user() is None:
            return Response({"chyba": "Vyžadováno přihlášení"}, status_code=401)
        return await func(*args, **kwargs)

    @functools.wraps(func)
    def sync_wrapper(*args, **kwargs):
        if context.get_user() is None:
            return Response({"chyba": "Vyžadováno přihlášení"}, status_code=401)
        return func(*args, **kwargs)

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper
