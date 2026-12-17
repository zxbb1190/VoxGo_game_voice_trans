"""Real-time request policy. All responses in this file are local fixtures."""
import asyncio
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.evaluate_realtime_models import MODELS, fixtures, request as benchmark_request
from tests.test_proxy_translation import Response
from voxgo.runtime.scheduler import TranslationTicket
from voxgo.translation import TranslationConfig, TranslationRequest
from voxgo.translation import openai_compatible as provider
from voxgo.translation.chat_options import rejected_option
from voxgo.translation.prompt import build_chat_payload

QWEN = "Qwen/Qwen3.5-4B"
DEEPSEEK = "https://api.deepseek.com/v1"
REQUEST = TranslationRequest("Please wait for the next train.", "en", "zh")


def success(text="请等下一班车。", finish="stop", **extra):
    return Response(200, {"choices": [{"message": {"content": text, **extra}, "finish_reason": finish}]})


def refused(param, status=400):
    return Response(status, {"error": {"param": param, "code": "unsupported_parameter"}})


def translator(model=QWEN, **kwargs):
    return provider.OpenAICompatibleProvider(TranslationConfig(model=model, proxy_mode="direct", **kwargs))


class ThinkingPolicyTests(unittest.TestCase):
    def test_pinned_v1_requests_match_the_trials_except_mandatory_thinking(self):
        for case in fixtures().values():
            request = TranslationRequest(case["text"], case["source_lang"], case["target_lang"])
            for model in MODELS:
                expected = benchmark_request(case, model)
                if model == "zai-org/GLM-5.3-Flash":
                    expected.pop("enable_thinking")
                self.assertEqual(build_chat_payload(TranslationConfig(model=model), request), expected)

    def test_options_follow_the_provider_and_never_change_the_prompt_or_budget(self):
        disabled = {"thinking": {"type": "disabled"}}
        off = {"enable_thinking": False}
        for url, model, expected in (
            ("https://api.siliconflow.cn/v1/", QWEN, off),
            ("", "deepseek-ai/DeepSeek-V4-Flash", off),
            ("", "Qwen/Qwen3-8B", off),
            ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus", off),
            ("https://api.deepseek.com", "deepseek-flash", disabled),
            (DEEPSEEK + "/chat/completions/", "deepseek-v4-flash", disabled),
            ("https://open.bigmodel.cn/api/paas/v4", "glm-4.7", disabled),
            ("https://open.bigmodel.cn/api/paas/v4", "glm-5.3-flash", {}),
            ("", "Qwen/Qwen3-30B-A3B-Instruct-2507", {}),
            ("", "Qwen/Qwen3.5-4B-custom", {}),
            ("", "deepseek-flash", {}),
            (DEEPSEEK, QWEN, {}),
            ("https://api.siliconflow.cn.example.org/v1", QWEN, {}),
            ("https://example.org/api.siliconflow.cn/v1", QWEN, {}),
            ("http://localhost:8080/v1", QWEN, {}),
            ("https://api.openai.com/v1", QWEN, {}),
        ):
            for version in ("v1", "v2", "v3"):
                config = TranslationConfig(endpoint=url, model=model, subtitle_prompt=version, max_tokens=96)
                body = build_chat_payload(config, REQUEST, legacy_limit=True)
                config.endpoint = "https://other.invalid/v1"
                baseline = build_chat_payload(config, REQUEST, legacy_limit=True)
                self.assertEqual(body, {**baseline, **expected}, (url, model, version))
                self.assertEqual(body["max_tokens"], 96)
        for name in ("local", "google"):
            body = build_chat_payload(TranslationConfig(provider=name, model=QWEN), REQUEST)
            self.assertNotIn("enable_thinking", body)

    def test_rejections_require_an_explicit_reference_to_a_sent_option(self):
        payload = {"enable_thinking": False, "max_completion_tokens": 512}
        for error in (
            {"error": {"message": "Unrecognized request argument supplied: 'enable_thinking'"}},
            {"message": "This model does not support the parameter 'enable_thinking'"},
            {"message": "enable_thinking is not supported for this model"},
            {"message": "The 'enable_thinking' parameter is not supported with this model."},
            {"message": "该模型不支持参数 enable_thinking"},
            {"detail": [{"loc": ["body", "enable_thinking"], "type": "extra_forbidden"}]},
        ):
            self.assertEqual(rejected_option(422, json.dumps(error), payload), "enable_thinking")
        for body in ("not json", "[]", '{"error":"invalid"}',
                     '{"error":{"param":"model","message":"Unsupported parameter: enable_thinking"}}',
                     '{"error":{"message":"Unknown parameter: enable_thinking_budget"}}',
                     '{"error":{"message":"Unsupported parameter: thinking"}}',
                     '{"detail":[{"loc":["body","model"],"type":"extra_forbidden"}]}'):
            self.assertIsNone(rejected_option(400, body, payload))


class ThinkingRetryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name, value in (("_unsupported_thinking", {}), ("_legacy_limits", set())):
            replace = patch.object(provider, name, value)
            replace.start()
            self.addCleanup(replace.stop)

    async def test_negotiate_both_options_either_order_then_at_most_one_budget_retry(self):
        for first, second in (("enable_thinking", "max_completion_tokens"),
                              ("max_completion_tokens", "enable_thinking")):
            provider._unsupported_thinking.clear()
            provider._legacy_limits.clear()
            client = Mock()
            client.post.side_effect = [refused(first), refused(second, 422), success("", "length"),
                                       success(), success(), success()]
            service = translator(context_messages=2)
            result = await service.translate(REQUEST, client)
            self.assertEqual(result.translated, "请等下一班车。")
            self.assertEqual(len(service.history.messages(("en", "zh"))), 2)
            await translator().translate(REQUEST, client)
            await translator("Qwen/Qwen3.5-35B-A3B").translate(REQUEST, client)
            bodies = [call.kwargs["json"] for call in client.post.call_args_list]
            self.assertEqual(len(bodies), 6)
            self.assertIs(bodies[0]["enable_thinking"], False)
            self.assertNotIn(first, bodies[1])
            self.assertIn(second, bodies[1])
            self.assertNotIn("enable_thinking", bodies[2])
            self.assertEqual([b["max_tokens"] for b in bodies[2:5]], [512, 1024, 512])
            self.assertEqual(bodies[2], bodies[4])
            self.assertEqual(bodies[3], dict(bodies[2], max_tokens=1024))
            self.assertEqual(bodies[5], dict(bodies[0], model="Qwen/Qwen3.5-35B-A3B"))
            for call in client.post.call_args_list[1:4]:
                self.assertLessEqual(call.kwargs["timeout"].total, 12)

    async def test_cache_is_per_endpoint_and_only_after_success(self):
        client = Mock()
        client.post.side_effect = [refused("thinking.type"), refused("thinking"), refused("thinking"), success(),
                                   success(), success()]
        for endpoint in (DEEPSEEK, DEEPSEEK, DEEPSEEK, "https://api.deepseek.com"):
            await translator("deepseek-flash", endpoint=endpoint).translate(REQUEST, client)
        self.assertEqual(["thinking" in c.kwargs["json"] for c in client.post.call_args_list],
                         [True, False, True, False, False, True])

    async def test_no_fallback_on_unrelated_errors_or_silent_reasoning(self):
        for response in (refused("model"), refused("enable_thinking", 401), refused("enable_thinking", 429),
                         refused("enable_thinking", 500), success(reasoning_content="internal only")):
            client = Mock()
            client.post.return_value = response
            service = translator(context_messages=1)
            result = await service.translate(REQUEST, client)
            client.post.assert_called_once()
            self.assertNotIn("internal", result.translated)
            self.assertNotIn("internal", str(service.history.messages(("en", "zh"))))
            self.assertFalse(provider._unsupported_thinking)

    async def test_fallback_preserves_streaming_and_does_not_publish_reasoning(self):
        async def chunks():
            for delta, end in (({"reasoning_content": "internal"}, None), ({"content": "请等下一班车"}, None),
                               ({"content": "。"}, "stop")):
                event = {"choices": [{"delta": delta, "finish_reason": end}]}
                yield b"data: " + json.dumps(event).encode() + b"\n"

        response = Response(200, None)
        response.content_type = "text/event-stream"
        response.content = chunks()
        client = Mock()
        client.post.side_effect = [refused("enable_thinking"), response]
        previews = []
        ticket = TranslationTicket(time.monotonic() + 3, lambda: True, preview=previews.append)
        # Simulate a streaming-capable route without widening the live preview allowlist.
        with patch.object(provider, "supports_preview", return_value=True):
            async with ticket.run():
                result = await translator().translate(REQUEST, client)
        first, retry = [c.kwargs["json"] for c in client.post.call_args_list]
        self.assertTrue(retry["stream"])
        self.assertEqual(first, dict(retry, enable_thinking=False))
        self.assertEqual(previews, ["请等下一班车"])
        self.assertEqual(result.translated, "请等下一班车。")

    async def test_no_replay_if_paused_or_time_budget_exhausted(self):
        client = Mock()
        client.post.return_value = refused("enable_thinking")
        ticket = TranslationTicket(time.monotonic() + 3, lambda: client.post.call_count == 0)
        async with ticket.run():
            with self.assertRaises(asyncio.CancelledError):
                await translator().translate(REQUEST, client)
        client.post.assert_called_once()
        client.reset_mock()
        with patch.object(provider, "time", SimpleNamespace(monotonic=Mock(side_effect=[0, 13]))):
            result = await translator().translate(REQUEST, client)
        self.assertEqual(result.failure_reason, "timeout")
        client.post.assert_called_once()
        self.assertFalse(provider._unsupported_thinking)
