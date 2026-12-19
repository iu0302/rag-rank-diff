import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from benchmarks.scifact import dataset, retrieve
from rankdiff.__main__ import main
from rankdiff.history import history, percentiles


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.a = self.folder / "first.jsonl"
        self.b = self.folder / "second.jsonl"
        self.truth = self.folder / "truth.jsonl"
        self.page = self.folder / "history.html"
        self.truth.write_text('{"id":"q","relevant":["a","b"]}\n')
        self.a.write_text('{"id":"q","results":["a"]}\n')
        self.b.write_text('{"id":"q","results":["b"],"latency_ms":3}\n')

    def run_cli(self, *args):
        with redirect_stdout(io.StringIO()) as out:
            code = main(
                [
                    "history",
                    str(self.truth),
                    str(self.a),
                    str(self.b),
                    "--html",
                    str(self.page),
                    *args,
                ]
            )
        return code, out.getvalue()

    def test_nearest_rank(self):
        self.assertEqual(percentiles([]), {})
        self.assertEqual(percentiles([0]), {"p50": 0, "p95": 0})
        self.assertEqual(percentiles(list(range(20, 0, -1))), {"p50": 10, "p95": 19})

    def test_swapped_hit_counts_both_and_next_step_resets(self):
        c = self.folder / "third.jsonl"
        c.write_bytes(self.b.read_bytes())
        first, second, third = history(self.truth, [self.a, self.b, c], 1)["runs"]
        self.assertEqual(first["latency_ms"], {})
        self.assertEqual(first["recall"], second["recall"])
        self.assertEqual([second["lost"], second["gained"]], [1, 1])
        self.assertEqual(second["changes"], [{"id": "q", "lost": ["a"], "gained": ["b"]}])
        self.assertEqual(third["changes"], [])

    def test_budget_failure_keeps_reports(self):
        code, result = self.run_cli("--max-p95-ms", "2.99", "--json")
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(result)["budget"]["exceeded"])
        self.assertIn('"exceeded":true', self.page.read_text(encoding="utf-8"))

    def test_exact_budget_passes_and_no_overwrite(self):
        code, result = self.run_cli("--max-p95-ms", "3")
        self.assertEqual(code, 0)
        self.assertIn("Passed", result)
        original = self.page.read_bytes()
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            self.run_cli()
        self.assertEqual(self.page.read_bytes(), original)

    def test_missing_or_invalid_timings(self):
        for suffix in [
            "",
            ', "latency_ms":-1',
            ', "latency_ms":true',
            ', "latency_ms":null',
            ', "latency_ms":1e500',
            ', "latency_ms":"3"',
        ]:
            self.b.write_text('{"id":"q","results":[]' + suffix + "}")
            with (
                self.subTest(suffix=suffix),
                self.assertRaises(SystemExit) as ex,
                redirect_stderr(io.StringIO()),
            ):
                self.run_cli("--max-p95-ms", "1")
            self.assertEqual(ex.exception.code, 2)
            self.assertFalse(self.page.exists())

    def test_invalid_budget(self):
        for budget in ("-1", "nan", "inf"):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                self.run_cli("--max-p95-ms", budget)
            self.assertFalse(self.page.exists())

    def test_incomplete_samples_and_query_mismatch(self):
        with self.b.open("a") as stream:
            stream.write('{"id":"q2","results":[]}\n')
        with self.assertRaisesRegex(ValueError, "every query"):
            history(self.truth, [self.a, self.b], 1)
        self.b.write_text('{"id":"q2","results":[]}')
        with self.assertRaisesRegex(ValueError, "unexpected queries"):
            history(self.truth, [self.a, self.b], 1)

    def test_distinct_runs(self):
        for paths in ([self.a], [self.a, self.a]):
            with self.assertRaises(ValueError):
                history(self.truth, paths, 1)

    def test_escaped_ids(self):
        self.truth.write_text('{"id":"q","relevant":["</script>"]}')
        self.b.write_text('{"id":"q","results":["</script>"]}')
        self.run_cli()
        self.assertIn(r"\u003c/script>", self.page.read_text(encoding="utf-8"))

    def test_bad_archive_rejected(self):
        with self.assertRaisesRegex(ValueError, "checksum"):
            dataset(self.a)

    def test_real_fts5_stemming(self):
        docs = [{"_id": "d", "title": "retrieving", "text": "a document"}]
        queries = {"q": "the retrieved"}
        for tokenizer, expected in [("unicode61", []), ("porter unicode61", ["d"])]:
            row = next(retrieve(docs, queries, tokenizer, True))
            self.assertEqual(row["results"], expected)
            self.assertGreaterEqual(row["latency_ms"], 0)
