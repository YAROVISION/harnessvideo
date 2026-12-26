"""Always-On Telegram Bridge for Paperclip + Scale-to-Zero Media Factory."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ALLOWED_CHATS = {
    s.strip()
    for s in os.environ.get("TELEGRAM_ALLOWED_CHAT_IDS", "").split(",")
    if s.strip()
}
PAPERCLIP_URL = os.environ.get("PAPERCLIP_URL", "http://host.docker.internal:3100").rstrip("/")
PAPERCLIP_API_KEY = os.environ.get("PAPERCLIP_API_KEY", "")
PAPERCLIP_COMPANY_ID = os.environ.get("PAPERCLIP_COMPANY_ID", "d047a8dd-b78d-43d5-b16b-29f836fc75c2")
PAPERCLIP_PRODUCER_AGENT_ID = os.environ.get("PAPERCLIP_PRODUCER_AGENT_ID", "6ef30b71-698a-4480-a7c3-b655179273e0")
MCP_OPS_URL = os.environ.get("MCP_OPS_URL", "http://mcp-docker-ops:8090").rstrip("/")
MAX_PREVIEW_BYTES = 48 * 1024 * 1024
DEBOUNCE_SEC = 2.5

http_client: httpx.AsyncClient | None = None
_pending_chunks: dict[str, list[str]] = {}
_pending_timers: dict[str, asyncio.Task[None]] = {}


def _tg_url(method: str) -> str:
    return f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"


def _paperclip_headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if "host.docker.internal" in PAPERCLIP_URL:
        headers["Host"] = "localhost:3100"
    if PAPERCLIP_API_KEY:
        headers["Authorization"] = f"Bearer {PAPERCLIP_API_KEY}"
    return headers


async def _send_message(chat_id: str, text: str, reply_markup: dict[str, Any] | None = None) -> None:
    if not BOT_TOKEN or not http_client:
        return
    payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    await http_client.post(_tg_url("sendMessage"), json=payload, timeout=15.0)


async def _create_paperclip_issue(title: str, description: str, source_chat_id: str) -> dict[str, Any]:
    assert http_client is not None
    payload: dict[str, Any] = {
        "title": title[:120],
        "description": f"{description}\n\n[Telegram chat_id: {source_chat_id}]",
        "status": "todo",
    }
    if PAPERCLIP_PRODUCER_AGENT_ID:
        payload["assigneeAgentId"] = PAPERCLIP_PRODUCER_AGENT_ID
    resp = await http_client.post(
        f"{PAPERCLIP_URL}/api/companies/{PAPERCLIP_COMPANY_ID}/issues",
        json=payload,
        headers=_paperclip_headers(),
        timeout=15.0,
    )
    resp.raise_for_status()
    return resp.json()


async def _transcribe_voice(file_id: str) -> str:
    assert http_client is not None
    meta = await http_client.get(_tg_url("getFile"), params={"file_id": file_id}, timeout=15.0)
    meta.raise_for_status()
    file_path = meta.json()["result"]["file_path"]
    audio = await http_client.get(f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}", timeout=30.0)
    audio.raise_for_status()

    files = {"file": ("voice.ogg", audio.content, "audio/ogg")}
    resp = await http_client.post(
        f"{MCP_OPS_URL}/wake/voicestudio/v1/audio/transcriptions",
        files=files,
        timeout=90.0,
    )
    resp.raise_for_status()
    return resp.json().get("text", "").strip()


async def _handle_update(update: dict[str, Any]) -> None:
    assert http_client is not None
    if "callback_query" in update:
        cq = update["callback_query"]
        chat_id = str(cq["message"]["chat"]["id"])
        if chat_id not in ALLOWED_CHATS:
            return
        data = cq.get("data", "")
        if data.startswith("approve:") or data.startswith("reject:"):
            action, approval_id = data.split(":", 1)
            await http_client.post(
                f"{PAPERCLIP_URL}/api/approvals/{approval_id}/{action}",
                headers=_paperclip_headers(),
                timeout=15.0,
            )
            await http_client.post(_tg_url("answerCallbackQuery"), json={"callback_query_id": cq["id"], "text": f"OK: {action}"})
            await _send_message(chat_id, f"Рішення `{action}` надіслано для Approval `{approval_id}`.")
        return

    msg = update.get("message")
    if not msg:
        return
    chat_id = str(msg["chat"]["id"])
    if chat_id not in ALLOWED_CHATS:
        return

    text = (msg.get("text") or msg.get("caption") or "").strip()
    if text == "/start":
        await _send_message(chat_id, "YAROVISION Telegram Bridge активний. Надішліть задачу, посилання або голосове повідомлення.")
        return

    if text == "/status":
        r = await http_client.get(f"{MCP_OPS_URL}/services/power-state", timeout=10.0)
        services = r.json().get("services", {})
        lines = [f"- {k}: {v['status']} ({v['brand']})" for k, v in services.items()]
        await _send_message(chat_id, "Стан сервісів:\n" + "\n".join(lines))
        return

    if "voice" in msg and not text:
        try:
            await _send_message(chat_id, "Розпізнаю голосове повідомлення...")
            text = await _transcribe_voice(msg["voice"]["file_id"])
        except Exception as exc:
            await _send_message(chat_id, f"Не вдалося розпізнати голос: {exc}")
            return

    if not text:
        return

    _pending_chunks.setdefault(chat_id, []).append(text)
    old_timer = _pending_timers.get(chat_id)
    if old_timer and not old_timer.done():
        old_timer.cancel()
    _pending_timers[chat_id] = asyncio.create_task(_flush_text_chunks(chat_id))


async def _flush_text_chunks(chat_id: str) -> None:
    try:
        await asyncio.sleep(DEBOUNCE_SEC)
    except asyncio.CancelledError:
        return
    chunks = _pending_chunks.pop(chat_id, [])
    _pending_timers.pop(chat_id, None)
    if not chunks:
        return
    full_text = "\n".join(chunks)
    title = chunks[0].splitlines()[0][:120]
    try:
        issue = await _create_paperclip_issue(title, full_text, chat_id)
        issue_ref = issue.get("identifier") or issue.get("id", "created")
        suffix = f" (об'єднано частин: {len(chunks)})" if len(chunks) > 1 else ""
        await _send_message(chat_id, f"Задачу передано в Paperclip (Issue: {issue_ref}){suffix}.")
    except Exception as exc:
        await _send_message(chat_id, f"Paperclip недоступний або повернув помилку: {exc}")


async def _polling_loop() -> None:
    if not BOT_TOKEN:
        return
    offset = 0
    while True:
        try:
            assert http_client is not None
            resp = await http_client.get(
                _tg_url("getUpdates"),
                params={"timeout": 30, "offset": offset},
                timeout=40.0,
            )
            if resp.status_code == 200:
                for upd in resp.json().get("result", []):
                    offset = upd["update_id"] + 1
                    await _handle_update(upd)
            else:
                print(f"[telegram-bot] getUpdates HTTP {resp.status_code}: {resp.text}", flush=True)
                await asyncio.sleep(5.0)
        except Exception as exc:
            print(f"[telegram-bot] polling error: {exc}", flush=True)
            await asyncio.sleep(5.0)


@asynccontextmanager
async def lifespan(_: FastAPI):
    global http_client
    http_client = httpx.AsyncClient()
    poll_task = asyncio.create_task(_polling_loop())
    try:
        yield
    finally:
        poll_task.cancel()
        await http_client.aclose()


app = FastAPI(title="YAROVISION Telegram Bridge", lifespan=lifespan)


class NotifyRequest(BaseModel):
    chat_id: str | None = None
    text: str


class ApprovalRequest(BaseModel):
    chat_id: str | None = None
    approval_id: str
    summary: str
    video_path: str | None = None


class SendFilesRequest(BaseModel):
    chat_id: str | None = None
    text: str
    file_paths: list[str] = []


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "polling_enabled": bool(BOT_TOKEN), "allowed_chats": len(ALLOWED_CHATS)}


@app.post("/notify")
async def notify(req: NotifyRequest) -> dict[str, str]:
    targets = [req.chat_id] if req.chat_id else sorted(ALLOWED_CHATS)
    for cid in targets:
        await _send_message(cid, req.text)
    return {"status": "sent"}


@app.post("/approval-request")
async def approval_request(req: ApprovalRequest) -> dict[str, str]:
    assert http_client is not None
    targets = [req.chat_id] if req.chat_id else sorted(ALLOWED_CHATS)
    markup = {
        "inline_keyboard": [[
            {"text": "Approve", "callback_data": f"approve:{req.approval_id}"},
            {"text": "Reject", "callback_data": f"reject:{req.approval_id}"},
        ]]
    }
    for cid in targets:
        if req.video_path and Path(req.video_path).is_file():
            vp = Path(req.video_path)
            if vp.stat().st_size > MAX_PREVIEW_BYTES:
                raise HTTPException(status_code=400, detail="Preview exceeds 48 MB limit")
            with vp.open("rb") as f:
                await http_client.post(
                    _tg_url("sendVideo"),
                    data={"chat_id": cid, "caption": req.summary},
                    files={"video": (vp.name, f, "video/mp4")},
                    timeout=60.0,
                )
        await _send_message(cid, f"Approval #{req.approval_id}:\n{req.summary}", reply_markup=markup)
    return {"status": "sent"}


@app.post("/send-files")
async def send_files(req: SendFilesRequest) -> dict[str, str]:
    assert http_client is not None
    targets = [req.chat_id] if req.chat_id else sorted(ALLOWED_CHATS)
    for cid in targets:
        if req.text:
            await _send_message(cid, req.text)
        for raw_path in req.file_paths:
            p = Path(raw_path)
            if not p.is_file():
                continue
            if p.stat().st_size > MAX_PREVIEW_BYTES:
                raise HTTPException(status_code=400, detail=f"File exceeds 48 MB limit: {p.name}")
            ext = p.suffix.lower()
            if ext in {".mp4", ".mov", ".webm"}:
                method, field, mime = "sendVideo", "video", "video/mp4"
            elif ext in {".mp3", ".wav", ".ogg", ".m4a"}:
                method, field, mime = "sendAudio", "audio", "audio/mpeg"
            else:
                method, field, mime = "sendDocument", "document", "application/octet-stream"
            with p.open("rb") as f:
                await http_client.post(
                    _tg_url(method),
                    data={"chat_id": cid},
                    files={field: (p.name, f, mime)},
                    timeout=60.0,
                )
    return {"status": "sent"}
