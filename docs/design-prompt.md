Design a web app that a finance team would trust on first glance. I want an expert-level, original design: sleek, clear, and nothing that looks like a dashboard template.

## What the app is
A "Lead-to-Cash Accelerator." An AI agent receives a PE-backed software company's messy data room: contract PDFs (master agreements, order forms, amendments, renewals, one unsigned draft), a CRM export, a billing invoice register and a bank deposit file. It then:
1. Matches each customer across 4 systems whose names don't line up.
2. Works out which document governs each price and term.
3. Reconciles every customer from contract to invoice to cash.
4. Produces ranked, dollar-sized findings, each backed by the exact contract clause (with page number) and the invoice or payment records.

It also says what it is unsure about. Low-confidence matches go to a review queue, and open issues go to a list of questions for the client.

All data is fictional: "Corvane Software, FY2025". Label it clearly as a demo on fictional data. Do not use or imitate any real company's brand. Propose a quiet, original wordmark for "Lead-to-Cash Accelerator".

## Who looks at it, and how
- **A CEO or CFO of a revenue-intelligence firm, opening a link someone sent them.** They have 30 seconds, often on a laptop, sometimes on a phone. They need to see within 5 seconds what it found, how much money is involved, and why they should believe it.
- **The engagement manager who would use it daily.** They need dense, fast, keyboard-friendly tables and evidence one click away.
- **The audience in a live working session with a client CFO and a PE operating partner.** It has to look good projected on a screen.

## Screens to design (desktop 1440 first, plus a phone version of Overview)
1. **Overview.** This is the working-session cover page.
   - 3 headline numbers, each a different kind of money:
     - Revenue underbilled: $100,811
     - Cash received but not applied or short paid: $14,290
     - CRM ARR above what contracts support: $146,472
   - A "money bridge" chart from Contracted, to Billed, to Collected, with the leaks shown as the gaps. This is the signature visual, so make it beautiful and unusual, not a stock waterfall.
   - A short CFO summary paragraph with inline citation chips (F01, F02) that jump to findings.
   - A data-coverage strip: 66 documents read, 31 customers matched across 4 systems, 4 items awaiting review, 2 client questions.
2. **Findings.** A ranked table with ID, customer, issue type, months affected, dollars and status (Draft or Confirmed). Clicking a row opens an evidence panel with:
   - "What happened" in one sentence
   - The contract clause as a highlighted excerpt, with document name and page, styled like a marked-up contract
   - The invoice lines and payments involved, as a mini-ledger
   - Expected vs billed by month, as a small chart
   - A "why the agent believes this" note
3. **Customer view.** One customer's lead-to-cash timeline on a single horizontal time axis:
   - CRM opportunities, then contract documents (MSA, order form, amendment, renewal), then invoices, then payments
   - Mismatches marked where the lanes disagree
4. **Review queue.** Each proposed customer match shows the 4 source names side by side (contract legal name, CRM account, billing customer, bank payer), with a confidence score, the agent's reason, and Accept and Split actions. Unsigned documents also appear here.
5. **Client questions.** A clean list ready to send, each item with the dollars at stake and the evidence behind it.
6. **Method and test results.** A simple diagram: the model reads, code verifies quotes, code does all the math, and the model writes the summary only from findings. Then a results table for a development test set and a blind test set: planted errors caught, decoys flagged, wrong merges. Results are shown as measured, never as targets.

## Visual direction
- **Editorial and audit-grade:** think a well-made annual report or the FT, not a SaaS admin panel. Typography carries the hierarchy, not boxes.
- **Avoid:**
  - grids of rounded KPI cards with icons
  - gradients, glassmorphism and drop shadows everywhere
  - default blue or purple palettes
  - donut charts
  - emoji
  - Inter and other system-default looks
- **Type:** a refined serif for headings and big numbers, and a precise sans for UI and tables, with tabular numerals everywhere money appears. Name the specific typefaces and the type scale.
- **Color:** ink on warm paper, with hairline rules. One signal color for money leaking, one for confirmed or resolved, and a muted tone for "needs review." Full light and dark themes, both projector-safe, with WCAG AA contrast.
- **Tables:** dense but calm, right-aligned figures, clear row hover and selection, and a sticky header.
- **Charts:** minimal axes, direct labels instead of legends, and a consistent mark style across the app.
- **Motion:** subtle and purposeful only, such as the evidence panel sliding in and citation chips jumping and highlighting.
- **Tone of all copy:** plain English, short, specific numbers. No marketing language.

## Deliverables
- Design tokens (color, type, spacing, radius, elevation) as CSS variables.
- The 6 screens in light mode, plus Overview and Findings in dark mode, and the Overview on a phone.
- A component sheet:
  - headline number
  - citation chip
  - evidence quote
  - mini-ledger
  - confidence meter
  - status pill
  - money bridge
  - timeline lanes
  - table row states
- Empty, loading and error states for Findings and Review.
- Build it as clean, semantic HTML and CSS with no heavy framework, so it can be wired to real JSON data and hosted as a static site.
- A one-paragraph rationale for the design choices.
