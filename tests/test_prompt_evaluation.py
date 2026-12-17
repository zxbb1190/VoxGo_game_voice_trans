"""Offline safeguards for the explicitly opt-in API experiment."""
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.evaluate_subtitle_prompts import (CORPUS_SHA, FOCUS_SHA, MODEL, collect, corpus, decode,
                                               digest, grade_sheet, schedule)
from scripts.score_subtitle_prompts import reveal, summarize
from scripts.subtitle_quality import contains, score, template, term_check, validate


class PromptEvaluationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.cases = corpus(FOCUS_SHA)
        self.plan = schedule(list(self.cases.values()))
        self.results = {
            f"{idx}/{v}": dict(output=f"example {i}", usage=dict(prompt_tokens=20, completion_tokens=5, total_tokens=25),
                              ms=i * 10, finish="stop") for idx in self.cases for i, v in enumerate(("v1", "v2"), 1)}
        self.sheet = grade_sheet(self.cases, self.plan, self.results)
        self.state = dict(plan=self.plan, results=self.results, model=MODEL, corpus=FOCUS_SHA)
        self.ratings = dict(sheet=digest(self.sheet), scores=[
            dict(id=r["id"], A=r["A"] == "example 1", B=r["B"] == "example 1",
                 reason_a="fixture", reason_b="fixture") for r in self.sheet])

    def test_order_and_no_metadata_leak_to_sheet(self):
        self.assertEqual(len(corpus(CORPUS_SHA)), 96)
        self.assertEqual(Counter(p["first"] for p in self.plan), {"v1": 12, "v2": 12})
        self.assertEqual(len(self.sheet), 24)
        for r in self.sheet:
            self.assertEqual(set(r), {"id", "text", "target", "facts", "A", "B"})
        self.results.pop(self.plan[0]["id"] + "/v2")
        self.assertEqual(len(grade_sheet(self.cases, self.plan, self.results)), 23)

    def test_unmask_correctly_with_per_row_order_and_actual_usage(self):
        rows = reveal(self.cases, self.state, self.sheet, self.ratings)
        result = summarize(rows)
        self.assertEqual((result["improved"], result["regressed"]), (0, 24))
        self.assertEqual(result["v1"]["passed"], 24)
        self.assertEqual(result["v2"]["total_tokens"], 600)
        self.assertEqual(result["paired_delta_ms"], 10)
        self.assertEqual(result["v1"]["p95_ms"], 10)

    def test_mismatch_partial_duplicate_and_ambiguous_verdict_cannot_pass(self):
        for field, value in (("A", "yes"), ("B", 0), ("id", self.sheet[1]["id"])):
            with patch.dict(self.ratings["scores"][0], {field: value}), self.assertRaises(ValueError):
                reveal(self.cases, self.state, self.sheet, self.ratings)
        with patch.dict(self.ratings["scores"][0], {"A": False, "reason_a": ""}), self.assertRaises(ValueError):
            reveal(self.cases, self.state, self.sheet, self.ratings)
        with patch.dict(self.plan[0]["hashes"], {"v1": "changed"}), self.assertRaises(ValueError):
            reveal(self.cases, self.state, self.sheet, self.ratings)
        self.sheet[0]["A"] = "tampered"
        with self.assertRaises(ValueError):
            reveal(self.cases, self.state, self.sheet, self.ratings)

    def test_response_model_token_integrity_and_finish(self):
        data = dict(model=MODEL, usage=dict(prompt_tokens=3, completion_tokens=2, total_tokens=5),
                    choices=[dict(message={"content": "示例"}, finish_reason="stop")])
        case = next(iter(self.cases.values()))
        self.assertEqual(decode(data, case, "")["output"], "示例")
        with self.assertRaises(ValueError):
            decode(data, case, "示例")
        with patch.dict(data, model="different"), self.assertRaises(ValueError):
            decode(data, case, "")
        with patch.dict(data["usage"], total_tokens=6), self.assertRaises(ValueError):
            decode(data, case, "")
        data["choices"][0]["finish_reason"] = "length"
        self.assertEqual(decode(data, case, "")["output"], "")

    async def test_unknown_fixture_or_endpoint_stops_before_network(self):
        with TemporaryDirectory() as temp, patch("aiohttp.ClientSession") as session:
            path = Path(temp) / "settings.json"
            path.write_text(json.dumps({"translation": {"model": MODEL, "endpoint": "https://example.invalid",
                                                         "api_key": "dummy"}}), encoding="utf8")
            for key in ("unknown", FOCUS_SHA):
                with self.assertRaises(ValueError):
                    await collect(Path(temp), path, key)
            session.assert_not_called()

    def test_glossary_matches_aliases_and_avoids_identifier_substrings(self):
        validate(self.cases)
        self.assertTrue(contains("从VoxGo中导出", "VoxGo"))
        for word in ("VoxGoX", "_VoxGo", "voxgo", "VoxGo1"):
            self.assertFalse(contains(word, "VoxGo"))
        example = self.cases["focus-12"]
        self.assertTrue(term_check(example, "小队已满，但如果再走一人…")["passed"])
        self.assertFalse(term_check(example, "派对小队已满")["passed"])
        with patch.dict(example, {"forbidden": ["小队"]}), self.assertRaises(ValueError):
            validate(self.cases)
        rows = reveal(self.cases, self.state, self.sheet, self.ratings)
        results = score(self.cases, rows)
        self.assertEqual(results["scene"]["film"]["count"], 8)
        self.assertEqual(results["split"]["dev"]["count"], 12)
        self.assertEqual(results["overall"]["v1"]["passed"], 24)
        self.assertEqual(results["overall"]["v1"]["term_passed"], 0)
        with self.assertRaises(ValueError):
            score(self.cases, rows[1:])

    def test_review_template_does_not_read_mapping_or_overwrite_grades(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "blind.json").write_text(json.dumps(self.sheet), encoding="utf8")
            template(folder)
            blank = json.loads((folder / "ratings.template.json").read_text("utf8"))
            self.assertEqual(blank["sheet"], digest(self.sheet))
            self.assertIsNone(blank["scores"][0]["A"])
            with self.assertRaises(FileExistsError):
                template(folder)

    def test_v3_recordings_are_labeled_and_cannot_be_resumed_as_v2(self):
        plan = schedule(list(self.cases.values()), "v3")
        results = {name.replace("/v2", "/v3"): record for name, record in self.results.items()}
        state = dict(self.state, candidate="v3", plan=plan, results=results)
        sheet = grade_sheet(self.cases, plan, results, "v3")
        ratings = dict(sheet=digest(sheet), scores=[
            dict(id=r["id"], A=r["A"] == "example 1", B=r["B"] == "example 1",
                 reason_a="fixture", reason_b="fixture") for r in sheet])
        rows = reveal(self.cases, state, sheet, ratings)
        summary = score(self.cases, rows)["overall"]
        self.assertEqual(summary["regressed"], 24)
        self.assertEqual(summary["v3"]["passed"], 0)
        self.assertNotIn("v2", summary)
        with patch.dict(state, candidate="v2"), self.assertRaises(ValueError):
            reveal(self.cases, state, sheet, ratings)
        with self.assertRaises(ValueError):
            schedule(list(self.cases.values()), "invalid")
