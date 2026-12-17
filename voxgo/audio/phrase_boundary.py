"""Detect a short continuous pause across the boundary of two capture blocks."""
import numpy as np


def phrase_boundary(previous, incoming, sample_rate, gate_dbfs, *, opening=False):
    """Look for 120 ms of quiet, or a shorter distinct pause at the start of a turn.

    No PCM is removed or replayed. Reject a cut when there is speech right
    up to the boundary or no evidence of a subsequent onset.
    """
    if not 8000 <= sample_rate <= 96000 or not previous:
        return False
    hop = round(sample_rate / 100)
    if not hop <= incoming.size <= 3 * sample_rate // 10:
        return False
    tail = np.frombuffer(b"".join(previous[-3:])[-24 * hop:], dtype="<i2")
    if tail.size < hop:
        return False
    left = tail[-(tail.size // hop) * hop:].astype(np.float32).reshape(-1, hop)
    right = incoming[:incoming.size // hop * hop].astype(np.float32, copy=False).reshape(-1, hop)
    levels = np.mean(left ** 2, axis=1)
    onset = np.mean(right ** 2, axis=1)

    def separates(ceiling, floor, seconds):
        quiet_power = 32768**2 * 10 ** (ceiling / 10)
        # VAD hangover alone can mark the quiet tail as a new phrase.
        if levels[-1] > quiet_power or onset.max() < 32768**2 * 10 ** (floor / 10):
            return False
        recent = np.flatnonzero(levels > quiet_power)
        quiet = len(levels) - (recent[-1] + 1 if len(recent) else 0)
        lead = np.flatnonzero(onset > quiet_power)
        return bool(lead.size and (quiet + lead[0]) * hop >= seconds * sample_rate)

    return (separates(min(-50., gate_dbfs - 6.), max(-36., gate_dbfs), .12)
            or (opening and separates(-42., max(-28., gate_dbfs), .05)))
