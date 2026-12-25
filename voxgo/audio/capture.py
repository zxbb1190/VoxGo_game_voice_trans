"""
音频捕获模块
使用 WASAPI Loopback 捕获系统音频输出
"""

import queue
import threading
import time
import wave
import weakref
from dataclasses import dataclass, field
from typing import Optional, Callable

import numpy as np
import webrtcvad
try:
    import pyaudiowpatch as pyaudio
    HAS_WASAPI_LOOPBACK = True
except ImportError:
    import pyaudio
    HAS_WASAPI_LOOPBACK = False
from loguru import logger


LATENCY_MODE_FAST = "fast"
LATENCY_MODE_BALANCED = "balanced"
LATENCY_MODE_ACCURATE = "accurate"
LATENCY_MODE_CUSTOM = "custom"
LATENCY_MODES = {LATENCY_MODE_FAST, LATENCY_MODE_BALANCED, LATENCY_MODE_ACCURATE, LATENCY_MODE_CUSTOM}
SAFE_MAX_SPEECH_THRESHOLD_DBFS = -30.0
LATENCY_PRESET_MATCH_KEYS = (
    "chunk_duration_ms",
    "speech_threshold_blocks",
    "silence_limit_blocks",
    "max_buffer_blocks",
    "max_speech_seconds",
    "pre_roll_ms",
    "speech_idle_timeout_ms",
)
DEFAULT_AUDIO_QUEUE_MAX_BLOCKS = 5
# PortAudio's Windows/WASAPI host APIs are process-global. Initializing or
# tearing down a second PyAudio instance while another thread enumerates or
# opens a stream can corrupt native state. Keep every lifecycle call under one
# reentrant lock; never hold it while processing speech on the UI thread.
PORTAUDIO_LIFECYCLE_LOCK = threading.RLock()
_ACTIVE_LEVEL_MONITORS = weakref.WeakSet()
_LEVEL_MONITOR_REGISTRY_LOCK = threading.Lock()
_AUDIO_REINITIALIZING = False


class AudioRecoveryInProgress(RuntimeError):
    """An audio-test stream cannot open during device re-enumeration."""


def stop_active_audio_monitors():
    """Stop audio-test streams before PortAudio is re-initialized for recovery."""
    global _AUDIO_REINITIALIZING
    with _LEVEL_MONITOR_REGISTRY_LOCK:
        _AUDIO_REINITIALIZING = True
        monitors = list(_ACTIVE_LEVEL_MONITORS)
    try:
        for monitor in monitors:
            monitor.stop(for_recovery=True)
    except Exception:
        finish_audio_reinitialization()
        raise


def finish_audio_reinitialization():
    global _AUDIO_REINITIALIZING
    with _LEVEL_MONITOR_REGISTRY_LOCK:
        _AUDIO_REINITIALIZING = False

AUDIO_LATENCY_PRESETS = {
    LATENCY_MODE_FAST: {
        "chunk_duration_ms": 120,
        "speech_threshold_blocks": 2,
        "silence_limit_blocks": 3,
        "max_buffer_blocks": 100,
        "max_speech_seconds": 3.0,
        "pre_roll_ms": 300,
        "speech_idle_timeout_ms": 350,
        "min_segment_seconds": 0.30,
        "min_segment_peak_margin_db": 1.0,
    },
    LATENCY_MODE_BALANCED: {
        "chunk_duration_ms": 200,
        "speech_threshold_blocks": 2,
        "silence_limit_blocks": 3,
        "max_buffer_blocks": 120,
        "max_speech_seconds": 4.5,
        "pre_roll_ms": 450,
        "speech_idle_timeout_ms": 450,
        "min_segment_seconds": 0.35,
        "min_segment_peak_margin_db": 1.5,
    },
    LATENCY_MODE_ACCURATE: {
        "chunk_duration_ms": 300,
        "speech_threshold_blocks": 2,
        "silence_limit_blocks": 5,
        "max_buffer_blocks": 120,
        "max_speech_seconds": 8.0,
        "pre_roll_ms": 600,
        "speech_idle_timeout_ms": 900,
        "min_segment_seconds": 0.45,
        "min_segment_peak_margin_db": 2.0,
    },
}

ENGLISH_AUDIO_LATENCY_BIAS = {
    LATENCY_MODE_FAST: {
        "speech_idle_timeout_ms": 280,
        "max_speech_seconds": 2.5,
        "pre_roll_ms": 250,
    },
    LATENCY_MODE_BALANCED: {
        "speech_idle_timeout_ms": 400,
        "max_speech_seconds": 4.0,
        "pre_roll_ms": 350,
    },
}


def normalize_latency_mode(value: str) -> str:
    normalized = (value or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "": LATENCY_MODE_BALANCED,
        "default": LATENCY_MODE_BALANCED,
        "normal": LATENCY_MODE_BALANCED,
        "standard": LATENCY_MODE_BALANCED,
        "balanced": LATENCY_MODE_BALANCED,
        "balance": LATENCY_MODE_BALANCED,
        "均衡": LATENCY_MODE_BALANCED,
        "平衡": LATENCY_MODE_BALANCED,
        "fast": LATENCY_MODE_FAST,
        "quick": LATENCY_MODE_FAST,
        "speed": LATENCY_MODE_FAST,
        "ultra": LATENCY_MODE_FAST,
        "极速": LATENCY_MODE_FAST,
        "極速": LATENCY_MODE_FAST,
        "低延迟": LATENCY_MODE_FAST,
        "低延時": LATENCY_MODE_FAST,
        "low": LATENCY_MODE_FAST,
        "low_latency": LATENCY_MODE_FAST,
        "accurate": LATENCY_MODE_ACCURATE,
        "accuracy": LATENCY_MODE_ACCURATE,
        "quality": LATENCY_MODE_ACCURATE,
        "precise": LATENCY_MODE_ACCURATE,
        "准确": LATENCY_MODE_ACCURATE,
        "準確": LATENCY_MODE_ACCURATE,
        "高准确": LATENCY_MODE_ACCURATE,
        "高準確": LATENCY_MODE_ACCURATE,
        "custom": LATENCY_MODE_CUSTOM,
        "manual": LATENCY_MODE_CUSTOM,
        "自定义": LATENCY_MODE_CUSTOM,
        "自定義": LATENCY_MODE_CUSTOM,
    }
    return aliases.get(normalized, normalized if normalized in LATENCY_MODES else LATENCY_MODE_BALANCED)


def _values_match(left, right) -> bool:
    try:
        return abs(float(left) - float(right)) < 0.001
    except Exception:
        return left == right


def infer_latency_mode(config) -> str:
    """Infer whether existing tuning matches a built-in latency preset."""
    configured_raw = getattr(config, "latency_mode", "")
    configured = normalize_latency_mode(configured_raw)
    if configured_raw and configured in LATENCY_MODES:
        return configured
    for mode, preset in AUDIO_LATENCY_PRESETS.items():
        if all(_values_match(getattr(config, key, None), preset[key]) for key in LATENCY_PRESET_MATCH_KEYS):
            return mode
    return LATENCY_MODE_CUSTOM


def apply_audio_latency_preset(config) -> str:
    """Apply built-in latency tuning in-place and return the normalized mode."""
    mode = normalize_latency_mode(getattr(config, "latency_mode", LATENCY_MODE_BALANCED))
    setattr(config, "latency_mode", mode)
    preset = AUDIO_LATENCY_PRESETS.get(mode)
    if not preset:
        return mode
    for key, value in preset.items():
        if hasattr(config, key):
            setattr(config, key, value)
    return mode


def apply_english_realtime_latency_bias(config, latency_mode: str = "") -> bool:
    """Use shorter English-source timing without changing speech capture gates."""
    mode = normalize_latency_mode(latency_mode or getattr(config, "latency_mode", LATENCY_MODE_BALANCED))
    bias = ENGLISH_AUDIO_LATENCY_BIAS.get(mode)
    if not bias:
        return False
    for key, value in bias.items():
        if hasattr(config, key):
            setattr(config, key, value)
    return True


apply_english_audio_latency_bias = apply_english_realtime_latency_bias


@dataclass
class AudioConfig:
    latency_mode: str = LATENCY_MODE_FAST
    sample_rate: int = 16000
    channels: int = 1
    chunk_duration_ms: int = 120
    vad_aggressiveness: int = 2
    silence_threshold: float = -40.0
    speech_threshold_blocks: int = 2
    silence_limit_blocks: int = 3
    max_buffer_blocks: int = 100
    max_speech_seconds: float = 3.0
    pre_roll_ms: int = 300
    speech_idle_timeout_ms: int = 350
    soft_silence_margin_db: float = 10.0
    soft_silence_gate_margin_db: float = 5.0
    noise_calibration_seconds: float = 2.0
    noise_margin_db: float = 7.0
    min_speech_threshold: float = -45.0
    max_speech_threshold: float = SAFE_MAX_SPEECH_THRESHOLD_DBFS
    min_segment_seconds: float = 0.30
    min_segment_peak_margin_db: float = 1.0
    input_device_index: Optional[int] = None
    input_device_name: str = ""
    input_device_id: str = ""
    source_mode: str = "system"
    process_path: str = ""
    process_id: int = 0
    process_started: int = 0
    audio_queue_max_blocks: int = DEFAULT_AUDIO_QUEUE_MAX_BLOCKS
    format: int = pyaudio.paInt16
    initial_noise_floor_dbfs: Optional[float] = None
    initial_energy_threshold_dbfs: Optional[float] = None


@dataclass
class SpeechSegment:
    audio_data: bytes
    sample_rate: int
    duration_seconds: float
    voice_duration_seconds: float
    block_count: int
    voice_blocks: int
    peak_rms_dbfs: float
    energy_threshold_dbfs: float
    noise_floor_dbfs: Optional[float]
    reason: str
    vad_voice_blocks: int = 0
    energy_voice_blocks: int = 0
    vad_confidence: float = 0.0
    activity_source: str = ""
    # Fixed at capture emission, before callbacks or analytics queues can lag.
    latency_mode: str = ""
    # Monotonic arrival time of the last capture window classified as speech.
    voice_end_monotonic: float = 0.0
    # Count only observed trailing PCM, never queue lag, idle time or pre-roll.
    confirmed_silence_seconds: float = 0.0
    game_window: tuple = field(default=(), repr=False, compare=False)
    # Opaque identity shared only by cumulative snapshots of one utterance.
    window: object = field(default=None, repr=False, compare=False)
    partial: bool = False


def _device_name(info) -> str:
    return str(info.get("name", "") or "").strip()


def _normalize_device_name(name: str) -> str:
    return (name or "").strip().casefold()


def _is_loopback_info(info, is_loopback=False) -> bool:
    return bool(is_loopback or info.get("isLoopbackDevice"))


def stable_device_id(info, is_loopback=False) -> str:
    """Return a stable-ish device identity that does not depend on list position."""
    device_type = "loopback" if _is_loopback_info(info, is_loopback) else "input"
    host_api = info.get("hostApi", "")
    name = _normalize_device_name(_device_name(info))
    return f"{device_type}:{host_api}:{name}"


def calculate_rms_dbfs(audio_np: np.ndarray) -> float:
    """Calculate RMS in dBFS for int16 PCM samples."""
    if len(audio_np) == 0:
        return -120.0
    normalized = audio_np.astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(normalized ** 2)))
    return 20 * np.log10(max(rms, 1e-10))


def _float_or_default(value, default: float) -> float:
    return float(default if value is None else value)


def should_drop_speech_segment(segment: SpeechSegment, config: AudioConfig) -> str:
    """Return a human-readable drop reason for obvious non-speech triggers."""
    if not segment or not getattr(segment, "audio_data", b""):
        return "空音频片段"

    has_capture_metadata = bool(getattr(segment, "block_count", 0) or getattr(segment, "voice_blocks", 0))
    if not has_capture_metadata:
        return ""

    try:
        min_seconds = max(0.0, float(getattr(config, "min_segment_seconds", 0.45) or 0.0))
    except Exception:
        min_seconds = 0.45
    voice_seconds = float(getattr(segment, "voice_duration_seconds", 0.0) or 0.0)
    if voice_seconds <= 0:
        voice_seconds = float(getattr(segment, "duration_seconds", 0.0) or 0.0)
    if min_seconds > 0 and voice_seconds < min_seconds:
        return f"语音活跃时长 {voice_seconds:.2f}s < {min_seconds:.2f}s"

    try:
        min_peak_margin = max(0.0, float(getattr(config, "min_segment_peak_margin_db", 2.0) or 0.0))
    except Exception:
        min_peak_margin = 2.0
    peak_margin = float(getattr(segment, "peak_rms_dbfs", -120.0)) - float(
        getattr(segment, "energy_threshold_dbfs", -120.0)
    )
    if min_peak_margin > 0 and peak_margin < min_peak_margin:
        return f"峰值余量 {peak_margin:.1f} dB < {min_peak_margin:.1f} dB"

    return ""


def _acquire_portaudio_for_probe(cancel_event=None):
    if cancel_event is None:
        PORTAUDIO_LIFECYCLE_LOCK.acquire()
        return True
    while not cancel_event.is_set():
        if PORTAUDIO_LIFECYCLE_LOCK.acquire(timeout=0.1):
            if cancel_event.is_set():
                PORTAUDIO_LIFECYCLE_LOCK.release()
                return False
            return True
    return False


def list_input_devices(cancel_event=None):
    """Return system-audio loopback devices first, then normal inputs."""
    if not _acquire_portaudio_for_probe(cancel_event):
        return []
    try:
        return _list_input_devices_locked()
    finally:
        PORTAUDIO_LIFECYCLE_LOCK.release()


def _list_input_devices_locked():
    audio = pyaudio.PyAudio()
    devices = []
    seen_indexes = set()

    def append_device(info, is_loopback=False):
        index = int(info.get("index"))
        if index in seen_indexes:
            return
        channels = int(info.get("maxInputChannels", 0) or 0)
        if channels <= 0:
            return
        seen_indexes.add(index)
        devices.append({
            "index": index,
            "name": info.get("name", ""),
            "device_id": stable_device_id(info, is_loopback),
            "host_api": int(info.get("hostApi", -1)),
            "channels": channels,
            "sample_rate": int(float(info.get("defaultSampleRate", 0) or 0)),
            "is_loopback": bool(is_loopback or info.get("isLoopbackDevice")),
        })

    try:
        if HAS_WASAPI_LOOPBACK and hasattr(audio, "get_loopback_device_info_generator"):
            for info in audio.get_loopback_device_info_generator():
                append_device(info, is_loopback=True)

        for index in range(audio.get_device_count()):
            info = audio.get_device_info_by_index(index)
            append_device(info)
    finally:
        audio.terminate()
    return devices


def default_loopback_device_id(cancel_event=None) -> str:
    """Read the current Windows default output on a worker thread."""
    if not HAS_WASAPI_LOOPBACK:
        return ""
    if not _acquire_portaudio_for_probe(cancel_event):
        return ""
    try:
        audio = pyaudio.PyAudio()
        try:
            if hasattr(audio, "get_default_wasapi_loopback"):
                info = audio.get_default_wasapi_loopback()
                return stable_device_id(info, is_loopback=True)
        finally:
            audio.terminate()
    finally:
        PORTAUDIO_LIFECYCLE_LOCK.release()
    return ""


class AudioLevelMonitor:
    """Lightweight live level monitor for setup and diagnostics."""

    def __init__(self, config: AudioConfig = None, on_level: Optional[Callable[[dict], None]] = None):
        self.config = config or AudioConfig()
        self._on_level = on_level
        self._selector: Optional[SystemAudioCapture] = None
        self._stream: Optional[pyaudio.Stream] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._stop_lock = threading.RLock()
        self._stream_channels = 1
        self._sample_rate = self.config.sample_rate
        self.selected_device = None
        self.peak_dbfs = -120.0

    def start(self):
        with _LEVEL_MONITOR_REGISTRY_LOCK:
            if _AUDIO_REINITIALIZING:
                raise AudioRecoveryInProgress()
            _ACTIVE_LEVEL_MONITORS.add(self)
        with self._stop_lock:
            if self._running:
                return
            try:
                self._selector = SystemAudioCapture(self.config)
                with PORTAUDIO_LIFECYCLE_LOCK:
                    device_index = self._selector.find_loopback_device()
                    if device_index is None:
                        raise RuntimeError("未找到可用的音频输入设备")

                    self._stream_channels = self._selector._stream_channels
                    self._sample_rate = self._selector._capture_sample_rate
                    self.selected_device = self._selector.selected_device
                    frames_per_buffer = max(256, int(self._sample_rate * 0.05))
                    self._stream = self._selector._audio.open(
                        format=self.config.format,
                        channels=self._stream_channels,
                        rate=self._sample_rate,
                        input=True,
                        input_device_index=device_index,
                        frames_per_buffer=frames_per_buffer,
                    )
                self._running = True
                self._thread = threading.Thread(target=self._read_loop, name="audio-level-monitor", daemon=True)
                self._thread.start()
                logger.info("音频测试已启动: {}Hz/{}ch", self._sample_rate, self._stream_channels)
            except Exception:
                self.stop()
                raise

    def stop(self, for_recovery=False):
        with self._stop_lock:
            was_active = self._running or self._stream is not None or self._selector is not None
            self._running = False
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.5)
                if self._thread.is_alive():
                    raise RuntimeError("audio level monitor read did not stop")
            self._thread = None
            with PORTAUDIO_LIFECYCLE_LOCK:
                if self._stream:
                    try:
                        self._stream.stop_stream()
                    except Exception:
                        pass
                    try:
                        self._stream.close()
                    except Exception:
                        pass
                    self._stream = None
                if self._selector:
                    try:
                        self._selector._audio.terminate()
                    except Exception:
                        pass
                    self._selector = None
            with _LEVEL_MONITOR_REGISTRY_LOCK:
                _ACTIVE_LEVEL_MONITORS.discard(self)
            if for_recovery and was_active and self._on_level:
                self._on_level({"recovery": True, "monitor_token": id(self)})
            logger.info("音频测试已停止")

    def _read_loop(self):
        frames_per_buffer = max(256, int(self._sample_rate * 0.05))
        while self._running and self._stream:
            try:
                data = self._stream.read(frames_per_buffer, exception_on_overflow=False)
                samples = np.frombuffer(data, dtype=np.int16)
                if self._stream_channels > 1:
                    try:
                        samples = samples.reshape(-1, self._stream_channels).mean(axis=1).astype(np.int16)
                    except ValueError:
                        pass
                rms = calculate_rms_dbfs(samples)
                self.peak_dbfs = max(self.peak_dbfs, rms)
                detected = rms > float(getattr(self.config, "silence_threshold", -40.0) or -40.0)
                payload = {
                    "rms_dbfs": rms,
                    "peak_dbfs": self.peak_dbfs,
                    "detected": detected,
                    "sample_rate": self._sample_rate,
                    "channels": self._stream_channels,
                    "device": self.selected_device,
                }
                if self._on_level:
                    self._on_level(payload)
            except Exception as e:
                if self._running and self._on_level:
                    self._on_level({"error": str(e), "device": self.selected_device})
                break
        self._running = False


def audio_source_signature(config):
    return tuple(getattr(config, key, default) for key, default in (
        ("source_mode", "system"), ("process_path", ""), ("process_id", 0), ("process_started", 0),
        ("input_device_id", ""), ("input_device_index", None), ("input_device_name", ""),
    ))


class SystemAudioCapture:
    """WASAPI Loopback 音频捕获"""

    def __init__(self, config: AudioConfig = None, *, initialize_portaudio: bool = True):
        self.config = config or AudioConfig()
        self._audio = None
        with PORTAUDIO_LIFECYCLE_LOCK:
            if initialize_portaudio:
                self._audio = pyaudio.PyAudio()
        self.last_level_dbfs = -120.0
        self.last_level_at = 0.0
        self._stream: Optional[pyaudio.Stream] = None
        self._running = False
        self._capture_fault = None
        self._audio_queue_max_blocks = max(
            1,
            min(50, int(getattr(self.config, "audio_queue_max_blocks", DEFAULT_AUDIO_QUEUE_MAX_BLOCKS) or DEFAULT_AUDIO_QUEUE_MAX_BLOCKS)),
        )
        self._discard_before = 0.0
        self._audio_queue = queue.Queue(maxsize=self._audio_queue_max_blocks)
        self._dropped_audio_queue_blocks = 0
        self._last_audio_queue_drop_log_at = 0.0
        self._on_speech_callback: Optional[Callable] = None
        self._opening_turn = True
        self._between_turn_samples = 0
        self._speech_buffer = []
        self._speech_buffer_samples = 0
        self._speech_voice_samples = 0
        self._speech_voice_blocks = 0
        self._speech_vad_voice_blocks = 0
        self._speech_energy_voice_blocks = 0
        self._speech_peak_rms = None
        self._last_tail_silence_reason = ""
        self._stream_channels = max(1, self.config.channels)
        self._capture_sample_rate = self.config.sample_rate
        self.selected_device = None
        self._silence_counter = 0
        self._inactive_peak_rms = None
        self._speech_threshold = self.config.speech_threshold_blocks
        self._silence_limit = self.config.silence_limit_blocks
        configured_min_speech_threshold = _float_or_default(self.config.min_speech_threshold, -45.0)
        configured_max_speech_threshold = _float_or_default(
            self.config.max_speech_threshold,
            SAFE_MAX_SPEECH_THRESHOLD_DBFS,
        )
        if configured_min_speech_threshold > configured_max_speech_threshold:
            configured_min_speech_threshold, configured_max_speech_threshold = (
                configured_max_speech_threshold,
                configured_min_speech_threshold,
            )
        self._max_speech_threshold = min(
            configured_max_speech_threshold,
            SAFE_MAX_SPEECH_THRESHOLD_DBFS,
        )
        self._min_speech_threshold = min(configured_min_speech_threshold, self._max_speech_threshold)
        if configured_max_speech_threshold > self._max_speech_threshold + 0.1:
            logger.info(
                "语音门限上限已收紧: configured={:.1f} dBFS, effective={:.1f} dBFS",
                configured_max_speech_threshold,
                self._max_speech_threshold,
            )
        self._static_energy_threshold = self._clamp_threshold(
            _float_or_default(self.config.silence_threshold, -40.0)
        )
        self._energy_threshold = self._static_energy_threshold
        self._noise_calibration_seconds = max(
            0.0,
            _float_or_default(self.config.noise_calibration_seconds, 0.0),
        )
        self._noise_margin_db = _float_or_default(self.config.noise_margin_db, 7.0)
        self._noise_rms_values = []
        self._noise_samples = 0
        self._noise_floor = None
        self._noise_calibrated = self._noise_calibration_seconds <= 0
        initial_gate = getattr(self.config, "initial_energy_threshold_dbfs", None)
        initial_floor = getattr(self.config, "initial_noise_floor_dbfs", None)
        if initial_gate is not None:
            try:
                requested_gate = float(initial_gate)
                self._energy_threshold = self._clamp_threshold(requested_gate)
                self._noise_floor = float(initial_floor) if initial_floor is not None else None
                self._noise_calibrated = True
                gate_note = ""
                if requested_gate > self._energy_threshold + 0.1:
                    gate_note = f" (从 {requested_gate:.1f} dBFS 收紧)"
                logger.info(
                    "沿用上次背景噪声门限: noise_floor={}, speech_threshold={:.1f} dBFS{}",
                    f"{self._noise_floor:.1f} dBFS" if self._noise_floor is not None else "unknown",
                    self._energy_threshold,
                    gate_note,
                )
            except Exception:
                pass
        self._max_buffer_blocks = self.config.max_buffer_blocks
        self._max_speech_seconds = float(self.config.max_speech_seconds or 0)
        strategy = getattr(self.config, "speech_strategy", "")
        self._adaptive_limit = {"english_incremental": 3.36, "english_adaptive_short": 3.6,
                                "english_adaptive": 5.0}.get(strategy)
        self._incremental = strategy == "english_incremental"
        self._game_cut = None
        self._game_bytes = 0
        if self._incremental and getattr(self.config, "game_scene", "general") != "general":
            from voxgo.game.boundaries import BoundaryState
            self._game_cut = BoundaryState()
            self._adaptive_limit = 2.76
        self._window = None
        self._checkpoint = 0
        self._probe_debt_seconds = 0.0
        self._pre_roll_ms = max(0.0, _float_or_default(getattr(self.config, "pre_roll_ms", 600), 600.0))
        self._speech_idle_timeout_ms = max(
            0.0,
            _float_or_default(getattr(self.config, "speech_idle_timeout_ms", 900), 900.0),
        )
        self._soft_silence_margin_db = max(
            0.0,
            _float_or_default(getattr(self.config, "soft_silence_margin_db", 10.0), 10.0),
        )
        self._soft_silence_gate_margin_db = max(
            0.0,
            _float_or_default(getattr(self.config, "soft_silence_gate_margin_db", 5.0), 5.0),
        )
        self._pre_roll_buffer = []
        self._pre_roll_samples = 0
        self._last_audio_activity_at = None
        aggressiveness = max(0, min(3, int(getattr(self.config, "vad_aggressiveness", 2) or 2)))
        self._vad = webrtcvad.Vad(aggressiveness)
        self._vad_sample_rate = 16000

    def find_loopback_device(self, allow_fallback: bool = False) -> Optional[int]:
        """Find the configured or most likely system-audio input device."""
        with PORTAUDIO_LIFECYCLE_LOCK:
            return self._find_loopback_device_locked(allow_fallback)

    def _find_loopback_device_locked(self, allow_fallback: bool = False) -> Optional[int]:
        configured = self._configured_device_candidates()
        if configured:
            selected = self._first_usable_device(configured)
            if selected is not None:
                return selected
            if not allow_fallback:
                logger.error("已选择的音频设备不可用，已停止自动切换到其他设备")
                return None
            logger.warning("已选择的音频设备不可用，尝试系统默认音频设备")
        elif self._has_configured_device() and not allow_fallback:
            logger.error("已选择的音频设备未找到，已停止自动切换到其他设备")
            return None

        candidates = self._auto_device_candidates()
        selected = self._first_usable_device(candidates)
        if selected is not None:
            return selected

        logger.error("未找到可用音频输入设备")
        return None

    def _has_configured_device(self) -> bool:
        return (
            getattr(self.config, "input_device_index", None) is not None
            or bool((getattr(self.config, "input_device_name", "") or "").strip())
            or bool((getattr(self.config, "input_device_id", "") or "").strip())
        )

    def _default_loopback_candidates(self):
        if not HAS_WASAPI_LOOPBACK:
            return []
        candidates = []

        if hasattr(self._audio, "get_default_wasapi_loopback"):
            try:
                info = self._audio.get_default_wasapi_loopback()
                candidates.append((int(info["index"]), info))
            except Exception as e:
                logger.debug("默认 WASAPI loopback 获取失败: {}", e)

        try:
            wasapi_info = self._audio.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_output_index = wasapi_info.get("defaultOutputDevice")
            if default_output_index is not None and default_output_index >= 0:
                output_info = self._audio.get_device_info_by_index(default_output_index)
                if output_info.get("isLoopbackDevice"):
                    candidates.append((int(output_info["index"]), output_info))
                elif hasattr(self._audio, "get_loopback_device_info_generator"):
                    output_name = output_info.get("name", "")
                    for loopback in self._audio.get_loopback_device_info_generator():
                        if output_name and output_name in loopback.get("name", ""):
                            candidates.append((int(loopback["index"]), loopback))
                            break
        except Exception as e:
            logger.debug("默认输出设备 loopback 匹配失败: {}", e)

        unique = []
        seen = set()
        for index, info in candidates:
            if index not in seen:
                seen.add(index)
                unique.append((index, info))
        return unique

    def _configured_device_candidates(self):
        candidates = []
        configured_index = self.config.input_device_index
        configured_name = _normalize_device_name(self.config.input_device_name)
        configured_device_id = str(getattr(self.config, "input_device_id", "") or "").strip()
        entries = self._input_device_entries()

        if configured_device_id:
            for index, info in entries:
                if stable_device_id(info) == configured_device_id:
                    candidates.append((index, info))
                    break
            # A saved stable identity is authoritative. A reused numeric index
            # or a similarly named device must not masquerade as the old one.
            return candidates

        if configured_name:
            for index, info in entries:
                name = _normalize_device_name(_device_name(info))
                if configured_name == name and not any(item[0] == index for item in candidates):
                    candidates.append((index, info))

        # Older settings only stored the numeric PortAudio index. Use it last,
        # and only when it still points at the same named device, to avoid
        # silently opening a neighboring device after USB/WASAPI re-enumeration.
        if configured_index is not None:
            try:
                info = self._audio.get_device_info_by_index(int(configured_index))
                current_name = _normalize_device_name(_device_name(info))
                name_matches = not configured_name or configured_name == current_name
                if int(info.get("maxInputChannels", 0) or 0) > 0 and name_matches:
                    candidates.append((int(configured_index), info))
                elif configured_name and configured_name != current_name:
                    logger.warning(
                        "已保存的音频设备索引 [{}] 当前对应 [{}]，不是 [{}]，已忽略该索引",
                        configured_index,
                        _device_name(info),
                        self.config.input_device_name,
                    )
            except Exception as e:
                logger.warning("已保存的音频设备索引不可用: {} ({})", configured_index, e)

        if configured_name:
            for index, info in entries:
                name = _normalize_device_name(_device_name(info))
                if configured_name in name:
                    if not any(item[0] == index for item in candidates):
                        candidates.append((index, info))

        return candidates

    def _input_device_entries(self):
        entries = []
        seen_indexes = set()

        def append(info):
            index = int(info.get("index"))
            if index in seen_indexes:
                return
            if int(info.get("maxInputChannels", 0) or 0) <= 0:
                return
            seen_indexes.add(index)
            entries.append((index, info))

        if HAS_WASAPI_LOOPBACK and hasattr(self._audio, "get_loopback_device_info_generator"):
            for info in self._audio.get_loopback_device_info_generator():
                append(info)

        for index in range(self._audio.get_device_count()):
            append(self._audio.get_device_info_by_index(index))

        return entries

    def _auto_device_candidates(self):
        devices = []
        for index, info in self._default_loopback_candidates():
            devices.append((0, index, info))

        if HAS_WASAPI_LOOPBACK and hasattr(self._audio, "get_loopback_device_info_generator"):
            for info in self._audio.get_loopback_device_info_generator():
                devices.append((1, int(info["index"]), info))

        preferred_keywords = [
            "立体声混音", "stereo mix", "what u hear", "wave out",
            "cable", "voicemeeter", "virtual", "loopback", "monitor",
        ]
        for index in range(self._audio.get_device_count()):
            info = self._audio.get_device_info_by_index(index)
            if int(info.get("maxInputChannels", 0) or 0) <= 0:
                continue
            name = info.get("name", "")
            lowered = name.lower()
            preferred = any(keyword in lowered for keyword in preferred_keywords)
            score = 2 if preferred else 10
            devices.append((score, index, info))

        unique = []
        seen = set()
        for score, index, info in sorted(devices, key=lambda item: (item[0], item[1])):
            if index in seen:
                continue
            seen.add(index)
            unique.append((index, info))
        return unique

    def _stream_parameter_candidates(self, info):
        channels = int(info.get("maxInputChannels", 0) or 0)
        default_rate = int(float(info.get("defaultSampleRate", 0) or self.config.sample_rate))
        is_loopback = bool(info.get("isLoopbackDevice"))

        if is_loopback:
            # WASAPI loopback devices are most reliable at their native rate/channels.
            yield max(1, min(channels, 2)), default_rate
            yield 1, default_rate
            yield 1, self.config.sample_rate
        else:
            yield max(1, min(self.config.channels, channels)), self.config.sample_rate
            yield max(1, min(channels, 2)), default_rate

    def _first_usable_device(self, candidates) -> Optional[int]:
        for idx, info in candidates:
            for channels, sample_rate in self._stream_parameter_candidates(info):
                try:
                    test_stream = self._audio.open(
                        format=self.config.format,
                        channels=channels,
                        rate=sample_rate,
                        input=True,
                        input_device_index=idx,
                        frames_per_buffer=512,
                    )
                    test_stream.close()
                    self._stream_channels = channels
                    self._capture_sample_rate = sample_rate
                    device_type = "系统声音" if info.get("isLoopbackDevice") else "输入设备"
                    self.selected_device = {
                        "index": idx,
                        "name": info.get("name", ""),
                        "device_id": stable_device_id(info),
                        "type": device_type,
                        "sample_rate": sample_rate,
                        "channels": channels,
                        "is_loopback": bool(info.get("isLoopbackDevice")),
                    }
                    logger.info(
                        "选中{} [{}]: {} ({}Hz/{}ch)",
                        device_type,
                        idx,
                        info.get("name", ""),
                        sample_rate,
                        channels,
                    )
                    return idx
                except Exception as e:
                    logger.warning(
                        "音频设备 [{}] 不可用: {} ({}Hz/{}ch, {})",
                        idx,
                        info.get("name", ""),
                        sample_rate,
                        channels,
                        e,
                    )
        return None

    def _audio_callback(self, in_data, frame_count, time_info, status):
        """音频回调"""
        captured_at = time.perf_counter_ns()
        if status:
            logger.warning(f"音频状态: {status}")
        try:
            if self._stream_channels > 1:
                samples = np.frombuffer(in_data, dtype=np.int16)
                samples = samples.reshape(-1, self._stream_channels)
                mono = samples.mean(axis=1).astype(np.int16)
                in_data = mono.tobytes()
            self._enqueue_audio_block(in_data, captured_at)
        except ValueError:
            logger.warning("音频通道数据长度异常，按原始数据处理")
            self._enqueue_audio_block(in_data, captured_at)
        except Exception as exc:
            self._capture_fault = exc
            logger.warning("音频回调异常: {}", exc)
            return (None, pyaudio.paAbort)
        return (None, pyaudio.paContinue)

    def _enqueue_audio_block(self, data: bytes, captured_at=None):
        captured_at = time.perf_counter_ns() if captured_at is None else captured_at
        if captured_at <= self._discard_before:
            return
        block = (data, time.monotonic(), captured_at)
        try:
            self._audio_queue.put_nowait(block)
            return
        except queue.Full:
            pass

        dropped = 0
        try:
            self._audio_queue.get_nowait()
            dropped = 1
        except queue.Empty:
            pass

        try:
            self._audio_queue.put_nowait(block)
        except queue.Full:
            dropped += 1

        if dropped:
            self._dropped_audio_queue_blocks += dropped
            now = time.monotonic()
            if now - self._last_audio_queue_drop_log_at >= 5.0:
                self._last_audio_queue_drop_log_at = now
                logger.warning(
                    "raw audio queue full: dropped old blocks, queue_max={}, total_dropped={}",
                    self._audio_queue_max_blocks,
                    self._dropped_audio_queue_blocks,
                )

    def start(self, allow_fallback: bool = False):
        """开始音频捕获"""
        with PORTAUDIO_LIFECYCLE_LOCK:
            device_index = self.find_loopback_device(allow_fallback=allow_fallback)
            if device_index is None:
                raise RuntimeError("未找到可用的音频输入设备")

            self.config.sample_rate = self._capture_sample_rate
            self.config.channels = 1
            self._stream = self._audio.open(
                format=self.config.format,
                channels=self._stream_channels,
                rate=self._capture_sample_rate,
                input=True,
                input_device_index=device_index,
                frames_per_buffer=int(
                    self._capture_sample_rate * self.config.chunk_duration_ms / 1000
                ),
                stream_callback=self._audio_callback,
            )

            self._capture_fault = None
            self._running = True
            self._stream.start_stream()
        logger.info("音频捕获已启动: {}Hz/{}ch -> mono", self._capture_sample_rate, self._stream_channels)

    def stop(self):
        """停止音频捕获"""
        self._running = False
        if not PORTAUDIO_LIFECYCLE_LOCK.acquire(timeout=2):
            raise RuntimeError("PortAudio lifecycle is busy")
        try:
            if self._stream:
                try:
                    self._stream.stop_stream()
                except Exception:
                    pass
                try:
                    self._stream.close()
                except Exception:
                    pass
                self._stream = None
            if self._audio:
                self._audio.terminate()
                self._audio = None
        finally:
            PORTAUDIO_LIFECYCLE_LOCK.release()
        logger.info("音频捕获已停止")

    def health_error(self):
        """Return a device/stream failure without treating ordinary silence as a fault."""
        if not self._running:
            return None
        if self._capture_fault is not None:
            return self._capture_fault
        if not PORTAUDIO_LIFECYCLE_LOCK.acquire(blocking=False):
            return None
        try:
            if self._stream is None or not self._stream.is_active():
                return RuntimeError("audio input stream is inactive")
        except Exception as exc:
            return exc
        finally:
            PORTAUDIO_LIFECYCLE_LOCK.release()
        return None

    def set_speech_callback(self, callback: Callable):
        """设置语音检测回调"""
        self._on_speech_callback = callback

    def current_noise_gate(self):
        return self._noise_floor, self._energy_threshold, self._noise_calibrated

    def discard_before(self, cutoff):
        """Consumer-side fence, including pre-roll and speech spanning a switch."""
        if cutoff <= self._discard_before:
            return 0
        self._discard_before = cutoff
        if self._game_cut is not None:
            self._game_cut = type(self._game_cut)()
        cleared = len(self._speech_buffer) + len(self._pre_roll_buffer)
        self._reset_speech_buffer()
        self._probe_debt_seconds = 0.0
        self._opening_turn = True
        self._between_turn_samples = 0
        self._clear_pre_roll()
        self._last_audio_activity_at = None
        return cleared

    def clear_pending_audio(self) -> int:
        cleared = self.discard_before(time.perf_counter_ns())
        while True:
            try:
                self._audio_queue.get_nowait()
                cleared += 1
            except queue.Empty:
                break
        logger.info("audio pending buffers cleared: blocks={}", cleared)
        return cleared

    def _quiet_short_turn(self) -> bool:
        # Only the opt-in profile can change segmentation. Count actual VAD
        # speech, excluding the pre-roll and energy-only activity.
        if (getattr(self.config, "speech_strategy", "") != "english_fast"
                or self._speech_peak_rms is None or self._speech_peak_rms > -30
                or self._speech_voice_blocks < self._speech_threshold):
            return False
        rate = max(1, self.config.sample_rate)
        return .4 <= self._speech_voice_samples / rate < .8

    def process_audio(self) -> Optional[SpeechSegment]:
        """处理音频队列，检测语音片段"""
        frames = []
        captured_at = 0.0
        while not self._audio_queue.empty():
            try:
                block = self._audio_queue.get_nowait()
                # Untimed PCM is also accepted by replay tools.
                data, stamp = block[:2] if isinstance(block, tuple) else (block, 0.0)
                # Keep the monotonic clock for latency, but use a high-resolution
                # fence for callbacks on Windows where monotonic ticks can tie.
                block_start = block[2] if isinstance(block, tuple) and len(block) == 3 else 0
                # A callback may finish enqueuing after clear_pending_audio drained the queue.
                if self._discard_before and block_start <= self._discard_before:
                    continue
                captured_at = stamp
                frames.append(data)
            except queue.Empty:
                break

        if not frames:
            return self._handle_idle_timeout(time.monotonic())

        audio_data = b"".join(frames)
        self._game_bytes += len(audio_data)
        self._last_audio_activity_at = time.monotonic()
        logger.debug(f'收到音频块: {len(audio_data)} 字节')

        # 基于 dBFS 能量的语音活动检测，启动后会用背景噪声自动校准阈值。
        audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32)
        if len(audio_np) == 0:
            return None
        rms = calculate_rms_dbfs(audio_np)
        self.last_level_dbfs = rms
        self.last_level_at = time.monotonic()
        self._update_noise_gate(rms, len(audio_np))
        vad_speech, vad_ratio = self._is_vad_speech(audio_np)
        energy_activity = rms > self._energy_threshold
        is_activity = bool(vad_speech or energy_activity)
        # Compare an energy-only onset with the preceding inactive windows.
        # A steady low-level tail may pass the absolute energy gate while still
        # being a tail; it must not keep resetting silence forever.
        energy_reentry = bool(
            energy_activity
            and self._inactive_peak_rms is not None
            and rms > self._inactive_peak_rms + min(4.0, self._soft_silence_margin_db)
        )
        renewed_activity = bool(vad_speech or energy_reentry)
        emitted_on_reentry = None
        quiet_turn = self._quiet_short_turn()
        # Split after just one quiet block only for a strong onset. A
        # relative rise alone can also be emphasis inside faint speech.
        louder_onset = (getattr(self.config, "speech_strategy", "") == "english_fast"
                        and self._silence_counter == 1 and vad_speech and rms >= -24
                        and self._speech_voice_samples >= .4 * self.config.sample_rate
                        and self._speech_peak_rms is not None and self._speech_peak_rms <= -20
                        and self._inactive_peak_rms is not None
                        and rms >= self._speech_peak_rms + 5 and rms >= self._inactive_peak_rms + 14)
        # A brief pause *within* faint speech often precedes the last word.
        # Only bridge a clean pause with a similar-level voiced continuation.
        continuation = (quiet_turn and self._silence_counter >= self._silence_limit
                        and not louder_onset and vad_speech and abs(rms - self._speech_peak_rms) < 15)
        phrase = False
        if (getattr(self.config, "speech_strategy", "") == "english_fast"
                and is_activity and self._silence_counter < max(1, self._silence_limit - 1)
                and self._speech_peak_rms is not None and self._speech_peak_rms >= self._energy_threshold + 8
                and self._speech_voice_samples >= .8 * self.config.sample_rate
                and self._buffer_duration_seconds() >= 1.25):
            from .phrase_boundary import phrase_boundary
            # Only the opening can use a brief pause. Interior words retain
            # the longer pause requirement even after a forced segment cut.
            # A speculative cut in the last 300 ms of the segment buys
            # little time and may split a word just before the normal cut.
            duration = self._buffer_duration_seconds()
            early = (self._opening_turn and vad_speech and 1.44 <= duration <= self._max_speech_seconds - .30
                     and self._speech_peak_rms >= -26.)
            phrase = phrase_boundary(self._speech_buffer, audio_np, self.config.sample_rate,
                                     self._energy_threshold, opening=early)
        if (self._adaptive_limit and self._buffer_duration_seconds() >= 2.04
                and is_activity and self._speech_voice_blocks >= self._speech_threshold):
            # Look across the block boundary. A relative level dip in the
            # middle of a word alone is not evidence for a new phrase.
            from .phrase_boundary import phrase_boundary
            phrase = phrase_boundary(self._speech_buffer, audio_np, self.config.sample_rate,
                                     self._energy_threshold, opening=self._buffer_duration_seconds() >= 2.5)
        # A new voice window after an established pause belongs to the next
        # utterance.  The soft-tail gate below can otherwise classify a quiet
        # new onset as more of the previous tail, append it to the old segment,
        # and make Whisper decode an unfinished phrase with the wrong boundary.
        if (
            self._speech_buffer
            and self._speech_voice_blocks >= self._speech_threshold
            and (louder_onset or phrase or (self._silence_counter >= max(1, self._silence_limit - 1)
                                  and renewed_activity and not continuation))
        ):
            logger.debug(
                "speech reentry after {} inactive windows: rms={:.1f} dBFS, vad={}, energy={}",
                self._silence_counter, rms, vad_speech, energy_activity,
            )
            reason = "speech_level_change" if louder_onset else "speech_reentry"
            emitted_on_reentry = self._emit_speech_buffer("phrase_pause" if phrase and not louder_onset else reason)
        tail_silence_reason = ""
        if self._speech_buffer and self._speech_peak_rms is not None:
            enough_voice = self._speech_voice_blocks >= self._speech_threshold
            relative_tail = (
                self._soft_silence_margin_db > 0
                and rms <= self._speech_peak_rms - self._soft_silence_margin_db
            )
            near_noise_gate = (
                self._soft_silence_gate_margin_db > 0
                and rms <= self._energy_threshold + self._soft_silence_gate_margin_db
                and rms <= self._speech_peak_rms - min(4.0, self._soft_silence_margin_db)
            )
            # An accepted onset after an inactive window is renewed speech,
            # even when its level is still far below the earlier speech peak.
            if enough_voice and (relative_tail or near_noise_gate) and not (
                self._silence_counter > 0 and renewed_activity
            ):
                is_activity = False
                tail_silence_reason = "尾音下降" if relative_tail else "接近噪声门限"
                self._last_tail_silence_reason = tail_silence_reason
        logger.debug(
            "audio activity: rms={:.1f} dBFS, gate={:.1f} dBFS, noise={}, vad={}, vad_ratio={:.2f}, energy={}, active={}{}",
            rms,
            self._energy_threshold,
            f"{self._noise_floor:.1f} dBFS" if self._noise_floor is not None else "calibrating",
            vad_speech,
            vad_ratio,
            energy_activity,
            is_activity,
            f' ({tail_silence_reason})' if tail_silence_reason else '',
        )

        if is_activity:
            self._between_turn_samples = 0
            self._voice_end_monotonic = captured_at
            if not self._speech_buffer and self._pre_roll_buffer:
                for pre_roll_data, pre_roll_samples in self._pre_roll_buffer:
                    self._speech_buffer.append(pre_roll_data)
                    self._speech_buffer_samples += pre_roll_samples
                logger.debug(
                    '补入语音开头预缓冲: {} 块, {:.0f}ms',
                    len(self._pre_roll_buffer),
                    self._pre_roll_samples * 1000 / max(1, int(self._capture_sample_rate or self.config.sample_rate or 16000)),
                )
                self._clear_pre_roll()
            self._speech_buffer.append(audio_data)
            self._speech_buffer_samples += len(audio_np)
            if vad_speech:
                self._speech_voice_samples += len(audio_np)
                self._speech_voice_blocks += 1
                self._speech_vad_voice_blocks += 1
            elif energy_activity:
                self._speech_energy_voice_blocks += 1
            self._speech_peak_rms = rms if self._speech_peak_rms is None else max(self._speech_peak_rms, rms)
            self._silence_counter = 0
            self._inactive_peak_rms = None
            self._last_tail_silence_reason = ""
            logger.debug(
                '语音缓冲区: {} 块, {:.1f}s',
                len(self._speech_buffer),
                self._buffer_duration_seconds(),
            )
            should_split, reason = self._should_force_split()
            if should_split:
                logger.warning('连续有声，强制切分语音片段: {}', reason)
                return self._emit_speech_buffer(reason)
            if self._incremental and self._on_speech_callback and self._checkpoint < 3:
                self._offer_checkpoint(vad_speech)
        elif self._speech_buffer:
            self._speech_buffer.append(audio_data)
            self._speech_buffer_samples += len(audio_np)
            self._silence_counter += 1
            self._inactive_peak_rms = (
                rms if self._inactive_peak_rms is None else max(self._inactive_peak_rms, rms)
            )
            if not self._last_tail_silence_reason:
                self._last_tail_silence_reason = tail_silence_reason or "低于语音门限"
            logger.debug(f'静音计数: {self._silence_counter}/{self._silence_limit}')
            if (self._silence_counter >= self._silence_limit
                    and self._speech_voice_blocks < self._speech_threshold):
                logger.debug(
                    "capture short segment promoted to candidate: voice_blocks={}",
                    self._speech_voice_blocks,
                )
                reason = "candidate_short_segment/silence_end"
                if self._last_tail_silence_reason:
                    reason = f"{reason}/{self._last_tail_silence_reason}"
                logger.info(
                    "capture candidate short segment: vad_blocks={}, energy_blocks={}, total_blocks={}",
                    self._speech_vad_voice_blocks,
                    self._speech_energy_voice_blocks,
                    len(self._speech_buffer),
                )
                return self._emit_speech_buffer(reason)
        else:
            self._between_turn_samples += len(audio_np)
            if self._between_turn_samples >= .6 * self.config.sample_rate:
                self._opening_turn = True
            self._append_pre_roll(audio_data, len(audio_np))

        # 检测语音片段结束
        if (self._silence_counter >= self._silence_limit
                and self._speech_voice_blocks >= self._speech_threshold):
            if (quiet_turn and self._silence_counter < self._silence_limit + 2
                    and self._inactive_peak_rms is not None and self._inactive_peak_rms < -60
                    and self._buffer_duration_seconds() < self._max_speech_seconds):
                return None
            reason = "静音结束"
            if self._last_tail_silence_reason:
                reason = f"{reason}/{self._last_tail_silence_reason}"
            return self._emit_speech_buffer(reason)

        return emitted_on_reentry

    def _clamp_threshold(self, threshold: float) -> float:
        return max(self._min_speech_threshold, min(self._max_speech_threshold, float(threshold)))

    def _update_noise_gate(self, rms: float, sample_count: int):
        if self._noise_calibrated:
            return
        self._noise_rms_values.append(rms)
        self._noise_samples += sample_count
        sample_rate = max(1, int(self._capture_sample_rate or self.config.sample_rate or 16000))
        if self._noise_samples < self._noise_calibration_seconds * sample_rate:
            return

        # Use a low percentile so a brief voice/game burst during startup does
        # not raise the floor enough to swallow quiet speech.
        self._noise_floor = float(np.percentile(self._noise_rms_values, 20))
        dynamic_threshold = self._noise_floor + self._noise_margin_db
        self._energy_threshold = self._clamp_threshold(dynamic_threshold)
        self._noise_calibrated = True
        gate_note = ""
        if dynamic_threshold > self._energy_threshold + 0.1:
            gate_note = f" (动态值 {dynamic_threshold:.1f} dBFS 已收紧)"
        logger.info(
            "背景噪声校准完成: noise_floor={:.1f} dBFS, speech_threshold={:.1f} dBFS{}",
            self._noise_floor,
            self._energy_threshold,
            gate_note,
        )

    def _append_pre_roll(self, audio_data: bytes, sample_count: int):
        if self._pre_roll_ms <= 0 or sample_count <= 0:
            return
        self._pre_roll_buffer.append((audio_data, sample_count))
        self._pre_roll_samples += sample_count
        sample_rate = max(1, int(self._capture_sample_rate or self.config.sample_rate or 16000))
        max_samples = max(1, int(sample_rate * self._pre_roll_ms / 1000))
        while len(self._pre_roll_buffer) > 1 and self._pre_roll_samples > max_samples:
            _, removed_samples = self._pre_roll_buffer.pop(0)
            self._pre_roll_samples -= removed_samples

    def _clear_pre_roll(self):
        self._pre_roll_buffer.clear()
        self._pre_roll_samples = 0

    def _is_vad_speech(self, audio_np: np.ndarray) -> tuple:
        if len(audio_np) == 0:
            return False, 0.0
        try:
            source_rate = max(1, int(self._capture_sample_rate or self.config.sample_rate or 16000))
            mono = audio_np.astype(np.float32, copy=False)
            if source_rate != self._vad_sample_rate:
                target_len = max(1, int(len(mono) * self._vad_sample_rate / source_rate))
                x_old = np.linspace(0, 1, len(mono), dtype=np.float32)
                x_new = np.linspace(0, 1, target_len, dtype=np.float32)
                mono = np.interp(x_new, x_old, mono).astype(np.float32)
            samples = np.clip(mono, -32768, 32767).astype(np.int16)
            frame_samples = int(self._vad_sample_rate * 0.02)
            if len(samples) < frame_samples:
                return False, 0.0
            voiced = 0
            total = 0
            for start in range(0, len(samples) - frame_samples + 1, frame_samples):
                frame = samples[start:start + frame_samples]
                if len(frame) != frame_samples:
                    continue
                total += 1
                if self._vad.is_speech(frame.tobytes(), self._vad_sample_rate):
                    voiced += 1
            if total <= 0:
                return False, 0.0
            ratio = voiced / total
            return ratio >= 0.35, ratio
        except Exception as exc:
            logger.debug("WebRTC VAD failed, keeping energy activity as candidate context: {}", exc)
            return False, 0.0

    def _handle_idle_timeout(self, now: float) -> Optional[bytes]:
        if self._last_audio_activity_at is None:
            return None

        idle_ms = (now - self._last_audio_activity_at) * 1000
        if not self._speech_buffer:
            if idle_ms >= 600:
                self._opening_turn = True
            if self._pre_roll_buffer and idle_ms >= max(self._pre_roll_ms, self._speech_idle_timeout_ms):
                self._clear_pre_roll()
            return None

        if self._speech_idle_timeout_ms <= 0 or idle_ms < self._speech_idle_timeout_ms:
            return None

        return self._emit_speech_buffer(f"idle {idle_ms:.0f}ms")

    def _buffer_duration_seconds(self) -> float:
        sample_rate = max(1, int(self.config.sample_rate or self._capture_sample_rate or 16000))
        return self._speech_buffer_samples / sample_rate

    def _continuous_voice(self):
        # Require real VAD coverage, not just persistent music above the gate.
        return (self._speech_vad_voice_blocks >= .55 * len(self._speech_buffer)
                and self._speech_peak_rms is not None
                and self._speech_peak_rms >= self._energy_threshold + 6)

    def _offer_checkpoint(self, voiced):
        if self._game_cut is not None:
            self._checkpoint = 3
            return
        # Reserve a long window first. Only pay for a draft if speech is
        # still sustained three capture blocks later. The final cut is
        # independent of whether the worker accepts a checkpoint.
        at = (1.56, 1.92, 3.00)[self._checkpoint]
        duration = self._buffer_duration_seconds()
        if duration < at:
            return
        self._checkpoint += 1
        if (duration > at + .24 or not voiced or not self._continuous_voice()
                or self._speech_voice_samples < self.config.sample_rate):
            self._checkpoint = 3
            return
        if self._checkpoint == 1:
            # Reserve two extra passes only for dense speech. Refill from
            # time actually carried beyond the old cut, never from silence.
            if self._probe_debt_seconds > 0 or self._speech_vad_voice_blocks < .80 * len(self._speech_buffer):
                self._checkpoint = 3
                return
            self._probe_debt_seconds = 2 * self._max_speech_seconds
            self._window = object()
            return
        if self._checkpoint == 2:
            # VAD hangover can persist into a quiet tail. Require at least
            # one recent block within 12 dB of the utterance peak.
            floor = 32768 ** 2 * 10 ** ((self._speech_peak_rms - 12) / 10)
            if not any(np.mean(np.frombuffer(b, dtype="<i2").astype(np.float32) ** 2) >= floor
                       for b in self._speech_buffer[-3:]):
                self._checkpoint = 3
                return
        self._on_speech_callback(self._snapshot_speech("asr_checkpoint", partial=True))

    def _should_force_split(self):
        if self._game_cut is not None:
            from voxgo.game.boundaries import split_reason
            reason = split_reason(self)
            if reason:
                return True, reason
        limit = self._max_speech_seconds
        if self._adaptive_limit and self._continuous_voice():
            limit = 5.0 if self._window is not None else self._adaptive_limit
        if limit > 0 and self._buffer_duration_seconds() >= limit:
            return True, f"达到最长 {limit:g}s"
        if self._max_buffer_blocks > 0 and len(self._speech_buffer) >= self._max_buffer_blocks:
            return True, f"达到块数上限 {self._max_buffer_blocks}"
        return False, ""

    def _reset_speech_buffer(self):
        self._window = None
        self._checkpoint = 0
        self._voice_end_monotonic = 0.0
        self._speech_buffer.clear()
        self._speech_buffer_samples = 0
        self._speech_voice_samples = 0
        self._speech_voice_blocks = 0
        self._speech_vad_voice_blocks = 0
        self._speech_energy_voice_blocks = 0
        self._speech_peak_rms = None
        self._last_tail_silence_reason = ""
        self._silence_counter = 0
        self._inactive_peak_rms = None

    def _snapshot_speech(self, reason: str, *, partial=False) -> SpeechSegment:
        speech_data = b"".join(self._speech_buffer)
        sample_rate = max(1, int(self.config.sample_rate or self._capture_sample_rate or 16000))
        duration = self._buffer_duration_seconds()
        voice_duration = self._speech_voice_samples / sample_rate
        block_count = len(self._speech_buffer)
        voice_blocks = self._speech_voice_blocks
        vad_voice_blocks = self._speech_vad_voice_blocks
        energy_voice_blocks = self._speech_energy_voice_blocks
        vad_confidence = vad_voice_blocks / max(1, block_count)
        activity_source = "vad" if vad_voice_blocks else ("energy" if energy_voice_blocks else "unknown")
        peak_rms = float(self._speech_peak_rms if self._speech_peak_rms is not None else -120.0)
        tail_seconds = 0.0
        if self._silence_counter >= self._silence_limit > 0:
            tail = self._speech_buffer[-self._silence_counter:]
            tail_seconds = sum(map(len, tail)) / (2 * sample_rate)
        return SpeechSegment(
            window=self._window,
            partial=partial,
            audio_data=speech_data,
            confirmed_silence_seconds=tail_seconds,
            sample_rate=sample_rate,
            duration_seconds=duration,
            voice_duration_seconds=voice_duration,
            block_count=block_count,
            voice_blocks=voice_blocks,
            peak_rms_dbfs=peak_rms,
            energy_threshold_dbfs=float(self._energy_threshold),
            noise_floor_dbfs=self._noise_floor,
            reason=reason,
            vad_voice_blocks=vad_voice_blocks,
            energy_voice_blocks=energy_voice_blocks,
            vad_confidence=vad_confidence,
            activity_source=activity_source,
            voice_end_monotonic=getattr(self, "_voice_end_monotonic", 0.0),
            latency_mode=normalize_latency_mode(getattr(self.config, 'diagnostics_latency_mode', '') or getattr(self.config, 'latency_mode', '')),
        )

    def _emit_speech_buffer(self, reason: str) -> SpeechSegment:
        if self._game_cut is not None and reason == "speech_reentry" and not self._game_cut.joined:
            from voxgo.game.linkcut import joinable
            if joinable(self):
                self._game_cut.joined = True
                return None
        segment = self._snapshot_speech(reason)
        if self._game_cut is not None:
            self._game_cut.joined = False
            segment = self._game_cut.complete(segment, self._game_bytes)
        if self._probe_debt_seconds and self._continuous_voice():
            extra = max(0.0, segment.duration_seconds - self._max_speech_seconds
                        - self._silence_counter * self.config.chunk_duration_ms / 1000)
            self._probe_debt_seconds = max(0.0, self._probe_debt_seconds - extra)
        logger.info(
            '检测到语音片段: {} 字节, {:.1f}s/{:.1f}s 语音, {} 块/{} 语音块, peak={:.1f} dBFS, gate={:.1f} dBFS ({})',
            len(segment.audio_data),
            segment.duration_seconds,
            segment.voice_duration_seconds,
            segment.block_count,
            segment.voice_blocks,
            segment.peak_rms_dbfs,
            self._energy_threshold,
            reason,
        )
        # Even a short confirmed answer ends the opening. Do not treat
        # the next speaker as a continuation of the initial silence.
        if segment.voice_blocks >= self._speech_threshold:
            self._opening_turn = False
        self._reset_speech_buffer()

        if self._on_speech_callback:
            self._on_speech_callback(segment)

        return segment

    def save_audio(self, data: bytes, filepath: str):
        """保存音频到文件"""
        with wave.open(filepath, "wb") as wf:
            wf.setnchannels(self.config.channels)
            wf.setsampwidth(self._audio.get_sample_size(self.config.format))
            wf.setframerate(self.config.sample_rate)
            wf.writeframes(data)
