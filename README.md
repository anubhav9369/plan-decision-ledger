# plan-decision-ledger

Fold an approval trace into a per-step **decision ledger** for an
inspectable plan: what was finally decided for each step, by whom,
through which modality, and how many earlier decisions were
superseded on the way.

Part of the trustworthy-agentic-AI series for BITS-RMIT project
BRJP26100123 (explainability and human-in-the-loop control). The trace
is the full record; the ledger is the sign-off view a reviewer reads.

## Usage

```bash
python3 plan_decision_ledger.py examples/plan.json examples/trace.jsonl
python3 plan_decision_ledger.py examples/plan.json examples/trace.jsonl --json
python3 plan_decision_ledger.py examples/plan.json examples/trace.jsonl --out ledger.md
```

## How it decides

- Only decision events count: `approve`, `reject`, `refine`
  (past-tense spellings accepted too). Other events are ignored.
- A step's final state is its **last** decision in timestamp order;
  earlier ones are reported as superseded, never dropped silently.
- Verdict: `READY` when every step is approved, `BLOCKED` when any
  step is rejected or awaiting refinement, `INCOMPLETE` when some
  step has no decision yet.
- Warnings name undecided, rejected and refinement-pending steps,
  irreversible steps approved with no evidence ref, and decisions
  for steps that are not in the plan.
- Exit codes: `0` ready, `1` blocked, `2` incomplete, `3` invalid input.

## Example

`examples/` holds a three-step plan where step `s2` was first sent
back for refinement and then approved (one superseded decision), and
step `s3` — the irreversible send — is still undecided, so the
ledger reports `INCOMPLETE`. See `examples/ledger.md`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```
