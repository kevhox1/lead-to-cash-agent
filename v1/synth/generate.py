"""Generate the fictional Corvane Software dataset and the answer key.

Everything here is made up. Corvane Software and all customers are fictional.
Run: python3 synth/generate.py   (deterministic, seed below)

Outputs
  data/contracts/<id>_order_form.txt, <id>_amendment_1.txt
  data/customers.csv, invoices.csv, usage.csv, payments.csv
  eval/answer_key.json, eval/answer_key.md   (never read by the agent)
"""
from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

SEED = 20261209
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EVAL = ROOT / "eval"
YEAR = 2025
MONTHS = [f"{YEAR}-{m:02d}" for m in range(1, 13)]
rng = random.Random(SEED)


def money(x: float) -> float:
    return round(x + 1e-9, 2)


def month_index(ym: str) -> int:
    return int(ym[5:7])


def long_date(d: date) -> str:
    return d.strftime("%B %-d, %Y")


def month_end(ym: str) -> date:
    y, m = int(ym[:4]), int(ym[5:7])
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return nxt - timedelta(days=1)


# --------------------------------------------------------------------------
# Scenario table. One row per customer. "plant" is a planted error, "decoy"
# is something that looks like an error but the contract allows it.
# --------------------------------------------------------------------------
NAMES = [
    "Ashgrove Senior Living", "Pellham Freight Co.", "Northvale Dental Partners", "Brightmere Hotels",
    "Calder Ridge Security", "Tamsworth Retail Group", "Kesterline Logistics", "Orchard Bay Clinics",
    "Fenwick Facility Services", "Larkspur Home Health", "Redstone Parking Systems", "Marlow Event Staffing",
    "Quillfield Grocers", "Harbin & Coyle Manufacturing", "Silverbirch Schools Network", "Dunmore Urgent Care",
    "Ellery Fitness Clubs", "Granthorpe Warehousing", "Westbrook Physical Therapy", "Copperline Restaurants",
    "Ivywood Assisted Living", "Banfield Cleaning Co.", "Stonecrest Veterinary Group", "Halloway Transit Services",
    "Penrose Pharmacy Group", "Mirefield Staffing", "Tidewell Marinas", "Juniper Lane Childcare",
    "Rookwood Distribution", "Ainsley Property Management",
]

# (scenario, start, term_months, seats, price, uplift_pct, discount_pct, discount_end, overage_rate, net_days)
# scenario codes:
#   clean            nothing wrong
#   clean_over       usage over cap, overage billed correctly
#   clean_uplift     uplift applied correctly
#   clean_disc       discount ended and billing stopped it correctly
#   clean_new        new customer starting mid-year
#   T1_rate          invoice unit price differs from contract
#   T2_uplift        annual increase never billed
#   T3_discount      discount kept running after end date
#   T4_overage       overage not billed
#   T5_short         payment short, never followed up
#   T5_unmatched     payment received, never matched to its invoice
#   D_disc_ext       DECOY: amendment extends discount
#   D_uplift_waive   DECOY: amendment waives the increase
#   D_reprice        DECOY: amendment changes price and seats mid-year
#   D_burst          DECOY: usage within a free 10% allowance
#   D_earlypay       DECOY: 2% early-payment deduction taken
SCEN = [
    ("T1_rate",        date(2024, 3, 1), 36, 250, 18.50, 0,   0,  None,             20.50, 30),
    ("T2_uplift",      date(2024, 5, 1), 36, 400, 21.00, 5,   0,  None,             23.00, 30),
    ("clean",          date(2023, 9, 1), 36, 120, 26.00, 0,   0,  None,             28.00, 30),
    ("T3_discount",    date(2024, 7, 1), 24, 300, 19.00, 0,   15, date(2025, 3, 31), 21.00, 45),
    ("T4_overage",     date(2024, 2, 1), 36, 180, 22.50, 0,   0,  None,             24.75, 30),
    ("D_disc_ext",     date(2024, 10, 1), 24, 220, 20.00, 0,  10, date(2025, 6, 30), 22.00, 30),
    ("T5_short",       date(2024, 4, 1), 36, 350, 17.00, 0,   0,  None,             19.00, 30),
    ("clean_over",     date(2024, 8, 1), 36, 150, 24.00, 0,   0,  None,             26.40, 30),
    ("T1_rate",        date(2024, 11, 1), 36, 500, 16.00, 0,  0,  None,             17.60, 45),
    ("T2_uplift",      date(2024, 6, 1), 36, 260, 23.00, 4,   0,  None,             25.00, 30),
    ("clean_uplift",   date(2024, 4, 1), 36, 200, 20.00, 5,   0,  None,             22.00, 30),
    ("T4_overage",     date(2024, 9, 1), 24, 90,  29.00, 0,   0,  None,             31.90, 30),
    ("D_uplift_waive", date(2024, 3, 1), 36, 310, 18.00, 5,   0,  None,             19.80, 30),
    ("T3_discount",    date(2024, 12, 1), 36, 600, 15.50, 0,  12, date(2025, 5, 31), 17.00, 45),
    ("clean_disc",     date(2024, 9, 1), 36, 280, 19.50, 0,   10, date(2025, 2, 28), 21.50, 30),
    ("T5_unmatched",   date(2024, 1, 1), 36, 140, 27.00, 0,   0,  None,             29.70, 30),
    ("D_reprice",      date(2024, 2, 1), 36, 450, 18.00, 0,   0,  None,             19.80, 30),
    ("T1_rate",        date(2024, 6, 1), 36, 330, 21.50, 0,   0,  None,             23.65, 30),
    ("clean",          date(2024, 1, 1), 36, 75,  31.00, 0,   0,  None,             34.00, 30),
    ("T2_uplift",      date(2024, 9, 1), 36, 520, 16.50, 6,   0,  None,             18.15, 45),
    ("D_burst",        date(2024, 5, 1), 36, 240, 21.00, 0,   0,  None,             23.10, 30),
    ("T4_overage",     date(2024, 10, 1), 36, 380, 17.50, 0,  0,  None,             19.25, 30),
    ("clean_new",      date(2025, 6, 1), 36, 160, 23.50, 5,   0,  None,             25.85, 30),
    ("T3_discount",    date(2024, 8, 1), 36, 210, 22.00, 0,   20, date(2025, 4, 30), 24.20, 30),
    ("D_earlypay",     date(2024, 7, 1), 36, 270, 20.50, 0,   0,  None,             22.55, 30),
    ("T5_short",       date(2024, 11, 1), 36, 190, 25.00, 0,  0,  None,             27.50, 30),
    ("clean_over",     date(2024, 3, 1), 36, 110, 28.00, 0,   0,  None,             30.80, 30),
    ("clean",          date(2024, 12, 1), 24, 95,  30.00, 0,  0,  None,             33.00, 30),
    ("clean_new",      date(2025, 3, 1), 24, 230, 19.00, 0,   0,  None,             20.90, 45),
    ("clean_uplift",   date(2024, 8, 1), 36, 420, 17.00, 3,   0,  None,             18.70, 30),
]
assert len(SCEN) == len(NAMES) == 30


@dataclass
class Customer:
    cid: str
    name: str
    scenario: str
    start: date
    term: int
    seats: int
    price: float
    uplift: float
    disc: float
    disc_end: date | None
    over_rate: float
    net: int
    burst_pct: float = 0
    early_pay: bool = False
    amendment: str | None = None
    # truth: what the contract says to bill, per month
    true_rate: dict = field(default_factory=dict)
    true_seats: dict = field(default_factory=dict)
    true_over_rate: dict = field(default_factory=dict)
    disc_applies: dict = field(default_factory=dict)


def anniversary_in_year(c: Customer) -> str | None:
    """Month (YYYY-MM) of the first anniversary that falls in YEAR, if any."""
    if c.uplift == 0:
        return None
    a = date(YEAR, c.start.month, 1)
    if a <= c.start:
        return None
    return a.strftime("%Y-%m")


def active_months(c: Customer) -> list[str]:
    return [m for m in MONTHS if date(int(m[:4]), int(m[5:]), 1) >= date(c.start.year, c.start.month, 1)]


def build_truth(c: Customer) -> None:
    ann = anniversary_in_year(c)
    for m in active_months(c):
        rate = c.price
        # the 2025 rate: earlier anniversaries (before 2025) would also uplift; all starts are 2023-2025
        years_before = 0
        if c.uplift:
            # count anniversaries strictly before Jan 2025
            for y in range(c.start.year + 1, YEAR):
                years_before += 1
            rate = c.price * (1 + c.uplift / 100) ** years_before
            if ann and m >= ann and c.scenario != "D_uplift_waive":
                rate = rate * (1 + c.uplift / 100)
        seats = c.seats
        over = c.over_rate
        if c.scenario == "D_reprice" and m >= "2025-07":
            rate, seats, over = 16.00, 400, 17.60
        c.true_rate[m] = money(rate)
        c.true_seats[m] = seats
        c.true_over_rate[m] = over
        end = c.disc_end
        if c.scenario == "D_disc_ext":
            end = date(2025, 12, 31)
        c.disc_applies[m] = bool(c.disc and end and month_end(m) <= end)


# --------------------------------------------------------------------------
# Contract text. Several phrasings per clause so extraction is not trivial.
# --------------------------------------------------------------------------
def p(x: float) -> str:
    return f"${x:,.2f}"


def contract_text(c: Customer, of_no: str) -> str:
    v = rng.randrange(3)
    seat = [
        f"The Subscription includes up to {c.seats} Authorized Users.",
        f"Committed quantity: {c.seats} Authorized Users.",
        f"Customer may have up to {c.seats} Authorized Users under this Order Form.",
    ][v]
    price = [
        f"Subscription Fees are {p(c.price)} per Authorized User per month.",
        f"The monthly fee per Authorized User is {p(c.price)}.",
        f"Customer will pay {p(c.price)} per Authorized User per month for the Subscription.",
    ][rng.randrange(3)]
    if c.burst_pct:
        over = (f"Customer may exceed the committed quantity by up to {c.burst_pct:.0f}% in any month at no additional charge. "
                f"Each Authorized User above that level is billed at {p(c.over_rate)} for that month.")
    else:
        over = [
            f"Authorized Users above {c.seats} in any month are billed at {p(c.over_rate)} per user for that month.",
            f"Any month in which active users exceed the committed quantity, each additional user is charged {p(c.over_rate)}.",
            f"Overage: {p(c.over_rate)} per Authorized User per month above the committed quantity.",
        ][rng.randrange(3)]
    if c.uplift:
        upl = [
            f"Subscription Fees increase by {c.uplift:g}% on each anniversary of the Start Date.",
            f"On each anniversary of the Start Date, the per-user fee will be adjusted upward by {c.uplift:g}%.",
            f"The per-user fee is subject to an annual increase of {c.uplift:g}%, effective on each anniversary of the Start Date.",
        ][rng.randrange(3)]
    else:
        upl = ["Pricing is fixed for the Initial Term.", "The per-user fee will not change during the Initial Term."][rng.randrange(2)]
    if c.disc:
        disc = [
            f"Customer receives a {c.disc:g}% discount on Subscription Fees through {long_date(c.disc_end)}.",
            f"A {c.disc:g}% introductory discount applies to Subscription Fees for service periods ending on or before {long_date(c.disc_end)}.",
        ][rng.randrange(2)]
        disc += " The discount does not apply to overage charges."
    else:
        disc = "No discounts apply."
    pay = [f"Payment is due within {c.net} days of the invoice date.", f"Invoices are payable net {c.net} days."][rng.randrange(2)]
    if c.early_pay:
        pay += " Customer may deduct 2% from any invoice paid within 10 days of the invoice date."
    edition = rng.choice(["Professional", "Enterprise", "Multi-Site"])
    return f"""CORVANE SOFTWARE, INC.
ORDER FORM {of_no}
(Fictional document created for a demo. Not a real company or contract.)

Customer: {c.name} ("Customer")
Start Date: {long_date(c.start)}
Initial Term: {c.term} months

1. SUBSCRIPTION
Product: Corvane Scheduler, {edition} Edition.
{seat}
{price}
Customer is billed for the committed quantity each month, whether or not all Authorized Users are active.
{over}

2. PRICING ADJUSTMENTS
{upl}
{disc}

3. BILLING AND PAYMENT
Fees are invoiced monthly in arrears, on the first day of the following month.
{pay}

4. GENERAL
This Order Form is governed by the Corvane Master Subscription Agreement. If this Order Form and the Master Subscription Agreement conflict, this Order Form controls. Any amendment must be in writing and signed by both parties.

Signed for Corvane Software, Inc.: J. Ortega, VP Finance
Signed for Customer: authorized signatory
"""


def amendment_text(c: Customer, of_no: str) -> str:
    head = f"""CORVANE SOFTWARE, INC.
AMENDMENT NO. 1 TO ORDER FORM {of_no}
(Fictional document created for a demo. Not a real company or contract.)

Customer: {c.name}
"""
    if c.scenario == "D_disc_ext":
        body = (f"Amendment Date: June 12, 2025\n\n"
                f"1. The discount in Section 2 of the Order Form is extended. It now applies to service periods ending on or before December 31, 2025.\n"
                f"2. All other terms of the Order Form are unchanged.\n")
    elif c.scenario == "D_uplift_waive":
        body = (f"Amendment Date: February 20, 2025\n\n"
                f"1. The annual increase due on the March 1, 2025 anniversary is waived. The per-user fee remains {p(c.true_rate['2025-01'])} through February 28, 2026.\n"
                f"2. All other terms of the Order Form are unchanged.\n")
    elif c.scenario == "D_reprice":
        body = (f"Amendment Date: June 18, 2025\n\n"
                f"1. Effective July 1, 2025, the committed quantity is 400 Authorized Users.\n"
                f"2. Effective July 1, 2025, the monthly fee per Authorized User is $16.00.\n"
                f"3. Effective July 1, 2025, Authorized Users above 400 in any month are billed at $17.60 per user for that month.\n"
                f"4. All other terms of the Order Form are unchanged.\n")
    else:
        raise ValueError(c.scenario)
    return head + body + "\nSigned by both parties.\n"


# --------------------------------------------------------------------------
# Usage, invoices, payments
# --------------------------------------------------------------------------
def usage_for(c: Customer) -> dict:
    u = {}
    for m in active_months(c):
        cap = c.true_seats[m]
        base = int(cap * rng.uniform(0.78, 0.97))
        if c.scenario in ("clean_over", "T4_overage") and month_index(m) >= 5:
            base = int(cap * rng.uniform(1.06, 1.18))
        if c.scenario == "D_burst" and month_index(m) >= 4:
            base = int(cap * rng.uniform(1.02, 1.09))  # inside the free 10%
        u[m] = base
    return u


def main() -> None:
    customers: list[Customer] = []
    for i, (row, name) in enumerate(zip(SCEN, NAMES), start=1):
        scen, start, term, seats, price, upl, disc, dend, orate, net = row
        c = Customer(f"C{i:03d}", name, scen, start, term, seats, price, upl, disc, dend, orate, net)
        if scen == "D_burst":
            c.burst_pct = 10
        if scen == "D_earlypay":
            c.early_pay = True
        build_truth(c)
        customers.append(c)

    (DATA / "contracts").mkdir(parents=True, exist_ok=True)
    EVAL.mkdir(parents=True, exist_ok=True)
    for f in (DATA / "contracts").glob("*.txt"):
        f.unlink()

    key: list[dict] = []
    decoys: list[dict] = []
    inv_rows, use_rows, pay_rows = [], [], []

    for c in customers:
        of_no = f"OF-{c.start.year}-{rng.randrange(100, 999)}"
        (DATA / "contracts" / f"{c.cid}_order_form.txt").write_text(contract_text(c, of_no))
        if c.scenario in ("D_disc_ext", "D_uplift_waive", "D_reprice"):
            (DATA / "contracts" / f"{c.cid}_amendment_1.txt").write_text(amendment_text(c, of_no))

        usage = usage_for(c)
        for m, n in usage.items():
            use_rows.append({"customer_id": c.cid, "month": m, "peak_active_users": n})

        impact = 0.0
        months_hit = []
        ann = anniversary_in_year(c)
        for m in active_months(c):
            rate = c.true_rate[m]
            seats = c.true_seats[m]
            billed_rate = rate
            # planted billing errors
            if c.scenario == "T1_rate":
                wrong = {"C001": 15.80, "C009": 14.40, "C018": 19.50}[c.cid]
                if c.cid != "C018" or m >= "2025-07":   # C018 goes wrong after a billing change in July
                    billed_rate = wrong
            if c.scenario == "T2_uplift" and ann and m >= ann:
                billed_rate = c.true_rate[MONTHS[0]]      # stayed at the pre-anniversary rate
            disc_true = c.disc_applies[m]
            disc_billed = disc_true
            if c.scenario == "T3_discount" and c.disc:
                disc_billed = True                          # discount never turned off
            sub_true = seats * rate * (1 - (c.disc / 100 if disc_true else 0))
            sub_billed = seats * billed_rate * (1 - (c.disc / 100 if disc_billed else 0))
            over_users = max(0, usage[m] - seats)
            if c.burst_pct:
                over_users = max(0, usage[m] - int(seats * (1 + c.burst_pct / 100)))
            over_true = over_users * c.true_over_rate[m]
            over_billed = over_true
            if c.scenario == "T4_overage":
                skip = {"C005": MONTHS, "C012": MONTHS, "C022": ["2025-08", "2025-09", "2025-10", "2025-11", "2025-12"]}[c.cid]
                if m in skip:
                    over_billed = 0.0
            gap = money(sub_true - money(sub_billed)) + money(over_true - over_billed)
            if abs(gap) > 0.005:
                impact += gap
                months_hit.append(m)

            # invoice
            inv_date = month_end(m) + timedelta(days=1)
            inv_id = f"INV-{c.cid[1:]}-{m[2:4]}{m[5:7]}"
            lines = []
            unit = money(billed_rate * (1 - (c.disc / 100 if disc_billed else 0)))
            desc = "Corvane Scheduler subscription"
            if disc_billed and c.disc:
                desc += f" (list {p(billed_rate)}, {c.disc:g}% discount)"
            lines.append(("subscription", desc, seats, unit, money(seats * unit)))
            if over_billed:
                lines.append(("overage", "Authorized Users above committed quantity", over_users, c.true_over_rate[m], money(over_billed)))
            total = 0.0
            for j, (lt, d, q, up, amt) in enumerate(lines, start=1):
                inv_rows.append({"invoice_id": inv_id, "line_id": f"{inv_id}-{j}", "customer_id": c.cid,
                                 "invoice_date": inv_date.isoformat(), "service_period": m, "line_type": lt,
                                 "description": d, "quantity": q, "unit_price": f"{up:.2f}", "amount": f"{amt:.2f}"})
                total += amt
            total = money(total)

            # payment
            pay_date = inv_date + timedelta(days=c.net - rng.randrange(0, 6))
            amount = total
            ref = inv_id
            if c.scenario == "D_earlypay":
                pay_date = inv_date + timedelta(days=rng.randrange(5, 10))
                amount = money(total * 0.98)
            if c.scenario == "T5_short" and m in {"C007": ["2025-04", "2025-09"], "C026": ["2025-06"]}[c.cid]:
                short = {"C007": 1190.00, "C026": 950.00}[c.cid]
                amount = money(total - short)
                impact += short
                months_hit.append(m)
            if c.scenario == "T5_unmatched" and m == "2025-08":
                ref = ""
                impact += total
                months_hit.append(m)
            if pay_date <= date(2026, 2, 15):
                pay_rows.append({"payment_id": f"PMT-{c.cid[1:]}-{m[2:4]}{m[5:7]}", "customer_id": c.cid,
                                 "payment_date": pay_date.isoformat(), "amount": f"{amount:.2f}", "applied_to_invoice": ref})

        if c.scenario.startswith("T"):
            key.append({"customer_id": c.cid, "customer": c.name, "type": c.scenario,
                        "months": sorted(set(months_hit)), "dollar_impact": money(impact)})
        if c.scenario.startswith("D_"):
            decoys.append({"customer_id": c.cid, "customer": c.name, "type": c.scenario})

    rng.shuffle(pay_rows)
    pay_rows.sort(key=lambda r: r["payment_date"])

    def write(path: Path, rows: list[dict]) -> None:
        with path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)

    write(DATA / "customers.csv", [{"customer_id": c.cid, "customer_name": c.name} for c in customers])
    write(DATA / "invoices.csv", inv_rows)
    write(DATA / "usage.csv", use_rows)
    write(DATA / "payments.csv", pay_rows)

    total_billed = sum(float(r["amount"]) for r in inv_rows)
    out = {"note": "Answer key. Written before the agent runs. Never shown to the model.",
           "data_as_of": "2026-02-15", "service_year": YEAR,
           "total_billed": money(total_billed),
           "planted_errors": key, "decoys": decoys,
           "total_planted_impact": money(sum(k["dollar_impact"] for k in key))}
    (EVAL / "answer_key.json").write_text(json.dumps(out, indent=2))

    label = {"T1_rate": "Invoice rate differs from contract", "T2_uplift": "Annual increase never billed",
             "T3_discount": "Discount ran past end date", "T4_overage": "Overage users not billed",
             "T5_short": "Short payment, not followed up", "T5_unmatched": "Payment never matched to invoice",
             "D_disc_ext": "Discount extended by amendment", "D_uplift_waive": "Increase waived by amendment",
             "D_reprice": "Price and seats changed by amendment", "D_burst": "Usage inside free 10% allowance",
             "D_earlypay": "2% early-payment deduction taken"}
    md = ["# Answer key (fictional data)", "", f"Service year {YEAR}. Total billed in sample: {p(total_billed)}.", "",
          "## Planted errors", "", "| Customer | Type | Months | Dollar impact |", "|---|---|---|---|"]
    for k in key:
        md.append(f"| {k['customer_id']} {k['customer']} | {label[k['type']]} | {k['months'][0]} to {k['months'][-1]} ({len(k['months'])}) | {p(k['dollar_impact'])} |")
    md += ["", f"Total planted impact: {p(out['total_planted_impact'])}", "", "## Decoys (should NOT be flagged)", "",
           "| Customer | Why it looks wrong but isn't |", "|---|---|"]
    for d in decoys:
        md.append(f"| {d['customer_id']} {d['customer']} | {label[d['type']]} |")
    (EVAL / "answer_key.md").write_text("\n".join(md) + "\n")
    print(f"{len(customers)} customers, {len(inv_rows)} invoice lines, {len(pay_rows)} payments, "
          f"{len(key)} planted errors ({p(out['total_planted_impact'])}), {len(decoys)} decoys, billed {p(total_billed)}")


if __name__ == "__main__":
    main()
