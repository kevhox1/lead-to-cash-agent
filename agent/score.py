"""Step 8: score against the answer key. Only this file reads the key."""
from __future__ import annotations

import json

from .common import ROOT


def score(result: dict, set_name: str) -> dict:
    key = json.loads((ROOT / "eval" / f"{set_name}_answer_key.json").read_text())
    F = result["findings"]
    caught, wrong_amt, missed, used = [], [], [], set()
    for k in key["planted"]:
        f = next((f for f in F if f.get("folder") == k["folder"] and f["type"] == k["type"]), None)
        if not f:
            missed.append(f"{k['folder']} {k['type']} ${k['dollar']:,.2f}")
            continue
        used.add(f["id"])
        if abs(f["dollar"] - k["dollar"]) <= max(1.0, 0.01 * k["dollar"]):
            caught.append(f["id"])
        else:
            wrong_amt.append(f"{f['id']} {k['folder']} {k['type']}: found ${f['dollar']:,.2f}, key ${k['dollar']:,.2f}")
    decoy_folders = {x["folder"] for x in key["decoys"]}
    decoy_flags = [f"{f['id']} {f['folder']} {f['type']}" for f in F if f.get("folder") in decoy_folders]
    false_flags = [f"{f['id']} {f.get('folder')} {f['type']} ${f['dollar']:,.2f}" for f in F if f["id"] not in used and f.get("folder") not in decoy_folders]

    # entity matching: every system name of one real customer in one cluster, never two customers in one cluster
    cl = result["clusters"]
    bill_names = {b["customer_id"]: b["customer_name"] for b in result["billing_customers"]}
    def where(kind, v):
        for c in cl:
            if (kind == "folder" and c["contract_folder"] == v) or (kind == "crm" and v in c["crm_accounts"]) or \
               (kind == "bank" and v in c["bank_payers"]) or (kind == "billing" and v in [bill_names[b] for b in c["billing_customer_ids"]]):
                return c["id"]
        return None
    split, owner = [], {}
    for e in key["entities"]:
        ids = {where("crm", e["crm"]), where("billing", e["billing"]), *(where("bank", b) for b in e["bank"])}
        if e["folder"]:
            ids.add(where("folder", e["folder"]))
        ids.discard(None)
        if len(ids) > 1:
            held = all(next(c for c in cl if c["id"] == i)["needs_review"] for i in ids if i != where("folder", e["folder"]))
            if not (e["crm"] in key["review_queue"] and held):
                split.append(f"{e['folder'] or e['billing']}: spread across {sorted(ids)}")
        for i in ids:
            owner.setdefault(i, set()).add(e["folder"] or e["billing"])
    wrong_merge = [f"{i}: {sorted(v)}" for i, v in owner.items() if len(v) > 1]
    q_types = {(q["type"], q.get("folder")) for q in result["questions"]}
    q_found = [q for q in key["questions"] if (q["type"], q.get("folder")) in q_types or
               (q["type"] == "billing_without_contract" and any(x["type"] == "billing_without_contract" for x in result["questions"]))]
    return {"planted": len(key["planted"]), "caught": len(caught), "caught_wrong_amount": wrong_amt, "missed": missed,
            "decoys": len(key["decoys"]), "decoy_flags": decoy_flags, "false_flags": false_flags,
            "entities": len(key["entities"]), "entities_split": split, "wrong_merges": wrong_merge,
            "questions_expected": len(key["questions"]), "questions_found": len(q_found),
            "key_totals": key["totals"]}
