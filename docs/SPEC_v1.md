# SPEC: Contract-to-Cash Checker (v1, light build)

Author: Kevin Hoxha
Status: Draft for Kevin's approval
Build tool: Claude Code
Timebox: 1 working day. Demo link by Fri Dec 11, 2026.

Claude Code: read all of this before writing anything. Stop at every STOP point.

---

## 0. Decisions Kevin owns

Each has a default so the build can start. Kevin confirms or changes them before M1, because he will be asked to defend them.

| # | Decision | Default | Why it matters |
|---|---|---|---|
| D1 | The company | A fictional PE-backed B2B software company, "Corvane Software" (scheduling software for multi-site employers), about $30M ARR. The sample covers 30 customers over 12 months. All data is made up and labeled as such | Matches Chassi's named customers (Trackforce, Employ). Fictional, so nothing implies real client data |
| D2 | Leak types in v1 | 5 types: (1) invoice rate differs from the contract rate, (2) contracted annual price increase never billed, (3) discount kept running past its end date, (4) seats used above the contracted cap and not billed, (5) payment short or never matched to an invoice | These are the common revenue leaks between contract, billing and cash |
| D3 | Release gate | 0 findings without a verified quote from the contract. 0 findings raised on the 5 decoys | A finding a CFO can't trace to a clause kills trust in the whole report |
| D4 | What the agent may never do | Change billing, issue credits, contact customers, or state a finding without its source. The output is a draft for a finance reviewer | Same safety line as the prior auth agent |
| D5 | Demo format | One web page with the findings report and a short "how it works" section, plus the code on GitHub. No Streamlit app | Lightest build that a busy reader will actually open |
| D6 | Test set | 15 planted errors across the 5 types, plus 5 decoys that look like errors but are allowed by an amendment or a clause | An easy test set proves nothing |

---

## 1. Problem

A PE-backed software company sells on contracts with custom prices, discounts, price increases and seat caps. Billing is set up by hand from those contracts, and cash is matched to invoices by hand. Small mismatches pile up: a 5% increase that never gets billed, a first-year discount that keeps running. Finance teams rarely check every contract against every invoice because it takes weeks.

Chassi's pitch is that its team reconciles these systems for a client and returns findings in 3 to 4 weeks (chassi.com). This agent shows how that check can run in minutes, with every finding traced to its source.

## 2. What v1 does, in one paragraph

Given 30 contracts (text), 12 months of invoice lines, a seat-usage export and a payments file, the agent reads each contract and pulls the billing terms, each with an exact quote. Code confirms every quote appears in the contract word for word. Code then checks every invoice and payment against those terms, and sizes each gap in dollars. A final step writes a one-page findings summary for a CFO, ranked by dollars, where every line points to a finding with its clause, invoice line and amount.

## 3. Pipeline

1. **Extract (Claude):** per contract, return JSON: list price, discount and end date, annual increase and start date, seat cap and overage rate, billing frequency, payment terms. Each term carries a verbatim quote. Amendments override the base contract.
2. **Verify quotes (code):** any term whose quote is not found word for word in the source is dropped and logged. This is the release gate in D3.
3. **Reconcile (code, no model):** compare terms against invoices, usage and payments. Each gap becomes a finding: type, customer, months, expected vs billed, dollar impact, quote, invoice line IDs.
4. **Summarize (Claude):** one page, ranked by dollars. The model sees only the findings, and every sentence cites finding IDs. Code checks that every cited ID exists.
5. **Score (code):** compare findings against the planted-error key: caught, missed, false flags, decoy flags.

## 4. Release gate and honest reporting

- Gate: 0 uncited findings and 0 decoy flags. If the gate fails, the build is not shown.
- The page reports what the run actually caught (for example "13 of 15 planted errors"), not a target.
- The answer key is written before the agent runs and is never shown to the model.

## 5. Milestones

- **M1:** data generator, answer key, decoys. STOP: Kevin skims 3 sample contracts and the key.
- **M2:** extract, verify, reconcile. Score against the key.
- **M3:** summary, findings page, README. STOP: Kevin reviews the page before anything is public.

## 6. Out of scope for v1

Real ERP or CRM connections, multi-currency, revenue recognition (ASC 606), usage-based pricing tiers, a chat interface.
