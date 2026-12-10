"""Step 3: compare verified contract terms with invoices, usage and payments.
Pure code. No model. Every finding carries its contract quotes and invoice line IDs.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
YEAR = 2025
MONTHS = [f"{YEAR}-{m:02d}" for m in range(1, 13)]
TOL = 0.01


def _read(name: str) -> list[dict]:
    with (ROOT / "data" / name).open() as f:
        return list(csv.DictReader(f))


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _month_end(ym: str) -> date:
    y, m = int(ym[:4]), int(ym[5:])
    return date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def _month_start(ym: str) -> date:
    return date(int(ym[:4]), int(ym[5:]), 1)


def _anniversaries(start: date, after: date, upto: date) -> int:
    """Count anniversaries of start that fall strictly after `after` and on or before `upto`."""
    n = 0
    y = start.year + 1
    while True:
        try:
            a = date(y, start.month, start.day)
        except ValueError:
            a = date(y, start.month, 28)
        if a > upto:
            return n
        if a > after:
            n += 1
        y += 1


def expected_terms(t: dict, ym: str) -> dict | None:
    """Contract terms in force for service month ym, built from verified terms + amendments."""
    if "start_date" not in t or "rate" not in t or "committed_users" not in t:
        return None
    start = _d(t["start_date"]["value"])
    if _month_start(ym) < date(start.year, start.month, 1):
        return None
    rate, rate_from = t["rate"]["value"], start
    users = t["committed_users"]["value"]
    over = t.get("overage_rate", {}).get("value")
    disc_end = _d(t["discount_end"]["value"]) if "discount_end" in t else None
    src = {"rate": [t["rate"]["quote"]], "discount": []}
    for c in sorted(t.get("changes", []), key=lambda c: c["effective_date"]):
        if _d(c["effective_date"]) > _month_start(ym):
            continue
        if c["field"] == "rate":
            rate, rate_from = float(c["value"]), _d(c["effective_date"])
            src["rate"].append(c["quote"])
        elif c["field"] == "committed_users":
            users = float(c["value"])
        elif c["field"] == "overage_rate":
            over = float(c["value"])
        elif c["field"] == "discount_end":
            disc_end = _d(c["value"])
            src["discount"].append(c["quote"])
    # an amendment's discount extension counts even when signed after the month (it covers the period)
    for c in t.get("changes", []):
        if c["field"] == "discount_end" and _d(c["value"]) > (disc_end or date.min):
            disc_end = _d(c["value"])
            if c["quote"] not in src["discount"]:
                src["discount"].append(c["quote"])
    inc = t.get("annual_increase_pct", {}).get("value", 0) or 0
    n_inc = _anniversaries(start, rate_from if rate_from != start else start, _month_start(ym)) if inc else 0
    # an explicit rate fixed on an anniversary date replaces that anniversary's increase
    eff_rate = round(rate * (1 + inc / 100) ** n_inc, 2)
    pre_inc_rate = round(rate * (1 + inc / 100) ** max(0, n_inc - 1), 2) if n_inc else None
    disc = t.get("discount_pct", {}).get("value", 0) or 0
    disc_on = bool(disc and disc_end and _month_end(ym) <= disc_end)
    free = t.get("free_overage_pct", {}).get("value", 0) or 0
    return {"rate": eff_rate, "pre_increase_rate": pre_inc_rate, "increases_applied": n_inc,
            "users": int(users), "overage_rate": over, "free_pct": free,
            "discount_pct": disc, "discount_on": disc_on, "sources": src}


def reconcile(terms: dict[str, dict]) -> list[dict]:
    inv = _read("invoices.csv")
    usage = {(r["customer_id"], r["month"]): int(r["peak_active_users"]) for r in _read("usage.csv")}
    pays = _read("payments.csv")
    names = {r["customer_id"]: r["customer_name"] for r in _read("customers.csv")}

    lines = defaultdict(list)
    for r in inv:
        lines[(r["customer_id"], r["service_period"])].append(r)

    raw: list[dict] = []  # one row per customer-month-issue, grouped later

    for cid, t in terms.items():
        q = lambda k: t.get(k, {}).get("quote")
        for ym in MONTHS:
            e = expected_terms(t, ym)
            ls = lines.get((cid, ym), [])
            if e is None:
                continue
            sub = [x for x in ls if x["line_type"] == "subscription"]
            ovr = [x for x in ls if x["line_type"] == "overage"]
            # subscription price
            factor = 1 - (e["discount_pct"] / 100 if e["discount_on"] else 0)
            exp_unit = round(e["rate"] * factor, 2)
            for s in sub:
                billed_unit = float(s["unit_price"])
                qty = int(s["quantity"])
                exp_amt = round(e["users"] * exp_unit, 2)
                gap = round(exp_amt - float(s["amount"]), 2)
                if abs(gap) <= TOL:
                    continue
                disc_rate = round(e["rate"] * (1 - e["discount_pct"] / 100), 2) if e["discount_pct"] else None
                if e["discount_pct"] and not e["discount_on"] and abs(billed_unit - disc_rate) <= TOL:
                    kind, quotes = "discount_past_end", [q("discount_pct"), q("discount_end")] + e["sources"]["discount"]
                elif e["pre_increase_rate"] and abs(billed_unit - round(e["pre_increase_rate"] * factor, 2)) <= TOL:
                    kind, quotes = "increase_not_billed", [q("annual_increase_pct"), q("start_date")]
                else:
                    kind, quotes = "rate_mismatch", e["sources"]["rate"]
                raw.append({"customer_id": cid, "type": kind, "month": ym, "gap": gap,
                            "detail": f"billed {qty} users at ${billed_unit:,.2f}, contract ${exp_unit:,.2f}",
                            "quotes": [x for x in quotes if x], "lines": [s["line_id"]]})
            # overage
            used = usage.get((cid, ym), 0)
            free_cap = int(e["users"] * (1 + e["free_pct"] / 100))
            over_users = max(0, used - free_cap)
            exp_over = round(over_users * (e["overage_rate"] or 0), 2)
            billed_over = round(sum(float(x["amount"]) for x in ovr), 2)
            if abs(exp_over - billed_over) > TOL:
                raw.append({"customer_id": cid, "type": "overage_not_billed" if exp_over > billed_over else "overage_overbilled",
                            "month": ym, "gap": round(exp_over - billed_over, 2),
                            "detail": f"{used} active users vs {free_cap} allowed; billed ${billed_over:,.2f} overage, contract ${exp_over:,.2f}",
                            "quotes": [x for x in [q("committed_users"), q("overage_rate"), q("free_overage_pct")] if x],
                            "lines": [x["line_id"] for x in ovr] or [ls[0]["line_id"]] if ls else []})

    # payments
    inv_tot = defaultdict(float)
    inv_meta = {}
    for r in inv:
        inv_tot[r["invoice_id"]] += float(r["amount"])
        inv_meta[r["invoice_id"]] = (r["customer_id"], r["invoice_date"], r["service_period"])
    paid = defaultdict(float)
    paid_dates = {}
    unapplied = []
    for p in pays:
        if p["applied_to_invoice"]:
            paid[p["applied_to_invoice"]] += float(p["amount"])
            paid_dates[p["applied_to_invoice"]] = p["payment_date"]
        else:
            unapplied.append(p)
    for iid, total in inv_tot.items():
        cid, idate, ym = inv_meta[iid]
        if cid not in terms:
            continue
        t = terms[cid]
        total = round(total, 2)
        if iid not in paid:
            match = next((u for u in unapplied if u["customer_id"] == cid and abs(float(u["amount"]) - total) <= TOL), None)
            if match:
                raw.append({"customer_id": cid, "type": "payment_unmatched", "month": ym, "gap": total,
                            "detail": f"{match['payment_id']} for ${float(match['amount']):,.2f} on {match['payment_date']} was never applied; {iid} still shows open",
                            "quotes": [], "lines": [iid, match["payment_id"]]})
            else:
                raw.append({"customer_id": cid, "type": "invoice_unpaid", "month": ym, "gap": total,
                            "detail": f"{iid} for ${total:,.2f} has no payment", "quotes": [], "lines": [iid]})
            continue
        allowed = total
        ep, ed = t.get("early_pay_discount_pct"), t.get("early_pay_days")
        if ep and ed and (_d(paid_dates[iid]) - _d(idate)).days <= ed["value"]:
            allowed = round(total * (1 - ep["value"] / 100), 2)
        short = round(allowed - paid[iid], 2)
        if short > TOL:
            raw.append({"customer_id": cid, "type": "payment_short", "month": ym, "gap": short,
                        "detail": f"{iid} for ${total:,.2f}, paid ${paid[iid]:,.2f}" + (f" (early-pay allowance ${total - allowed:,.2f} already counted)" if allowed != total else ""),
                        "quotes": [x for x in [(ep or {}).get("quote")] if x], "lines": [iid]})

    # group into findings: one per customer and type
    groups = defaultdict(list)
    for r in raw:
        groups[(r["customer_id"], r["type"])].append(r)
    findings = []
    for (cid, kind), rs in groups.items():
        rs.sort(key=lambda r: r["month"])
        quotes = list(dict.fromkeys(qq for r in rs for qq in r["quotes"]))
        findings.append({"customer_id": cid, "customer": names.get(cid, cid), "type": kind,
                         "months": [r["month"] for r in rs], "dollar_impact": round(sum(r["gap"] for r in rs), 2),
                         "detail": rs[0]["detail"], "contract_quotes": quotes,
                         "evidence_lines": [l for r in rs for l in r["lines"]]})
    findings.sort(key=lambda f: -abs(f["dollar_impact"]))
    for i, f in enumerate(findings, start=1):
        f["id"] = f"F{i:02d}"
    return findings
