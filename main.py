import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from parser import parse_order_with_alternatives

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.environ.get("DATA_DIR", str(BASE_DIR / "data")))
DATABASE_PATH = DATA_DIR / "order_sollunga.db"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE_PATH):
        pass
    yield


app = FastAPI(lifespan=lifespan)


class ParseRequest(BaseModel):
    transcript: str
    alternatives: list[str] = Field(default_factory=list)


@app.get("/", response_class=FileResponse)
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/table/{n}", response_class=FileResponse)
async def table_page(n: int) -> FileResponse:
    return FileResponse(STATIC_DIR / "customer.html")


@app.post("/api/parse")
def parse_transcript(request: ParseRequest) -> dict[str, Any]:
    return parse_order_with_alternatives(request.transcript, request.alternatives)


@app.get("/kitchen", response_class=HTMLResponse)
async def kitchen_page() -> str:
    return "<html><body><h1>Kitchen</h1></body></html>"


@app.get("/owner", response_class=HTMLResponse)
async def owner_page() -> str:
    return "<html><body><h1>Owner</h1></body></html>"


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
