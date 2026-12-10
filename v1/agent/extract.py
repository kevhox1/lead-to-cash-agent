"""Step 1 + 2: Claude reads each contract (and amendments) and returns billing terms,
each with an exact quote. Code then verifies every quote word for word and checks
that the number it claims appears inside the quote. Unverified terms are dropped.
"""
from __future__ import annotations

import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal, Optional

import anthropic
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
MODEL = os.environ.get("C2C_MODEL", "claude-opus-5-5")
PROMPT_VERSION = "extract-v1"


class Quoted(BaseModel):
    value: float
    quote: str = Field(description="Exact sentence or phrase copied word for word from the document")
    document: str = Field(description="File name the quote comes from")


class Change(BaseModel):
    field: Literal["rate", "committed_users", "overage_rate", "discount_end"]
    value: str = Field(description="New value. Numbers as plain numbers (16.00, 400). Dates as YYYY-MM-DD.")
    effective_date: str = Field(description="YYYY-MM-DD the change takes effect")
    quote: str
    document: str


class Terms(BaseModel):
    customer_name: str
    start_date: str = Field(description="YYYY-MM-DD")
    start_date_quote: str
    rate: Quoted = Field(description="Monthly fee per Authorized User at the Start Date")
    committed_users: Quoted
    overage_rate: Quoted = Field(description="Price per user per month above the committed quantity")
    free_overage_pct: Optional[Quoted] = Field(None, description="Percent above the committed quantity allowed at no charge, if any")
    annual_increase_pct: Optional[Quoted] = Field(None, description="Increase applied on each anniversary of the Start Date, if any")
    discount_pct: Optional[Quoted] = Field(None, description="Discount on Subscription Fees, if any")
    discount_end: Optional[str] = Field(None, description="Last day (YYYY-MM-DD) of the last service period the discount covers, as stated in the order form")
    discount_end_quote: Optional[str] = None
    payment_net_days: Quoted
    early_pay_discount_pct: Optional[Quoted] = None
    early_pay_days: Optional[Quoted] = None
    changes: list[Change] = Field(default_factory=list, description="Every change made by an amendment, in date order")


SYSTEM = """You read B2B software contracts for a finance team and return the billing terms as JSON.

Rules:
- Copy every quote word for word from the document, exactly as written, including punctuation. Never paraphrase. A quote that is not found verbatim is thrown away.
- Each value must be supported by its quote. If a term is not in the documents, leave it null. Never infer or assume a term.
- Read the order form first, then every amendment. Record each amendment change in `changes`.
- If an amendment waives a price increase or fixes the price, record it as a `rate` change effective on the date the waived increase would have applied, with the fixed price as the value.
- If an amendment extends a discount, record a `discount_end` change with the new last date.
- Percentages are plain numbers: 5% is 5."""


def _client() -> anthropic.Anthropic:
    env = ROOT / ".env"
    if env.exists() and not os.environ.get("ANTHROPIC_API_KEY"):
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip()
    return anthropic.Anthropic()


def docs_for(cid: str) -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted((ROOT / "data" / "contracts").glob(f"{cid}_*.txt"))}


def call_model(client: anthropic.Anthropic, cid: str, docs: dict[str, str]) -> tuple[Terms, dict]:
    body = "\n\n".join(f"<document name=\"{n}\">\n{t}\n</document>" for n, t in docs.items())
    resp = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium"},
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Customer {cid}. Extract the billing terms.\n\n{body}"}],
        output_format=Terms,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"{cid}: no usable output (stop_reason={resp.stop_reason})")
    usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
             "model": resp.model, "request_id": resp._request_id}
    return resp.parsed_output, usage


# ---------------- verification (code, no model) ----------------
def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _num_in(value: float | str, quote: str) -> bool:
    """The claimed number must appear in the quote (18.5 matches $18.50, 5 matches 5%)."""
    nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.?\d*", quote)]
    try:
        v = float(value)
    except ValueError:
        return True  # dates are checked separately
    return any(abs(n - v) < 1e-6 for n in nums)


def _date_in(iso: str, quote: str) -> bool:
    from datetime import date
    d = date.fromisoformat(iso)
    return d.strftime("%B %-d, %Y") in quote


def verify(cid: str, t: Terms, docs: dict[str, str]) -> tuple[dict, list[str]]:
    """Return verified terms as a plain dict, plus a log of anything dropped."""
    log: list[str] = []
    normdocs = {n: _norm(x) for n, x in docs.items()}

    def found(quote: str, doc: str | None = None) -> bool:
        q = _norm(quote)
        if doc and doc in normdocs:
            return q in normdocs[doc]
        return any(q in d for d in normdocs.values())

    out: dict = {"customer_id": cid, "customer_name": t.customer_name}
    if found(t.start_date_quote) and _date_in(t.start_date, t.start_date_quote):
        out["start_date"] = {"value": t.start_date, "quote": t.start_date_quote}
    else:
        log.append("start_date: quote not verified")

    for name in ["rate", "committed_users", "overage_rate", "free_overage_pct", "annual_increase_pct",
                 "discount_pct", "payment_net_days", "early_pay_discount_pct", "early_pay_days"]:
        q: Quoted | None = getattr(t, name)
        if q is None:
            continue
        if not found(q.quote, q.document):
            log.append(f"{name}: quote not found word for word in {q.document}")
        elif not _num_in(q.value, q.quote):
            log.append(f"{name}: value {q.value} not in its quote")
        else:
            out[name] = {"value": q.value, "quote": q.quote, "document": q.document}

    if t.discount_end:
        if t.discount_end_quote and found(t.discount_end_quote) and _date_in(t.discount_end, t.discount_end_quote):
            out["discount_end"] = {"value": t.discount_end, "quote": t.discount_end_quote}
        else:
            log.append("discount_end: quote not verified")

    out["changes"] = []
    for c in t.changes:
        ok_quote = found(c.quote, c.document)
        ok_val = _date_in(c.value, c.quote) if c.field == "discount_end" else _num_in(c.value, c.quote)
        if ok_quote and ok_val:
            out["changes"].append(c.model_dump())
        else:
            log.append(f"change {c.field}={c.value}: {'quote' if not ok_quote else 'value'} not verified")
    return out, log


def extract_all(cids: list[str], run_dir: Path) -> dict[str, dict]:
    client = _client()
    run_dir.mkdir(parents=True, exist_ok=True)

    def one(cid: str):
        docs = docs_for(cid)
        terms, usage = call_model(client, cid, docs)
        verified, log = verify(cid, terms, docs)
        rec = {"raw": terms.model_dump(), "verified": verified, "dropped": log, "usage": usage,
               "prompt_version": PROMPT_VERSION}
        (run_dir / f"{cid}.json").write_text(json.dumps(rec, indent=2))
        return cid, rec

    with ThreadPoolExecutor(max_workers=6) as ex:
        return dict(ex.map(one, cids))
