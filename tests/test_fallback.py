"""Verify the sixty-word dual-layout issue and its single-layout fallback."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from service.application import Application
from service.domain import language_balance
from service.domain.workflow import ACTIONS, REPLAY_ACTIONS, configure
from service.errors import ServiceError
from service.scenario import Step, load_steps, play
from tests import FIXTURE_DIRECTORY

SOMALI = "bus-change:so+hall-reopen:en"
ENGLISH = "detour:en+hall-reopen:en"


class FallbackScenario(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fallback.sqlite3"
        self.app = Application(self.path, configure, ACTIONS, REPLAY_ACTIONS)
        self.steps = load_steps(FIXTURE_DIRECTORY / "fallback.json")
        self.staged = self.steps[0].data
        self.plan = self.steps[2].data
        self.query = language_balance.query(
            {key: self.plan[key] for key in language_balance.REQUIRED} | {"limit": self.plan["limit"]})

    def run_step(self, offset):
        return self.app.dispatch(self.steps[offset].action, self.steps[offset].data)[0]

    def start_with_two_open_layouts(self):
        for offset in range(3):
            self.run_step(offset)
        self.run_step(3)  # English transit layout arrives first.
        self.run_step(4)  # Somali transit layout arrives second.

    def withdraw(self, subject, fact_id, event):
        self.app.dispatch("record-translation-clearance", {
            "fact_id": fact_id, "subject": subject, "recorded_at": 1796680080,
            "effective_at": 1796680080,
            "state": {"verified_languages": [], "withdrawn": True}, "expected_event": event})

    def test_recorded_scenario_signs_the_fallback_layout(self):
        self.assertEqual(play(self.app, self.steps)["passed"], len(self.steps))
        final = self.app.dispatch("inspect-handoff", {"handoff": "somali-review"})[0]
        self.assertEqual((final["state"], final["option"]["evidence"]["words"]), ("completed", 57))

    def test_sixty_words_carry_transport_and_services_in_both_layouts(self):
        rows = [language_balance.normalize(row) for row in self.staged["rows"]]
        options, omissions = language_balance.propose(
            rows, self.query, {}, self.plan["start_at"], self.plan["end_at"], [])
        self.assertEqual(omissions, {})
        self.assertEqual([option["id"] for option in options], [SOMALI, ENGLISH])
        for option in options:
            evidence = option["evidence"]
            self.assertLessEqual(evidence["words"], self.plan["space"])
            self.assertEqual({edition["topic"] for edition in evidence["editions"]}, {"transit", "services"})
            self.assertEqual(len({edition["id"] for edition in evidence["editions"]}), 2)

    def test_review_order_follows_plan_ranking_not_arrival(self):
        self.start_with_two_open_layouts()
        queue = self.run_step(5)["handoffs"]
        self.assertEqual([item["id"] for item in queue], ["somali-review", "english-review"])
        # English was opened first, yet the Somali layout stays first in the queue.
        self.assertLess(self.steps[3].data["at"], self.steps[4].data["at"])

    def test_one_slot_means_approving_the_other_layout_is_refused(self):
        self.start_with_two_open_layouts()
        self.assertEqual(self.run_step(11)["state"], "approved")
        with self.assertRaises(ServiceError) as failure:
            self.run_step(9)
        self.assertEqual(failure.exception.code, "capacity_taken")

    def test_late_withdrawal_kills_only_the_affected_layout(self):
        self.start_with_two_open_layouts()
        self.withdraw("detour", "detour-withdrawn", 0)
        self.assertEqual(self.run_step(8)["validity"], "no_longer_recommended")
        self.assertEqual(self.run_step(6)["validity"], "current")
        with self.assertRaises(ServiceError) as failure:
            self.run_step(9)
        self.assertEqual(failure.exception.code, "no_longer_recommended")
        self.assertEqual(self.run_step(10)["state"], "declined")
        approved = self.run_step(11)
        self.assertEqual(approved["state"], "approved")
        self.assertEqual(approved["option"]["evidence"]["words"], 57)

    def test_fallback_keeps_original_words_and_evidence(self):
        self.start_with_two_open_layouts()
        self.withdraw("detour", "detour-withdrawn", 0)
        original = self.run_step(2)["options"][0]
        approved = self.run_step(11)
        self.assertEqual(approved["option"]["evidence"], original["evidence"])
        with self.app.storage.connection() as db:
            stored = json.loads(db.execute(
                "SELECT options FROM business_plans WHERE plan_id=?", ("sixty-word-match",)).fetchone()[0])
        self.assertEqual([option["id"] for option in stored], [SOMALI, ENGLISH])

    def test_both_layouts_gone_stops_signing_and_plan_stays_readable(self):
        self.start_with_two_open_layouts()
        self.withdraw("detour", "detour-withdrawn", 0)
        self.withdraw("bus-change", "bus-change-withdrawn", 0)
        for option in (SOMALI, ENGLISH):
            check = self.app.dispatch("recheck-proposal", {
                "plan_id": "sixty-word-match", "option_id": option, "known_at": 1796680085})[0]
            self.assertEqual(check["validity"], "no_longer_recommended")
        for step in (self.steps[9], self.steps[11]):
            with self.assertRaises(ServiceError) as failure:
                self.app.dispatch(step.action, step.data)
            self.assertEqual(failure.exception.status, 409)
        proposal = self.run_step(12)
        self.assertEqual(proposal["status"], "recommendations")
        self.assertEqual([option["id"] for option in proposal["options"]], [SOMALI, ENGLISH])

    def test_signed_issue_slot_blocks_a_new_competing_layout(self):
        self.start_with_two_open_layouts()
        self.assertEqual(self.run_step(11)["state"], "approved")
        rival = Step("balance-newsletter-editions", self.plan | {
            "plan_id": "rival-match", "known_at": 1796680110}, {"status": "no_match"})
        result = self.app.dispatch(rival.action, rival.data)[0]
        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["omissions"]["january-round"], "issue_already_assigned")
