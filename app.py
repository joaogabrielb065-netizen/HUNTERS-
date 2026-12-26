import asyncio
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

load_dotenv()
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("radar")

API = "https://api.kick.com"
TOKEN_URL = "https://id.kick.com/oauth/token"
SLUG = os.getenv("KICK_CHANNEL_SLUG", "renatogarcia").strip().lower()
OFFLINE_POLL_SECONDS = max(60, int(os.getenv("OFFLINE_POLL_SECONDS", "300")))
LIVE_POLL_SECONDS = max(15, int(os.getenv("LIVE_POLL_SECONDS", "30")))
DB_PATH = Path(os.getenv("DATABASE_PATH", "data/radar.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

status = {"is_live": None, "title": None, "started_at": None, "last_check": None, "error": None}

def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            title TEXT,
            started_at TEXT,
            ended_at TEXT,
            detected_at TEXT NOT NULL
        )""")


def load_state():
    with connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS monitor_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            is_live INTEGER,
            title TEXT,
            started_at TEXT,
            last_check TEXT
        )""")
        row = conn.execute(
            "SELECT is_live, title, started_at, last_check FROM monitor_state WHERE id = 1"
        ).fetchone()
        if row:
            status.update(
                is_live=None if row["is_live"] is None else bool(row["is_live"]),
                title=row["title"],
                started_at=row["started_at"],
                last_check=row["last_check"]
            )

def save_state():
    with connect() as conn:
        conn.execute(
            """INSERT INTO monitor_state(id, is_live, title, started_at, last_check)
               VALUES(1, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 is_live=excluded.is_live,
                 title=excluded.title,
                 started_at=excluded.started_at,
                 last_check=excluded.last_check""",
            (
                None if status["is_live"] is None else int(status["is_live"]),
                status["title"],
                status["started_at"],
                status["last_check"]
            )
        )

async def get_token(client):
    client_id = os.getenv("KICK_CLIENT_ID", "")
    client_secret = os.getenv("KICK_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise RuntimeError("Faltam KICK_CLIENT_ID e KICK_CLIENT_SECRET nas variáveis de ambiente.")
    response = await client.post(TOKEN_URL, data={
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }, headers={"Content-Type": "application/x-www-form-urlencoded"})
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("A Kick não retornou access_token.")
    return token

async def kick_get(client, path, token, params=None):
    response = await client.get(API + path, params=params,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    response.raise_for_status()
    return response.json()

async def find_channel_id(client, token):
    payload = await kick_get(client, "/public/v1/channels", token, {"slug": SLUG})
    rows = payload.get("data") or []
    if not rows:
        raise RuntimeError(f"Canal @{SLUG} não encontrado na API da Kick.")
    channel = rows[0]
    channel_id = channel.get("broadcaster_user_id") or channel.get("user_id")
    if not channel_id:
        raise RuntimeError("A API não retornou o ID público do canal.")
    return int(channel_id)

async def get_live(client, token, user_id):
    payload = await kick_get(client, "/public/v1/users/livestreams", token, [("user_id", str(user_id))])
    rows = payload.get("data") or []
    return rows[0] if rows else None

def save_event(kind, title, started_at, ended_at):
    with connect() as conn:
        conn.execute(
            "INSERT INTO events(event_type,title,started_at,ended_at,detected_at) VALUES(?,?,?,?,?)",
            (kind, title, started_at, ended_at, datetime.now(timezone.utc).isoformat())
        )

async def monitor():
    token = None
    token_at = 0.0
    user_id = None
    async with httpx.AsyncClient(timeout=20) as client:
        while True:
            try:
                now = asyncio.get_running_loop().time()
                if token is None or now - token_at > 3000:
                    token = await get_token(client)
                    token_at = now
                    user_id = None
                if user_id is None:
                    user_id = await find_channel_id(client, token)

                stream = await get_live(client, token, user_id)
                live = stream is not None
                title = (stream or {}).get("title")
                started = (stream or {}).get("started_at")
                previous = status["is_live"]

                if previous is None and live:
                    save_event("detected_live_on_startup", title, started, None)
                elif previous is not None and live != previous:
                    save_event(
                        "started" if live else "ended",
                        title if live else status.get("title"),
                        started if live else status.get("started_at"),
                        None if live else datetime.now(timezone.utc).isoformat()
                    )

                status.update(
                    is_live=live,
                    title=title,
                    started_at=started,
                    last_check=datetime.now(timezone.utc).isoformat(),
                    error=None
                )
                save_state()
                # Verificação leve offline; acompanhamento mais frequente durante a live.
                delay = LIVE_POLL_SECONDS if live else OFFLINE_POLL_SECONDS

            except httpx.HTTPStatusError as exc:
                status["error"] = f"Erro HTTP da Kick: {exc.response.status_code}"
                log.warning(status["error"])
                delay = OFFLINE_POLL_SECONDS
                if exc.response.status_code == 401:
                    token = None
                if exc.response.status_code == 404:
                    user_id = None
            except Exception as exc:
                status["error"] = str(exc)
                log.exception("Falha na consulta da Kick")
                delay = OFFLINE_POLL_SECONDS

            await asyncio.sleep(delay)

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    load_state()
    task = asyncio.create_task(monitor())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

app = FastAPI(title="Radar dos Hunters", version="0.2.0", lifespan=lifespan)

@app.get("/health")
async def health():
    return {"ok": True, "last_check": status["last_check"], "error": status["error"]}

@app.get("/events")
async def events(limit: int = 50):
    limit = min(max(limit, 1), 200)
    with connect() as conn:
        rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]

@app.get("/", response_class=HTMLResponse)
async def home():
    if status["is_live"] is None:
        label = "AGUARDANDO PRIMEIRA CONSULTA"
    else:
        label = "AO VIVO" if status["is_live"] else "OFFLINE"
    return f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Radar dos Hunters</title>
<body style="margin:0;background:#101010;color:#f5f5f5;font-family:Arial,sans-serif;padding:28px">
<main style="max-width:680px;margin:auto"><h1>🌳 Radar dos Hunters</h1>
<p>Monitoramento público da Kick</p><h2>{label}</h2>
<p><b>Canal:</b> @{SLUG}</p><p><b>Título:</b> {status.get("title") or "—"}</p>
<p><b>Início:</b> {status.get("started_at") or "—"}</p>
<p><b>Última consulta:</b> {status.get("last_check") or "Aguardando"}</p>
<p><b>Intervalo atual:</b> {LIVE_POLL_SECONDS if status.get("is_live") else OFFLINE_POLL_SECONDS} segundos</p>
<p style="color:#ffaaaa">{status.get("error") or ""}</p>
<a style="color:#e6c36a" href="/events">Histórico de transmissões</a></main></body></html>"""
