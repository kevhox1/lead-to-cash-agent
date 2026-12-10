"""Step 5: compare findings with the answer key. Only this file reads the key."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPE_MAP = {"T1_rate": "rate_mismatch", "T2_uplift": "increase_not_billed", "T3_discount": "discount_past_end",
            "T4_overage": "overage_not_billed", "T5_short": "payment_short", "T5_unmatched": "payment_unmatched"}
DECOY_TYPES = {"D_disc_ext": "discount_past_end", "D_uplift_waive": "increase_not_billed", "D_reprice": "rate_mismatch",
               "D_burst": "overage_not_billed", "D_earlypay": "payment_short"}


def score(findings: list[dict]) -> dict:
    key = json.loads((ROOT / "eval" / "answer_key.json").read_text())
    caught, wrong_amount, missed = [], [], []
    used = set()
    for k in key["planted_errors"]:
        want = TYPE_MAP[k["type"]]
        f = next((f for f in findings if f["customer_id"] == k["customer_id"] and f["type"] == want), None)
        if not f:
            missed.append(k)
            continue
        used.add(f["id"])
        if abs(f["dollar_impact"] - k["dollar_impact"]) <= max(1.0, 0.01 * k["dollar_impact"]):
            caught.append({"key": k, "finding": f["id"]})
        else:
            wrong_amount.append({"key": k, "finding": f["id"], "found": f["dollar_impact"]})
    decoy_ids = {d["customer_id"] for d in key["decoys"]}
    decoy_flags = [f for f in findings if f["customer_id"] in decoy_ids]
    false_flags = [f for f in findings if f["id"] not in used and f["customer_id"] not in decoy_ids]
    return {"planted": len(key["planted_errors"]), "caught": len(caught), "caught_wrong_amount": len(wrong_amount),
            "missed": [m["customer_id"] + " " + m["type"] for m in missed],
            "wrong_amount": wrong_amount,
            "decoys": len(key["decoys"]), "decoy_flags": [f["id"] + " " + f["customer_id"] + " " + f["type"] for f in decoy_flags],
            "false_flags": [f["id"] + " " + f["customer_id"] + " " + f["type"] for f in false_flags],
            "planted_total": key["total_planted_impact"],
            "found_total": round(sum(f["dollar_impact"] for f in findings), 2)}
