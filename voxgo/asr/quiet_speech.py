"""Conservative, segment-local preprocessing for English speech."""
import numpy as np


def clear_short_callout(segment):
    """A closed, high-contrast speech burst. Do not promote energy triggers."""
    return (not segment.partial and segment.confirmed_silence_seconds >= .30
            and .24 <= segment.voice_duration_seconds < .8 and segment.duration_seconds <= 1.5
            and segment.vad_voice_blocks >= 2 and segment.vad_confidence >= .40
            and segment.peak_rms_dbfs >= max(-28., segment.energy_threshold_dbfs + 10))


def closed_short_turn(segment):
    """Exclude arbitrary truncations, weak signals and pure energy triggers."""
    return (.95 <= segment.duration_seconds < 1.25 and segment.voice_duration_seconds >= .45
            and segment.vad_confidence >= .5 and segment.peak_rms_dbfs >= segment.energy_threshold_dbfs + 8
            and (segment.reason == "speech_reentry" or segment.confirmed_silence_seconds >= .30))


def can_wait_for_cooldown(segment):
    """Allow clear short turns to wait without changing their decoder route."""
    if closed_short_turn(segment):
        return True
    if segment.reason == "speech_level_change":
        # Capture has already verified a quiet block and a separate louder
        # onset. Require strong voice evidence in the preceding, softer turn.
        return (.6 <= segment.voice_duration_seconds < .8 and segment.duration_seconds < 1.25
                and segment.vad_confidence >= .75
                and segment.peak_rms_dbfs >= max(-26, segment.energy_threshold_dbfs + 6))
    return (
        1.25 <= segment.duration_seconds <= 1.6
        and .45 <= segment.voice_duration_seconds < .8
        and segment.confirmed_silence_seconds >= .30
        and segment.vad_confidence >= .5
        and segment.peak_rms_dbfs >= max(-30, segment.energy_threshold_dbfs + 10)
    )


def prepare_quiet_audio(segment):
    """Return mono int16 for inference only. Keep timing and source PCM intact."""
    audio = segment.audio_data
    rate = segment.sample_rate
    if rate < 8000 or rate > 96000:
        return audio
    if segment.reason == "speech_level_change" and segment.voice_duration_seconds < .8:
        # The new speaker owns the onset block. Supply one blank frame instead
        # of unrelated speech to close this short decoder window without waiting.
        return audio + bytes(round(.12 * rate) * 2)

    if (segment.peak_rms_dbfs > -30 or segment.voice_duration_seconds < .8
            or segment.vad_voice_blocks < 3 or not 1.25 <= len(audio) / (2 * rate) <= 3):
        return audio

    # Estimate the noise floor from the current clip only. Skip clean pauses,
    # stationary noise and music without sufficient speech-to-noise contrast.
    samples = np.frombuffer(audio, dtype="<i2").astype(np.float64)
    hop = rate // 100
    size = 2 * hop
    blocks = samples[:len(samples) // size * size].reshape(-1, size)
    levels = 20 * np.log10(np.maximum(1, np.sqrt(np.mean(blocks ** 2, axis=1))) / 32768)
    low, high = np.percentile(levels, [15, 90])
    if not -70 <= low <= -45 or high - low < 12:
        return audio

    # 20 ms Hann windows, 50% overlap. Retain a spectral floor to avoid holes.
    padded = np.pad(samples, (hop, hop + (-len(samples) % hop)))
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[::hop]
    spectrum = np.fft.rfft(frames * np.hanning(size), axis=1)
    magnitude = np.abs(spectrum)
    noise = np.percentile(magnitude, 15, axis=0)
    gain = np.maximum(.08, 1 - 2 * noise / np.maximum(1e-9, magnitude))
    filtered = np.fft.irfft(spectrum * gain, axis=1)
    reconstructed = np.zeros_like(padded)
    for i, frame in enumerate(filtered):
        reconstructed[i * hop:i * hop + size] += frame
    return np.clip(reconstructed[hop:hop + len(samples)], -32768, 32767).astype("<i2").tobytes()
