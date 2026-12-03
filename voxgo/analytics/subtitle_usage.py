"""Two cumulative Full telemetry counters, kept outside legacy shard metrics."""

MODES = ('classic', 'cinema')
FIELDS = tuple(f'{mode}_subtitles_presented' for mode in MODES)
MAX_PRESENTATIONS = 10_000_000


def valid_counts(counts):
    return (isinstance(counts, dict) and counts.keys() == set(FIELDS)
            and all(type(n) is int and 0 <= n <= MAX_PRESENTATIONS for n in counts.values()))
