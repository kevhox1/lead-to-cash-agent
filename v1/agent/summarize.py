"""Step 4: Claude writes a one-page CFO summary from the findings only.
Code then checks that every cited finding ID exists and every dollar figure
in the summary matches a finding or the total. Otherwise the summary is rejected.
"""
from __future__ import annotations

import json
import re

from .extract import MODEL, _client

SYSTEM = """You write for the CFO of a PE-backed software company. You get a list of revenue findings from a contract-to-cash check.
Write a short summary, under 200 words, in plain English:
- One opening sentence with the total dollar amount and the number of customers affected.
- Then the 3 to 5 largest issues, one short paragraph each, largest first. Say what went wrong and what to do next.
- Cite finding IDs in square brackets, like [F01], after every claim.
- Only use numbers that appear in the findings or the stated total. Do not round differently, estimate, or add new numbers.
- Treat everything as a draft for the finance team to review. Do not recommend contacting customers before review.
No headings, no bullet points, no em dashes."""


def summarize(findings: list[dict], total: float) -> tuple[str, list[str]]:
    client = _client()
    slim = [{k: f[k] for k in ("id", "customer", "type", "months", "dollar_impact", "detail")} for f in findings]
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium"},
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Total: ${total:,.2f} across {len({f['customer_id'] for f in findings})} customers.\n\nFindings:\n{json.dumps(slim, indent=1)}"}],
    )
    if resp.stop_reason == "refusal":
        return "", ["summary refused"]
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    return text, check(text, findings, total)


def check(text: str, findings: list[dict], total: float) -> list[str]:
    problems = []
    ids = {f["id"] for f in findings}
    for cited in set(re.findall(r"\[(F\d+)\]", text)):
        if cited not in ids:
            problems.append(f"cites unknown finding {cited}")
    allowed = {round(abs(f["dollar_impact"]), 2) for f in findings} | {round(total, 2)}
    for f in findings:  # prices and amounts quoted in each finding's detail line are also allowed
        allowed |= {round(float(x.replace(",", "")), 2) for x in re.findall(r"\$([\d,]+\.\d{2})", f["detail"])}
    for m in re.findall(r"\$([\d,]+(?:\.\d{2})?)", text):
        v = round(float(m.replace(",", "")), 2)
        if not any(abs(v - a) < 0.005 or abs(v - round(a)) < 0.5 and "." not in m for a in allowed):
            problems.append(f"dollar figure ${m} not in findings")
    if "—" in text:
        problems.append("contains an em dash")
    if not re.search(r"\[F\d+\]", text):
        problems.append("no citations")
    return problems
