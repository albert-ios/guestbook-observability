from contextlib import asynccontextmanager
from time import perf_counter
import asyncio

import psycopg
import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from pydantic import BaseModel

from config import settings

structlog.configure(processors=[
    structlog.processors.TimeStamper(fmt="iso", utc=True),
    structlog.processors.add_log_level,
    structlog.processors.JSONRenderer(),
])
log = structlog.get_logger()

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
DURATION = Histogram("http_request_duration_seconds", "HTTP request duration", ["method", "path"])


def connect():
    return psycopg.connect(settings.database_url, connect_timeout=2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    with connect() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id SERIAL PRIMARY KEY, author TEXT, text TEXT)"
        )
    yield


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def observe(request: Request, call_next):
    start = perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    except Exception:
        return JSONResponse({"status": "error"}, status_code=500)
    finally:
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        duration = perf_counter() - start
        REQUESTS.labels(request.method, path, str(status)).inc()
        DURATION.labels(request.method, path).observe(duration)
        log.info("http_request", method=request.method, path=path,
                 status=status, duration_ms=round(duration * 1000, 2))


class Message(BaseModel):
    author: str
    text: str


class Alert(BaseModel):
    status: str
    labels: dict[str, str]
    annotations: dict[str, str] = {}


class AlertPayload(BaseModel):
    status: str
    alerts: list[Alert]


@app.get("/")
def index():
    return {"message": settings.greeting}


@app.get("/health")
def health():
    return {"status": "ok"}


def check_database():
    with psycopg.connect(settings.database_url, connect_timeout=2,
                         options="-c statement_timeout=1000") as conn:
        conn.execute("SELECT 1")


@app.get("/ready")
async def ready():
    try:
        await asyncio.wait_for(asyncio.to_thread(check_database), timeout=3)
    except (psycopg.Error, TimeoutError, OSError):
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.post("/alerts/webhook")
def alerts(payload: AlertPayload):
    log.info("alert_received", payload=payload.model_dump())
    return {"ok": True}


@app.get("/messages")
def list_messages():
    with connect() as conn:
        rows = conn.execute(
            "SELECT author, text FROM messages ORDER BY id DESC"
        ).fetchall()
    return [{"author": author, "text": text} for author, text in rows]


@app.post("/messages")
def add_message(message: Message):
    with connect() as conn:
        conn.execute(
            "INSERT INTO messages (author, text) VALUES (%s, %s)",
            (message.author, message.text),
        )
    return {"ok": True}
