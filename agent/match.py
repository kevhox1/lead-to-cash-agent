"""Step 3: match customers across contracts, CRM, billing and bank.
One Claude call proposes clusters with confidence and reasons. Code checks that every
name is placed exactly once, and sends low-confidence matches to the review queue.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from .common import BETAS, MODEL, client

THRESHOLD = 0.85


class Cluster(BaseModel):
    contract_folder: Optional[str] = Field(None, description="Contract folder name, or null if no contract")
    crm_accounts: list[str]
    billing_customer_ids: list[str]
    bank_payers: list[str]
    confidence: float = Field(description="0 to 1 that every name in this cluster is the same customer")
    reason: str = Field(description="One or two sentences citing the evidence")


class Matches(BaseModel):
    clusters: list[Cluster]
    shared_bank_payers: list[str] = Field(default_factory=list, description="Bank payer texts that could belong to more than one customer")


SYSTEM = """You match customer records across four systems for a revenue reconciliation. Names do not line up: legal names, d/b/a names, abbreviations, bank-truncated uppercase text, and parent companies paying for subsidiaries.

Return one cluster per real customer. Rules:
- Each contract folder, CRM account, billing customer ID and bank payer appears in exactly one cluster.
- A bank payer that is a billing customer's parent belongs with that customer.
- Two companies with similar names are different customers unless the evidence links them. When a name could belong to more than one customer, put it with the most likely one and give confidence below 0.85, explaining the doubt.
- A record with no counterpart in another system gets its own cluster. Do not force matches.
- Bank feeds truncate names. If the same bank payer text could belong to more than one customer, do not put it in any cluster; list it in shared_bank_payers. Deposits from it are matched by the invoice numbers in their memos.
- Confidence reflects the weakest link in the cluster."""


def match(folders: dict[str, list[str]], crm: list[str], billing: list[dict], bank: list[str]) -> tuple[list[dict], list[str]]:
    cl = client()
    lines = ["CONTRACT FOLDERS (folder: legal names in the documents)"]
    lines += [f"- {k}: {' | '.join(v)}" for k, v in sorted(folders.items())]
    lines += ["", "CRM ACCOUNTS"] + [f"- {x}" for x in sorted(crm)]
    lines += ["", "BILLING CUSTOMERS (id: name; parent)"] + [f"- {b['customer_id']}: {b['customer_name']}; parent: {b['parent'] or 'none'}" for b in billing]
    lines += ["", "BANK PAYERS"] + [f"- {x}" for x in sorted(bank)]
    resp = cl.beta.messages.parse(
        model=MODEL, max_tokens=16000, betas=BETAS, fallbacks="default",
        output_config={"effort": "high"}, system=SYSTEM,
        messages=[{"role": "user", "content": "\n".join(lines)}], output_format=Matches,
    )
    if resp.parsed_output is None:
        raise RuntimeError(f"match: no usable output ({resp.stop_reason})")
    clusters = [c.model_dump() for c in resp.parsed_output.clusters]
    shared = [p for p in resp.parsed_output.shared_bank_payers if p in bank]

    # code checks: every name exactly once
    problems = []
    universe = {"contract_folder": set(folders), "crm_accounts": set(crm),
                "billing_customer_ids": {b["customer_id"] for b in billing}, "bank_payers": set(bank)}
    for field, names in universe.items():
        seen: dict[str, int] = {}
        for c in clusters:
            vals = [c[field]] if field == "contract_folder" else c[field]
            for v in vals:
                if v is None:
                    continue
                if field == "bank_payers" and v in shared:
                    c[field].remove(v)
                    continue
                if v not in names:
                    problems.append(f"unknown {field} '{v}' removed")
                    if field == "contract_folder":
                        c[field] = None
                    else:
                        c[field].remove(v)
                    continue
                seen[v] = seen.get(v, 0) + 1
        for v in names:
            if field == "bank_payers" and v in shared:
                continue
            n = seen.get(v, 0)
            if n == 0:
                problems.append(f"{field} '{v}' was not placed; added as its own cluster for review")
                blank = {"contract_folder": None, "crm_accounts": [], "billing_customer_ids": [], "bank_payers": [],
                         "confidence": 0.0, "reason": "Not placed by the matcher."}
                if field == "contract_folder":
                    blank["contract_folder"] = v
                else:
                    blank[field] = [v]
                clusters.append(blank)
            elif n > 1:
                problems.append(f"{field} '{v}' placed in {n} clusters; held for review")
                for c in clusters:
                    if v in ([c[field]] if field == "contract_folder" else c[field]):
                        c["confidence"] = min(c["confidence"], 0.5)
    for i, c in enumerate(clusters, start=1):
        c["id"] = f"K{i:02d}"
        c["needs_review"] = c["confidence"] < THRESHOLD
    return clusters, problems, shared
