"""Local, real-time PCM -> Whisper -> offline OPUS -> offscreen Qt paint."""
import argparse
import asyncio
from collections import Counter
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import Mock, patch

from loguru import logger
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.complex_speech import narration, sequences
from scripts.run_asr_benchmark import tokens, word_errors
from scripts.score_subtitle_prompts import latency
from voxgo.app import VoxGoApp
from voxgo.asr.encoder_reuse import EncoderReuse
from voxgo.asr.whisper_engine import SpeechRecognizer
from voxgo.audio.benchmark import load_benchmark_audio
from voxgo.audio.capture import SystemAudioCapture
from voxgo.config.loader import load_config
from voxgo.runtime.events import TranscriptReady
from voxgo.translation.local import LocalTranslationProvider


def coverage(lines, outputs):
    """One-to-one, ordered word alignment within one two-utterance track."""
    expected = [(i, word) for i, line in enumerate(lines) for word in tokens(line.text)]
    actual = [(i, word) for i, text in outputs for word in tokens(text)]
    matcher = SequenceMatcher(None, [w for _, w in expected], [w for _, w in actual], autojunk=False)
    hits = [[] for _ in lines]
    for a, b, length in matcher.get_matching_blocks():
        for offset in range(length):
            hits[expected[a + offset][0]].append(actual[b + offset][0])
    return [dict(words=len(tokens(line.text)), matched=len(found), events=list(dict.fromkeys(found)))
            for line, found in zip(lines, hits, strict=True)]


def pump(qt, deadline):
    while True:
        qt.processEvents()
        delay = deadline - time.perf_counter()
        if delay <= 0:
            return
        time.sleep(min(delay, .004))


def isolate_track(app, qt):
    # Two tracks can use the same words at different overlaps. They must not
    # share the live eight-second repeat filter, weak cooldown or translation state.
    if app._speech_pipeline.reset_for_language_switch("en", "zh", app._session.revision):
        raise RuntimeError("Previous track did not drain")
    app._translation.clear_context()
    app._overlay._signals.clear_history.emit()
    qt.processEvents()


def replay(app, qt, samples, lines, events, paints, observed):
    isolate_track(app, qt)
    capture = SystemAudioCapture(app._settings.speech.audio, initialize_portaudio=False)
    capture.set_speech_callback(app._on_speech_detected)
    block = int(16 * capture.config.chunk_duration_ms)
    events.clear()
    paints.clear()
    observed.clear()
    origin = time.monotonic()
    t0 = time.perf_counter()
    cpu = time.process_time()
    late = 0
    for pos in range(0, len(samples), block):
        chunk = samples[pos:pos + block]
        if len(chunk) < block:
            chunk = np.pad(chunk, (0, block - len(chunk)))
        deadline = t0 + (pos + block) / 16000
        pump(qt, deadline)
        late = max(late, time.perf_counter() - deadline)
        capture._enqueue_audio_block(chunk.tobytes())
        capture.process_audio()
    pipeline = app._speech_pipeline
    timeout = time.perf_counter() + 20
    idle = None
    while time.perf_counter() < timeout:
        pump(qt, time.perf_counter() + .02)
        if (pipeline._queue.empty() and not pipeline._recognition_busy and not app._translation._pending
                and not pipeline._pending_buffer.has_pending() and not pipeline._busy_weak_buffer.has_pending()):
            idle = idle or time.perf_counter()
            if time.perf_counter() - idle >= .28:
                break
        else:
            idle = None
    else:
        raise TimeoutError("Pipeline did not drain")
    if app._stats["errors"] or capture._speech_buffer:
        raise ValueError("Incomplete recording")
    wall = time.perf_counter() - t0
    visible = [(idx, text) for idx, text in events if idx in paints]
    rows = []
    for idx, _ in visible:
        trace = observed[idx]
        if not trace.voice_end_monotonic or paints[idx] < trace.voice_end_monotonic:
            raise ValueError("Missing monotonic timestamp")
        rows.append(dict(id=idx, paint_at_ms=round(1000 * (paints[idx] - origin), 1),
                         voice_to_paint=round(1000 * (paints[idx] - trace.voice_end_monotonic), 1),
                         **trace.summary_ms()))
    matched = coverage(lines, visible)
    for line, match in zip(lines, matched, strict=True):
        # Final matching paint relative to the clean reference endpoint. This
        # includes split subtitles, VAD boundary shifts and any extra buffering.
        if match["events"]:
            stamp = max(paints[idx] for idx in match["events"])
            match["end_to_paint_ms"] = round(1000 * (stamp - origin - line.end / 16000), 1)
    return dict(seconds=len(samples) / 16000, wall=round(wall, 2), cpu=round(time.process_time() - cpu, 3),
                max_feed_delay_ms=round(late * 1000, 1), asr=coverage(lines, events), visible=matched,
                timings=rows, outputs=len(events),
                wer=word_errors(" ".join(line.text for line in lines), " ".join(text for _, text in visible)))


def summarize(tracks):
    samples = [r for t in tracks for r in t["timings"]]
    result = dict(tracks=len(tracks), painted=len(samples), outputs=sum(t["outputs"] for t in tracks),
                  cpu_seconds=round(sum(t["cpu"] for t in tracks), 2),
                  wall_seconds=round(sum(t["wall"] for t in tracks), 2),
                  max_feed_delay_ms=max(t["max_feed_delay_ms"] for t in tracks),
                  errors=sum(t["wer"]["errors"] for t in tracks),
                  words=sum(t["wer"]["reference_words"] for t in tracks))
    for stage in ("asr", "visible"):
        refs = [r for t in tracks for r in t[stage]]
        result[stage] = dict(count=len(refs), missing=sum(not r["matched"] for r in refs),
                             below_half=sum(2 * r["matched"] < r["words"] for r in refs))
    endpoints = [r["end_to_paint_ms"] for t in tracks for r in t["visible"] if "end_to_paint_ms" in r]
    if endpoints:
        result["reference_to_paint"] = dict(n=len(endpoints), **latency(endpoints))
    if samples:
        starts = [min(s["paint_at_ms"] for s in t["timings"]) - 360
                  for t in tracks if t["timings"] and "paint_at_ms" in t["timings"][0]]
        if starts:
            result["onset_to_first_paint"] = dict(n=len(starts), **latency(starts))
        for key in ("voice_to_paint", "recognition_ms", "wait_ms", "translation_ms", "overlay_ms"):
            result[key] = latency([s[key] for s in samples])
    return result


def previous_pending(pipeline, item):
    """Earlier experimental profile for paired replays, never used by the app."""
    voice = item.segment.voice_duration_seconds
    if voice >= .8:
        return False
    return not (voice >= .40 and item.segment.confirmed_silence_seconds >= .30
                and not pipeline._recognition_busy and pipeline._queue.empty())


def run(args):
    from PyQt5.QtWidgets import QApplication
    logger.remove()
    logger.add(sys.stderr, level="ERROR")
    qt = QApplication.instance() or QApplication([])
    if qt.platformName() != "offscreen":
        raise RuntimeError("This benchmark is offscreen only")
    cfg = load_config(str(ROOT / "config.example.json"))
    cfg.translation.provider = "local"
    cfg.translation.api_key = ""
    cfg.translation.enable_local_phrase_cache = False
    cfg.translation.source_lang, cfg.translation.target_lang = "en", "zh"
    cfg.audio.sample_rate = 16000
    cfg.whisper.device, cfg.whisper.cpu_threads = "cpu", args.threads
    cfg.whisper.experimental_english_fast = args.profile
    cfg.whisper.local_files_only = True
    cfg.whisper.model_dir = str(args.model_dir.resolve())
    if (cfg.whisper.active_model_size, cfg.whisper.language, cfg.audio.latency_mode) != ("base", "auto", "fast"):
        raise ValueError("Review the benchmark settings")
    warm = asyncio.run(LocalTranslationProvider(cfg.translation).test())
    if not warm.ok:
        raise RuntimeError("Offline model unavailable")
    with (tempfile.TemporaryDirectory() as temp, patch.object(VoxGoApp, "_load_config", return_value=cfg),
          patch.object(VoxGoApp, "_runtime_dir", return_value=Path(temp)), patch.object(VoxGoApp, "_setup_logging"),
          patch("voxgo.app.apply_game_friendly_process_priority")):
        app = VoxGoApp()
        app._save_user_settings = app._setup_tray_icon = app._request_update_check = Mock()
        app._refresh_overlay_audio_devices = app._analytics_call = Mock()
        app._start_qt()
        app._tray_retry_timer.stop()
        app._running = True
        if args.previous_profile:
            # Keep original capture and ASR input while reusing English encodings.
            pipeline = app._speech_pipeline
            pipeline._should_pending = lambda item: previous_pending(pipeline, item)
        adapter = EncoderReuse(enabled=args.reuse or args.previous_profile,
                               english_fast=args.english_fast or args.previous_profile)
        recognizer = SpeechRecognizer(app._settings.speech.whisper, transcription_adapter=None if args.profile else adapter)
        app._speech_recognizer = recognizer
        events, paints, observed = [], {}, {}

        def record(event):
            observed[event.trace_id] = app._latency_traces[event.trace_id]
            events.append((event.trace_id, event.text))

        app._event_bus.subscribe(TranscriptReady, record)
        app._overlay.subtitle_first_paint.connect(lambda idx: paints.setdefault(idx, time.monotonic()))
        tracks = []
        routes = Counter()
        original = recognizer.transcribe_audio_bytes_with_language

        def measure(*a, **kwargs):
            result = original(*a, **kwargs)
            routes["product_profile" if args.profile else adapter.last.route] += 1
            return result

        try:
            recognizer.initialize()
            original(load_benchmark_audio(ROOT / "assets/speech-samples/en.wav")[0].tobytes(), 16000)
            recognizer.transcribe_audio_bytes_with_language = measure
            app._translation.initialize(cfg.translation)
            app._start_speech_worker()
            qt.processEvents()
            recordings = (narration(args.root, args.start_round, args.rounds)
                          if "narration" in args.groups else sequences(args.root, rounds=args.rounds))
            for group, i, (samples, lines) in recordings:
                if i < args.start_round or group not in args.groups:
                    continue
                track = replay(app, qt, samples, lines, events, paints, observed)
                track.update(group=group, index=i, ids=[line.uid for line in lines])
                tracks.append(track)
                print(group, i, "painted", len(track["timings"]), "of", track["outputs"], flush=True)
            summary = summarize(tracks)
            if not summary["painted"]:
                raise RuntimeError("No translated subtitle painted")
            report = dict(isolated_tracks=True, threads=args.threads, english_fast=args.english_fast,
                          reuse=args.reuse, profile=args.profile, previous_profile=args.previous_profile,
                          summary=summary, routes=dict(routes),
                          groups={g: summarize([t for t in tracks if t["group"] == g])
                                  for g in sorted({t["group"] for t in tracks})},
                          stats=app._stats, tracks=tracks)
            args.output.write_text(json.dumps(report, indent=2), encoding="utf8")
            print(summary)
        finally:
            app._stop_speech_worker()
            app._translation.close()
            recognizer.cleanup()
            app._first_success.stop()
            app._overlay._allow_close = True
            app._overlay.close()
            qt.removeEventFilter(app._message_style)
            qt.processEvents()


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["HF_HUB_OFFLINE"] = "1"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--threads", type=int, choices=(1, 2, 3, 4), default=2)
    available = ("continuous", "speaker_change", "overlap", "noisy_0", "noisy_20")
    parser.add_argument("--groups", choices=(*available, "narration"), nargs="+", default=available)
    parser.add_argument("--rounds", type=int, choices=range(1, 31), default=6, help="Exclusive end round")
    parser.add_argument("--start-round", type=int, default=0, help="First round, zero-based")
    parser.add_argument("--previous-profile", action="store_true", help="Earlier experimental English profile")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--english-fast", action="store_true")
    parser.add_argument("--profile", action="store_true", help="Use the opt-in product path including short segment handling")
    parser.add_argument("--previous-boundaries", action="store_true",
                        help="With --profile, disable only the new short pause cuts")
    parser.add_argument("--previous-opening", action="store_true",
                        help="With --profile, keep the earlier 120 ms minimum pause even for the opening")
    opts = parser.parse_args()
    if not 0 <= opts.start_round < opts.rounds:
        parser.error("Need at least one complete round")
    if "narration" in opts.groups and len(opts.groups) != 1:
        parser.error("Run narration separately")
    if opts.rounds > 24 and set(opts.groups) - {"overlap", "speaker_change", "narration"}:
        parser.error("Rounds 25–30 support only overlap and speaker_change")
    if opts.previous_profile and (opts.profile or opts.reuse or opts.english_fast):
        parser.error("Use --previous-profile alone")
    if (opts.profile and (opts.reuse or opts.english_fast)) or (opts.english_fast and not opts.reuse):
        parser.error("Use --profile alone, or --reuse [--english-fast] for the encoder-only control")
    if opts.previous_boundaries or opts.previous_opening:
        if not opts.profile or (opts.previous_boundaries and opts.previous_opening):
            parser.error("Choose one boundary control with --profile")
        from voxgo.audio.phrase_boundary import phrase_boundary

        def control(*args, **kwargs):
            return False if opts.previous_boundaries else phrase_boundary(*args, opening=False)

        with patch("voxgo.audio.phrase_boundary.phrase_boundary", control):
            run(opts)
    else:
        run(opts)
