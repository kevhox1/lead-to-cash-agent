"""Generate a messy, fictional client data room for Corvane Software (made up) and its answer key.

  python3 synth/generate.py --set dev     # build against this
  python3 synth/generate.py --set blind   # different names, seed and placements; run once, report as is

Outputs data/<set>/
  contracts/<folder>/*.pdf          master agreements, order forms, amendments, renewals (one unsigned draft)
  crm_opportunities.csv             CRM export, rep-entered ARR, CRM account names
  billing_customers.csv             billing system customer list (with parent entities)
  billing_items.csv                 billing item master
  invoice_register.csv              invoice lines with service periods
  bank_deposits.csv                 bank feed, bank-style payer names and memos
  cash_applications.csv             AR cash application (deposit -> invoice)
eval/<set>_answer_key.json          never read by the agent
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import random
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FY_START, FY_END = date(2025, 1, 1), date(2025, 12, 31)
SNAPSHOT = date(2026, 2, 15)

ITEMS = [
    ("CVN-SCH-PRO", "Corvane Scheduler - Professional Edition", "per user per month"),
    ("CVN-SCH-ENT", "Corvane Scheduler - Enterprise Edition", "per user per month"),
    ("CVN-ANL", "Corvane Analytics Add-On", "per user per month"),
    ("CVN-IMPL", "Implementation Services", "one-time"),
]
PRODUCT_NAME = {"CVN-SCH-PRO": "Corvane Scheduler, Professional Edition", "CVN-SCH-ENT": "Corvane Scheduler, Enterprise Edition",
                "CVN-ANL": "Corvane Analytics add-on", "CVN-IMPL": "Implementation Services"}

POOLS = {
    "dev": ["Brightmere Hotels", "Pellham Freight", "Ashgrove Senior Living", "Calder Ridge Security", "Kesterline Logistics",
            "Orchard Bay Clinics", "Fenwick Facility Services", "Larkspur Home Health", "Redstone Parking Systems",
            "Marlow Event Staffing", "Quillfield Grocers", "Harbin & Coyle Manufacturing", "Silverbirch Schools Network",
            "Dunmore Urgent Care", "Ellery Fitness Clubs", "Granthorpe Warehousing", "Westbrook Physical Therapy",
            "Copperline Restaurants", "Ivywood Assisted Living", "Banfield Cleaning", "Stonecrest Veterinary Group",
            "Halloway Transit Services", "Penrose Pharmacy Group", "Mirefield Staffing", "Tidewell Marinas",
            "Juniper Lane Childcare", "Rookwood Distribution", "Ainsley Property Management"],
    "blind": ["Wrenfield Hospitality", "Castellan Security Group", "Moorgate Distribution", "Thistledown Care Homes",
              "Bramwell Transit", "Ferncliff Medical Group", "Oakhurst Facility Partners", "Sablewood Retail",
              "Lindqvist Manufacturing", "Gallowgate Logistics", "Hartwell Event Services", "Corran Fitness",
              "Pinecroft Home Care", "Kilbride Parking", "Easterly Marine Services", "Ravensworth Schools",
              "Tollgate Grocers", "Whitlock Staffing", "Ambrose Dental Care", "Marchetti Restaurant Group",
              "Holloway Cleaning Services", "Dunstan Veterinary Partners", "Briarwood Pharmacy",
              "Kingsmere Warehousing", "Northcote Urgent Care", "Selby Childcare Centers", "Granger Property Services",
              "Ashby Physical Therapy"],
}
# a pair of different companies with nearly the same name, and the ambiguous CRM label
POOLS["blind2"] = ["Ashcombe Senior Living", "Varley Freight Lines", "Coldharbour Clinics", "Pemberton Security",
                    "Lowther Logistics", "Brackenridge Hotels", "Stanmore Facility Group", "Wexford Home Health",
                    "Calloway Parking", "Rosedale Event Staffing", "Millbrook Grocers", "Tanner & Hale Manufacturing",
                    "Elmstead Schools", "Gresham Urgent Care", "Kingfisher Fitness", "Harrowgate Warehousing",
                    "Fairleigh Physical Therapy", "Bellmont Restaurants", "Thornbury Assisted Living", "Ridgeway Cleaning",
                    "Cobalt Veterinary Group", "Westerly Transit", "Alder Pharmacy Group", "Kestrel Staffing",
                    "Seabrook Marinas", "Honeywood Childcare", "Langford Distribution", "Merrow Property Management"]
LOOKALIKE = {"blind2": ("Crestview Orthodontics", "Crestview Orthodontic Partners", "Crestview Ortho"), "dev": ("Northvale Dental Partners", "Northvale Dental Group", "Northvale Dental"),
             "blind": ("Summit Ridge Veterinary Clinic", "Summit Ridge Veterinary Hospital", "Summit Ridge Veterinary")}
NO_CONTRACT = {"dev": "Glenmoor Car Wash Co.", "blind": "Fairhaven Laundry Services", "blind2": "Pinewick Storage Co."}
PEOPLE = ["Dana Whitfield", "Marcus Bell", "Priya Raman", "Tom Okafor", "Elena Ruiz", "Sam Keller", "Grace Lin",
          "Owen Price", "Nadia Haddad", "Chris Moreno", "Julia Brandt", "Ravi Shah"]

PLANTED = ["ramp_step_not_billed", "ramp_step_not_billed", "renewal_increase_not_billed", "addon_never_invoiced",
           "setup_fee_never_invoiced", "discount_past_end", "discount_past_end", "quantity_below_contract",
           "price_below_contract", "price_below_contract", "contract_never_billed", "short_payment",
           "deposit_never_applied", "crm_arr_above_contract", "crm_arr_above_contract", "crm_counts_churned_customer"]
DECOYS = ["discount_extended", "renewal_price_set_by_order_form", "parent_pays", "ramp_billed_correctly",
          "lump_sum_applied", "lookalike_a", "lookalike_b"]
QUESTIONS = ["unsigned_amendment_followed"]
CLEAN = ["clean", "clean", "clean_renewal", "clean_addon", "clean_setup", "clean_discount"]
MONTHLY_OR_QUARTERLY = {"discount_past_end", "quantity_below_contract", "addon_never_invoiced", "discount_extended",
                        "clean_addon", "clean_discount", "unsigned_amendment_followed", "lump_sum_applied",
                        "deposit_never_applied"}


# ---------------------------------------------------------------- date helpers
def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def month_end(d: date) -> date:
    return add_months(d, 1) - timedelta(days=1)


def long(d: date) -> str:
    return d.strftime("%B %-d, %Y")


def money(x: float) -> float:
    return round(x + 1e-9, 2)


def fy_months() -> list[date]:
    return [date(2025, m, 1) for m in range(1, 13)]


# ---------------------------------------------------------------- model
@dataclass
class Line:
    sku: str
    qty: int
    price: float           # per user per month
    start: date
    end: date              # last day
    disc: float = 0
    disc_end: date | None = None
    kind: str = "initial"

    def active(self, m: date) -> bool:
        return self.start <= m <= self.end

    def rate(self, m: date) -> float:
        on = self.disc and self.disc_end and month_end(m) <= self.disc_end
        return money(self.price * (1 - self.disc / 100)) if on else self.price


@dataclass
class Cust:
    folder: str
    base: str
    scen: str
    legal: str = ""
    crm: str = ""
    billing: str = ""
    bank: str = ""
    parent: str = ""
    parent_bank: str = ""
    bill_id: str = ""
    start: date = date(2024, 1, 1)
    term: int = 36
    freq: int = 1
    net: int = 30
    sku: str = "CVN-SCH-PRO"
    qty: int = 100
    price: float = 15.0
    auto_renew: bool = True
    uplift: int = 5
    truth: list[Line] = field(default_factory=list)
    billed: list[Line] = field(default_factory=list)
    fees: list[tuple] = field(default_factory=list)          # (sku, amount, date) truth
    billed_fees: list[tuple] = field(default_factory=list)
    docs: list[dict] = field(default_factory=list)
    crm_opps: list[dict] = field(default_factory=list)
    signer: str = ""

    def period_starts(self) -> list[date]:
        out, d = [], self.start
        while d <= FY_END:
            out.append(d)
            d = add_months(d, self.freq)
        return out


# ---------------------------------------------------------------- names
SUFFIX = ["LLC", "Inc.", "Holdings, LLC", "Group, Inc.", "Corp.", "Co."]


def make_names(c: Cust, rng: random.Random) -> None:
    b = c.base
    style = rng.choice([0, 3]) if c.scen.startswith("lookalike") else rng.randrange(4)
    if style == 0:
        c.legal = f"{b}, {rng.choice(['LLC', 'Inc.'])}"
        c.billing = f"{b} {rng.choice(['LLC', 'Inc'])}"
    elif style == 1:
        head = b.split()[0]
        c.legal = f"{head} {rng.choice(['Operating', 'Enterprises', 'Partners'])} Holdings, LLC d/b/a {b}"
        c.billing = c.legal.split(" d/b/a")[0].replace(",", "")
    elif style == 2:
        c.legal = f"{b} {rng.choice(['Group, Inc.', 'Corp.', 'Co.'])}"
        c.billing = c.legal.upper().replace(",", "").replace(".", "")
    else:
        c.legal = f"{b}, Inc."
        c.billing = b.replace("&", "and") + " Inc"
    c.crm = b if rng.random() < 0.6 else b.replace(" Group", "").replace(" Services", " Svcs").replace("&", "and")
    words = c.billing.upper().replace(",", "").replace(".", "").replace("HOLDINGS", "HLDGS").replace("SERVICES", "SVCS")
    c.bank = words[:24].strip()


# ---------------------------------------------------------------- scenario setup
def setup(c: Cust, rng: random.Random) -> dict:
    """Sets contract truth and the (possibly wrong) billing setup. Returns key info."""
    s = c.scen
    c.freq = 1 if s in MONTHLY_OR_QUARTERLY and rng.random() < 0.5 else (3 if s in MONTHLY_OR_QUARTERLY else rng.choice([1, 3, 12]))
    c.net = rng.choice([30, 30, 45])
    c.sku = rng.choice(["CVN-SCH-PRO", "CVN-SCH-ENT"])
    c.qty = rng.choice(range(60, 520, 10))
    c.price = float(rng.choice(range(12, 19)) if c.sku == "CVN-SCH-PRO" else rng.choice(range(19, 29))) + rng.choice([0, 0.5])
    c.uplift = rng.choice([3, 4, 5])
    c.auto_renew = True
    c.term = 36
    c.start = date(rng.choice([2023, 2024]), rng.randrange(1, 13), 1)
    if c.start < date(2023, 7, 1):
        c.start = date(2023, 7, 1)
    if c.start > date(2025, 1, 1):
        c.start = date(2025, 1, 1)
    info: dict = {}

    if s in ("renewal_increase_not_billed", "renewal_price_set_by_order_form", "clean_renewal", "crm_counts_churned_customer"):
        c.term = 24
        c.start = date(2023, rng.randrange(3, 11), 1)
    if s in ("ramp_step_not_billed", "ramp_billed_correctly"):
        c.start = date(2024, rng.randrange(2, 13), 1)
    if s in ("contract_never_billed", "setup_fee_never_invoiced", "clean_setup"):
        c.start = date(2025, rng.randrange(2, 8), 1)
        c.term = 36
    end = add_months(c.start, c.term) - timedelta(days=1)

    if s in ("ramp_step_not_billed", "ramp_billed_correctly"):
        steps = [c.price, c.price + rng.choice([1.5, 2.0, 2.5]), 0]
        steps[2] = steps[1] + rng.choice([1.0, 1.5])
        for i in range(3):
            st = add_months(c.start, 12 * i)
            c.truth.append(Line(c.sku, c.qty, steps[i], st, add_months(st, 12) - timedelta(days=1), kind="initial" if i == 0 else "ramp"))
        c.billed = [Line(**vars(x)) for x in c.truth]
        if s == "ramp_step_not_billed":
            for x in c.billed[1:]:
                x.price = steps[0]
        info["ramp"] = steps
    else:
        c.truth.append(Line(c.sku, c.qty, c.price, c.start, end))
        c.billed = [Line(**vars(c.truth[0]))]

    starts25 = [p for p in c.period_starts() if date(2025, 3, 1) <= p <= date(2025, 10, 1)]
    if s in ("discount_past_end", "discount_extended", "clean_discount"):
        pct = rng.choice([10, 15, 20])
        b = rng.choice(starts25)
        d_end = b - timedelta(days=1)
        c.truth[0].disc, c.truth[0].disc_end = pct, d_end
        c.billed[0].disc, c.billed[0].disc_end = pct, d_end
        info["discount"] = (pct, d_end)
        if s == "discount_past_end":
            c.billed[0].disc_end = date(2026, 12, 31)
        if s == "discount_extended":
            c.truth[0].disc_end = date(2025, 12, 31)
            c.billed[0].disc_end = date(2025, 12, 31)
            info["amend_date"] = d_end - timedelta(days=rng.randrange(10, 40))

    if s in ("quantity_below_contract",):
        b = rng.choice(starts25)
        newq = c.qty + rng.choice([40, 60, 80, 120])
        t0 = c.truth[0]
        c.truth = [Line(t0.sku, t0.qty, t0.price, t0.start, b - timedelta(days=1)),
                   Line(t0.sku, newq, t0.price, b, t0.end, kind="amendment")]
        info["amend"] = (b, newq)

    if s == "unsigned_amendment_followed":
        b = rng.choice(starts25)
        lower = c.price - rng.choice([1.0, 1.5, 2.0])
        t0 = c.truth[0]
        c.billed = [Line(t0.sku, t0.qty, t0.price, t0.start, b - timedelta(days=1)),
                    Line(t0.sku, t0.qty, lower, b, t0.end)]
        info["draft"] = (b, lower)

    if s == "price_below_contract":
        typo = money(c.price - rng.choice([1.5, 2.0, 2.5, 3.0]))
        for x in c.billed:
            x.price = typo
        info["typo"] = typo

    if s in ("renewal_increase_not_billed", "renewal_price_set_by_order_form", "clean_renewal"):
        rs = end + timedelta(days=1)
        rend = add_months(rs, 12) - timedelta(days=1)
        if s == "renewal_price_set_by_order_form":
            rprice = c.price + rng.choice([0, 0.5])
            info["renewal_of"] = (rs, rprice)
        else:
            rprice = money(c.price * (1 + c.uplift / 100))
        c.truth.append(Line(c.sku, c.qty, rprice, rs, rend, kind="renewal"))
        c.billed.append(Line(c.sku, c.qty, c.price if s == "renewal_increase_not_billed" else rprice, rs, rend))
        info["renewal_start"] = rs

    if s == "crm_counts_churned_customer":
        c.auto_renew = False

    if s in ("addon_never_invoiced", "clean_addon"):
        b = rng.choice(starts25)
        aq = rng.choice(range(40, min(c.qty, 300), 10))
        ap = rng.choice([3.0, 3.5, 4.0, 5.0])
        c.truth.append(Line("CVN-ANL", aq, ap, b, end, kind="addon"))
        if s == "clean_addon":
            c.billed.append(Line("CVN-ANL", aq, ap, b, end))
        info["addon"] = (b, aq, ap)

    if s in ("setup_fee_never_invoiced", "clean_setup"):
        fee = float(rng.choice([7500, 9500, 12000, 15000, 18500]))
        c.fees.append(("CVN-IMPL", fee, c.start))
        if s == "clean_setup":
            c.billed_fees.append(("CVN-IMPL", fee, c.start))
        info["fee"] = fee

    if s == "contract_never_billed":
        c.billed = []

    if s == "crm_arr_above_contract" and rng.random() < 0.5:
        fee = float(rng.choice([8000, 12000, 15000]))
        c.fees.append(("CVN-IMPL", fee, c.start))
        c.billed_fees.append(("CVN-IMPL", fee, c.start))
    return info


# ---------------------------------------------------------------- documents
CSS = """body{font-family:Georgia,'Times New Roman',serif;font-size:11pt;line-height:1.45;margin:0;color:#111}
.page{padding:0.2in 0.1in}h1{font-size:15pt;text-align:center;margin:0 0 4pt}h2{font-size:11.5pt;margin:14pt 0 4pt}
.c{text-align:center}.small{font-size:8.5pt;color:#555}table{border-collapse:collapse;width:100%;margin:6pt 0}
td,th{border:1px solid #444;padding:4pt 6pt;font-size:10pt;text-align:left}.sig td{border:none;padding:2pt 6pt;vertical-align:top}
.draft{position:fixed;top:38%;left:8%;font-size:64pt;color:rgba(200,0,0,.16);transform:rotate(-28deg);font-family:Arial}
"""


def sig_block(c: Cust, d: date, signed: bool, rng: random.Random) -> str:
    if signed:
        ours = rng.choice(["Jordan Ortega", "Leah Matsuda"])
        return f"""<table class=sig><tr><td><b>Corvane Software, Inc.</b><br>By: /s/ {ours}<br>Name: {ours}<br>Title: VP Finance<br>Date: {long(d)}</td>
<td><b>{html.escape(c.legal)}</b><br>By: /s/ {c.signer}<br>Name: {c.signer}<br>Title: {rng.choice(['CFO', 'COO', 'VP Operations'])}<br>Date: {long(d)}</td></tr></table>"""
    return f"""<table class=sig><tr><td><b>Corvane Software, Inc.</b><br>By: ______________________<br>Name: ______________________<br>Title: ______________________<br>Date: ______________________</td>
<td><b>{html.escape(c.legal)}</b><br>By: ______________________<br>Name: ______________________<br>Title: ______________________<br>Date: ______________________</td></tr></table>"""


FOOT = "<p class='small c'>Fictional document created for a software demo. Corvane Software and this customer are not real.</p>"


def msa(c: Cust, rng: random.Random) -> str:
    renew = (f"Unless either party gives written notice of non-renewal at least 60 days before the end of the then-current term, each Order Form renews automatically for successive 12-month terms. "
             f"Fees for each renewal term increase by {c.uplift}% over the fees in effect at the end of the prior term."
             if c.auto_renew else
             "Order Forms do not renew automatically. Any renewal requires a new Order Form signed by both parties.")
    signed = c.start - timedelta(days=rng.randrange(15, 45))
    return f"""<div class=page><h1>MASTER SUBSCRIPTION AGREEMENT</h1>
<p class=c>between Corvane Software, Inc. ("Corvane") and {html.escape(c.legal)} ("Customer")</p>
<p>This Master Subscription Agreement (the "Agreement") is entered into as of {long(signed)} (the "Effective Date").</p>
<h2>1. Subscriptions</h2><p>Corvane will provide the subscription services described in each order form signed by both parties (each, an "Order Form"). Each Order Form is governed by this Agreement.</p>
<h2>2. Fees and Payment</h2><p>Customer will pay the fees stated in each Order Form. Unless an Order Form states otherwise, invoices are due within 30 days of the invoice date. Fees are stated and payable in U.S. dollars and exclude taxes.</p>
<h2>3. Term and Renewal</h2><p>This Agreement continues until all Order Forms have expired or been terminated. {renew}</p>
<h2>4. Order of Precedence</h2><p>If an Order Form conflicts with this Agreement, the Order Form controls for that Order Form only.</p>
<h2>5. Service Levels</h2><p>Corvane will use commercially reasonable efforts to make the subscription services available 99.5% of each month, excluding scheduled maintenance. Service credits, if any, are Customer's sole remedy for unavailability.</p>
<h2>6. Confidentiality; Data</h2><p>Each party will protect the other's confidential information with at least reasonable care. Customer owns Customer Data. Corvane may use aggregated, de-identified usage data to improve its services.</p>
<h2>7. Limitation of Liability</h2><p>Except for breach of confidentiality or payment obligations, each party's total liability is limited to the fees paid or payable in the 12 months before the claim.</p>
<h2>8. General</h2><p>This Agreement is governed by the laws of the State of Delaware. Amendments must be in writing and signed by both parties.</p>
{sig_block(c, signed, True, rng)}{FOOT}</div>"""


def order_form(c: Cust, rng: random.Random, of_no: str, info: dict) -> str:
    end = add_months(c.start, c.term) - timedelta(days=1)
    t0 = c.truth[0]
    freq = {1: "monthly", 3: "quarterly", 12: "annually"}[c.freq]
    rows = f"<tr><th>Product</th><th>Quantity</th><th>Price</th></tr><tr><td>{PRODUCT_NAME[c.sku]}</td><td>{c.qty} Users</td><td>${t0.price:,.2f} per User per month</td></tr>"
    extra = []
    if "ramp" in info:
        r = info["ramp"]
        extra.append(f"<p><b>Pricing schedule.</b> The per-User price for {PRODUCT_NAME[c.sku]} is ${r[0]:,.2f} per User per month in Months 1 through 12, ${r[1]:,.2f} per User per month in Months 13 through 24, and ${r[2]:,.2f} per User per month in Months 25 through 36, measured from the Subscription Start Date.</p>")
    if "discount" in info:
        pct, d_end = info["discount"]
        extra.append(f"<p><b>Promotional discount.</b> Customer receives a {pct}% discount on Subscription Fees for service periods ending on or before {long(d_end)}.</p>")
    for sku, fee, d in c.fees:
        rows += f"<tr><td>{PRODUCT_NAME[sku]} (one-time)</td><td>1</td><td>${fee:,.2f}</td></tr>"
        extra.append(f"<p><b>Implementation Services.</b> The one-time Implementation Services fee of ${fee:,.2f} is invoiced on the Subscription Start Date.</p>")
    signed = c.start - timedelta(days=rng.randrange(5, 25))
    return f"""<div class=page><h1>ORDER FORM {of_no}</h1>
<p class=c>Corvane Software, Inc. and {html.escape(c.legal)}<br>Governed by the Master Subscription Agreement between the parties</p>
<table><tr><td><b>Subscription Start Date</b></td><td>{long(c.start)}</td></tr><tr><td><b>Subscription Term</b></td><td>{c.term} months, ending {long(end)}</td></tr>
<tr><td><b>Billing Frequency</b></td><td>Subscription Fees are invoiced {freq} in advance.</td></tr><tr><td><b>Payment Terms</b></td><td>Net {c.net} days</td></tr></table>
<table>{rows}</table>
{''.join(extra)}
<p>Customer is billed for the full Quantity for each billing period. Additional Users may be added by amendment and are billed at the then-current per-User price.</p>
{sig_block(c, signed, True, rng)}{FOOT}</div>"""


def amendment(c: Cust, of_no: str, n: int, body: str, d: date, signed: bool, rng: random.Random) -> str:
    wm = "<div class=draft>DRAFT</div>" if not signed else ""
    head = "DRAFT FOR DISCUSSION. NOT EFFECTIVE UNLESS SIGNED BY BOTH PARTIES." if not signed else ""
    return f"""<div class=page>{wm}<h1>AMENDMENT NO. {n} TO ORDER FORM {of_no}</h1><p class='c small'>{head}</p>
<p class=c>Corvane Software, Inc. and {html.escape(c.legal)}</p><p>Amendment Date: {long(d)}</p>{body}
<p>All other terms of Order Form {of_no} remain unchanged.</p>{sig_block(c, d, signed, rng)}{FOOT}</div>"""


def build_docs(c: Cust, rng: random.Random, info: dict, out: Path) -> None:
    folder = out / "contracts" / c.folder
    folder.mkdir(parents=True, exist_ok=True)
    of_no = f"OF-{c.start.year}-{rng.randrange(100, 999)}"
    docs = [("Master_Subscription_Agreement.pdf", msa(c, rng)), (f"Order_Form_{of_no}.pdf", order_form(c, rng, of_no, info))]
    n = 1
    if "amend" in info:
        b, newq = info["amend"]
        body = f"<p>1. Effective {long(b)}, the Quantity of {PRODUCT_NAME[c.sku]} increases from {c.qty} Users to {newq} Users at the then-current per-User price.</p>"
        docs.append((f"Amendment_{n}_{of_no}.pdf", amendment(c, of_no, n, body, b - timedelta(days=rng.randrange(7, 20)), True, rng))); n += 1
    if "amend_date" in info:
        body = f"<p>1. The promotional discount in Order Form {of_no} is extended. It now applies to service periods ending on or before December 31, 2025.</p>"
        docs.append((f"Amendment_{n}_{of_no}.pdf", amendment(c, of_no, n, body, info["amend_date"], True, rng))); n += 1
    if "draft" in info:
        b, lower = info["draft"]
        body = f"<p>1. Effective {long(b)}, the price for {PRODUCT_NAME[c.sku]} is ${lower:,.2f} per User per month.</p>"
        docs.append((f"Amendment_{n}_{of_no}_draft.pdf", amendment(c, of_no, n, body, b - timedelta(days=12), False, rng))); n += 1
    if "addon" in info:
        b, aq, ap = info["addon"]
        end = add_months(c.start, c.term) - timedelta(days=1)
        a_no = f"OF-{b.year}-{rng.randrange(100, 999)}"
        freq = {1: "monthly", 3: "quarterly", 12: "annually"}[c.freq]
        html_ = f"""<div class=page><h1>ORDER FORM {a_no} (ADD-ON)</h1><p class=c>Corvane Software, Inc. and {html.escape(c.legal)}</p>
<table><tr><td><b>Add-On Start Date</b></td><td>{long(b)}</td></tr><tr><td><b>Term</b></td><td>Co-terminous with Order Form {of_no}, ending {long(end)}</td></tr>
<tr><td><b>Billing</b></td><td>Invoiced {freq} in advance with the existing subscription.</td></tr></table>
<table><tr><th>Product</th><th>Quantity</th><th>Price</th></tr><tr><td>{PRODUCT_NAME['CVN-ANL']}</td><td>{aq} Users</td><td>${ap:,.2f} per User per month</td></tr></table>
{sig_block(c, b - timedelta(days=rng.randrange(5, 20)), True, rng)}{FOOT}</div>"""
        docs.append((f"Order_Form_{a_no}_AddOn.pdf", html_))
    if "renewal_of" in info:
        rs, rp = info["renewal_of"]
        r_no = f"OF-{rs.year}-{rng.randrange(100, 999)}"
        rend = add_months(rs, 12) - timedelta(days=1)
        html_ = f"""<div class=page><h1>RENEWAL ORDER FORM {r_no}</h1><p class=c>Corvane Software, Inc. and {html.escape(c.legal)}<br>Renews Order Form {of_no}</p>
<table><tr><td><b>Renewal Term</b></td><td>{long(rs)} through {long(rend)}</td></tr><tr><td><b>Billing Frequency</b></td><td>Invoiced {({1: 'monthly', 3: 'quarterly', 12: 'annually'}[c.freq])} in advance.</td></tr><tr><td><b>Payment Terms</b></td><td>Net {c.net} days</td></tr></table>
<table><tr><th>Product</th><th>Quantity</th><th>Price</th></tr><tr><td>{PRODUCT_NAME[c.sku]}</td><td>{c.qty} Users</td><td>${rp:,.2f} per User per month</td></tr></table>
<p>The pricing in this Renewal Order Form applies for the Renewal Term in place of any renewal increase in the Master Subscription Agreement.</p>
{sig_block(c, rs - timedelta(days=rng.randrange(10, 30)), True, rng)}{FOOT}</div>"""
        docs.append((f"Renewal_Order_Form_{r_no}.pdf", html_))
    for name, body in docs:
        c.docs.append({"file": f"{c.folder}/{name}", "html": f"<html><head><meta charset=utf-8><style>{CSS}</style></head><body>{body}</body></html>"})


def render_pdfs(custs: list[Cust], out: Path) -> None:
    jobs = []
    with tempfile.TemporaryDirectory() as td:
        for c in custs:
            for d in c.docs:
                src = Path(td) / (d["file"].replace("/", "__") + ".html")
                src.write_text(d["html"])
                jobs.append((src, out / "contracts" / d["file"]))
        procs = []
        for n, (src, dst) in enumerate(jobs):
            procs.append(subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={td}/p{n % 8}",
                                           f"--print-to-pdf={dst}", f"file://{src}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            if len(procs) >= 8:
                procs.pop(0).wait()
        for p in procs:
            p.wait()


# ---------------------------------------------------------------- billing, cash, CRM
def invoices_for(c: Cust, start_no: int, rng: random.Random) -> list[dict]:
    rows = []
    no = start_no
    for p in c.period_starts():
        pe = add_months(p, c.freq) - timedelta(days=1)
        if pe < FY_START:
            continue
        lines = []
        for x in c.billed:
            if x.start <= p <= x.end:
                months = min(c.freq, (x.end.year - p.year) * 12 + x.end.month - p.month + 1)
                lines.append((x.sku, x.qty, x.rate(p), months, p, add_months(p, months) - timedelta(days=1), x.disc and x.rate(p) != x.price))
        for sku, fee, d in c.billed_fees:
            if p <= d <= pe:
                lines.append((sku, 1, fee, 0, d, d, False))
        if not lines:
            continue
        inv = f"INV-{no}"
        no += 1
        for j, (sku, q, r, months, s, e, disc) in enumerate(lines, start=1):
            amt = money(q * r * (months or 1))
            desc = dict((i[0], i[1]) for i in ITEMS)[sku] + (f" ({c.billed[0].disc:g}% promotional discount)" if disc else "")
            rows.append({"invoice_number": inv, "line": j, "invoice_date": p.isoformat(), "customer_id": c.bill_id,
                         "customer_name": c.billing, "item": sku, "description": desc, "quantity": q, "rate": f"{r:.2f}",
                         "months": months, "amount": f"{amt:.2f}", "service_start": s.isoformat(), "service_end": e.isoformat(),
                         "terms": f"Net {c.net}"})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["dev", "blind", "blind2"], default="dev")
    args = ap.parse_args()
    rng = random.Random({"dev": 1101, "blind": 2202, "blind2": 3303}[args.set])
    out = ROOT / "data" / args.set
    if out.exists():
        shutil.rmtree(out)
    (out / "contracts").mkdir(parents=True)

    scen = PLANTED + DECOYS + QUESTIONS + CLEAN
    others = [s for s in scen if not s.startswith("lookalike")]
    rng.shuffle(others)
    names = POOLS[args.set][:]
    rng.shuffle(names)
    la, lb, l_crm = LOOKALIKE[args.set]
    custs: list[Cust] = []
    for i, s in enumerate(others):
        custs.append(Cust(folder="", base=names[i], scen=s))
    custs.insert(rng.randrange(len(custs)), Cust(folder="", base=la, scen="lookalike_a"))
    custs.insert(rng.randrange(len(custs)), Cust(folder="", base=lb, scen="lookalike_b"))

    key = {"set": args.set, "note": "Answer key. Written by the generator before any agent run. Never shown to the model.",
           "planted": [], "decoys": [], "questions": [], "entities": [], "review_queue": [l_crm]}
    inv_rows, deposits, apps, crm = [], [], [], []
    inv_no = {"dev": 10001, "blind": 50001, "blind2": 70001}[args.set]
    dep_no = 1
    opp_no = 1
    bill_customers = []

    for i, c in enumerate(custs, start=1):
        c.folder = f"{i:02d}_{c.base.replace('&', 'and').replace(' ', '_').replace('.', '')}"
        c.signer = rng.choice(PEOPLE)
        make_names(c, rng)
        if c.scen == "lookalike_b":
            c.crm = l_crm
        c.bill_id = f"CUS-{rng.randrange(1000, 9999)}"
        info = setup(c, rng)
        if c.scen == "parent_pays":
            c.parent = f"{c.base.split()[0]} Holdings Inc."
            c.parent_bank = f"{c.base.split()[0].upper()} HLDGS INC"
        build_docs(c, rng, info, out)
        bill_customers.append({"customer_id": c.bill_id, "customer_name": c.billing, "parent": c.parent})

        rows = invoices_for(c, inv_no, rng)
        inv_no += len({r["invoice_number"] for r in rows}) + rng.randrange(3, 9)
        inv_rows += rows

        # cash
        totals: dict[str, float] = {}
        dates: dict[str, str] = {}
        for r in rows:
            totals[r["invoice_number"]] = money(totals.get(r["invoice_number"], 0) + float(r["amount"]))
            dates[r["invoice_number"]] = r["invoice_date"]
        invs = sorted(totals, key=lambda k: dates[k])
        groups = [[k] for k in invs]
        if c.scen in ("lump_sum_applied", "deposit_never_applied") and len(invs) >= 3:
            j = rng.randrange(0, len(invs) - 2)
            size = 3 if c.scen == "lump_sum_applied" else 2
            groups = [[k] for k in invs[:j]] + [invs[j:j + size]] + [[k] for k in invs[j + size:]]
        short_target = rng.choice(invs) if c.scen == "short_payment" and invs else None
        for g in groups:
            pay_d = date.fromisoformat(dates[g[-1]]) + timedelta(days=c.net - rng.randrange(0, 6))
            if pay_d > SNAPSHOT:
                continue
            amt = money(sum(totals[k] for k in g))
            short = 0.0
            if short_target in g:
                short = money(min(amt * 0.5, rng.choice([850.0, 1240.0, 1975.0, 2400.0])))
                amt = money(amt - short)
            payer = c.parent_bank or c.bank
            memo = rng.choice(["ACH CREDIT ", "ACH PMT ", "WIRE IN "]) + ("INV " + " ".join(k.replace("INV-", "") for k in g) if rng.random() < 0.8 or len(g) > 1 else c.base.split()[0].upper() + " " + date.fromisoformat(dates[g[0]]).strftime("%b").upper())
            dep = f"DEP-{dep_no:05d}"
            dep_no += 1
            deposits.append({"deposit_id": dep, "date": pay_d.isoformat(), "amount": f"{amt:.2f}", "payer": payer, "memo": memo})
            if c.scen == "deposit_never_applied" and len(g) > 1:
                key["planted"].append({"folder": c.folder, "type": "deposit_never_applied", "dollar": amt, "bucket": "cash",
                                       "detail": f"{dep} never applied to {', '.join(g)}"})
                continue
            remaining = amt
            for k in g:
                a = min(totals[k], remaining)
                apps.append({"deposit_id": dep, "invoice_number": k, "amount_applied": f"{a:.2f}", "applied_date": pay_d.isoformat()})
                remaining = money(remaining - a)
            if short:
                key["planted"].append({"folder": c.folder, "type": "short_payment", "dollar": short, "bucket": "cash",
                                       "detail": f"{g[0]} short paid"})

        # CRM: opportunity per commercial event, ARR before temporary discounts
        def opp(kind, start, end, arr, close):
            nonlocal opp_no
            crm.append({"opportunity_id": f"006{rng.randrange(10**8, 10**9)}", "account_name": c.crm, "type": kind,
                        "stage": "Closed Won", "close_date": close.isoformat(), "term_start": start.isoformat(),
                        "term_end": end.isoformat(), "arr": f"{arr:.2f}", "owner": rng.choice(PEOPLE)})
            opp_no += 1
        first = c.truth[0]
        base_arr = first.qty * first.price * 12
        crm_err = 0.0
        if c.scen == "crm_arr_above_contract":
            if c.fees:
                fee = c.fees[0][1]
                crm_err = fee
                why = "implementation fee counted as ARR"
            else:
                list_price = first.price + rng.choice([2.0, 3.0, 4.0])
                crm_err = money(first.qty * (list_price - first.price) * 12)
                why = "ARR entered at list price, not contract price"
        term_end = add_months(c.start, c.term) - timedelta(days=1)
        opp("New Business", c.start, term_end, money(base_arr + crm_err), c.start - timedelta(days=rng.randrange(10, 30)))
        for x in c.truth[1:]:
            if x.kind == "ramp":
                prev = [y for y in c.truth if y.end == x.start - timedelta(days=1)][0]
                opp("Ramp Step", x.start, x.end if x.end < term_end else term_end, money(x.qty * (x.price - prev.price) * 12), x.start - timedelta(days=30))
            if x.kind == "amendment":
                opp("Expansion", x.start, x.end, money((x.qty - first.qty) * x.price * 12), x.start - timedelta(days=15))
            if x.kind == "addon":
                opp("Add-On", x.start, x.end, money(x.qty * x.price * 12), x.start - timedelta(days=15))
            if x.kind == "renewal":
                opp("Renewal", x.start, x.end, money(x.qty * x.price * 12), x.start - timedelta(days=20))
        if c.scen == "crm_counts_churned_customer":
            rs = term_end + timedelta(days=1)
            arr = money(base_arr * (1 + c.uplift / 100))
            opp("Renewal", rs, add_months(rs, 12) - timedelta(days=1), arr, rs - timedelta(days=25))
            key["planted"].append({"folder": c.folder, "type": "crm_counts_churned_customer", "dollar": arr, "bucket": "arr",
                                   "detail": "renewal Closed Won in CRM, no renewal signed, billing stopped"})
        if crm_err:
            key["planted"].append({"folder": c.folder, "type": "crm_arr_above_contract", "dollar": crm_err, "bucket": "arr", "detail": why})

        # revenue leakage truth: contracted vs billed for FY2025 service months, by item
        def fy_amount(lines, fees):
            tot = {}
            for m in fy_months():
                for x in lines:
                    if x.active(m):
                        tot[x.sku] = tot.get(x.sku, 0) + x.qty * x.rate(m)
            for sku, fee, d in fees:
                if FY_START <= d <= FY_END:
                    tot[sku] = tot.get(sku, 0) + fee
            return tot
        exp, got = fy_amount(c.truth, c.fees), fy_amount(c.billed, c.billed_fees)
        gap = money(sum(exp.values()) - sum(got.values()))
        if c.scen in ("ramp_step_not_billed", "renewal_increase_not_billed", "addon_never_invoiced", "setup_fee_never_invoiced",
                      "discount_past_end", "quantity_below_contract", "price_below_contract", "contract_never_billed"):
            key["planted"].append({"folder": c.folder, "type": c.scen, "dollar": gap, "bucket": "revenue"})
        elif c.scen == "unsigned_amendment_followed":
            key["questions"].append({"folder": c.folder, "type": "unsigned_document_followed", "dollar_at_risk": gap})
        elif abs(gap) > 0.01:
            raise RuntimeError(f"unexpected gap {gap} for {c.folder} {c.scen}")
        if c.scen in DECOYS:
            key["decoys"].append({"folder": c.folder, "type": c.scen})
        key["entities"].append({"folder": c.folder, "legal": c.legal, "crm": c.crm, "billing": c.billing,
                                "bank": [c.parent_bank or c.bank], "parent": c.parent})
        key.setdefault("scenarios", {})[c.folder] = c.scen

    # a customer that is billed and in the CRM but has no contract in the data room
    nc = Cust(folder="", base=NO_CONTRACT[args.set], scen="no_contract")
    make_names(nc, rng)
    nc.bill_id = f"CUS-{rng.randrange(1000, 9999)}"
    nc.start, nc.freq, nc.term, nc.qty, nc.price = date(2024, 9, 1), 1, 36, 70, 14.0
    nc.billed = [Line("CVN-SCH-PRO", 70, 14.0, nc.start, date(2027, 8, 31))]
    bill_customers.append({"customer_id": nc.bill_id, "customer_name": nc.billing, "parent": ""})
    rows = invoices_for(nc, inv_no, rng)
    inv_rows += rows
    for r in rows:
        pd = date.fromisoformat(r["invoice_date"]) + timedelta(days=28)
        if pd <= SNAPSHOT:
            dep = f"DEP-{dep_no:05d}"; dep_no += 1
            deposits.append({"deposit_id": dep, "date": pd.isoformat(), "amount": r["amount"], "payer": nc.bank, "memo": "ACH PMT INV " + r["invoice_number"][4:]})
            apps.append({"deposit_id": dep, "invoice_number": r["invoice_number"], "amount_applied": r["amount"], "applied_date": pd.isoformat()})
    crm.append({"opportunity_id": f"006{rng.randrange(10**8, 10**9)}", "account_name": nc.crm, "type": "New Business", "stage": "Closed Won",
                "close_date": "2024-08-20", "term_start": "2024-09-01", "term_end": "2027-08-31", "arr": f"{70 * 14 * 12:.2f}", "owner": rng.choice(PEOPLE)})
    key["questions"].append({"billing_name": nc.billing, "crm": nc.crm, "type": "billing_without_contract"})
    key["entities"].append({"folder": None, "legal": None, "crm": nc.crm, "billing": nc.billing, "bank": [nc.bank], "parent": ""})

    render_pdfs(custs, out)

    rng.shuffle(crm)
    deposits.sort(key=lambda d: d["date"])
    inv_rows.sort(key=lambda r: (r["invoice_date"], r["invoice_number"], r["line"]))

    def write(name, rows):
        with (out / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader(); w.writerows(rows)
    write("crm_opportunities.csv", crm)
    write("billing_customers.csv", sorted(bill_customers, key=lambda r: r["customer_name"]))
    write("billing_items.csv", [{"item": a, "name": b, "unit": u} for a, b, u in ITEMS])
    write("invoice_register.csv", inv_rows)
    write("bank_deposits.csv", deposits)
    write("cash_applications.csv", apps)

    key["totals"] = {b: money(sum(p["dollar"] for p in key["planted"] if p["bucket"] == b)) for b in ("revenue", "cash", "arr")}
    key["billed_fy2025"] = money(sum(float(r["amount"]) / max(1, int(r["months"])) * sum(
        1 for m in range(int(r["months"]) or 1) if FY_START <= add_months(date.fromisoformat(r["service_start"]), m) <= FY_END) for r in inv_rows))
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / f"{args.set}_answer_key.json").write_text(json.dumps(key, indent=2, default=str))
    npdf = len(list((out / "contracts").rglob("*.pdf")))
    print(f"{args.set}: {len(custs)} contract customers + 1 without contract, {npdf} PDFs, {len(inv_rows)} invoice lines, "
          f"{len(deposits)} deposits, {len(crm)} CRM opps. Planted {len(key['planted'])}: {key['totals']}. "
          f"Decoys {len(key['decoys'])}. Questions {len(key['questions'])}.")


if __name__ == "__main__":
    main()
