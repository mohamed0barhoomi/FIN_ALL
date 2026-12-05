"""The product half of "code decides": the platform's recommend_products answer IS the facts pack.

We never re-rank, re-score or reorder it: the website's "Trouver mon assurance" page uses the same engine, so the
bot and the site must give the same answer. We only choose how many of the first ones to show (SHOWN), in their
order, and keep everything else (counts, excluded reasons, the client profile the engine derived) for the reply.

Two passes (user, stage 2): microinsurance: true first; without the flag only when that has nothing for this need.
Two removals, both stated in the reply: credit-life without a mentioned loan (it only pays out against a loan), and,
in the micro pass, what is not the category asked for. Neither reorders what remains.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from assistant.finall import client

SHOWN = 2  # recommendations shown in one reply (the first ones, in the platform's order)
ASKED = 3  # how many we ask the platform for


CREDIT_LIFE = "credit-life"
MICRO_EXCLUDED_PREFIX = "Pas une micro-assurance"  # the platform's own excluded reason under the micro filter


class Recommendation(BaseModel):
    """The platform's answer for one profile, as it came (data), plus where it came from and how the two passes went.

    micro: "micro" (pass 1 answered the need with micro-insurance), "regular" (pass 1 had none for this need: pass 2
    without the flag), None (pass 1 gave no answer at all: pass 2 is shown and nothing is said about micro).
    skipped: credit-life products dropped because the visitor mentioned no loan (user rule: borrower's insurance only
    pays out against a loan). Dropping is the only change to the platform's list: never a re-rank or a re-score."""
    ok: bool
    data: dict = Field(default_factory=dict)  # the recommend_products `data` of the pass shown, untouched
    error: Optional[dict] = None
    source: str = "live"  # live | cache | none
    cached_at: Optional[str] = None
    request: dict = Field(default_factory=dict)
    micro: Optional[str] = None
    micro_data: dict = Field(default_factory=dict)  # pass 1 (microinsurance: true), for its scarcity numbers
    loan: bool = False
    skipped: list[dict] = Field(default_factory=list)

    @property
    def kept(self) -> list[dict]:
        """The platform's list in its order, minus credit-life when no loan was mentioned (and, for pass 1, minus
        what is not the category asked for)."""
        out, cat = [], self.request.get("category")
        for r in self.data.get("recommendations") or []:
            if self.micro == "micro" and cat and r.get("category") != cat:
                continue
            if r.get("category") == CREDIT_LIFE and not self.loan:
                continue
            out.append(r)
        return out

    @property
    def shown(self) -> list[dict]:
        return self.kept[:SHOWN]

    @property
    def eligible_count(self) -> Optional[int]:
        return self.data.get("eligible_count")

    @property
    def excluded_count(self) -> Optional[int]:
        return self.data.get("excluded_count")

    @property
    def excluded_reasons(self) -> list[dict]:
        return list(self.data.get("excluded_reasons") or [])

    @property
    def client_profile(self) -> dict:
        return dict(self.data.get("client") or {})

    @property
    def micro_excluded(self) -> Optional[dict]:
        """The platform's "not a micro-insurance" reason and count from pass 1, with the total it is out of."""
        d = self.micro_data
        for x in d.get("excluded_reasons") or []:
            if str(x.get("reason", "")).startswith(MICRO_EXCLUDED_PREFIX) and x.get("count") is not None:
                total = (d.get("eligible_count") or 0) + (d.get("excluded_count") or 0)
                return {"reason": x["reason"], "count": x["count"], "total": total or None,
                        "eligible": d.get("eligible_count")}
        return None


def _skipped(data: dict, loan: bool) -> list[dict]:
    return [] if loan else [r for r in data.get("recommendations") or [] if r.get("category") == CREDIT_LIFE]


def recommend(*, categorie: Optional[str], governorate: Optional[str], activity: Optional[str],
              income_frequency: Optional[str], loan: bool = False) -> Recommendation:
    """Two passes (user, stage 2): micro-insurance first; if it has nothing usable for this need (no eligible
    product, or none of the category asked for once credit-life without a loan is set aside), the same request
    without the flag, and the reply says plainly that there is no micro-insurance for this need. Never "nothing
    exists" when regular insurers have products."""
    req = {k: v for k, v in {"category": categorie, "governorate": governorate, "activity": activity,
                             "income_frequency": income_frequency, "limit": ASKED}.items() if v is not None}
    loan = bool(loan) or categorie == CREDIT_LIFE
    r1 = client.recommend_products(**req, microinsurance=True)
    d1 = r1.data if r1.ok and isinstance(r1.data, dict) else {}
    first = Recommendation(ok=r1.ok, data=d1, error=r1.error, source=r1.source, cached_at=r1.cached_at,
                           request=req, micro="micro", micro_data=d1, loan=loan, skipped=_skipped(d1, loan))
    if r1.ok and first.eligible_count and first.kept:
        return first
    r2 = client.recommend_products(**req)
    d2 = r2.data if r2.ok and isinstance(r2.data, dict) else {}
    return Recommendation(ok=r2.ok, data=d2, error=r2.error, source=r2.source, cached_at=r2.cached_at, request=req,
                          micro="regular" if r1.ok else None, micro_data=d1, loan=loan, skipped=_skipped(d2, loan))


def card(rec: dict) -> dict:
    """What the UI draws for one recommended product: only fields the platform returned, nothing filled in."""
    keys = ("product_id", "name", "company_id", "company_name", "category", "category_label", "is_microinsurance",
            "status", "source_url", "local_agencies")
    out: dict[str, Any] = {k: rec.get(k) for k in keys}
    out["id"] = rec.get("product_id")
    return out


def product_card(p: dict) -> dict:
    """The same card from a get_product / search_products object (its id field is `id`)."""
    keys = ("id", "name", "company_id", "company_name", "category", "category_label", "is_microinsurance",
            "status", "source_url")
    out: dict[str, Any] = {k: p.get(k) for k in keys}
    out["product_id"] = p.get("id")
    return out
