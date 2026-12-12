"""Build the web app's data files from saved runs. No model calls, no API key.

Reads runs/<set>/latest.json, the data room CSVs and the answer key, and writes app/data/<set>.json:
the run as it came out, plus what the page needs to draw (records behind each finding, per-customer
timelines, and the 2025 totals the gaps are measured against).

    .venv/bin/python app/build.py
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "data"
SETS = {
    "blind2": "Blind test 2",
    "dev": "Development set",
    "blind": "Blind test 1",
}
PRICE_IN, PRICE_OUT = 4.0, 20.0  # $ per million tokens, claude-opus-5-5


def rows(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def d(s: str) -> date:
    return date.fromisoformat(s)


def months_between(a: date, n: int) -> list[str]:
    out, y, m = [], a.year, a.month
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def build(set_name: str, label: str) -> dict:
    run = json.load(open(ROOT / "runs" / set_name / "latest.json"))
    key = json.load(open(ROOT / "eval" / f"{set_name}_answer_key.json"))
    room = ROOT / "data" / set_name
    crm = rows(room / "crm_opportunities.csv")
    inv = rows(room / "invoice_register.csv")
    dep = rows(room / "bank_deposits.csv")
    app = rows(room / "cash_applications.csv")
    cust = {r["customer_id"]: r for r in rows(room / "billing_customers.csv")}

    applied = defaultdict(list)
    for a in app:
        applied[a["deposit_id"]].append({"invoice": a["invoice_number"], "amount": float(a["amount_applied"]), "date": a["applied_date"]})
    paid = defaultdict(float)
    for a in app:
        paid[a["invoice_number"]] += float(a["amount_applied"])

    # the 2025 bases each gap is measured against
    billed_2025 = 0.0
    for r in inv:
        n = int(r["months"]) or 1
        per = float(r["amount"]) / n
        billed_2025 += per * sum(1 for m in months_between(d(r["service_start"]), n) if m.startswith("2025"))
    crm_arr = sum(float(o["arr"]) for o in crm if o["stage"] == "Closed Won" and d(o["term_start"]) <= date(2025, 12, 31) <= d(o["term_end"]))
    deposits_2025 = sum(float(x["amount"]) for x in dep if x["date"].startswith("2025"))

    # records behind findings
    inv_lines = defaultdict(list)
    for r in inv:
        inv_lines[r["invoice_number"]].append(r)
    dep_by_id = {x["deposit_id"]: x for x in dep}
    opp_by_id = {o["opportunity_id"]: o for o in crm}

    def record(rid: str) -> dict | None:
        if rid in inv_lines:
            ls = inv_lines[rid]
            total = sum(float(x["amount"]) for x in ls)
            return {"kind": "invoice", "id": rid, "date": ls[0]["invoice_date"], "amount": total, "paid": round(paid[rid], 2),
                    "lines": [{"item": x["description"], "qty": float(x["quantity"]), "rate": float(x["rate"]), "months": int(x["months"]),
                               "amount": float(x["amount"]), "from": x["service_start"], "to": x["service_end"]} for x in ls]}
        if rid in dep_by_id:
            x = dep_by_id[rid]
            return {"kind": "deposit", "id": rid, "date": x["date"], "amount": float(x["amount"]), "payer": x["payer"], "memo": x["memo"],
                    "applied": applied.get(rid, [])}
        if rid in opp_by_id:
            o = opp_by_id[rid]
            return {"kind": "opportunity", "id": rid, "date": o["close_date"], "amount": float(o["arr"]), "account": o["account_name"],
                    "type": o["type"], "stage": o["stage"], "from": o["term_start"], "to": o["term_end"]}
        return None

    findings = []
    for f in run["findings"]:
        f = dict(f)
        f["records"] = [r for r in (record(x) for x in f["records"]) if r]
        findings.append(f)

    # per-customer timelines
    reads = run["reads"]
    timelines = {}
    for c in run["clusters"]:
        rd = reads.get(c.get("contract_folder") or "", {})
        docs, terms = {}, []
        for ln in rd.get("lines", []) + rd.get("unsigned_lines", []):
            signed = ln in rd.get("lines", [])
            f = ln.get("governing_file") or ""
            docs.setdefault(f, {"file": f, "date": ln["start"], "signed": rd.get("signed", {}).get(f, signed)})
            docs[f]["date"] = min(docs[f]["date"], ln["start"])
            terms.append({"item": ln["item"], "kind": ln["kind"], "from": ln["start"], "to": ln["end"], "qty": ln["quantity"]["value"],
                          "price": ln["unit_price"]["value"], "increase": (ln.get("increase_pct") or {}).get("value"),
                          "discount": (ln.get("discount_pct") or {}).get("value"), "discount_end": ln.get("discount_end"),
                          "signed": signed, "file": f})
        first = min([t["from"] for t in terms], default=None)
        for f in rd.get("files", []):
            if f not in docs:
                docs[f] = {"file": f, "date": first, "signed": rd.get("signed", {}).get(f, True)}
        ids = set(c.get("billing_customer_ids", []))
        payers = set(c.get("bank_payers", []))
        my_inv = sorted({r["invoice_number"] for r in inv if r["customer_id"] in ids})
        timelines[c["id"]] = {
            "crm": [{"id": o["opportunity_id"], "type": o["type"], "stage": o["stage"], "date": o["close_date"], "from": o["term_start"],
                     "to": o["term_end"], "arr": float(o["arr"])} for o in crm if o["account_name"] in c.get("crm_accounts", [])],
            "docs": sorted(docs.values(), key=lambda x: (x["date"] or "9999", x["file"])),
            "terms": terms,
            "invoices": [{"id": n, "date": inv_lines[n][0]["invoice_date"], "amount": sum(float(x["amount"]) for x in inv_lines[n]),
                          "paid": round(paid[n], 2)} for n in my_inv],
            "deposits": [{"id": x["deposit_id"], "date": x["date"], "amount": float(x["amount"]), "payer": x["payer"], "memo": x["memo"],
                          "applied": round(sum(a["amount"] for a in applied.get(x["deposit_id"], [])), 2)} for x in dep if x["payer"] in payers],
            "billing_names": [cust[i]["customer_name"] for i in ids if i in cust],
        }

    # what the test expected, for the method page
    found = {(f["folder"], f["type"]) for f in run["findings"]}
    review_folders = {c["contract_folder"] for c in run["clusters"] if c.get("needs_review")}
    missed = [{"folder": p["folder"], "type": p["type"], "dollar": p["dollar"], "held_for_review": p["folder"] in review_folders}
              for p in key["planted"] if (p["folder"], p["type"]) not in found]

    t = run["tokens"]
    clusters = [{k: c.get(k) for k in ("id", "contract_folder", "crm_accounts", "billing_customer_ids", "bank_payers", "confidence", "reason", "needs_review")}
                for c in run["clusters"]]
    for c in clusters:
        c["billing_names"] = timelines[c["id"]]["billing_names"]
    return {
        "set": set_name, "label": label, "run": run["run"], "model": run["model"], "prompt_version": run["prompt_version"],
        "seconds": run["seconds"], "tokens": t, "cost": round(t["in"] / 1e6 * PRICE_IN + t["out"] / 1e6 * PRICE_OUT, 2),
        "coverage": run["coverage"], "totals": run["totals"], "summary": run["summary"],
        "bases": {"billed_2025": round(billed_2025, 2), "crm_arr": round(crm_arr, 2), "deposits_2025": round(deposits_2025, 2)},
        "findings": findings, "questions": run["questions"], "review": run["review"], "clusters": clusters,
        "shared_bank_payers": run.get("shared_bank_payers", []), "timelines": timelines,
        "gate": run["gate"], "score": run["score"], "missed": missed,
        "key": {"planted": len(key["planted"]), "decoys": len(key["decoys"]), "questions": len(key["questions"]), "totals": key["totals"]},
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for s, label in SETS.items():
        data = build(s, label)
        (OUT / f"{s}.json").write_text(json.dumps(data, separators=(",", ":")))
        index.append({"set": s, "label": label, "score": data["score"], "gate": data["gate"], "seconds": data["seconds"],
                      "cost": data["cost"], "totals": data["totals"], "missed": data["missed"],
                      "held": sum(1 for c in data["clusters"] if c["needs_review"])})
        print(s, f"{len(json.dumps(data)) / 1024:.0f} KB", data["bases"])
    first = json.load(open(ROOT / "runs" / "blind" / "first_blind_run_result.json"))
    (OUT / "index.json").write_text(json.dumps({"sets": index, "blind1_note": {"gate": first.get("gate"), "score": first.get("score")}},
                                               separators=(",", ":")))


if __name__ == "__main__":
    main()
