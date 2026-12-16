import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rankdiff.__main__ import main, markdown
from rankdiff.core import compare, load, score

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
FILES = [str(EXAMPLES / f"{name}.jsonl") for name in ("labels", "baseline", "candidate")]


class Scoring(unittest.TestCase):
    def test_hits_at_two_and_four(self):
        row = score({"a", "b", "c"}, ["x", "b", "x", "a"], 4)
        self.assertAlmostEqual(row["recall"], 2 / 3)
        self.assertEqual(row["mrr"], 0.5)
        self.assertAlmostEqual(
            row["ndcg"], (1 / math.log2(3) + 1 / math.log2(5)) / (1 + 1 / math.log2(3) + 0.5)
        )

    def test_duplicate_consumes_a_slot(self):
        row = score({"a", "b"}, ["a", "a", "b"], 2)
        self.assertEqual(row["ranks"], {"a": 1})
        self.assertEqual(row["recall"], 0.5)
        self.assertAlmostEqual(row["ndcg"], 1 / (1 + 1 / math.log2(3)))

    def test_ideal_is_cut_off_at_k(self):
        row = score({"a", "b"}, ["a"], 1)
        self.assertEqual(row["ndcg"], 1)
        self.assertEqual(row["recall"], 0.5)

    def test_no_results(self):
        self.assertEqual(score({"a"}, [], 2), dict(recall=0, mrr=0, ndcg=0, ranks={}))

    def test_query_mismatch(self):
        run = {"a": ["x"]}
        with self.assertRaisesRegex(ValueError, "candidate: missing.*a.*unexpected.*b"):
            compare(run, run, {"b": []}, 1)

    def test_swap_at_equal_recall(self):
        data = compare({"q": ["a", "b"]}, {"q": ["a"]}, {"q": ["b"]}, 1)
        self.assertEqual(data["queries"][0]["lost"], ["a"])
        self.assertEqual(data["queries"][0]["gained"], ["b"])

    def test_markdown_escapes_query_and_document(self):
        labels = {"a|b": ["<x>"]}
        report = markdown(compare(labels, labels, {"a|b": []}, 1))
        self.assertNotIn("a|b", report)
        self.assertNotIn("<x>", report)


class Inputs(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "input"

    def test_bom_and_blank_lines(self):
        self.path.write_bytes('\ufeff\r\n{"id":"中文","results":[]}\r\n'.encode())
        self.assertEqual(load(self.path, "results"), {"中文": []})

    def test_invalid_rows_have_line_numbers(self):
        for line in (
            "oops",
            "[]",
            "{}",
            '{"id":"a","relevant":[]}',
            '{"id":" a","relevant":["1"]}',
            '{"id":"a","relevant":[null]}',
            '{"id":"a","relevant":"x"}',
        ):
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "input:2:"):
                self.path.write_text("\n" + line)
                load(self.path, "relevant")

    def test_duplicate_query(self):
        self.path.write_text('{"id":"a","results":[]}\n' * 2)
        with self.assertRaisesRegex(ValueError, "duplicate query"):
            load(self.path, "results")

    def test_empty_file(self):
        self.path.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "empty input"):
            load(self.path, "results")


class Cli(unittest.TestCase):
    def invoke(self, *args, files=FILES):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main([*files, "-k", "2", *args])
        return code, buf.getvalue()

    def test_example_report_with_legacy_encoding(self):
        buf = io.BytesIO()
        with io.TextIOWrapper(buf, encoding="cp1252", newline="\n") as out, redirect_stdout(out):
            self.assertEqual(main([*FILES, "-k", "2"]), 0)
            out.flush()
            expected = (EXAMPLES / "report.md").read_text(encoding="utf-8")
            self.assertEqual(buf.getvalue().decode("utf-8"), expected)

    def test_json(self):
        code, output = self.invoke("--json")
        self.assertEqual(code, 0)
        data = json.loads(output)
        self.assertAlmostEqual(data["mean"]["candidate"]["recall"], 5 / 6)
        self.assertEqual(data["queries"][0]["lost"], ["storage"])

    def test_gate_sees_local_loss_despite_better_mean(self):
        self.assertEqual(self.invoke("--fail-on", "recall")[0], 0)
        self.assertEqual(self.invoke("--fail-on", "lost")[0], 1)

    def test_all_mean_gates(self):
        for metric in ("recall", "mrr", "ndcg"):
            code, _ = self.invoke("--fail-on", metric, files=[FILES[0], FILES[2], FILES[1]])
            self.assertEqual(code, 1)

    def test_bad_cutoff(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            self.invoke("-k", "0")
        self.assertEqual(exc.exception.code, 2)
