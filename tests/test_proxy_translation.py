import asyncio
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from voxgo.network import ProxySettings
from voxgo.translation import TranslationConfig, TranslationRequest
from voxgo.translation.openai_compatible import OpenAICompatibleProvider


class Response:
    def __init__(self, status, data):
        self.status = status
        self.data = data

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def text(self):
        return json.dumps(self.data)

    async def json(self):
        return self.data


class ProxyTranslationTests(unittest.TestCase):
    def test_policy_and_loopback(self):
        manual = ProxySettings('manual', '::1', 7890)
        for url in ('http://localhost:8000', 'http://127.20.0.1:4000', 'http://[::1]:8080'):
            self.assertIsNone(manual.for_url(url))
        self.assertEqual(manual.for_url('https://example.org'), 'http://[::1]:7890')
        with self.assertRaises(ValueError):
            ProxySettings('manual', 'proxy:wrong', 80).for_url('https://example.org')
        with patch('urllib.request.getproxies', return_value={'https': 'http://proxy:1234'}), \
                patch('urllib.request.proxy_bypass', return_value=False):
            self.assertEqual(ProxySettings().for_url('https://example.org'), 'http://proxy:1234')
            self.assertIsNone(ProxySettings('direct').for_url('https://example.org'))

    def test_explicit_rejection_retries_once_and_reuses_negotiated_field(self):
        provider = OpenAICompatibleProvider(TranslationConfig(endpoint='https://example.invalid/v1', model='legacy',
                                                              proxy_mode='manual'))
        req = TranslationRequest('Wait by the bridge.', 'en', 'zh')
        calls = []
        def post(url, **kwargs):
            self.assertEqual(kwargs['proxy'], 'http://127.0.0.1:7890')
            calls.append(kwargs['json'])
            if 'max_completion_tokens' in calls[-1]:
                return Response(400, {'error': {'param': 'max_completion_tokens', 'code': 'unsupported_parameter'}})
            return Response(200, {'choices': [{'message': {'content': '在桥边等。'}, 'finish_reason': 'stop'}]})
        from voxgo.translation import openai_compatible
        with patch.object(openai_compatible, '_legacy_limits', set()):
            for _ in range(2):
                result = asyncio.run(provider.translate(req, SimpleNamespace(post=post)))
                self.assertEqual(result.translated, '在桥边等。')
        self.assertEqual(['max_tokens' in p for p in calls], [False, True, True])
        self.assertTrue(all('temperature' not in p and 'reasoning_effort' not in p for p in calls))

    def test_other_parameter_auth_and_rate_errors_do_not_retry(self):
        provider = OpenAICompatibleProvider(TranslationConfig(proxy_mode='direct'))
        for status in (400, 401, 429):
            calls = []
            def post(*args, **kwargs):
                calls.append(kwargs)
                return Response(status, {'error': {'param': 'model', 'code': 'unsupported_parameter'}})
            result = asyncio.run(provider.translate(TranslationRequest('test', 'en', 'zh'), SimpleNamespace(post=post)))
            self.assertTrue(result.failure_reason)
            self.assertEqual(len(calls), 1)

    def test_reasoning_budget_retry_is_bounded_and_does_not_change_token_field(self):
        for legacy in (False, True):
            for succeeds in (False, True):
                provider = OpenAICompatibleProvider(TranslationConfig(
                    proxy_mode="direct", model="fixture", context_messages=1))
                calls = []
                def post(url, **options):
                    payload = options["json"]
                    calls.append(payload)
                    if legacy and "max_completion_tokens" in payload:
                        return Response(400, {"error": {"param": "max_completion_tokens",
                                                        "code": "unsupported_parameter"}})
                    complete = succeeds and payload.get("max_tokens", payload.get("max_completion_tokens")) == 1024
                    return Response(200, {"choices": [{"message": {"content": "译文" if complete else ""},
                                                       "finish_reason": "stop" if complete else "length"}]})
                with patch("voxgo.translation.openai_compatible._legacy_limits", set()) as negotiated:
                    req = TranslationRequest("A new sentence.", "en", "zh")
                    result = asyncio.run(provider.translate(req, SimpleNamespace(post=post)))
                    self.assertEqual(bool(negotiated), legacy)
                limit = "max_tokens" if legacy else "max_completion_tokens"
                self.assertEqual([p[limit] for p in calls[int(legacy):]], [512, 1024])
                self.assertEqual(len(provider.history.messages(("en", "zh"))), 2 if succeeds else 0)
                self.assertEqual(result.failure_reason, "" if succeeds else "other")
