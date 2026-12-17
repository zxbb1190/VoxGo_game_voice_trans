"""Repeatable 16 kHz benchmark tracks, including constructed speaker changes."""
from dataclasses import dataclass
import json
from pathlib import Path

import numpy as np

from voxgo.audio.benchmark import load_benchmark_audio


@dataclass
class Line:
    uid: str
    speaker: str
    text: str
    start: int
    end: int


def speech_bounds(pcm):
    """Estimate active endpoints using 10 ms bins relative to the clean peak."""
    power = np.mean(np.square(np.pad(pcm.astype(float), (0, -len(pcm) % 160)).reshape(-1, 160)), axis=1)
    if not power.size:
        raise ValueError("Empty reference")
    active = np.flatnonzero(power > max(power.max() * .001, 10**2))
    if not len(active):
        raise ValueError("Silent reference")
    return int(active[0]) * 160, min(len(pcm), int(active[-1] + 1) * 160)


def assemble(parts, gaps):
    """Offsets, including negative overlap, refer to estimated speech boundaries."""
    if len(parts) != len(gaps) + 1:
        raise ValueError("One gap per transition required")
    end, lines, chunks = 0, [], []
    for (row, pcm, clean), gap in zip(parts, [360, *gaps], strict=True):
        if len(pcm) != len(clean):
            raise ValueError("Misaligned noise")
        i, j = speech_bounds(clean)
        start = end + gap * 16
        if start < 0 or start + j - i <= end:
            raise ValueError("Overlap too long")
        end = start + j - i
        lines.append(Line(row["id"], row.get("speaker_id", "SAPI"), row["reference"], start, end))
        chunks.append((start, end, pcm[i:j].astype(float)))
    samples = np.zeros(end + 16000)
    for start, end, pcm in chunks:
        samples[start:end] += pcm
    samples *= min(1., 32000 / max(1., np.abs(samples).max()))
    return samples.astype("<i2"), lines


def manifest(root: Path, name):
    return [json.loads(x) for x in (root / "data/asr_benchmark" / (name + ".jsonl")).read_text(
        encoding="utf-8-sig").splitlines() if x.strip()]


def load(row):
    samples, rate = load_benchmark_audio(row["audio"])
    if rate != 16000:
        raise ValueError("Expected 16 kHz")
    return samples


def narration(root, start_round, rounds):
    """Single-speaker long clips without cuts or synthetic internal pauses."""
    rows = [r for r in manifest(root, "librispeech_manifest")
            if r["category"] != "noise" and r["subset"] == "longer"]
    if not 0 <= start_round < rounds <= len(rows):
        raise ValueError("Not enough clean narration recordings")
    for i in range(start_round, rounds):
        samples = load(rows[i])
        yield "narration", i, assemble([(rows[i], samples, samples)], [])


def sequences(root, *, rounds=24):
    """The six final AMI/LibriSpeech pairs have no matched synthetic/noisy controls."""
    clean = manifest(root, "balanced_clean")
    noisy = manifest(root, "balanced_noisy")
    ami = [r for r in manifest(root, "ami_manifest") if r["category"] != "noise"]
    speech = [r for r in manifest(root, "librispeech_manifest") if r["category"] != "noise"]
    brief = [r for r in speech if r["subset"] == "short"]
    def mixed(row, clean_pcm, level):
        match = next(n for n in noisy if n["snr_db"] == level and row["id"] in n["id"])
        return match, load(match), clean_pcm

    # Interleave speakers deterministically by manifest order.
    if not 1 <= rounds <= min(len(ami), len(brief), 30):
        raise ValueError("Not enough distinct speaker pairs")
    for i in range(rounds):
        if i < 24:
            a, b = clean[i], clean[i + 31]
            left, right = load(a), load(b)
            yield "continuous", i, assemble([(a, left, left), (b, right, right)], [140 + 60 * (i % 3)])
        c = ami[i]
        d = next(row for row in brief[i:] + brief[:i] if row["speaker_id"] != c["speaker_id"])
        x, y = load(c), load(d)
        pair = [(c, x, x), (d, y, y)]
        yield "speaker_change", i, assemble(pair, [200])
        yield "overlap", i, assemble(pair, [-300])
        if i >= 24:
            continue
        snr = 20 if i % 2 else 0
        yield "noisy_" + str(snr), i, assemble([mixed(a, left, snr), mixed(b, right, snr)], [200])
