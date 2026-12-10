"""Opt-in cross-repository acceptance against the actual Worker and SQLite.

VOXGO_API_ROOT selects a local voxgo-api checkout; no production requests occur.
"""
import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from voxgo.app_info import APP_VERSION
import uuid
from datetime import datetime, timezone
from pathlib import Path

from voxgo.analytics.aggregation import AggregateStore
from voxgo.analytics.client import LocalAnalytics
from voxgo.analytics.basic import BasicStore, daily_identity
from voxgo.analytics.daily_metrics import CLASSIFIED_COUNTERS, METRICS


NODE_ACCEPTANCE = r"""
import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
const apiRoot = process.argv[1];
const load = name => import(pathToFileURL(join(apiRoot, name)));
const [{ default: worker }, { canonical, digest, validate }, { getDashboardStats }] =
  await Promise.all([load('src/index.js'), load('lib/validation.js'), load('lib/admin-stats.js')]);
const { legacy, current, subtitles, basic, now, classifiedKeys } = JSON.parse(readFileSync(0, 'utf8'));
class D1 {
  sqlite = new DatabaseSync(':memory:');
  prepare(sql) {
    const db = this.sqlite;
    const stmt = (args = []) => ({
      bind: (...values) => {
        assert.ok(values.length <= 100, 'D1 bind limit');
        return stmt(values);
      },
      all: async () => ({ success: true, results: db.prepare(sql).all(...args) }),
      run: async () => ({ success: true, meta: db.prepare(sql).run(...args) }),
      execute: () => sql.trimStart().startsWith('SELECT')
        ? { success: true, results: db.prepare(sql).all(...args) }
        : { success: true, meta: db.prepare(sql).run(...args) },
    });
    return stmt();
  }
  async batch(statements) {
    this.sqlite.exec('BEGIN');
    try {
      const result = statements.map(stmt => stmt.execute());
      this.sqlite.exec('COMMIT');
      return result;
    } catch (error) { this.sqlite.exec('ROLLBACK'); throw error; }
  }
}
const db = new D1();
const migrate = name => db.sqlite.exec(readFileSync(join(apiRoot, 'migrations', name), 'utf8'));
for (const name of ['0001_telemetry.sql', '0002_telemetry_lifecycle.sql',
  '0003_telemetry_v2.sql', '0004_dashboard_auth.sql', '0005_asr_daily_counters.sql']) migrate(name);
const before = Object.fromEntries(Object.entries(legacy).filter(([key]) => key !== 'metrics'));
Object.assign(before, legacy.metrics, { created_at: new Date(now).toISOString(), updated_at: new Date(now).toISOString() });
db.sqlite.prepare(`INSERT INTO telemetry_daily (${Object.keys(before).join(',')})
  VALUES (${Object.keys(before).map(() => '?').join(',')})`).run(...Object.values(before));
migrate('0006_classified_diagnostics.sql');
const migrated = db.sqlite.prepare('SELECT * FROM telemetry_daily').get();
for (const [key, value] of Object.entries(legacy.metrics)) assert.equal(migrated[key], value);
for (const key of classifiedKeys) assert.equal(migrated[key], 0);
assert.equal(migrated.diagnostics_classification_reported, 0);
assert.equal(await validate(legacy, now), true);
assert.equal(await validate(current, now), true);
const allow = { limit: async () => ({ success: true }) };
const env = { DB: db, TELEMETRY_ENABLED: 'true', IP_LIMITER: allow, INSTALL_LIMITER: allow };
const post = async value => {
  const response = await worker.fetch(new Request('https://api.voxgo.cn/v1/telemetry/sync', {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'CF-Connecting-IP': '192.0.2.1' },
    body: JSON.stringify(value),
  }), env);
  return { status: response.status, body: await response.json() };
};
const ack = await post(current);
assert.equal(ack.status, 200);
assert.equal(ack.body.snapshot_id, current.snapshot_id);
assert.equal(ack.body.revision, current.revision);
assert.equal((await post(current)).status, 200);
assert.equal((await post(legacy)).status, 200);
const after = db.sqlite.prepare('SELECT * FROM telemetry_daily').get();
assert.equal(after.revision, current.revision);
assert.equal(after.diagnostics_classification_reported, 1);
for (const [key, value] of Object.entries(current.metrics)) assert.equal(after[key], value);
const resign = async payload => {
  const { snapshot_id, ...unsigned } = payload;
  return { ...unsigned, snapshot_id: await digest(canonical(unsigned)) };
};
const conflict = structuredClone(current);
conflict.metrics.session_seconds += 1;
assert.equal((await post(await resign(conflict))).status, 400);
const regression = structuredClone(current);
regression.revision += 1;
regression.metrics.asr_fast_segments -= 1;
assert.equal((await post(await resign(regression))).status, 400);
// Later old-format writers retain new counters and reporting metadata.
const olderWriter = structuredClone(current);
olderWriter.revision += 1;
for (const key of classifiedKeys) delete olderWriter.metrics[key];
assert.equal((await post(await resign(olderWriter))).status, 200);
const preserved = db.sqlite.prepare('SELECT * FROM telemetry_daily').get();
for (const key of classifiedKeys) assert.equal(preserved[key], current.metrics[key]);
assert.equal(preserved.diagnostics_classification_reported, 1);
migrate('0007_language_usage.sql');
env.LANGUAGE_USAGE_TELEMETRY_ENABLED = 'true';
const capability = async path => (await worker.fetch(new Request('https://api.voxgo.cn/v1/config' + path), env)).json();
const both = '?language_usage=1&subtitle_modes=1';
assert.equal((await capability(both)).subtitle_modes_schema, undefined);
migrate('0008_subtitle_modes.sql');
assert.equal((await capability('')).subtitle_modes_schema, undefined);
assert.equal((await capability('?language_usage=1')).subtitle_modes_schema, undefined);
assert.equal((await capability(both)).language_usage_schema, 1);
assert.equal((await capability(both)).subtitle_modes_schema, 1);
assert.equal((await capability(both+'&first_run_funnel=1')).first_run_funnel_schema, undefined);
migrate('0009_first_run_funnel.sql');
assert.equal((await capability(both+'&first_run_funnel=1')).first_run_funnel_schema, 1);
assert.equal((await capability('?asr_devices=1')).asr_devices_schema, undefined);
migrate('0010_asr_devices.sql');
assert.equal((await capability(both)).asr_devices_schema, undefined);
assert.equal((await capability(both+'&asr_devices=1')).asr_devices_schema, 1);
assert.equal((await capability('?english_fast_path=1')).english_fast_path_schema, undefined);
migrate('0011_english_fast_path.sql');
assert.equal((await capability(both)).english_fast_path_schema, undefined);
assert.equal((await capability(both+'&english_fast_path=1')).english_fast_path_schema, 1);
Object.assign(env, {BASIC_TELEMETRY_ENABLED:'true', BASIC_IP_LIMITER:allow, BASIC_DAILY_LIMITER:allow});
const basicResponse = await worker.fetch(new Request('https://api.voxgo.cn/v1/telemetry/basic', {
  method:'POST', headers:{'Content-Type':'application/json','CF-Connecting-IP':'192.0.2.1'},
  body:JSON.stringify(basic),
}),env);
assert.equal(basicResponse.status,200);
assert.equal((await basicResponse.json()).snapshot_id,basic.snapshot_id);
assert.equal((await capability('?mobile_view=1')).mobile_view_schema, undefined);
migrate('0015_mobile_view.sql');
assert.equal((await capability('')).mobile_view_schema, undefined);
assert.equal((await capability('?mobile_view=1')).mobile_view_schema, 1);
const subtitleAck = await post(subtitles);
assert.equal(subtitleAck.status, 200);
assert.equal(subtitleAck.body.snapshot_id, subtitles.snapshot_id);
assert.equal((await post(subtitles)).status, 200);
const {randomBytes}=await import('node:crypto');
const token=randomBytes(32).toString('base64url');
migrate('0014_release_credentials.sql');
db.sqlite.prepare("INSERT INTO telemetry_release_credentials(version,edition,fingerprint,run_id,source_sha) VALUES (?,?,?,'1','test')")
  .run(subtitles.app_version,subtitles.package_type,await digest(token));
env.OFFICIAL_TRAFFIC_LIMITER=allow;
for (const [channel, payload] of [['basic', basic], ['sync', subtitles]]) {
  const response = await worker.fetch(new Request('https://api.voxgo.cn/official/v1/telemetry/' + channel, {
    method:'POST',headers:{'content-type':'application/json','CF-Connecting-IP':'192.0.2.1',authorization:'Bearer '+token},
    body:JSON.stringify(payload),
  }),env);
  assert.equal(response.status,200);
  assert.equal((await response.json()).snapshot_id,payload.snapshot_id);
}
const dashboard = await getDashboardStats(db, 7, now + 86400000);
const mobile = dashboard.breakdowns.mobile_view;
assert.equal(mobile.reporting_installs, 1);
assert.equal(mobile.used_installs, 1);
assert.equal(mobile.usage_rate, 100);
const modes = dashboard.breakdowns.subtitle_modes;
assert.equal(dashboard.breakdowns.asr_devices.both_installs, 1);
assert.equal(dashboard.breakdowns.asr_devices.gpu_rate, 100);
assert.equal(dashboard.breakdowns.english_fast_path.enabled_installs, 1);
assert.equal(dashboard.breakdowns.english_fast_path.used_installs, 1);
assert.equal(modes.both_installs, 1);
assert.equal(modes.cinema_adoption_rate, 100);
assert.equal(modes.cinema_subtitle_share, 75);
const funnel = dashboard.breakdowns.first_run_funnel;
assert.equal(funnel.basic.wizard_shown, 1);
assert.equal(funnel.basic.setup_completion_rate, 100);
assert.equal(funnel.full.first_run_setup_saved, 1);
assert.equal(funnel.full.first_subtitle_rate, 100);
const output = JSON.stringify(dashboard);
for (const forbidden of ['install_id', 'daily_id', 'snapshot_id', current.install_id]) {
  assert.equal(output.includes(forbidden), false);
}
assert.equal(db.sqlite.prepare('SELECT COUNT(*) n FROM telemetry_daily').get().n, 2);
process.stdout.write(JSON.stringify({ ack: ack.body, dashboard: dashboard.breakdowns,
  checks: ['populated_0005_to_0006', 'client_63_fields', 'worker_exact_ack', 'duplicate',
    'reversed', 'conflict', 'regression', 'old_writer_preserves', 'aggregate_privacy', 'binds_le_100'] }));
"""


@unittest.skipUnless(os.environ.get('VOXGO_API_ROOT'), 'set VOXGO_API_ROOT for local joint acceptance')
class TelemetryApiContractTests(unittest.TestCase):
    def test_real_client_upgrade_worker_migration_and_ack(self):
        api_root = Path(os.environ['VOXGO_API_ROOT']).resolve()
        with tempfile.TemporaryDirectory() as root:
            day = datetime.now(timezone.utc).date()
            store = AggregateStore(root, APP_VERSION, today=lambda: day, package_type='lite')
            historical = Path(root) / 'shards' / str(uuid.uuid4()) / (str(day) + '.json')
            historical.parent.mkdir(parents=True)
            old_metrics = dict.fromkeys(sorted(METRICS - CLASSIFIED_COUNTERS), 0)
            old_metrics.update(asr_segments=3, asr_segment_duration_samples=3,
                               asr_segment_duration_sum_ms=6000,
                               translation_failed=4, api_translation_failed=4)
            historical.write_text(json.dumps(dict(schema_version=2, date=str(day), metrics=old_metrics)))
            store.snapshots()
            state = store._load()
            entry = state['days'][str(day)]
            for values in [entry['totals'], entry['pending']['metrics'], *entry['seen'].values()]:
                for key in CLASSIFIED_COUNTERS:
                    values.pop(key, None)
            legacy = entry['pending']
            legacy.pop('snapshot_id')
            legacy['snapshot_id'] = hashlib.sha256(json.dumps(
                legacy, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            store._save(state)
            self.assertEqual(store.snapshots(), [legacy])
            collector = LocalAnalytics(root, APP_VERSION, storage_root=Path(root) / 'shards', count_start=False)
            for mode in ('fast', 'balanced', 'accurate', 'custom'):
                collector.asr_segment(2500, True, False, mode)
            for provider in ('google', 'openai_compatible'):
                collector.translation_result(False, 1000, 'api', 'timeout', provider)
            collector.stop()
            collector._thread.join(3)
            self.assertFalse(collector._thread.is_alive())
            current = store.snapshots()[0]
            self.assertEqual(current['revision'], legacy['revision'] + 1)
            self.assertEqual(current['metrics']['asr_segments'], 7)
            self.assertEqual(current['metrics']['api_translation_failed'], 6)
            self.assertEqual(current['metrics']['api_translation_failed_timeout'], 2)
            # Exercise another run of the real client on the same durable identity.
            self.assertTrue(store.acknowledge(current))
            collector = LocalAnalytics(root, APP_VERSION, storage_root=Path(root) / 'shards',
                                       count_start=False, subtitle_modes=True, first_setup_day=str(day),
                                       asr_devices=True, english_setting=lambda: False, mobile_view=True)
            collector.record_mobile_view_connected()
            collector.record_mobile_view_connected()
            collector.record_english_fast_path(True)
            collector.record_english_fast_path(True, True)
            collector.record_english_fast_path(False)
            for device in ('cpu', 'auto', 'cuda', 'cuda'):
                collector.record_asr_device(device)
            for mode in ('classic', 'cinema', 'cinema', 'cinema', 'invalid'):
                collector.record_subtitle_presented(mode)
            collector.stop()
            collector._thread.join(3)
            # The intervening old-format writer uses current.revision + 1.
            coarse = store.snapshots()[0]
            self.assertNotIn("mobile_view_used", coarse)
            self.assertTrue(store.acknowledge(coarse))
            store.language_usage = True
            store.asr_devices = True
            store.english_fast_path = True
            store.mobile_view = True
            subtitles = store.snapshots()[0]
            self.assertIs(subtitles['mobile_view_used'], True)
            self.assertEqual(subtitles['asr_devices'], ['cpu', 'cuda'])
            self.assertEqual(subtitles['english_fast_path'], {'enabled': True, 'used': True})
            self.assertEqual(subtitles['metrics']['first_run_setup_saved'], 1)
            basic_store = BasicStore(Path(root) / 'basic')
            state = basic_store.load()
            basic_store.refresh(state, dict(schema_version=1, date=str(day), daily_id=daily_identity(str(uuid.uuid4()), str(day)),
                app_version=APP_VERSION, package_type='lite', first_run=True, setup_completed=True, full_telemetry=True,
                full_telemetry_source='new_install_default'))
            state['days'][str(day)].update(wizard_shown=True, wizard_dirty=True)
            basic = basic_store.prepare_uploads(state, True)[0]
            result = subprocess.run(['node', '--input-type=module', '-e', NODE_ACCEPTANCE, str(api_root)],
                input=json.dumps(dict(legacy=legacy, current=current, subtitles=subtitles, basic=basic,
                    classifiedKeys=sorted(CLASSIFIED_COUNTERS),
                    now=int(datetime.now(timezone.utc).timestamp() * 1000))),
                text=True, encoding='utf-8', capture_output=True, timeout=30, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            response = json.loads(result.stdout)
            self.assertEqual(response['ack']['snapshot_id'], current['snapshot_id'])
            self.assertFalse(store.acknowledge(legacy))
            self.assertFalse(store.acknowledge(current))
            self.assertTrue(store.acknowledge(subtitles))
            self.assertEqual(store.snapshots(), [])
            self.assertEqual(len(response['checks']), 10)
