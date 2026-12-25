"""
语音识别模块
使用 faster-whisper 进行本地语音转文字
"""

import asyncio
import gc
import inspect
import json
import os
import re
import time
import threading
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request
from voxgo.network import urlopen

import numpy as np
import soxr

from voxgo.runtime.dll_paths import configure_local_dll_paths
from voxgo.runtime.cuda_runtime import cuda_device_available

configure_local_dll_paths()

from faster_whisper import WhisperModel
try:
    from faster_whisper.utils import _MODELS as FASTER_WHISPER_MODEL_REPOS
except Exception:
    FASTER_WHISPER_MODEL_REPOS = {}
try:
    from faster_whisper.vad import VadOptions
except Exception:
    VadOptions = None
from loguru import logger

from voxgo.app_info import USER_AGENT
from voxgo.config.models import normalize_cpu_threads
from voxgo.asr.runaway_repetition import is_runaway_repetition
from voxgo.languages import normalize_language_code, whisper_model_error


PROJECT_ROOT = Path(__file__).resolve().parents[2]


GENERAL_INITIAL_PROMPT = (
    "以下是实时语音字幕，内容可能来自 PC 游戏、Discord 语音、直播、视频、网页、"
    "广告或会议。请准确转写中文、英文以及中英文混杂内容；保留品牌名、产品名、"
    "人名、地名、游戏术语、应用名、文件格式、字母缩写和数字，例如 Speechify、"
    "Discord、Steam、PDFs、Google Docs、OpenAI、GG、FPS。"
)

GAME_INITIAL_PROMPT = (
    "以下是游戏语音聊天，可能包含中文、英文以及中英文混杂。请准确保留人名、"
    "地名、游戏术语、技能名、枪械名、英雄名、地图点位和字母缩写，例如 Discord、"
    "Steam、Valorant、Apex、GG、NT、WP、FPS。"
)

GAME_EN_INITIAL_PROMPT = (
    "HP, GG, NT, WP, mid, rotate, push, reload, flank, spike, site, ultimate, "
    "shield, revive, A site, B site."
)

PROMPT_PROFILES = {
    "none": None,
    "off": None,
    "general": GENERAL_INITIAL_PROMPT,
    "game": GAME_INITIAL_PROMPT,
    "game_en": GAME_EN_INITIAL_PROMPT,
}

ASR_HALLUCINATION_PATTERNS = (
    "请准确转写",
    "请准确翻译",
    "实时语音字幕",
    "游戏语音聊天",
    "广告或会议",
    "中英文混杂",
    "thank you for watching",
    "thanks for watching",
    "感谢观看",
    "谢谢观看",
)
SHORT_ASR_FILLER_PATTERNS = {
    "uh",
    "um",
    "umm",
    "hmm",
    "hm",
    "ah",
    "oh",
    "er",
    "呃",
    "嗯",
    "啊",
    "哦",
    "额",
}
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_RE = re.compile(r"[a-zA-Z]")
REPEAT_NORMALIZE_RE = re.compile(r"[\W_]+", re.UNICODE)
REPEATED_NOISE_RUN_RE = re.compile(r"(.)\1{4,}", re.UNICODE)
REPEATED_PHRASE_SPLIT_RE = re.compile(r"[.!?。！？,，;；:：]+|\s{2,}", re.UNICODE)
GLOBAL_ASR_NO_SPEECH_SHORT_THRESHOLD = 0.65
GLOBAL_ASR_LOW_LOGPROB_SHORT_THRESHOLD = -1.10
GLOBAL_ASR_NOISE_TOKEN_NO_SPEECH_THRESHOLD = 0.30
GLOBAL_ASR_NOISE_TOKEN_LOGPROB_THRESHOLD = -0.80
GLOBAL_ASR_SHORT_COMPACT_MAX_LEN = 12
GLOBAL_ASR_ALLOWED_SHORT_TRANSCRIPTS = {
    "gg",
    "nt",
    "wp",
    "go",
    "no",
    "yes",
    "run",
    "push",
    "mid",
}
GLOBAL_ASR_SUSPICIOUS_SHORT_TRANSCRIPTS = {
    "you",
    "yoy",
    "thankyou",
    "thanks",
    "yeah",
    "okay",
    "ok",
    "music",
    "bam",
    "shoo",
    "shooo",
    "uh",
    "um",
    "umm",
    "hmm",
    "hm",
    "ah",
    "oh",
}
GLOBAL_ASR_NOISE_TOKENS = {
    "bam",
    "yoy",
    "shoo",
    "shooo",
}

FASTER_WHISPER_MODEL_FILES = [
    "config.json",
    "preprocessor_config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.*",
]
MODELSCOPE_BASE_URL = "https://www.modelscope.cn"
MODELSCOPE_REVISION = "master"
MODELSCOPE_MODEL_FILES = [
    "config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.txt",
]
MODELSCOPE_OPTIONAL_MODEL_FILES = [
    "preprocessor_config.json",
]
DOWNLOAD_CHUNK_SIZE = 1024 * 1024
MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE = "modelscope"
MODEL_DOWNLOAD_SOURCE_HUGGINGFACE = "huggingface"
MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT = "custom_hf_endpoint"
MODEL_DOWNLOAD_SOURCES = {
    MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
    MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
    MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
}


class _TqdmOutputSink:
    def write(self, value):
        return len(value or "")

    def flush(self):
        pass


class WhisperLanguageCapabilityError(ValueError):
    """A model/language mismatch cannot be repaired by retrying a device."""


@dataclass
class WhisperConfig:
    model_size: str = "small"
    fast_model_size: str = "base"
    asr_impact_mode: str = "low"
    pure_english_environment: bool = False
    enable_english_model: bool = False
    english_model_size: str = "small.en"
    fast_english_model_size: str = ""
    active_model_size: str = ""
    device: str = "cpu"
    auto_cpu_fallback: bool = False  # Current process only, excluded from user settings.
    compute_type: str = "int8"
    auto_cpu_threads: bool = False
    cpu_threads: int = 2
    num_workers: int = 1
    language: str = "auto"
    # Runtime routing metadata; user-settings serialization remains unchanged.
    source_language: str = ""
    # Retained for old settings and historical offline tools; not a user option.
    multilingual_asr_strategy: str = "legacy"
    beam_size: int = 5
    vad_filter: bool = False
    vad_parameters: dict = None
    model_dir: str = ".models"
    model_download_source: str = ""
    model_download_endpoint: str = ""
    local_files_only: bool = False
    prompt_profile: str = "none"
    initial_prompt: str = ""
    condition_on_previous_text: bool = False
    temperature: float = 0.0
    no_speech_threshold: float = 0.6
    log_prob_threshold: float = -1.0
    compression_ratio_threshold: float = 2.4
    min_language_probability: float = 0.35
    normalize_audio: bool = True
    target_rms_dbfs: float = -20.0
    max_gain_db: float = 12.0
    min_gain_rms_dbfs: float = -50.0
    experimental_english_fast: bool = False
    # Resolved on the speech snapshot, never read directly from user settings.
    game_scene: str = "general"
    check_asr_updates: bool = True
    download_asr_updates: bool = True


@dataclass
class TranscriptionResult:
    text: str
    language: str = ""
    language_probability: float = 0.0
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0
    compression_ratio: float = 0.0
    segment_count: int = 0
    duration_seconds: float = 0.0
    raw_text: str = ""
    runaway_guarded: bool = False


@dataclass
class ModelDownloadProgress:
    status: str
    model_name: str
    repo_id: str = ""
    source: str = ""
    downloaded_bytes: int = 0
    total_bytes: int = 0
    percent: float = 0.0
    message: str = ""
    progress_scope: str = "model"


class SpeechRecognizer:
    """Whisper 语音识别器"""

    def __init__(
        self,
        config: WhisperConfig = None,
        download_progress_callback: Optional[Callable[[ModelDownloadProgress], None]] = None,
        device_fallback_callback: Optional[Callable[[str, str], None]] = None,
        inference_device_callback: Optional[Callable[[str], None]] = None,
        english_fast_path_used: Optional[Callable[[], None]] = None,
        *, transcription_adapter=None, model_ready_callback=None,
    ):
        self.config = config or WhisperConfig()
        if self.config.vad_parameters is None:
            self.config.vad_parameters = DEFAULT_VAD_PARAMS.copy()
        self.config.vad_parameters = sanitize_vad_parameters(self.config.vad_parameters)
        self._download_progress_callback = download_progress_callback
        self._device_fallback_callback = device_fallback_callback
        self._inference_device_callback = inference_device_callback
        self._english_fast_path_used = english_fast_path_used
        self._transcription_adapter = transcription_adapter
        self._model: Optional[WhisperModel] = None
        self._model_path: Optional[str] = None
        self._loaded_model_size: str = ""
        self._runtime_device = ""
        self._runtime_compute_type = ""
        self._cuda_runtime_disabled = False
        self._pending_cpu_fallback_notice = None
        self._notified_device_fallbacks = set()
        self._initialized = False
        self._configuration_lock = threading.Lock()
        self._pending_config = None
        self._model_dir = Path(self.config.model_dir)
        if not self._model_dir.is_absolute():
            self._model_dir = PROJECT_ROOT / self._model_dir
        self.model_updates = None
        self._managed = None
        if model_ready_callback is not None:
            from voxgo.asr.model_updates import BaseUpdates
            self.model_updates = BaseUpdates(self._model_dir, model_ready_callback)
        logger.info(f"Whisper 模型目录: {self._model_dir}")

    def request_config(self, config):
        """Queue settings; never unload/change a model during native inference."""
        copied = replace(config, vad_parameters=sanitize_vad_parameters(
            DEFAULT_VAD_PARAMS.copy() if config.vad_parameters is None else dict(config.vad_parameters)))
        with self._configuration_lock:
            self._pending_config = copied

    def _native_config_key(self, config):
        return (config.active_model_size or config.model_size, config.device, config.compute_type,
                None if self._runtime_device == "cuda" else normalize_cpu_threads(config.cpu_threads),
                config.num_workers)

    def _configure_updates(self):
        cpu_base = (self._effective_model_size() == "base" and self.config.device == "cpu"
                    and self.config.compute_type == "int8")
        if self.model_updates:
            self.model_updates.configure(self.config, cpu_base)
        return cpu_base

    def _apply_pending_config(self, config_override=None):
        # Called by the speech worker between inferences, never by GUI settings.
        with self._configuration_lock:
            pending = self._pending_config
            if config_override is None:
                self._pending_config = None
        if config_override is not None:
            pending = replace(config_override, vad_parameters=sanitize_vad_parameters(
                DEFAULT_VAD_PARAMS.copy() if config_override.vad_parameters is None else dict(config_override.vad_parameters)))
        if pending is None:
            return False
        reload_model = self._native_config_key(pending) != self._native_config_key(self.config)
        if reload_model:
            self.cleanup()
        self.config = pending
        if self.model_updates:
            self._configure_updates()
        return True

    def prepare_pending_config(self):
        """Apply and prepare on the existing speech worker, without input audio."""
        changed = self._apply_pending_config()
        if self.model_updates and self.model_updates.reload.is_set():
            self.model_updates.reload.clear()
            self.cleanup()
        elif not changed:
            return False
        self.initialize()
        return True

    def _find_legacy_base(self):
        """Look for both historical Lite layouts before contacting the catalog."""
        updates = self.model_updates
        repo = self._model_repo_id()
        if not repo:
            return
        old = self._modelscope_model_dir(repo)
        if not self._use_local_huggingface_snapshot(repo, "Hugging Face"):
            self._model_path = str(old) if self._snapshot_has_required_model_files(old) else None
            if self._model_path:
                logger.info("Reusing local ModelScope Base: {}", self._model_path)
        updates.legacy = self._model_path is not None
        updates.inventory_known = True
        self._configure_updates()

    def _base_candidates(self):
        updates = self.model_updates
        found = False
        for candidate in updates.candidates("general"):
            found = True
            yield candidate
        if not found and not updates.in_fallback("general"):
            def progress(source, done, total):
                self._emit_download_progress("downloading", "VoxGo Base", source, done, total, done * 100 / total)
            updates.request("general", initial=True, progress=progress)
            yield from updates.candidates("general")

    def _load_managed(self):
        if self._model_path:
            return False  # Existing Lite or Full Base takes precedence over managed downloads.
        updates = self.model_updates
        for candidate in self._base_candidates():
            try:
                self._model = WhisperModel(str(candidate.path), device="cpu", compute_type="int8",
                                           local_files_only=True, **self._model_runtime_options("cpu"))
                if getattr(getattr(self._model, "model", None), "is_multilingual", None) is False:
                    raise ValueError("Expected multilingual Base")
            except Exception as exc:
                self._model = None
                logger.warning("Base {} load failed ({})", candidate.version, type(exc).__name__)
                updates.reject(candidate)
                continue
            self._managed = candidate
            self._runtime_device, self._runtime_compute_type = "cpu", "int8"
            self._loaded_model_size = "base"
            self._initialized = True
            updates.activated(candidate)
            updates.request("general")
            logger.info("Base {} loaded on CPU from {}", candidate.version, candidate.path)
            return True
        return False

    def initialize(self):
        """初始化 Whisper 模型"""
        effective_model = self._effective_model_size()
        error = whisper_model_error(effective_model, self.config.source_language or self.config.language)
        if error and (self.config.source_language or self.config.language) not in {"", "auto"}:
            raise WhisperLanguageCapabilityError(error)
        if self._initialized and self._loaded_model_size == effective_model:
            self._validate_native_model_language(self.config.source_language or self.config.language)
            return
        if self._initialized:
            logger.info(
                "Whisper effective model changed: {} -> {}, reloading",
                self._loaded_model_size or "unknown",
                effective_model,
            )
            self.cleanup()

        self._model_dir.mkdir(parents=True, exist_ok=True)
        managed = self.model_updates is not None and self._configure_updates()
        if managed:
            self._find_legacy_base()
        else:
            self._ensure_model_downloaded()
        progress_repo = self._model_repo_id() or effective_model
        progress_source = describe_model_download_source(
            self._effective_download_source(), self._effective_download_endpoint())
        self._emit_download_progress("loading", progress_repo, progress_source)
        self._release_model_loader_memory()
        self._runtime_device = ""
        self._runtime_compute_type = ""
        last_error = None
        if managed:
            if self._load_managed():
                self._emit_download_progress("ready", progress_repo, progress_source)
                return
            if not self._model_path:
                message = ("未找到可用的本地通用 Base INT8 模型" if self.config.local_files_only
                           else "通用 Base INT8 模型下载、校验或加载失败，请检查下载源后重试")
                self._emit_download_progress("error", "VoxGo Base", progress_source, message=message)
                raise RuntimeError(message)
        for device, compute_type in self._model_load_candidates():
            runtime_options = self._model_runtime_options(device)
            max_attempts = 2 if device == "cpu" else 1
            for attempt in range(1, max_attempts + 1):
                logger.info(
                    "加载 Whisper 模型: {} (device={}, compute_type={}, cpu_threads={}, num_workers={}, attempt={}/{})",
                    self._effective_model_size(),
                    device,
                    compute_type,
                    runtime_options.get("cpu_threads", "-"),
                    runtime_options.get("num_workers", "-"),
                    attempt,
                    max_attempts,
                )
                try:
                    self._model = WhisperModel(
                        self._model_path or self._effective_model_size(),
                        device=device,
                        compute_type=compute_type,
                        download_root=str(self._model_dir),
                        local_files_only=self.config.local_files_only,
                        **runtime_options,
                    )
                    self._validate_native_model_language(self.config.source_language or self.config.language)
                    self._runtime_device = device
                    self._runtime_compute_type = compute_type
                    self._loaded_model_size = effective_model
                    self._initialized = True
                    if device == "cuda":
                        self._pending_cpu_fallback_notice = None
                    elif device == "cpu":
                        self._notify_pending_cpu_fallback()
                    logger.info("Whisper 模型加载完成")
                    self._emit_download_progress("ready", progress_repo, progress_source)
                    return
                except WhisperLanguageCapabilityError as error:
                    self._release_model_loader_memory()
                    self._emit_download_progress("error", progress_repo, progress_source, message=str(error))
                    raise
                except Exception as e:
                    last_error = e
                    if device == "cuda":
                        self._record_cpu_fallback_notice(
                            "cuda_model_load_failed",
                            f"CUDA 模型加载失败，已自动降级到 CPU。失败配置: compute_type={compute_type}。错误: {e}",
                        )
                    self._release_model_loader_memory()
                    if attempt < max_attempts and self._is_memory_allocation_error(e):
                        logger.warning(
                            "Whisper 模型加载遇到内存分配失败，已清理内存并准备重试: {}",
                            e,
                        )
                        time.sleep(0.8)
                        continue
                    logger.warning(
                        "加载 Whisper 模型失败，将尝试下一个设备配置: device={}, compute_type={}, error={}",
                        device,
                        compute_type,
                        e,
                    )
                    break

        fallback_model = self._fallback_model_size(effective_model)
        if fallback_model:
            logger.warning(
                "English-specialized Whisper model failed, falling back to {}: {}",
                fallback_model,
                last_error,
            )
            self.config.active_model_size = "" if fallback_model == self._configured_model_size() else fallback_model
            self.cleanup()
            return self.initialize()

        message = "Whisper 模型加载失败，没有可用的设备配置"
        self._emit_download_progress("error", progress_repo, progress_source, message=message)
        raise RuntimeError(message) from last_error

    def _release_model_loader_memory(self):
        self._model = None
        gc.collect()

    def _is_memory_allocation_error(self, error: Exception) -> bool:
        text = str(error).lower()
        return "mkl_malloc" in text or "failed to allocate memory" in text or "bad allocation" in text

    def _is_cuda_transcription_runtime_error(self, error: Exception) -> bool:
        text = str(error).lower()
        markers = (
            "cuda",
            "cublas",
            "cudnn",
            "cufft",
            "curand",
            "cusolver",
            "cublas64",
            "cudnn64",
        )
        return any(marker in text for marker in markers)

    def _record_cpu_fallback_notice(self, reason: str, message: str):
        self._pending_cpu_fallback_notice = (reason, message)

    def _notify_pending_cpu_fallback(self):
        notice = self._pending_cpu_fallback_notice
        if not notice:
            return
        self._pending_cpu_fallback_notice = None
        reason, message = notice
        if reason in self._notified_device_fallbacks:
            return
        self._notified_device_fallbacks.add(reason)
        if self._device_fallback_callback:
            try:
                self._device_fallback_callback(reason, message)
            except Exception as exc:
                logger.debug("device fallback callback failed: {}", exc)

    def _ensure_model_downloaded(self):
        if self.config.local_files_only:
            logger.info("Whisper 已启用 local_files_only，仅使用本地模型缓存")
            return

        repo_id = self._model_repo_id()
        if not repo_id:
            logger.info("Whisper 模型不是可识别的 Hugging Face 仓库，跳过预下载进度: {}", self._effective_model_size())
            return

        download_source = self._effective_download_source()
        endpoint = self._effective_download_endpoint()
        source = describe_model_download_source(download_source, endpoint)
        self._emit_download_progress(
            "checking",
            repo_id,
            source,
            message="正在检查本地模型缓存",
        )
        logger.info("检查 Whisper 模型缓存: repo={}, source={}", repo_id, source)

        try:
            if self._use_local_huggingface_snapshot(repo_id, source):
                return
            if download_source == "modelscope":
                self._download_model_from_modelscope(repo_id, source)
            else:
                self._download_model_from_huggingface(repo_id, endpoint, source)
        except Exception as e:
            message = format_model_download_error(e, repo_id, source)
            self._emit_download_progress(
                "error",
                repo_id,
                source,
                message=message,
            )
            raise RuntimeError(message) from e

    def _use_local_huggingface_snapshot(self, repo_id: str, source: str) -> bool:
        try:
            from huggingface_hub import snapshot_download

            cached_path = snapshot_download(
                repo_id,
                cache_dir=str(self._model_dir),
                allow_patterns=FASTER_WHISPER_MODEL_FILES,
                local_files_only=True,
            )
            if self._snapshot_has_required_model_files(cached_path):
                self._model_path = cached_path
                self._emit_download_progress(
                    "complete",
                    repo_id,
                    source,
                    downloaded_bytes=0,
                    total_bytes=0,
                    percent=100.0,
                    message="已使用本地模型缓存",
                )
                logger.info("已使用本地 Whisper 模型缓存: {}", cached_path)
                return True
            logger.warning("本地 Whisper 模型缓存不完整: {}", cached_path)
        except Exception as cache_error:
            logger.info("未找到完整本地 Whisper 模型缓存: {}", cache_error)
        return False

    def _download_model_from_huggingface(self, repo_id: str, endpoint: str, source: str):
        from huggingface_hub import snapshot_download

        from voxgo.network import configure_hub_downloads
        configure_hub_downloads()
        self._model_path = snapshot_download(
            repo_id,
            cache_dir=str(self._model_dir),
            allow_patterns=FASTER_WHISPER_MODEL_FILES,
            endpoint=endpoint or None,
            max_workers=4,
            tqdm_class=self._progress_tqdm_class(repo_id, source),
        )
        self._emit_download_progress(
            "complete",
            repo_id,
            source,
            downloaded_bytes=0,
            total_bytes=0,
            percent=100.0,
            message="模型缓存已就绪",
        )
        logger.info("Whisper 模型缓存已就绪: {}", repo_id)

    def _download_model_from_modelscope(self, repo_id: str, source: str):
        model_dir = self._modelscope_model_dir(repo_id)
        if self._snapshot_has_required_model_files(str(model_dir)):
            self._model_path = str(model_dir)
            self._emit_download_progress(
                "complete",
                repo_id,
                source,
                downloaded_bytes=0,
                total_bytes=0,
                percent=100.0,
                message="已使用 ModelScope 本地模型缓存",
            )
            logger.info("已使用 ModelScope 本地模型缓存: {}", model_dir)
            return

        model_dir.mkdir(parents=True, exist_ok=True)
        files = self._modelscope_model_files(repo_id)
        total_bytes = sum(int(file_info["Size"]) for file_info in files)
        downloaded_bytes = 0
        for file_info in files:
            dest = model_dir / file_info["Path"]
            expected_size = int(file_info["Size"])
            if dest.is_file() and dest.stat().st_size == expected_size:
                downloaded_bytes += expected_size

        self._emit_download_progress(
            "downloading",
            repo_id,
            source,
            downloaded_bytes=downloaded_bytes,
            total_bytes=total_bytes,
            percent=(downloaded_bytes / total_bytes * 100.0) if total_bytes else 0.0,
            message="正在从 ModelScope 下载模型文件",
        )

        for file_info in files:
            file_path = file_info["Path"]
            expected_size = int(file_info["Size"])
            dest = model_dir / file_path
            if dest.is_file() and dest.stat().st_size == expected_size:
                continue

            if dest.exists():
                dest.unlink()
            part_path = dest.with_suffix(dest.suffix + ".part")
            if part_path.exists():
                part_path.unlink()
            dest.parent.mkdir(parents=True, exist_ok=True)

            url = self._modelscope_resolve_url(repo_id, file_path)
            logger.info("从 ModelScope 下载模型文件: {} -> {}", file_path, dest)
            request = Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urlopen(request, timeout=30) as response, part_path.open("wb") as output:
                    while True:
                        chunk = response.read(DOWNLOAD_CHUNK_SIZE)
                        if not chunk:
                            break
                        output.write(chunk)
                        downloaded_bytes += len(chunk)
                        self._emit_download_progress(
                            "downloading",
                            repo_id,
                            source,
                            downloaded_bytes=downloaded_bytes,
                            total_bytes=total_bytes,
                            percent=(downloaded_bytes / total_bytes * 100.0) if total_bytes else 0.0,
                            message=f"正在下载 {file_path}",
                        )
            except (HTTPError, URLError, TimeoutError, OSError) as error:
                raise RuntimeError(f"ModelScope 下载 {file_path} 失败: {error}") from error

            actual_size = part_path.stat().st_size
            if actual_size != expected_size:
                part_path.unlink(missing_ok=True)
                raise RuntimeError(
                    f"ModelScope 下载 {file_path} 不完整: {actual_size} / {expected_size} bytes"
                )
            part_path.replace(dest)

        if not self._snapshot_has_required_model_files(str(model_dir)):
            raise RuntimeError("ModelScope 模型文件下载完成后仍不完整")

        self._model_path = str(model_dir)
        self._emit_download_progress(
            "complete",
            repo_id,
            source,
            downloaded_bytes=total_bytes,
            total_bytes=total_bytes,
            percent=100.0,
            message="ModelScope 模型缓存已就绪",
        )
        logger.info("ModelScope 模型缓存已就绪: {}", model_dir)

    def _modelscope_model_files(self, repo_id: str) -> list:
        url = self._modelscope_file_list_url(repo_id)
        request = Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"ModelScope 文件列表获取失败: {error}") from error

        if int(payload.get("Code", 0)) != 200:
            raise RuntimeError(f"ModelScope 文件列表返回异常: {payload}")

        all_files = payload.get("Data", {}).get("Files", [])
        wanted = set(MODELSCOPE_MODEL_FILES + MODELSCOPE_OPTIONAL_MODEL_FILES)
        selected = [
            file_info
            for file_info in all_files
            if file_info.get("Path") in wanted
        ]
        found = {file_info.get("Path") for file_info in selected}
        missing = [name for name in MODELSCOPE_MODEL_FILES if name not in found]
        if missing:
            raise RuntimeError(f"ModelScope 仓库缺少必要模型文件: {', '.join(missing)}")
        return sorted(selected, key=lambda item: MODELSCOPE_MODEL_FILES.index(item["Path"]) if item["Path"] in MODELSCOPE_MODEL_FILES else 99)

    def _modelscope_model_dir(self, repo_id: str) -> Path:
        return self._model_dir / "modelscope" / repo_id.replace("\\", "/")

    def _modelscope_file_list_url(self, repo_id: str) -> str:
        return f"{MODELSCOPE_BASE_URL}/api/v1/models/{_quote_repo_id(repo_id)}/repo/files?Revision={MODELSCOPE_REVISION}"

    def _modelscope_resolve_url(self, repo_id: str, file_path: str) -> str:
        return f"{MODELSCOPE_BASE_URL}/models/{_quote_repo_id(repo_id)}/resolve/{MODELSCOPE_REVISION}/{quote(file_path, safe='/')}"

    def _snapshot_has_required_model_files(self, snapshot_path: str) -> bool:
        path = Path(snapshot_path)
        return (
            (path / "config.json").is_file()
            and (path / "model.bin").is_file()
            and (
                (path / "tokenizer.json").is_file()
                or any(path.glob("vocabulary.*"))
            )
        )

    def _model_repo_id(self) -> Optional[str]:
        model_size = (self._effective_model_size() or "").strip()
        if not model_size:
            return None

        model_path = Path(model_size).expanduser()
        if model_path.exists():
            return None

        if "/" in model_size.replace("\\", "/"):
            return model_size.replace("\\", "/")

        repo_id = FASTER_WHISPER_MODEL_REPOS.get(model_size)
        if repo_id:
            return repo_id
        return None

    def _effective_download_endpoint(self) -> str:
        configured = normalize_model_download_endpoint(
            getattr(self.config, "model_download_endpoint", "")
        )
        if configured:
            return configured
        return normalize_model_download_endpoint(os.environ.get("HF_ENDPOINT", ""))

    def _effective_download_source(self) -> str:
        return normalize_model_download_source(
            getattr(self.config, "model_download_source", "modelscope"),
            getattr(self.config, "model_download_endpoint", ""),
        )

    def _progress_tqdm_class(self, repo_id: str, source: str):
        callback = self._download_progress_callback
        model_name = self._effective_model_size()

        try:
            from tqdm.auto import tqdm as base_tqdm
        except Exception:
            return None

        if callback is None:
            return base_tqdm

        class DownloadProgressTqdm(base_tqdm):
            def __init__(self, *args, **kwargs):
                self._is_bytes_progress = kwargs.get("unit") == "B"
                kwargs["file"] = _TqdmOutputSink()
                kwargs.setdefault("leave", False)
                super().__init__(*args, **kwargs)
                if self._is_bytes_progress:
                    self._emit("downloading")

            def update(self, n=1):
                result = super().update(n)
                if self._is_bytes_progress:
                    self._emit("downloading")
                return result

            def refresh(self, *args, **kwargs):
                result = super().refresh(*args, **kwargs)
                if getattr(self, "_is_bytes_progress", False):
                    self._emit("downloading")
                return result

            def set_description(self, desc=None, refresh=True):
                result = super().set_description(desc=desc, refresh=refresh)
                if getattr(self, "_is_bytes_progress", False) and desc:
                    # A completed file is not a completed model snapshot.
                    self._emit("downloading")
                return result

            def _emit(self, status: str):
                total = int(self.total or 0)
                downloaded = int(self.n or 0)
                percent = (downloaded / total * 100.0) if total else 0.0
                callback(ModelDownloadProgress(
                    status=status,
                    model_name=model_name,
                    repo_id=repo_id,
                    source=source,
                    downloaded_bytes=downloaded,
                    total_bytes=total,
                    percent=percent,
                    message="正在下载模型文件" if status == "downloading" else "模型下载完成",
                    progress_scope="file",
                ))

        return DownloadProgressTqdm

    def _emit_download_progress(
        self,
        status: str,
        repo_id: str,
        source: str,
        downloaded_bytes: int = 0,
        total_bytes: int = 0,
        percent: float = 0.0,
        message: str = "",
    ):
        if self._download_progress_callback is None:
            return
        try:
            self._download_progress_callback(ModelDownloadProgress(
                status=status,
                model_name=self._effective_model_size(),
                repo_id=repo_id,
                source=source,
                downloaded_bytes=downloaded_bytes,
                total_bytes=total_bytes,
                percent=percent,
                message=message,
            ))
        except Exception:
            # Presentation failures must not abort a download or a loaded model.
            logger.warning("Model preparation status update failed")

    def _model_load_candidates(self):
        configured_device = (self.config.device or "auto").strip().lower()
        if self._cuda_runtime_disabled and configured_device in ("auto", "cuda"):
            logger.warning("CUDA runtime failed during transcription; using CPU for the rest of this session")
            self._record_cpu_fallback_notice(
                "cuda_runtime_disabled",
                "CUDA 运行时在识别过程中失败，本次会话已自动降级到 CPU。请检查本机或 App 随包的 CUDA DLL 是否完整。",
            )
            return [("cpu", "int8")]
        if configured_device == "auto":
            if self.config.auto_cpu_fallback:
                return [("cpu", "int8")]
            if not self._is_cuda_runtime_available():
                self._record_cpu_fallback_notice(
                    "cuda_unavailable",
                    "GPU/CUDA is not available, so VoxGo is using CPU. No usable NVIDIA CUDA device was detected.",
                )
                logger.info("未检测到可用 CUDA 运行环境，Whisper 使用 CPU")
                return [("cpu", "int8")]
            return [
                *self._compute_candidates_for_device("cuda"),
                ("cpu", "int8"),
            ]

        candidates = self._compute_candidates_for_device(configured_device)
        if configured_device != "cpu":
            candidates.append(("cpu", "int8"))
        elif candidates[0][1] != "int8":
            candidates.append(("cpu", "int8"))
        return candidates

    def _is_cuda_runtime_available(self) -> bool:
        return cuda_device_available()

    def _compute_candidates_for_device(self, device: str) -> list:
        configured = (self.config.compute_type or "auto").strip().lower()
        if configured not in ("", "auto", "default"):
            return [(device, configured)]
        if device == "cuda":
            return [("cuda", "float16"), ("cuda", "int8_float16"), ("cuda", "float32")]
        return [(device, "int8")]

    def _model_runtime_options(self, device: str) -> dict:
        cpu_threads = self._resolved_cpu_threads()
        num_workers = max(1, min(2, int(getattr(self.config, "num_workers", 1) or 1)))
        options = {"num_workers": num_workers}
        if device == "cpu":
            options["cpu_threads"] = cpu_threads
        return options

    def _resolved_cpu_threads(self) -> int:
        return normalize_cpu_threads(self.config.cpu_threads)

    def _initial_prompt(self) -> Optional[str]:
        custom_prompt = (self.config.initial_prompt or "").strip()
        if custom_prompt:
            return custom_prompt
        profile = (self.config.prompt_profile or "none").strip().lower()
        if profile == "game" and self._effective_model_size().lower().endswith(".en"):
            return GAME_EN_INITIAL_PROMPT
        return PROMPT_PROFILES.get(profile)

    def _resample_to_16k(self, audio_array: np.ndarray, sample_rate: int) -> np.ndarray:
        if sample_rate == 16000:
            return audio_array.astype(np.float32, copy=False)

        original_len = len(audio_array)
        try:
            resampled = soxr.resample(
                audio_array,
                sample_rate,
                16000,
                quality="soxr_hq",
            ).astype(np.float32, copy=False)
            resampled = _fix_resampled_length(
                resampled,
                int(np.ceil(original_len * 16000 / sample_rate)),
            )
            logger.debug(
                "soxr 重采样: {}Hz -> 16000Hz, {} -> {} 点",
                sample_rate,
                original_len,
                len(resampled),
            )
            return resampled
        except Exception as e:
            logger.warning("soxr 重采样失败，退回线性插值: {}", e)
            target_len = int(original_len * 16000 / sample_rate)
            x_old = np.linspace(0, 1, original_len, dtype=np.float32)
            x_new = np.linspace(0, 1, target_len, dtype=np.float32)
            resampled = np.interp(x_new, x_old, audio_array).astype(np.float32)
            logger.debug(
                "线性插值重采样: {}Hz -> 16000Hz, {} -> {} 点",
                sample_rate,
                original_len,
                len(resampled),
            )
            return resampled

    def _normalize_for_transcription(self, audio_array: np.ndarray) -> np.ndarray:
        if not self.config.normalize_audio or len(audio_array) == 0:
            return audio_array.astype(np.float32, copy=False)

        audio_array = audio_array.astype(np.float32, copy=False)
        rms = float(np.sqrt(np.mean(audio_array ** 2)))
        rms_dbfs = 20 * np.log10(max(rms, 1e-10))
        min_gain_rms = float(getattr(self.config, "min_gain_rms_dbfs", -50.0))
        target_rms = float(getattr(self.config, "target_rms_dbfs", -20.0))
        max_gain = max(0.0, float(getattr(self.config, "max_gain_db", 12.0)))

        if rms_dbfs < min_gain_rms:
            logger.debug("跳过识别前增益: rms={:.1f} dBFS 低于 {:.1f} dBFS", rms_dbfs, min_gain_rms)
            return audio_array

        gain_db = min(max_gain, max(0.0, target_rms - rms_dbfs))
        if gain_db <= 0.1:
            return audio_array

        gain = 10 ** (gain_db / 20)
        normalized = np.clip(audio_array * gain, -1.0, 1.0).astype(np.float32, copy=False)
        logger.debug(
            "识别前增益: rms={:.1f} dBFS -> target={:.1f} dBFS, gain={:.1f} dB",
            rms_dbfs,
            target_rms,
            gain_db,
        )
        return normalized

    def transcribe_audio_bytes(self, audio_bytes: bytes, sample_rate: int = 44100) -> str:
        """将音频字节转录为文字"""
        return self.transcribe_audio_bytes_with_language(audio_bytes, sample_rate).text

    def transcribe_audio_bytes_with_language(
        self,
        audio_bytes: bytes,
        sample_rate: int = 44100,
        language_override: str = None,
        config_override=None,
        *, closed_short=False, incremental=False, game_pad=False,
    ) -> TranscriptionResult:
        """将音频字节转录为文字，并返回 Whisper 检测到的语言。"""
        self._apply_pending_config(config_override)
        if self.model_updates:
            self.model_updates.last_speech = time.monotonic()
        if not self._initialized:
            self.initialize()

        # 将字节转换为 numpy 数组
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0

        # 重采样到 16kHz（Whisper 要求）
        audio_array = self._resample_to_16k(audio_array, sample_rate)
        # Supply left context to the decoder without delaying capture or
        # borrowing any samples from the preceding speaker.
        if incremental and closed_short and .90 <= len(audio_array) / 16000 <= 1.5:
            audio_array = np.pad(audio_array, (3840, 0))
        audio_array = self._normalize_for_transcription(audio_array)
        if game_pad and not closed_short and incremental and len(audio_array) <= 26400:
            audio_array = np.pad(audio_array, (3840, 1920))

        # 转录
        configured_language = self.config.language if language_override is None else language_override
        error = whisper_model_error(self._effective_model_size(), self.config.source_language or configured_language)
        if error and (self.config.source_language or configured_language) not in {"", "auto"}:
            raise WhisperLanguageCapabilityError(error)
        self._validate_native_model_language(self.config.source_language or configured_language)
        language = None if configured_language in (None, "", "auto") else configured_language
        initial_prompt = self._initial_prompt()
        try:
            options = {"closed_short": True} if closed_short else {}
            if incremental:
                options["incremental"] = True
            # At most two managed releases and the bundled Base.
            for _ in range(3):
                try:
                    result = self._transcribe_audio_array(audio_array, language, initial_prompt, **options)
                    break
                except Exception:
                    if self._managed is None:
                        raise
                    self.model_updates.reject(self._managed)
                    self.cleanup()
                    self.initialize()
            else:
                raise RuntimeError("No usable speech model after rollback")
        except Exception as e:
            if self.runtime_device == "cuda" and self._is_cuda_transcription_runtime_error(e):
                logger.warning("CUDA transcription failed; falling back to CPU for this session: {}", e)
                self._cuda_runtime_disabled = True
                self.cleanup()
                self.initialize()
                result = self._transcribe_audio_array(audio_array, language, initial_prompt)
            else:
                raise
        if self._inference_device_callback and self._runtime_device in ("cuda", "cpu"):
            try:
                self._inference_device_callback(self._runtime_device)
            except Exception as exc:
                logger.debug("ASR device observation failed: {}", exc)
        if (self._english_fast_path_used and self.config.pure_english_environment
                and self.config.source_language == "en"
                and getattr(getattr(self._model, "model", None), "is_multilingual", None) is False):
            try:
                self._english_fast_path_used()
            except Exception as exc:
                logger.debug("English fast path observation failed: {}", exc)
        return result

    def _transcribe_audio_array(
        self,
        audio_array: np.ndarray,
        language: Optional[str],
        initial_prompt: Optional[str],
        *, closed_short=False, incremental=False,
    ) -> TranscriptionResult:
        start_time = time.time()
        game = incremental and getattr(self.config, "game_scene", "general") != "general"
        if game:
            language, initial_prompt = "en", None
        model = self._model
        if self._transcription_adapter is not None:
            model = self._transcription_adapter(model, self.config, self._runtime_device)
        elif incremental and language is None:
            # Each snapshot gets its own encoding. Share it only within this
            # call, with strict (>= .90) English detection or native fallback.
            from voxgo.asr.encoder_reuse import EncoderReuse, supports_english_fast
            if supports_english_fast(self.config, self._runtime_device):
                model = EncoderReuse(enabled=True)(model, self.config, self._runtime_device)
        elif getattr(self.config, "experimental_english_fast", False) is True and language is None:
            from voxgo.asr.encoder_reuse import experimental_english_model
            model = experimental_english_model(model, self.config, self._runtime_device, closed_short=closed_short)
        decode_options = {}
        if incremental and len(audio_array) <= 2 * 16000:
            # Cap pathological decoding on brief bursts. Keep enough room
            # for the existing repetition detector and ordinary repetitions.
            decode_options["max_new_tokens"] = 96
            if closed_short and language == "en" and len(audio_array) < .90 * 16000:
                decode_options["without_timestamps"] = True
        if game:
            decode_options.update(without_timestamps=True, max_new_tokens=40 if len(audio_array) <= 25600 else 72)
        segments, info = model.transcribe(
            audio_array,
            language=language,
            beam_size=self.config.beam_size,
            vad_filter=self.config.vad_filter,
            vad_parameters=self.config.vad_parameters if self.config.vad_filter else None,
            initial_prompt=initial_prompt,
            condition_on_previous_text=self.config.condition_on_previous_text,
            temperature=self.config.temperature,
            no_speech_threshold=self.config.no_speech_threshold,
            log_prob_threshold=self.config.log_prob_threshold,
            compression_ratio_threshold=self.config.compression_ratio_threshold,
            **decode_options,
        )

        # 合并所有片段
        text_parts = []
        segment_count = 0
        avg_logprob_values = []
        no_speech_values = []
        compression_values = []
        for segment in segments:
            text_parts.append(segment.text.strip())
            segment_count += 1
            avg_logprob_values.append(float(getattr(segment, "avg_logprob", 0.0) or 0.0))
            no_speech_values.append(float(getattr(segment, "no_speech_prob", 0.0) or 0.0))
            compression_values.append(float(getattr(segment, "compression_ratio", 0.0) or 0.0))

        full_text = " ".join(text_parts)
        elapsed = time.time() - start_time

        detected_language = getattr(info, "language", "") or ""
        language_probability = float(getattr(info, "language_probability", 0.0) or 0.0)
        avg_logprob = sum(avg_logprob_values) / len(avg_logprob_values) if avg_logprob_values else 0.0
        no_speech_prob = max(no_speech_values) if no_speech_values else 0.0
        compression_ratio = max(compression_values) if compression_values else 0.0
        duration_seconds = len(audio_array) / 16000.0 if len(audio_array) else 0.0
        try:
            runaway_guarded = is_runaway_repetition(
                full_text, duration_seconds=duration_seconds, compression_ratio=compression_ratio
            )
        except Exception:
            runaway_guarded = False
            logger.warning("ASR repetition guard failed; keeping transcription")
        if runaway_guarded:
            logger.warning(
                "Discarding extreme ASR repetition: words={}, duration={:.2f}s, compression={:.2f}",
                len(full_text.split()), duration_seconds, compression_ratio,
            )
        logger.debug(
            "transcription complete: chars={}, language={}, prob={:.2f}, avg_logprob={:.2f}, no_speech={:.2f}, compression={:.2f}, segments={}, elapsed={:.2f}s",
            0 if runaway_guarded else len(full_text),
            detected_language,
            language_probability,
            avg_logprob,
            no_speech_prob,
            compression_ratio,
            segment_count,
            elapsed,
        )
        return TranscriptionResult(
            "" if runaway_guarded else full_text,
            detected_language,
            language_probability,
            avg_logprob=avg_logprob,
            no_speech_prob=no_speech_prob,
            compression_ratio=compression_ratio,
            segment_count=segment_count,
            duration_seconds=duration_seconds,
            raw_text=full_text,
            runaway_guarded=runaway_guarded,
        )

    def transcribe_audio_file(self, audio_file: str) -> str:
        """转录音频文件"""
        self._apply_pending_config()
        if not self._initialized:
            self.initialize()

        start_time = time.time()
        language = None if self.config.language in (None, "", "auto") else self.config.language
        initial_prompt = self._initial_prompt()
        segments, info = self._model.transcribe(
            audio_file,
            language=language,
            beam_size=self.config.beam_size,
            vad_filter=self.config.vad_filter,
            vad_parameters=self.config.vad_parameters if self.config.vad_filter else None,
            initial_prompt=initial_prompt,
            condition_on_previous_text=self.config.condition_on_previous_text,
            temperature=self.config.temperature,
            no_speech_threshold=self.config.no_speech_threshold,
            log_prob_threshold=self.config.log_prob_threshold,
            compression_ratio_threshold=self.config.compression_ratio_threshold
        )

        text_parts = []
        for segment in segments:
            text_parts.append(segment.text.strip())

        full_text = " ".join(text_parts)
        elapsed = time.time() - start_time

        logger.info(f"文件转录完成: {len(full_text)} 字符, 耗时: {elapsed:.2f}s")
        return full_text

    async def transcribe_async(self, audio_bytes: bytes, sample_rate: int = 44100) -> str:
        """异步转录"""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self.transcribe_audio_bytes, audio_bytes, sample_rate
        )

    @property
    def runtime_device(self) -> str:
        return self._runtime_device or str(getattr(self.config, "device", "") or "")

    @property
    def runtime_compute_type(self) -> str:
        return self._runtime_compute_type or str(getattr(self.config, "compute_type", "") or "")

    def get_model_info(self) -> dict:
        """获取模型信息"""
        if not self._initialized:
            return {"status": "not_initialized"}
        return {
            "model_size": self._effective_model_size(),
            "configured_model_size": self.config.model_size,
            "fast_model_size": getattr(self.config, "fast_model_size", ""),
            "english_model_size": getattr(self.config, "english_model_size", ""),
            "fast_english_model_size": getattr(self.config, "fast_english_model_size", ""),
            "device": self.runtime_device,
            "compute_type": self.runtime_compute_type,
            "runtime_device": self.runtime_device,
            "runtime_compute_type": self.runtime_compute_type,
            "configured_device": self.config.device,
            "configured_compute_type": self.config.compute_type,
            "language": self.config.language,
            "prompt_profile": self.config.prompt_profile,
        }

    def _effective_model_size(self) -> str:
        active = str(getattr(self.config, "active_model_size", "") or "").strip()
        if active:
            return active
        return self._configured_model_size()

    def _validate_native_model_language(self, source: str):
        # Also catch renamed local English-only models, not just '.en' IDs.
        native = getattr(getattr(self, "_model", None), "model", None)
        if source not in {"", "auto", "en"} and getattr(native, "is_multilingual", None) is False:
            raise WhisperLanguageCapabilityError("[未识别] 此模型仅支持英语。This language requires a multilingual Whisper model.")

    def _configured_model_size(self) -> str:
        return str(getattr(self.config, "model_size", "small") or "small").strip() or "small"

    def _fallback_model_size(self, failed_model: str) -> str:
        failed = str(failed_model or "").strip()
        configured = self._configured_model_size()
        english_models = {
            str(getattr(self.config, "english_model_size", "") or "").strip(),
            str(getattr(self.config, "fast_english_model_size", "") or "").strip(),
        }
        if failed and failed in english_models and failed != configured:
            return configured
        return ""

    def cleanup(self):
        """清理资源"""
        self._managed = None
        self._model = None
        self._model_path = None
        self._loaded_model_size = ""
        self._runtime_device = ""
        self._runtime_compute_type = ""
        self._initialized = False


# VAD 参数配置
DEFAULT_VAD_PARAMS = {
    "threshold": 0.5,
    "min_speech_duration_ms": 250,
    "max_speech_duration_s": 8,
    "min_silence_duration_ms": 2000,
    "speech_pad_ms": 400
}


def sanitize_vad_parameters(vad_parameters: Optional[dict]) -> Optional[dict]:
    if not vad_parameters:
        return vad_parameters
    if VadOptions is None:
        return dict(vad_parameters)
    try:
        supported_keys = set(inspect.signature(VadOptions).parameters)
    except Exception:
        return dict(vad_parameters)
    cleaned = {
        key: value
        for key, value in dict(vad_parameters).items()
        if key in supported_keys
    }
    removed = sorted(set(vad_parameters) - set(cleaned))
    if removed:
        logger.debug("忽略当前 faster-whisper 不支持的 VAD 参数: {}", ", ".join(removed))
    return cleaned


def _fix_resampled_length(audio_array: np.ndarray, target_len: int) -> np.ndarray:
    """Match librosa's default fixed-length soxr output."""
    if len(audio_array) == target_len:
        return audio_array
    if len(audio_array) > target_len:
        return audio_array[:target_len].astype(np.float32, copy=False)
    return np.pad(audio_array, (0, target_len - len(audio_array))).astype(np.float32, copy=False)


def normalize_model_download_endpoint(value: str) -> str:
    endpoint = (value or "").strip()
    if endpoint.lower() in ("official", "huggingface", "huggingface.co", "default", "none"):
        return ""
    if not endpoint:
        return ""
    aliases = {
        "hf-mirror": "https://hf-mirror.com",
        "hf-mirror.com": "https://hf-mirror.com",
        "mirror": "https://hf-mirror.com",
        "china": "https://hf-mirror.com",
        "cn": "https://hf-mirror.com",
    }
    endpoint = aliases.get(endpoint.lower(), endpoint)
    endpoint = endpoint.rstrip("/")
    if endpoint in ("https://huggingface.co", "http://huggingface.co"):
        return ""
    if not endpoint.startswith(("http://", "https://")):
        endpoint = "https://" + endpoint
    return endpoint.rstrip("/")


def normalize_model_download_source(source: str, endpoint: str = "") -> str:
    value = (source or "").strip().lower().replace("-", "_")
    normalized_endpoint = normalize_model_download_endpoint(endpoint)
    if not value and normalized_endpoint:
        return MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT
    aliases = {
        "": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "default": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "china": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "cn": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "domestic": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "modelscope": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "model_scope": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "ms": MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE,
        "official": MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
        "huggingface": MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
        "huggingface.co": MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
        "hugging_face": MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
        "hf": MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
        "none": MODEL_DOWNLOAD_SOURCE_HUGGINGFACE,
        "custom": MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
        "custom_hf": MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
        "custom_huggingface": MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
        "custom_hugging_face": MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
        "custom_hf_endpoint": MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT,
    }
    if value in aliases:
        normalized = aliases[value]
    elif value in MODEL_DOWNLOAD_SOURCES:
        normalized = value
    else:
        normalized = MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT if normalized_endpoint else MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE

    if normalized == MODEL_DOWNLOAD_SOURCE_HUGGINGFACE and normalized_endpoint:
        return MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT
    if normalized == MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT and not normalized_endpoint:
        return MODEL_DOWNLOAD_SOURCE_HUGGINGFACE
    return normalized


def describe_model_download_source(source: str = "", endpoint: str = "") -> str:
    raw_source = (source or "").strip()
    source_aliases = {
        "",
        "default",
        "china",
        "cn",
        "domestic",
        "modelscope",
        "model_scope",
        "ms",
        "official",
        "huggingface",
        "huggingface.co",
        "hugging_face",
        "hf",
        "none",
        "custom",
        "custom_hf",
        "custom_huggingface",
        "custom_hugging_face",
        "custom_hf_endpoint",
    }
    source_key = raw_source.lower().replace("-", "_")
    if endpoint == "" and raw_source and source_key not in source_aliases and source_key not in MODEL_DOWNLOAD_SOURCES:
        endpoint = raw_source
        source = MODEL_DOWNLOAD_SOURCE_CUSTOM_HF_ENDPOINT

    source = normalize_model_download_source(source, endpoint)
    endpoint = normalize_model_download_endpoint(endpoint)
    if source == MODEL_DOWNLOAD_SOURCE_MODEL_SCOPE:
        return "ModelScope 国内源"
    if source == MODEL_DOWNLOAD_SOURCE_HUGGINGFACE:
        return "官方 Hugging Face"
    if endpoint == "https://hf-mirror.com":
        return "自定义 Hugging Face Endpoint: hf-mirror.com"
    return f"自定义 Hugging Face Endpoint: {endpoint}" if endpoint else "自定义 Hugging Face Endpoint"


def format_model_download_error(error: Exception, repo_id: str, source: str) -> str:
    error_text = str(error).strip() or repr(error)
    return (
        "模型下载失败\n"
        f"模型: {repo_id}\n"
        f"来源: {source}\n"
        f"错误: {type(error).__name__}: {error_text}\n"
        "可以在设置里切换模型下载源后重启；大陆网络优先选择 ModelScope 国内源。"
        "如果程序已退出，也可以编辑 user_settings.json 或 config.json 里的 "
        "whisper.model_download_source 后再启动，或改用 full 包。"
    )


def _quote_repo_id(repo_id: str) -> str:
    return quote((repo_id or "").replace("\\", "/"), safe="/")


def is_likely_asr_hallucination(text: str) -> bool:
    normalized = " ".join((text or "").strip().casefold().split())
    if not normalized:
        return True
    if normalized in ASR_HALLUCINATION_PATTERNS:
        return True
    return any(pattern in normalized for pattern in ASR_HALLUCINATION_PATTERNS)


def normalize_transcript_for_repeat(text: str) -> str:
    """Normalize ASR text for short-window duplicate suppression."""
    normalized = " ".join((text or "").strip().casefold().split())
    return REPEAT_NORMALIZE_RE.sub("", normalized)


def _is_short_repeated_game_command(text: str) -> bool:
    """Keep brief repeated callouts even when Whisper marks them as quiet."""
    words = re.findall(r"[A-Za-z]+", (text or "").casefold())
    return 1 < len(words) <= 4 and len(set(words)) == 1 and words[0] in {
        "go", "push", "run", "no", "yes", "gg", "nt", "wp", "mid",
    }


def _is_repeated_noise_transcript(text: str) -> bool:
    if _is_short_repeated_game_command(text):
        return False
    compact = normalize_transcript_for_repeat(text)
    if len(compact) < 6:
        return False
    if REPEATED_NOISE_RUN_RE.search(compact):
        return True
    return len(set(compact)) <= 2 and len(compact) >= 8


def _repeat_unit(text: str) -> str:
    compact = normalize_transcript_for_repeat(text)
    if compact == "okay":
        return "ok"
    return compact


def _repeated_phrase_count(text: str) -> int:
    stripped = (text or "").strip()
    if not stripped:
        return 0
    units = [
        _repeat_unit(part)
        for part in REPEATED_PHRASE_SPLIT_RE.split(stripped)
        if _repeat_unit(part)
    ]
    if len(units) < 2:
        return 0
    counts = {}
    for unit in units:
        counts[unit] = counts.get(unit, 0) + 1
    return max(counts.values(), default=0)


def _is_repeated_phrase_transcript(text: str, min_repeats: int = 3) -> bool:
    stripped = (text or "").strip()
    if not stripped:
        return False
    units = [
        _repeat_unit(part)
        for part in REPEATED_PHRASE_SPLIT_RE.split(stripped)
        if _repeat_unit(part)
    ]
    if len(units) < min_repeats:
        return False
    counts = {}
    for unit in units:
        counts[unit] = counts.get(unit, 0) + 1
    top_count = max(counts.values(), default=0)
    if top_count >= min_repeats and top_count / max(1, len(units)) >= 0.55:
        return True
    return len(units) >= 5 and len(counts) <= 2 and top_count >= 3


def _is_global_short_or_suspicious_transcript(text: str) -> bool:
    stripped = (text or "").strip()
    compact = normalize_transcript_for_repeat(stripped)
    if not compact:
        return True

    lowered = compact.casefold()
    if lowered in GLOBAL_ASR_ALLOWED_SHORT_TRANSCRIPTS:
        return False
    if lowered in GLOBAL_ASR_SUSPICIOUS_SHORT_TRANSCRIPTS:
        return True
    if len(compact) <= GLOBAL_ASR_SHORT_COMPACT_MAX_LEN:
        return True

    words = [part for part in re.split(r"\s+", stripped) if part]
    return len(words) <= 2 and len(compact) <= GLOBAL_ASR_SHORT_COMPACT_MAX_LEN + 4


def _is_suspicious_noise_token(text: str) -> bool:
    compact = normalize_transcript_for_repeat(text)
    if not compact:
        return True
    lowered = compact.casefold()
    return lowered in GLOBAL_ASR_NOISE_TOKENS or lowered in SHORT_ASR_FILLER_PATTERNS


def _normalize_filter_language(value: str) -> str:
    return normalize_language_code(value)


def _is_short_anomalous_transcript(text: str) -> bool:
    stripped = (text or "").strip()
    compact = normalize_transcript_for_repeat(stripped)
    if not compact:
        return True

    lowered = compact.casefold()
    if lowered in SHORT_ASR_FILLER_PATTERNS:
        return True

    allowed_short = {
        "gg",
        "nt",
        "wp",
        "ok",
        "go",
        "no",
        "yes",
        "run",
        "push",
        "mid",
    }
    if lowered in allowed_short:
        return False

    if len(compact) <= 1:
        return True

    # Hangul and Cyrillic short callouts are words too. Keep all thresholds.
    has_cjk = bool(re.search(r"[\u3040-\u30ff\u3400-\u9fff\u1100-\u11ff\u3130-\u318f\uac00-\ud7af\u0400-\u052f]", stripped))
    has_latin = bool(LATIN_RE.search(stripped))
    has_digit = any(char.isdigit() for char in stripped)
    if len(compact) <= 3 and not has_digit:
        if not has_cjk and not has_latin:
            return True
        if len(set(compact)) == 1:
            return True

    return False


def should_drop_transcription_result(
    result: TranscriptionResult,
    expected_language: str = "",
    recent_texts=None,
    config: WhisperConfig = None,
) -> str:
    """Return a drop reason for likely ASR false positives after recognition."""
    text = (getattr(result, "text", "") or "").strip()
    if getattr(result, "runaway_guarded", False):
        return "global_asr_runaway_repetition"
    if not text:
        return "识别文本为空"
    short_game_callout = _is_short_repeated_game_command(text)
    no_speech_prob = float(getattr(result, "no_speech_prob", 0.0) or 0.0)
    avg_logprob = float(getattr(result, "avg_logprob", 0.0) or 0.0)
    if _is_repeated_noise_transcript(text):
        return "global_asr_repeated_noise"
    if not short_game_callout and no_speech_prob >= 0.55 and _is_repeated_phrase_transcript(text, min_repeats=2):
        return f"global_asr_no_speech_repeated_phrase no_speech={no_speech_prob:.2f}"
    # Keep the older phrase-loop protection for longer multilingual output.
    # The three or four repeated callouts common in games stay valid.
    if len(text) >= 30 and _is_repeated_phrase_transcript(text, min_repeats=5):
        return f"global_asr_repeated_phrase repeats={_repeated_phrase_count(text)}"
    if _is_suspicious_noise_token(text) and (
        no_speech_prob >= GLOBAL_ASR_NOISE_TOKEN_NO_SPEECH_THRESHOLD
        or avg_logprob <= GLOBAL_ASR_NOISE_TOKEN_LOGPROB_THRESHOLD
    ):
        return (
            "global_asr_noise_token "
            f"no_speech={no_speech_prob:.2f} avg_logprob={avg_logprob:.2f}"
        )
    if not short_game_callout and no_speech_prob >= GLOBAL_ASR_NO_SPEECH_SHORT_THRESHOLD and _is_global_short_or_suspicious_transcript(text):
        return f"global_asr_no_speech_short no_speech={no_speech_prob:.2f}"
    if not short_game_callout and avg_logprob <= GLOBAL_ASR_LOW_LOGPROB_SHORT_THRESHOLD and _is_global_short_or_suspicious_transcript(text):
        return f"global_asr_low_logprob_short avg_logprob={avg_logprob:.2f}"
    if is_likely_asr_hallucination(text):
        return "疑似 ASR 幻觉文本"
    if _is_short_anomalous_transcript(text):
        return "疑似短异常文本"

    compact = normalize_transcript_for_repeat(text)
    if compact:
        recent = list(recent_texts or [])
        recent_compact = [normalize_transcript_for_repeat(item) for item in recent]
        if compact in recent_compact and len(compact) <= 36:
            return "短时间重复识别文本"

    min_probability = float(getattr(config, "min_language_probability", 0.35) or 0.0)
    if min_probability > 0:
        probability = float(getattr(result, "language_probability", 0.0) or 0.0)
        detected = _normalize_filter_language(getattr(result, "language", ""))
        expected = _normalize_filter_language(expected_language)
        if 0 < probability < min_probability:
            if not expected or not detected or detected != expected or len(compact) <= 24:
                return f"语言置信度 {probability:.2f} < {min_probability:.2f}"

    return ""
