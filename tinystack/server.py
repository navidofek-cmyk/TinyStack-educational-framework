# WSGI server — přeneseno z TinyAPI.
import asyncio
from wsgiref.simple_server import WSGIServer, make_server
from socketserver import ThreadingMixIn
from .http import Request


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def make_wsgi_app(stack_app):
    def wsgi_app(environ, start_response):
        method = environ["REQUEST_METHOD"]
        path = environ.get("PATH_INFO", "/")
        query_string = environ.get("QUERY_STRING", "")
        content_length = int(environ.get("CONTENT_LENGTH", 0) or 0)
        body = environ["wsgi.input"].read(content_length) if content_length > 0 else b""
        headers = {
            k[5:].replace("_", "-").title(): v for k, v in environ.items() if k.startswith("HTTP_")
        }
        request = Request(method, path, query_string, body, headers)
        response = asyncio.run(stack_app.handle_request(request))
        status = f"{response.status_code} {response.status_text}"
        resp_headers = list(response.headers.items())
        resp_headers.append(("Content-Length", str(len(response.body))))
        start_response(status, resp_headers)
        return [response.body]

    return wsgi_app


def run_server(app, host="0.0.0.0", port=8888):
    wsgi_app = make_wsgi_app(app)
    with make_server(host, port, wsgi_app, server_class=ThreadedWSGIServer) as httpd:
        print(f"\n  TinyStack běží na http://{host}:{port}")
        print("  Ctrl+C pro zastavení\n")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n  Server zastaven.")
