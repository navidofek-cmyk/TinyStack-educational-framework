# TinyStack — Educational Mini Django / Vzdělávací mini framework

> **EN:** A full-stack web framework built from scratch — routing, ORM, templates, auth, CLI, per-request context.
>
> **CZ:** Full-stack web framework napsaný od nuly — routing, ORM, šablony, autentizace, CLI, per-request kontext.

---

## EN — English

### What this is NOT

```
TinyStack is educational only.
No production security, no ASGI, no real JWT, no Jinja2, no database migrations UI,
no connection pooling, no rate limiting, no session management.
Use Django or FastAPI + SQLAlchemy for real projects.
```

### What you will learn

| Module | Topic | New Python concepts |
|--------|-------|---------------------|
| `config.py` | `.env` loading, Settings dataclass | `os.environ`, `str.partition()`, dataclass field defaults |
| `context.py` | Per-request isolated state | `contextvars.ContextVar`, `Token`, `reset()` |
| `templates.py` | HTML template engine | `re.sub()`, `html.escape()`, XSS protection, block inheritance |
| `auth.py` | HMAC token authentication | `hmac.new()`, `hashlib.sha256`, timing-safe `compare_digest()` |
| `database.py` | Per-request DB session lifecycle | Middleware + ContextVar integration |
| `app.py` | Framework orchestration | How Django/FastAPI connect all layers together |
| `orm.py` | ORM (from TinyORM Pro) | Column descriptors, ModelMeta metaclass, BelongsTo/HasMany |
| `http.py` | HTTP layer (from TinyAPI) | Router, decorators, WSGI, parameter resolution |
| `cli.py` | CLI commands | `argparse`, subparsers, entry points in pyproject.toml |

---

### Request lifecycle

Every HTTP request goes through this pipeline:

```
Browser sends: GET /posts/1
       │
       ▼
server.py           Opens TCP socket, parses raw HTTP bytes into environ dict
       │
       ▼
Request object      Wraps method, path, headers, body — lazy query_params parsing
       │
       ▼
DatabaseMiddleware  Opens a new SQLite Session for this request
                    Stores it in ContextVar (thread-local safe)
       │
       ▼
AuthMiddleware      Reads "Authorization: Bearer <token>" header
                    Verifies HMAC signature → sets current_user in ContextVar
       │
       ▼
Router.resolve()    Matches URL pattern with regex: /posts/{id} → {"id": "1"}
       │
       ▼
resolve_params()    Inspects handler type hints via inspect + get_type_hints
                    Fills: path params (int coercion), query params, Depends()
       │
       ▼
handler()           Your function: def get_post(id: int, db=Depends(get_db))
                    Returns: dict → JSON, HTMLResponse → HTML, Template → rendered HTML
       │
       ▼
_wrap_result()      Normalizes return value to Response object
       │
       ▼
DatabaseMiddleware  Closes the Session (cleanup)
       │
       ▼
Browser receives:   HTTP/1.1 200 OK\nContent-Type: application/json\n\n{"id":1,...}
```

---

### Key new concepts vs TinyAPI + TinyORM

**`contextvars.ContextVar`** — the most important new concept:

```python
# Each thread / async task sees its OWN value
_current_session = ContextVar("session", default=None)

# Thread 1 (request A): session_A
# Thread 2 (request B): session_B
# No interference between requests!
```

Django uses a similar mechanism internally. Flask uses `werkzeug.local.LocalProxy`.

**HMAC token authentication:**

```python
# Token = "username:HMAC_signature"
# HMAC = Hash-based Message Authentication Code
# Only someone with the secret_key can produce a valid signature

token = create_token("honza", secret_key)
# → "honza:3f8a2c1d..."  (64 hex chars)

username = verify_token(token, secret_key)
# → "honza" if valid, None if tampered
```

**Template engine with XSS protection:**

```python
# DANGEROUS (raw user input in HTML):
f"<p>{user_input}</p>"   # if user_input = "<script>hack()</script>" → XSS!

# SAFE (TinyStack escapes automatically):
Template("<p>{{ text }}</p>").render(text=user_input)
# → "<p>&lt;script&gt;hack()&lt;/script&gt;</p>"   ← safe
```

---

### Quick start

```python
from tinystack import TinyStack, Depends, get_db, Model, Column, require_auth, context

class Post(Model):
    id    = Column(int, primary_key=True)
    title = Column(str, nullable=False)
    body  = Column(str)

app = TinyStack(db_path="blog.db")
app.register_models(Post)

@app.get("/posts")
def list_posts(db=Depends(get_db)):
    posts = db.query(Post).all()
    return [{"id": p.id, "title": p.title} for p in posts]

@app.get("/posts/{id}")
def get_post(id: int, db=Depends(get_db)):
    post = db.query(Post).filter(id=id).first()
    if not post:
        from tinystack import Response
        return Response({"error": "not found"}, status_code=404)
    return {"id": post.id, "title": post.title, "body": post.body}

@app.post("/posts")
@require_auth
def create_post(request, db=Depends(get_db)):
    username = context.get_user()   # set by AuthMiddleware
    data = request.json()
    post = Post(title=data["title"], body=data["body"])
    db.add(post)
    return {"id": post.id}

app.run()   # http://0.0.0.0:8888
```

---

### Installation

```bash
git clone https://github.com/navidofek-cmyk/TinyStack-educational-framework.git
cd TinyStack-educational-framework
uv sync
```

### Run the demo (all layers without starting a server)

```bash
uv run python demo.py
```

Output:
```
=======================================================
  VRSTVA 1: ORM — modely, CRUD, relationships
=======================================================
  ✓  INSERT 2 users                      IDs: 1, 2
  ✓  BelongsTo lazy load post.author     'admin'
  ...

=======================================================
  VRSTVA 3: Auth — HMAC token
=======================================================
  ✓  create_token('honza')               ...bbee44bd9e4ad99948d8
  ✓  verify_token -> username            'honza'
  ✓  verify tampered token               None
  ...
```

### Run the blog demo (live server)

```bash
uv run python examples/blog/app.py
```

On startup prints a curl cheatsheet:

```
┌──────────────────────────────────────────────────────────┐
│              TinyStack Blog — curl cheatsheet            │
├──────────────────────────────────────────────────────────┤
│  Přehled blogů:                                          │
│    curl http://localhost:8888/                           │
│  Seznam postů:                                           │
│    curl http://localhost:8888/posts                      │
│  ...                                                     │
└──────────────────────────────────────────────────────────┘
```

### Run the tests

```bash
uv run pytest tests/ -v   # 126 tests, 100% coverage
```

---

## CZ — Čeština

### Co se naučíš

| Modul | Téma | Nové Python koncepty |
|-------|------|----------------------|
| `config.py` | Načítání `.env`, Settings dataclass | `os.environ`, `str.partition()`, výchozí hodnoty dataclass |
| `context.py` | Per-request izolovaný stav | `contextvars.ContextVar`, `Token`, `reset()` |
| `templates.py` | HTML template engine | `re.sub()`, `html.escape()`, XSS ochrana, dědičnost bloků |
| `auth.py` | HMAC token autentizace | `hmac.new()`, `hashlib.sha256`, timing-safe `compare_digest()` |
| `database.py` | Per-request DB session | Middleware + ContextVar integrace |
| `app.py` | Orchestrace frameworku | Jak Django/FastAPI propojují všechny vrstvy |
| `orm.py` | ORM (z TinyORM Pro) | Column deskriptory, ModelMeta metaklasa, BelongsTo/HasMany |
| `http.py` | HTTP vrstva (z TinyAPI) | Router, dekorátory, WSGI, řešení parametrů |
| `cli.py` | CLI příkazy | `argparse`, subparsery, entry points v pyproject.toml |

---

### Životní cyklus requestu

Každý HTTP požadavek prochází touto pipeline:

```
Prohlížeč: GET /posts/1
       │
       ▼
server.py           Otevře TCP socket, parsuje HTTP bajty → environ slovník
       │
       ▼
Request objekt      Obalí method, path, headers, body — lazy parsování query_params
       │
       ▼
DatabaseMiddleware  Otevře novou SQLite Session pro tento request
                    Uloží ji do ContextVar (bezpečné pro vlákna)
       │
       ▼
AuthMiddleware      Přečte hlavičku "Authorization: Bearer <token>"
                    Ověří HMAC podpis → nastaví current_user v ContextVar
       │
       ▼
Router.resolve()    Porovná URL vzor regexem: /posts/{id} → {"id": "1"}
       │
       ▼
resolve_params()    Prohlédne type hinty handleru přes inspect + get_type_hints
                    Vyplní: path params (int konverze), query params, Depends()
       │
       ▼
handler()           Tvoje funkce: def get_post(id: int, db=Depends(get_db))
                    Vrátí: dict → JSON, HTMLResponse → HTML, Template → HTML
       │
       ▼
DatabaseMiddleware  Zavře Session (úklid)
       │
       ▼
Prohlížeč dostane:  HTTP/1.1 200 OK + JSON/HTML tělo
```

---

### Klíčové nové koncepty oproti TinyAPI + TinyORM

**`contextvars.ContextVar`** — nejdůležitější nový koncept:

```python
# Každé vlákno / async task vidí SVOU hodnotu
_current_session = ContextVar("session", default=None)

# Vlákno 1 (request A) → session_A
# Vlákno 2 (request B) → session_B
# Žádné interference mezi requesty!
```

Django používá podobný mechanismus interně. Flask používá `werkzeug.local.LocalProxy`.

**HMAC token autentizace:**

```python
token = create_token("honza", secret_key)
# → "honza:3f8a2c1d..."  (64 hex znaků)
# Bez secret_key nelze vyrobit platný token → bezpečné

username = verify_token(token, secret_key)
# → "honza" pokud platný, None pokud podvržený
```

**Template engine s XSS ochranou:**

```python
# NEBEZPEČNÉ:
f"<p>{uzivatel_zadal}</p>"  # útočník zadá <script>hack()</script> → XSS!

# BEZPEČNÉ (TinyStack escapuje automaticky):
Template("<p>{{ text }}</p>").render(text=uzivatel_zadal)
# → "<p>&lt;script&gt;hack()&lt;/script&gt;</p>"  ← bezpečné
```

---

### Vzdělávací série

Tento projekt je součástí série vzdělávacích frameworků:

| Projekt | Co učí |
|---------|--------|
| [TinyAPI](https://github.com/navidofek-cmyk/TinyAPI-educational-mini-framework) | Dekorátory, routing, WSGI |
| [TinyORM](https://github.com/navidofek-cmyk/TinyORM-educational-mini-orm) | Deskriptory, metaklasy, SQLite |
| [TinyORM Pro](https://github.com/navidofek-cmyk/TinyORM-pro) | Relationships, migrace, async, dialekty |
| **TinyStack** | contextvars, templates, HMAC, CLI, full-stack |
