import asyncio
import threading

from loguru import logger

from voxgo.mobile.server import MobileWebSocketManager
from voxgo.mobile.pairing import MobileStatus


class MobileRuntime:
    def __init__(self, notify_user, write_crash_report, is_stopping, on_view_connected=None):
        self._notify_user = notify_user
        self._write_crash_report = write_crash_report
        self._is_stopping = is_stopping
        self._on_view_connected = on_view_connected
        self.server = None
        self.loop = None
        self.thread = None
        self.start_error = None

        self._control = None
        self._control_lock = threading.Lock()
        self._base_url = ""

    def status(self):
        with self._control_lock:
            if self._control:
                return MobileStatus(busy=True)
            if not self.thread or not self.thread.is_alive() or not self._base_url:
                return MobileStatus()
            return self.server.pairing.status(self._base_url)

    def request(self, action, websocket_config):
        """Qt only queues a change. Never bind, resolve an address or join on Qt."""
        with self._control_lock:
            if self._control or self._is_stopping():
                return
            if action == "invite":
                if self.server and self._base_url:
                    self.server.pairing.invite()
                return
            if action not in ("enable", "disable"):
                return
            if self.server and action == "disable":
                self.server.pairing.revoke()
            self._control = threading.Thread(
                target=self._change, args=(action, websocket_config),
                name="mobile-control", daemon=True,
            )
            self._control.start()

    def _change(self, action, config):
        try:
            if action == "enable":
                self.start(config)
                if not self._base_url or self._is_stopping():
                    self._stop_server()
            elif not self._stop_server():
                raise RuntimeError("Mobile server is still stopping")
        except Exception as exc:
            logger.warning("Mobile service change failed: {}", type(exc).__name__)
            self._notify_user("手机端未启动", str(exc), "错误")
        finally:
            with self._control_lock:
                self._control = None

    def start(self, websocket_config):
        if self.thread and self.thread.is_alive():
            raise RuntimeError("Mobile server is already running")
        self._base_url = ""
        self.server = MobileWebSocketManager(websocket_config, self._on_view_connected)
        self.start_error = None

        def _run():
            loop = asyncio.new_event_loop()
            self.loop = loop
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self.server.start_server())
            except BaseException as exc:
                self.start_error = exc
                if not self._is_stopping():
                    self._write_crash_report("手机端服务启动失败", exc)
                    logger.exception("手机端服务启动失败: {}", exc)
            finally:
                try:
                    loop.close()
                except Exception:
                    pass

        self.thread = threading.Thread(target=_run, name="mobile-server", daemon=True)
        self.thread.start()
        if self.server.wait_until_ready(5):
            self._base_url = self.server.get_mobile_url()
            self.server.pairing.invite()
            logger.info("手机字幕服务已开启")
            return

        if self.start_error:
            message = str(self.start_error)
        elif self.thread.is_alive():
            message = f"手机端服务启动超时，请检查 {websocket_config.port} 端口或防火墙"
        else:
            message = "手机端服务启动失败，未能监听端口"
        logger.warning(message)
        self._notify_user("手机端未启动", message, "错误")

    def get_mobile_url(self) -> str:
        return self._base_url

    def broadcast_translation(self, original: str, translated: str, *, current=None, sequence=None):
        server, loop = self.server, self.loop
        if not server or (isinstance(server, MobileWebSocketManager) and server.pairing.revoked.is_set()):
            return
        if loop and loop.is_running():

            def allowed():
                return (server is self.server and not self._is_stopping()
                        and (current is None or current()))

            async def deliver():
                if allowed():
                    await server.broadcast_translation(original, translated, current=allowed, sequence=sequence)

            coro = deliver()
            try:
                future = asyncio.run_coroutine_threadsafe(coro, loop)
            except RuntimeError:
                coro.close()
                return
            future.add_done_callback(self._handle_broadcast_done)
            return
        logger.debug("手机端事件循环未运行，跳过本次手机端推送")

    def _handle_broadcast_done(self, future):
        try:
            future.result()
        except Exception as exc:
            logger.warning("手机端推送失败: {}", exc)

    def stop(self):
        with self._control_lock:
            control = self._control
            if self.server and isinstance(self.server, MobileWebSocketManager):
                self.server.pairing.revoke()
        if control:
            control.join(timeout=6)
            if control.is_alive():
                return False
        return self._stop_server()

    def _stop_server(self):
        self._base_url = ""
        if self.server and self.loop and self.loop.is_running():
            future = asyncio.run_coroutine_threadsafe(self.server.stop_server(), self.loop)
            future.result(timeout=3)
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=3)
            if self.thread.is_alive():
                return False
        return True
