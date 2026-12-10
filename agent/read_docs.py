"""Step 1-2: read each customer's contract folder and build the governing commercial schedule.
Claude reads; code verifies every quote on its stated page and every number inside its quote,
and decides for itself which documents are signed.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field
from pypdf import PdfReader

from .common import BETAS, MODEL, client, d, long_date

PROMPT_VERSION = "read-v2.1 / match-v2.2"


class Q(BaseModel):
    value: float
    quote: str = Field(description="Exact text copied word for word from the page")
    file: str
    page: int


class Line(BaseModel):
    item: str = Field(description="Item code from the billing item master")
    kind: Literal["initial", "ramp_step", "amendment", "add_on", "renewal_auto", "renewal_order_form"]
    start: str = Field(description="YYYY-MM-DD first day this line applies")
    end: str = Field(description="YYYY-MM-DD last day this line applies")
    quantity: Q
    unit_price: Q = Field(description="Price per user per month before any discount, as stated. For renewal_auto, the price in effect at the end of the prior term")
    increase_pct: Optional[Q] = Field(None, description="Only for renewal_auto: the renewal increase from the master agreement")
    discount_pct: Optional[Q] = None
    discount_end: Optional[str] = Field(None, description="YYYY-MM-DD last day of the last service period the discount covers, after any amendment")
    discount_end_quote: Optional[str] = None
    discount_end_file: Optional[str] = None
    discount_end_page: Optional[int] = None
    governing_file: str = Field(description="The document that sets this line's price and quantity")
    why: str = Field(description="One sentence: why this document governs, e.g. order of precedence or amendment")


class Fee(BaseModel):
    item: str
    amount: Q
    date: str


class Folder(BaseModel):
    legal_names: list[str] = Field(description="Customer legal names and d/b/a names exactly as written")
    auto_renews: bool
    auto_renew_quote: str
    auto_renew_file: str
    payment_net_days: Q
    lines: list[Line]
    one_time_fees: list[Fee] = Field(default_factory=list)
    unsigned_lines: list[Line] = Field(default_factory=list, description="Terms that appear only in unsigned or draft documents")
    notes: list[str] = Field(default_factory=list, description="Conflicts or open questions, one sentence each")


SYSTEM = """You are a revenue analyst on a forward-deployed engagement. You read one customer's contract folder and return the commercial schedule that governs billing, as JSON.

How to build the schedule:
- Use only signed documents for `lines` and `one_time_fees`. A document is signed only if its signature block shows signatures (for example "/s/ Name"). Put any terms that appear only in unsigned or draft documents in `unsigned_lines`.
- One line per product per period with a single quantity and price. When a ramp schedule, amendment or renewal changes quantity or price, end the earlier line the day before and start a new line. Lines for the same product must not overlap.
- Convert relative periods to dates. "Months 13 through 24" from a June 1, 2024 start means 2025-06-01 to 2026-05-31.
- Renewals: if a term ends on or before 2025-12-31, decide what governs the next term. A signed renewal order form governs over the master agreement when the agreement's order of precedence says so (kind renewal_order_form). Otherwise, if the master agreement renews automatically with an increase, add a renewal_auto line for the next 12-month term with unit_price = the price at the end of the prior term and increase_pct quoted from the agreement. If there is no automatic renewal and no signed renewal, add nothing after the term ends.
- Discounts: put discount_pct on the line it applies to, and the final discount end date after any signed amendment, quoting the text that sets that date.
- Map each product to an item code from the item master. One-time fees go in one_time_fees with the date they are invoiced.

Quoting rules:
- Every quote is copied word for word from the stated file and page (pages start at 1). Never paraphrase or join text from different places. A quote that is not found exactly is thrown away.
- The number in `value` must appear inside its quote.
- Never infer a term that is not written. Put conflicts or doubts in `notes`."""


def load_folder(folder: Path) -> dict[str, list[str]]:
    out = {}
    for p in sorted(folder.glob("*.pdf")):
        out[p.name] = [pg.extract_text() or "" for pg in PdfReader(p).pages]
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace(" ", " ")).strip()


def _num_in(v: float, quote: str) -> bool:
    return any(abs(float(x.replace(",", "")) - v) < 1e-6 for x in re.findall(r"\d[\d,]*\.?\d*", quote))


def signed_files(texts: dict[str, list[str]]) -> dict[str, bool]:
    return {f: "/s/" in " ".join(pages) for f, pages in texts.items()}


def verify(folder: str, f: Folder, texts: dict[str, list[str]]) -> tuple[dict, list[str]]:
    log: list[str] = []
    norm = {fn: [_norm(p) for p in pages] for fn, pages in texts.items()}
    whole = {fn: " ".join(pages) for fn, pages in norm.items()}
    signed = signed_files(texts)

    def on_page(quote: str, file: str, page: int) -> bool:
        pages = norm.get(file)
        return bool(pages) and 1 <= page <= len(pages) and _norm(quote) in pages[page - 1]

    def check_q(q: Q | None, label: str) -> dict | None:
        if q is None:
            return None
        if not on_page(q.quote, q.file, q.page):
            log.append(f"{label}: quote not found on {q.file} p.{q.page}")
            return None
        if not _num_in(q.value, q.quote):
            log.append(f"{label}: value {q.value} not inside its quote")
            return None
        return q.model_dump()

    def check_line(ln: Line, label: str) -> dict | None:
        qty, price = check_q(ln.quantity, f"{label} quantity"), check_q(ln.unit_price, f"{label} price")
        if not qty or not price:
            return None
        out = ln.model_dump()
        out["quantity"], out["unit_price"] = qty, price
        if ln.increase_pct is not None:
            out["increase_pct"] = check_q(ln.increase_pct, f"{label} increase")
            if out["increase_pct"] is None:
                return None
        if ln.discount_pct is not None:
            out["discount_pct"] = check_q(ln.discount_pct, f"{label} discount")
            ok_end = (ln.discount_end and ln.discount_end_quote and ln.discount_end_file and ln.discount_end_page
                      and on_page(ln.discount_end_quote, ln.discount_end_file, ln.discount_end_page)
                      and long_date(d(ln.discount_end)) in _norm(ln.discount_end_quote))
            if out["discount_pct"] is None or not ok_end:
                log.append(f"{label}: discount not verified, dropped")
                out["discount_pct"] = None
                out["discount_end"] = None
        return out

    result = {"folder": folder, "files": sorted(texts), "signed": signed, "prompt_version": PROMPT_VERSION}
    result["legal_names"] = [n for n in f.legal_names if _norm(n) in " ".join(whole.values())]
    for n in f.legal_names:
        if n not in result["legal_names"]:
            log.append(f"legal name not found verbatim: {n}")
    ar_ok = _norm(f.auto_renew_quote) in whole.get(f.auto_renew_file, "")
    result["auto_renews"] = f.auto_renews if ar_ok else None
    result["auto_renew_quote"] = f.auto_renew_quote if ar_ok else None
    if not ar_ok:
        log.append("renewal clause quote not verified")
    result["payment_net_days"] = check_q(f.payment_net_days, "payment terms")

    lines, unsigned = [], []
    for i, ln in enumerate(f.lines):
        if not signed.get(ln.governing_file, False):
            log.append(f"line {i} governed by unsigned {ln.governing_file}; moved to unsigned terms")
            v = check_line(ln, f"line {i}")
            if v:
                unsigned.append(v)
            continue
        v = check_line(ln, f"line {i}")
        if v:
            lines.append(v)
    for i, ln in enumerate(f.unsigned_lines):
        v = check_line(ln, f"unsigned line {i}")
        if v:
            unsigned.append(v)
    fees = []
    for fee in f.one_time_fees:
        q = check_q(fee.amount, f"fee {fee.item}")
        if q:
            fees.append({"item": fee.item, "amount": q, "date": fee.date})
    result.update({"lines": lines, "unsigned_lines": unsigned, "one_time_fees": fees, "notes": f.notes, "dropped": log})
    return result


def read_folder(cl, folder: Path, items: list[dict]) -> tuple[dict, dict]:
    texts = load_folder(folder)
    parts = []
    for fn, pages in texts.items():
        for i, p in enumerate(pages, start=1):
            parts.append(f'<page file="{fn}" page="{i}">\n{p}\n</page>')
    item_list = "\n".join(f"{r['item']}: {r['name']} ({r['unit']})" for r in items)
    resp = cl.beta.messages.parse(
        model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default",
        output_config={"effort": "high"}, system=SYSTEM,
        messages=[{"role": "user", "content": f"Billing item master:\n{item_list}\n\nCustomer folder {folder.name}:\n\n" + "\n\n".join(parts)}],
        output_format=Folder,
    )
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"{folder.name}: no usable output ({resp.stop_reason})")
    verified = verify(folder.name, resp.parsed_output, texts)
    usage = {"in": resp.usage.input_tokens, "out": resp.usage.output_tokens, "model": resp.model}
    return verified, {"raw": resp.parsed_output.model_dump(), "usage": usage}


def read_all(data: Path, items: list[dict], run_dir: Path) -> dict[str, dict]:
    cl = client()
    folders = sorted(p for p in (data / "contracts").iterdir() if p.is_dir())
    (run_dir / "read").mkdir(parents=True, exist_ok=True)

    def one(p: Path):
        v, raw = read_folder(cl, p, items)
        (run_dir / "read" / f"{p.name}.json").write_text(json.dumps({"verified": v, **raw}, indent=2))
        return p.name, {**v, "usage": raw["usage"]}

    with ThreadPoolExecutor(max_workers=6) as ex:
        return dict(ex.map(one, folders))
