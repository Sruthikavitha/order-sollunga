import json
import logging
import os
import sqlite3
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from parser import parse_order_with_alternatives

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
DATABASE_PATH = DATA_DIR / "order_sollunga.db"
logger = logging.getLogger(__name__)
CONNECTED_CLIENTS: set[WebSocket] = set()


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
    yield


app = FastAPI(lifespan=lifespan)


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
            logger.warning("Removing disconnected WebSocket client: %s", error)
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


class ParseRequest(BaseModel):
    transcript: str
    alternatives: list[str] = Field(default_factory=list)


class OrderItemRequest(BaseModel):
    dish: str
    quantity: int = Field(gt=0)
    changes: list[str] = Field(default_factory=list)


class CreateOrderRequest(BaseModel):
    table: int = Field(gt=0)
    items: list[OrderItemRequest] = Field(min_length=1)
    started_at: datetime


class TableActionRequest(BaseModel):
    table: int = Field(gt=0)


@app.get("/", response_class=FileResponse)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/table/{n}", response_class=FileResponse)
async def table_page(n: int) -> FileResponse:
    return FileResponse(STATIC_DIR / "customer.html")


@app.post("/api/parse")
def parse_transcript(request: ParseRequest) -> dict[str, Any]:
    return parse_order_with_alternatives(request.transcript, request.alternatives)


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
