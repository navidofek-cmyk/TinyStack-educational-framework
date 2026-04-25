# TinyStack — Educational Mini Django / Vzdělávací mini framework

> **EN:** A full-stack web framework built from scratch — routing, ORM, templates, auth, CLI.
>
> **CZ:** Full-stack web framework napsaný od nuly — routing, ORM, šablony, autentizace, CLI.

---

## EN — English

### What this is NOT

```
TinyStack is educational only.
No production security, no ASGI, no Jinja2, no real JWT, no migrations UI.
Use Django or FastAPI for real projects.
```

### What you will learn

| Module | Topic | New Python concepts |
|--------|-------|---------------------|
| `config.py` | .env loading, Settings | `os.environ`, dataclass, `partition()` |
| `context.py` | Per-request state | `contextvars.ContextVar`, Token, reset |
| `templates.py` | Template engine | `re.sub`, XSS escaping, `html.escape` |
| `auth.py` | HMAC token auth | `hmac`, `hashlib`, timing-safe compare |
| `database.py` | Per-request DB session | Middleware + contextvars integration |
| `app.py` | Stack orchestration | How Django/FastAPI connect all layers |
| `cli.py` | CLI commands | `argparse`, subparsers, entry points |

### Request lifecycle

```
HTTP Request
    ↓
WSGI Server (server.py)
    ↓
DatabaseMiddleware → opens Session → stores in ContextVar
    ↓
AuthMiddleware → reads Authorization header → set_user()
    ↓
Router.resolve() → finds handler
    ↓
resolve_params() → fills path/query/Depends arguments
    ↓
handler() → returns dict / Response / HTMLResponse / Template
    ↓
_wrap_result() → normalizes to Response
    ↓
DatabaseMiddleware → closes Session
    ↓
HTTP Response
```

### Quick start

```python
from tinystack import TinyStack, Depends, get_db, Model, Column, require_auth, context

class Post(Model):
    id    = Column(int, primary_key=True)
    title = Column(str, nullable=False)

app = TinyStack(db_path="blog.db")
app.register_models(Post)

@app.get("/posts")
def list_posts(db=Depends(get_db)):
    return [{"id": p.id, "title": p.title} for p in db.query(Post).all()]

@app.post("/posts")
@require_auth
def create_post(request, db=Depends(get_db)):
    data = request.json()
    post = Post(**data)
    db.add(post)
    return {"id": post.id}

app.run()
```

### Installation

```bash
git clone https://github.com/navidofek-cmyk/TinyStack-educational-framework.git
cd TinyStack-educational-framework
uv sync
uv run python examples/blog/app.py
```

### Tests

```bash
uv run pytest tests/ -v   # 126 tests, 100% coverage
```

---

## CZ — Čeština

### Co se naučíš

| Modul | Téma | Nové Python koncepty |
|-------|------|----------------------|
| `config.py` | .env načítání, Settings | `os.environ`, dataclass, `partition()` |
| `context.py` | Per-request stav | `contextvars.ContextVar`, Token, reset |
| `templates.py` | Template engine | `re.sub`, XSS escapování, `html.escape` |
| `auth.py` | HMAC token auth | `hmac`, `hashlib`, timing-safe porovnání |
| `database.py` | Per-request DB session | Middleware + contextvars integrace |
| `app.py` | Stack orchestrace | Jak Django/FastAPI propojují vrstvy |
| `cli.py` | CLI příkazy | `argparse`, subparsery, entry points |
