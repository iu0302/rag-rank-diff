"""Document-level adapters for the Dify and RAGFlow retrieval APIs."""

import json
import re
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .core import valid_id

PROVIDERS = ("dify", "ragflow")
MAX_BYTES = 16 * 1024 * 1024


def documents(provider: str, payload: object) -> list[str]:
    """Keep one ID per hit, including repeats. An API error is never a miss."""
    if not isinstance(payload, dict):
        raise ValueError("expected a JSON response object")
    if provider == "dify":
        if "code" in payload or "error" in payload:
            raise ValueError("Dify returned an error")
        hits = payload.get("records")
    elif provider == "ragflow":
        code = payload.get("code")
        if type(code) is not int or code != 0:
            raise ValueError("expected RAGFlow success code 0")
        data = payload.get("data")
        hits = data.get("chunks") if isinstance(data, dict) else None
    else:
        raise ValueError("unknown provider")
    if not isinstance(hits, list):
        raise ValueError(f"expected {provider} records or chunks array")

    ids = []
    for rank, hit in enumerate(hits, 1):
        if not isinstance(hit, dict):
            raise ValueError(f"expected an object at rank {rank}")
        if provider == "dify":
            segment = hit.get("segment")
            if not isinstance(segment, dict):
                raise ValueError(
                    f"rank {rank}: expected segment from a Dify internal knowledge base"
                )
            hit = segment
        doc = hit.get("document_id")
        if not valid_id(doc):
            raise ValueError(f"rank {rank}: missing or invalid document_id")
        ids.append(doc)
    return ids


class _NoRedirect(HTTPRedirectHandler):
    # Never forward the API key or questions to another endpoint.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Retriever:
    def __init__(
        self,
        provider: str,
        base_url: str,
        dataset: str,
        key: str,
        page_size: int | None,
        timeout: float,
    ):
        if provider not in PROVIDERS:
            raise ValueError("unknown provider")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", dataset):
            raise ValueError("expected one dataset ID")
        base = base_url.rstrip("/")
        parts = urlsplit(base)
        if (
            not parts.hostname
            or parts.username is not None
            or parts.query
            or parts.fragment
            or "\\" in base
            or any(c.isspace() for c in base)
            or parts.port == 0
        ):
            raise ValueError("invalid API base URL")
        local = parts.hostname in ("localhost", "127.0.0.1", "::1")
        if parts.scheme != "https" and not (local and parts.scheme == "http"):
            raise ValueError("use HTTPS, or HTTP on loopback for local testing")
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError(f"set a valid {provider.upper()}_API_KEY environment variable")
        if not 0 < timeout <= 600:
            raise ValueError("--timeout must be positive and at most 600 seconds")
        self.timeout = timeout
        self.provider = provider
        self.options = {}
        if provider == "dify":
            if page_size is not None:
                raise ValueError("--page-size is for RAGFlow. Configure Dify top_k in the dataset.")
            self.url = f"{base}/datasets/{dataset}/retrieve"
        else:
            if page_size is not None and not 1 <= page_size <= 64:
                raise ValueError("--page-size must be between 1 and 64")
            self.url = f"{base}/retrieval"
            self.options = {"dataset_ids": [dataset], "page": 1, "page_size": page_size or 10}
        self._key = key
        self._opener = build_opener(_NoRedirect(), *([ProxyHandler({})] if local else []))

    def fetch(self, query: str) -> list[str]:
        field = "query" if self.provider == "dify" else "question"
        body = json.dumps({field: query, **self.options}).encode()
        request = Request(self.url, data=body, headers={"Content-Type": "application/json"})
        request.add_unredirected_header("Authorization", "Bearer " + self._key)
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read(MAX_BYTES + 1)
        except HTTPError as exc:
            exc.close()
            raise ValueError(f"{self.provider} HTTP {exc.code}") from None
        except (OSError, HTTPException, ValueError) as exc:
            raise ValueError(f"{self.provider} request failed ({type(exc).__name__})") from None
        if len(raw) > MAX_BYTES:
            raise ValueError("response exceeds 16 MiB")
        try:
            payload = json.loads(raw)
        except (ValueError, RecursionError):
            raise ValueError("invalid JSON response") from None
        return documents(self.provider, payload)
