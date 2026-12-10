"""Step 4-6: reconcile, classify, size. Pure code, no model.
Contract (verified schedule) vs billing by customer, item and service month; CRM ARR vs contract ARR;
invoices vs cash. Ambiguity goes to client questions or the review queue, never into the totals.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date

from .common import FY_END, FY_MONTHS, FY_START, SNAPSHOT, add_months, d, money, month_end

TOL = 1.0
LABEL = {
    "ramp_step_not_billed": "Ramp price step never billed",
    "renewal_increase_not_billed": "Renewal increase never billed",
    "addon_never_invoiced": "Add-on never invoiced",
    "setup_fee_never_invoiced": "Setup fee never invoiced",
    "discount_past_end": "Discount kept after its end date",
    "quantity_below_contract": "Billed fewer users than contracted",
    "price_below_contract": "Billed below the contract price",
    "billed_above_contract": "Billed above the contract price",
    "contract_never_billed": "Signed contract never billed",
    "short_payment": "Short payment never followed up",
    "deposit_never_applied": "Deposit received but never applied",
    "invoice_unpaid": "Invoice unpaid past due",
    "crm_arr_above_contract": "CRM ARR above what contracts support",
    "crm_arr_below_contract": "CRM ARR below what contracts support",
    "crm_counts_churned_customer": "CRM counts a customer that did not renew",
}
BUCKET = {k: "revenue" for k in LABEL}
BUCKET.update({"short_payment": "cash", "deposit_never_applied": "cash", "invoice_unpaid": "cash",
               "crm_arr_above_contract": "arr", "crm_arr_below_contract": "arr", "crm_counts_churned_customer": "arr"})


def _line_rate(ln: dict, m: date) -> float:
    price = ln["unit_price"]["value"] * (1 + (ln["increase_pct"]["value"] / 100 if ln.get("increase_pct") else 0))
    price = money(price)
    disc = ln.get("discount_pct")
    if disc and ln.get("discount_end") and month_end(m) <= d(ln["discount_end"]):
        return money(price * (1 - disc["value"] / 100))
    return price


def _list_price(ln: dict) -> float:
    return money(ln["unit_price"]["value"] * (1 + (ln["increase_pct"]["value"] / 100 if ln.get("increase_pct") else 0)))


def _active(ln: dict, m: date) -> bool:
    return d(ln["start"]) <= m <= d(ln["end"])


def _quotes(*qs) -> list[dict]:
    out = []
    for q in qs:
        if q and q.get("quote"):
            item = {"quote": q["quote"], "file": q["file"], "page": q["page"]}
            if item not in out:
                out.append(item)
    return out


def reconcile(reads: dict[str, dict], clusters: list[dict], data: dict, shared_payers: list[str] | None = None) -> dict:
    inv, apps, deps, crm, bcust = data["invoices"], data["applications"], data["deposits"], data["crm"], data["billing_customers"]
    findings, questions, review = [], [], []

    by_bill = {}
    for c in clusters:
        for b in c["billing_customer_ids"]:
            by_bill[b] = c
    by_payer = {p: c for c in clusters for p in c["bank_payers"]}
    by_crm = {a: c for c in clusters for a in c["crm_accounts"]}
    folder_name = lambda f: re.sub(r"^\d+_", "", f).replace("_", " ") if f else None

    def cname(c: dict) -> str:
        if c["contract_folder"]:
            return folder_name(c["contract_folder"]).replace(" and ", " & ")
        if c["crm_accounts"]:
            return c["crm_accounts"][0]
        b = next((x for x in bcust if x["customer_id"] in c["billing_customer_ids"]), None)
        return b["customer_name"] if b else (c["bank_payers"] or ["Unknown"])[0]

    # billed amounts by cluster, item, month (invoice lines spread evenly over their service months)
    billed = defaultdict(float)
    billed_lines = defaultdict(list)
    for r in inv:
        c = by_bill.get(r["customer_id"])
        if not c:
            continue
        months = int(r["months"])
        start = d(r["service_start"])
        span = [add_months(start, i) for i in range(months)] if months else [date(start.year, start.month, 1)]
        for m in span:
            if FY_START <= m <= FY_END:
                billed[(c["id"], r["item"], m)] += float(r["amount"]) / len(span)
                billed_lines[(c["id"], r["item"], m)].append(r)

    for c in clusters:
        if c["needs_review"]:
            review.append({"type": "customer_match", "cluster": c["id"], "customer": cname(c), "confidence": c["confidence"],
                           "reason": c["reason"], "names": {"contract": c["contract_folder"], "crm": c["crm_accounts"],
                                                            "billing": c["billing_customer_ids"], "bank": c["bank_payers"]}})
        f = c["contract_folder"]
        has_bill = any(k[0] == c["id"] for k in billed)
        if not f:
            if c["billing_customer_ids"]:
                amt = money(sum(v for k, v in billed.items() if k[0] == c["id"]))
                questions.append({"type": "billing_without_contract", "customer": cname(c), "cluster": c["id"], "dollar_at_risk": amt,
                                  "question": f"We see {cname(c)} billed ${amt:,.2f} for 2025 and recorded in the CRM, but no contract in the data room. Can you share the signed order form and master agreement?"})
            continue
        rd = reads.get(f)
        if not rd:
            continue
        lines = rd["lines"]
        items = sorted({ln["item"] for ln in lines} | {x["item"] for x in rd["one_time_fees"]})
        expected = defaultdict(float)
        for m in FY_MONTHS:
            for ln in lines:
                if _active(ln, m):
                    expected[(ln["item"], m)] += ln["quantity"]["value"] * _line_rate(ln, m)
        for fee in rd["one_time_fees"]:
            fd = d(fee["date"])
            if FY_START <= fd <= FY_END:
                expected[(fee["item"], date(fd.year, fd.month, 1))] += fee["amount"]["value"]

        if c["needs_review"]:
            continue  # held: no dollars until the match is confirmed

        if not has_bill and sum(expected.values()) > TOL:
            ln0 = lines[0]
            amt = money(sum(expected.values()))
            findings.append({"customer": cname(c), "cluster": c["id"], "folder": f, "type": "contract_never_billed",
                             "months": sorted({m.isoformat()[:7] for (_, m), v in expected.items() if v > 0}), "dollar": amt,
                             "detail": f"Signed contract starting {ln0['start']} has no invoices at all in 2025",
                             "quotes": _quotes(ln0["quantity"], ln0["unit_price"]), "records": [],
                             "monthly": [{"month": m.isoformat()[:7], "expected": money(sum(v for (i, mm), v in expected.items() if mm == m)), "billed": 0.0} for m in FY_MONTHS]})
            continue

        for item in items:
            exp_m = {m: expected.get((item, m), 0.0) for m in FY_MONTHS}
            bil_m = {m: billed.get((c["id"], item, m), 0.0) for m in FY_MONTHS}
            gap = money(sum(exp_m.values()) - sum(bil_m.values()))
            if abs(gap) <= TOL:
                continue
            monthly = [{"month": m.isoformat()[:7], "expected": money(exp_m[m]), "billed": money(bil_m[m])} for m in FY_MONTHS]
            gap_months = [m for m in FY_MONTHS if abs(exp_m[m] - bil_m[m]) > 0.5]
            recs = sorted({r["invoice_number"] for m in gap_months for r in billed_lines.get((c["id"], item, m), [])})
            base = {"customer": cname(c), "cluster": c["id"], "folder": f, "months": [m.isoformat()[:7] for m in gap_months],
                    "dollar": gap, "monthly": monthly, "records": recs}
            if sum(bil_m.values()) == 0:
                fee = next((x for x in rd["one_time_fees"] if x["item"] == item), None)
                if fee:
                    findings.append({**base, "type": "setup_fee_never_invoiced", "detail": f"One-time fee of ${fee['amount']['value']:,.2f} due {fee['date']} was never invoiced",
                                     "quotes": _quotes(fee["amount"])})
                else:
                    ln = next(x for x in lines if x["item"] == item)
                    findings.append({**base, "type": "addon_never_invoiced", "detail": f"{item} for {ln['quantity']['value']:g} users from {ln['start']} was never invoiced",
                                     "quotes": _quotes(ln["quantity"], ln["unit_price"])})
                continue
            if gap < 0:
                findings.append({**base, "type": "billed_above_contract", "detail": f"{item} billed ${-gap:,.2f} more than the contract supports",
                                 "quotes": _quotes(*[x["unit_price"] for x in lines if x["item"] == item])})
                continue
            m0 = gap_months[0]
            ln = next((x for x in lines if x["item"] == item and _active(x, m0)), None)
            bl = billed_lines.get((c["id"], item, m0), [])
            b_rate = float(bl[0]["rate"]) if bl else 0.0
            b_qty = int(bl[0]["quantity"]) if bl else 0
            unsigned = next((x for x in rd["unsigned_lines"] if x["item"] == item and _active(x, m0)), None)
            prev = next((x for x in lines if x["item"] == item and ln and x["end"] < ln["start"]
                         and (d(ln["start"]) - d(x["end"])).days == 1), None) if ln else None
            exp_rate = _line_rate(ln, m0) if ln else 0
            if unsigned and abs(b_rate - _line_rate(unsigned, m0)) < 0.01:
                questions.append({"type": "unsigned_document_followed", "customer": cname(c), "cluster": c["id"], "folder": f,
                                  "dollar_at_risk": gap, "months": base["months"],
                                  "question": f"Billing for {cname(c)} has used ${b_rate:,.2f} per user since {m0:%B %Y}, which matches an unsigned draft amendment. The signed price is ${exp_rate:,.2f}. Was the amendment signed? If not, 2025 is underbilled by ${gap:,.2f}.",
                                  "quotes": _quotes(unsigned["unit_price"], ln["unit_price"] if ln else None)})
                continue
            if ln and ln.get("discount_pct") and abs(b_rate - money(_list_price(ln) * (1 - ln["discount_pct"]["value"] / 100))) < 0.01 and abs(exp_rate - _list_price(ln)) < 0.01:
                kind, det, q = "discount_past_end", f"Billed ${b_rate:,.2f} with the {ln['discount_pct']['value']:g}% discount after it ended {ln['discount_end']}; contract ${exp_rate:,.2f}", \
                    _quotes(ln["discount_pct"], {"quote": ln.get("discount_end_quote"), "file": ln.get("discount_end_file"), "page": ln.get("discount_end_page")})
            elif ln and b_qty and b_qty < ln["quantity"]["value"]:
                kind, det, q = "quantity_below_contract", f"Billed {b_qty} users from {m0:%B %Y}; contract requires {ln['quantity']['value']:g}", _quotes(ln["quantity"])
            elif ln and prev and ln["kind"] == "ramp_step" and abs(b_rate - _line_rate(prev, m0)) < 0.01:
                kind, det, q = "ramp_step_not_billed", f"Price stayed at ${b_rate:,.2f} after the ramp step to ${exp_rate:,.2f} on {ln['start']}", _quotes(ln["unit_price"])
            elif ln and ln["kind"] in ("renewal_auto",) and abs(b_rate - ln["unit_price"]["value"]) < 0.01:
                kind, det, q = "renewal_increase_not_billed", f"Renewal from {ln['start']} billed at the old ${b_rate:,.2f}; contract increase to ${exp_rate:,.2f}", _quotes(ln["increase_pct"], ln["unit_price"])
            else:
                kind, det, q = "price_below_contract", f"Billed ${b_rate:,.2f} per user; contract ${exp_rate:,.2f}" if ln else "Billed below contract", _quotes(ln["unit_price"] if ln else None)
            findings.append({**base, "type": kind, "detail": det, "quotes": q})

    # CRM ARR at Dec 31, 2025 vs contract ARR (recurring, before temporary discounts)
    dec = date(2025, 12, 1)
    crm_arr = defaultdict(float)
    crm_opps = defaultdict(list)
    for o in crm:
        c = by_crm.get(o["account_name"])
        if c and o["stage"] == "Closed Won" and d(o["term_start"]) <= date(2025, 12, 31) <= d(o["term_end"]):
            crm_arr[c["id"]] += float(o["arr"])
            crm_opps[c["id"]].append(o["opportunity_id"])
    for c in clusters:
        if c["needs_review"] or not c["contract_folder"] or c["contract_folder"] not in reads:
            continue
        rd = reads[c["contract_folder"]]
        k_arr = money(sum(ln["quantity"]["value"] * _list_price(ln) * 12 for ln in rd["lines"] if _active(ln, dec)))
        diff = money(crm_arr[c["id"]] - k_arr)
        if abs(diff) <= max(500, 0.01 * k_arr):
            continue
        fees = [x["amount"] for x in rd["one_time_fees"] if abs(x["amount"]["value"] - diff) < 1]
        if k_arr == 0 and diff > 0:
            kind, det = "crm_counts_churned_customer", f"CRM shows ${crm_arr[c['id']]:,.2f} ARR at Dec 31, 2025; the contract ended without a signed renewal and it does not renew automatically"
            q = _quotes({"quote": rd.get("auto_renew_quote"), "file": next((f for f in rd["files"] if "Master" in f), ""), "page": 1}) if rd.get("auto_renew_quote") else []
        elif diff > 0:
            kind = "crm_arr_above_contract"
            det = f"CRM ARR ${crm_arr[c['id']]:,.2f} vs ${k_arr:,.2f} supported by contracts" + ("; the gap equals the one-time setup fee" if fees else "")
            q = _quotes(*fees) or _quotes(*[ln["unit_price"] for ln in rd["lines"] if _active(ln, dec)])
        else:
            kind, det, q = "crm_arr_below_contract", f"CRM ARR ${crm_arr[c['id']]:,.2f} vs ${k_arr:,.2f} supported by contracts", _quotes(*[ln["unit_price"] for ln in rd["lines"] if _active(ln, dec)])
        findings.append({"customer": cname(c), "cluster": c["id"], "folder": c["contract_folder"], "type": kind, "months": ["2025-12"],
                         "dollar": abs(diff), "detail": det, "quotes": q, "records": crm_opps[c["id"]], "monthly": []})

    # cash
    totals, inv_cust, inv_date, inv_terms = defaultdict(float), {}, {}, {}
    for r in inv:
        totals[r["invoice_number"]] += float(r["amount"])
        inv_cust[r["invoice_number"]] = r["customer_id"]
        inv_date[r["invoice_number"]] = d(r["invoice_date"])
        inv_terms[r["invoice_number"]] = int(r["terms"].split()[-1])
    applied, dep_applied = defaultdict(float), defaultdict(float)
    app_by_inv = defaultdict(list)
    for a in apps:
        applied[a["invoice_number"]] += float(a["amount_applied"])
        dep_applied[a["deposit_id"]] += float(a["amount_applied"])
        app_by_inv[a["invoice_number"]].append(a["deposit_id"])
    explained = set()
    for dp in deps:
        left = money(float(dp["amount"]) - dep_applied[dp["deposit_id"]])
        if left <= 0.01:
            continue
        nums = ["INV-" + n for n in re.findall(r"\b(\d{5})\b", dp["memo"])]
        # resolve the customer from the invoice numbers in the memo first; the payer name is a fallback
        by_inv = {id(by_bill[inv_cust[n]]): by_bill[inv_cust[n]] for n in nums if n in inv_cust and inv_cust[n] in by_bill}
        c = next(iter(by_inv.values())) if len(by_inv) == 1 else by_payer.get(dp["payer"])
        open_bal = {n: money(totals[n] - applied[n]) for n in nums if n in totals}
        if c and not c["needs_review"] and open_bal and abs(sum(open_bal.values()) - left) < 0.01 and all(by_bill.get(inv_cust[n]) is c for n in open_bal):
            findings.append({"customer": cname(c), "cluster": c["id"], "folder": c["contract_folder"], "type": "deposit_never_applied",
                             "months": sorted({inv_date[n].isoformat()[:7] for n in open_bal}), "dollar": left,
                             "detail": f"{dp['deposit_id']} for ${left:,.2f} on {dp['date']} from \"{dp['payer']}\" (memo \"{dp['memo']}\") was never applied; {', '.join(open_bal)} still show open",
                             "quotes": [], "records": [dp["deposit_id"], *open_bal], "monthly": []})
            explained |= set(open_bal)
        else:
            questions.append({"type": "unidentified_deposit", "customer": cname(c) if c else dp["payer"], "dollar_at_risk": left,
                              "question": f"Deposit {dp['deposit_id']} on {dp['date']} for ${left:,.2f} from \"{dp['payer']}\" is unapplied and does not match open invoices. Who is it from and what does it pay?"})
    for n, tot in totals.items():
        open_amt = money(tot - applied[n])
        if open_amt <= 0.01 or n in explained:
            continue
        due = inv_date[n].toordinal() + inv_terms[n]
        if due > SNAPSHOT.toordinal():
            continue
        c = by_bill.get(inv_cust[n])
        if not c or c["needs_review"]:
            continue
        kind = "short_payment" if applied[n] > 0 else "invoice_unpaid"
        findings.append({"customer": cname(c), "cluster": c["id"], "folder": c["contract_folder"], "type": kind,
                         "months": [inv_date[n].isoformat()[:7]], "dollar": open_amt,
                         "detail": f"{n} for ${tot:,.2f}; ${applied[n]:,.2f} applied from {', '.join(app_by_inv[n]) or 'no deposit'}; ${open_amt:,.2f} still open",
                         "quotes": [], "records": [n, *app_by_inv[n]], "monthly": []})

    # merge same customer + type (e.g. several short-paid invoices)
    merged: dict[tuple, dict] = {}
    for f in findings:
        k = (f["cluster"], f["type"])
        if k in merged:
            m = merged[k]
            m["dollar"] = money(m["dollar"] + f["dollar"])
            m["months"] = sorted(set(m["months"]) | set(f["months"]))
            m["records"] = list(dict.fromkeys(m["records"] + f["records"]))
            m["detail"] += f"; {f['detail']}"
        else:
            merged[k] = f
    findings = sorted(merged.values(), key=lambda f: -f["dollar"])
    for i, f in enumerate(findings, start=1):
        f["id"] = f"F{i:02d}"
        f["label"] = LABEL[f["type"]]
        f["bucket"] = BUCKET[f["type"]]
        f["status"] = "Draft"
    for i, q in enumerate(questions, start=1):
        q["id"] = f"Q{i:02d}"
    for rd in reads.values():
        for fn, ok in rd["signed"].items():
            if not ok:
                review.append({"type": "unsigned_document", "customer": folder_name(rd["folder"]), "file": f"{rd['folder']}/{fn}",
                               "reason": "No signatures on the document. Its terms are kept out of the contracted amounts."})
        for msg in rd["dropped"]:
            if "moved to unsigned" not in msg:
                review.append({"type": "unverified_term", "customer": folder_name(rd["folder"]), "reason": msg})
    for p in shared_payers or []:
        review.append({"type": "shared_bank_payer", "customer": p,
                       "reason": f"The bank payer text \"{p}\" could belong to more than one customer. Its deposits are matched by the invoice numbers in their memos, not by name."})
    for i, r in enumerate(review, start=1):
        r["id"] = f"R{i:02d}"
    totals_by = {b: money(sum(f["dollar"] for f in findings if f["bucket"] == b)) for b in ("revenue", "cash", "arr")}
    return {"findings": findings, "questions": questions, "review": review, "totals": totals_by}
