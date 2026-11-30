import json
import logging
import os
import re
import sqlite3
import unicodedata
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, AsyncIterator
from uuid import uuid4

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

import asr
from parser import MENU_PATH, get_menu, parse_order_with_alternatives, set_menu

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
DATABASE_PATH = DATA_DIR / "order_sollunga.db"
logger = logging.getLogger(__name__)
CONNECTED_CLIENTS: set[WebSocket] = set()
REQUEST_BODY_LIMITS = {
    "/api/parse": 64 * 1024,
    "/api/orders": 1024 * 1024,
    "/api/asr": 26 * 1024 * 1024,
}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(_connect_database()) as connection:
        with connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    table_no INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    confirmed_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS order_items (
                    order_id INTEGER NOT NULL,
                    dish TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    changes TEXT NOT NULL,
                    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS orders_status_id_idx ON orders(status, id)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS menu_entries (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    price REAL NOT NULL,
                    category TEXT NOT NULL,
                    names TEXT NOT NULL,
                    spellings TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS asr_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    heard_text TEXT NOT NULL,
                    final_order TEXT NOT NULL,
                    language TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            initial_menu = json.loads(MENU_PATH.read_text(encoding="utf-8"))
            for dish in initial_menu:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO menu_entries
                        (id, name, price, category, names, spellings)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        dish["id"],
                        dish["name"],
                        dish["price"],
                        dish.get("category", "Other"),
                        json.dumps(dish.get("names", {}), ensure_ascii=False),
                        json.dumps(dish.get("spellings", []), ensure_ascii=False),
                    ),
                )
            menu_rows = connection.execute(
                "SELECT id, name, price, category, names, spellings FROM menu_entries"
            ).fetchall()
            set_menu(
                [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "price": row["price"],
                        "category": row["category"],
                        "names": json.loads(row["names"]),
                        "spellings": json.loads(row["spellings"]),
                    }
                    for row in menu_rows
                ]
            )
    yield


app = FastAPI(lifespan=lifespan)


def _error_response(
    code: str, message: str, details: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return {"error": error}


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(
    _: Request, error: StarletteHTTPException
) -> JSONResponse:
    logger.warning(
        "request_rejected",
        extra={"status_code": error.status_code, "error_detail": str(error.detail)},
    )
    return JSONResponse(
        status_code=error.status_code,
        content=_error_response("http_error", str(error.detail)),
        headers=error.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _: Request, error: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "location": list(item["loc"]),
            "message": item["msg"],
            "type": item["type"],
        }
        for item in error.errors()
    ]
    logger.info(
        "request_validation_failed",
        extra={"validation_error_count": len(details)},
    )
    return JSONResponse(
        status_code=422,
        content=_error_response(
            "validation_error", "Request validation failed.", details
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, error: Exception
) -> JSONResponse:
    logger.exception(
        "request_failed",
        extra={"path": request.url.path, "error": str(error)},
    )
    return JSONResponse(
        status_code=500,
        content=_error_response("internal_server_error", "Internal server error."),
    )


class RequestSizeLimitMiddleware:
    def __init__(self, application: ASGIApp) -> None:
        self.application = application

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] not in REQUEST_BODY_LIMITS:
            await self.application(scope, receive, send)
            return

        limit = REQUEST_BODY_LIMITS[scope["path"]]
        content_length = next(
            (
                value
                for name, value in scope["headers"]
                if name.lower() == b"content-length"
            ),
            None,
        )
        if content_length is not None:
            try:
                declared_length = int(content_length)
            except ValueError:
                await JSONResponse(
                    status_code=400,
                    content=_error_response("http_error", "Invalid Content-Length."),
                )(scope, receive, send)
                return
            if declared_length < 0:
                await JSONResponse(
                    status_code=400,
                    content=_error_response("http_error", "Invalid Content-Length."),
                )(scope, receive, send)
                return
            if declared_length > limit:
                logger.warning(
                    "request_body_too_large",
                    extra={
                        "path": scope["path"],
                        "limit_bytes": limit,
                        "content_length": declared_length,
                    },
                )
                await JSONResponse(
                    status_code=413,
                    content=_error_response(
                        "request_too_large",
                        "Request body exceeds the allowed size.",
                    ),
                )(scope, receive, send)
                return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(
                        status_code=413,
                        detail="Request body exceeds the allowed size.",
                    )
            return message

        await self.application(scope, limited_receive, send)


app.add_middleware(RequestSizeLimitMiddleware)


def _connect_database() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


async def _broadcast(message: dict[str, Any]) -> None:
    disconnected = []
    for client in tuple(CONNECTED_CLIENTS):
        try:
            await client.send_json(message)
        except (OSError, RuntimeError, WebSocketDisconnect) as error:
            logger.warning("websocket_client_disconnected", extra={"error": str(error)})
            disconnected.append(client)
    for client in disconnected:
        CONNECTED_CLIENTS.discard(client)


def _ticket_from_row(
    connection: sqlite3.Connection, order: sqlite3.Row
) -> dict[str, Any]:
    items = connection.execute(
        "SELECT dish, quantity, changes FROM order_items WHERE order_id = ?",
        (order["id"],),
    ).fetchall()
    return {
        "id": order["id"],
        "table": order["table_no"],
        "status": order["status"],
        "started_at": order["started_at"],
        "confirmed_at": order["confirmed_at"],
        "items": [
            {
                "dish": item["dish"],
                "quantity": item["quantity"],
                "changes": json.loads(item["changes"]),
            }
            for item in items
        ],
    }


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ParseRequest(RequestBody):
    transcript: str = Field(min_length=1, max_length=8192)
    alternatives: list[Annotated[str, Field(min_length=1, max_length=8192)]] = Field(
        default_factory=list, max_length=10
    )


class OrderItemRequest(RequestBody):
    dish: str = Field(min_length=1, max_length=100)
    quantity: int = Field(gt=0)
    changes: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=20
    )


class CreateOrderRequest(RequestBody):
    table: int = Field(gt=0)
    items: list[OrderItemRequest] = Field(min_length=1, max_length=100)
    started_at: datetime
    rejected_transcript: str | None = Field(default=None, max_length=8192)
    language: str | None = Field(default=None, max_length=16)


class TableActionRequest(RequestBody):
    table: int = Field(gt=0)


class MenuDishRequest(RequestBody):
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0, allow_inf_nan=False)
    category: str = Field(default="Other", min_length=1, max_length=80)
    names: dict[
        Annotated[str, Field(min_length=1, max_length=32)],
        Annotated[str, Field(min_length=1, max_length=100)],
    ] = Field(default_factory=dict, max_length=64)
    spellings: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=list, max_length=32
    )


@app.get("/", response_class=FileResponse)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/table/{n}", response_class=FileResponse)
async def table_page(n: int) -> FileResponse:
    return FileResponse(STATIC_DIR / "customer.html")


@app.post("/api/parse")
def parse_transcript(request: ParseRequest) -> dict[str, Any]:
    return parse_order_with_alternatives(request.transcript, request.alternatives)


@app.get("/api/health")
def health() -> dict[str, Any]:
    health_details = asr.get_asr_health()
    return {
        "status": "ok",
        "asr_backend": health_details["asr_backend"],
        "asr_status": health_details["status"],
        "model": health_details["model"],
        "model_loaded": health_details["model_loaded"],
    }


@app.post("/api/asr")
async def transcribe(
    audio_file: UploadFile = File(alias="audio"),
    language: str = Form(default="auto"),
) -> dict[str, Any]:
    if language not in {"ta", "hi", "te", "auto"}:
        raise HTTPException(status_code=422, detail="Unsupported language hint.")
    accepted_types = {"audio/webm", "video/webm", "audio/wav", "audio/x-wav"}
    accepted_extensions = {".webm", ".wav"}
    content_type = (audio_file.content_type or "").split(";", maxsplit=1)[0].lower()
    extension = Path(audio_file.filename or "").suffix.lower()
    if content_type not in accepted_types and extension not in accepted_extensions:
        raise HTTPException(status_code=415, detail="Audio must be webm or wav.")

    audio_bytes = await audio_file.read(25 * 1024 * 1024 + 1)
    await audio_file.close()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file is empty.")
    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Audio file exceeds 25 MB.")

    try:
        return await run_in_threadpool(asr.transcribe_audio, audio_bytes, language)
    except asr.ModelNotLoadedError as error:
        raise HTTPException(status_code=503, detail="model not loaded") from error


def _menu_slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_")
    return slug or f"dish_{uuid4().hex[:8]}"


@app.get("/api/menu")
def list_menu() -> list[dict[str, Any]]:
    return get_menu()


@app.post("/api/menu")
async def add_menu_dish(request: MenuDishRequest) -> dict[str, Any]:
    dish_id = _menu_slug(request.name)
    dish = {
        "id": dish_id,
        "name": request.name.strip(),
        "price": request.price,
        "category": request.category.strip(),
        "names": request.names,
        "spellings": list(dict.fromkeys([request.name.strip(), *request.spellings])),
    }
    with closing(_connect_database()) as connection:
        with connection:
            if connection.execute(
                "SELECT 1 FROM menu_entries WHERE id = ?", (dish_id,)
            ).fetchone():
                raise HTTPException(status_code=409, detail="Dish already exists.")
            connection.execute(
                """
                INSERT INTO menu_entries (id, name, price, category, names, spellings)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    dish["id"],
                    dish["name"],
                    dish["price"],
                    dish["category"],
                    json.dumps(dish["names"], ensure_ascii=False),
                    json.dumps(dish["spellings"], ensure_ascii=False),
                ),
            )
            rows = connection.execute(
                "SELECT id, name, price, category, names, spellings FROM menu_entries"
            ).fetchall()
            set_menu(
                [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "price": row["price"],
                        "category": row["category"],
                        "names": json.loads(row["names"]),
                        "spellings": json.loads(row["spellings"]),
                    }
                    for row in rows
                ]
            )
    await _broadcast({"type": "menu_updated", "dish": dish})
    return dish


@app.post("/api/orders")
async def create_order(request: CreateOrderRequest) -> dict[str, Any]:
    confirmed_at = datetime.now(timezone.utc).isoformat()
    with closing(_connect_database()) as connection:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO orders (table_no, status, started_at, confirmed_at)
                VALUES (?, 'new', ?, ?)
                """,
                (request.table, request.started_at.isoformat(), confirmed_at),
            )
            order_id = cursor.lastrowid
            connection.executemany(
                """
                INSERT INTO order_items (order_id, dish, quantity, changes)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        order_id,
                        item.dish,
                        item.quantity,
                        json.dumps(item.changes, ensure_ascii=False),
                    )
                    for item in request.items
                ],
            )
            order = connection.execute(
                "SELECT * FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
            ticket = _ticket_from_row(connection, order)
            if request.rejected_transcript:
                connection.execute(
                    """
                    INSERT INTO asr_feedback
                        (heard_text, final_order, language, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        request.rejected_transcript,
                        json.dumps(
                            [item.model_dump() for item in request.items],
                            ensure_ascii=False,
                        ),
                        request.language or "auto",
                        confirmed_at,
                    ),
                )
    logger.info(
        "order_created",
        extra={"order_id": ticket["id"], "table_number": ticket["table"]},
    )
    await _broadcast({"type": "order", **ticket})
    return ticket


@app.get("/api/orders")
def list_orders(status: str = "new") -> list[dict[str, Any]]:
    with closing(_connect_database()) as connection:
        orders = connection.execute(
            "SELECT * FROM orders WHERE status = ? ORDER BY id DESC", (status,)
        ).fetchall()
        return [_ticket_from_row(connection, order) for order in orders]


@app.post("/api/orders/{order_id}/done")
async def mark_order_done(order_id: int) -> dict[str, Any]:
    with closing(_connect_database()) as connection:
        with connection:
            order = connection.execute(
                "SELECT * FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
            if order is None:
                raise HTTPException(status_code=404, detail="Order not found")
            connection.execute(
                "UPDATE orders SET status = 'done' WHERE id = ?", (order_id,)
            )
            order = connection.execute(
                "SELECT * FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
            ticket = _ticket_from_row(connection, order)
    await _broadcast(
        {
            "type": "order_done",
            "id": ticket["id"],
            "table": ticket["table"],
            "status": ticket["status"],
        }
    )
    return ticket


@app.post("/api/bill")
async def request_bill(request: TableActionRequest) -> dict[str, Any]:
    message = {"type": "bill", "table": request.table}
    await _broadcast(message)
    return message


@app.post("/api/waiter")
async def request_waiter(request: TableActionRequest) -> dict[str, Any]:
    message = {"type": "waiter", "table": request.table}
    await _broadcast(message)
    return message


@app.get("/kitchen", response_class=FileResponse)
async def kitchen_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "kitchen.html")


@app.get("/owner", response_class=HTMLResponse)
async def owner_page() -> str:
    return "<html><body><h1>Owner</h1></body></html>"


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    CONNECTED_CLIENTS.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        CONNECTED_CLIENTS.discard(websocket)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
