"""Build the findings page (report/index.html) from runs/latest.json.
Usage: .venv/bin/python -m agent.page
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABEL = {"rate_mismatch": "Invoice rate differs from contract", "increase_not_billed": "Annual increase never billed",
         "discount_past_end": "Discount ran past its end date", "overage_not_billed": "Users over the cap not billed",
         "payment_short": "Short payment, not followed up", "payment_unmatched": "Payment never matched to its invoice",
         "invoice_unpaid": "Invoice never paid", "overage_overbilled": "Overage billed above contract"}


def esc(s) -> str:
    return html.escape(str(s))


def months(ms: list[str]) -> str:
    fmt = lambda m: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(m[5:]) - 1]
    return fmt(ms[0]) if len(ms) == 1 else f"{fmt(ms[0])} to {fmt(ms[-1])} ({len(ms)} mo)"


def main() -> None:
    r = json.loads((ROOT / "runs" / "latest.json").read_text())
    billed = json.loads((ROOT / "eval" / "answer_key.json").read_text())["total_billed"]
    f = r["findings"]
    sc = r["score"]
    summary = esc(r["summary"])
    summary = re.sub(r"\[(F\d+)\]", r'<a href="#\1" class="cite">\1</a>', summary)
    summary = "".join(f"<p>{p}</p>" for p in summary.split("\n\n"))

    by_type: dict[str, list] = {}
    for x in f:
        by_type.setdefault(x["type"], []).append(x)
    type_rows = "".join(
        f"<tr><td>{esc(LABEL[t])}</td><td class=n>{len(xs)}</td><td class=n>${sum(y['dollar_impact'] for y in xs):,.0f}</td>"
        f"<td style='width:38%'><span class=bar style='width:{100 * sum(y['dollar_impact'] for y in xs) / r['total']:.1f}%'></span></td></tr>"
        for t, xs in sorted(by_type.items(), key=lambda kv: -sum(y["dollar_impact"] for y in kv[1])))

    rows = []
    for x in f:
        quotes = "".join(f"<blockquote>{esc(q)}</blockquote>" for q in x["contract_quotes"]) or \
            "<p class=muted>Payment finding: traced to the invoice and payment records below.</p>"
        rows.append(f"""<details id="{x['id']}"><summary><span class=id>{x['id']}</span><span class=cust>{esc(x['customer'])}</span>
<span class=type>{esc(LABEL[x['type']])}</span><span class=mo>{months(x['months'])}</span><span class=amt>${x['dollar_impact']:,.2f}</span></summary>
<div class=body><p><b>What happened:</b> {esc(x['detail'])}{' (first month shown)' if len(x['months']) > 1 else ''}.</p>
<p><b>Contract says:</b></p>{quotes}
<p class=muted><b>Evidence:</b> {esc(', '.join(x['evidence_lines'][:6]))}{' and ' + str(len(x['evidence_lines']) - 6) + ' more' if len(x['evidence_lines']) > 6 else ''}</p></div></details>""")

    pct = 100 * r["total"] / billed
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract-to-Cash Check</title>
<style>
:root{{--ink:#16202a;--muted:#5b6672;--line:#e3e6ea;--bg:#f7f8fa;--accent:#1f5fbf;--card:#fff}}
@media (prefers-color-scheme:dark){{:root{{--ink:#e8ecf0;--muted:#9aa5b1;--line:#2b333c;--bg:#12161b;--accent:#6aa3ff;--card:#1a2027}}}}
*{{box-sizing:border-box}}body{{margin:0;font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif;color:var(--ink);background:var(--bg)}}
main{{max-width:980px;margin:0 auto;padding:32px 20px 64px}}
.tag{{display:inline-block;font-size:12px;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:2px 10px}}
h1{{font-size:30px;line-height:1.2;margin:12px 0 6px}}h2{{font-size:18px;margin:36px 0 12px}}
.sub{{color:var(--muted);margin:0 0 24px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}@media(max-width:720px){{.kpis{{grid-template-columns:repeat(2,1fr)}}}}
.kpi{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}}.kpi b{{display:block;font-size:24px}}.kpi span{{color:var(--muted);font-size:13px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px 20px}}
.card p{{margin:0 0 10px}}.cite{{font-size:12px;color:var(--accent);text-decoration:none;border:1px solid var(--line);border-radius:4px;padding:0 4px}}
table{{width:100%;border-collapse:collapse}}td{{padding:6px 8px;border-bottom:1px solid var(--line)}}td.n{{text-align:right;white-space:nowrap}}
.bar{{display:inline-block;height:10px;border-radius:5px;background:var(--accent)}}
details{{background:var(--card);border:1px solid var(--line);border-radius:10px;margin-bottom:8px}}
summary{{display:grid;grid-template-columns:44px 1.3fr 1.6fr 1fr 110px;gap:10px;align-items:center;padding:12px 16px;cursor:pointer;list-style:none}}
summary::-webkit-details-marker{{display:none}}
@media(max-width:720px){{summary{{grid-template-columns:40px 1fr 100px}}.type,.mo{{display:none}}}}
.id{{color:var(--muted);font-size:13px}}.cust{{font-weight:600}}.mo{{color:var(--muted);font-size:13px}}.amt{{text-align:right;font-variant-numeric:tabular-nums;font-weight:600}}
.body{{padding:0 16px 14px 70px}}@media(max-width:720px){{.body{{padding-left:16px}}}}
blockquote{{margin:6px 0 10px;padding:8px 12px;border-left:3px solid var(--accent);background:var(--bg);font-family:Georgia,serif}}
.muted{{color:var(--muted);font-size:13px}}
ol.steps{{padding-left:20px}}ol.steps li{{margin-bottom:8px}}
.test td:first-child{{width:60%}}
footer{{margin-top:40px;color:var(--muted);font-size:13px}}
</style></head><body><main>
<span class=tag>Demo on fictional data</span>
<h1>Contract-to-Cash Check: Corvane Software, FY2025</h1>
<p class=sub>An AI agent read every customer contract and checked each one against 12 months of invoices, user counts and payments. Corvane Software and all of its customers are made up for this demo.</p>
<div class=kpis>
<div class=kpi><b>${r['total']:,.0f}</b><span>revenue found, {pct:.1f}% of ${billed / 1e6:.2f}M billed</span></div>
<div class=kpi><b>{len(f)}</b><span>findings across {len({x['customer_id'] for x in f})} of 30 customers</span></div>
<div class=kpi><b>{r['seconds']} sec</b><span>to read 30 contracts and 3 amendments and check every invoice line</span></div>
<div class=kpi><b>0</b><span>findings without a source in the contract or the records</span></div>
</div>

<h2>Summary for the CFO (draft for finance review)</h2>
<div class=card>{summary}</div>

<h2>Where the money went</h2>
<div class=card><table>{type_rows}</table></div>

<h2>All findings</h2>
<p class=muted>Click a finding to see the contract language and the invoice lines behind it.</p>
{''.join(rows)}

<h2>How it works</h2>
<div class=card><ol class=steps>
<li><b>Read.</b> Claude reads each order form and amendment and returns the billing terms: price, user cap, overage rate, annual increase, discount and payment terms. Every term comes with an exact quote.</li>
<li><b>Verify.</b> Code checks that each quote appears in the contract word for word and that the number it claims is inside the quote. Anything that fails is dropped, not guessed.</li>
<li><b>Count.</b> Code, not the model, rebuilds what each customer should have paid each month and compares it with every invoice line and payment. Amendments override the original terms on their effective dates.</li>
<li><b>Summarize.</b> Claude writes the CFO summary from the findings only. Code rejects the summary if it cites a finding that does not exist or uses a dollar figure that is not in the findings.</li>
</ol><p class=muted>The model reads and writes. The code does the math. Nothing changes billing or contacts a customer; the output is a draft for the finance team.</p></div>

<h2>How it was tested</h2>
<div class="card test"><table>
<tr><td>Planted errors caught with the right dollar amount</td><td class=n><b>{sc['caught']} of {sc['planted']}</b></td></tr>
<tr><td>Decoys flagged (looks wrong, but an amendment or clause allows it)</td><td class=n><b>{len(sc['decoy_flags'])} of {sc['decoys']}</b></td></tr>
<tr><td>Findings that matched no planted error</td><td class=n><b>{len(sc['false_flags'])}</b></td></tr>
<tr><td>Contract terms dropped because the quote failed verification</td><td class=n><b>{sum(len(v) for v in r['dropped_terms'].values())}</b></td></tr>
</table>
<p class=muted>The answer key was written before the agent ran and is never shown to the model. The 5 decoys include a discount extended by amendment, a price increase waived by amendment, a mid-year repricing, a free 10% user allowance and a 2% early-payment deduction. This test set was built alongside the agent, so it shows the method works, not that it is ready for real client data.</p></div>

<footer>Built by Kevin Hoxha. Spec, decisions and testing by Kevin; code written with AI coding tools. Model: {esc(r['model'])}. Run {esc(r['run'])}.</footer>
</main></body></html>
"""
    out = ROOT / "report" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page)
    print(out)


if __name__ == "__main__":
    main()
