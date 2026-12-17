"""Partial translations are local, ephemeral and bound to one live request."""
import json
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from voxgo.app import VoxGoApp
from voxgo.audio.phrase_boundary import phrase_boundary
from voxgo.config.loader import default_app_config, load_user_settings, save_user_settings
from voxgo.runtime.events import TranslationPreview, TranslationReady
from voxgo.runtime.work_items import LatencyTrace
from voxgo.runtime.scheduler import TranslationTicket, begin_translation_request, translation_preview_callback
from voxgo.translation.base import TranslationConfig, TranslationRequest
from voxgo.translation.incremental import preview_text, read_stream
from voxgo.translation.openai_compatible import OpenAICompatibleProvider
from voxgo.translation.runtime import TranslationRuntime


def chunk(text="", finish=None, **extra):
    return {"choices": [{"delta": {"content": text, **extra}, "finish_reason": finish}]}


async def lines(*events):
    yield b": keepalive\n"
    for event in events:
        yield b"data: " + json.dumps(event, ensure_ascii=False).encode() + b"\r\n"
        yield b"\r\n"
    yield b"data: [DONE]\n"


class IncrementalTests(unittest.TestCase):
    def test_boundary_requires_quiet_on_both_blocks_or_a_full_quiet_tail_then_a_clear_onset(self):
        for rate in (16000, 44100, 48000):
            hop = rate // 100
            voice = np.full(6 * hop, 3200, dtype="<i2")
            quiet = np.zeros_like(voice)
            previous = [(voice.tobytes() + quiet.tobytes())]
            onset = np.concatenate([quiet, voice]).astype(np.float32)
            self.assertTrue(phrase_boundary(previous, onset, rate, -43))
            for incoming in (onset[hop:], onset / 10, onset * 0, onset[:10], np.tile(onset, 5)):
                self.assertFalse(phrase_boundary(previous, incoming, rate, -43))
            self.assertFalse(phrase_boundary([voice.tobytes()], onset, rate, -43))
            self.assertFalse(phrase_boundary(previous, onset, rate, -15))

    def test_preview_withholds_incomplete_words_numbers_and_tags(self):
        self.assertEqual(preview_text("Head north bef", "en"), "Head north")
        for raw in ("1234", "去北门等15", "向北", "出发<unk>", "请将以下内容", "\ufffd我在这里"):
            self.assertEqual(preview_text(raw, "zh"), "")

    def test_preview_flag_is_persistent(self):
        with tempfile.TemporaryDirectory() as directory:
            config = default_app_config()
            self.assertTrue(config.translation.incremental_subtitles)
            config.translation.incremental_subtitles = False
            save_user_settings(config, Path(directory))
            restored = default_app_config()
            load_user_settings(restored, Path(directory))
            self.assertFalse(restored.translation.incremental_subtitles)

    def test_cancelled_or_failed_preview_does_not_wait_for_a_final_paint(self):
        app = Mock()
        app._first_success = None
        app._mobile.server = None
        app._stats = {"errors": 0}
        app._latency_traces = {"a": LatencyTrace("a", 1, 1, voice_end_monotonic=1)}
        VoxGoApp._on_overlay_updated(app, "a")
        self.assertFalse(app._latency_traces)
        app._latency_traces["b"] = LatencyTrace("b", 1, 1, voice_end_monotonic=1, translation_finished_at=2)
        app._overlay.update_translation.side_effect = lambda idx, *a, **k: VoxGoApp._on_overlay_updated(app, idx)
        VoxGoApp._handle_translation_ready(app, TranslationReady("Wait", "[翻译失败] test", "en", "zh", "b"))
        self.assertFalse(app._latency_traces)
        app._visible_latency.await_paint.assert_not_called()
        app._broadcast_to_mobile.assert_not_called()

    def test_only_live_trace_and_current_session_can_reach_overlay(self):
        app = Mock()
        app._latency_traces = {"a": object()}
        app._session.accepts.side_effect = lambda revision: revision == 7
        for name, revision in (("a", 6), ("gone", 7), ("a", 7)):
            VoxGoApp._handle_translation_preview(app, TranslationPreview(name, "我在北门", revision))
        app._overlay.preview_translation.assert_called_once_with("a", "我在北门")
        self.assertFalse(app._mobile.mock_calls)
        self.assertIn("a", app._latency_traces)


class IncrementalRequestTests(unittest.IsolatedAsyncioTestCase):
    async def test_reasoning_and_usage_are_never_painted_and_throttled_deltas_are_kept(self):
        result = []
        clock = SimpleNamespace(monotonic=Mock(side_effect=[0, .1, .11, .21, .22]))
        stream = lines(chunk(reasoning_content="hidden"), chunk("我在北门"), chunk("外"),
                       chunk("等你"), chunk("。", "stop"), {"choices": [], "usage": {"total_tokens": 35}})
        with patch("voxgo.translation.incremental.time", clock):
            response = await read_stream(stream, "zh", result.append)
        self.assertEqual(result, ["我在北门", "我在北门外等你"])
        self.assertEqual(response["choices"][0]["message"]["content"], "我在北门外等你。")
        self.assertEqual(response["usage"]["total_tokens"], 35)

    async def test_clock_counts_first_content_even_if_it_is_not_ready_for_preview(self):
        trace = LatencyTrace("x", 0, 0, translation_queued_monotonic=10)
        ticket = TranslationTicket(time.monotonic() + 2, lambda: True, trace=trace)
        updates = Mock()
        async with ticket.run():
            with patch("voxgo.runtime.scheduler.time", SimpleNamespace(monotonic=lambda: 10.25)), \
                    patch("voxgo.translation.incremental.time", SimpleNamespace(monotonic=Mock(
                        side_effect=[10.4, 10.5, 10.75, 10.8, 10.9]))):
                begin_translation_request()
                await read_stream(lines(chunk(reasoning_content="hidden"), chunk(" "), chunk("走"),
                                        chunk("吧"), chunk("", "stop")), "zh", updates)
        updates.assert_not_called()
        self.assertEqual(ticket.progress_at, 10.8)
        self.assertEqual(trace.summary_ms()["translation_queue_ms"], 250)
        self.assertEqual(trace.summary_ms()["first_content_ms"], 500)

    async def test_invalid_or_cut_stream_is_not_a_completed_translation(self):
        for ending in ({"error": "secret"}, {"choices": [None]}, chunk(), chunk("", "content_filter")):
            with self.assertRaisesRegex(ValueError, "^(Invalid|Incomplete) subtitle"):
                await read_stream(lines(chunk("正在测试"), ending), "zh", Mock())

    async def test_preview_is_request_local_and_expires_on_pause_overload_or_deadline(self):
        bus = Mock()
        runtime = TranslationRuntime(bus, {}, {}, lambda: object())
        for mode in ("balanced", "fast"):
            job = runtime._job("a", "Look up", "en", SimpleNamespace(latency_mode=mode),
                               .99, "en", "zh", 1)
            async with job.ticket.run():
                send = translation_preview_callback()
                if mode == "balanced":
                    self.assertIsNone(send)
                    continue
                send("正在测试")
                with patch.object(job.ticket, "deadline", 0):
                    send("too late")
                with patch.object(job.ticket, "superseded", True):
                    send("superseded")
                runtime.clear_context()
                send("cancelled")
            send("outside")
        bus.publish.assert_called_once_with(TranslationPreview("a", "正在测试", 1))
        self.assertIsNone(translation_preview_callback())

    async def translate(self, *, finish="stop", content_type="text/event-stream", live=True, **config):
        response = MagicMock(status=200, content_type=content_type)
        response.__aenter__.return_value = response
        response.content = lines(chunk("在北门外"), chunk("集合。", finish))
        response.json = AsyncMock(return_value={"choices": [
            {"message": {"content": "在北门外集合。"}, "finish_reason": "stop"}]})
        client = Mock()
        client.post.return_value = response
        provider = OpenAICompatibleProvider(TranslationConfig(context_messages=1, proxy_mode="direct", **config))
        previews = []
        ticket = TranslationTicket(time.monotonic() + 3, lambda: True, preview=previews.append if live else None)
        async with ticket.run():
            result = await provider.translate(TranslationRequest("Meet outside the north gate.", "en", "zh"), client)
        client.post.assert_called_once()
        stream = client.post.call_args.kwargs["json"]["stream"]
        return result, stream, previews, provider.history.messages(("en", "zh"))

    async def test_one_post_one_complete_context_turn(self):
        for model in (TranslationConfig.model, "Qwen/Qwen3-30B-A3B-Instruct-2507"):
            result, stream, previews, history = await self.translate(model=model)
            self.assertTrue(stream)
            self.assertEqual(previews, ["在北门外"])
            self.assertEqual(result.translated, "在北门外集合。")
            self.assertEqual(len(history), 2)
            self.assertEqual(history[1]["content"], result.translated)

    async def test_no_partial_history_on_length_or_disconnect(self):
        for ending in ("length", None):
            result, _, previews, history = await self.translate(finish=ending)
            self.assertTrue(previews)
            self.assertTrue(result.failure_reason)
            self.assertNotIn("在北门外", result.translated)
            self.assertEqual(history, [])

    async def test_plain_json_compatibility_and_stream_scope(self):
        for config in ({}, {"incremental_subtitles": False}, {"model": "other"}, {"live": False},
                       {"subtitle_prompt": "v3"}, {"endpoint": "http://localhost:3333/v1"}):
            result, stream, previews, _ = await self.translate(content_type="application/json", **config)
            self.assertEqual(stream, not config)
            self.assertFalse(previews)
            self.assertEqual(result.translated, "在北门外集合。")
