"""Paired real V1 bursts. Only pinned fixtures, no sound device or user history."""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.benchmark_subtitle_preview import MODEL, MODELS, run
from scripts.score_subtitle_prompts import latency
from voxgo.runtime.events import TranscriptReady
from voxgo.runtime.work_items import LatencyTrace


def summarize(rows):
    summary = {}
    for model, limit in sorted({(r["model"], r["limit"]) for r in rows}):
        subset = [r for r in rows if (r["model"], r["limit"]) == (model, limit)]
        group = dict(n=len(subset), sent=sum(r["sent"] for r in subset),
                     painted=sum(r["final_ms"] is not None for r in subset),
                     under_1500=sum(r["final_ms"] is not None and r["final_ms"] <= 1500 for r in subset))
        for metric in ("queue_ms", "first_content_ms", "first_paint_ms", "final_ms"):
            values = [r[metric] for r in subset if r[metric] is not None]
            if values:
                group[metric] = dict(n=len(values), **latency(values))
        summary[f"{model}/{limit}"] = group
    return summary


def bursts(app, qt, output, previews, final, results, cases):
    win = app._overlay
    win.set_display_mode("classic")
    rows = []
    for i in range(4):
        for model in (MODEL, MODELS[2])[::1 if i % 2 == 0 else -1]:
            for limit in (1, 2)[::1 if (i + (model == MODEL)) % 2 else -1]:
                app._translation.clear_context()
                win._signals.clear_history.emit()
                app._translation.update_config(replace(app.config.translation, model=model,
                                                       max_concurrent_requests=limit))
                qt.processEvents()
                batch = []
                origin = time.perf_counter()
                for offset in range(3):
                    idx = f"en-{1 + i * 3 + offset:03d}"
                    trace = f"queue-{len(rows)}-{offset}"
                    while time.perf_counter() < origin + offset * .80:
                        qt.processEvents()
                        time.sleep(.002)
                    stamp = LatencyTrace(trace, time.time(), 0, source_lang="en", target_lang="zh",
                                         voice_end_monotonic=time.monotonic(), latency_mode="fast")
                    app._latency_traces[trace] = stamp
                    batch.append((idx, trace, stamp, time.perf_counter()))
                    app._handle_transcript_ready(TranscriptReady(cases[idx]["text"], "en", trace, .98,
                                                               "en", "zh", language_revision=app._session.revision))
                while app._translation._pending and time.perf_counter() < origin + 16:
                    qt.processEvents()
                    time.sleep(.002)
                if app._translation._pending:
                    raise TimeoutError("Translation queue has not drained")
                for _ in range(8):
                    qt.processEvents()
                for idx, trace, stamp, start in batch:
                    def elapsed(times):
                        return round(1000 * (min(times) - start), 1) if times else None
                    stages = stamp.summary_ms()
                    rows.append(dict(id=idx, model=model, limit=limit, sent=bool(stamp.request_started_monotonic),
                                     queue_ms=stages["translation_queue_ms"] if stamp.request_started_monotonic else None,
                                     first_content_ms=stages["first_content_ms"] if stamp.first_content_monotonic else None,
                                     first_paint_ms=elapsed([t[trace] for t in (previews, final) if trace in t]),
                                     final_ms=elapsed([final[trace]] if trace in final else []),
                                     notice=results.get(trace, "").startswith(("[翻译", "[未翻译]"))))
                output.write_text(json.dumps(dict(rows=rows, summary=summarize(rows)), indent=2), encoding="utf8")
                print(i, model, limit, [row["final_ms"] for row in rows[-3:]], flush=True)


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", required=True, type=Path)
    parser.add_argument("--run-live", required=True, action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    opts = parser.parse_args()
    run(opts.settings, opts.output, experiment=bursts)
