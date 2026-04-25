# ============================================================
# MINI BLOG — kompletní TinyStack aplikace
# ============================================================
# Spusť:
#   uv run python examples/blog/app.py
#
# Vyzkoušej:
#   curl http://localhost:8888/
#   curl http://localhost:8888/posts
#   curl -X POST http://localhost:8888/login \
#        -H "Content-Type: application/json" \
#        -d '{"username":"admin","password":"tajne"}'
#   curl -H "Authorization: Bearer <token>" http://localhost:8888/me
#   curl -X POST http://localhost:8888/posts \
#        -H "Authorization: Bearer <token>" \
#        -H "Content-Type: application/json" \
#        -d '{"title":"Ahoj!","body":"Muj prvni post."}'
# ============================================================

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from tinystack import TinyStack, Depends, Request, Response, require_auth, get_db, context
from .models import User, Post, Comment

# Vytvoříme aplikaci s DB souborem
app = TinyStack(db_path=":memory:")
app.register_models(User, Post, Comment)


# ============================================================
# SEED DATA — naplnění testovacích dat
# ============================================================
def seed_data(db):
    """Vytvoří testovací data pokud DB je prázdná."""
    if db.query(User).count() > 0:
        return

    admin = User(username="admin", password="tajne")
    honza = User(username="honza", password="heslo123")
    db.add(admin)
    db.add(honza)

    p1 = Post(title="Vítejte na blogu!", body="Toto je první post.", user_id=admin.id)
    p2 = Post(title="Python je super", body="Naučil jsem se TinyStack.", user_id=honza.id)
    db.add(p1)
    db.add(p2)

    db.add(Comment(text="Skvělý blog!", post_id=p1.id, user_id=honza.id))
    db.add(Comment(text="Souhlasím!", post_id=p2.id, user_id=admin.id))


# ============================================================
# ENDPOINTY
# ============================================================


@app.get("/")
def index(db=Depends(get_db)):
    seed_data(db)
    posts = db.query(Post).order_by("id", desc=True).all()
    return {
        "blog": "TinyStack Blog",
        "pocet_postu": len(posts),
        "posty": [{"id": p.id, "title": p.title} for p in posts],
    }


@app.get("/posts")
def list_posts(db=Depends(get_db)):
    seed_data(db)
    posts = db.query(Post).all()
    return [{"id": p.id, "title": p.title, "user_id": p.user_id} for p in posts]


@app.get("/posts/{id}")
def get_post(id: int, db=Depends(get_db)):
    seed_data(db)
    post = db.query(Post).filter(id=id).first()
    if not post:
        return Response({"chyba": "Post nenalezen"}, status_code=404)
    return {
        "id": post.id,
        "title": post.title,
        "body": post.body,
        "autor": post.author.username if post.author else None,
        "komentare": [{"text": c.text} for c in post.comments],
    }


@app.post("/login")
def login(request: Request, db=Depends(get_db)):
    """Přihlášení — vrátí token."""
    seed_data(db)
    try:
        data = request.json()
    except Exception:
        return Response({"chyba": "Neplatný JSON"}, status_code=400)

    username = data.get("username", "")
    password = data.get("password", "")

    user = db.query(User).filter(username=username).first()
    if not user or user.password != password:
        return Response({"chyba": "Špatné přihlašovací údaje"}, status_code=401)

    token = app.create_token(username)
    return {"token": token, "username": username}


@app.get("/me")
@require_auth
def me(db=Depends(get_db)):
    """Vrátí info o přihlášeném uživateli."""
    username = context.get_user()
    user = db.query(User).filter(username=username).first()
    if not user:
        return Response({"chyba": "Uživatel nenalezen"}, status_code=404)
    posts = db.query(Post).filter(user_id=user.id).count()
    return {"username": user.username, "pocet_postu": posts}


@app.post("/posts")
@require_auth
def create_post(request: Request, db=Depends(get_db)):
    """Vytvoří nový post (vyžaduje přihlášení)."""
    username = context.get_user()
    user = db.query(User).filter(username=username).first()

    try:
        data = request.json()
    except Exception:
        return Response({"chyba": "Neplatný JSON"}, status_code=400)

    post = Post(title=data.get("title", ""), body=data.get("body", ""), user_id=user.id)
    db.add(post)
    return Response({"id": post.id, "title": post.title}, status_code=201)


# ============================================================
# ERROR HANDLERY
# ============================================================


@app.on_error(404)
def not_found():
    return Response({"chyba": "Stránka nenalezena", "tip": "Zkus /posts nebo /"}, status_code=404)


def print_cheatsheet(host="localhost", port=8888):
    BASE = f"http://{host}:{port}"
    W = 58
    print()
    print("┌" + "─" * W + "┐")
    print(f"│{'  TinyStack Blog — curl cheatsheet':^{W}}│")
    print("├" + "─" * W + "┤")
    cmds = [
        ("Přehled blogů", f"curl {BASE}/"),
        ("Seznam postů", f"curl {BASE}/posts"),
        ("Detail postu", f"curl {BASE}/posts/1"),
        ("", ""),
        ("── Autentizace ─────────────────────────────────────", ""),
        (
            "Login (admin/tajne)",
            f"curl -s -X POST {BASE}/login \\\n"
            f"│       -H 'Content-Type: application/json' \\\n"
            f'│       -d \'{{"username":"admin","password":"tajne"}}\'',
        ),
        ("", ""),
        ("── Po přihlášení (nahraď TOKEN) ────────────────────", ""),
        ("Můj profil", f"curl {BASE}/me \\\n│       -H 'Authorization: Bearer TOKEN'"),
        (
            "Vytvoř post",
            f"curl -X POST {BASE}/posts \\\n"
            f"│       -H 'Authorization: Bearer TOKEN' \\\n"
            f"│       -H 'Content-Type: application/json' \\\n"
            f'│       -d \'{{"title":"Ahoj","body":"Obsah"}}\'',
        ),
    ]
    for label, cmd in cmds:
        if label.startswith("──"):
            print("├" + "─" * W + "┤")
            print(f"│  {label:<{W - 2}}│")
        elif label == "":
            if cmd == "":
                print("│" + " " * W + "│")
        else:
            print(f"│  {label + ':':<{W - 2}}│")
            for line in cmd.split("\n"):
                print(f"│    {line:<{W - 4}}│")
            print("│" + " " * W + "│")
    print("└" + "─" * W + "┘")
    print()


if __name__ == "__main__":
    host = app.settings.host if app.settings.host != "0.0.0.0" else "localhost"
    port = app.settings.port
    print_cheatsheet(host, port)
    app.run()
