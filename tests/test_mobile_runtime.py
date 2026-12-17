"""Real loopback HTTP/WebSocket acceptance, plus deterministic broadcast races."""
import asyncio
import socket
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import aiohttp

from voxgo.mobile.runtime import MobileRuntime
from voxgo.mobile.server import MobileWebSocketManager, WebSocketConfig


def local_config(port):
    return WebSocketConfig(host='127.0.0.1', port=port,
                           mobile_url=f'http://127.0.0.1:{port}/mobile')


class MobileRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.notify, self.crash = Mock(), Mock()
        self.view_connected = Mock()
        self.runtime = MobileRuntime(self.notify, self.crash, lambda: False, self.view_connected)
        self.addCleanup(self.runtime.stop)

    async def test_http_websocket_broadcast_reconnect_and_clean_stop(self):
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        config = local_config(port)
        await asyncio.to_thread(self.runtime.start, config)
        self.assertTrue(self.runtime.server.is_running())
        self.assertEqual(self.runtime.get_mobile_url(), config.mobile_url)
        self.notify.assert_not_called()
        url = self.runtime.status().pairing_url
        self.assertTrue(url.startswith(config.mobile_url + "#"))
        invite = url.split("#")[1]
        self.assertNotIn(invite, repr(self.runtime.status()))
        async with aiohttp.ClientSession() as client:
            async with client.get(config.mobile_url) as response:
                self.assertEqual(response.status, 200)
                self.assertIn('/mobile/static/app.js', await response.text())
            async with client.get(f'http://127.0.0.1:{port}/mobile/static/app.js') as response:
                self.assertEqual(response.status, 200)
                self.assertIn('translation', await response.text())
            self.view_connected.assert_not_called()
            async with client.ws_connect(f'http://127.0.0.1:{port}/ws') as first:
                await first.send_json({"type": "pair", "token": invite})
                auth = await first.receive_json(timeout=2)
                self.assertEqual(auth["type"], "connected")
                self.assertFalse(self.runtime.status().pairing_url)
                self.assertNotEqual(auth["session"], invite)
                await first.send_str('invalid json')
                await first.send_json({'type': 'ping'})
                self.assertEqual(await first.receive_json(timeout=2), {'type': 'pong'})
                async with client.ws_connect(f'http://127.0.0.1:{port}/ws') as second:
                    self.runtime.request("invite", config)
                    token = self.runtime.status().pairing_url.split("#")[1]
                    await second.send_json({"type": "pair", "token": token})
                    await second.receive_json(timeout=2)
                    self.assertEqual(self.runtime.status().authorized, 2)
                    self.runtime.broadcast_translation('fixture speech', 'fixture translation', sequence=42)
                    for connection in (first, second):
                        message = await connection.receive_json(timeout=2)
                        self.assertEqual(message['type'], 'translation')
                        self.assertEqual(message['sequence'], 42)
                        self.assertEqual(message['original'], 'fixture speech')
                        self.assertEqual(message['translated'], 'fixture translation')
            async with client.ws_connect(f'http://127.0.0.1:{port}/ws') as reopened:
                await reopened.send_json({"type": "resume", "token": auth["session"]})
                await reopened.receive_json(timeout=2)
                self.runtime.broadcast_translation('after reconnect', 'still works')
                self.assertEqual((await reopened.receive_json(timeout=2))['original'], 'after reconnect')
                # A live browser reads concurrently and acknowledges the close
                # handshake. Keep the client reader active while stopping.
                closing = asyncio.create_task(reopened.receive(timeout=3))
                self.assertTrue(await asyncio.to_thread(self.runtime.stop))
                message = await closing
                self.assertIn(message.type, (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED))
        self.assertFalse(self.runtime.thread.is_alive())
        self.assertTrue(self.runtime.loop.is_closed())
        self.assertFalse(self.runtime.server.is_running())
        self.assertTrue(self.runtime.stop())
        self.crash.assert_not_called()
        self.assertEqual(self.view_connected.call_count, 3)

    async def test_expired_reused_foreign_and_revoked_credentials_are_rejected(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        config = local_config(port)
        url = f"http://127.0.0.1:{port}/ws"

        async def change(action):
            self.runtime.request(action, config)
            async with aiohttp.helpers.ceil_timeout(5):
                while self.runtime.status().busy:
                    await asyncio.sleep(0.01)

        self.assertIsNone(self.runtime.server)
        self.assertFalse(self.runtime.status().enabled)
        await change("enable")
        async with aiohttp.ClientSession() as client:
            async def reject(payload, origin=None):
                async with client.ws_connect(url, origin=origin) as ws:
                    await ws.send_json(payload)
                    self.assertEqual((await ws.receive(timeout=2)).data, 4403)

            pairing = self.runtime.server.pairing
            old = self.runtime.status().pairing_url.split("#")[1]
            pairing._expires = time.monotonic() - 1
            await reject({"type": "pair", "token": old})
            await change("invite")
            token = self.runtime.status().pairing_url.split("#")[1]
            request = {"type": "pair", "token": token}
            await reject(request, "http://unrelated.invalid")
            for payload in ({}, [], {"type": "ping"}, {"type": "pair", "token": "错"},
                            {"type": "resume", "token": token}):
                await reject(payload)
            self.view_connected.assert_not_called()
            async with client.ws_connect(url, origin=f"http://127.0.0.1:{port}") as ws:
                await ws.send_json(request)
                credential = (await ws.receive_json(timeout=2))["session"]
                await reject(request)
                pending = asyncio.create_task(ws.receive(timeout=3))
                await change("disable")
                self.assertEqual((await pending).data, 4403)
            self.assertFalse(self.runtime.status().enabled)
            self.assertFalse(self.runtime.thread.is_alive())
            await change("enable")
            await reject({"type": "resume", "token": credential})
            await reject(request)
            self.assertEqual(self.view_connected.call_count, 1)

    async def test_occupied_port_is_not_mistaken_for_our_ready_server(self):
        with socket.socket() as occupied:
            occupied.bind(('127.0.0.1', 0))
            occupied.listen()
            await asyncio.to_thread(self.runtime.start, local_config(occupied.getsockname()[1]))
            self.assertFalse(self.runtime.server.is_running())
            self.assertIsInstance(self.runtime.start_error, RuntimeError)
            self.notify.assert_called_once()
            self.crash.assert_called_once()
        self.assertTrue(await asyncio.to_thread(self.runtime.stop))

    async def test_unavailable_loop_and_failed_future_do_not_escape_to_caller(self):
        self.assertEqual(self.runtime.get_mobile_url(), '')
        self.runtime.broadcast_translation('a', 'b')
        self.runtime.server = Mock()
        self.runtime.loop = SimpleNamespace(is_running=lambda: False)
        self.runtime.broadcast_translation('a', 'b')
        self.runtime.server.broadcast_translation.assert_not_called()
        self.runtime._handle_broadcast_done(Mock(result=Mock(side_effect=RuntimeError('disconnected'))))
        self.assertTrue(self.runtime.stop())

    async def test_session_changes_before_broadcast_loop_delivery(self):
        sent = AsyncMock()
        self.runtime.loop = asyncio.get_running_loop()
        self.runtime.server = SimpleNamespace(broadcast_translation=sent)
        current = True
        try:
            self.runtime.broadcast_translation("old", "past", current=lambda: current)
            current = False
            self.runtime.broadcast_translation("new", "fresh", current=lambda: True)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
            sent.assert_awaited_once()
            self.assertEqual(sent.await_args.args, ("new", "fresh"))
            self.assertTrue(sent.await_args.kwargs["current"]())
        finally:
            self.runtime.loop = self.runtime.server = None


class MobileBroadcastTests(unittest.IsolatedAsyncioTestCase):
    async def test_membership_changes_during_send_and_failed_clients_are_removed(self):
        manager = MobileWebSocketManager()
        late = Mock(send_json=AsyncMock())
        healthy = Mock(send_json=AsyncMock())
        failing = Mock(send_json=AsyncMock(side_effect=RuntimeError('closed')))
        changing = Mock()

        async def disconnect_and_connect(message):
            manager._connections.discard(changing)
            manager._connections.add(late)
            await asyncio.sleep(0)

        changing.send_json = AsyncMock(side_effect=disconnect_and_connect)
        manager._connections.update((healthy, failing, changing))
        await manager.broadcast_translation('original', 'translated')
        healthy.send_json.assert_awaited_once()
        self.assertNotIn(failing, manager._connections)
        self.assertNotIn(changing, manager._connections)
        late.send_json.assert_not_awaited()
        self.assertEqual(manager._connections, {healthy, late})

    async def test_slow_phone_is_independent_and_rechecks_session_after_waiting(self):
        manager = MobileWebSocketManager()
        entered, resume = asyncio.Event(), asyncio.Event()
        active = True

        async def slow_send(message):
            entered.set()
            await resume.wait()

        slow = Mock(send_json=AsyncMock(side_effect=slow_send))
        fast = Mock(send_json=AsyncMock())
        manager._connections.update((slow, fast))
        first = asyncio.create_task(manager.broadcast_translation("one", "first", current=lambda: active))
        await asyncio.wait_for(entered.wait(), 1)
        for i in range(8):
            await manager.broadcast_translation(str(i), "queued", current=lambda: active)
        self.assertGreater(fast.send_json.await_count, 0)
        self.assertEqual(len(manager._outboxes[slow]), 3)
        active = False
        resume.set()
        await asyncio.wait_for(first, 1)
        slow.send_json.assert_awaited_once()
        self.assertFalse(manager._senders)

    async def test_no_clients_and_shutdown_with_a_failed_close(self):
        manager = MobileWebSocketManager()
        await manager.broadcast_translation('a', 'b')
        shutdown_when_closing = []

        async def on_close(code):
            shutdown_when_closing.append((code, manager._server.should_exit))

        healthy = Mock(close=AsyncMock(side_effect=on_close))
        failed = Mock(close=AsyncMock(side_effect=RuntimeError('already closed')))
        manager._connections.update((healthy, failed))
        manager._server = SimpleNamespace(should_exit=False)
        await manager.stop_server()
        self.assertEqual(manager._connections, set())
        self.assertTrue(manager._server.should_exit)
        healthy.close.assert_awaited_once()
        self.assertEqual(shutdown_when_closing, [(4403, False)])
