"""Server FastAPI locale: pannello di controllo + WebSocket verso pannello ed estensione.

Endpoint:
  GET  /            pannello di controllo (panel/index.html)
  WS   /ws/ui       pannello  <-> server
  WS   /ws/bridge   estensione browser (service worker) <-> server

Sicurezza: il server ascolta solo su 127.0.0.1 e controlla gli header Host e
Origin, così nessun sito web aperto nel browser può collegarsi ai WebSocket
locali (per leggere le tue conversazioni o iniettare prompt) né sfruttare il
DNS rebinding.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from .config import PANEL_DIR, SettingsStore
from .orchestrator import Orchestrator

log = logging.getLogger("parla.server")


class Hub:
    """Tiene traccia delle connessioni e instrada i messaggi."""

    def __init__(self):
        self.ui: set[WebSocket] = set()
        self.bridge: WebSocket | None = None
        self.tabs: set[int] = set()
        self.orch: Orchestrator | None = None

    async def broadcast_ui(self, msg: dict) -> None:
        for ws in list(self.ui):
            try:
                await ws.send_json(msg)
            except Exception:
                self.ui.discard(ws)

    def lumo_ready(self) -> bool:
        # basta l'estensione: se nessuna scheda di Lumo è aperta, la apre lei
        return self.bridge is not None

    def lumo_status(self) -> dict:
        return {"bridge": self.bridge is not None, "tabs": len(self.tabs)}

    async def send_bridge(self, msg: dict) -> bool:
        if self.bridge is None:
            return False
        try:
            await self.bridge.send_json(msg)
            return True
        except Exception:
            return False

    def send_bridge_nowait(self, msg: dict) -> None:
        asyncio.ensure_future(self.send_bridge(msg))


def create_app(settings: SettingsStore, auto_exit: bool = False) -> FastAPI:
    hub = Hub()
    orch = Orchestrator(settings, hub)
    hub.orch = orch
    port = settings.data.port
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_ui_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    async def idle_watchdog(limit_s: int = 120):
        """Server avviato da Chrome: si spegne se per `limit_s` secondi nessuna
        estensione è collegata (Chrome chiuso o estensione disattivata)."""
        import os
        limit_s = int(os.environ.get("PARLA_IDLE_EXIT", limit_s))
        idle = 0
        while True:
            step = min(10, max(1, limit_s // 3))
            await asyncio.sleep(step)
            idle = 0 if hub.bridge is not None else idle + step
            if idle >= limit_s:
                log.info("Nessuna estensione collegata da %d s: arresto", idle)
                await orch.shutdown()
                os._exit(0)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        loop = asyncio.get_running_loop()
        loop.create_task(orch.start())
        if auto_exit:
            loop.create_task(idle_watchdog())
        yield
        await orch.shutdown()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def host_guard(request: Request, call_next):
        if request.headers.get("host") not in allowed_hosts:
            return PlainTextResponse("Host non consentito", status_code=403)
        return await call_next(request)

    @app.get("/")
    async def index():
        return RedirectResponse("/panel/index.html")

    app.mount("/panel", StaticFiles(directory=PANEL_DIR), name="panel")

    # ------------------------------------------------------------ pannello
    @app.websocket("/ws/ui")
    async def ws_ui(ws: WebSocket):
        origin = ws.headers.get("origin") or ""
        from_extension = origin.startswith(("chrome-extension://", "moz-extension://"))
        if (origin not in allowed_ui_origins and not from_extension) or ws.headers.get("host") not in allowed_hosts:
            await ws.close(code=1008)
            return
        await ws.accept()
        hub.ui.add(ws)
        try:
            await ws.send_json(orch.snapshot())
            while True:
                msg = await ws.receive_json()
                await orch.handle_ui_command(msg)
        except WebSocketDisconnect:
            pass
        except Exception:
            log.exception("Errore WebSocket pannello")
        finally:
            hub.ui.discard(ws)

    # ------------------------------------------------------------ estensione
    @app.websocket("/ws/bridge")
    async def ws_bridge(ws: WebSocket):
        origin = ws.headers.get("origin") or ""
        # Chrome/Edge/Brave: chrome-extension://<id>; Firefox: moz-extension://<uuid>
        if not origin.startswith(("chrome-extension://", "moz-extension://")):
            await ws.close(code=1008)
            return
        await ws.accept()
        if hub.bridge is not None:  # una sola estensione alla volta: vince l'ultima
            try:
                await hub.bridge.close()
            except Exception:
                pass
        hub.bridge = ws
        hub.tabs.clear()
        log.info("Estensione collegata (%s)", origin)
        await hub.broadcast_ui({"type": "lumo", "status": hub.lumo_status()})
        try:
            while True:
                msg = await ws.receive_json()
                t = msg.get("type")
                if t == "ping":
                    await ws.send_json({"type": "pong"})
                elif t == "ui_cmd" and msg.get("cmd") in ("set_listening", "stop_speaking"):
                    await orch.handle_ui_command(msg)   # pulsante nella pagina di Lumo
                elif t == "tabs":
                    hub.tabs = set(msg.get("tabs", []))
                    await hub.broadcast_ui({"type": "lumo", "status": hub.lumo_status()})
                    if hub.tabs:
                        orch.on_tab_ready()
                        await orch.push_bridge_state()
                else:
                    await orch.on_bridge_message(msg)
        except WebSocketDisconnect:
            pass
        except Exception:
            log.exception("Errore WebSocket estensione")
        finally:
            if hub.bridge is ws:
                hub.bridge = None
                hub.tabs.clear()
                log.info("Estensione scollegata")
                await hub.broadcast_ui({"type": "lumo", "status": hub.lumo_status()})

    return app
