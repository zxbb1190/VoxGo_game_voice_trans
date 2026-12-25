"""Single-pass segmentation for the English Base fast profile."""

from dataclasses import replace

import numpy as np

from . import linkcut


def energy(b, rate):
    a = np.frombuffer(b, "<i2").astype("f")
    return np.sqrt(np.mean(linkcut.frames(a, rate) ** 2, 1))


def pause(b, l, rate):
    if l < 1.68 or len(b) < 7:
        return False
    x = energy(b"".join(b[-7:]), rate)
    if len(x) < 9:
        return False
    ref = np.quantile(x[:-7], 0.72)
    if ref < 220:
        return False
    n, ratio = (7, 0.145) if l < 2.04 else (5, 0.2) if l < 2.4 else (4, 0.31)
    return max(x[-n:]) < min(ref * ratio, 700.0) and x[-1] < ref * 0.19


def context(z, mode, rate):
    if mode == "none":
        return b""
    x = energy(z[-rate * 2 :], rate)
    if len(x) < 48 or np.mean(x[-4:]) < max(105.0, np.median(x) * 0.19):
        return b""
    # Backtrack to a low-energy pocket within 0.42-0.96 s. Avoid half of a consonant.
    sm = np.convolve(x, [0.24, 0.52, 0.24], mode="same")
    at = min(range(22, 49), key=lambda a: sm[-a] + np.median(x) * abs(a - 35) * 0.014)
    if sm[-at] > np.median(x) * 0.64:
        at = 35
    return z[-round(rate * 0.02) * 2 * at :]


def decide(buf, l, kind, rate):
    # Only use samples already captured. Treat sharp decay in front of the endpoint separately from low steady speech.
    if l < 1.32:
        return ""
    a = energy(b"".join(buf[-9:]), rate)
    if len(a) < 18:
        return ""
    ref = np.partition(a, int(0.73 * len(a)))[int(0.73 * len(a))]
    if ref < 220:
        return ""
    r = a / max(ref, 1)
    if l < 1.68:
        if max(r[-9:]) < 0.105 and max(r[-18:-9]) > 0.61 and max(a[-9:]) < 440:
            return "breath"
    elif l < 2.16:
        if max(r[-7:]) < 0.165 and max(a[-7:]) < 620:
            return "breath"
    else:
        if max(r[-5:]) < 0.26 and max(a[-5:]) < 720:
            return "breath"
        # Within the last 360ms accept a word valley and do not wait for a new onset.
        if l >= (2.16 if kind == "fast" else 2.28) and max(r[-3:]) < 0.38 and r[-1] < 0.24:
            return "valley"
    return ""


def split_reason(capture):
    rate = capture.config.sample_rate
    buf = capture._speech_buffer
    duration = capture._buffer_duration_seconds()
    count = capture._speech_vad_voice_blocks
    if count < 4 or not capture._continuous_voice():
        return ""
    if count >= 6 and linkcut.valley(buf, duration, rate):
        return "short_valley"
    if 1.20 <= duration < 2.04 and count >= 5:
        a = energy(b"".join(buf[-8:]), rate)
        if len(a) < 18:
            return ""
        n = 8 if duration < 1.68 else 6
        ref = np.percentile(a[:-n], 75)
        if ref >= 280 and max(a[-n:]) < min(580.0, ref * 0.145) and max(a[-n - 10 : -n]) > ref * 0.72:
            return "phrase_pause"
    if pause(buf, duration, rate):
        return "local_pause"
    if 1.32 <= duration < 1.68 or duration >= 2.4:
        reason = decide(buf, duration, "balanced", rate)
        if reason:
            return reason
    return "hard" if duration >= 2.76 else ""


class BoundaryState:
    def __init__(self):
        self.joined = False
        self.carried = b""
        self.end = -1
        self.sequence = 0
        self.session = object()

    def complete(self, segment, sample_end):
        self.sequence += 1
        rate = segment.sample_rate
        raw = segment.audio_data
        lead = self.carried if abs(sample_end - self.end - len(raw)) < rate * 0.31 else b""
        hard = not segment.confirmed_silence_seconds and segment.reason.startswith(
            ("hard", "达到最长", "达到块数")
        )
        self.carried = context(raw, "balanced", rate) if hard else b""
        if segment.reason == "valley" and len(raw) > 1.2 * rate:
            self.carried = raw[-rate // 2 * 2 :]
        self.end = sample_end
        return replace(
            segment,
            audio_data=lead + raw,
            duration_seconds=(len(raw) + len(lead)) / (2 * rate),
            game_window=(self.session, self.sequence, len(lead)),
        )
