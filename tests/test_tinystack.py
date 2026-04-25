"""
Testy pro TinyStack — uv run pytest tests/ -v
"""

import asyncio
import io
import json

import pytest

from tinystack import (
    BelongsTo,
    Column,
    Depends,
    HasMany,
    HTMLResponse,
    Model,
    Request,
    Response,
    Session,
    Template,
    TinyStack,
    context,
    get_db,
    require_auth,
)
from tinystack.auth import create_token, verify_token, AuthMiddleware, _sign
from tinystack.config import Settings as Cfg
from tinystack.database import DatabaseMiddleware
from tinystack.http import Router, Route, resolve_params, _coerce
from tinystack.orm import (
    _get_model,
    BelongsTo as OrmBelongsTo,
    HasMany as OrmHasMany,
)
from tinystack.server import make_wsgi_app, run_server
from tinystack.templates import escape, Template as Tmpl
from tinystack.cli import main, cmd_version, cmd_info, cmd_runserver
from unittest.mock import patch, MagicMock


# ============================================================
# HELPER MODELS
# ============================================================


class Author(Model):
    id = Column(int, primary_key=True)
    name = Column(str, nullable=False)
    posts = HasMany("Article", foreign_key="author_id")


class Article(Model):
    id = Column(int, primary_key=True)
    title = Column(str, nullable=False)
    author_id = Column(int)
    author = BelongsTo("Author", via="author_id")


def make_app(db_path=":memory:"):
    app = TinyStack(db_path=db_path)
    app.register_models(Author, Article)
    with Session(db_path) as s:
        s.create_tables(Author, Article)
    return app


def make_request(method="GET", path="/", query_string="", body=b"", headers=None):
    return Request(method, path, query_string, body, headers or {})


def run(coro):
    return asyncio.run(coro)


# ============================================================
# CONFIG
# ============================================================


def test_settings_defaults():
    s = Cfg()
    assert s.port == 8888
    assert s.debug is False
    assert s.host == "0.0.0.0"


def test_settings_from_env_vars(monkeypatch):
    monkeypatch.setenv("PORT", "9000")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("SECRET_KEY", "testsecret")
    s = Cfg.from_env("/nonexistent.env")
    assert s.port == 9000
    assert s.debug is True
    assert s.secret_key == "testsecret"


def test_settings_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text('APP_NAME="Test App"\nPORT=7777\nDEBUG=false\n')
    s = Cfg.from_env(str(env_file))
    assert s.app_name == "Test App"
    assert s.port == 7777
    assert s.debug is False


def test_settings_env_file_with_comments(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\n\nPORT=1234\n")
    s = Cfg.from_env(str(env_file))
    assert s.port == 1234


def test_settings_env_file_no_equals(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INVALID_LINE\nPORT=5678\n")
    s = Cfg.from_env(str(env_file))
    assert s.port == 5678


def test_settings_env_single_quotes(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("APP_NAME='My App'\n")
    s = Cfg.from_env(str(env_file))
    assert s.app_name == "My App"


def test_settings_parse_bool():
    assert Cfg._parse_bool("1") is True
    assert Cfg._parse_bool("yes") is True
    assert Cfg._parse_bool("on") is True
    assert Cfg._parse_bool("false") is False
    assert Cfg._parse_bool("no") is False


def test_settings_nonexistent_env_file():
    s = Cfg.from_env("/nonexistent_file_xyz.env")
    assert s.port == 8888  # výchozí hodnoty


# ============================================================
# AUTH
# ============================================================


def test_create_and_verify_token():
    token = create_token("honza", "secret")
    assert verify_token(token, "secret") == "honza"


def test_verify_wrong_secret():
    token = create_token("honza", "secret")
    assert verify_token(token, "wrong") is None


def test_verify_empty_token():
    assert verify_token("", "secret") is None


def test_verify_no_colon():
    assert verify_token("invalidtoken", "secret") is None


def test_verify_malformed():
    assert verify_token(None, "secret") is None


def test_sign_is_deterministic():
    assert _sign("data", "key") == _sign("data", "key")


def test_auth_middleware_valid_token():
    secret = "testsecret"
    token = create_token("honza", secret)
    mw = AuthMiddleware(secret)
    req = make_request(headers={"Authorization": f"Bearer {token}"})
    mw(req)
    assert context.get_user() == "honza"
    context.set_user(None)


def test_auth_middleware_no_token():
    mw = AuthMiddleware("secret")
    req = make_request()
    mw(req)
    assert context.get_user() is None


def test_auth_middleware_invalid_token():
    mw = AuthMiddleware("secret")
    req = make_request(headers={"Authorization": "Bearer invalid:token"})
    mw(req)
    assert context.get_user() is None


def test_require_auth_without_login():
    app = make_app()

    @app.get("/secret")
    @require_auth
    def secret():
        return "ok"

    req = make_request("GET", "/secret")
    resp = run(app.handle_request(req))
    assert resp.status_code == 401


def test_require_auth_with_login():
    app = make_app()
    token = app.create_token("honza")

    @app.get("/secret")
    @require_auth
    def secret():
        return {"ok": True}

    req = make_request("GET", "/secret", headers={"Authorization": f"Bearer {token}"})
    resp = run(app.handle_request(req))
    assert resp.status_code == 200


def test_require_auth_async():
    app = make_app()
    token = app.create_token("user")

    @app.get("/async-secret")
    @require_auth
    async def async_secret():
        return {"async": True}

    req = make_request("GET", "/async-secret", headers={"Authorization": f"Bearer {token}"})
    resp = run(app.handle_request(req))
    assert resp.status_code == 200


# ============================================================
# CONTEXT
# ============================================================


def test_context_set_get_session():
    s = Session(":memory:")
    token = context.set_session(s)
    assert context.get_session() is s
    context.reset(token)
    assert context.get_session() is None
    s.close()


def test_context_set_get_user():
    token = context.set_user("honza")
    assert context.get_user() == "honza"
    context.reset(token)
    assert context.get_user() is None


def test_context_set_get_request():
    req = make_request()
    token = context.set_request(req)
    assert context.get_request() is req
    context.reset(token)
    assert context.get_request() is None


# ============================================================
# TEMPLATES
# ============================================================


def test_escape_html():
    assert escape("<script>") == "&lt;script&gt;"
    assert escape('"') == "&quot;"
    assert escape(None) == ""


def test_template_variable():
    t = Tmpl("<h1>{{ name }}</h1>")
    assert t.render(name="Honza") == "<h1>Honza</h1>"


def test_template_escape():
    t = Tmpl("{{ text }}")
    assert t.render(text="<b>bold</b>") == "&lt;b&gt;bold&lt;/b&gt;"


def test_template_safe_filter():
    t = Tmpl("{{ html|safe }}")
    assert t.render(html="<b>bold</b>") == "<b>bold</b>"


def test_template_for_loop():
    t = Tmpl("{% for item in items %}{{ item }} {% endfor %}")
    assert t.render(items=["a", "b", "c"]) == "a b c "


def test_template_for_empty():
    t = Tmpl("{% for item in items %}{{ item }}{% endfor %}")
    assert t.render(items=[]) == ""


def test_template_if_true():
    t = Tmpl("{% if show %}YES{% endif %}")
    assert t.render(show=True) == "YES"


def test_template_if_false():
    t = Tmpl("{% if show %}YES{% endif %}")
    assert t.render(show=False) == ""


def test_template_if_else():
    t = Tmpl("{% if admin %}ADMIN{% else %}USER{% endif %}")
    assert t.render(admin=True) == "ADMIN"
    assert t.render(admin=False) == "USER"


def test_template_dot_notation():
    class Obj:
        title = "Hello"

    t = Tmpl("{{ post.title }}")
    assert t.render(post=Obj()) == "Hello"


def test_template_dict_access():
    t = Tmpl("{{ data.key }}")
    assert t.render(data={"key": "value"}) == "value"


def test_template_missing_var():
    t = Tmpl("{{ missing }}")
    assert t.render() == ""


def test_template_from_file(tmp_path):
    f = tmp_path / "test.html"
    f.write_text("<p>{{ msg }}</p>")
    t = Tmpl.from_file("test.html", str(tmp_path))
    assert t.render(msg="Ahoj") == "<p>Ahoj</p>"


def test_template_from_file_not_found():
    with pytest.raises(FileNotFoundError):
        Tmpl.from_file("neexistuje.html", "/tmp")


def test_template_extends_missing_parent(tmp_path):
    content = '{% extends "base.html" %}<p>child</p>'
    t = Tmpl(content, str(tmp_path))
    result = t.render()
    assert "extends" not in result


def test_template_extends_with_blocks(tmp_path):
    base = tmp_path / "base.html"
    base.write_text("<html>{% block content %}default{% endblock %}</html>")
    child_content = '{% extends "base.html" %}{% block content %}CHILD{% endblock %}'
    t = Tmpl(child_content, str(tmp_path))
    result = t.render()
    assert "CHILD" in result


def test_html_response():
    hr = HTMLResponse("<h1>Test</h1>", 200)
    resp = hr.to_response()
    assert resp.status_code == 200
    assert b"<h1>Test</h1>" in resp.body
    assert "text/html" in resp.headers["Content-Type"]


# ============================================================
# HTTP — Request, Response, Router
# ============================================================


def test_request_basic():
    req = Request("GET", "/test")
    assert req.method == "GET"
    assert req.path == "/test"


def test_request_query_params():
    req = Request("GET", "/", query_string="a=1&b=2")
    assert req.query_params == {"a": "1", "b": "2"}


def test_request_json():
    req = Request("POST", "/", body=b'{"k":"v"}')
    assert req.json() == {"k": "v"}


def test_request_text():
    req = Request("POST", "/", body=b"hello")
    assert req.text() == "hello"


def test_request_repr():
    assert "GET" in repr(Request("GET", "/"))


def test_response_json():
    r = Response({"k": "v"})
    assert json.loads(r.body) == {"k": "v"}
    assert r.status_code == 200


def test_response_text():
    r = Response("hello")
    assert r.body == b"hello"


def test_response_bytes():
    r = Response(b"\x00\x01")
    assert r.body == b"\x00\x01"


def test_response_none():
    r = Response(None)
    assert r.body == b""


def test_response_other():
    r = Response(42)
    assert r.body == b"42"


def test_response_status_text():
    assert Response(status_code=404).status_text == "Not Found"
    assert Response(status_code=999).status_text == "Unknown"


def test_response_repr():
    assert "200" in repr(Response())


def test_router_get_post():
    router = Router()

    @router.get("/a")
    def ga():
        return "a"

    @router.post("/b")
    def pb():
        return "b"

    @router.put("/c")
    def pc():
        return "c"

    @router.delete("/d")
    def pd():
        return "d"

    @router.patch("/e")
    def pe():
        return "e"

    route, _ = router.resolve("/a", "GET")
    assert route.handler == ga
    assert router.resolve("/b", "POST")[0] is not None
    assert router.resolve("/c", "PUT")[0] is not None
    assert router.resolve("/d", "DELETE")[0] is not None
    assert router.resolve("/e", "PATCH")[0] is not None


def test_router_not_found():
    router = Router()
    route, _ = router.resolve("/nope", "GET")
    assert route is None


def test_router_repr():
    router = Router()

    @router.get("/test")
    def h():
        pass

    assert "/test" in repr(router)


def test_route_match_path_param():
    def h():
        pass

    r = Route("/users/{id}", "GET", h)
    assert r.match("/users/42", "GET") == {"id": "42"}
    assert r.match("/users/42", "POST") is None
    assert r.match("/other", "GET") is None


def test_coerce_int():
    assert _coerce("42", int) == 42


def test_coerce_float():
    assert _coerce("3.14", float) == 3.14


def test_coerce_bool():
    assert _coerce("true", bool) is True
    assert _coerce("false", bool) is False


def test_coerce_str():
    assert _coerce("hello", str) == "hello"


# ============================================================
# ORM
# ============================================================


def test_orm_registry():
    assert _get_model("Author") is Author
    with pytest.raises(KeyError):
        _get_model("NonExistent99999")


def test_orm_register():
    class Temp(Model):
        id = Column(int, primary_key=True)

    assert _get_model("Temp") is Temp


def test_orm_column_repr():
    assert "Column(" in repr(Author._columns["name"])


def test_orm_belongs_to_repr():
    assert "BelongsTo" in repr(Article.author)


def test_orm_has_many_repr():
    assert "HasMany" in repr(Author.posts)


def test_orm_belongs_to_class_access():
    assert isinstance(Article.author, OrmBelongsTo)


def test_orm_has_many_class_access():
    assert isinstance(Author.posts, OrmHasMany)


def test_orm_session_crud():
    with Session(":memory:") as s:
        s.create_tables(Author)
        a = Author(name="Test")
        s.add(a)
        assert a.id is not None
        a.name = "Updated"
        s.add(a)
        found = s.query(Author).filter(id=a.id).first()
        assert found.name == "Updated"
        s.delete(found)
        assert s.query(Author).count() == 0


def test_orm_query_operators():
    with Session(":memory:") as s:
        s.create_tables(Author)
        for i in range(5):
            s.add(Author(name=f"U{i}"))
        assert s.query(Author).filter(id__gt=2).count() > 0
        assert s.query(Author).order_by("id", desc=True).first() is not None
        assert len(s.query(Author).limit(2).all()) == 2
        assert len(s.query(Author).offset(2).all()) == 3


def test_orm_belongs_to_lazy():
    with Session(":memory:") as s:
        s.create_tables(Author, Article)
        a = Author(name="X")
        s.add(a)
        art = Article(title="T", author_id=a.id)
        s.add(art)
        article = s.query(Article).first()
        assert article.author.name == "X"
        # cache
        assert article.author is article.author


def test_orm_belongs_to_null_fk():
    with Session(":memory:") as s:
        s.create_tables(Article)
        art = Article(title="No author")
        s.add(art)
        article = s.query(Article).first()
        assert article.author is None


def test_orm_belongs_to_no_session():
    art = Article(title="T", author_id=1)
    art._is_new = False
    art._data["author_id"] = 1
    art._session = None
    with pytest.raises(RuntimeError):
        _ = art.author


def test_orm_has_many_lazy():
    with Session(":memory:") as s:
        s.create_tables(Author, Article)
        a = Author(name="Y")
        s.add(a)
        s.add(Article(title="A1", author_id=a.id))
        s.add(Article(title="A2", author_id=a.id))
        author = s.query(Author).filter(id=a.id).first()
        assert len(author.posts) == 2


def test_orm_has_many_no_pk():
    a = Author(name="X")
    a._is_new = False
    a._session = Session(":memory:")
    assert a.posts == []
    a._session.close()


def test_orm_has_many_no_session():
    a = Author(name="X")
    a._is_new = False
    a._data["id"] = 1
    a._session = None
    with pytest.raises(RuntimeError):
        _ = a.posts


def test_orm_model_repr():
    a = Author(name="X")
    assert "Author(" in repr(a)


def test_orm_model_eq():
    a1 = Author(name="X")
    a2 = Author(name="X")
    assert a1 == a2
    assert a1 != "X"


def test_orm_model_unknown_attr():
    with pytest.raises(AttributeError):
        Author(unknown=1)


def test_orm_column_autoconvert():
    a = Author(name="X")
    a.id = "5"
    assert a.id == 5


def test_orm_column_bad_type():
    a = Author(name="X")
    with pytest.raises(TypeError):
        a.id = "abc"


def test_orm_column_nullable_false():
    a = Author(name="X")
    with pytest.raises(ValueError):
        a.name = None


def test_orm_column_class_access():
    assert isinstance(Author.name, Column)


# ============================================================
# DATABASE MIDDLEWARE
# ============================================================


def test_database_middleware_sets_session():
    mw = DatabaseMiddleware(":memory:")
    req = make_request()
    mw(req)
    session = context.get_session()
    assert session is not None
    session.close()
    context.set_session(None)


def test_get_db_without_session():
    context.set_session(None)
    with pytest.raises(RuntimeError, match="session"):
        get_db()


def test_get_db_with_session():
    s = Session(":memory:")
    token = context.set_session(s)
    assert get_db() is s
    context.reset(token)
    s.close()


# ============================================================
# TINYSTACK APP — end-to-end
# ============================================================


def test_app_get():
    app = make_app()

    @app.get("/")
    def index():
        return {"ok": True}

    resp = run(app.handle_request(make_request("GET", "/")))
    assert resp.status_code == 200
    assert json.loads(resp.body)["ok"] is True


def test_app_404():
    app = make_app()
    resp = run(app.handle_request(make_request("GET", "/nope")))
    assert resp.status_code == 404


def test_app_custom_404():
    app = make_app()

    @app.on_error(404)
    def nf():
        return Response({"custom": "404"}, status_code=404)

    resp = run(app.handle_request(make_request("GET", "/nope")))
    assert json.loads(resp.body)["custom"] == "404"


def test_app_422_missing_param():
    app = make_app()

    @app.get("/x")
    def x(required: str):
        return required

    resp = run(app.handle_request(make_request("GET", "/x")))
    assert resp.status_code == 422


def test_app_handler_exception():
    app = make_app()

    @app.get("/boom")
    def boom():
        raise ValueError("oops")

    resp = run(app.handle_request(make_request("GET", "/boom")))
    assert resp.status_code == 500


def test_app_handler_exception_debug():
    app = make_app()
    app.settings.debug = True

    @app.get("/boom")
    def boom():
        raise ValueError("debug error")

    resp = run(app.handle_request(make_request("GET", "/boom")))
    assert resp.status_code == 500
    assert "debug error" in json.loads(resp.body)["chyba"]


def test_app_handler_permission_error():
    app = make_app()

    @app.get("/forbidden")
    def forbidden():
        raise PermissionError("no access")

    resp = run(app.handle_request(make_request("GET", "/forbidden")))
    assert resp.status_code == 403


def test_app_returns_response_directly():
    app = make_app()

    @app.get("/custom")
    def custom():
        return Response("custom", status_code=201)

    resp = run(app.handle_request(make_request("GET", "/custom")))
    assert resp.status_code == 201


def test_app_returns_html_response():
    app = make_app()

    @app.get("/html")
    def html():
        return HTMLResponse("<h1>Hello</h1>")

    resp = run(app.handle_request(make_request("GET", "/html")))
    assert b"<h1>Hello</h1>" in resp.body


def test_app_returns_template():
    app = make_app()

    @app.get("/tmpl")
    def tmpl():
        return Template("Hello {{ name }}")

    resp = run(app.handle_request(make_request("GET", "/tmpl", query_string="name=World")))
    # Template renders without context from query — name not in template context
    assert resp.status_code == 200


def test_app_with_db(tmp_path):
    db = str(tmp_path / "test.db")
    app = TinyStack(db_path=db)
    app.register_models(Author)

    @app.get("/authors")
    def list_authors(db_=Depends(get_db)):
        return {"count": db_.query(Author).count()}

    app._setup_db()
    resp = run(app.handle_request(make_request("GET", "/authors")))
    assert resp.status_code == 200
    assert json.loads(resp.body)["count"] == 0


def test_app_async_middleware():
    app = make_app()
    log = []

    @app.middleware
    async def mw(req):
        log.append("mw")

    @app.get("/")
    def index():
        return "ok"

    run(app.handle_request(make_request("GET", "/")))
    assert "mw" in log


def test_app_repr():
    app = make_app()
    assert "TinyStack" in repr(app)


def test_app_create_verify_token():
    app = make_app()
    token = app.create_token("honza")
    assert app.verify_token(token) == "honza"
    assert app.verify_token("bad") is None


def test_app_path_params():
    app = make_app()

    @app.get("/users/{id}")
    def get_user(id: int):
        return {"id": id}

    resp = run(app.handle_request(make_request("GET", "/users/42")))
    assert json.loads(resp.body)["id"] == 42


def test_app_query_params():
    app = make_app()

    @app.get("/search")
    def search(q: str = "default"):
        return {"q": q}

    resp = run(app.handle_request(make_request("GET", "/search", query_string="q=python")))
    assert json.loads(resp.body)["q"] == "python"


def test_app_async_handler():
    app = make_app()

    @app.get("/async")
    async def async_h():
        return {"async": True}

    resp = run(app.handle_request(make_request("GET", "/async")))
    assert json.loads(resp.body)["async"] is True


# ============================================================
# WSGI SERVER
# ============================================================


def test_wsgi_get():
    app = make_app()

    @app.get("/")
    def index():
        return {"ok": True}

    wsgi = make_wsgi_app(app)
    responses = []

    def start_response(status, headers):
        responses.append(status)

    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/",
        "QUERY_STRING": "",
        "CONTENT_LENGTH": "",
        "HTTP_HOST": "localhost",
        "wsgi.input": io.BytesIO(b""),
    }
    result = wsgi(environ, start_response)
    assert "200" in responses[0]
    assert json.loads(result[0])["ok"] is True


def test_wsgi_post_with_body():
    app = make_app()

    @app.post("/echo")
    def echo(request: Request):
        return request.json()

    wsgi = make_wsgi_app(app)
    responses = []

    def start_response(status, headers):
        responses.append(status)

    body = b'{"x": 1}'
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/echo",
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    result = wsgi(environ, start_response)
    assert json.loads(result[0])["x"] == 1


def test_run_server_keyboard_interrupt(capsys):
    app = make_app()
    mock_httpd = MagicMock()
    mock_httpd.serve_forever.side_effect = KeyboardInterrupt
    mock_httpd.__enter__ = lambda s: mock_httpd
    mock_httpd.__exit__ = MagicMock(return_value=False)

    with patch("tinystack.server.make_server", return_value=mock_httpd):
        run_server(app, host="127.0.0.1", port=19999)

    mock_httpd.serve_forever.assert_called_once()


def test_app_run_calls_server():
    app = make_app()

    with patch("tinystack.server.run_server") as mock_run:
        app.run(host="127.0.0.1", port=9999)
        mock_run.assert_called_once()


# ============================================================
# CLI
# ============================================================


def test_cli_version(capsys):
    cmd_version()
    out = capsys.readouterr().out
    assert "TinyStack" in out


def test_cli_info(capsys):
    cmd_info()
    out = capsys.readouterr().out
    assert "Python" in out


def test_cli_runserver(capsys):
    args = MagicMock()
    args.host = "localhost"
    args.port = 8000
    cmd_runserver(args)
    out = capsys.readouterr().out
    assert "TinyStack" in out


def test_cli_main_no_args(capsys):
    with patch("sys.argv", ["tinystack"]):
        with pytest.raises(SystemExit):
            main()


def test_cli_main_version(capsys):
    with patch("sys.argv", ["tinystack", "version"]):
        main()
    assert "TinyStack" in capsys.readouterr().out


def test_cli_main_info(capsys):
    with patch("sys.argv", ["tinystack", "info"]):
        main()
    assert "Python" in capsys.readouterr().out


def test_cli_main_runserver(capsys):
    with patch("sys.argv", ["tinystack", "runserver"]):
        main()
    assert "TinyStack" in capsys.readouterr().out


def test_cli_main_runserver_args(capsys):
    with patch("sys.argv", ["tinystack", "runserver", "--host", "localhost", "--port", "9000"]):
        main()
    out = capsys.readouterr().out
    assert "TinyStack" in out


# ============================================================
# RESOLVE PARAMS
# ============================================================


def test_resolve_params_request():
    async def handler(req: Request):
        return req

    req = make_request()
    kwargs = run(resolve_params(handler, req, {}, Depends))
    assert kwargs["req"] is req


def test_resolve_params_path():
    async def handler(id: int):
        return id

    req = make_request()
    kwargs = run(resolve_params(handler, req, {"id": "42"}, Depends))
    assert kwargs["id"] == 42


def test_resolve_params_query():
    async def handler(q: str = "x"):
        return q

    req = make_request(query_string="q=hello")
    kwargs = run(resolve_params(handler, req, {}, Depends))
    assert kwargs["q"] == "hello"


def test_resolve_params_default():
    async def handler(limit: int = 10):
        return limit

    req = make_request()
    kwargs = run(resolve_params(handler, req, {}, Depends))
    assert kwargs["limit"] == 10


def test_resolve_params_missing():
    async def handler(required: str):
        return required

    req = make_request()
    with pytest.raises(TypeError):
        run(resolve_params(handler, req, {}, Depends))


def test_resolve_params_depends():
    def get_value():
        return 99

    async def handler(val=Depends(get_value)):
        return val

    req = make_request()
    kwargs = run(resolve_params(handler, req, {}, Depends))
    assert kwargs["val"] == 99


def test_resolve_params_async_depends():
    async def async_dep():
        return "async_val"

    async def handler(val=Depends(async_dep)):
        return val

    req = make_request()
    kwargs = run(resolve_params(handler, req, {}, Depends))
    assert kwargs["val"] == "async_val"


def test_resolve_params_bad_hints():
    def handler(x: "NonExistentType99"):  # noqa: F821
        return x

    req = make_request(query_string="x=hello")
    kwargs = run(resolve_params(handler, req, {}, None))
    assert kwargs["x"] == "hello"


# ============================================================
# DOPLŇUJÍCÍ TESTY pro 100% pokrytí
# ============================================================


def test_verify_token_malformed_parts():
    """token.rsplit má méně než 2 části (line 67)."""
    # Token bez dvojtečky — rsplit vrátí jen 1 část
    assert verify_token("nodoublecolon", "secret") is None


def test_require_auth_async_with_sync_func():
    """async_wrapper volá sync func uvnitř (line 129 — func není coroutine)."""
    app = make_app()
    token = app.create_token("user")

    # sync funkce obalená async wrapperem (require_auth detekuje async context)
    called = []

    @app.get("/sync-in-async")
    @require_auth
    def sync_handler():
        called.append(True)
        return {"sync": True}

    req = make_request("GET", "/sync-in-async", headers={"Authorization": f"Bearer {token}"})
    resp = run(app.handle_request(req))
    assert resp.status_code == 200


def test_require_auth_async_unauthorized():
    """async_wrapper vrátí 401 (line 126)."""
    app = make_app()

    @app.get("/async-only")
    @require_auth
    async def async_only():
        return {"ok": True}

    # Bez tokenu -> 401
    req = make_request("GET", "/async-only")
    resp = run(app.handle_request(req))
    assert resp.status_code == 401


def test_cli_main_block():
    """Pokrytí __main__ bloku v cli.py (line 78)."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "-m", "tinystack.cli", "version"],
        capture_output=True,
        text=True,
        cwd="/home/ivand/projects/learning_python/tinystack",
    )
    # Stačí že se spustil bez pádu
    assert result.returncode == 0 or "TinyStack" in result.stdout
