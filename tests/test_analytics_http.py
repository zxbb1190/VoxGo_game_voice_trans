import unittest
from io import BytesIO
from unittest.mock import patch
from voxgo.analytics.uploader import HTTPTransport, NoRedirect

class Response(BytesIO):
    status = 403
    headers = {'Retry-After': '3600'}

class TransportTests(unittest.TestCase):
    def test_source_and_ordinary_builds_use_only_community_routes(self):
        import os
        with patch('os.environ', {**os.environ, 'VOXGO_OFFICIAL_TELEMETRY': '1'}), \
                patch('urllib.request.build_opener') as opener:
            for frozen in (False, True):
                with self.subTest(frozen=frozen), patch('sys.frozen', frozen, create=True):
                    transport = HTTPTransport.from_package()
                    for path in ('/v1/config', '/v1/telemetry/basic', '/v1/telemetry/sync'):
                        opener.return_value.open.return_value = Response(b'{}')
                        transport('GET' if path == '/v1/config' else 'POST', path)
                        request = opener.return_value.open.call_args.args[0]
                        self.assertEqual(request.full_url, 'https://api.voxgo.cn/community' + path)
                        self.assertFalse(request.has_header('Authorization'))

    @patch('voxgo.package_info.TELEMETRY_ORIGIN', None)
    def test_disabled_transport_never_starts_remote_reporting(self):
        import json
        import os
        import tempfile
        import uuid
        from pathlib import Path
        from types import SimpleNamespace
        from voxgo.analytics.basic import BasicTelemetry
        from voxgo.analytics.client import AuthorizedAnalytics
        from voxgo.analytics.consent import CONSENT_VERSION
        from voxgo.analytics.uploader import RemoteUploader

        consent = SimpleNamespace(telemetry_consent='allowed', telemetry_consent_version=CONSENT_VERSION,
                                  telemetry_epoch=str(uuid.uuid4()))
        with tempfile.TemporaryDirectory() as folder, patch('os.environ', {**os.environ, 'VOXGO_OFFICIAL_TELEMETRY': '1'}), \
                patch('voxgo.analytics.client.LocalAnalytics') as local, patch('threading.Thread.start') as start, \
                patch('urllib.request.build_opener') as opener:
            root = Path(folder)
            (root / 'telemetry_consent.json').write_text(json.dumps(vars(consent)), encoding='utf-8')
            for frozen in (False, True):
                with self.subTest(frozen=frozen), patch('sys.frozen', frozen, create=True):
                    self.assertIsNone(HTTPTransport.from_package())
                    basic = BasicTelemetry(root, '0.6.2')
                    basic.record_first_run('started', consent)
                    basic.sync_once()
                    RemoteUploader(root, lambda: consent).sync_once()
                    analytics = AuthorizedAnalytics(root, '0.6.2', lambda: consent)
                    self.assertIsNone(analytics.remote)
                    self.assertIsNone(analytics.uploader)
                    analytics.increment('app_starts', 1)
                    local.return_value.increment.assert_called_with('app_starts', 1)
                    self.assertFalse((root / 'analytics-basic').exists())
                    self.assertFalse((root / 'analytics-remote').exists())
            start.assert_not_called()
            opener.assert_not_called()

    def test_official_runtime_hook_supplies_the_packaged_origin(self):
        import json
        import runpy
        import secrets
        import tempfile
        from pathlib import Path
        from scripts.build_telemetry import telemetry_hooks
        from voxgo import package_info
        from voxgo.app_info import APP_VERSION

        editions = ('lite', 'full', 'full-cuda')
        tokens = {edition: secrets.token_urlsafe(32) for edition in editions}
        env = {'VOXGO_OFFICIAL_TELEMETRY': '1', 'VOXGO_OFFICIAL_TELEMETRY_ORIGIN': 'https://api.voxgo.cn/official'}
        for edition, token in tokens.items():
            env['VOXGO_TELEMETRY_' + edition.upper().replace('-', '_')] = json.dumps(
                {'build': f'{APP_VERSION}/{edition}', 'token': token})
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(telemetry_hooks(directory, APP_VERSION, 'lite', {}), [])
            for edition in editions:
                with self.subTest(edition=edition), patch.object(package_info, 'TELEMETRY_ORIGIN'), \
                        patch.object(package_info, 'TELEMETRY_CREDENTIAL'), patch.object(package_info, 'package_type', return_value=edition), \
                        patch('urllib.request.build_opener') as opener:
                    hook, = telemetry_hooks(directory, APP_VERSION, edition, env)
                    content = Path(hook).read_text(encoding='utf-8')
                    self.assertFalse(any(token in content for other, token in tokens.items() if other != edition))
                    runpy.run_path(hook)
                    transport = HTTPTransport.from_package()
                    snapshot = {'app_version': APP_VERSION, 'package_type': edition}
                    self.assertTrue(transport.accepts_snapshot(snapshot))
                    self.assertFalse(transport.accepts_snapshot(dict(snapshot, app_version='0.1.0')))
                    for method, path in [('GET','/v1/config'), ('POST','/v1/telemetry/basic'), ('POST','/v1/telemetry/sync')]:
                        opener.return_value.open.return_value = Response(b'{}')
                        transport(method, path, snapshot if method == 'POST' else None)
                        request = opener.return_value.open.call_args.args[0]
                        self.assertEqual(request.full_url, 'https://api.voxgo.cn/official' + path)
                        self.assertEqual(request.get_header('Authorization'), 'Bearer ' + tokens[edition])
            for invalid in ('', 'invalid', env['VOXGO_TELEMETRY_FULL']):
                with self.assertRaisesRegex(ValueError, 'VOXGO_TELEMETRY_LITE'):
                    telemetry_hooks(directory, APP_VERSION, 'lite', {**env, 'VOXGO_TELEMETRY_LITE': invalid})
            for origin in ('', 'https://example.org/official', 'https://api.voxgo.cn/community'):
                with self.assertRaisesRegex(ValueError, 'VOXGO_OFFICIAL_TELEMETRY_ORIGIN'):
                    telemetry_hooks(directory, APP_VERSION, 'lite', {**env, 'VOXGO_OFFICIAL_TELEMETRY_ORIGIN': origin})

    def test_post_and_config_request_timeouts(self):
        with patch('urllib.request.build_opener') as opener:
            for method, path, timeout in [('GET', '/v1/config', 5),
                                          ('POST', '/v1/telemetry/sync', 15),
                                          ('POST', '/v1/telemetry/basic', 15)]:
                opener.return_value.open.return_value = Response(b'{}')
                HTTPTransport('https://telemetry.example')(method, path, {'schema_version': 1} if method == 'POST' else None)
                self.assertEqual(opener.return_value.open.call_args.kwargs['timeout'], timeout)

    def test_https_origin_and_path_only(self):
        with self.assertRaises(ValueError):
            HTTPTransport('https://other.example/official', credential='test-only')
        with self.assertRaises(ValueError):
            HTTPTransport('https://api.voxgo.cn/community', credential='test-only')
        with self.assertRaises(ValueError):
            HTTPTransport('https://api.voxgo.cn/official')
        for origin in ['http://example.com', 'https://user:pass@example.com',
                       'https://example.com/x', 'https://example.com?secret=1']:
            with self.assertRaises(ValueError):
                HTTPTransport(origin)
        with self.assertRaises(ValueError):
            HTTPTransport('https://telemetry.example')('GET', 'https://other.example/v1/config')

    def test_official_transport_uses_voxgo_proxy_and_never_redirects_credentials(self):
        with patch('voxgo.network.build_opener') as opener:
            opener.return_value.open.return_value = Response(b'{}')
            HTTPTransport('https://api.voxgo.cn/official', credential='test-only')('GET', '/v1/config')
            self.assertIsInstance(opener.call_args.args[0], NoRedirect)
            request = opener.return_value.open.call_args.args[0]
            self.assertFalse(any(k.lower() == 'authorization' for k in request.headers))
            self.assertEqual(request.get_header('Authorization'), 'Bearer test-only')

    def test_no_redirect_including_cross_origin(self):
        handler = NoRedirect()
        for status in [301, 302, 303, 307, 308]:
            self.assertIsNone(handler.redirect_request(None, None, status, '', {},
                                                       'https://other.example/collect'))

    def test_non_json_failure_preserves_status_for_backoff(self):
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value = Response(b'<html>Denied</html>')
            status, headers, data = HTTPTransport('https://telemetry.example')('GET', '/v1/config')
            self.assertEqual(status, 403)
            self.assertIsNone(data)
            self.assertEqual(headers['Retry-After'], '3600')

    def test_response_byte_cap(self):
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value = Response(b'x' * 32769)
            with self.assertRaises(ValueError):
                HTTPTransport('https://telemetry.example')('GET', '/v1/config')

    def test_exact_urls_and_host_survive_trailing_slash(self):
        with patch('urllib.request.build_opener') as opener:
            for method, path in [('GET', '/v1/config'), ('POST', '/v1/telemetry/sync')]:
                opener.return_value.open.return_value = Response(b'{}')
                HTTPTransport('https://api.voxgo.cn/')(method, path, {'schema_version': 1})
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.full_url, 'https://api.voxgo.cn' + path)
                self.assertEqual(request.host, 'api.voxgo.cn')

    @patch('voxgo.package_info.TELEMETRY_ORIGIN', 'https://api.voxgo.cn')
    def test_request_metadata_does_not_persist_body_or_private_url(self):
        import json
        import tempfile
        from pathlib import Path
        from voxgo.analytics.debug import AnalyticsDebug
        with tempfile.TemporaryDirectory() as folder:
            debug = AnalyticsDebug(folder)
            debug.update(config_request_url='https://api.voxgo.cn/v1/config',
                         config_http_status=200, config_server_header='cloudflare',
                         config_cf_ray='abc123-HKG', config_raw_enabled=True,
                         config_effective_enabled=True, config_attempt_at=123,
                         response_body='secret')
            debug.update(config_request_url='https://private.example/path?token=secret')
            data = json.loads((Path(folder) / 'debug-state.json').read_text())
            self.assertEqual(data['config_request_url'], 'https://api.voxgo.cn/v1/config')
            self.assertEqual(data['config_cf_ray'], 'abc123-HKG')
            self.assertNotIn('secret', json.dumps(data))
