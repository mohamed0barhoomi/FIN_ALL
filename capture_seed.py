#!/usr/bin/env python3
"""Capture the FinAll assistant's offline seed from a running FinAll platform. Standard library only.

    python capture_seed.py                          # against http://localhost:8000, writes data/seed/
    python capture_seed.py --base http://host:8000 --out data/seed

Run it on the machine where the platform (Django) runs, from the root of the assistant's repo, with any Python 3.8+
(no virtualenv, no package to install). The platform's tools API needs no key, and this script never asks for one
or prints one. Then commit data/seed/.

It fetches what the assistant needs to answer offline, and writes it in the exact format the assistant reads
(assistant/finall/client.py): one JSON file per call, {"tool", "args", "fetched_at", "data"}, with the file name
derived exactly like client._key, plus the learned activity -> segment table (_activity_segments.json). A test in
the assistant's suite (test_capture_seed.py) checks that this file and the client agree on the file names and the
format.

Exit code: 0 if at least one recommend_products answer was written; 1 if none was (nothing useful captured);
2 if the platform could not be reached at all, or what answers at --base is not the platform's tools API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------------------------------- what to fetch
# Literals on purpose: this script cannot read the assistant's settings. The test suite checks they match
# FINALL_CACHE_PROFILES / FINALL_CACHE_GOVERNORATES defaults, the 8 platform categories and the bot's limit.
PROFILES = [("agricultrice", "seasonal")]  # (activity, income_frequency): the demo's visitors
GOVERNORATES = ["Kairouan", "Sousse"]
CATEGORIES = ["vehicle", "property", "health", "life", "accident", "agricultural", "credit-life", "other"]
RECO_LIMIT = 3  # what the bot asks recommend_products for (assistant.finall.products.ASKED)
MICRO_LIST_LIMIT = 20  # search_products?microinsurance=true
AGENCY_LIMIT = 100  # find_agencies per governorate; retried with AGENCY_LIMIT_FALLBACK if refused
AGENCY_LIMIT_FALLBACK = 20
TIMEOUT_S = 10

# ---------------------------------------------------------------------------------------------------- the format
# These four mirror assistant/finall/client.py EXACTLY (test_capture_seed.py compares them).
RECO_TOOL = "recommend_segment"
LEARNED_FILE = "_activity_segments.json"


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFKD", (s or "").casefold()) if not unicodedata.combining(c))


def key(tool, args):
    canon = json.dumps(args, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "{}-{}".format(tool, hashlib.sha1(canon.encode("utf-8")).hexdigest()[:16])


def reco_args(segment, body):
    return {"segment": segment or "", "governorate": fold(body.get("governorate") or ""),
            "income_frequency": body.get("income_frequency") or "", "category": body.get("category") or "",
            "microinsurance": bool(body.get("microinsurance"))}


# ---------------------------------------------------------------------------------------------------- HTTP

class Unreachable(Exception):
    pass


class NotThePlatform(ValueError):
    """Something answers at that address, but not the FinAll tools API."""


def http_fetch(method, url, body):
    """The decoded envelope {"ok": ...}. Raises Unreachable when no server answers; ValueError on a non-envelope."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:  # a 4xx with an {"ok": false} envelope is an answer, not a failure
        raw = e.read()
        if not raw:
            raise ValueError("HTTP {}".format(e.code))
    except (urllib.error.URLError, OSError) as e:
        raise Unreachable(str(getattr(e, "reason", e)))
    return decode(raw)


def decode(raw):
    """Bytes -> the platform's envelope, or NotThePlatform."""
    try:
        env = json.loads(raw.decode("utf-8"))
    except ValueError:
        raise NotThePlatform("the answer is not JSON")
    if not isinstance(env, dict) or not isinstance(env.get("ok"), bool):
        raise NotThePlatform("the answer is not the platform's {ok, data} envelope")
    return env


# ---------------------------------------------------------------------------------------------------- capture

class Capture:
    def __init__(self, api, out, fetch=http_fetch, say=print):
        self.api, self.out, self.fetch, self.say = api, Path(out), fetch, say
        self.counts = {}
        self.failures = []
        self.learned = {}

    def _now(self):
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _write(self, name, payload):
        self.out.mkdir(parents=True, exist_ok=True)
        tmp = self.out / (name + ".tmp")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(self.out / name)

    def _store(self, tool, args, data):
        entry = {"tool": tool, "args": args, "fetched_at": self._now(), "data": data}
        self._write(key(tool, args) + ".json", json.dumps(entry, ensure_ascii=False))
        self.counts[tool] = self.counts.get(tool, 0) + 1

    def call(self, label, method, path, params=None, body=None):
        """The data of an ok answer, or None (the failure is recorded and printed)."""
        url = self.api + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        try:
            env = self.fetch(method, url, body)
        except Unreachable:
            raise
        except ValueError as e:
            self._fail(label, str(e))
            return None
        if not env["ok"]:
            err = env.get("error") or {}
            self._fail(label, "{}: {}".format(err.get("code"), err.get("message")))
            return None
        return env.get("data")

    def _fail(self, label, why):
        self.failures.append((label, why))
        self.say("  FAILED {}: {}".format(label, why))

    def run(self):
        self.say("FinAll seed capture: {} -> {}".format(self.api, self.out))
        self.say("  profiles (activity, income): {}".format(PROFILES))
        self.say("  governorates: {}".format(GOVERNORATES))
        self.say("  categories: {}".format(CATEGORIES))
        self.say("  recommend_products limit: {}, with microinsurance=true and without".format(RECO_LIMIT))
        n = len(PROFILES) * len(GOVERNORATES) * len(CATEGORIES) * 2
        self.say("  -> 1 reference values, 1 micro-insurance list + its details, {} agency lists, {} recommendations"
                 .format(len(GOVERNORATES), n))

        # Reference values (args {}, as the client stores them). Also the check that this IS the platform.
        try:
            data = self.fetch("GET", self.api + "reference-values/", None)
        except NotThePlatform as e:
            self.say("ERROR: something answers at {} but it is not the FinAll platform's tools API ({}). "
                     "Check --base.".format(self.api, e))
            return 2
        if data["ok"]:
            self._store("get_reference_values", {}, data.get("data"))
        else:
            self._fail("get_reference_values", "{}".format(data.get("error")))

        # Micro-insurance list, then each product's detail.
        args = {"microinsurance": "true", "limit": MICRO_LIST_LIMIT}
        data = self.call("search_products microinsurance", "GET", "products/", params=args)
        if data is not None:
            self._store("search_products", args, data)
            for p in data.get("results") or []:
                pid = p.get("id") if isinstance(p, dict) else None
                if not pid:
                    continue
                d = self.call("get_product " + pid, "GET", "products/{}/".format(urllib.parse.quote(pid, safe="")))
                if d is not None:
                    self._store("get_product", {"product_id": pid}, d)

        # Agencies of each governorate.
        for gov in GOVERNORATES:
            args = {"governorate": gov, "limit": AGENCY_LIMIT}
            d = self.call("find_agencies " + gov, "GET", "agencies/", params=args)
            if d is None:
                args = {"governorate": gov, "limit": AGENCY_LIMIT_FALLBACK}
                d = self.call("find_agencies {} (limit {})".format(gov, AGENCY_LIMIT_FALLBACK), "GET", "agencies/",
                              params=args)
            if d is not None:
                self._store("find_agencies", args, d)

        # Recommendations: profile x governorate x category x (micro true / absent), keyed on the derived segment.
        for act, inc in PROFILES:
            for gov in GOVERNORATES:
                for cat in CATEGORIES:
                    for micro in (True, None):
                        body = {"governorate": gov, "activity": act, "income_frequency": inc, "category": cat,
                                "limit": RECO_LIMIT}
                        if micro:
                            body["microinsurance"] = True
                        label = "recommend_products {}/{}/{}/{}{}".format(act, inc, gov, cat, " micro" if micro else "")
                        d = self.call(label, "POST", "recommend/", body=body)
                        if d is None:
                            continue
                        client = d.get("client") or {}
                        seg = client.get("segment") or ""
                        if body.get("activity") or not client.get("segment_derived_from_activity"):
                            self.learned[fold(body.get("activity") or "").strip()] = seg
                        self._store(RECO_TOOL, reco_args(seg, body), d)

        if self.learned:
            path = self.out / LEARNED_FILE
            try:
                table = json.loads(path.read_text(encoding="utf-8"))
                table = table if isinstance(table, dict) else {}
            except (OSError, ValueError):
                table = {}
            table.update(self.learned)  # what this capture learned wins over an older seed
            self._write(LEARNED_FILE, json.dumps(table, ensure_ascii=False, indent=0))
            self.counts["learned activity -> segment"] = len(self.learned)

        self.say("Written to {}:".format(self.out))
        for tool, count in sorted(self.counts.items()):
            self.say("  {:28} {}".format(tool, count))
        if self.failures:
            self.say("{} call(s) FAILED (listed above).".format(len(self.failures)))
        live_reco = self.counts.get(RECO_TOOL, 0)
        if live_reco == 0:
            self.say("ERROR: no recommend_products answer was captured: the seed has no products. Nothing to commit.")
            return 1
        self.say("OK: {} recommendations captured. Now commit {}.".format(live_reco, self.out))
        return 0


def api_root(base):
    base = base.rstrip("/")
    return base + "/" if base.endswith("/api/tools") else base + "/api/tools/"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Capture the FinAll assistant's offline seed from the platform API.")
    ap.add_argument("--base", default="http://localhost:8000", help="the platform's address (default %(default)s)")
    ap.add_argument("--out", default="data/seed", help="where to write the seed (default %(default)s)")
    a = ap.parse_args(argv)
    cap = Capture(api_root(a.base), a.out)
    try:
        return cap.run()
    except Unreachable as e:
        print("ERROR: cannot reach the platform at {} ({}). Is Django running?".format(cap.api, e))
        return 2


if __name__ == "__main__":
    sys.exit(main())
