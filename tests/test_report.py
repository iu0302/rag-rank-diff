import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rankdiff.__main__ import main
from rankdiff.core import compare
from rankdiff.report import write_html

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
INPUTS = [str(EXAMPLES / f"{name}.jsonl") for name in ("labels", "baseline", "candidate")]


class HtmlReport(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "离线报告.html"

    def data(self):
        text = self.path.read_text(encoding="utf-8")
        start = '<script id="data" type="application/json">'
        return json.loads(text.split(start, 1)[1].split("</script>", 1)[0])

    def test_gate_failure_preserves_json_and_html(self):
        with redirect_stdout(io.StringIO()) as out:
            code = main(
                [*INPUTS, "-k", "2", "--html", str(self.path), "--json", "--fail-on", "lost"]
            )
        self.assertEqual(code, 1)
        result = json.loads(out.getvalue())
        expected = self.data()
        for q in expected["queries"]:
            del q["before"], q["after"]
        self.assertEqual(result, expected)
        first = self.data()["queries"][0]
        self.assertEqual(first["after"]["top"], ["backup-guide", "backup-guide"])
        self.assertEqual(first["after"]["later"], {"storage": 3})

    def test_rank_beyond_cutoff_is_first_occurrence_in_either_direction(self):
        labels = {"q": ["a", "b"]}
        old = {"q": ["a", "x", "b", "b"]}
        new = {"q": ["b", "a", "a", "private-tail"]}
        write_html(self.path, compare(labels, old, new, 1), old, new)
        row = self.data()["queries"][0]
        self.assertEqual(row["before"]["later"], {"b": 3})
        self.assertEqual(row["after"]["later"], {"a": 2})
        self.assertNotIn("private-tail", self.path.read_text(encoding="utf-8"))

    def test_missing_doc_is_distinct_from_lower_rank(self):
        old = {"q": ["a"]}
        new = {"q": []}
        write_html(self.path, compare(old, old, new, 3), old, new)
        row = self.data()["queries"][0]
        self.assertEqual(row["lost"], ["a"])
        self.assertEqual(row["after"], {"top": [], "later": {}})

    def test_ids_are_data_even_with_script_delimiters(self):
        key = "中文</script><img src=x>"
        run = {key: ["<!-- DATA -->", "__proto__", "a&b"]}
        write_html(self.path, compare(run, run, run, 3), run, run)
        text = self.path.read_text(encoding="utf-8")
        self.assertNotIn("<img src=x>", text)
        self.assertEqual(text.count("</script>"), 2)
        row = self.data()["queries"][0]
        self.assertEqual(row["id"], key)
        self.assertEqual(row["after"]["top"], run[key])

    def test_existing_output_is_preserved(self):
        self.path.write_bytes(b"keep")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main([*INPUTS, "--html", str(self.path)])
        self.assertEqual(error.exception.code, 2)
        self.assertEqual(self.path.read_bytes(), b"keep")

    def test_bad_input_does_not_create_a_report(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main([*INPUTS, "--html", str(self.path), "-k", "0"])
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.path.exists())

    def test_reject_non_html_output(self):
        path = self.path.with_suffix(".jsonl")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main([*INPUTS, "--html", str(path)])
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(path.exists())
