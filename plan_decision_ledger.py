#!/usr/bin/env python3
"""Build a decision ledger for an inspectable plan (BRJP26100123).

An approval trace records everything that happened. A reviewer signing
off usually wants a narrower answer: for each step, what was finally
decided, by whom, and which earlier decisions were superseded on the
way? This tool folds a trace into that ledger.

Final state per step is its last decision event (approve / reject /
refine). Earlier decisions are counted as superseded, never dropped
silently. Verdict: READY when every step is approved, BLOCKED when
any step is rejected or awaiting refinement, INCOMPLETE when some
step has no decision yet. Exit codes: 0 ready, 1 blocked,
2 incomplete, 3 invalid input.
"""
import argparse
import json
import sys

DECISIONS = {
    "approve": "approved", "approved": "approved",
    "reject": "rejected", "rejected": "rejected",
    "refine": "refinement_requested",
    "refinement_requested": "refinement_requested",
}


def load_plan(path):
    with open(path, encoding="utf-8") as f:
        plan = json.load(f)
    if not isinstance(plan, dict) or not isinstance(plan.get("steps"), list):
        raise ValueError("plan must be an object with a 'steps' list")
    for step in plan["steps"]:
        if not isinstance(step, dict) or not step.get("id"):
            raise ValueError("every step needs an 'id'")
    return plan


def load_trace(path):
    events = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"trace line {lineno}: {exc}") from exc
            if not isinstance(event, dict) or not event.get("step_id") or not event.get("ts"):
                raise ValueError(f"trace line {lineno}: needs step_id and ts")
            events.append(event)
    return events


def build_ledger(plan, events):
    steps = {s["id"]: s for s in plan["steps"]}
    decisions = {sid: [] for sid in steps}
    unknown = []
    for event in sorted(events, key=lambda e: str(e["ts"])):
        state = DECISIONS.get(str(event.get("kind", "")).lower())
        if state is None:
            continue
        if event["step_id"] not in steps:
            unknown.append(event["step_id"])
            continue
        decisions[event["step_id"]].append({
            "state": state,
            "ts": event["ts"],
            "actor": event.get("actor") or "unknown",
            "modality": event.get("modality") or "unknown",
            "ref": event.get("ref"),
            "note": event.get("note") or "",
        })

    rows, warnings = [], []
    for step in plan["steps"]:
        sid = step["id"]
        history = decisions[sid]
        final = history[-1] if history else None
        state = final["state"] if final else "undecided"
        row = {
            "step_id": sid,
            "title": step.get("title") or sid,
            "irreversible": bool(step.get("irreversible")),
            "final_state": state,
            "decisions": len(history),
            "superseded": max(0, len(history) - 1),
            "last_decision": final,
            "history": history,
        }
        rows.append(row)
        if state == "undecided":
            warnings.append(f"{sid}: no decision yet")
        elif state == "rejected":
            warnings.append(f"{sid}: rejected by {final['actor']}")
        elif state == "refinement_requested":
            warnings.append(f"{sid}: refinement requested, not yet re-decided")
        if row["irreversible"] and state == "approved" and not final.get("ref"):
            warnings.append(f"{sid}: irreversible step approved with no evidence ref")
    for sid in sorted(set(unknown)):
        warnings.append(f"{sid}: decision for a step not in the plan")

    states = [r["final_state"] for r in rows]
    if rows and all(s == "approved" for s in states) and not unknown:
        verdict = "READY"
    elif any(s in ("rejected", "refinement_requested") for s in states):
        verdict = "BLOCKED"
    else:
        verdict = "INCOMPLETE"
    return {
        "plan_id": plan.get("plan_id") or "unknown",
        "title": plan.get("title") or "",
        "verdict": verdict,
        "steps": rows,
        "warnings": warnings,
        "totals": {s: states.count(s) for s in
                   ("approved", "rejected", "refinement_requested", "undecided")},
    }


def render_markdown(ledger):
    lines = [f"# Decision ledger — {ledger['plan_id']}", ""]
    if ledger["title"]:
        lines += [ledger["title"], ""]
    lines += [f"**Verdict: {ledger['verdict']}**", "",
              "| Step | Final state | Decisions | Superseded | Last decision |",
              "|---|---|---|---|---|"]
    for row in ledger["steps"]:
        last = row["last_decision"]
        last_text = (f"{last['actor']} via {last['modality']} at {last['ts']}"
                     if last else "—")
        flag = " (irreversible)" if row["irreversible"] else ""
        lines.append(f"| {row['step_id']}: {row['title']}{flag} | {row['final_state']} "
                     f"| {row['decisions']} | {row['superseded']} | {last_text} |")
    if ledger["warnings"]:
        lines += ["", "## Warnings", ""]
        lines += [f"- {w}" for w in ledger["warnings"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plan")
    parser.add_argument("trace")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of Markdown")
    parser.add_argument("--out", help="write output to this file instead of stdout")
    args = parser.parse_args(argv)
    try:
        ledger = build_ledger(load_plan(args.plan), load_trace(args.trace))
    except (OSError, ValueError) as exc:
        print(f"invalid input: {exc}", file=sys.stderr)
        return 3
    text = (json.dumps(ledger, indent=2) + "\n") if args.json else render_markdown(ledger)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return {"READY": 0, "BLOCKED": 1, "INCOMPLETE": 2}[ledger["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())
