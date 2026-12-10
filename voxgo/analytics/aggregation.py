"""Durable consent-only aggregate outbox. Callers hold lock for each sync cycle."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone, timedelta, date
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
import uuid

from .daily_metrics import METRICS, LIMIT, valid_asr_devices, valid_english_fast_path
from .language_usage import usage_map, usage_rows, validate_totals, MAX_COUNT
from . import subtitle_usage

PENDING_SLOTS = ('mobile_pending', 'english_pending', 'device_pending', 'first_run_pending', 'subtitle_pending', 'language_pending', 'pending')


def pending_slot(payload):
    if 'mobile_view_used' in payload:
        return 'mobile_pending'
    if 'english_fast_path' in payload:
        return 'english_pending'
    if 'asr_devices' in payload:
        return 'device_pending'
    if 'first_run_setup_saved' in payload.get('metrics', {}):
        return 'first_run_pending'
    if 'cinema_subtitles_presented' in payload.get('metrics', {}):
        return 'subtitle_pending'
    return 'language_pending' if payload.get('schema_version') == 3 else 'pending'


def utc_today():
    return datetime.now(timezone.utc).date()


class CrossProcessLock:
    """Nonblocking uploader election, supported by Windows and POSIX."""
    def __init__(self, path):
        self.path = Path(path)
        self.file = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.file.seek(0, 2)
                if not self.file.tell():
                    self.file.write(b'0')
                    self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.file.close()
            self.file = None
            return False

    def __exit__(self, *args):
        if self.file is not None:
            if os.name == 'nt':
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
            self.file.close()
            self.file = None


class AggregateStore:
    """Instantiate/use only after explicit consent. Corruption fails closed.

    State and exact pending payload are one atomic transaction. Watermarks remain
    after shard removal so stale shard resurrection cannot count data twice.
    """
    def __init__(self, root, app_version, today=utc_today, package_type=None, language_usage=False,
                 subtitle_modes=None):
        self.root = Path(root)
        self.app_version = app_version
        self.today = today
        if language_usage is not None and type(language_usage) is not bool:
            raise ValueError('invalid language payload mode')
        # None is inspection/pruning before capability negotiation, never a POST.
        self.language_usage = language_usage
        self.subtitle_modes = subtitle_modes
        self.first_run_funnel = None
        self.asr_devices = None
        self.english_fast_path = None
        self.mobile_view = None
        from voxgo.package_info import package_type as current_package_type
        self.package_type = current_package_type() if package_type is None else package_type

    def lock(self):
        return CrossProcessLock(self.root / 'uploader.lock')

    def _read(self, path, limit):
        if path.is_symlink() or path.stat().st_size > limit:
            raise ValueError('invalid analytics state file')
        value = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(value, dict):
            raise ValueError('invalid analytics state')
        return value

    def _load(self):
        path = self.root / 'aggregate.json'
        if not path.exists():
            # An identity marker means state disappeared: never silently restart
            # revisions for an existing installation.
            if (self.root / 'identity.json').exists():
                raise ValueError('aggregate state missing')
            state = {'install_id': str(uuid.uuid4()), 'days': {}}
            self._save(state)
            self._atomic(self.root / 'identity.json', {'install_id': state['install_id']})
            return state
        state = self._read(path, 2 * 1024 * 1024)
        uuid.UUID(state['install_id'])
        marker = self.root / 'identity.json'
        if marker.exists():
            if self._read(marker, 1024).get('install_id') != state['install_id']:
                raise ValueError('installation identity mismatch')
        else:
            self._atomic(marker, {'install_id': state['install_id']})
        if not isinstance(state['days'], dict) or len(state['days']) > 7:
            raise ValueError('invalid daily aggregate')
        for day, entry in state['days'].items():
            date.fromisoformat(day)
            if (not isinstance(entry, dict) or type(entry['revision']) is not int
                    or entry['revision'] < 1 or len(entry['seen']) > 512):
                raise ValueError('invalid aggregate entry')
            self._metrics(entry['totals'])
            if (type(entry.get('language_payload_enabled', False)) is not bool
                    or type(entry.get('language_revision', 0)) is not int
                    or not 0 <= entry.get('language_revision', 0) <= entry['revision']):
                raise ValueError('invalid language revision')
            for metrics in entry['seen'].values():
                self._metrics(metrics)
            if 'subtitle_totals' in entry:
                if not subtitle_usage.valid_counts(entry['subtitle_totals']):
                    raise ValueError('invalid subtitle totals')
                seen = entry['subtitle_seen']
                if not isinstance(seen, dict) or not seen.keys() <= entry['seen'].keys():
                    raise ValueError('invalid subtitle shard watermarks')
                if not all(subtitle_usage.valid_counts(counts) for counts in seen.values()):
                    raise ValueError('invalid subtitle shard counts')
            for field, slot, validate in (('asr_devices', 'device_pending', valid_asr_devices),
                                          ('english_fast_path', 'english_pending', valid_english_fast_path),
                                          ('mobile_view_used', 'mobile_pending', lambda value: type(value) is bool)):
                if field in entry and not validate(entry[field]):
                    raise ValueError(f'invalid aggregate {field}')
                pending = entry.get(slot)
                if pending is not None and (
                        not validate(pending.get(field)) or pending.get('install_id') != state['install_id']
                        or pending.get('date') != day or pending.get('schema_version') not in (2, 3)
                        or not 0 < pending['revision'] <= entry['revision']
                        or self._snapshot_id(pending) != pending.get('snapshot_id')
                        or (pending['revision'] == entry['revision'] and pending[field] != entry[field])):
                    raise ValueError(f'invalid pending {field} snapshot')
            extended = entry.get('first_run_pending') or entry.get('subtitle_pending')
            if extended is not None:
                metrics = extended['metrics']
                presented = {key: metrics.get(key) for key in subtitle_usage.FIELDS}
                if 'first_run_setup_saved' in metrics and (type(metrics['first_run_setup_saved']) is not int
                                                           or metrics['first_run_setup_saved'] != 1
                                                           or entry.get('first_run_setup_saved') is not True):
                    raise ValueError('invalid first-run setup marker')
                coarse = self._metrics({k: v for k, v in metrics.items() if k not in presented and k != 'first_run_setup_saved'})
                if (extended.get('schema_version') not in (2, 3)
                        or extended.get('install_id') != state['install_id'] or extended.get('date') != day
                        or not 0 < extended['revision'] <= entry['revision']
                        or not subtitle_usage.valid_counts(presented)
                        or self._snapshot_id(extended) != extended.get('snapshot_id')):
                    raise ValueError('invalid subtitle pending snapshot')
                if extended['schema_version'] == 3:
                    validate_totals(extended['language_usage'], coarse)
                if (extended['revision'] == entry['revision']
                        and (presented != entry['subtitle_totals'] or coarse != self._metrics(entry['totals']))):
                    raise ValueError('subtitle pending differs from totals')
            validate_totals(entry.get('language_totals', []), self._metrics(entry['totals']))
            language_seen = entry.get('language_seen', {})
            if not isinstance(language_seen, dict) or len(language_seen) > 512:
                raise ValueError('invalid language watermarks')
            for key, rows in language_seen.items():
                if key not in entry['seen']:
                    raise ValueError('missing language shard watermark')
                validate_totals(rows, self._metrics(entry['seen'][key]))
            language_pending = entry.get('language_pending')
            if language_pending is not None:
                if (language_pending.get('schema_version') != 3
                        or language_pending.get('install_id') != state['install_id']
                        or language_pending.get('date') != day
                        or type(language_pending.get('revision')) is not int
                        or language_pending['revision'] > entry['revision']):
                    raise ValueError('invalid language pending')
                validate_totals(language_pending.get('language_usage'), self._metrics(language_pending['metrics']))
                unsigned = {k: v for k, v in language_pending.items() if k != 'snapshot_id'}
                canonical = json.dumps(unsigned, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
                if language_pending.get('snapshot_id') != hashlib.sha256(canonical.encode('ascii')).hexdigest():
                    raise ValueError('invalid language pending hash')
                if language_pending['revision'] == entry['revision']:
                    if (self._metrics(language_pending['metrics']) != self._metrics(entry['totals'])
                            or usage_map(language_pending['language_usage']) != usage_map(entry.get('language_totals', []))):
                        raise ValueError('language pending differs from totals')
            pending = entry.get('pending')
            if pending is not None:
                if (pending['install_id'] != state['install_id'] or pending['date'] != day
                        or pending['revision'] != entry['revision']
                        or self._metrics(pending['metrics']) != self._metrics(entry['totals'])):
                    raise ValueError('invalid pending aggregate')
                unsigned = {key: value for key, value in pending.items() if key != 'snapshot_id'}
                canonical = json.dumps(unsigned, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
                if pending['snapshot_id'] != hashlib.sha256(canonical.encode('ascii')).hexdigest():
                    raise ValueError('invalid pending hash')
        return state

    def _atomic(self, target, value):
        data = json.dumps(value, sort_keys=True, allow_nan=False)
        if len(data.encode('utf-8')) > 2 * 1024 * 1024:
            raise ValueError('aggregate size limit')
        self.root.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile('w', encoding='utf-8', dir=self.root,
                                    prefix='.aggregate-', delete=False) as file:
                temp = Path(file.name)
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, target)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def _save(self, state):
        self._atomic(self.root / 'aggregate.json', state)

    @staticmethod
    def _snapshot_id(payload):
        unsigned = {key: value for key, value in payload.items() if key != 'snapshot_id'}
        canonical = json.dumps(unsigned, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
        return hashlib.sha256(canonical.encode('ascii')).hexdigest()

    def _include_subtitles(self, entry):
        if 'subtitle_totals' not in entry:
            return False
        if self.subtitle_modes is None:
            return entry.get('subtitle_payload_enabled', True)
        return self.subtitle_modes

    def _include_first_run(self, entry):
        if not self._include_subtitles(entry) or not entry.get('first_run_setup_saved'):
            return False
        return entry.get('first_run_payload_enabled', True) if self.first_run_funnel is None else self.first_run_funnel

    def _include_devices(self, entry):
        return 'asr_devices' in entry and (entry.get('device_payload_enabled', True)
                                           if self.asr_devices is None else self.asr_devices)

    def _include_mobile(self, entry):
        return 'mobile_view_used' in entry and (entry.get('mobile_payload_enabled', False)
                                                if self.mobile_view is None else self.mobile_view)

    def _include_english(self, entry):
        return 'english_fast_path' in entry and (entry.get('english_payload_enabled', True)
                                                 if self.english_fast_path is None else self.english_fast_path)

    @staticmethod
    def _metrics(value):
        if not isinstance(value, dict) or set(value) - METRICS:
            raise ValueError('invalid metrics')
        if any(type(v) is not int or not 0 <= v <= LIMIT for v in value.values()):
            raise ValueError('invalid metric value')
        return {key: value.get(key, 0) for key in sorted(METRICS)}

    @property
    def install_id(self):
        return self._load()['install_id']

    def claim_round(self, now, next_attempt, force=False):
        state = self._load()
        if not force and now < state.get('next_attempt', 0):
            return False
        state['next_attempt'] = next_attempt
        self._save(state)
        return True

    def retry_state(self):
        state = self._load()
        return min(7, max(0, int(state.get('failures', 0))))

    def record_retry(self, failures, next_attempt):
        state = self._load()
        state['failures'] = min(7, max(0, failures))
        state['next_attempt'] = next_attempt
        self._save(state)

    def snapshots(self):
        state = self._load()
        today = self.today()
        first = today - timedelta(days=6)
        state['days'] = {day: entry for day, entry in state['days'].items()
                         if first <= date.fromisoformat(day) <= today}
        changed = set()
        # Older v1 baselines have no lifecycle counters. Extend only baselines;
        # an existing pending payload/hash remains exact until new data arrives.
        for entry in state['days'].values():
            entry['totals'] = self._metrics(entry['totals'])
        for path in sorted((self.root / 'shards').glob('*/*.json')):
            try:
                day = date.fromisoformat(path.stem)
                uuid.UUID(path.parent.name)
                if not first <= day <= today:
                    path.unlink(missing_ok=True)
                    continue
                shard = self._read(path, 32768)
                if shard.get('schema_version') not in (1, 2) or shard.get('date') != path.stem:
                    continue
                metrics = self._metrics(shard.get('metrics'))
            except (ValueError, KeyError, OSError, TypeError):
                continue
            entry = state['days'].setdefault(path.stem, {
                'revision': 0, 'totals': dict.fromkeys(sorted(METRICS), 0), 'seen': {}})
            key = path.parent.name
            if key not in entry['seen'] and len(entry['seen']) >= 512:
                continue
            previous = entry['seen'].get(key, dict.fromkeys(METRICS, 0))
            # Counter decreases indicate stale writes; retain high watermarks.
            delta = {name: max(0, metrics[name] - previous.get(name, 0)) for name in METRICS}
            if any(entry['totals'][name] + delta[name] > LIMIT for name in METRICS):
                continue
            for name in METRICS:
                entry['totals'][name] += delta[name]
            entry['seen'][key] = {name: max(metrics[name], previous.get(name, 0)) for name in METRICS}
            devices = shard.get('asr_devices')
            if valid_asr_devices(devices):
                merged = sorted(set(entry.get('asr_devices', ())).union(devices))
                if merged != entry.get('asr_devices'):
                    entry['asr_devices'] = merged
                    changed.add(path.stem)
            mobile = shard.get('mobile_view_used')
            previous_mobile = entry.get('mobile_view_used')
            if type(mobile) is bool and previous_mobile is not True and mobile != previous_mobile:
                entry['mobile_view_used'] = mobile
                changed.add(path.stem)
            english = shard.get('english_fast_path')
            if valid_english_fast_path(english):
                previous_flags = entry.get('english_fast_path', {})
                flags = {key: observed or previous_flags.get(key, False) for key, observed in english.items()}
                if flags != previous_flags:
                    entry['english_fast_path'] = flags
                    changed.add(path.stem)
            # Legacy executables can still read all coarse totals, shards and
            # outbox slots after a patch rollback. Missing counts mean unknown.
            presented = shard.get('subtitle_presentations')
            if subtitle_usage.valid_counts(presented):
                if shard.get('first_run_setup_saved') is True and not entry.get('first_run_setup_saved'):
                    entry['first_run_setup_saved'] = True
                    changed.add(path.stem)
                if 'subtitle_totals' not in entry:
                    entry['subtitle_totals'] = dict.fromkeys(subtitle_usage.FIELDS, 0)
                    entry['subtitle_seen'] = {}
                    changed.add(path.stem)
                watermark = entry['subtitle_seen'].setdefault(key, dict.fromkeys(subtitle_usage.FIELDS, 0))
                for field, count in presented.items():
                    if count > watermark[field]:
                        total = entry['subtitle_totals'][field] + count - watermark[field]
                        entry['subtitle_totals'][field] = min(total, subtitle_usage.MAX_PRESENTATIONS)
                        watermark[field] = count
                        changed.add(path.stem)
            # Keep independent high watermarks so old writers can ignore this
            # extension without either erasing it or counting resurrected shards.
            try:
                incoming = validate_totals(shard.get('language_usage', []), metrics)
            except (ValueError, TypeError, KeyError):
                incoming = {}
            totals = usage_map(entry.get('language_totals', []))
            seen = entry.setdefault('language_seen', {})
            previous_language = usage_map(seen.get(key, []))
            candidate = deepcopy(totals)
            watermark = deepcopy(previous_language)
            language_changed = False
            for direction, amounts in incoming.items():
                old = previous_language.get(direction, {'success': 0, 'failed': 0})
                watermark[direction] = {name: max(amounts[name], old[name]) for name in ('success', 'failed')}
                accumulated = candidate.setdefault(direction, {'success': 0, 'failed': 0})
                for name in ('success', 'failed'):
                    increment = max(0, amounts[name] - old[name])
                    accumulated[name] += increment
                    language_changed |= increment > 0
            if all(max(row.values()) <= MAX_COUNT for row in candidate.values()):
                validate_totals(usage_rows(candidate), entry['totals'])
                entry['language_totals'] = usage_rows(candidate)
                if watermark:
                    seen[key] = usage_rows(watermark)
                if language_changed:
                    changed.add(path.stem)
            if any(delta.values()) or entry['revision'] == 0:
                changed.add(path.stem)
        for day, entry in state['days'].items():
            enabled = (entry.get('language_payload_enabled', False) if self.language_usage is None
                       else self.language_usage)
            if self.language_usage is not None and enabled != entry.get('language_payload_enabled', False):
                changed.add(day)
            # An older executable may have advanced only the coarse revision.
            if enabled and entry.get('language_revision', 0) != entry['revision']:
                changed.add(day)
            include_subtitles = self._include_subtitles(entry)
            include_first_run = self._include_first_run(entry)
            include_devices = self._include_devices(entry)
            include_english = self._include_english(entry)
            if (include_english != entry.get('english_payload_enabled', False)
                    or (include_english and entry.get('english_revision') != entry['revision'])):
                changed.add(day)
            include_mobile = self._include_mobile(entry)
            if (include_mobile != entry.get('mobile_payload_enabled', False)
                    or (include_mobile and entry.get('mobile_revision') != entry['revision'])):
                changed.add(day)
            if entry.get('mobile_pending') and entry['mobile_pending']['revision'] < entry['revision']:
                entry['mobile_pending'] = None
            if entry.get('english_pending') and entry['english_pending']['revision'] < entry['revision']:
                entry['english_pending'] = None
            if (include_devices != entry.get('device_payload_enabled', False)
                    or (include_devices and entry.get('device_revision') != entry['revision'])):
                changed.add(day)
            if entry.get('device_pending') and entry['device_pending']['revision'] < entry['revision']:
                entry['device_pending'] = None
            if (include_first_run != entry.get('first_run_payload_enabled', False)
                    or (include_first_run and entry.get('first_run_revision') != entry['revision'])):
                changed.add(day)
            if entry.get('first_run_pending') and entry['first_run_pending']['revision'] < entry['revision']:
                entry['first_run_pending'] = None
            if (include_subtitles != entry.get('subtitle_payload_enabled', False)
                    or (include_subtitles and entry.get('subtitle_revision') != entry['revision'])):
                changed.add(day)
            if entry.get('subtitle_pending') and entry['subtitle_pending']['revision'] < entry['revision']:
                entry['subtitle_pending'] = None
            pending = entry.get('language_pending')
            if pending and pending['revision'] < entry['revision']:
                entry['language_pending'] = None
        for day in changed:
            entry = state['days'][day]
            entry['revision'] += 1
            enabled = (entry.get('language_payload_enabled', False) if self.language_usage is None
                       else self.language_usage)
            payload = {'schema_version': 3 if enabled else 2, 'install_id': state['install_id'],
                                'date': day, 'revision': entry['revision'],
                                'app_version': self.app_version,
                                'package_type': self.package_type, 'metrics': deepcopy(entry['totals'])}
            if enabled:
                payload['language_usage'] = deepcopy(entry.get('language_totals', []))
            include_subtitles = self._include_subtitles(entry)
            if include_subtitles:
                payload['metrics'].update(entry['subtitle_totals'])
                entry['subtitle_revision'] = entry['revision']
            include_first_run = self._include_first_run(entry)
            if include_first_run:
                payload['metrics']['first_run_setup_saved'] = 1
                entry['first_run_revision'] = entry['revision']
            if entry.get('first_run_setup_saved'):
                entry['first_run_payload_enabled'] = include_first_run
            include_devices = self._include_devices(entry)
            if include_devices:
                payload['asr_devices'] = entry['asr_devices'].copy()
                entry['device_revision'] = entry['revision']
            entry['device_payload_enabled'] = include_devices
            include_english = self._include_english(entry)
            if include_english:
                payload['english_fast_path'] = entry['english_fast_path'].copy()
                entry['english_revision'] = entry['revision']
            if 'english_fast_path' in entry:
                entry['english_payload_enabled'] = include_english
            include_mobile = self._include_mobile(entry)
            if include_mobile:
                payload['mobile_view_used'] = entry['mobile_view_used']
                entry['mobile_revision'] = entry['revision']
            entry['mobile_payload_enabled'] = include_mobile
            payload['snapshot_id'] = self._snapshot_id(payload)
            # Keep new payloads in their own slot so a rollback never posts an
            # unnegotiated field. Existing versions can still read coarse totals.
            slot = pending_slot(payload)
            for name in PENDING_SLOTS:
                entry[name] = payload if name == slot else None
            if 'subtitle_totals' in entry:
                entry['subtitle_payload_enabled'] = include_subtitles
            entry['language_payload_enabled'] = enabled
            if enabled:
                entry['language_revision'] = entry['revision']
        self._save(state)
        return [deepcopy(entry[slot]) for day, entry in sorted(state['days'].items())
                for slot in PENDING_SLOTS if entry.get(slot)]

    def acknowledge(self, payload):
        state = self._load()
        entry = state['days'].get(payload.get('date'))
        slot = pending_slot(payload)
        if entry is None or entry.get(slot) != payload:
            return False
        entry[slot] = None
        self._save(state)
        # Baseline and watermarks intentionally survive successful upload.
        return True
