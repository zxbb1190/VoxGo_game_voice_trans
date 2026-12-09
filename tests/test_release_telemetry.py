import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from scripts import release_telemetry as release
from scripts.build_telemetry import telemetry_hooks
from voxgo.app_info import APP_VERSION

# Public test vector, never used for packaging a release.
KEY = bytes(range(32)).hex()
ENV = {
    'GITHUB_ACTIONS': 'true', 'GITHUB_REPOSITORY': release.REPOSITORY,
    'GITHUB_EVENT_NAME': 'push', 'GITHUB_REF': 'refs/tags/v' + APP_VERSION,
    'VOXGO_TELEMETRY_MASTER_KEY': KEY,
    'ACTIONS_ID_TOKEN_REQUEST_URL': 'https://test.actions.githubusercontent.com/id?api-version=2',
    'ACTIONS_ID_TOKEN_REQUEST_TOKEN': 'runner-test',
}


class ReleaseTelemetryTests(unittest.TestCase):
    def test_derivation_contract_rotation_and_revision_reuse(self):
        manifest, base = release.derive('0.6.3', KEY, '')
        self.assertEqual(hashlib.sha256(release.canonical(manifest)).hexdigest(),
                         '886e040d8a903cfcb79918b75f8868ca446b2f48b051225e3b724801de7e606d')
        self.assertEqual(base, release.derive('0.6.3', KEY, '{}')[1])
        tokens = {entry['token'] for entry in base.values()}
        self.assertEqual(len(tokens), 3)
        for edition, entry in base.items():
            self.assertEqual(manifest['editions'][edition]['fingerprint'],
                             hashlib.sha256(entry['token'].encode('ascii')).hexdigest())
        self.assertTrue(tokens.isdisjoint(c['token'] for c in release.derive('0.6.4', KEY, '')[1].values()))
        _, rotated = release.derive('0.6.3', KEY, '{"0.6.3/lite":1,"0.6.4/full":1}')
        self.assertEqual([k for k in base if base[k] != rotated[k]], ['lite'])

    def test_registration_binds_oidc_to_only_the_three_digests(self):
        manifest, credentials = release.derive(APP_VERSION, KEY, '')
        calls = []

        def exchange(stage, url, bearer, body=None):
            calls.append(url)
            if url.startswith(ENV['ACTIONS_ID_TOKEN_REQUEST_URL']):
                expected = release.REGISTER + '/' + hashlib.sha256(release.canonical(manifest)).hexdigest()
                self.assertEqual(parse_qs(urlsplit(url).query)['audience'], [expected])
                self.assertEqual(bearer, 'runner-test')
                return {'value': 'test.jwt.signature'}, None
            if url == release.REGISTER:
                self.assertEqual(bearer, 'test.jwt.signature')
                self.assertEqual(json.loads(body), manifest)
                for key in [KEY, *(entry['token'] for entry in credentials.values())]:
                    self.assertNotIn(key.encode(), body)
                return {'registered': APP_VERSION}, None
            self.assertEqual(url, release.CONFIG)
            return {}, next(c['build'] for c in credentials.values() if c['token'] == bearer)

        log = io.StringIO()
        with patch.object(release, 'exchange', exchange), redirect_stdout(log):
            release.run('register', ENV)
        self.assertEqual(calls[1:], [release.REGISTER] + [release.CONFIG] * 3)
        self.assertNotIn(KEY, log.getvalue())
        for credential in credentials.values():
            self.assertNotIn(credential['token'], log.getvalue())

    def test_patch_only_probes_and_supplies_isolated_packaging_inputs(self):
        _, credentials = release.derive(APP_VERSION, KEY, '')
        log = io.StringIO()
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(log):
            out = Path(temp) / 'output'
            ref = 'refs/heads/release/' + APP_VERSION
            env = {**ENV, 'GITHUB_REF': ref, 'GITHUB_EVENT_NAME': 'workflow_dispatch',
                   'GITHUB_WORKFLOW_REF': release.REPOSITORY + '/.github/workflows/publish-patch.yml@' + ref,
                   'REQUESTED_VERSION': APP_VERSION, 'GITHUB_OUTPUT': str(out)}
            with self.assertRaisesRegex(release.ReleaseError, 'ref, event'):
                release.run('register', env)
            with patch.object(release, 'exchange', return_value=({}, 'wrong/build')):
                with self.assertRaises(release.ReleaseError):
                    release.run('prepare', env)
            self.assertFalse(out.exists())
            with patch.object(release, 'exchange', side_effect=[({}, c['build']) for c in credentials.values()]) as http:
                release.run('prepare', env)
            self.assertEqual([call.args[1] for call in http.call_args_list], [release.CONFIG] * 3)
            outputs = dict(line.split('=', 1) for line in out.read_text('utf-8').splitlines())
            self.assertNotIn(KEY, log.getvalue() + out.read_text('utf-8'))
            for edition, credential in credentials.items():
                key = edition.replace('-', '_')
                self.assertIn('::add-mask::' + credential['token'], log.getvalue().splitlines())
                payload = {'VOXGO_OFFICIAL_TELEMETRY': '1',
                           'VOXGO_OFFICIAL_TELEMETRY_ORIGIN': 'https://api.voxgo.cn/official',
                           'VOXGO_TELEMETRY_' + key.upper(): outputs[key]}
                hook, = telemetry_hooks(temp, APP_VERSION, edition, payload)
                contents = Path(hook).read_text('utf-8')
                self.assertNotIn(KEY, contents)
                self.assertEqual([k for k, c in credentials.items() if c['token'] in contents], [edition])

    def test_invalid_settings_or_context_fail_before_network(self):
        with patch.object(release, 'exchange') as http:
            for overrides in [{'GITHUB_REPOSITORY': 'fork/repo'}, {'GITHUB_REF': 'refs/heads/topic'},
                              {'GITHUB_EVENT_NAME': 'pull_request'}, {'REQUESTED_VERSION': 'invalid'},
                              {'VOXGO_TELEMETRY_MASTER_KEY': ''}, {'ACTIONS_ID_TOKEN_REQUEST_URL': 'https://evil.example'},
                              *({'VOXGO_TELEMETRY_GENERATIONS': item} for item in
                                ('[1]', 'oops', '{"0.6.3/lite":true}', '{"0.6.3/full":-1}', '{"0.6.3/cuda":1}'))]:
                with self.subTest(fields=list(overrides)), self.assertRaises(release.ReleaseError):
                    release.run('register', {**ENV, **overrides})
            http.assert_not_called()

    def test_transport_errors_and_redirects_do_not_expose_bearer(self):
        with patch.object(release, 'build_opener') as opener:
            opener.return_value.open.side_effect = HTTPError('https://test', 409, KEY, {}, None)
            with self.assertRaises(release.ReleaseError) as failure:
                release.exchange('Registration', release.REGISTER, KEY, b'{}')
            self.assertEqual(str(failure.exception), 'Registration failed (HTTP 409)')
            self.assertIsNone(opener.call_args.args[0].redirect_request(None))

    def test_only_full_release_registration_has_oidc(self):
        workflows = Path(__file__).resolve().parents[1] / '.github/workflows'
        full = (workflows / 'publish-release.yml').read_text('utf-8')
        revision = (workflows / 'publish-patch.yml').read_text('utf-8')
        register, publish = full.split('\n  publish:\n')
        self.assertIn('id-token: write', register)
        self.assertIn('release_telemetry.py register', register)
        self.assertIn('needs: register', publish)
        self.assertIn('!inputs.register_only', publish)
        for job in (publish, revision):
            self.assertNotIn('id-token:', job)
            self.assertNotIn('release_telemetry.py register', job)
            self.assertNotIn('telemetry_prefix', job)
            self.assertEqual(job.count('secrets.VOXGO_TELEMETRY_MASTER_KEY'), 1)
            self.assertLess(job.index('release_telemetry.py prepare'), job.index('pip install'))
            for edition in ('lite', 'full', 'full_cuda'):
                self.assertIn('steps.telemetry.outputs.' + edition + ' }}', job)
