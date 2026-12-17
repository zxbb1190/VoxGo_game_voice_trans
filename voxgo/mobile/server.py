"""
Mobile HTTP/WebSocket server for mirroring translations to a phone browser.
"""

import asyncio
from collections import deque
import ipaddress
import json
import socket
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Set

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger

from voxgo.app_info import APP_NAME, SERVICE_NAME
from voxgo.mobile.pairing import MobilePairing


@dataclass
class WebSocketConfig:
    host: str = "0.0.0.0"
    port: int = 8765
    mobile_url: str = "http://localhost:8765/mobile"


def mobile_static_dir() -> Path:
    """Return the bundled mobile web assets directory."""
    if getattr(sys, "frozen", False):
        bundle_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        candidates = [
            bundle_dir / "voxgo" / "mobile" / "static",
            bundle_dir / "mobile" / "static",
            Path(sys.executable).parent / "voxgo" / "mobile" / "static",
            Path(sys.executable).parent / "mobile" / "static",
        ]
    else:
        candidates = [Path(__file__).resolve().parent / "static"]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[0]


class MobileWebSocketManager:
    """手机端 WebSocket 连接管理器"""

    def __init__(self, config: WebSocketConfig = None, on_view_connected=None):
        self.config = config or WebSocketConfig()
        self._on_view_connected = on_view_connected
        self.pairing = MobilePairing()
        self._handshakes = set()
        self._connections: Set[WebSocket] = set()
        self._outboxes = {}
        self._senders = {}
        self._app = FastAPI(title=f"{APP_NAME} Mobile", openapi_url=None)
        self._server = None
        self._startup_failed = threading.Event()
        self._static_dir = mobile_static_dir()
        self._app.mount(
            "/mobile/static",
            StaticFiles(directory=str(self._static_dir), check_dir=False),
            name="mobile-static",
        )
        self._setup_routes()

    def _setup_routes(self):
        """设置 FastAPI 路由"""

        @self._app.get("/")
        async def index():
            return {"status": "running", "service": SERVICE_NAME}

        @self._app.get("/mobile")
        async def mobile_page():
            """手机端页面"""
            index_file = self._static_dir / "index.html"
            if not index_file.exists():
                logger.error("手机端页面文件缺失: {}", index_file)
                raise HTTPException(status_code=500, detail="Mobile page asset is missing.")
            return FileResponse(str(index_file), headers={
                "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
            })

        @self._app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            await websocket.accept()
            if self.pairing.revoked.is_set():
                await websocket.close(code=4403)
                return
            self._handshakes.add(websocket)
            try:
                origin = websocket.headers.get("origin")
                expected = f"{'https' if websocket.url.scheme == 'wss' else 'http'}://{websocket.headers.get('host')}"
                if origin and origin != expected:
                    await websocket.close(code=4403)
                    return
                try:
                    request = await asyncio.wait_for(websocket.receive_json(), timeout=5)
                except (asyncio.TimeoutError, ValueError, TypeError, KeyError, RecursionError):
                    request = None
                session = self.pairing.authorize(request)
                if not session:
                    await websocket.close(code=4403)
                    return
                await websocket.send_json({
                    "type": "connected", "session": session, "timestamp": time.time(),
                })
                if self.pairing.revoked.is_set():
                    return
                self._handshakes.discard(websocket)
                self._connections.add(websocket)
                if self._on_view_connected is not None:
                    self._on_view_connected()

                while True:
                    data = await websocket.receive_text()
                    try:
                        msg = json.loads(data)
                        if msg.get("type") == "ping":
                            await websocket.send_json({"type": "pong"})
                    except Exception:
                        pass

            except (WebSocketDisconnect, RuntimeError, OSError, KeyError):
                pass
            finally:
                self._handshakes.discard(websocket)
                self._forget(websocket)

    def _forget(self, connection):
        self._connections.discard(connection)
        self._outboxes.pop(connection, None)
        sender = self._senders.pop(connection, None)
        if sender and sender is not asyncio.current_task():
            sender.cancel()

    async def _drain(self, connection, outbox):
        try:
            while outbox and connection in self._connections:
                message, current = outbox.popleft()

                async def send():
                    if (not self.pairing.revoked.is_set() and connection in self._connections
                            and (current is None or current())):
                        await connection.send_json(message)

                await asyncio.wait_for(send(), timeout=2)
        except Exception:
            self._forget(connection)
            try:
                await asyncio.wait_for(connection.close(), timeout=1)
            except Exception:
                pass
        finally:
            if self._senders.get(connection) is asyncio.current_task():
                self._senders.pop(connection, None)

    async def broadcast_translation(self, original: str, translated: str, *, current=None, sequence=None):
        if self.pairing.revoked.is_set() or not self._connections or (current is not None and not current()):
            return
        message = {
            "type": "translation", "original": original, "translated": translated,
            "timestamp": time.time(), "sequence": sequence,
        }
        started = []
        # A slow phone has its own bounded queue and cannot hold up another phone.
        for connection in tuple(self._connections):
            outbox = self._outboxes.setdefault(connection, deque(maxlen=3))
            outbox.append((message, current))
            if connection not in self._senders:
                sender = asyncio.create_task(self._drain(connection, outbox))
                self._senders[connection] = sender
                started.append(sender)
        if started:
            await asyncio.gather(*started, return_exceptions=True)

    async def get_connection_count(self) -> int:
        """获取当前连接数"""
        return len(self._connections)

    async def start_server(self):
        """启动 WebSocket 服务器"""
        import uvicorn

        config = uvicorn.Config(
            self._app,
            host=self.config.host,
            port=self.config.port,
            log_level="info",
            log_config=None,
            access_log=False,
            ws_max_size=2048,
            ws_max_queue=4,
        )
        self._server = uvicorn.Server(config)
        try:
            await self._server.serve()
        except SystemExit as exc:
            self._startup_failed.set()
            raise RuntimeError(f"手机端服务启动失败，端口 {self.config.port} 可能被占用") from exc
        except BaseException:
            self._startup_failed.set()
            raise

    async def stop_server(self):
        """停止服务器"""
        self.pairing.revoke()
        clients = self._connections | self._handshakes
        for connection in clients:
            self._forget(connection)
        self._handshakes.clear()

        async def close(connection):
            try:
                await asyncio.wait_for(connection.close(code=4403), timeout=1)
            except Exception:
                pass

        # Let the browsers receive the revocation before uvicorn can initiate
        # its own generic restart close and trigger a reconnect.
        try:
            await asyncio.gather(*(close(connection) for connection in clients))
        finally:
            if self._server:
                self._server.should_exit = True

    def get_mobile_url(self) -> str:
        """获取手机端访问 URL"""
        # An invitation must never be embedded in a third-party configured URL.
        host = self.config.host
        if host in ("0.0.0.0", "::", ""):
            host = self._get_lan_ip()
        if ":" in host:
            host = f"[{host}]"
        return f"http://{host}:{self.config.port}/mobile"

    def is_running(self) -> bool:
        """Return whether the HTTP/WebSocket server is currently accepting connections."""
        return bool(self._server and self._server.started
                    and not self._server.should_exit and self._can_connect())

    def wait_until_ready(self, timeout_seconds: float = 5.0) -> bool:
        """Wait briefly for uvicorn to bind the listening socket."""
        deadline = time.monotonic() + max(0.1, timeout_seconds)
        while time.monotonic() < deadline:
            if self.is_running():
                return True
            if self._startup_failed.wait(0.05):
                return False
        return False

    def _can_connect(self) -> bool:
        host = self.config.host
        if host in ("", "0.0.0.0", "::"):
            host = "127.0.0.1"
        try:
            with socket.create_connection((host, int(self.config.port)), timeout=0.3):
                return True
        except OSError:
            return False

    def _get_lan_ip(self) -> str:
        candidates = self._lan_ip_candidates()
        for candidate in candidates:
            if self._is_usable_ip(candidate):
                return candidate
        return "127.0.0.1"

    def _lan_ip_candidates(self):
        """Return likely LAN addresses, with the active default-route address first."""
        candidates = []
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))
                candidates.append(sock.getsockname()[0])
        except Exception:
            pass

        try:
            hostname = socket.gethostname()
            for item in socket.getaddrinfo(hostname, None, socket.AF_INET):
                candidates.append(item[4][0])
        except Exception:
            pass

        unique_candidates = []
        for candidate in candidates:
            if candidate not in unique_candidates:
                unique_candidates.append(candidate)
        return unique_candidates

    def _is_usable_ip(self, value: str) -> bool:
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            return False
        return not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)


async def start_mobile_server(host: str = "0.0.0.0", port: int = 8765):
    """快速启动手机端服务器"""
    manager = MobileWebSocketManager(WebSocketConfig(host=host, port=port))
    logger.info(f"手机端服务器启动: {manager.get_mobile_url()}")
    await manager.start_server()
