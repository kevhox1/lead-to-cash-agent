"""Run the whole engagement pass.  Usage: .venv/bin/python -m agent.run --set dev|blind"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

from .common import MODEL, ROOT, read_csv
from .match import match
from .read_docs import PROMPT_VERSION, read_all
from .reconcile import reconcile
from .score import score
from .summarize import summarize


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    args = ap.parse_args()
    data = ROOT / "data" / args.set
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = ROOT / "runs" / args.set / stamp
    t0 = time.time()
    recs = {"invoices": read_csv(data / "invoice_register.csv"), "applications": read_csv(data / "cash_applications.csv"),
            "deposits": read_csv(data / "bank_deposits.csv"), "crm": read_csv(data / "crm_opportunities.csv"),
            "billing_customers": read_csv(data / "billing_customers.csv"), "items": read_csv(data / "billing_items.csv")}
    reads = read_all(data, recs["items"], run_dir)
    t_read = time.time() - t0
    clusters, match_problems, shared = match({k: v["legal_names"] or [k] for k, v in reads.items()},
                                     sorted({o["account_name"] for o in recs["crm"]}), recs["billing_customers"],
                                     sorted({x["payer"] for x in recs["deposits"]}))
    result = reconcile(reads, clusters, recs, shared)
    result["shared_bank_payers"] = shared
    result["summary"], summary_problems = summarize(result)
    secs = round(time.time() - t0)
    result.update({"run": stamp, "set": args.set, "model": MODEL, "prompt_version": PROMPT_VERSION, "seconds": secs,
                   "read_seconds": round(t_read), "clusters": clusters, "match_problems": match_problems,
                   "billing_customers": recs["billing_customers"],
                   "coverage": {"documents": sum(len(r["files"]) for r in reads.values()), "folders": len(reads),
                                "customers": len(clusters), "invoice_lines": len(recs["invoices"]),
                                "deposits": len(recs["deposits"]), "crm_opportunities": len(recs["crm"])},
                   "tokens": {"in": sum(r["usage"]["in"] for r in reads.values()), "out": sum(r["usage"]["out"] for r in reads.values())},
                   "reads": reads})
    uncited = [f["id"] for f in result["findings"] if not f["quotes"] and not f["records"]]
    sc = score(result, args.set)
    result["gate"] = {"uncited_findings": uncited, "decoy_flags": sc["decoy_flags"], "wrong_merges": sc["wrong_merges"],
                      "summary_problems": summary_problems,
                      "passed": not (uncited or sc["decoy_flags"] or sc["wrong_merges"] or summary_problems)}
    result["score"] = sc
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "result.json").write_text(json.dumps(result, indent=2, default=str))
    (ROOT / "runs" / args.set / "latest.json").write_text(json.dumps(result, indent=2, default=str))
    print(f"{args.set} run {stamp}: {secs}s (read {round(t_read)}s), tokens {result['tokens']}")
    print(f"totals {result['totals']}  key {sc['key_totals']}")
    print(f"caught {sc['caught']}/{sc['planted']}  wrong amount {sc['caught_wrong_amount']}")
    print(f"missed {sc['missed']}")
    print(f"decoy flags {sc['decoy_flags']}  false flags {sc['false_flags']}")
    print(f"entities split {sc['entities_split']}  wrong merges {sc['wrong_merges']}  match problems {match_problems}")
    print(f"questions {sc['questions_found']}/{sc['questions_expected']}: {[q['type'] for q in result['questions']]}")
    print(f"review {[r['type'] + ':' + r.get('customer','') for r in result['review']]}")
    print(f"GATE {'PASSED' if result['gate']['passed'] else 'FAILED'} {result['gate']}")


if __name__ == "__main__":
    main()
