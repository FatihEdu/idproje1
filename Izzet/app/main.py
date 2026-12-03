"""FM Weather Local Backend API (Izzet) — FastAPI + SQLite + Native WebSockets."""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import shutil
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.config import PROTOTYPE_DISCLAIMER, Settings, load_dotenv
from app.database import Database, _age_seconds
from app.schemas import validate_telemetry_json, validate_weather_json

logger = logging.getLogger("fm_weather_backend")
MAX_WEATHER_BYTES = 512 * 1024  # 512 KiB


class LiveHub:
    """Tracks active WebSocket publishers (/ws/telemetry) and broadcasts to dashboard clients (/ws/dashboard)."""

    def __init__(self) -> None:
        self.telemetry_publishers: int = 0
        self.dashboard_clients: set[WebSocket] = set()

    async def broadcast(self, event_type: str, data: Any) -> None:
        if not self.dashboard_clients:
            return
        payload = json.dumps(
            {"type": event_type, "sent_at_utc": datetime.now(timezone.utc).isoformat(), "data": data},
            ensure_ascii=False,
        )
        dead: list[WebSocket] = []
        for ws in list(self.dashboard_clients):
            try:
                await asyncio.wait_for(ws.send_text(payload), timeout=3.0)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.dashboard_clients.discard(ws)


def _format_errors(exc: Exception) -> list[str]:
    if isinstance(exc, ValidationError):
        return [
            f"{'.'.join(str(p) for p in e['loc']) or 'payload'}: {e['msg']}"
            for e in exc.errors()
        ]
    return [str(exc)]


def _check_token(expected: str, query_token: str | None, api_key: str | None, auth_header: str | None) -> bool:
    if not expected:
        return True
    candidates: list[str] = []
    if query_token:
        candidates.append(query_token.strip())
    if api_key:
        candidates.append(api_key.strip())
    if auth_header and auth_header.strip().lower().startswith("bearer "):
        candidates.append(auth_header.strip()[7:].strip())
    return any(hmac.compare_digest(c, expected) for c in candidates)


def _is_write_authorized(settings: Settings, request: Request | WebSocket) -> bool:
    return _check_token(
        settings.api_token,
        request.query_params.get("token"),
        request.headers.get("x-api-key"),
        request.headers.get("authorization"),
    )


def _is_read_authorized(settings: Settings, request: Request | WebSocket) -> bool:
    if not settings.api_token or not settings.auth_require_read:
        return True
    return _is_write_authorized(settings, request)


def _error_response(message: str, details: list[str], status_code: int, schema_valid: bool = False) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": message, "schema_valid": schema_valid, "details": details},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()
    db = Database(cfg)
    hub = LiveHub()
    started_at = datetime.now(timezone.utc)

    async def _retention_loop() -> None:
        while True:
            try:
                deleted = db.prune_old_telemetry()
                if deleted > 0:
                    logger.info("Telemetri budama: %d eski kayıt silindi.", deleted)
            except Exception as exc:
                logger.warning("Telemetri budama hatası: %s", exc)
            await asyncio.sleep(900)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        db.initialize()
        task = asyncio.create_task(_retention_loop())
        try:
            yield
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    app = FastAPI(
        title="FM Weather Local Backend API (Izzet)",
        version="1.0.0",
        description="Çevrimdışı FM hava durumu yerel API, SQLite kalıcılık ve FM/GPS telemetri sunucusu.",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.db = db
    app.state.hub = hub

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _build_health() -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        db_ok = True
        stats = {
            "bulletins": 0, "forecasts": 0, "cities": 0,
            "telemetry_samples": 0, "last_bulletin": None, "last_telemetry": None,
        }
        try:
            stats = db.get_stats()
        except Exception:
            db_ok = False

        free_mib: float | None = None
        try:
            free_mib = round(shutil.disk_usage(db.db_path.parent).free / (1024 * 1024), 1)
        except OSError:
            pass

        disk_low = free_mib is not None and free_mib < cfg.min_free_disk_mib
        last_b_age = _age_seconds(stats["last_bulletin"], now) if stats["last_bulletin"] else None
        last_t_age = _age_seconds(stats["last_telemetry"], now) if stats["last_telemetry"] else None
        telemetry_stale = last_t_age is None or last_t_age > cfg.telemetry_stale_seconds
        status = "unhealthy" if not db_ok else ("degraded" if disk_low else "ok")

        return {
            "status": status,
            "service": "FM Weather Local Backend API (Izzet)",
            "version": "1.0.0",
            "server_time_utc": now.isoformat(),
            "uptime_seconds": round((now - started_at).total_seconds(), 1),
            "database_ok": db_ok,
            "database_path": str(db.db_path),
            "disk_free_mib": free_mib,
            "disk_low": disk_low,
            "auth_enabled": bool(cfg.api_token),
            "counts": {
                "bulletins": stats["bulletins"],
                "forecasts": stats["forecasts"],
                "cities": stats["cities"],
                "telemetry_samples": stats["telemetry_samples"],
            },
            "live_connections": {
                "telemetry_publishers": hub.telemetry_publishers,
                "dashboard_subscribers": len(hub.dashboard_clients),
            },
            "last_bulletin_received_utc": stats["last_bulletin"],
            "last_bulletin_age_seconds": last_b_age,
            "last_telemetry_received_utc": stats["last_telemetry"],
            "last_telemetry_age_seconds": last_t_age,
            "telemetry_stale": telemetry_stale,
            "uyari": PROTOTYPE_DISCLAIMER,
        }

    def _build_summary(history_limit: int = 60) -> dict[str, Any]:
        return {
            "server_time_utc": datetime.now(timezone.utc).isoformat(),
            "latest_bulletin": db.get_latest_bulletin(),
            "cities": db.get_latest_per_city(),
            "telemetry": db.get_latest_telemetry(),
            "snr_history": db.get_telemetry_history(limit=max(1, min(history_limit, 500)), ascending=True),
            "health": _build_health(),
            "uyari": PROTOTYPE_DISCLAIMER,
        }

    # ------------------------------------------------------------------
    # System & Dashboard endpoints
    # ------------------------------------------------------------------

    @app.get("/")
    def service_info() -> dict[str, Any]:
        return {
            "service": "FM Weather Local Backend API (Izzet)",
            "version": "1.0.0",
            "auth_enabled": bool(cfg.api_token),
            "uyari": PROTOTYPE_DISCLAIMER,
            "endpoints": {
                "ingest_weather_ahmet": "POST /api/telemetri (alias: POST /api/weather/bulletins)",
                "validate_weather": "POST /api/weather/validate",
                "ingest_telemetry_nurettin_ws": "WS /ws/telemetry",
                "ingest_telemetry_nurettin_http": "POST /api/telemetry/radio",
                "dashboard_live_ws": "WS /ws/dashboard",
                "dashboard_summary": "GET /api/dashboard/summary",
                "weather_latest": "GET /api/weather/latest",
                "weather_cities": "GET /api/weather/cities",
                "weather_city_detail": "GET /api/weather/cities/{sehir}",
                "weather_bulletins": "GET /api/weather/bulletins",
                "weather_bulletin_detail": "GET /api/weather/bulletins/{id_or_kesit_id}",
                "telemetry_latest": "GET /api/telemetry/latest",
                "telemetry_history": "GET /api/telemetry/history",
                "health": "GET /api/health",
                "docs": "GET /docs",
            },
        }

    @app.get("/api/health")
    def health() -> JSONResponse:
        data = _build_health()
        return JSONResponse(status_code=200 if data["database_ok"] else 503, content=data)

    @app.get("/api/dashboard/summary")
    def dashboard_summary(request: Request, history_limit: int = 60) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        return JSONResponse(content=_build_summary(history_limit))

    # ------------------------------------------------------------------
    # Weather ingest (Ahmet) & read (Kerem) endpoints
    # ------------------------------------------------------------------

    async def _ingest_weather(request: Request) -> JSONResponse:
        if not _is_write_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Yazma uç noktası için geçerli token gereklidir."], 401)

        raw = await request.body()
        if len(raw) > MAX_WEATHER_BYTES:
            return _error_response("İstek gövdesi çok büyük.", [f"Azami boyut: {MAX_WEATHER_BYTES} bayt."], 413)

        try:
            bulletin, notes = validate_weather_json(raw.decode("utf-8"))
        except Exception as exc:
            return _error_response("Şema doğrulama başarısız.", _format_errors(exc), 422)

        now_iso = datetime.now(timezone.utc).isoformat()
        if not bulletin.hava_durumu_anonsu_mu:
            return JSONResponse(
                status_code=200,
                content={
                    "accepted": True,
                    "schema_valid": True,
                    "stored": False,
                    "duplicate": False,
                    "updated": False,
                    "bulletin_id": None,
                    "kaynak_kesit_id": bulletin.kaynak_kesit_id,
                    "hava_durumu_anonsu_mu": False,
                    "inceleme_bayragi": bulletin.inceleme_bayragi,
                    "tahmin_sayisi": 0,
                    "received_at_utc": now_iso,
                    "validation_notes": notes,
                    "message": "Şema geçerli; hava durumu anonsu olmadığı için kalıcı bülten tablosuna yazılmadı.",
                },
            )

        saved = db.upsert_bulletin(bulletin, notes)
        if not saved["duplicate"]:
            await hub.broadcast("weather_bulletin", saved["bulletin"])

        status_code = 200 if (saved["duplicate"] or saved["updated"]) else 201
        msg = (
            "Aynı kesit daha önce kaydedilmiş (idempotent tekrar)."
            if saved["duplicate"]
            else ("Mevcut kesit güncellendi." if saved["updated"] else "Hava durumu bülteni başarıyla kaydedildi.")
        )
        return JSONResponse(
            status_code=status_code,
            content={
                "accepted": True,
                "schema_valid": True,
                "stored": True,
                "duplicate": saved["duplicate"],
                "updated": saved["updated"],
                "bulletin_id": saved["bulletin_id"],
                "kaynak_kesit_id": bulletin.kaynak_kesit_id,
                "hava_durumu_anonsu_mu": True,
                "inceleme_bayragi": bulletin.inceleme_bayragi,
                "tahmin_sayisi": len(bulletin.tahminler),
                "received_at_utc": saved["received_at_utc"],
                "validation_notes": notes,
                "message": msg,
            },
        )

    app.add_api_route("/api/telemetri", _ingest_weather, methods=["POST"], tags=["Weather Ingest"])
    app.add_api_route("/api/weather/bulletins", _ingest_weather, methods=["POST"], tags=["Weather Ingest"])

    @app.post("/api/weather/validate", tags=["Weather Ingest"])
    async def validate_weather_dry_run(request: Request) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        raw = await request.body()
        if len(raw) > MAX_WEATHER_BYTES:
            return _error_response("İstek gövdesi çok büyük.", [f"Azami boyut: {MAX_WEATHER_BYTES} bayt."], 413)
        try:
            bulletin, notes = validate_weather_json(raw.decode("utf-8"))
        except Exception as exc:
            return _error_response("Şema doğrulama başarısız.", _format_errors(exc), 422)
        return JSONResponse(content={"schema_valid": True, "validation_notes": notes, "normalized": bulletin.model_dump()})

    @app.get("/api/weather/latest", tags=["Weather Read"])
    def weather_latest(request: Request) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        latest = db.get_latest_bulletin()
        if latest is None:
            return JSONResponse(content={"available": False, "status": "unknown", "bulletin": None, "uyari": PROTOTYPE_DISCLAIMER})
        return JSONResponse(content={
            "available": True,
            "status": "stale" if latest["stale"] else "ok",
            "bulletin": latest,
            "uyari": PROTOTYPE_DISCLAIMER,
        })

    @app.get("/api/weather/cities", tags=["Weather Read"])
    def weather_cities(request: Request, inceleme_bayragi: bool | None = None) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        cities = db.get_latest_per_city(inceleme_bayragi)
        return JSONResponse(content={"count": len(cities), "cities": cities, "uyari": PROTOTYPE_DISCLAIMER})

    @app.get("/api/weather/cities/{sehir}", tags=["Weather Read"])
    def weather_city_detail(request: Request, sehir: str, limit: int = 25) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        detail = db.get_city_detail(sehir, limit)
        if detail is None:
            return _error_response("Şehir için kayıtlı tahmin bulunamadı.", [f"Aranan şehir: '{sehir}'"], 404, schema_valid=True)
        return JSONResponse(content=detail)

    @app.get("/api/weather/bulletins", tags=["Weather Read"])
    def weather_bulletins(
        request: Request,
        limit: int = 20,
        offset: int = 0,
        sehir: str | None = None,
        inceleme_bayragi: bool | None = None,
    ) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        return JSONResponse(content=db.list_bulletins(limit=limit, offset=offset, sehir=sehir, inceleme_bayragi=inceleme_bayragi))

    @app.get("/api/weather/bulletins/{id_or_kesit_id}", tags=["Weather Read"])
    def weather_bulletin_detail(request: Request, id_or_kesit_id: str) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        bulletin = db.get_bulletin(id_or_kesit_id)
        if bulletin is None:
            return _error_response("Bülten bulunamadı.", [f"İstenen kimlik: '{id_or_kesit_id}'"], 404, schema_valid=True)
        return JSONResponse(content=bulletin)

    # ------------------------------------------------------------------
    # Radio / GPS Telemetry ingest (Nurettin) & read (Kerem) endpoints
    # ------------------------------------------------------------------

    @app.websocket("/ws/telemetry")
    async def telemetry_ws(websocket: WebSocket) -> None:
        if not _is_write_authorized(cfg, websocket):
            await websocket.close(code=1008, reason="Unauthorized")
            return

        await websocket.accept()
        hub.telemetry_publishers += 1
        try:
            while True:
                raw = await websocket.receive_text()
                if len(raw.encode("utf-8")) > cfg.max_ws_message_bytes:
                    await websocket.close(code=1009, reason="Payload too large")
                    return
                try:
                    sample = validate_telemetry_json(raw)
                except Exception as exc:
                    errs = _format_errors(exc)
                    logger.warning("Geçersiz telemetri reddedildi: %s", "; ".join(errs))
                    await websocket.send_text(
                        json.dumps({"type": "validation_error", "errors": errs}, ensure_ascii=False)
                    )
                    continue

                saved = db.save_telemetry(sample)
                if not saved["duplicate"]:
                    await hub.broadcast("radio_telemetry", saved["record"])
        except WebSocketDisconnect:
            pass
        finally:
            hub.telemetry_publishers = max(0, hub.telemetry_publishers - 1)

    @app.post("/api/telemetry/radio", tags=["Radio Telemetry Ingest"])
    async def telemetry_http_ingest(request: Request) -> JSONResponse:
        if not _is_write_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Yazma uç noktası için geçerli token gereklidir."], 401)
        raw = await request.body()
        if len(raw) > cfg.max_ws_message_bytes:
            return _error_response("Telemetri gövdesi çok büyük.", [f"Azami boyut: {cfg.max_ws_message_bytes} bayt."], 413)
        try:
            sample = validate_telemetry_json(raw.decode("utf-8"))
        except Exception as exc:
            return _error_response("Telemetri şema doğrulama başarısız.", _format_errors(exc), 422)

        saved = db.save_telemetry(sample)
        if not saved["duplicate"]:
            await hub.broadcast("radio_telemetry", saved["record"])

        return JSONResponse(
            status_code=200 if saved["duplicate"] else 201,
            content={
                "accepted": True,
                "schema_valid": True,
                "stored": True,
                "duplicate": saved["duplicate"],
                "id": saved["id"],
                "sample_id": sample.sample_id,
                "received_at_utc": saved["received_at_utc"],
            },
        )

    @app.get("/api/telemetry/latest", tags=["Radio Telemetry Read"])
    def telemetry_latest(request: Request) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        return JSONResponse(content=db.get_latest_telemetry())

    @app.get("/api/telemetry/history", tags=["Radio Telemetry Read"])
    def telemetry_history(
        request: Request, limit: int = 120, minutes: int | None = None, order: str = "asc"
    ) -> JSONResponse:
        if not _is_read_authorized(cfg, request):
            return _error_response("Yetkisiz erişim.", ["Geçerli erişim anahtarı gerekli."], 401)
        items = db.get_telemetry_history(limit=limit, minutes=minutes, ascending=(order.lower() != "desc"))
        return JSONResponse(content={"count": len(items), "items": items})

    @app.websocket("/ws/dashboard")
    async def dashboard_ws(websocket: WebSocket) -> None:
        if not _is_read_authorized(cfg, websocket):
            await websocket.close(code=1008, reason="Unauthorized")
            return

        await websocket.accept()
        hub.dashboard_clients.add(websocket)
        try:
            await websocket.send_text(
                json.dumps(
                    {
                        "type": "snapshot",
                        "sent_at_utc": datetime.now(timezone.utc).isoformat(),
                        "data": _build_summary(history_limit=60),
                    },
                    ensure_ascii=False,
                )
            )
            while True:
                msg = await websocket.receive_text()
                if msg.strip().lower() == "ping":
                    await websocket.send_text(
                        json.dumps({"type": "pong", "sent_at_utc": datetime.now(timezone.utc).isoformat(), "data": {"ok": True}})
                    )
        except WebSocketDisconnect:
            pass
        finally:
            hub.dashboard_clients.discard(websocket)

    return app


load_dotenv()
app = create_app()


if __name__ == "__main__":
    import uvicorn

    _cfg = Settings.from_env()
    uvicorn.run("app.main:app", host=_cfg.host, port=_cfg.port)
