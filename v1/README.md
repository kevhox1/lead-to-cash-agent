# Contract-to-Cash Check

An AI agent that reads every customer contract and checks it against invoices, user counts and payments, then sizes each revenue leak in dollars and traces it to the contract language.

**All data is fictional.** Corvane Software and its 30 customers are made up for this demo.

## Result on the test set

| Check | Result |
|---|---|
| Planted errors caught with the right dollar amount | 15 of 15 ($71,626) |
| Decoys flagged (allowed by an amendment or clause) | 0 of 5 |
| Findings that matched no planted error | 0 |
| Time to read 30 contracts and check every line | about 35 seconds |

The answer key (`eval/answer_key.md`) was written before the agent ran and is never shown to the model. The test set was built alongside the agent, so it shows the method works, not that it is ready for real client data.

## How it works

1. **Read (Claude).** Pull billing terms from each order form and amendment. Every term carries an exact quote.
2. **Verify (code).** Drop any term whose quote is not in the contract word for word, or whose number is not inside its quote.
3. **Count (code, no model).** Rebuild what each customer should have paid each month and compare it with every invoice line and payment.
4. **Summarize (Claude).** Write a CFO summary from the findings only. Code rejects it if it cites a missing finding or a dollar figure that is not in the findings.

Leak types: invoice rate differs from contract, annual increase never billed, discount past its end date, users over the cap not billed, short payments, and payments never matched to an invoice.

The agent never changes billing or contacts a customer. Its output is a draft for a finance reviewer.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install anthropic pydantic
./set_key.sh                      # asks for your Anthropic API key, saves it to .env
python3 synth/generate.py         # rebuild the fictional data and answer key
.venv/bin/python -m agent.run     # extract, verify, reconcile, summarize, score
.venv/bin/python -m agent.page    # write report/index.html
```

See `SPEC.md` for the decisions behind the build.

Built by Kevin Hoxha. Spec, decisions and testing by Kevin; code written with AI coding tools.
