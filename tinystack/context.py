# Tento soubor implementuje CONTEXT VARIABLES — per-request stav.
#
# Co je contextvars?
# ===================
# Představ si restauraci s mnoha číšníky.
# Každý číšník obsluhuje jiný stůl.
# Kdyby si všichni sdíleli jeden "zápisník", nastal by chaos.
# Každý číšník potřebuje SVŮJ zápisník pro aktuální stůl.
#
# V kódu: web server zpracovává mnoho requestů najednou (vlákna/async).
# Každý request potřebuje svůj vlastní stav (aktuální uživatel, DB session...).
#
# contextvars.ContextVar = proměnná která má JINOU hodnotu v každém kontextu.
# Vlákno 1 vidí hodnotu pro request 1.
# Vlákno 2 vidí hodnotu pro request 2.
# Žádný chaos!
#
# Analogie v jiných frameworcích:
#   Flask:   flask.g (globals per request)
#   Django:  request objekt předávaný ručně
#   FastAPI: Depends() injection

import contextvars

# ContextVar pro aktuální DB session.
# Každý request dostane svou vlastní Session instanci.
# Typ None = zatím žádná session (mimo request context).
_current_session: contextvars.ContextVar = contextvars.ContextVar(
    "current_session",
    default=None,
)

# ContextVar pro aktuálního přihlášeného uživatele.
# None = anonymní uživatel.
_current_user: contextvars.ContextVar = contextvars.ContextVar(
    "current_user",
    default=None,
)

# ContextVar pro aktuální request objekt.
_current_request: contextvars.ContextVar = contextvars.ContextVar(
    "current_request",
    default=None,
)


def set_session(session) -> contextvars.Token:
    """
    Nastaví DB session pro aktuální kontext.
    Vrátí Token pro pozdější reset (uklid po requestu).

    Token = "lístek" na šatně — použiješ ho k vyzvednutí originálu.
    """
    return _current_session.set(session)


def get_session():
    """Vrátí aktuální DB session nebo None."""
    return _current_session.get()


def set_user(user) -> contextvars.Token:
    """Nastaví aktuálního uživatele pro tento kontext."""
    return _current_user.set(user)


def get_user():
    """Vrátí aktuálního uživatele nebo None (anonymní)."""
    return _current_user.get()


def set_request(request) -> contextvars.Token:
    """Nastaví aktuální request objekt."""
    return _current_request.set(request)


def get_request():
    """Vrátí aktuální request objekt."""
    return _current_request.get()


def reset(token: contextvars.Token) -> None:
    """
    Resetuje ContextVar na předchozí hodnotu pomocí tokenu.
    Zavolej vždy po skončení requestu — úklid!
    """
    # token.var = ContextVar ke které token patří
    token.var.reset(token)
