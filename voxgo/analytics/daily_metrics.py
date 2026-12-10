"""One shared collector per process; events never perform disk writes."""
import math
import threading
from copy import deepcopy
from datetime import date
from .language_usage import direction_key, usage_map, usage_rows, MAX_COUNT
from . import subtitle_usage

COUNTERS = {'app_starts', 'sessions', 'session_seconds', 'offline_sessions',
            'api_sessions', 'translation_success', 'translation_failed',
            'clean_exits', 'unclean_starts'}
V1_COUNTERS = COUNTERS.copy()
COUNTERS |= {mode + '_translation_' + result for mode in ('api', 'offline')
             for result in ('success', 'failed')}
ASR_COUNTERS = {'asr_forced_max_duration_splits', 'asr_short_fragment_segments',
                'asr_weak_candidate_drops', 'asr_post_filter_drops',
                'asr_runaway_repetition_blocks', 'asr_segments',
                'asr_segment_duration_sum_ms', 'asr_segment_duration_samples'}
COUNTERS |= ASR_COUNTERS
ASR_MODES = ('fast', 'balanced', 'accurate', 'custom')
ASR_MODE_SUFFIXES = ('segments', 'forced_max_duration_splits', 'short_fragment_segments',
                     'segment_duration_sum_ms', 'segment_duration_samples')
API_FAILURE_REASONS = ('timeout', 'network', 'rate_limit', 'http_error', 'empty_result', 'other')
API_FAILURE_PROVIDERS = ('google', 'openai_compatible')
CLASSIFIED_COUNTERS = {f'asr_{mode}_{suffix}' for mode in ASR_MODES
                       for suffix in ASR_MODE_SUFFIXES}
CLASSIFIED_COUNTERS |= {f'api_translation_failed_{value}'
                        for value in (*API_FAILURE_REASONS, *API_FAILURE_PROVIDERS)}
COUNTERS |= CLASSIFIED_COUNTERS
BUCKETS = ('lt_500', '500_1000', '1000_2000', '2000_5000', 'ge_5000')
LATENCIES = {'asr_latency', 'translation_latency'}
METRICS = COUNTERS | {n + s for n in LATENCIES for s in ('_sum_ms', '_samples')}
V1_METRICS = V1_COUNTERS | {n + s for n in LATENCIES for s in ('_sum_ms', '_samples')}
METRICS |= {n + '_' + bucket for n in LATENCIES for bucket in BUCKETS}
LIMIT = 10 ** 12


def valid_asr_devices(value):
    return value in ([], ["cpu"], ["cuda"], ["cpu", "cuda"])


def valid_english_fast_path(value):
    return (isinstance(value, dict) and value.keys() == {"enabled", "used"}
            and all(type(flag) is bool for flag in value.values())
            and (not value["used"] or value["enabled"]))


class DailyMetrics:
    def __init__(self, store, app_version, package_type='unknown', environment=None,
                 language_usage_allowed=None, subtitle_modes=False, first_setup_day=None, asr_devices=False,
                 english_setting=None, mobile_view=False):
        self.store = store
        self.subtitle_modes = subtitle_modes
        self.asr_devices = asr_devices
        self.english_setting = english_setting
        self.mobile_view = mobile_view
        self.first_setup_day = first_setup_day
        self.language_usage_allowed = language_usage_allowed
        self.app_version = app_version
        self.package_type = package_type
        self.environment = {k: str(v)[:100] for k, v in (environment or {}).items()
                            if k in {'asr_model', 'translation_model', 'compute_backend'}}
        self._lock = threading.RLock()
        self.day = store.today().isoformat()
        self.snapshot = self._load(self.day)
        self._pending = {}

    def _load(self, day):
        data = self.store.load(day)
        metrics = data.get('metrics', {})
        valid = (data.get('schema_version') in (1, 2) and data.get('date') == day
                 and isinstance(metrics, dict))
        clean = {k: v for k, v in metrics.items()
                 if k in METRICS and type(v) is int and 0 <= v <= LIMIT} if valid else {}
        snapshot = {'schema_version': 2, 'date': day, 'app_version': self.app_version,
                'package_type': self.package_type, 'environment': self.environment.copy(),
                'metrics': clean}
        if self.subtitle_modes:
            if day == self.first_setup_day:
                snapshot['first_run_setup_saved'] = True
            counts = data.get('subtitle_presentations') if valid else None
            snapshot['subtitle_presentations'] = (counts.copy() if subtitle_usage.valid_counts(counts)
                                                   else dict.fromkeys(subtitle_usage.FIELDS, 0))
        if self.asr_devices:
            devices = data.get('asr_devices') if valid else None
            snapshot['asr_devices'] = devices.copy() if valid_asr_devices(devices) else []
        if self.english_setting is not None:
            english = data.get('english_fast_path') if valid else None
            if valid_english_fast_path(english):
                snapshot['english_fast_path'] = english.copy()
            if day == self.store.today().isoformat():
                self._mark_english(snapshot, self.english_setting(), False)
        if self.mobile_view:
            used = data.get('mobile_view_used') if valid else None
            if type(used) is bool or day == self.store.today().isoformat():
                snapshot['mobile_view_used'] = used is True
        if valid and 'language_usage' in data:
            try:
                from .language_usage import validate_totals
                validate_totals(data['language_usage'], clean)
                snapshot['language_usage'] = deepcopy(data['language_usage'])
            except (ValueError, TypeError):
                pass  # An invalid extension never reclassifies old totals.
        return snapshot

    def _rollover(self):
        today = self.store.today().isoformat()
        if today == self.day:
            return
        self._pending[self.day] = self.snapshot
        self.day = today
        self.snapshot = self._pending.pop(today, None) or self._load(today)
        for day in sorted(self._pending)[:-self.store.retention_days]:
            del self._pending[day]

    def increment(self, name, value=1):
        if name not in COUNTERS or type(value) is not int or not 0 <= value <= LIMIT:
            return False
        with self._lock:
            self._rollover()
            metrics = self.snapshot['metrics']
            metrics[name] = min(LIMIT, metrics.get(name, 0) + value)
        return True

    @staticmethod
    def _valid_elapsed(elapsed_ms):
        return (type(elapsed_ms) in (int, float) and math.isfinite(elapsed_ms)
                and 0 <= elapsed_ms <= 3600000)

    def _event_snapshot(self, event_day):
        self._rollover()
        if event_day is None or event_day.isoformat() == self.day:
            return self.snapshot
        if not 0 < (date.fromisoformat(self.day) - event_day).days < self.store.retention_days:
            return None
        day = event_day.isoformat()
        if day not in self._pending:
            self._pending[day] = self._load(day)
        return self._pending[day]

    def record_asr_device(self, device, inference_day=None):
        if not self.asr_devices or device not in ("cpu", "cuda"):
            return
        with self._lock:
            snapshot = self._event_snapshot(inference_day)
            if snapshot is not None and device not in snapshot['asr_devices']:
                snapshot['asr_devices'] = sorted([*snapshot['asr_devices'], device])

    @staticmethod
    def _mark_english(snapshot, enabled, used):
        if type(enabled) is bool and type(used) is bool and (enabled or not used):
            flags = snapshot.setdefault('english_fast_path', {'enabled': False, 'used': False})
            flags['enabled'] |= enabled
            flags['used'] |= used

    def record_english_fast_path(self, enabled, used=False, event_day=None):
        if self.english_setting is None:
            return
        with self._lock:
            snapshot = self._event_snapshot(event_day)
            if snapshot is not None:
                self._mark_english(snapshot, enabled, used)

    def record_mobile_view_connected(self, event_day=None):
        if self.mobile_view:
            with self._lock:
                snapshot = self._event_snapshot(event_day)
                if snapshot is not None:
                    snapshot['mobile_view_used'] = True

    def record_subtitle_presented(self, mode, presented_day=None):
        if not self.subtitle_modes or mode not in subtitle_usage.MODES:
            return
        with self._lock:
            snapshot = self._event_snapshot(presented_day)
            if snapshot is None:
                return
            field = f'{mode}_subtitles_presented'
            counts = snapshot['subtitle_presentations']
            counts[field] = min(subtitle_usage.MAX_PRESENTATIONS, counts[field] + 1)

    def _observe_locked(self, prefix, elapsed_ms):
        metrics = self.snapshot['metrics']
        if metrics.get(prefix + '_samples', 0) >= LIMIT:
            return False
        # Bucket original milliseconds, before rounding the accumulated sum.
        bucket = BUCKETS[sum(elapsed_ms >= edge for edge in (500, 1000, 2000, 5000))]
        for suffix, amount in [('_sum_ms', round(elapsed_ms)), ('_samples', 1),
                               ('_' + bucket, 1)]:
            key = prefix + suffix
            metrics[key] = min(LIMIT, metrics.get(key, 0) + amount)
        return True

    def observe(self, name, elapsed_ms):
        prefix = name if name.endswith('_latency') else name + '_latency'
        if prefix not in LATENCIES or not self._valid_elapsed(elapsed_ms):
            return False
        with self._lock:
            self._rollover()
            return self._observe_locked(prefix, elapsed_ms)

    def asr_segment(self, duration_ms, forced=False, short=False, mode=None):
        """Record one admitted capture segment atomically, before any merging."""
        if (not self._valid_elapsed(duration_ms) or type(forced) is not bool
                or type(short) is not bool):
            return False
        with self._lock:
            self._rollover()
            metrics = self.snapshot['metrics']
            amounts = {'asr_segments': 1, 'asr_segment_duration_samples': 1,
                       'asr_segment_duration_sum_ms': round(duration_ms)}
            if forced:
                amounts['asr_forced_max_duration_splits'] = 1
            if short:
                amounts['asr_short_fragment_segments'] = 1
            # An absent/unknown label stays unclassified, including old shards.
            if mode in ASR_MODES:
                amounts.update({f'asr_{mode}_{key[4:]}': value
                                for key, value in tuple(amounts.items())})
            for key, amount in amounts.items():
                metrics[key] = min(LIMIT, metrics.get(key, 0) + amount)
        return True

    def translation_result(self, success, elapsed_ms=None, mode=None,
                           failure_reason=None, provider=None, source_lang='', target_lang='',
                           usage_mode=None):
        """Apply one result as a single day/lock transaction, or drop it whole."""
        if type(success) is not bool or mode not in (None, 'api', 'offline'):
            return False
        with self._lock:
            self._rollover()
            metrics = self.snapshot['metrics']
            result = 'translation_success' if success else 'translation_failed'
            if metrics.get(result, 0) >= LIMIT:
                return False
            metrics[result] = metrics.get(result, 0) + 1
            if mode is not None:
                key = mode + '_' + result
                metrics[key] = min(LIMIT, metrics.get(key, 0) + 1)
            if not success and mode == 'api':
                reason = failure_reason if failure_reason in API_FAILURE_REASONS else 'other'
                keys = ['api_translation_failed_' + reason]
                if provider in API_FAILURE_PROVIDERS:
                    keys.append('api_translation_failed_' + provider)
                for key in keys:
                    metrics[key] = min(LIMIT, metrics.get(key, 0) + 1)
            if self._valid_elapsed(elapsed_ms):
                self._observe_locked('translation_latency', elapsed_ms)
            language_mode = usage_mode or mode or 'unknown'
            compatible_mode = (language_mode == mode if mode in ('api', 'offline')
                               else language_mode in ('cache', 'unknown'))
            key = direction_key(source_lang, target_lang, language_mode) if compatible_mode else None
            try:
                allowed = self.language_usage_allowed is None or self.language_usage_allowed()
            except Exception:
                allowed = False
            if key and allowed:
                usage = usage_map(self.snapshot.get('language_usage', []))
                counts = usage.setdefault(key, {'success': 0, 'failed': 0})
                name = 'success' if success else 'failed'
                counts[name] = min(MAX_COUNT, counts[name] + 1)
                self.snapshot['language_usage'] = usage_rows(usage)
        return True

    def flush(self):
        with self._lock:
            self._rollover()
            for day, snapshot in list(self._pending.items()):
                if self.store.save(day, snapshot):
                    del self._pending[day]
            return self.store.save(self.day, self.snapshot) and not self._pending

    def snapshot_copy(self):
        with self._lock:
            return deepcopy(self.snapshot)
