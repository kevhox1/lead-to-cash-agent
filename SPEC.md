# SPEC: Lead-to-Cash Engagement Accelerator (v2)

Author: Kevin Hoxha
Status: Approved for build, Dec 9, 2026
Build tool: Claude Code
Timebox: 2 to 3 working sessions. Shareable link by Wed Dec 16, 2026.
v1 (clean-data leakage checker) is archived in `v1/` and `docs/SPEC_v1.md`.

---

## 0. Decisions Kevin owns

| # | Decision | Default | Why it matters |
|---|---|---|---|
| D1 | Who it is for | The engagement manager on a forward-deployed revenue engagement, weeks 1 to 3. Second reader: the CFO and PE operating partner in the working session | The hard, slow part of the job is untangling the client's data, not the math |
| D2 | Inputs | What a client really hands over: contract PDFs (master agreement, order forms, amendments, renewals, one unsigned draft), a CRM opportunity export, a billing invoice register with its customer and item lists, a bank deposit file and the AR cash application file. Names, product labels and entities do not line up across systems | Clean, pre-matched data makes the demo look easy and proves nothing |
| D3 | What the agent decides vs. what a person decides | The agent proposes customer matches, the governing document for each term, and findings. Any match below 0.85 confidence, any unsigned document, and any billing with no contract goes to a review queue or a client question, not into the dollar totals | This is what makes it safe to put in front of a CFO |
| D4 | Release gate | 0 findings without a verified source (contract quote with page, or record IDs). 0 decoys flagged. 0 wrong customer merges | One wrong finding in a working session costs the whole engagement |
| D5 | Honest testing | A dev set to build against, and a blind set from a different seed, with errors moved to different customers. The blind set runs once with no changes and its result is reported as is | 100% on a test set you built alongside the agent proves little |
| D6 | Demo | A public GitHub repo and a Streamlit app that replays saved runs (no API key needed to view). One link to send | A busy reader opens one link, not a repo |

## 1. Problem

Chassi's team connects to a PE-backed company's CRM, billing, ERP and contract systems, reconciles every customer from lead to cash, and brings sized, ranked findings to a working session in weeks 3 to 4 (chassi.com/platform). INFERRED: most of weeks 1 to 3 goes to untangling the data: matching customers across systems, working out which document governs which term, and mapping products and cash.

This build automates that first pass and shows the engagement manager what it is unsure about.

## 2. Pipeline

1. **Read documents (Claude, one call per customer folder).** PDF text by page. Returns document type, legal entity, signed or unsigned, and a governing commercial schedule: each billable line (product, quantity, price, ramp periods, billing frequency, one-time fees, discounts, renewal increases), with a quote and page for every value, and which document governs when they conflict.
2. **Verify (code).** Every quote must appear on its stated page word for word and contain its number. Failures are dropped and logged.
3. **Match customers (Claude, one call, then code checks).** All names from contracts, CRM, billing and bank into clusters with confidence and reasons. Code checks every name is placed exactly once. Low-confidence matches go to the review queue.
4. **Reconcile (code, no model).** By customer, product and service month: contracted vs billed. CRM ARR vs contracted ARR at Dec 31. Cash: invoices vs applied payments, and unapplied deposits matched to open invoices by payer and amount.
5. **Classify and size.** Ramp step not billed, renewal increase not billed, add-on never invoiced, setup fee never invoiced, discount past end date, billed price or quantity below contract, contract never billed, short payment, deposit never applied, CRM ARR above contract.
6. **Client questions and review queue (code).** Unsigned documents that billing follows, billing with no contract, low-confidence matches.
7. **CFO summary (Claude, findings only).** Code rejects it if it cites a missing finding or a dollar figure not in the findings.
8. **Score (code).** Against the answer key: findings, dollar accuracy, decoys, entity matches, questions.

## 3. Out of scope

Live system connectors, multi-currency, revenue recognition rules (ASC 606), usage-based tiers, tax.
