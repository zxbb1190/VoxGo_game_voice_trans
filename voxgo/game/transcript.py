"""Restore only adjacent, overlapping, accepted audio from the same capture session."""

from dataclasses import replace

from .lex import repair
from .strict_join import Safe


def adjust(result, item, previous, now):
    window = item.segment.game_window
    scene = item.whisper_config_snapshot.game_scene
    text = repair(result.text, scene, result.no_speech_prob <= 0.31 and result.avg_logprob >= -1.05)
    join = Safe()
    if previous and window and window[2]:
        session, index, revision, last = previous
        if session is window[0] and index + 1 == window[1] and revision == item.language_revision:
            join.last = last
    output, _ = join.merge(
        text, scene, now, result.no_speech_prob <= 0.31 and result.avg_logprob >= -1.10, join.last is not None
    )
    state = (window[0], window[1], item.language_revision, join.last) if window and join.last else None
    return replace(result, text=output), state


def pad_needed(segment, closed_short):
    window = segment.game_window
    return (
        not closed_short
        and window
        and not window[2]
        and 0.2 <= segment.voice_duration_seconds <= 1.2
        and segment.duration_seconds <= 1.65
    )
