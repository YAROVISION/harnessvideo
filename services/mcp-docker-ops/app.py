"""Always-On Lifecycle Controller, Wake-on-Demand Router, and Idle Reaper."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Request, Response

PLATFORM = os.environ.get("PLATFORM", "macos")
DOCKER_PROXY_URL = os.environ.get("DOCKER_PROXY_URL", "http://docker-socket-proxy:2375")
HOST_HELPER_URL = os.environ.get("HOST_HELPER_URL", "http://host.docker.internal:3999")
HOST_HELPER_TOKEN = os.environ.get("HOST_HELPER_TOKEN", "")
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
COMPOSE_PROJECT = os.environ.get("COMPOSE_PROJECT_NAME", "yarovision-harness")
REAPER_INTERVAL = int(os.environ.get("IDLE_REAPER_INTERVAL_SEC", "60"))
MIN_FREE_DISK_GB = int(os.environ.get("MIN_FREE_DISK_GB", "15"))
MEDIA_TMP_DIR = Path(os.environ.get("MEDIA_TMP_DIR", "/data/media/tmp"))
REGISTRY_PATH = Path(os.environ.get("REGISTRY_PATH", "/app/on_demand_registry.json"))

REGISTRY: dict[str, dict[str, Any]] = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))["services"]
redis_client: aioredis.Redis | None = None
http_client: httpx.AsyncClient | None = None


def _service_mode(svc: str) -> str:
    cfg = REGISTRY[svc]
    return cfg["mode_macos"] if PLATFORM == "macos" else cfg["mode_linux"]


def _resolve_url(url: str | None, mode: str) -> str | None:
    if not url:
        return None
    if mode == "host_helper" and "127.0.0.1" in url:
        return url.replace("127.0.0.1", "host.docker.internal")
    return url


async def _find_container_id(svc: str) -> str | None:
    assert http_client is not None
    resp = await http_client.get(f"{DOCKER_PROXY_URL}/containers/json?all=1")
    resp.raise_for_status()
    for c in resp.json():
        labels = c.get("Labels") or {}
        if labels.get("com.docker.compose.project") == COMPOSE_PROJECT and labels.get("com.docker.compose.service") == svc:
            return c["Id"]
        names = c.get("Names") or []
        if any(n.lstrip("/").startswith(f"{COMPOSE_PROJECT}-{svc}") for n in names):
            return c["Id"]
    return None


async def _is_healthy(svc: str) -> bool:
    assert http_client is not None
    mode = _service_mode(svc)
    url = _resolve_url(REGISTRY[svc].get("health_url"), mode)
    if mode == "docker":
        # Inside Docker control-net, address container by service name
        port = REGISTRY[svc]["port"]
        path = "/" + url.split(":", 2)[2].split("/", 1)[1] if url and "/" in url.split(":", 2)[2] else "/health"
        url = f"http://{svc}:{port}{path}"
    if not url:
        return False
    try:
        r = await http_client.get(url, timeout=3.0)
        return r.status_code < 400
    except httpx.HTTPError:
        return False


async def _is_busy(svc: str) -> bool:
    assert http_client is not None
    mode = _service_mode(svc)
    url = _resolve_url(REGISTRY[svc].get("busy_check_url"), mode)
    if not url:
        return False
    if mode == "docker":
        port = REGISTRY[svc]["port"]
        path = "/" + url.split(":", 2)[2].split("/", 1)[1]
        url = f"http://{svc}:{port}{path}"
    try:
        r = await http_client.get(url, timeout=3.0)
        if r.status_code >= 400:
            return False
        data = r.json()
        if isinstance(data, list):
            return len(data) > 0
        if isinstance(data, dict):
            for key in ("jobs", "tasks", "items", "active"):
                if isinstance(data.get(key), list):
                    return len(data[key]) > 0
        return bool(data)
    except Exception:
        return False


async def _touch_active(svc: str) -> None:
    if redis_client:
        await redis_client.set(f"service:last_active:{svc}", str(int(time.time())))


async def start_service(svc: str, wait_healthy: bool = True) -> dict[str, Any]:
    if svc not in REGISTRY:
        raise HTTPException(status_code=404, detail=f"Unknown service: {svc}")
    assert http_client is not None

    if await _is_healthy(svc):
        await _touch_active(svc)
        return {"service": svc, "status": "running"}

    # Enforce gpu_exclusive: stop idle conflicting GPU services first
    if REGISTRY[svc].get("gpu_exclusive"):
        for other, cfg in REGISTRY.items():
            if other != svc and cfg.get("gpu_exclusive") and await _is_healthy(other):
                if not await _is_busy(other):
                    await stop_service(other, force=False)

    mode = _service_mode(svc)
    if mode == "host_helper":
        headers = {"Authorization": f"Bearer {HOST_HELPER_TOKEN}"}
        r = await http_client.post(f"{HOST_HELPER_URL}/services/{svc}/start", headers=headers, timeout=10.0)
        r.raise_for_status()
    else:
        cid = await _find_container_id(svc)
        if not cid:
            raise HTTPException(status_code=404, detail=f"Container not found for service: {svc}")
        r = await http_client.post(f"{DOCKER_PROXY_URL}/containers/{cid}/start", timeout=15.0)
        if r.status_code not in (204, 304):
            r.raise_for_status()

    if wait_healthy:
        deadline = time.time() + int(REGISTRY[svc].get("cold_start_timeout_sec", 60))
        while time.time() < deadline:
            if await _is_healthy(svc):
                await _touch_active(svc)
                return {"service": svc, "status": "running"}
            await asyncio.sleep(2.0)
        raise HTTPException(status_code=504, detail=f"Service {svc} timed out waiting for health")

    await _touch_active(svc)
    return {"service": svc, "status": "starting"}


async def stop_service(svc: str, force: bool = False) -> dict[str, Any]:
    if svc not in REGISTRY:
        raise HTTPException(status_code=404, detail=f"Unknown service: {svc}")
    assert http_client is not None

    if not force and await _is_busy(svc):
        if redis_client:
            await redis_client.set(f"service:stop_after_job:{svc}", "1")
        return {"service": svc, "status": "busy_deferred_stop"}

    mode = _service_mode(svc)
    if mode == "host_helper":
        headers = {"Authorization": f"Bearer {HOST_HELPER_TOKEN}"}
        r = await http_client.post(f"{HOST_HELPER_URL}/services/{svc}/stop", headers=headers, timeout=10.0)
        r.raise_for_status()
    else:
        cid = await _find_container_id(svc)
        if cid:
            r = await http_client.post(f"{DOCKER_PROXY_URL}/containers/{cid}/stop?t=30", timeout=35.0)
            if r.status_code not in (204, 304):
                r.raise_for_status()

    if redis_client:
        await redis_client.delete(f"service:stop_after_job:{svc}")
    return {"service": svc, "status": "stopped"}


async def _idle_reaper_loop() -> None:
    while True:
        await asyncio.sleep(REAPER_INTERVAL)
        if not redis_client:
            continue
        now = int(time.time())
        for svc, cfg in REGISTRY.items():
            try:
                if not await _is_healthy(svc):
                    continue
                if await _is_busy(svc):
                    await _touch_active(svc)
                    continue
                stop_flag = await redis_client.get(f"service:stop_after_job:{svc}")
                last_raw = await redis_client.get(f"service:last_active:{svc}")
                last_active = int(last_raw) if last_raw else now
                idle_limit = int(cfg.get("idle_timeout_min", 15)) * 60
                if stop_flag or (now - last_active >= idle_limit):
                    await stop_service(svc, force=False)
            except Exception:
                continue


@asynccontextmanager
async def lifespan(_: FastAPI):
    global redis_client, http_client
    redis_client = aioredis.from_url(REDIS_URL, decode_responses=True)
    http_client = httpx.AsyncClient()
    reaper_task = asyncio.create_task(_idle_reaper_loop())
    try:
        yield
    finally:
        reaper_task.cancel()
        await http_client.aclose()
        await redis_client.aclose()


app = FastAPI(title="YAROVISION mcp-docker-ops", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "platform": PLATFORM, "services": list(REGISTRY.keys())}


@app.get("/services/power-state")
async def power_state() -> dict[str, Any]:
    result: dict[str, Any] = {}
    for svc, cfg in REGISTRY.items():
        running = await _is_healthy(svc)
        result[svc] = {
            "brand": cfg["brand"],
            "mode": _service_mode(svc),
            "status": "running" if running else "stopped",
            "gpu_exclusive": cfg.get("gpu_exclusive", False),
            "idle_timeout_min": cfg.get("idle_timeout_min", 15),
        }
    return {"platform": PLATFORM, "services": result}


@app.post("/services/{svc}/start")
async def api_start(svc: str, wait_healthy: bool = True) -> dict[str, Any]:
    return await start_service(svc, wait_healthy=wait_healthy)


@app.post("/services/{svc}/stop")
async def api_stop(svc: str, force: bool = False) -> dict[str, Any]:
    return await stop_service(svc, force=force)


@app.get("/hardware/health")
async def hardware_health() -> dict[str, Any]:
    target = MEDIA_TMP_DIR if MEDIA_TMP_DIR.exists() else Path("/")
    usage = shutil.disk_usage(target)
    free_gb = round(usage.free / (1024**3), 2)
    return {
        "disk_free_gb": free_gb,
        "disk_guard_ok": free_gb >= MIN_FREE_DISK_GB,
        "min_free_disk_gb": MIN_FREE_DISK_GB,
    }


@app.api_route("/wake/{svc}/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
async def wake_router(svc: str, path: str, request: Request) -> Response:
    await start_service(svc, wait_healthy=True)
    assert http_client is not None
    mode = _service_mode(svc)
    port = REGISTRY[svc]["port"]
    host = "host.docker.internal" if mode == "host_helper" else svc
    target_url = f"http://{host}:{port}/{path}"
    if request.url.query:
        target_url += f"?{request.url.query}"

    headers = {k: v for k, v in request.headers.items() if k.lower() != "host"}
    body = await request.body()
    proxied = await http_client.request(request.method, target_url, headers=headers, content=body, timeout=120.0)
    await _touch_active(svc)
    return Response(content=proxied.content, status_code=proxied.status_code, headers=dict(proxied.headers))
