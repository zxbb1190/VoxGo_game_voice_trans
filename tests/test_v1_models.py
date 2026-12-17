"""Offline coverage for the five-way V1 blind evaluation. No credentials or API calls."""
import copy
import unittest

from scripts.evaluate_subtitle_prompts import MODEL, decode, payload
from scripts.evaluate_v1_models import (LETTERS, MODELS, blind_rows, fixtures, request, schedule, validate)
from scripts.score_v1_models import reveal, sheet_template, verify


class ModelEvaluationTests(unittest.TestCase):
    def setUp(self):
        all_cases = fixtures()
        self.cases = {k: all_cases[k] for k in list(all_cases)[:5]}
        self.state = dict(plan=schedule(self.cases), attempts=[], results={})
        for p in self.state["plan"]:
            self.state["results"][p["id"]] = {
                m: dict(model=m, output=f"translation-{i}", ms=i + 1, finish="stop",
                        usage=dict(prompt_tokens=9, completion_tokens=1, total_tokens=10))
                for i, m in enumerate(p["labels"])}
        self.sheet = blind_rows(self.cases, self.state)
        self.ratings = sheet_template(self.sheet)
        for r in self.ratings["scores"].values():
            r.update(dict.fromkeys(LETTERS, "ok"))

    def test_balanced_requests_only_change_model(self):
        plan = self.state["plan"]
        validate(self.cases, plan)
        for idx in self.cases:
            baseline = payload(self.cases[idx], "v1")
            for model in MODELS:
                self.assertEqual(request(self.cases[idx], model), {**baseline, "model": model})
        self.assertEqual({p["order"][0] for p in plan}, set(MODELS))
        with self.assertRaises(ValueError):
            request(next(iter(self.cases.values())), "not-a-candidate")
        plan[1]["order"] = plan[0]["order"]
        with self.assertRaises(ValueError):
            validate(self.cases, plan)

    def test_no_model_order_or_usage_in_blind_rows(self):
        self.assertEqual(set(self.sheet[0]), {"id", "text", "target", "facts", *LETTERS})
        self.state["results"][self.sheet[0]["id"]].pop(MODEL)
        self.assertEqual(len(blind_rows(self.cases, self.state)), 4)

    def test_full_sheet_required_and_identical_output_consistency(self):
        verify(self.sheet, self.ratings)
        self.sheet[0]["A"] = self.sheet[0]["B"]
        with self.assertRaises(ValueError):
            verify(self.sheet, self.ratings)
        self.ratings["sheet"] = sheet_template(self.sheet)["sheet"]
        self.ratings["scores"][self.sheet[0]["id"]]["A"] = "wrong language"
        with self.assertRaises(ValueError):
            verify(self.sheet, self.ratings)

    def test_quality_latency_usage_and_retries(self):
        p = self.state["plan"][0]
        idx = p["id"]
        self.ratings["scores"][idx][LETTERS[p["labels"].index(MODEL)]] = "fact lost"
        self.state["attempts"].append(dict(model=MODELS[1], id=idx, ms=12000, status="timeout"))
        for k in self.cases:
            self.state["attempts"].append(dict(model=MODELS[1], id=k, ms=10, status=200))
        rows, stats = reveal(self.cases, self.state, self.sheet, self.ratings)
        self.assertEqual(len(rows), 5)
        self.assertEqual(stats["overall"][MODEL]["passed"], 4)
        candidate = stats["overall"][MODELS[1]]
        self.assertEqual(candidate["improved"], 1)
        self.assertEqual(candidate["total_tokens"], 50)
        self.assertEqual(candidate["first_attempt_passed"], 4)
        self.assertEqual(candidate["request_time_including_retries"]["p95_ms"], 12010)
        self.assertEqual(candidate["first_attempt_latency"]["p95_ms"], 12000)
        self.assertEqual(candidate["first_pass_under_1s"], 4)
        modified = copy.deepcopy(self.state)
        modified["results"][idx][MODEL]["usage"]["total_tokens"] = 12
        with self.assertRaises(ValueError):
            reveal(self.cases, modified, self.sheet, self.ratings)

    def test_unavailable_response_stays_in_denominator_without_invented_tokens(self):
        p = self.state["plan"][0]
        idx, model = p["id"], p["labels"][0]
        self.state["results"][idx][model].update(finish="unavailable", output="", usage=None, ms=None)
        sheet = blind_rows(self.cases, self.state)
        ratings = sheet_template(sheet)
        for r in ratings["scores"].values():
            r.update(dict.fromkeys(LETTERS, "ok"))
        with self.assertRaises(ValueError):
            verify(sheet, ratings)
        ratings["scores"][idx]["A"] = "no response"
        summary = reveal(self.cases, self.state, sheet, ratings)[1]["overall"][model]
        self.assertEqual((summary["n"], summary["passed"], summary["returned"]), (5, 4, 4))
        self.assertEqual(summary["total_tokens"], 40)

    def test_burst_report_keeps_failed_requests_and_never_imputes_their_final_paint(self):
        from scripts.benchmark_translation_queue import summarize
        default = dict(model=MODEL, limit=1, sent=True, queue_ms=0, first_content_ms=200,
                       first_paint_ms=400, final_ms=700)
        result = summarize([default, dict(default, first_content_ms=None, first_paint_ms=None, final_ms=None),
                            dict(default, first_paint_ms=1000, final_ms=None)])[MODEL + "/1"]
        self.assertEqual((result["n"], result["sent"], result["painted"], result["under_1500"]), (3, 3, 1, 1))
        self.assertEqual(result["final_ms"]["n"], 1)
        self.assertEqual(result["first_paint_ms"]["n"], 2)
        self.assertEqual(result["queue_ms"]["n"], 3)

    def test_length_still_costs_tokens_and_cannot_pass(self):
        data = dict(model=MODELS[1], choices=[dict(finish_reason="length", message={"content": "half"})],
                    usage=dict(prompt_tokens=5, completion_tokens=7, total_tokens=12))
        case = next(iter(self.cases.values()))
        with self.assertRaises(ValueError):
            decode(data, case, "")
        record = decode(data, case, "", model=MODELS[1])
        self.assertFalse(record["output"])
        self.assertEqual(record["usage"]["total_tokens"], 12)
