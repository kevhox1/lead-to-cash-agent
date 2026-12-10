"""Step 7: Claude writes the CFO summary from the findings only. Code rejects it if it cites a
finding that does not exist or uses a dollar figure that is not in the findings."""
from __future__ import annotations

import json
import re

from .common import BETAS, MODEL, client

SYSTEM = """You write for the CFO and the PE operating partner of a software company, from the findings of a lead-to-cash review.
Write under 170 words, plain English, no headings, no bullets, no em dashes.
- Sentence 1: the three totals (revenue underbilled in 2025, cash not applied or short paid, CRM ARR above what contracts support) and how many customers are involved.
- Then the 3 largest revenue issues and the largest ARR issue, one sentence each, with the next step.
- Close with the number of open questions for the client and items awaiting review.
- Cite finding IDs in square brackets after each claim, like [F01].
- Use only numbers that appear in the input. Do not round differently or add numbers.
- This is a draft for the finance team. Do not suggest contacting customers before review."""


def summarize(result: dict) -> tuple[str, list[str]]:
    slim = {"totals": result["totals"], "customers_with_findings": len({f["cluster"] for f in result["findings"]}),
            "open_questions": len(result["questions"]), "review_items": len(result["review"]),
            "findings": [{k: f[k] for k in ("id", "customer", "label", "bucket", "dollar", "detail")} for f in result["findings"]]}
    resp = client().beta.messages.create(model=MODEL, max_tokens=4000, betas=BETAS, fallbacks="default",
                                         output_config={"effort": "medium"}, system=SYSTEM,
                                         messages=[{"role": "user", "content": json.dumps(slim, indent=1)}])
    if resp.stop_reason == "refusal":
        return "", ["summary refused"]
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    return text, check(text, result)


def check(text: str, result: dict) -> list[str]:
    problems = []
    ids = {f["id"] for f in result["findings"]}
    problems += [f"cites unknown finding {x}" for x in set(re.findall(r"\[(F\d+)\]", text)) if x not in ids]
    allowed = {round(f["dollar"], 2) for f in result["findings"]} | {round(v, 2) for v in result["totals"].values()}
    for f in result["findings"]:
        allowed |= {round(float(x.replace(",", "")), 2) for x in re.findall(r"\$([\d,]+\.\d{2})", f["detail"])}
    for m in re.findall(r"\$([\d,]+(?:\.\d{1,2})?)", text):
        v = float(m.replace(",", ""))
        if not any(abs(v - a) < 0.005 or ("." not in m and abs(v - round(a)) < 0.5) for a in allowed):
            problems.append(f"dollar figure ${m} not in findings")
    if "—" in text:
        problems.append("contains an em dash")
    if not re.search(r"\[F\d+\]", text):
        problems.append("no citations")
    return problems
