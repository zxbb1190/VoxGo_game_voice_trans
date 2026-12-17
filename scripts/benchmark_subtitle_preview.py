"""Opt-in live V1 requests from public fixtures through the real translator and offscreen Qt."""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch, Mock

from loguru import logger

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.evaluate_v1_models import MODEL, MODELS, URL, fixtures, is_placeholder_api_key
from voxgo.app import VoxGoApp
from voxgo.config.loader import load_config
from voxgo.runtime.events import TranscriptReady, TranslationPreview, TranslationReady
from voxgo.runtime.work_items import LatencyTrace


def synthetic_tracks():
    """Only the six reviewed Windows SAPI pairs may reach the online provider."""
    from scripts.complex_speech import sequences
    tracks = [data for group, _, data in sequences(ROOT, rounds=6) if group == "continuous"]
    digest = hashlib.sha256(b"".join(samples.tobytes() for samples, _ in tracks))
    if digest.hexdigest() != "25fcd5f36d9a5313f37feb26617d4915364026f2b99351a268a01cad2319058a":
        raise ValueError("Review synthetic fixtures first")
    return tracks


def replay_synthetic(app, qt, output, previews, final, events, results, profile):
    from scripts.benchmark_subtitle_paint import replay
    from voxgo.asr.whisper_engine import SpeechRecognizer
    tracks = synthetic_tracks()
    app._speech_recognizer = recognizer = SpeechRecognizer(app._settings.speech.whisper)
    observed, transcripts, rows = {}, [], []

    def record(ev):
        observed[ev.trace_id] = app._latency_traces[ev.trace_id]
        transcripts.append((ev.trace_id, ev.text))

    app._event_bus.subscribe(TranscriptReady, record)
    try:
        recognizer.initialize()
        app._start_speech_worker()
        for samples, lines in tracks:
            previews.clear()
            events.clear()
            results.clear()
            track = replay(app, qt, samples, lines, transcripts, final, observed)
            for row in track["timings"]:
                idx = row["id"]
                if not all(results[idx].startswith(part) for part in events.get(idx, [])):
                    raise ValueError("Unexpected preview")
                row["preview_lead_ms"] = round(1000 * (final[idx] - previews[idx]), 1) if idx in previews else None
            track.update(profile=profile, ids=[line.uid for line in lines])
            rows.append(track)
            output.write_text(json.dumps(rows, indent=2), encoding="utf8")
            print(track["ids"], [r["preview_lead_ms"] for r in track["timings"]], flush=True)
    finally:
        app._stop_speech_worker()
        recognizer.cleanup()


def run(settings, output, model_dir=None, profile=False, *, experiment=None):
    from PyQt5.QtWidgets import QApplication
    logger.remove()
    q = QApplication.instance() or QApplication([])
    if q.platformName() != "offscreen" or output.exists():
        raise ValueError("Requires offscreen Qt and a fresh output file")
    config = load_config(str(ROOT / "config.example.json"))
    local = json.loads(settings.read_text(encoding="utf-8-sig"))["translation"]
    key = str(local.get("api_key") or "").strip()
    if (local.get("endpoint") != URL or local.get("model") != MODEL or not key
            or is_placeholder_api_key(key) or config.translation.endpoint != URL):
        raise ValueError("Expected the configured default provider")
    config.translation = replace(config.translation, provider="openai_compatible", api_key=key, proxy_mode="direct",
                                 source_lang="en", target_lang="zh", context_messages=0, subtitle_prompt="v1",
                                 enable_local_phrase_cache=False)
    if model_dir:
        config.audio.sample_rate = 16000
        config.whisper.device, config.whisper.cpu_threads = "cpu", 2
        config.whisper.experimental_english_fast = profile
        config.whisper.local_files_only = True
        config.whisper.model_dir = str(model_dir.resolve())
        if config.translation.model != MODEL or config.audio.latency_mode != "fast":
            raise ValueError("Review defaults first")
    cases = fixtures()
    with (tempfile.TemporaryDirectory() as temp, patch.object(VoxGoApp, "_load_config", return_value=config),
          patch.object(VoxGoApp, "_runtime_dir", return_value=Path(temp)), patch.object(VoxGoApp, "_setup_logging"),
          patch("voxgo.app.apply_game_friendly_process_priority")):
        app = VoxGoApp()
        app._save_user_settings = app._setup_tray_icon = app._request_update_check = Mock()
        app._refresh_overlay_audio_devices = app._analytics_call = Mock()
        app._start_qt()
        app._tray_retry_timer.stop()
        app._running = True
        win = app._overlay
        previews, final, events, results, rows = {}, {}, {}, {}, []
        clock = time.monotonic if model_dir else time.perf_counter
        win.subtitle_preview_paint.connect(lambda idx: previews.setdefault(idx, clock()))
        win.subtitle_first_paint.connect(lambda idx: final.setdefault(idx, clock()))
        app._event_bus.subscribe(TranslationPreview, lambda ev: events.setdefault(ev.trace_id, []).append(ev.text))
        app._event_bus.subscribe(TranslationReady, lambda ev: results.setdefault(ev.trace_id, ev.translated))
        try:
            app._translation.initialize(config.translation)
            if experiment:
                return experiment(app, q, output, previews, final, results, cases)
            if model_dir:
                return replay_synthetic(app, q, output, previews, final, events, results, profile)
            for n, number in enumerate((1, 6, 9, 5, 11, 12)):
                idx = f"en-{number:03d}"
                mode = ("classic", "cinema")[n % 2]
                win.set_display_mode(mode)
                q.processEvents()
                for model in (MODEL, MODELS[2])[::1 if n % 2 == 0 else -1]:
                    app._translation.update_config(replace(config.translation, model=model))
                    trace = f"test-{len(rows)}"
                    start = time.perf_counter()
                    app._latency_traces[trace] = LatencyTrace(trace, time.time(), 0, source_lang="en",
                                                             target_lang="zh", latency_mode="fast")
                    app._handle_transcript_ready(TranscriptReady(cases[idx]["text"], "en", trace, .98,
                                                               "en", "zh", language_revision=app._session.revision))
                    while trace not in final and time.perf_counter() < start + 15:
                        q.processEvents()
                        if results.get(trace, "").startswith(("[翻译", "[未翻译]")):
                            q.processEvents()
                            break
                        time.sleep(.003)
                    parts, complete = events.get(trace, []), results.get(trace, "")
                    if trace in final and not all(complete.startswith(part) for part in parts):
                        raise ValueError("Draft differs from completed text")
                    def elapsed(stamps):
                        return round(1000 * (stamps[trace] - start), 1) if trace in stamps else None
                    row = dict(id=idx, mode=mode, model=model, updates=len(parts),
                               preview_ms=elapsed(previews), final_ms=elapsed(final))
                    rows.append(row)
                    output.write_text(json.dumps(rows, indent=2), encoding="utf8")
                    print(row, flush=True)
            if not final or not previews:
                raise RuntimeError("No measurable preview or completed subtitle")
        finally:
            app._translation.close()
            app._first_success.stop()
            win._allow_close = True
            win.close()
            q.removeEventFilter(app._message_style)
            q.processEvents()


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", required=True, type=Path)
    parser.add_argument("--run-live", required=True, action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--model-dir", type=Path, help="Replay six fixed SAPI pairs via CPU Whisper and the default model")
    parser.add_argument("--profile", action="store_true", help="Enable the experimental English CPU profile on SAPI")
    args = parser.parse_args()
    if args.profile and not args.model_dir:
        parser.error("--profile requires --model-dir")
    run(args.settings, args.output, args.model_dir, args.profile)
