# Lead-to-Cash Accelerator

**Live demo:** https://kevhox1.github.io/lead-to-cash-agent/

An AI agent for the first weeks of a revenue engagement. It takes a PE-backed software company's messy data room, matches every customer across contracts, CRM, billing and bank records, works out which document governs each price, and returns ranked, dollar-sized findings. Every finding is traced to a contract clause (with page) or to invoice and payment records. When it is unsure, it says so: low-confidence matches go to a review queue and open issues go to a list of client questions.

**All data is fictional.** Corvane Software and its customers are made up.

## What it reads
- 66 contract PDFs: master agreements, order forms, amendments, add-ons, renewals, and one unsigned draft
- A CRM opportunity export with rep-entered ARR
- A billing invoice register, customer list (with parent entities) and item master
- A bank deposit file with truncated payer names and free-text memos, plus the AR cash application file

Names do not line up across systems, a parent company pays for a subsidiary, two different companies have nearly the same name, and lump-sum deposits cover several invoices.

## How it works
1. **Read (Claude).** One call per customer folder returns the governing schedule: each product, quantity and price by period, ramp steps, renewals, discounts and one-time fees, with an exact quote and page for every value.
2. **Verify (code).** Each quote must appear on its stated page word for word and contain its number. Signed vs unsigned is decided by code from the signature blocks. Unverified terms are dropped and logged.
3. **Match (Claude, then code checks).** One call clusters all names from the 4 systems with confidence and reasons. Code checks every name is placed exactly once. Anything below 0.85 is held for review and kept out of the totals.
4. **Reconcile (code, no model).** Contracted vs billed by customer, product and month; CRM ARR vs contracted ARR at year end; invoices vs cash, with deposits matched by the invoice numbers in their memos.
5. **Summarize (Claude).** A CFO summary from the findings only. Code rejects it if it cites a missing finding or a dollar figure not in the findings.

## Test results
Each set has 16 planted issues across 3 kinds of money (revenue underbilled, cash not applied or short paid, CRM ARR above contract), 7 decoys that look wrong but are allowed, and 2 client questions. The answer keys are written by the generator and never shown to the model.

| Set | Planted issues caught, exact dollars | Decoys flagged | Wrong customer merges | Client questions found |
|---|---|---|---|---|
| Dev (built against) | 16 of 16 | 0 of 7 | 0 | 2 of 2 |
| Blind 1 (run once) | 16 of 16 | 0 of 7 | **1** | 2 of 2 |
| Blind 2 (run once, after fix) | **14 of 16** | 0 of 7 | 0 | 2 of 2 |

- **Blind 1:** the bank feed truncated two different companies to the same payer text. The matcher placed it with one of them at 0.6 confidence and held it for review, so no dollars were affected, but it counts as a wrong merge. Fix: deposits are now matched by the invoice numbers in their memos, and shared payer texts are listed for review. Result kept in `runs/blind/first_blind_run_result.json`.
- **Blind 2:** the 2 misses were customers the matcher held for review because the contract said "Inc." and billing said "LLC." Their dollars stay out of the totals until a person confirms the match. 6 of 31 customers were sent to review.

Each run takes about 2 minutes and about $1.35 of API usage.

## Run it
```bash
python3 -m venv .venv && .venv/bin/pip install anthropic pydantic pypdf
./set_key.sh                                   # asks for your Anthropic API key, saves it to .env
python3 synth/generate.py --set dev            # rebuild the fictional data room and answer key (needs Google Chrome)
.venv/bin/python -m agent.run --set dev        # read, verify, match, reconcile, summarize, score
```

`SPEC.md` has the decisions behind the build. `v1/` is the first, clean-data version.

Built by Kevin Hoxha. Spec, decisions and testing by Kevin; code written with AI coding tools.
