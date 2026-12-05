"""A stand-in for the FinAll Django API: an httpx2 MockTransport answering with the contract's REAL captured
responses (fixtures/finall_contract.json, verbatim). No Django needed."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import parse_qsl

import httpx2

CONTRACT = json.loads((Path(__file__).parent / "fixtures" / "finall_contract.json").read_text(encoding="utf-8"))
CONSTRUCTED = json.loads((Path(__file__).parent / "fixtures" / "finall_constructed.json").read_text(encoding="utf-8"))
BASE_PATH = "/api/tools/"


def envelope(name: str) -> dict:
    """The real response of one captured call (a deep copy); `finall_constructed.json` names are test-built ones."""
    item = CONTRACT[name] if name in CONTRACT else CONSTRUCTED[name]
    return json.loads(json.dumps(item["response"] if "response" in item else item))


class FinallStub:
    """Routes on (method, path below /api/tools/). `routes` values: a dict (JSON 200), an httpx2.Response, an
    exception instance to raise, a callable(body) returning one of those, or a list of those consumed one per
    request. Unknown route -> not_found envelope.

    recommend/ by default: the captured answer, except for the micro-insurance pass (microinsurance: true), which
    gets the constructed "no micro-insurance for this need" answer: the two-pass flow then shows the captured one."""

    def __init__(self):
        self.requests: list[dict] = []
        self.routes: dict[tuple[str, str], object] = {
            ("GET", "reference-values/"): envelope("get_reference_values"),
            ("GET", "products/"): envelope("search_products"),
            ("GET", "products/pr-new-enda-micro-assurance-hosp/"): envelope("get_product"),
            ("POST", "compare/"): envelope("compare_products"),
            ("POST", "recommend/"): micro_or(envelope("recommend_micro_none"), envelope("recommend_products")),
            ("GET", "agencies/"): envelope("find_agencies_governorate"),
            ("GET", "companies/imf-enda-tamweel/"): envelope("get_company"),
        }

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path.removeprefix(BASE_PATH)
        body = json.loads(request.content) if request.content else None
        self.requests.append({"method": request.method, "path": path, "params": dict(parse_qsl(request.url.query.decode()
                              if isinstance(request.url.query, bytes) else request.url.query)), "body": body})
        answer = self.routes.get((request.method, path), envelope("error_not_found"))
        if isinstance(answer, list):
            answer = answer.pop(0) if len(answer) > 1 else answer[0]
        if callable(answer):
            answer = answer(body)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, httpx2.Response):
            return answer
        return httpx2.Response(200, json=answer)

    def factory(self, timeout):
        return httpx2.Client(transport=httpx2.MockTransport(self.handler), timeout=timeout)


def micro_or(micro: object, regular: object):
    """A recommend/ route answering `micro` to the microinsurance pass and `regular` to the other."""
    return lambda body: micro if (body or {}).get("microinsurance") else regular


def plug(monkeypatch) -> FinallStub:
    from assistant.finall import client
    stub = FinallStub()
    monkeypatch.setattr(client, "_make_client", stub.factory)
    return stub
