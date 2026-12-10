"""Run the full check: extract -> verify -> reconcile -> summarize -> gate -> score.
Usage: .venv/bin/python -m agent.run
"""
from __future__ import annotations

import csv
import json
import time
from datetime import datetime
from pathlib import Path

from .extract import MODEL, PROMPT_VERSION, extract_all
from .reconcile import reconcile
from .score import score
from .summarize import summarize

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = ROOT / "runs" / stamp
    cids = [r["customer_id"] for r in csv.DictReader((ROOT / "data" / "customers.csv").open())]

    t0 = time.time()
    ex = extract_all(cids, run_dir / "extract")
    terms = {cid: rec["verified"] for cid, rec in ex.items()}
    dropped = {cid: rec["dropped"] for cid, rec in ex.items() if rec["dropped"]}
    findings = reconcile(terms)
    total = round(sum(f["dollar_impact"] for f in findings if f["dollar_impact"] > 0), 2)
    summary, summary_problems = summarize(findings, total)
    secs = round(time.time() - t0)

    uncited = [f["id"] for f in findings if not f["contract_quotes"] and not f["type"].startswith("payment")]
    sc = score(findings)
    gate = {"uncited_findings": uncited, "decoy_flags": sc["decoy_flags"], "summary_problems": summary_problems,
            "passed": not uncited and not sc["decoy_flags"] and not summary_problems}
    tokens_in = sum(r["usage"]["input_tokens"] for r in ex.values())
    tokens_out = sum(r["usage"]["output_tokens"] for r in ex.values())
    out = {"run": stamp, "model": MODEL, "prompt_version": PROMPT_VERSION, "seconds": secs,
           "tokens": {"input": tokens_in, "output": tokens_out}, "dropped_terms": dropped,
           "gate": gate, "score": sc, "total": total, "summary": summary, "findings": findings}
    (run_dir / "result.json").write_text(json.dumps(out, indent=2))
    (ROOT / "runs" / "latest.json").write_text(json.dumps(out, indent=2))

    print(f"run {stamp}  {secs}s  model {MODEL}  tokens in {tokens_in:,} out {tokens_out:,}")
    print(f"findings {len(findings)}  total ${total:,.2f}")
    print(f"caught {sc['caught']}/{sc['planted']} (+{sc['caught_wrong_amount']} wrong amount)  missed {sc['missed']}")
    print(f"decoy flags {sc['decoy_flags']}  false flags {sc['false_flags']}")
    print(f"dropped terms {dropped}")
    print(f"GATE {'PASSED' if gate['passed'] else 'FAILED'}  {gate}")


if __name__ == "__main__":
    main()
