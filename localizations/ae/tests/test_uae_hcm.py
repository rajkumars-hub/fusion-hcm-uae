"""Tests for the UAE localization engine. Run: python3 -m unittest discover localizations/ae/tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import uae_hcm as ae  # noqa: E402


def profile(**extra):
    base = {"prefix": "T", "ldg_name": "T LDG",
            "legal_employers": [{"name": "Dubai Co", "emirate": "Dubai"},
                                {"name": "AD Co", "emirate": "abu dhabi"},
                                {"name": "Shj Gov", "emirate": "Sharjah", "sector": "Government"}]}
    base.update(extra)
    return ae.complete_profile(base)


class RepositoryIntegrity(unittest.TestCase):
    def test_layer_validates_against_upstream(self):
        self.assertEqual(ae.validate_repo(), [])


class Profile(unittest.TestCase):
    def test_fund_is_derived_from_emirate_and_sector(self):
        funds = {e["name"]: e["social_insurance_fund_code"] for e in profile()["legal_employers"]}
        self.assertEqual(funds, {"Dubai Co": "GPSSA", "AD Co": "ADRPBF", "Shj Gov": "SSSF"})

    def test_defaults_fill_everything(self):
        p = profile()
        self.assertEqual(p["setup_effective_date"], "1951-01-01")
        self.assertTrue(p["payroll_in_scope"])
        self.assertEqual(p["country_extension"], "Payroll")

    def test_unknown_emirate_is_rejected(self):
        with self.assertRaises(ae.UaeError):
            profile(legal_employers=[{"name": "X", "emirate": "Doha"}])


class Planning(unittest.TestCase):
    packs = ae.load_packs()

    def plan(self, request, prof=None, done=()):
        return ae.build_plan(request, prof or profile(), self.packs, set(done))

    def test_annual_leave_request_is_ready_without_questions(self):
        plan = self.plan("create annual leave absence setup")
        self.assertTrue(plan["ready"], plan["open_inputs"] + plan["statutory_blockers"])
        names = [s["name"] for s in plan["steps"]]
        self.assertIn("T Annual Leave", names)

    def test_element_and_rate_come_before_the_plan(self):
        steps = self.plan("annual leave")["steps"]
        pos = {(s["object"], s["name"]): s["sequence"] for s in steps}
        self.assertLess(pos[("RateDefinitionV2", "T Basic Daily Rate")], pos[("absencePlans", "T Annual Leave")])
        self.assertLess(pos[("Elements", "T Annual Leave")], pos[("absencePlans", "T Annual Leave")])
        self.assertLess(pos[("absencePlans", "T Annual Leave")], pos[("absenceTypes", "T Annual Leave")])

    def test_below_statute_is_blocked(self):
        prof = profile(overrides={"ae.absence.annual-leave": {"annual_entitlement_days": 25}})
        plan = self.plan("annual leave", prof)
        self.assertFalse(plan["ready"])
        self.assertTrue(any("AL-01" in b for b in plan["statutory_blockers"]))

    def test_more_generous_than_statute_is_allowed(self):
        prof = profile(overrides={"ae.absence.annual-leave": {"annual_entitlement_days": 35}})
        self.assertTrue(self.plan("annual leave", prof)["ready"])

    def test_sick_bands_follow_article_31(self):
        plan = self.plan("sick leave")
        bands = [v["value"] for s in plan["steps"] for v in s["values"] if v["label"] == "Entitlement Bands"]
        self.assertEqual(bands, ["Band 1: 15 days at 100%; Band 2: 30 days at 50%; Band 3: 45 days at 0%"])

    def test_no_payroll_drops_payroll_steps(self):
        plan = self.plan("sick leave", profile(payroll_in_scope=False))
        self.assertFalse([s for s in plan["steps"] if s["object"] in ("Elements", "CalculationCard", "RateDefinitionV2")])
        self.assertTrue(plan["ready"])

    def test_done_prerequisites_are_skipped(self):
        plan = self.plan("annual leave", done={"ae.foundation.enterprise"})
        self.assertFalse([s for s in plan["steps"] if s["pack_id"] == "ae.foundation.enterprise"])

    def test_broad_requests(self):
        absence = {p["pack_id"] for p in self.plan("set up all absence policies")["packs"]}
        self.assertTrue({"ae.absence.annual-leave", "ae.absence.sick-leave", "ae.absence.maternity-leave"} <= absence)
        full = {p["pack_id"] for p in self.plan("full UAE setup")["packs"]}
        self.assertEqual(full, set(self.packs))

    def test_unknown_request_gives_guidance(self):
        with self.assertRaises(ae.UaeError):
            self.plan("configure procurement approvals")

    def test_every_value_is_sourced(self):
        for s in self.plan("full uae setup")["steps"]:
            for v in s["values"]:
                self.assertIn(v["decided_by"], ae.SOURCE_LABELS.values())


class Cli(unittest.TestCase):
    def test_init_plan_and_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(ae.main(["init-profile", "--project", tmp, "--employer", "Co|Dubai"]), 0)
            self.assertEqual(ae.main(["plan", "maternity leave", "--project", tmp]), 0)
            out = Path(tmp) / "artifacts/localizations/ae/maternity-leave/current"
            plan = json.loads((out / "setup-plan.json").read_text())
            self.assertTrue(plan["ready"])
            self.assertIn("Policy-to-configuration traceability", (out / "policy-traceability.md").read_text())

    def test_profile_never_stores_secrets_keys(self):
        template = json.loads(ae.PROFILE_TEMPLATE.read_text())
        self.assertFalse([k for k in template if any(w in k.lower() for w in ("password", "secret", "token", "iban"))])


if __name__ == "__main__":
    unittest.main()
