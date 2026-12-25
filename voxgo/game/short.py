import numpy as np


def sustained(s):
    a = np.frombuffer(s.audio_data, "<i2").astype("f")
    width = max(1, round(s.sample_rate * 0.02))
    if len(a) < width * 8:
        return False
    e = (a[: len(a) // width * width].reshape(-1, width) ** 2).mean(1) ** 0.5
    active = e >= max(120.0, e.max() * 0.155)
    return active.sum() >= 7 and max(np.convolve(active, np.ones(8), "valid")) >= 5


def burst(item):
    s = item.segment
    return (
        item.incremental_english
        and item.short_segment
        and not item.low_confidence
        and not s.partial
        and 0.2 <= s.voice_duration_seconds <= 0.605
        and s.duration_seconds <= 1.45
        and s.vad_voice_blocks >= 2
        and s.vad_confidence >= 0.37
        and (
            s.confirmed_silence_seconds >= 0.22
            or s.reason in ("speech_reentry", "speech_level_change", "breath", "local_pause")
        )
        and s.peak_rms_dbfs >= s.energy_threshold_dbfs + 7.0
        and sustained(s)
    )


def eligible(item):
    if burst(item):
        return True
    s = item.segment
    return (
        item.incremental_english
        and not item.low_confidence
        and item.short_segment
        and not s.partial
        and 0.47 <= s.voice_duration_seconds < 0.8
        and 0.59 <= s.duration_seconds <= 1.56
        and s.vad_voice_blocks >= 4
        and s.vad_confidence >= 0.56
        and (
            s.confirmed_silence_seconds >= 0.22
            or s.reason in ("speech_reentry", "speech_level_change", "local_pause", "breath", "phrase_pause")
        )
        and s.peak_rms_dbfs >= s.energy_threshold_dbfs + 1.0
    )
