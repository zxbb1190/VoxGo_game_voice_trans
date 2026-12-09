import json
import tempfile
import unittest
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from voxgo.analytics.aggregation import AggregateStore
from voxgo.analytics.client import AuthorizedAnalytics, LocalAnalytics
from voxgo.analytics.consent import CONSENT_VERSION
from voxgo.analytics.daily_metrics import DailyMetrics
from voxgo.analytics.storage import DailySnapshotStore
from voxgo.analytics.uploader import RemoteUploader


class SubtitleModeTelemetryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.day = datetime.now(timezone.utc).date()
        self.shard = self.root / 'shards' / uuid.uuid4().hex / f'{self.day}.json'
        self.shard.parent.mkdir(parents=True)

    def write(self, classic=None, cinema=None):
        shard = {'date': str(self.day), 'schema_version': 2, 'metrics': {'app_starts': 1}}
        if classic is not None:
            shard['subtitle_presentations'] = {'classic_subtitles_presented': classic,
                                                'cinema_subtitles_presented': cinema}
        self.shard.write_text(json.dumps(shard), encoding='utf-8')

    def test_missing_zero_retry_and_old_writer_watermarks(self):
        self.write()
        store = AggregateStore(self.root, '0.6.1')
        old = store.snapshots()[0]
        self.assertNotIn('cinema_subtitles_presented', old['metrics'])
        self.write(0, 0)
        zero = store.snapshots()[0]
        self.assertEqual(zero['metrics']['cinema_subtitles_presented'], 0)
        self.assertFalse(store.acknowledge(old))
        self.write(1, 4)
        first = store.snapshots()[0]
        self.assertEqual(AggregateStore(self.root, '0.6.1').snapshots(), [first])
        self.assertTrue(store.acknowledge(first))
        self.write(0, 2)
        self.assertEqual(store.snapshots(), [])
        self.write(2, 5)
        current = store.snapshots()[0]
        self.assertEqual(current['metrics']['cinema_subtitles_presented'], 5)
        # A rolled-back binary must be able to parse its original 63-field state.
        entry = store._load()['days'][str(self.day)]
        self.assertNotIn('cinema_subtitles_presented', entry['totals'])
        self.assertIsNone(entry['pending'])
        self.assertIsNone(entry['language_pending'])
        store.subtitle_modes = False
        coarse = store.snapshots()[0]
        self.assertNotIn('cinema_subtitles_presented', coarse['metrics'])
        self.assertGreater(coarse['revision'], current['revision'])
        self.assertFalse(store.acknowledge(current))
        self.assertTrue(store.acknowledge(coarse))
        store.subtitle_modes = True
        resumed = store.snapshots()[0]
        self.assertEqual(resumed['metrics']['classic_subtitles_presented'], 2)
        self.assertEqual(resumed['metrics']['cinema_subtitles_presented'], 5)

    def test_uploader_only_sends_mode_counts_after_capability_negotiation(self):
        self.write(0, 3)
        calls = []
        consent = SimpleNamespace(telemetry_consent='allowed', telemetry_consent_version=CONSENT_VERSION)
        available = False

        def transport(method, path, payload=None):
            calls.append((method, path, payload))
            if method == 'GET':
                response = dict(schema_version=1, telemetry_enabled=True, telemetry_sample_rate=1,
                                sync_interval_seconds=900, language_usage_schema=1)
                if available:
                    response['subtitle_modes_schema'] = 1
                return 200, {}, response
            return 200, {}, dict(success=True, snapshot_id=payload['snapshot_id'], revision=payload['revision'])

        uploader = RemoteUploader(self.root, lambda: consent, transport=transport, start=False, clock=lambda: 100)
        uploader.sync_once()
        self.assertEqual(calls[0][1], '/v1/config?language_usage=1&subtitle_modes=1')
        self.assertNotIn('cinema_subtitles_presented', calls[1][2]['metrics'])
        available = True
        self.write(0, 4)
        RemoteUploader(self.root, lambda: consent, transport=transport, start=False, clock=lambda: 2000).sync_once()
        self.assertEqual(calls[3][2]['metrics']['cinema_subtitles_presented'], 4)
        self.assertIn('language_usage', calls[3][2])

    def test_event_goes_only_to_current_full_writer(self):
        analytics = AuthorizedAnalytics.__new__(AuthorizedAnalytics)
        analytics._stopping = False
        analytics.local = Mock()
        analytics.remote = None
        analytics.record_subtitle_presented('cinema')
        analytics.local.record_subtitle_presented.assert_not_called()
        writer = Mock()
        analytics.remote = writer
        analytics.record_subtitle_presented('classic')
        analytics._stopping = True
        analytics.record_subtitle_presented('cinema')
        writer.record_subtitle_presented.assert_called_once_with('classic')

    def test_asr_devices_are_full_only_and_survive_retries_and_older_shards(self):
        analytics = AuthorizedAnalytics.__new__(AuthorizedAnalytics)
        analytics._stopping = False
        analytics.local = Mock()
        analytics.remote = None
        analytics.record_asr_device('cuda')
        analytics.local.record_asr_device.assert_not_called()
        self.write()
        store = AggregateStore(self.root, '0.6.2')
        self.assertNotIn('asr_devices', store.snapshots()[0])
        store.asr_devices = True
        shard = json.loads(self.shard.read_text())
        for devices in ([], ['cuda'], ['cpu', 'cuda']):
            shard['asr_devices'] = devices
            self.shard.write_text(json.dumps(shard))
            payload = store.snapshots()[0]
            self.assertEqual(payload['asr_devices'], devices)
            self.assertEqual(store.snapshots(), [payload])
            self.assertTrue(store.acknowledge(payload))
        self.write()
        self.assertEqual(store.snapshots(), [])
        store.asr_devices = False
        self.assertNotIn('asr_devices', store.snapshots()[0])
        store.asr_devices = True
        self.assertEqual(store.snapshots()[0]['asr_devices'], ['cpu', 'cuda'])

    def test_english_choice_saved_on_start_midnight_and_actual_inference(self):
        day = self.day
        selected = True
        daily = DailySnapshotStore(self.shard.parent, today=lambda: day)
        metrics = DailyMetrics(daily, '0.6.2', english_setting=lambda: selected)
        metrics.flush()
        def flags(d):
            return daily.load(str(d))['english_fast_path']
        self.assertEqual(flags(day), {'enabled': True, 'used': False})
        selected = False
        metrics.record_english_fast_path(False)
        day += timedelta(days=1)
        metrics.increment('sessions')
        metrics.record_english_fast_path(True, True, event_day=day-timedelta(days=1))
        metrics.flush()
        self.assertEqual(flags(self.day), {'enabled': True, 'used': True})
        self.assertEqual(flags(day), {'enabled': False, 'used': False})
        selected = True
        day += timedelta(days=1)
        metrics.increment('sessions')
        metrics.flush()
        self.assertEqual(flags(day), {'enabled': True, 'used': False})
        local_only = DailyMetrics(daily, '0.6.2')
        local_only.record_english_fast_path(True, True)
        self.assertNotIn('english_fast_path', local_only.snapshot)

    def test_english_reports_require_capability_and_merge_across_shards(self):
        self.write()
        shard = json.loads(self.shard.read_text())
        consent = SimpleNamespace(telemetry_consent='allowed', telemetry_consent_version=CONSENT_VERSION)
        other = self.root / 'shards' / uuid.uuid4().hex / self.shard.name
        other.parent.mkdir()
        other.write_text(json.dumps(dict(shard, english_fast_path={'enabled':False, 'used':False})))
        for i, (available, used) in enumerate(((False, False), (True, True))):
            shard['english_fast_path'] = {'enabled':True, 'used':used}
            self.shard.write_text(json.dumps(shard))
            sent = []
            def transport(method, path, payload=None):
                if method == 'GET':
                    self.assertIn('english_fast_path=1', path)
                    response = dict(schema_version=1, telemetry_enabled=True, telemetry_sample_rate=1,
                                    sync_interval_seconds=900)
                    if available:
                        response['english_fast_path_schema'] = 1
                    return 200, {}, response
                sent.append(payload)
                return 200, {}, dict(success=True, snapshot_id=payload['snapshot_id'], revision=payload['revision'])
            RemoteUploader(self.root, lambda: consent, transport=transport,
                           start=False, clock=lambda: 100 + i * 2000).sync_once()
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0].get('english_fast_path'), shard['english_fast_path'] if available else None)
        self.write()
        store = AggregateStore(self.root, '0.6.2')
        self.assertEqual(store.snapshots(), [])
        self.assertEqual(store._load()['days'][str(self.day)]['english_fast_path'], {'enabled':True, 'used':True})

    def test_asr_device_upload_negotiation_with_legacy_worker(self):
        self.write()
        shard = json.loads(self.shard.read_text())
        consent = SimpleNamespace(telemetry_consent='allowed', telemetry_consent_version=CONSENT_VERSION)
        for i, available in enumerate((False, True)):
            shard.update(asr_devices=['cpu'] if not available else ['cpu', 'cuda'])
            self.shard.write_text(json.dumps(shard))
            sent = []

            def transport(method, path, payload=None):
                if method == 'GET':
                    self.assertIn('asr_devices=1', path)
                    response = dict(schema_version=1, telemetry_enabled=True, telemetry_sample_rate=1,
                                    sync_interval_seconds=900)
                    if available:
                        response['asr_devices_schema'] = 1
                    return 200, {}, response
                sent.append(payload)
                return 200, {}, dict(success=True, snapshot_id=payload['snapshot_id'], revision=payload['revision'])

            RemoteUploader(self.root, lambda: consent, transport=transport,
                           start=False, clock=lambda: 100 + i * 2000).sync_once()
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0].get('asr_devices'), ['cpu', 'cuda'] if available else None)

    @patch('voxgo.package_info.TELEMETRY_ORIGIN', 'https://telemetry.example')
    def test_first_run_save_is_durable_before_background_work_and_requires_full(self):
        config = SimpleNamespace(telemetry_consent='allowed', telemetry_consent_version=CONSENT_VERSION,
                                 telemetry_epoch=str(uuid.uuid4()), setup_completed=True,
                                 telemetry_install_origin='new_install', basic_first_run_date=str(self.day))
        (self.root / 'telemetry_consent.json').write_text(json.dumps(vars(config)))
        with patch('voxgo.analytics.client.LocalAnalytics'), patch('voxgo.analytics.uploader.RemoteUploader'):
            analytics = AuthorizedAnalytics(self.root, '0.6.2', lambda: config)
            analytics.first_setup_saved()
            analytics.first_setup_saved()
            scope = self.root / 'analytics-remote' / 'community' / config.telemetry_epoch
            store = AggregateStore(scope, '0.6.2')
            eligible = store.snapshots()[0]
            self.assertEqual(eligible['metrics']['first_run_setup_saved'], 1)
            self.assertEqual(eligible['metrics']['cinema_subtitles_presented'], 0)
            self.assertEqual(eligible['metrics']['classic_subtitles_presented'], 0)
            self.assertEqual(eligible['metrics']['sessions'], 0)
            self.assertEqual(len(list((scope / 'shards').glob('*/*.json'))), 1)
            store.first_run_funnel = False
            self.assertNotIn('first_run_setup_saved', store.snapshots()[0]['metrics'])
            store.first_run_funnel = True
            self.assertEqual(store.snapshots()[0]['metrics']['first_run_setup_saved'], 1)
            config.telemetry_epoch = str(uuid.uuid4())
            config.telemetry_consent = 'denied'
            (self.root / 'telemetry_consent.json').write_text(json.dumps(vars(config)))
            analytics.first_setup_saved()
            self.assertFalse((scope.parent / config.telemetry_epoch).exists())

    def test_subtitle_queued_before_midnight_updates_already_flushed_first_day(self):
        first = date(2026, 12, 2)
        current_day = first
        shard_store = DailySnapshotStore(self.shard.parent, today=lambda: current_day)
        metrics = DailyMetrics(shard_store, '0.6.2', subtitle_modes=True, first_setup_day=str(first))
        metrics.record_subtitle_presented('classic')
        metrics.increment('sessions')
        writer = LocalAnalytics.__new__(LocalAnalytics)
        writer._subtitle_modes = True
        writer._submit = Mock()
        with patch('voxgo.analytics.client.datetime') as clock:
            clock.now.return_value = datetime(2026, 12, 2, 23, 59, 59, tzinfo=timezone.utc)
            writer.record_subtitle_presented('cinema')
        method, mode, painted_day = writer._submit.call_args.args
        self.assertEqual(painted_day, first)
        current_day += timedelta(days=1)
        metrics.flush()
        self.assertTrue(shard_store.path_for(str(first)).exists())
        getattr(metrics, method)(mode, painted_day)
        metrics.flush()
        before = shard_store.load(str(first))
        self.assertTrue(before['first_run_setup_saved'])
        self.assertEqual(before['metrics']['sessions'], 1)
        self.assertEqual(before['subtitle_presentations'],
                         {'classic_subtitles_presented': 1, 'cinema_subtitles_presented': 1})
        after = shard_store.load(str(current_day))
        self.assertNotIn('first_run_setup_saved', after)
        self.assertEqual(after['subtitle_presentations']['cinema_subtitles_presented'], 0)
