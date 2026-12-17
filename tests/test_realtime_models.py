"""No online calls. Check blind review and real-time usage accounting."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.evaluate_realtime_models import (
    LETTERS, MODEL, MODELS, URL, checkpoint, collect, digest, dump, fixtures, grade, payload, request, result, schedule, sheet,
)


class RealtimeModelsTest(unittest.TestCase):
    def test_only_model_and_reasoning_option_can_change(self):
        self.assertEqual(len(MODELS), 6)
        for case in fixtures().values():
            default = payload(case, "v1")
            self.assertEqual(request(case, MODEL), default)
            for m in MODELS[1:]:
                self.assertEqual(request(case, m), dict(default, model=m, enable_thinking=False))
        with self.assertRaises(ValueError):
            request(case, "unknown")

    def test_thinking_detected_despite_flag_and_no_reasoning_text_retained(self):
        case = next(iter(fixtures().values()))
        model = MODELS[1]
        obj = dict(model=model, choices=[dict(message=dict(content="", reasoning_content="private scratch"),
                                                finish_reason="length")],
                   usage=dict(prompt_tokens=21, completion_tokens=512, total_tokens=533,
                              prompt_tokens_details=dict(cached_tokens=12),
                              completion_tokens_details=dict(reasoning_tokens=0)))
        rec = result(obj, case, "", model)
        self.assertEqual((rec["reasoning"], rec["cached"], rec["output"]), (True, 12, ""))
        self.assertNotIn("private scratch", str(rec))
        self.assertEqual(rec["usage"]["total_tokens"], 533)
        obj["usage"]["prompt_tokens_details"]["cached_tokens"] = 22
        with self.assertRaises(ValueError):
            result(obj, case, "", model)

    def test_busy_file_and_resume_do_not_resend_stored_results(self):
        with patch("scripts.evaluate_realtime_models.dump", side_effect=[PermissionError, None]) as save:
            checkpoint(Path("unused"), {})
            self.assertEqual(save.call_count, 2)
        cases = fixtures()
        state = dict(plan=schedule(cases, MODELS), results={}, attempts=[])
        for idx, case in cases.items():
            state["results"][idx] = {}
            for model in MODELS:
                state["results"][idx][model] = dict(output="")
                state["attempts"].append(dict(id=idx, model=model, sha=digest(request(case, model))))
        with tempfile.TemporaryDirectory() as folder, patch("aiohttp.ClientSession.post") as post:
            root = Path(folder)
            settings = root / "example.json"
            dump(settings, dict(translation=dict(endpoint=URL, model=MODEL, api_key="test-only-key-for-replay")))
            dump(root / "sealed.json", state)
            asyncio.run(collect(root, settings, resume=True))
            post.assert_not_called()
            self.assertEqual(len(json.loads((root / "blind.json").read_text("utf8"))), 120)
            state["attempts"].pop()
            dump(root / "sealed.json", state)
            with self.assertRaises(ValueError):
                asyncio.run(collect(root, settings, resume=True))
            post.assert_not_called()

    def test_anonymous_sheet_lock_and_full_reveal(self):
        cases = fixtures()
        state = dict(plan=schedule(cases, MODELS), results={}, attempts=[])
        for idx, case in cases.items():
            state["results"][idx] = {}
            for m in MODELS:
                state["attempts"].append(dict(id=idx, model=m, ms=994, status=200,
                                              sha=digest(request(case, m))))
                state["results"][idx][m] = dict(model=m, output="ok", ms=994, finish="stop",
                                                usage=dict(prompt_tokens=7, completion_tokens=3, total_tokens=10))
        blind = sheet(cases, state)
        self.assertEqual(len(blind), 120)
        self.assertEqual(set(blind[0]), {"id", "text", "target", "facts", *LETTERS})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            dump(root / "sealed.json", state)
            dump(root / "blind.json", blind)
            grade(root, "template")
            ratings = json.loads((root / "ratings.json").read_text("utf8"))
            with self.assertRaises(ValueError):
                grade(root, "lock")
            ratings["scores"] = {k: dict.fromkeys(LETTERS, "ok") for k in cases}
            dump(root / "ratings.json", ratings)
            grade(root, "lock")
            grade(root, "reveal")
            summary = json.loads((root / "summary.json").read_text("utf8"))
            self.assertEqual(set(summary["overall"]), set(MODELS))
            self.assertEqual(summary["overall"][MODELS[-1]]["first_pass_under_1s"], 120)
            self.assertEqual(summary["overall"][MODELS[-1]]["total_tokens"], 1200)
            state["attempts"][4]["sha"] = "changed"
            dump(root / "sealed.json", state)
            with self.assertRaises(ValueError):
                grade(root, "reveal")
            ratings["scores"][blind[0]["id"]] = dict.fromkeys(LETTERS, "different")
            dump(root / "ratings.json", ratings)
            with self.assertRaises(ValueError):
                grade(root, "reveal")
