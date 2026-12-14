import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import plan_decision_ledger as ledger_mod


PLAN = {"plan_id": "p1", "title": "Demo", "steps": [
    {"id": "s1", "title": "Check"},
    {"id": "s2", "title": "Send", "irreversible": True},
]}


def ev(ts, step, kind, **kw):
    return {"ts": ts, "step_id": step, "kind": kind, **kw}


class LedgerTests(unittest.TestCase):
    def test_all_approved_is_ready(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approve", actor="a", ref="e1"),
            ev("2026-12-14T09:05:00", "s2", "approve", actor="a", ref="e2"),
        ])
        self.assertEqual(ledger["verdict"], "READY")
        self.assertEqual(ledger["totals"]["approved"], 2)

    def test_last_decision_wins_and_superseded_counted(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "refine", actor="a"),
            ev("2026-12-14T09:10:00", "s1", "approve", actor="a", ref="e1"),
        ])
        row = ledger["steps"][0]
        self.assertEqual(row["final_state"], "approved")
        self.assertEqual(row["superseded"], 1)

    def test_events_sorted_by_timestamp(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:10:00", "s1", "approve", actor="a", ref="e1"),
            ev("2026-12-14T09:00:00", "s1", "reject", actor="a"),
        ])
        self.assertEqual(ledger["steps"][0]["final_state"], "approved")

    def test_rejection_blocks(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "reject", actor="a"),
        ])
        self.assertEqual(ledger["verdict"], "BLOCKED")

    def test_pending_refinement_blocks(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approve", actor="a", ref="e1"),
            ev("2026-12-14T09:05:00", "s2", "refine", actor="a"),
        ])
        self.assertEqual(ledger["verdict"], "BLOCKED")

    def test_undecided_is_incomplete(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approve", actor="a", ref="e1"),
        ])
        self.assertEqual(ledger["verdict"], "INCOMPLETE")
        self.assertTrue(any("s2" in w for w in ledger["warnings"]))

    def test_non_decision_events_ignored(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "extract", actor="agent"),
        ])
        self.assertEqual(ledger["steps"][0]["final_state"], "undecided")

    def test_irreversible_approved_without_ref_warns(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approve", actor="a", ref="e1"),
            ev("2026-12-14T09:05:00", "s2", "approve", actor="a"),
        ])
        self.assertTrue(any("irreversible" in w for w in ledger["warnings"]))

    def test_unknown_step_decision_warns_and_blocks_ready(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approve", actor="a", ref="e1"),
            ev("2026-12-14T09:05:00", "s2", "approve", actor="a", ref="e2"),
            ev("2026-12-14T09:06:00", "s9", "approve", actor="a"),
        ])
        self.assertNotEqual(ledger["verdict"], "READY")
        self.assertTrue(any("s9" in w for w in ledger["warnings"]))

    def test_past_tense_kinds_accepted(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approved", actor="a", ref="e1"),
        ])
        self.assertEqual(ledger["steps"][0]["final_state"], "approved")

    def test_markdown_names_verdict_and_actor(self):
        ledger = ledger_mod.build_ledger(PLAN, [
            ev("2026-12-14T09:00:00", "s1", "approve", actor="anubhav",
               modality="voice", ref="e1"),
        ])
        text = ledger_mod.render_markdown(ledger)
        self.assertIn("INCOMPLETE", text)
        self.assertIn("anubhav via voice", text)

    def test_cli_exit_codes_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = os.path.join(tmp, "plan.json")
            trace = os.path.join(tmp, "trace.jsonl")
            with open(plan, "w") as f:
                json.dump(PLAN, f)
            with open(trace, "w") as f:
                f.write(json.dumps(ev("2026-12-14T09:00:00", "s1", "approve",
                                      actor="a", ref="e1")) + "\n")
                f.write(json.dumps(ev("2026-12-14T09:05:00", "s2", "approve",
                                      actor="a", ref="e2")) + "\n")
            self.assertEqual(ledger_mod.main([plan, trace, "--json"]), 0)
            with open(trace, "w") as f:
                f.write("not json\n")
            self.assertEqual(ledger_mod.main([plan, trace]), 3)


if __name__ == "__main__":
    unittest.main()
