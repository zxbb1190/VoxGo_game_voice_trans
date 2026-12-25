"""Return evidence of a weak short prefix, not an instruction to extend a loud complete command."""

import numpy as np


def frames(a, rate):
    width = max(1, round(rate * 0.02))
    if len(a) < width:
        return np.zeros((1, width), dtype=np.float32)
    return a[-(len(a) // width) * width :].reshape(-1, width)


def joinable(o):
    n = len(o._speech_buffer)
    if not 4 <= n <= 9 or not 1 <= o._silence_counter <= 2 or o._speech_vad_voice_blocks < 2:
        return False
    if o._speech_voice_samples > int(0.72 * o.config.sample_rate):
        return False
    b = np.frombuffer(b"".join(o._speech_buffer), "<i2").astype("f")
    a = np.sqrt((frames(b, o.config.sample_rate) ** 2).mean(1))
    # Quiet VAD trace, partly masked consonant or cut syllable. Leave normal, strong commands closed.
    if a.max() < 55 or a.max() >= 2000:
        return False
    if np.sum(a >= max(35.0, a.max() * 0.19)) < 5:
        return o._speech_vad_voice_blocks >= 4 and a.max() < 1100
    return True


def valley(buf, l, rate):
    if not (1.56 <= l <= 2.64):
        return False
    a = np.frombuffer(b"".join(buf[-7:]), "<i2").astype("f")
    e = np.sqrt((frames(a, rate) ** 2).mean(1))
    if len(e) < 14:
        return False
    ref = np.percentile(e[:-5], 80)
    return bool(ref > 350 and max(e[-5:]) < min(480, ref * 0.14) and max(e[-14:-5]) > ref * 0.8)
