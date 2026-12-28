import os
import secrets
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from ..domain.schema import MAX, Failure, missing, reject_size, utc
from ..services.desk import ROOT, ROUTES, handle
from ..services.local import Local

HOST = "127.0.0.1:8765"
ORIGIN = "http://" + HOST
STATIC = Path(__file__).with_name("static")


def create_app(mode="local", root=None, clock=utc, backend=None):
    if mode not in ("local", "aws"):
        raise ValueError("Unknown mode")
    if backend is None:
        if mode == "aws":
            from .proxy import Proxy

            backend = Proxy()
        else:
            backend = Local(root or os.getenv("FD_DATA_DIR", ".local"), clock)
    token = secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        if isinstance(backend, Local):
            backend.start()
        try:
            yield
        finally:
            if isinstance(backend, Local):
                backend.close()

    app = FastAPI(
        title="Finding Desk",
        version="1.0",
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
    )
    app.state.backend = backend

    @app.middleware("http")
    async def protect(request, call_next):
        rid = uuid.uuid4().hex
        request.state.rid = rid
        h = request.headers
        if h.getlist("host") != [HOST] or (
            request.method not in ("GET", "HEAD")
            and (
                h.getlist("origin") != [ORIGIN]
                or len(h.getlist("x-csrf-token")) != 1
                or not secrets.compare_digest(h.get("x-csrf-token", "").encode(), token.encode())
            )
        ):
            return JSONResponse(
                Failure(403, "FORBIDDEN", "Use the local page and refresh.").payload(rid), 403
            )
        res = await call_next(request)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
                "Referrer-Policy": "no-referrer",
                "Cross-Origin-Resource-Policy": "same-origin",
            }
        )
        return res

    @app.exception_handler(404)
    @app.exception_handler(405)
    async def missing_route(request, exc):
        return JSONResponse(missing().payload(request.state.rid), 404)

    @app.get("/", include_in_schema=False)
    async def home():
        html = (STATIC / "index.html").read_text("utf8")
        return HTMLResponse(
            html.replace("__TOKEN__", token).replace(
                "__MODE__", "Local" if mode == "local" else "AWS"
            )
        )

    async def execute(request: Request):
        body = bytearray()
        try:
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX:
                    reject_size()
                body.extend(chunk)
            status, data = await run_in_threadpool(
                handle,
                backend,
                request.method,
                request.url.path,
                request.url.query,
                bytes(body),
                request.headers.get("content-type", ""),
                request.state.rid,
            )
            return JSONResponse(data, status)
        except Failure as exc:
            return JSONResponse(exc.payload(request.state.rid), exc.status)

    for (method, path), action in ROUTES.items():
        app.add_api_route(ROOT + path, execute, methods=[method], name=action)
    app.mount("/static", StaticFiles(directory=STATIC))
    return app
