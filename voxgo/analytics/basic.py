"""Content-free daily installation state, independent of Full consent.

First-run UI milestones are saved before returning to Qt. Network IO and
revision management run on the elected background uploader.
"""
from copy import deepcopy
from datetime import datetime, timezone, timedelta, date
import hashlib
import json
from pathlib import Path
import random
import re
import threading
import time
from types import SimpleNamespace
import uuid

from .aggregation import AggregateStore, CrossProcessLock
from .consent import may_upload
from .debug import AnalyticsDebug
from .uploader import HTTPTransport, parse_config

SOURCES = frozenset(('new_install_pending', 'new_install_default', 'user_enabled',
    'user_disabled', 'migration_allowed', 'migration_denied', 'migration_unknown', 'unknown'))
PACKAGES = frozenset(('lite', 'full', 'full-cuda', 'source', 'unknown'))
FIELDS = frozenset(('schema_version', 'date', 'daily_id', 'revision', 'snapshot_id',
    'app_version', 'package_type', 'first_run', 'setup_completed', 'full_telemetry',
    'full_telemetry_source'))


def valid_snapshot(payload):
    if not isinstance(payload, dict) or set(payload) != FIELDS:
        return False
    try:
        return (type(payload['schema_version']) is int and payload['schema_version'] == 1
            and isinstance(payload['date'], str)
            and date.fromisoformat(payload['date']).isoformat() == payload['date']
            and isinstance(payload['daily_id'], str)
            and re.fullmatch('[a-f0-9]{64}', payload['daily_id']) is not None
            and type(payload['revision']) is int and 0 < payload['revision'] <= 2**53 - 1
            and isinstance(payload['app_version'], str) and len(payload['app_version']) <= 64
            and re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?', payload['app_version']) is not None
            and payload['package_type'] in PACKAGES
            and payload['full_telemetry_source'] in SOURCES
            and all(type(payload[k]) is bool for k in ('first_run', 'setup_completed', 'full_telemetry'))
            and payload['snapshot_id'] == canonical_hash(payload))
    except (ValueError, TypeError, KeyError):
        return False


def canonical_hash(payload):
    unsigned = {key: value for key, value in payload.items() if key != 'snapshot_id'}
    return hashlib.sha256(json.dumps(unsigned, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=True).encode('ascii')).hexdigest()


def daily_identity(seed, day):
    if not isinstance(seed, str) or str(uuid.UUID(seed)) != seed:
        raise ValueError('invalid_basic_seed')
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError('invalid_basic_date')
    # Delimited domain separation, not a hardware identifier or a secret salt.
    return hashlib.sha256(('voxgo-basic-v1\0' + seed + '\0' + day).encode('ascii')).hexdigest()


def read_json(path, limit=1024 * 1024):
    if path.is_symlink() or path.stat().st_size > limit:
        raise ValueError('invalid_basic_file')
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError('invalid_basic_object')
    return value


def installation_state(root, version, package, day):
    """Read persisted settings; never start using an uncommitted random seed."""
    app = read_json(root / 'user_settings.json').get('app')
    if not isinstance(app, dict) or app.get('telemetry_v2_migrated') is not True:
        raise ValueError('basic_migration_required')
    identity = daily_identity(app.get('basic_install_seed'), day)
    first = app.get('basic_first_run_date', '')
    if first and (not isinstance(first, str) or date.fromisoformat(first).isoformat() != first):
        raise ValueError('invalid_first_run_date')
    if type(app.get('setup_completed')) is not bool or package not in PACKAGES:
        raise ValueError('invalid_basic_state')
    authority = root / 'telemetry_consent.json'
    from .migration import validated_consent
    try:
        saved = read_json(authority)
        validated = validated_consent(saved)
        consent = {**app, **validated}
        valid_authority = all(saved.get(key) == value for key, value in validated.items())
        consent['full_telemetry_source'] = (saved.get('full_telemetry_source',
            app.get('full_telemetry_source', 'unknown')) if valid_authority else 'unknown')
    except (OSError, ValueError, TypeError):
        # Full's missing/corrupt authority must never disable independent Basic.
        consent = {**app, **validated_consent({}), 'full_telemetry_source': 'unknown'}
    source = consent.get('full_telemetry_source', 'unknown')
    if source not in SOURCES:
        source = 'unknown'
    epoch = consent.get('telemetry_epoch', '')
    try:
        valid_epoch = isinstance(epoch, str) and str(uuid.UUID(epoch)) == epoch
    except (ValueError, TypeError, AttributeError):
        valid_epoch = False
    full = may_upload(SimpleNamespace(**consent), True) and valid_epoch
    return dict(schema_version=1, date=day, daily_id=identity, app_version=version,
                package_type=package, first_run=first == day,
                setup_completed=app['setup_completed'], full_telemetry=full,
                full_telemetry_source=source)


class BasicStore:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / 'state.json'

    def lock(self):
        return CrossProcessLock(self.root / 'uploader.lock')

    def load(self):
        if not self.path.exists():
            if (self.root / 'initialized').exists():
                raise ValueError('basic_state_missing')
            return dict(days={}, failures=0, next_attempt=0)
        state = read_json(self.path, 65536)
        if not isinstance(state.get('days'), dict) or len(state['days']) > 7:
            raise ValueError('invalid_basic_days')
        if (type(state.get('failures')) is not int or not 0 <= state['failures'] <= 7
                or type(state.get('next_attempt')) not in (int, float)
                or not 0 <= state['next_attempt'] < 10**12):
            raise ValueError('invalid_basic_retry')
        for day, entry in state['days'].items():
            payload = entry['snapshot']
            if (not valid_snapshot(payload) or payload['date'] != day
                    or type(entry.get('pending')) is not bool):
                raise ValueError('invalid_basic_snapshot')
            extended = entry.get('wizard_pending')
            if extended is not None:
                expected = self.wizard_snapshot(entry)
                if extended != expected:
                    raise ValueError('invalid wizard snapshot')
        return state

    def save(self, state):
        # Reuse atomic JSON persistence, not Full's shards/cumulative machinery.
        atomic = AggregateStore(self.root, '0.0.0')
        atomic._atomic(self.path, state)
        if not (self.root / 'initialized').exists():
            atomic._atomic(self.root / 'initialized', {'initialized': True})

    def refresh(self, state, fields, *, today=None):
        day = fields['date']
        today = today or day
        cutoff = (date.fromisoformat(today) - timedelta(days=6)).isoformat()
        state['days'] = {d: e for d, e in state['days'].items() if cutoff <= d <= today}
        entry = state['days'].get(day)
        previous = entry['snapshot'] if entry else None
        fields = dict(fields)
        if previous:
            if previous['daily_id'] != fields['daily_id']:
                raise ValueError('basic_identity_changed')
            fields['first_run'] |= previous['first_run']
            fields['setup_completed'] |= previous['setup_completed']
        old_fields = {k: v for k, v in (previous or {}).items() if k not in ('revision', 'snapshot_id')}
        if old_fields != fields:
            fields['revision'] = previous['revision'] + 1 if previous else 1
            fields['snapshot_id'] = canonical_hash(fields)
            if not valid_snapshot(fields):
                raise ValueError('invalid_basic_snapshot')
            updated = dict(snapshot=fields, pending=True)
            if entry and 'wizard_shown' in entry:
                updated.update(wizard_shown=entry['wizard_shown'], wizard_dirty=True)
            state['days'][day] = updated

    @staticmethod
    def wizard_snapshot(entry):
        payload = dict(entry['snapshot'], schema_version=2, wizard_shown=entry['wizard_shown'])
        payload['snapshot_id'] = canonical_hash(payload)
        return payload

    @staticmethod
    def has_pending(entry):
        return bool(entry['pending'] or entry.get('wizard_dirty') or entry.get('wizard_pending'))

    def prepare_uploads(self, state, supports_wizard):
        uploads = []
        for _, entry in sorted(state['days'].items()):
            if not self.has_pending(entry):
                continue
            if supports_wizard and 'wizard_shown' in entry:
                if entry.pop('wizard_dirty', False) or not entry.get('wizard_pending'):
                    # Reserve this revision in the v1-readable baseline, but leave
                    # the extended envelope in a slot older binaries never POST.
                    baseline = entry['snapshot']
                    baseline['revision'] += 1
                    baseline['snapshot_id'] = canonical_hash(baseline)
                    entry['wizard_pending'] = self.wizard_snapshot(entry)
                    entry['pending'] = False
                uploads.append(entry['wizard_pending'])
            else:
                if entry.pop('wizard_pending', None):
                    baseline = entry['snapshot']
                    baseline['revision'] += 1
                    baseline['snapshot_id'] = canonical_hash(baseline)
                    entry.update(pending=True, wizard_dirty=True)
                if entry['pending']:
                    uploads.append(entry['snapshot'])
        return uploads

    def acknowledge(self, state, payload, result):
        if (not isinstance(result, dict) or result.get('success') is not True
                or result.get('disposition') not in ('stored', 'superseded')
                or type(result.get('revision')) is not int
                or any(result.get(k) != payload[k] for k in ('daily_id', 'date', 'revision', 'snapshot_id'))):
            return False
        entry = state['days'].get(payload['date'])
        if entry and payload.get('schema_version') == 2 and entry.get('wizard_pending') == payload:
            del entry['wizard_pending']
            return True
        if not entry or entry['snapshot'] != payload:
            return False
        entry['pending'] = False
        return True


class BasicTelemetry:
    def __init__(self, root, app_version, transport=None, start=True, clock=time.time,
                 package_type=None, startup_delay=3):
        from voxgo.package_info import package_type as current_package, telemetry_channel
        self.root = Path(root)
        self.version = app_version
        self.package = current_package() if package_type is None else package_type
        self.transport = transport if transport is not None else HTTPTransport.from_package()
        self.clock = clock
        self.store = BasicStore(self.root / 'analytics-basic' / telemetry_channel())
        self.debug = AnalyticsDebug(self.store.root)
        self.stopped = threading.Event()
        self.startup_delay = startup_delay
        self.next_poll = 0
        self.thread = threading.Thread(target=self._run, name='telemetry-basic', daemon=True)
        if start and self.transport is not None:
            self.thread.start()

    def stop(self):
        self.stopped.set()  # Never join a network operation on shutdown.

    def record_first_run(self, stage, app):
        """Persist at most three small milestones without waiting for the uploader lock."""
        if self.transport is None:
            return
        try:
            day = datetime.fromtimestamp(self.clock(), timezone.utc).date().isoformat()
            if (stage not in ('started', 'wizard', 'saved') or app.basic_first_run_date != day
                    or app.telemetry_install_origin != 'new_install'):
                return
            directory = self.store.root / 'first-run'
            path = directory / f'{day}-{stage}.json'
            if path.exists() or (stage == 'started' and app.setup_completed):
                return
            fields = installation_state(self.root, self.version, self.package, day)
            if not fields['first_run'] or (stage == 'saved' and not fields['setup_completed']):
                return
            AggregateStore(directory, self.version)._atomic(path, fields)
        except Exception:
            return  # Readiness telemetry must never interrupt the wizard.

    def _merge_first_run(self, state, today, seed):
        directory = self.store.root / 'first-run'
        if not directory.is_dir():
            return
        cutoff = (date.fromisoformat(today) - timedelta(days=6)).isoformat()
        for path in sorted(directory.glob('*.json')):
            match = re.fullmatch(r'(\d{4}-\d{2}-\d{2})-(started|wizard|saved)\.json', path.name)
            if not match:
                continue
            day, stage = match.groups()
            if day < cutoff:
                path.unlink(missing_ok=True)
                continue
            if day > today:
                continue
            try:
                fields = read_json(path, 4096)
                if (fields.get('date') != day or fields.get('first_run') is not True
                        or fields.get('daily_id') != daily_identity(seed, day)):
                    continue
                candidate = dict(fields, revision=1)
                candidate['snapshot_id'] = canonical_hash(candidate)
                if not valid_snapshot(candidate):
                    continue
            except (OSError, ValueError, TypeError):
                continue
            entry = state['days'].get(day)
            if entry is None:
                self.store.refresh(state, fields, today=today)
            elif stage == 'saved' and fields['setup_completed'] and not entry['snapshot']['setup_completed']:
                values = {k: v for k, v in entry['snapshot'].items() if k not in ('snapshot_id', 'revision')}
                self.store.refresh(state, dict(values, setup_completed=True), today=today)
            entry = state['days'][day]
            shown = stage == 'wizard' or entry.get('wizard_shown', False)
            if entry.get('wizard_shown') != shown:
                entry.update(wizard_shown=shown, wizard_dirty=True)
                entry.pop('wizard_pending', None)

    def _defer(self, state, headers=None, status=None):
        from email.utils import parsedate_to_datetime
        state['failures'] = min(7, state['failures'] + 1)
        delay = min(86400, 900 * 2 ** (state['failures'] - 1))
        if status == 403:
            delay = max(delay, 21600)
        retry = next((v for k, v in (headers or {}).items() if k.lower() == 'retry-after'), None)
        try:
            try:
                delay = max(delay, min(86400, int(retry)))
            except (ValueError, TypeError):
                delay = max(delay, min(86400, parsedate_to_datetime(retry).timestamp() - self.clock()))
        except (ValueError, TypeError, AttributeError, OverflowError):
            pass
        state['next_attempt'] = self.clock() + delay + random.uniform(0, 60)
        self.debug.update(last_result='retry', failure_count=state['failures'],
                          next_retry_at=state['next_attempt'])

    def sync_once(self):
        if self.transport is None or self.stopped.is_set() or self.clock() < self.next_poll:
            return
        self.next_poll = self.clock() + 10
        try:
            with self.store.lock() as acquired:
                if not acquired or self.stopped.is_set():
                    return
                day = datetime.fromtimestamp(self.clock(), timezone.utc).date().isoformat()
                fields = installation_state(self.root, self.version, self.package, day)
                state = self.store.load()
                before = deepcopy(state)
                self.store.refresh(state, fields)
                if (self.store.root / 'first-run').is_dir():
                    seed = read_json(self.root / 'user_settings.json')['app']['basic_install_seed']
                    self._merge_first_run(state, day, seed)
                if state != before:
                    self.store.save(state)
                pending = [e for e in state['days'].values() if self.store.has_pending(e)]
                self.debug.update(outbox_count=len(pending), failure_count=state['failures'],
                                  next_retry_at=state['next_attempt'])
                if not pending or self.clock() < state['next_attempt']:
                    return
                state['next_attempt'] = self.clock() + 900 + random.uniform(0, 60)
                self.store.save(state)  # Crash-safe frequency bound before any IO.
                try:
                    if self.stopped.is_set():
                        return
                    path = '/v1/config?first_run_funnel=1' if any('wizard_shown' in e for e in pending) else '/v1/config'
                    status, headers, config = self.transport('GET', path)
                    self.debug.update(http_status=status, last_result='config_request')
                    if status != 200:
                        self._defer(state, headers, status)
                        return
                    _, _, interval = parse_config(config)
                    if type(config.get('basic_telemetry_enabled')) is not bool:
                        raise ValueError('basic_config_unavailable')
                    state['next_attempt'] = self.clock() + interval + random.uniform(0, 60)
                    if not config['basic_telemetry_enabled']:
                        state['failures'] = 0
                        self.debug.update(last_result='remote_disabled')
                        return
                    support = type(config.get('first_run_funnel_schema')) is int and config['first_run_funnel_schema'] == 1
                    uploads = self.store.prepare_uploads(state, support)
                    self.store.save(state)
                    for payload in uploads:
                        if isinstance(self.transport, HTTPTransport) and not self.transport.accepts_snapshot(payload):
                            continue
                        if self.stopped.is_set():
                            break
                        status, headers, result = self.transport('POST', '/v1/telemetry/basic', payload)
                        self.debug.update(http_status=status)
                        if status != 200 or not self.store.acknowledge(state, payload, result):
                            self._defer(state, headers, status)
                            break
                        state['failures'] = 0
                        self.debug.update(last_result='acknowledged', revision=payload['revision'])
                except Exception:
                    self._defer(state)
                finally:
                    self.store.save(state)
                    self.debug.update(outbox_count=sum(bool(self.store.has_pending(e)) for e in state['days'].values()),
                        failure_count=state['failures'], next_retry_at=state['next_attempt'])
        except Exception:
            self.debug.update(last_result='local_state_error')
            self.next_poll = self.clock() + 60

    def _run(self):
        if self.stopped.wait(self.startup_delay):
            return
        while not self.stopped.is_set():
            self.sync_once()
            self.stopped.wait(10)
