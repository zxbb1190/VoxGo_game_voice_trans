"""Paired, offline VoxGo benchmark. No audio, transcripts or model downloads in reports."""
import argparse
from collections import Counter
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import statistics
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.complex_speech import sequences
from scripts.run_asr_benchmark import literal_word_errors, word_errors
from voxgo.asr.encoder_reuse import EncoderReuse
from voxgo.asr.whisper_engine import SpeechRecognizer, should_drop_transcription_result
from voxgo.audio.benchmark import load_benchmark_audio
from voxgo.config.loader import load_config
from voxgo.translation.base import should_skip_translation_for_language


def cases(root):
    for name in ("balanced_clean", "balanced_noisy", "ami_manifest", "librispeech_manifest"):
        manifest = root / "data" / "asr_benchmark" / (name + ".jsonl")
        rows = [json.loads(line) for line in manifest.read_text("utf-8-sig").splitlines() if line.strip()]
        original = np.linspace(0, len(rows) - 1, 15, dtype=int).tolist()
        for i, index in enumerate(original):
            case = rows[index]
            yield "english", name, index, case["audio"], case["reference"], "en", None
            if name in ("balanced_noisy", "ami_manifest"):
                yield "short", name, index, case["audio"], None, "en", (0.45, 0.8, 1.2)[i % 3]
        if name == "ami_manifest":
            other = [i for i in range(len(rows)) if i not in original]
            for i in np.linspace(0, len(other) - 1, min(30, len(other)), dtype=int):
                index = other[i]
                case = rows[index]
                yield "extra_ami", name, index, case["audio"], case["reference"], "en", None
    for lang in ("en", "zh", "ja", "ko", "ru"):
        path = root / "assets" / "speech-samples" / (lang + ".wav")
        yield "languages", lang, 0, path, None, lang, None
        if lang != "en":
            yield "off_language", lang, 0, path, None, "en", None
        for seconds in (0.45, 0.8, 1.2):
            yield "short", lang, 0, path, None, lang, seconds


def inputs(root, complex_tracks):
    if complex_tracks:
        for group, i, (samples, lines) in sequences(root):
            yield group, "+".join(line.uid for line in lines), i, " ".join(line.text for line in lines), "en", samples
        return
    for group, name, index, path, ref, expected, seconds in cases(root):
        samples, rate = load_benchmark_audio(path)
        if seconds:
            samples = samples[:round(seconds * rate)]
        yield group, name, index, ref, expected, samples


def measure(model, adapter, config, pcm, expected, reference, enabled):
    adapter.enabled = enabled
    config.whisper.source_language = expected
    start = time.perf_counter()
    result = model.transcribe_audio_bytes_with_language(pcm, 16000, language_override="auto")
    ms = round((time.perf_counter() - start) * 1000, 1)
    drop = should_drop_transcription_result(result, expected_language="auto", config=config.whisper)
    skip = should_skip_translation_for_language(
        result.text, expected, result.language, result.language_probability, config.translation)
    stats = dict(**asdict(adapter.last), ms=ms, language=result.language,
                 probability=round(result.language_probability, 6),
                 drop=bool(drop), skip=bool(skip), accepted=not drop and not skip)
    if reference:
        scores = word_errors(reference, result.text)
        stats.update(words=scores["reference_words"], errors=scores["errors"],
                     literal_errors=literal_word_errors(reference, result.text)["errors"])
    return stats, result.text


def summarize(rows):
    summary = {"count": len(rows), "text_changes": sum(not r["same_text"] for r in rows)}
    for key in ("language", "drop", "skip", "accepted"):
        summary[key + "_changes"] = sum(r["baseline"][key] != r["guarded"][key] for r in rows)
    for variant in ("baseline", "guarded"):
        items = [r[variant] for r in rows]
        times = sorted(item["ms"] for item in items)
        summary[variant] = dict(p50_ms=round(statistics.median(times), 1),
                                p95_ms=times[math.ceil(.95 * len(times)) - 1],
                                calls=sum(item["calls"] for item in items),
                                routes=dict(Counter(item["route"] for item in items)))
        if all("words" in item for item in items):
            for key in ("words", "errors", "literal_errors"):
                summary[variant][key] = sum(item[key] for item in items)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--complex", action="store_true")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--english-fast", action="store_true")
    args = parser.parse_args()
    if args.device == "cuda":
        from ctranslate2 import get_cuda_device_count
        if not get_cuda_device_count():
            parser.error("CUDA unavailable. No CPU fallback is allowed in GPU measurements.")
    root = args.root.resolve()
    os.environ["HF_HUB_OFFLINE"] = "1"
    config = load_config(str(ROOT / "config.example.json"))
    cfg = config.whisper
    cfg.device, cfg.model_dir, cfg.local_files_only = "cpu", str((args.model_dir or root / ".models").resolve()), True
    if (cfg.active_model_size, cfg.compute_type, cfg.beam_size, cfg.cpu_threads, cfg.vad_filter) != (
            "base", "int8", 1, 2, False):
        raise RuntimeError("Benchmark requires base CPU int8, beam 1, two threads and no VAD")
    cfg.device = args.device
    if cfg.device == "cuda":
        cfg.compute_type = "float16"
    adapter = EncoderReuse(enabled=False, benchmark_cuda=args.device == "cuda", english_fast=args.english_fast)
    model = SpeechRecognizer(cfg, transcription_adapter=adapter)
    rows = []
    try:
        model.initialize()
        warm = load_benchmark_audio(root / "assets/speech-samples/en.wav")[0].tobytes()
        for enabled in (False, True):
            measure(model, adapter, config, warm, "en", None, enabled)
            if model.runtime_device != args.device or not adapter.last.calls:
                raise RuntimeError("Encoder experiment requires faster-whisper 1.2.1 on requested device")
        groups = Counter()
        for group, name, index, ref, expected, samples in inputs(root, args.complex):
            rate = 16000
            pcm = samples.tobytes()
            row = dict(group=group, source=name, index=index, expected=expected, seconds=len(samples) / rate)
            order = [False, True] if groups[group] % 2 == 0 else [True, False]
            groups[group] += 1
            texts = []
            for enabled in order:
                stats, text = measure(model, adapter, config, pcm, expected, ref, enabled)
                if model.runtime_device != args.device or not adapter.last.calls:
                    raise RuntimeError("Unexpected device fallback or unsupported runtime")
                row["guarded" if enabled else "baseline"] = stats
                texts.append(text)
            row["same_text"] = texts[0] == texts[1]
            rows.append(row)
            if len(rows) % 15 == 0:
                print(f"{len(rows)} pairs completed", file=sys.stderr, flush=True)
    finally:
        model.cleanup()
    summary = {name: summarize([r for r in rows if r["group"] == name]) for name in groups}
    summary["all"] = summarize(rows)
    report = dict(device=args.device, english_fast=args.english_fast, compute_type=cfg.compute_type, summary=summary, rows=rows)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
