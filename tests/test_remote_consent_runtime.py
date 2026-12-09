import json
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from voxgo.analytics.client import AuthorizedAnalytics
from voxgo.analytics.consent import CONSENT_VERSION, may_upload


@patch('voxgo.package_info.TELEMETRY_ORIGIN', 'https://telemetry.example')
class RemoteConsentRuntimeTests(unittest.TestCase):
    def test_legacy_community_and_official_queues_stay_separate(self):
        from voxgo.analytics.basic import BasicTelemetry
        from voxgo import package_info

        with tempfile.TemporaryDirectory() as tmp, patch('voxgo.analytics.client.LocalAnalytics'), \
                patch('voxgo.analytics.uploader.RemoteUploader') as uploader:
            root = Path(tmp)
            epoch = str(uuid.uuid4())
            consent = SimpleNamespace(telemetry_consent='allowed', telemetry_consent_version=CONSENT_VERSION,
                                      telemetry_epoch=epoch)
            (root / 'telemetry_consent.json').write_text(json.dumps(vars(consent)))
            for channel in ('community', 'official'):
                origin = 'https://api.voxgo.cn/' + channel
                with self.subTest(channel=channel), patch.object(package_info, 'TELEMETRY_ORIGIN', origin), \
                        patch.object(package_info, 'TELEMETRY_CREDENTIAL', 'test' if channel == 'official' else None):
                    basic = BasicTelemetry(root, '0.6.2', start=False)
                    self.assertEqual(basic.store.root, root / 'analytics-basic' / channel)
                    analytics = AuthorizedAnalytics(root, '0.6.2', lambda: consent)
                    self.assertEqual(uploader.call_args.args[0], root / 'analytics-remote' / channel / epoch)
                    analytics.stop()

    def test_cleanup_skips_linked_parent_of_channel_queues(self):
        with tempfile.TemporaryDirectory() as tmp, patch('voxgo.analytics.client.LocalAnalytics'):
            root = Path(tmp)
            external = root / 'external' / 'community' / str(uuid.uuid4()) / 'data'
            external.parent.mkdir(parents=True)
            external.write_text('preserve')
            parent = root / 'analytics-remote'
            try:
                parent.symlink_to(root / 'external', target_is_directory=True)
            except OSError:
                self.skipTest('directory links unavailable')
            consent = SimpleNamespace(telemetry_consent='denied')
            (root / 'telemetry_consent.json').write_text(json.dumps(vars(consent)))
            analytics = AuthorizedAnalytics(root, '0.6.2', lambda: consent)
            analytics._cleanup_remote()
            self.assertEqual(external.read_text(), 'preserve')
            analytics.stop()

    def test_epoch_rotation_revocation_and_durable_gate(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch('voxgo.analytics.client.LocalAnalytics'), \
                patch('voxgo.analytics.uploader.RemoteUploader') as uploader:
            root = Path(tmp)
            config = SimpleNamespace(telemetry_consent='unknown', telemetry_consent_version=0,
                                     telemetry_epoch='')
            analytics = AuthorizedAnalytics(root, '0.4.3', lambda: config)
            uploader.assert_not_called()
            config.telemetry_consent = 'allowed'
            config.telemetry_consent_version = CONSENT_VERSION
            config.telemetry_epoch = str(uuid.uuid4())
            analytics.refresh_consent()
            epoch = config.telemetry_epoch
            uploader.assert_not_called()
            self.assertIsNone(analytics.remote)
            self.assertIsNone(analytics._remote_consent(epoch))
            (root / 'telemetry_consent.json').write_text(json.dumps(vars(config)))
            analytics.refresh_consent()
            uploader.assert_called_once()
            self.assertTrue(may_upload(analytics._remote_consent(epoch), True))
            # Another process revokes consent while our in-memory copy stays allowed.
            (root / 'telemetry_consent.json').write_text(json.dumps({'telemetry_consent': 'denied'}))
            self.assertIsNone(analytics._remote_consent(epoch))
            config.telemetry_consent = 'denied'
            config.telemetry_epoch = ''
            analytics.refresh_consent()
            self.assertIsNone(analytics.remote)
            uploader.return_value.stop.assert_called()
            config.telemetry_consent = 'allowed'
            config.telemetry_epoch = str(uuid.uuid4())
            (root / 'telemetry_consent.json').write_text(json.dumps(vars(config)))
            analytics.refresh_consent()
            self.assertNotEqual(analytics._epoch, epoch)
            self.assertIsNone(analytics._remote_consent(epoch))
            analytics.stop()
            self.assertTrue(analytics._stopping)

    def test_getter_failure_is_fail_closed_and_local_events_continue(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch('voxgo.analytics.client.LocalAnalytics') as collector, \
                patch('voxgo.analytics.uploader.RemoteUploader') as uploader:
            def broken():
                raise OSError('settings unavailable')
            analytics = AuthorizedAnalytics(tmp, '0.4.3', broken)
            analytics.increment('translation_success')
            collector.return_value.increment.assert_called_with('translation_success', 1)
            uploader.assert_not_called()
            self.assertIsNone(analytics._remote_consent(str(uuid.uuid4())))
            analytics.stop()

    def test_regrant_does_not_count_a_second_application_start(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch('voxgo.analytics.client.LocalAnalytics') as collector, \
                patch('voxgo.analytics.uploader.RemoteUploader'):
            config = SimpleNamespace(telemetry_consent='allowed',
                telemetry_consent_version=CONSENT_VERSION, telemetry_epoch=str(uuid.uuid4()))
            (Path(tmp) / 'telemetry_consent.json').write_text(json.dumps(vars(config)))
            analytics = AuthorizedAnalytics(tmp, '0.4.3', lambda: config)
            self.assertTrue(collector.call_args.kwargs['count_start'])
            config.telemetry_consent = 'denied'
            analytics.refresh_consent()
            config.telemetry_consent = 'allowed'
            config.telemetry_epoch = str(uuid.uuid4())
            (Path(tmp) / 'telemetry_consent.json').write_text(json.dumps(vars(config)))
            analytics.refresh_consent()
            self.assertFalse(collector.call_args.kwargs['count_start'])
            analytics.stop()

    def test_shared_backend_hash_fixture(self):
        import hashlib
        fixture = Path(__file__).parent / 'fixtures' / 'telemetry-v1.json'
        payload = json.loads(fixture.read_text())
        expected = payload.pop('snapshot_id')
        actual = hashlib.sha256(json.dumps(payload, sort_keys=True,
            separators=(',', ':'), ensure_ascii=True).encode('ascii')).hexdigest()
        self.assertEqual(actual, expected)
