import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from rankdiff.__main__ import main
from rankdiff.core import load
from rankdiff.providers import Retriever, documents

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SAMPLES = EXAMPLES / "providers"


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.output = self.folder / "run.jsonl"

    def fail_cli(self, *args):
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
            main([str(arg) for arg in args])
        self.assertEqual(exc.exception.code, 2)
        return err.getvalue()

    def test_replay_both_providers_offline(self):
        with patch("rankdiff.sources.Retriever", side_effect=AssertionError):
            for provider, expected in (("dify", "baseline"), ("ragflow", "candidate")):
                destination = self.folder / f"{expected}.jsonl"
                self.assertEqual(
                    main(
                        [
                            "convert",
                            provider,
                            str(SAMPLES / f"{provider}.jsonl"),
                            "--id-map",
                            str(SAMPLES / f"{provider}-map.json"),
                            "-o",
                            str(destination),
                        ]
                    ),
                    0,
                )
                self.assertEqual(
                    load(destination, "results"), load(EXAMPLES / destination.name, "results")
                )

    def test_malformed_and_error_responses_are_not_misses(self):
        for provider, payload in [
            ("ragflow", {"code": 102, "data": {"chunks": []}}),
            ("ragflow", {"code": False, "data": {"chunks": []}}),
            ("ragflow", {"code": 0, "data": {}}),
            ("ragflow", {"code": 0, "data": {"chunks": [{"id": "only-a-chunk"}]}}),
            ("dify", {"records": [{"content": "external document"}]}),
            ("dify", {"records": [{"segment": {"document_id": ""}}]}),
            ("dify", {"records": None}),
            ("dify", {"code": "invalid_key", "records": []}),
            ("dify", None),
        ]:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                documents(provider, payload)

    def test_maps_must_be_complete_and_unambiguous(self):
        mapping = self.folder / "map.json"
        for text, error in [
            ('{"d-storage":"s"}', "rank 2"),
            ('{"a":"b","a":"c"}', "duplicate source"),
            ('{"a":12}', "JSON object"),
        ]:
            mapping.write_text(text)
            msg = self.fail_cli(
                "convert", "dify", SAMPLES / "dify.jsonl", "--id-map", mapping, "-o", self.output
            )
            self.assertIn(error, msg)
            self.assertFalse(self.output.exists())

    def test_connection_settings(self):
        for url in (
            "http://example.org/v1",
            "https://user:pass@example.org",
            "https://example.org/v1?x=y",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                Retriever("dify", url, "kb", "key", None, 30)
        for provider, dataset, key, size, timeout in [
            ("dify", "kb", "", None, 30),
            ("dify", "../kb", "key", None, 30),
            ("dify", "kb", "key", 2, 30),
            ("ragflow", "kb", "key", 0, 30),
            ("ragflow", "kb", "key", 10, float("nan")),
        ]:
            with self.assertRaises(ValueError):
                Retriever(provider, "https://example.org/v1", dataset, key, size, timeout)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers.get("Authorization"), request))
        status, body = self.server.replies.pop(0)
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/redirected")
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_GET(self):
        self.server.requests.append(("unexpected GET", None, None))
        self.send_error(400)

    def log_message(self, *args):
        pass


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def setUp(self):
        self.server.requests = []
        self.server.replies = []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.input = self.path / "queries.jsonl"
        self.output = self.path / "run.jsonl"
        self.input.write_text('{"id":"q","query":"保密问题"}\n', encoding="utf-8")
        env = patch.dict(os.environ, DIFY_API_KEY="fake-dify", RAGFLOW_API_KEY="fake-ragflow")
        env.start()
        self.addCleanup(env.stop)

    def args(self, provider):
        suffix = "/v1/" if provider == "dify" else "/api/v1"
        return [
            "collect",
            provider,
            str(self.input),
            "--base-url",
            self.base + suffix,
            "--dataset",
            "kb-1",
            "-o",
            str(self.output),
        ]

    def test_http_to_report(self):
        self.input = SAMPLES / "queries.jsonl"
        runs = []
        for provider in ("dify", "ragflow"):
            saved = {
                x["id"]: x["response"]
                for x in map(json.loads, (SAMPLES / f"{provider}.jsonl").read_text().splitlines())
            }
            self.server.replies = [(200, saved[q]) for q in ["backup", "reset-password", "stream"]]
            self.output = self.path / f"{provider}.jsonl"
            flags = ["--page-size", "5"] if provider == "ragflow" else []
            self.assertEqual(
                main(
                    [
                        *self.args(provider),
                        "--id-map",
                        str(SAMPLES / f"{provider}-map.json"),
                        *flags,
                    ]
                ),
                0,
            )
            runs.append(str(self.output))
        self.assertEqual(len(self.server.requests), 6)
        q = "How do I back up and restore my deployment?"
        self.assertEqual(
            self.server.requests[0],
            ("/v1/datasets/kb-1/retrieve", "Bearer fake-dify", {"query": q}),
        )
        self.assertEqual(
            self.server.requests[3],
            (
                "/api/v1/retrieval",
                "Bearer fake-ragflow",
                {"dataset_ids": ["kb-1"], "page": 1, "page_size": 5, "question": q},
            ),
        )
        html = self.path / "review.html"
        with redirect_stdout(io.StringIO()) as out:
            code = main(
                [
                    str(EXAMPLES / "labels.jsonl"),
                    *runs,
                    "-k",
                    "2",
                    "--html",
                    str(html),
                    "--fail-on",
                    "lost",
                ]
            )
        self.assertEqual(code, 1)
        self.assertEqual(out.getvalue(), (EXAMPLES / "report.md").read_text(encoding="utf-8"))
        self.assertNotIn(q, html.read_text(encoding="utf-8"))

    def test_only_ids_are_exported(self):
        self.server.replies = [
            (200, {"records": [{"segment": {"document_id": "知识库", "content": "private"}}]})
        ]
        main(self.args("dify"))
        self.assertEqual(self.server.requests[0][2]["query"], "保密问题")
        self.assertEqual(
            json.loads(self.output.read_text(encoding="utf-8")), {"id": "q", "results": ["知识库"]}
        )

    def test_opt_in_client_latency(self):
        self.server.replies = [(200, {"records": []})]
        with patch("rankdiff.sources.perf_counter_ns", side_effect=[100, 1250100]):
            main([*self.args("dify"), "--timing"])
        self.assertEqual(
            json.loads(self.output.read_text()), {"id": "q", "results": [], "latency_ms": 1.25}
        )

    def test_request_errors_are_sanitized(self):
        for status, body in [
            (401, b"fake-dify"),
            (302, b"redirect"),
            (200, b"private response"),
            (200, {"code": "denied", "message": "private response"}),
        ]:
            self.server.replies = [(status, body)]
            self.server.requests = []
            with (
                self.subTest(status=status),
                redirect_stderr(io.StringIO()) as error,
                self.assertRaises(SystemExit) as exc,
            ):
                main(self.args("dify"))
            self.assertEqual(exc.exception.code, 2)
            self.assertEqual(len(self.server.requests), 1)
            self.assertFalse(self.output.exists())
            for secret in ["fake-dify", "private response", "保密问题"]:
                self.assertNotIn(secret, error.getvalue())

    def test_late_error_does_not_publish_partial_results(self):
        self.input = SAMPLES / "queries.jsonl"
        self.server.replies = [(200, {"code": 0, "data": {"chunks": []}}), (200, {"code": 102})]
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            main(self.args("ragflow"))
        self.assertIn("query 2 of 3", err.getvalue())
        self.assertFalse(self.output.exists())

    def test_bad_input_and_existing_output_fail_before_network(self):
        with self.input.open("a") as out:
            out.write('{"id":"q","query":"again"}\n')
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            main(self.args("dify"))
        self.assertIn("duplicate query", err.getvalue())
        self.input = SAMPLES / "queries.jsonl"
        self.output.write_bytes(b"keep")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(self.args("dify"))
        self.assertEqual(self.output.read_bytes(), b"keep")
        self.assertFalse(self.server.requests)
