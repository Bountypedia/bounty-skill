# -*- coding: utf-8 -*-
"""Offline tests for skills/bounty-grade/scripts/grade.py.

Run from the repository root:
    python -m unittest discover -s tests -p "test_grade.py" -v

Every expected number below was worked out by hand; the arithmetic is written
in the comment next to it. The reference tables are read from frozen copies in
tests/fixtures/grade/ (see ABOUT.txt there), not from the live skill folder.
"""
import argparse
import ast
import contextlib
import datetime
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "skills" / "bounty-grade" / "scripts" / "grade.py"
SKILL_DIR = ROOT / "skills" / "bounty-grade"
FIX = ROOT / "tests" / "fixtures" / "grade"

_spec = importlib.util.spec_from_file_location("bounty_grade_tool", str(TOOL))
grade = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(grade)

with (FIX / "graders.json").open("r", encoding="utf-8") as _fh:
    GRADERS = json.load(_fh)
with (FIX / "centering.json").open("r", encoding="utf-8") as _fh:
    CENTERING = json.load(_fh)

PSA = GRADERS["graders"]["psa"]
CGC = GRADERS["graders"]["cgc"]
BGS = GRADERS["graders"]["bgs"]
TAG = GRADERS["graders"]["tag"]


def cents(x):
    return x.quantize(D("0.01"), rounding=grade.ROUND_HALF_UP)


def run(argv):
    """Run the CLI in-process. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = grade.main(list(argv) + ["--refs", str(FIX), "--today", "2026-12-21"])
        except SystemExit as exc:      # argparse errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def psa_model(raw, outcomes, tier="value", sell="0.1325", ship="25", declared=None):
    """Model on the PSA fixture table with the upcharge rule, like the CLI builds it."""
    t = grade.get_tier(PSA, tier)
    floor = D(raw) if declared is None else D(declared)

    def fee_fn(value):
        return grade.fee_for_value(PSA, t, max(value, floor))

    outs = [{"key": k, "label": "PSA " + k, "p": D(p), "v": D(v)} for k, p, v in outcomes]
    return grade.Model(D(raw), outs, fee_fn, D(sell), D(ship))


class ExpectedValue(unittest.TestCase):

    def test_two_outcomes_by_hand(self):
        # raw 100, 10 sells 300 (50%), 9 sells 110 (50%), PSA Value 39.99,
        # selling fee 10%, shipping 10.
        #   keep(10) = 300 - 30.00 - 39.99 - 10 = 220.01
        #   keep(9)  = 110 - 11.00 - 39.99 - 10 =  49.01
        #   EV       = 0.5 x 220.01 + 0.5 x 49.01 = 134.51
        #   raw now  = 100 - 10 = 90.00 ; difference = 44.51
        m = psa_model("100", [("10", "0.5", "300"), ("9", "0.5", "110")], sell="0.10", ship="10")
        rows = m.rows()
        self.assertEqual(rows[0]["net"], D("220.01"))
        self.assertEqual(rows[1]["net"], D("49.01"))
        self.assertEqual(rows[0]["sell_fee"], D("30.00"))
        self.assertEqual(rows[0]["grading_fee"], D("39.99"))
        self.assertEqual(m.ev(), D("134.51"))
        self.assertEqual(m.raw_net(), D("90.00"))
        self.assertEqual(m.edge(), D("44.51"))
        # a raw sale that keeps 134.51 after a 10% fee: 134.51 / 0.9 = 149.4555...
        self.assertEqual(cents(m.raw_matching_grading()), D("149.46"))

    def test_spec_example_with_upcharges(self):
        # raw 800; PSA 10 16,200 (55%); PSA 9 2,500 (35%); PSA 8 900 (10%);
        # tier Value, fee 13.25%, shipping 25. Declared value = raw = 800.
        #   fee(10): 16,200 is above every cap -> Premier 599 (floor)
        #   fee(9):  2,500 -> Express 199 ; fee(8): 900 -> Standard 59.99
        #   keep(10) = 16200 x 0.8675 - 599   - 25 = 13,429.50
        #   keep(9)  =  2500 x 0.8675 - 199   - 25 =  1,944.75
        #   keep(8)  =   900 x 0.8675 - 59.99 - 25 =    695.76
        #   EV = 7386.225 + 680.6625 + 69.576 = 8,136.4635 ; raw now = 694.00
        m = psa_model("800", [("10", "0.55", "16200"), ("9", "0.35", "2500"), ("8", "0.10", "900")])
        rows = m.rows()
        self.assertEqual([r["grading_fee"] for r in rows], [D("599"), D("199"), D("59.99")])
        self.assertEqual([r["flag"] for r in rows], ["above-all-caps", "upcharge", "upcharge"])
        self.assertEqual([r["tier"]["id"] for r in rows], ["premier", "express", "standard"])
        self.assertEqual([cents(r["net"]) for r in rows], [D("13429.50"), D("1944.75"), D("695.76")])
        self.assertEqual(m.ev(), D("8136.4635"))
        self.assertEqual(m.raw_net(), D("694.0000"))
        self.assertEqual(cents(m.edge()), D("7442.46"))

    def test_remainder_goes_to_lower_grade(self):
        # raw 200; 10 at 600 (30%); 9 at 220 (50%); the other 20% at 200.
        # PSA Value 39.99, fee 13.25%, shipping 25 (fees + shipping = 64.99).
        # A 10 at 600 is above the 500 cap of Value, so that outcome pays Standard, 59.99.
        #   keep(10)  = 520.50 - 59.99 - 25 = 435.51
        #   keep(9)   = 190.85 - 39.99 - 25 = 125.86
        #   keep(low) = 173.50 - 39.99 - 25 = 108.51
        #   EV = 130.653 + 62.930 + 21.702 = 215.285 ; raw now = 173.50
        m = psa_model("200", [("10", "0.30", "600"), ("9", "0.50", "220"), ("low", "0.20", "200")])
        self.assertEqual([cents(r["net"]) for r in m.rows()], [D("435.51"), D("125.86"), D("108.51")])
        self.assertEqual(m.rows()[0]["flag"], "upcharge")
        self.assertEqual(m.ev(), D("215.285"))
        self.assertEqual(m.edge(), D("41.785"))

    def test_selling_fee_with_threshold(self):
        # eBay US shape: 13.25% up to 7,500, 2.35% above.
        #   fee(16,200) = 7500 x 0.1325 + 8700 x 0.0235 = 993.75 + 204.45 = 1,198.20
        over = (D("7500"), D("0.0235"))
        self.assertEqual(grade.sale_fee(D("16200"), D("0.1325"), over), D("1198.2000"))
        self.assertEqual(grade.sale_fee(D("5000"), D("0.1325"), over), D("662.5000"))
        self.assertEqual(grade.sale_fee(D("0"), D("0.1325"), over), D("0"))
        # and back: the sale price that leaves 15,001.80 after that fee is 16,200
        self.assertEqual(cents(grade.gross_for_net(D("15001.80"), D("0.1325"), over)), D("16200.00"))
        self.assertEqual(cents(grade.gross_for_net(D("86.75"), D("0.1325"))), D("100.00"))

    def test_no_upcharge_option_and_own_fee(self):
        code, out, _ = run(["ev", "--raw", "800", "--p10", "0.55", "--v10", "16200", "--p9", "0.35",
                            "--v9", "2500", "--p8", "0.10", "--v8", "900", "--grader", "psa",
                            "--tier", "value", "--no-upcharge", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        # flat 39.99 on every outcome: keep(10) = 14,053.50 - 39.99 - 25 = 13,988.51
        self.assertEqual(res["outcomes"][0]["keep"], "13988.51")
        self.assertEqual(res["outcomes"][0]["fee_flag"], "flat")
        # the check still reports the tier really required
        self.assertFalse(res["declared_value_check"]["tier_covers_declared"])
        self.assertEqual(res["declared_value_check"]["required_for_declared"], "standard")
        code, out, _ = run(["ev", "--raw", "100", "--p10", "0.5", "--v10", "300", "--p9", "0.5",
                            "--v9", "110", "--fee", "20", "--sell-fee", "0.10", "--ship", "10", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        # own fee 20: keep(10) = 270 - 20 - 10 = 240 ; keep(9) = 99 - 30 = 69 ; EV = 154.50
        self.assertEqual(res["expected_value_grading"], "154.50")
        self.assertEqual(res["declared_value_check"], {"checked": False})


class BreakEven(unittest.TestCase):

    def test_gem_rate_needed_two_outcomes(self):
        # same card as test_two_outcomes_by_hand:
        #   p* = (raw now - keep(9)) / (keep(10) - keep(9)) = (90 - 49.01) / 171 = 0.239707...
        m = psa_model("100", [("10", "0.5", "300"), ("9", "0.5", "110")], sell="0.10", ship="10")
        be = m.breakeven_p10()
        self.assertEqual(be["kind"], "solved")
        self.assertEqual(be["p"], D("40.99") / D("171"))
        self.assertEqual(be["p"].quantize(D("0.0001")), D("0.2397"))
        # at that chance the difference is zero
        self.assertLess(abs(m.edge(m.probs_with_p10(be["p"]))), D("0.0000001"))

    def test_gem_rate_needed_keeps_the_split_of_the_misses(self):
        # card of test_remainder_goes_to_lower_grade. Misses: 9 and lower in 5:2.
        #   N  = (0.5 x 125.86 + 0.2 x 108.51) / 0.7 = 84.632 / 0.7 = 120.902857...
        #   p* = (173.50 - N) / (435.51 - N) = 52.597142... / 314.607142... = 0.16718...
        m = psa_model("200", [("10", "0.30", "600"), ("9", "0.50", "220"), ("low", "0.20", "200")])
        be = m.breakeven_p10()
        n = D("84.632") / D("0.7")
        self.assertEqual(be["kind"], "solved")
        self.assertLess(abs(be["p"] - (D("173.5") - n) / (D("435.51") - n)), D("1e-20"))
        self.assertEqual(be["p"].quantize(D("0.001")), D("0.167"))
        probs = m.probs_with_p10(D("0.44"))
        self.assertEqual(probs[0], D("0.44"))
        self.assertEqual(sum(probs), D("1"))
        self.assertEqual((probs[1] / probs[2]).quantize(D("0.0001")), D("2.5000"))

    def test_cheap_card_needs_a_high_gem_rate(self):
        # raw 60, 10 at 140, 9 at 55, PSA Value, fee 13.25%, shipping 8.
        #   keep(10) = 121.45 - 47.99 = 73.46 ; keep(9) = 47.7125 - 47.99 = -0.2775
        #   raw now = 52.05 ; p* = 52.3275 / 73.7375 = 0.70965...
        m = psa_model("60", [("10", "0", "140"), ("9", "1", "55")], ship="8")
        be = m.breakeven_p10()
        self.assertEqual(be["net10"], D("73.4600"))
        self.assertEqual(be["miss_net"], D("-0.2775"))
        self.assertEqual(be["p"].quantize(D("0.0001")), D("0.7096"))

    def test_never_and_always(self):
        # even a certain 10 loses: keep(10) = 110 x 0.8675 - 64.99 = 30.435 < raw now 86.75
        m = psa_model("100", [("10", "0.9", "110"), ("9", "0.1", "90")])
        self.assertEqual(m.breakeven_p10()["kind"], "never")
        # a miss already beats raw (spec example: a 9 keeps 1,944.75, raw keeps 694)
        m = psa_model("800", [("10", "0.55", "16200"), ("9", "0.45", "2500")])
        self.assertEqual(m.breakeven_p10()["kind"], "always")

    def test_minimum_price_of_a_ten(self):
        # card of test_two_outcomes_by_hand, at 50/50:
        #   keep(10) must reach (90 - 0.5 x 49.01) / 0.5 = 130.99
        #   price x 0.9 = 130.99 + 39.99 + 10 = 180.98 -> price = 201.0888... -> 201.09
        m = psa_model("100", [("10", "0.5", "300"), ("9", "0.5", "110")], sell="0.10", ship="10")
        caps = [grade.tier_cap(t) for t in PSA["tiers"]]
        res = m.min_v10(caps)
        self.assertEqual(res["kind"], "solved")
        self.assertEqual(res["v"], D("201.09"))
        # at 90% / 10% on the losing card:
        #   rest = 0.1 x (90 x 0.8675 - 64.99) = 1.3085 ; target = (86.75 - 1.3085) / 0.9 = 94.935
        #   price = (94.935 + 64.99) / 0.8675 = 184.3515... -> 184.36
        m = psa_model("100", [("10", "0.9", "110"), ("9", "0.1", "90")])
        self.assertEqual(m.min_v10(caps)["v"], D("184.36"))

    def test_minimum_price_steps_over_a_cap(self):
        # raw 410, 9 at 380, 50/50, no selling fee, no shipping, PSA Value (cap 500).
        #   keep(9) = 380 - 39.99 = 340.01 ; target = (410 - 170.005) / 0.5 = 479.99
        #   in the Value band: price = 479.99 + 39.99 = 519.98, which is above the 500 cap
        #   in the Standard band (59.99): price = 479.99 + 59.99 = 539.98
        m = psa_model("410", [("10", "0.5", "600"), ("9", "0.5", "380")], sell="0", ship="0")
        caps = [grade.tier_cap(t) for t in PSA["tiers"]]
        self.assertEqual(m.min_v10(caps)["v"], D("539.98"))
        # with raw 400 the answer stays under the cap: 459.99 + 39.99 = 499.98
        m = psa_model("400", [("10", "0.5", "600"), ("9", "0.5", "380")], sell="0", ship="0")
        self.assertEqual(m.min_v10(caps)["v"], D("499.98"))

    def test_price_fall_tolerated(self):
        # no fees at all, own flat fee 0: raw 100, 10 at 200 (50%), 9 at 100 (50%).
        #   EV = 150 x (1 - h) ; equals raw 100 when h = 1/3
        outs = [{"key": "10", "label": "10", "p": D("0.5"), "v": D("200")},
                {"key": "9", "label": "9", "p": D("0.5"), "v": D("100")}]
        m = grade.Model(D("100"), outs, lambda v: (D("0"), None, "override"), D("0"), D("0"))
        self.assertEqual(m.price_drop_tolerance().quantize(D("0.0001")), D("0.3333"))
        # no positive difference, no tolerance
        m = grade.Model(D("200"), outs, lambda v: (D("0"), None, "override"), D("0"), D("0"))
        self.assertIsNone(m.price_drop_tolerance())

    def test_breakeven_command(self):
        code, out, _ = run(["breakeven", "--raw", "60", "--v10", "140", "--v9", "55",
                            "--grader", "psa", "--tier", "value", "--ship", "8", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["gem_rate_needed"], {"kind": "solved", "p": "0.7096"})
        self.assertEqual(res["raw_now_after_fee"], "52.05")
        self.assertEqual(res["keep_if_10"], "73.46")
        # ladder at 80%: 0.8 x 73.46 + 0.2 x (-0.2775) - 52.05 = 6.6625 -> 6.66
        self.assertEqual(res["ladder"][7]["difference"], "6.66")
        code, out, _ = run(["breakeven", "--raw", "800", "--v10", "16200", "--v9", "2500",
                            "--grader", "psa", "--tier", "value"])
        self.assertEqual(code, 0)
        self.assertIn("GEM RATE NEEDED", out)
        self.assertIn("none (a miss already keeps as much as selling raw)", out)
        self.assertIn("NOT ENOUGH", out)


class Verdict(unittest.TestCase):

    def card(self, p10):
        # the cheap card: keep(10) 73.46, keep(9) -0.2775, raw now 52.05, p* 0.7096
        p10 = D(p10)
        return psa_model("60", [("10", str(p10), "140"), ("9", str(1 - p10), "55")], ship="8")

    def decide(self, m):
        return grade.decide(m.edge(), m.raw_net(), m.breakeven_p10(), m.outcomes[0]["p"])

    def test_sell_raw(self):
        # 50%: EV = 36.59125 ; difference -15.45875 ; band = 10% x 52.05 = 5.205
        m = self.card("0.5")
        self.assertEqual(m.edge(), D("-15.45875"))
        v = self.decide(m)
        self.assertEqual(v["verdict"], "sell raw")
        self.assertEqual(v["band"], D("5.20500"))

    def test_too_close_inside_the_band(self):
        # 75%: EV = 55.095 - 0.069375 = 55.025625 ; difference +2.975625 < 5.205
        m = self.card("0.75")
        self.assertEqual(m.edge(), D("2.975625"))
        self.assertEqual(self.decide(m)["verdict"], "too close to call")
        # 68%: difference = 0.68 x 73.46 - 0.32 x 0.2775 - 52.05 = -2.186 : still inside
        self.assertEqual(self.decide(self.card("0.68"))["verdict"], "too close to call")

    def test_too_close_when_the_cushion_is_thin(self):
        # 79%: difference = 58.0334 - 0.058275 - 52.05 = +5.925125 (above the band)
        # but 0.79 - 0.7096 = 8 points above break-even, under the 10 required
        m = self.card("0.79")
        self.assertEqual(m.edge(), D("5.925125"))
        v = self.decide(m)
        self.assertEqual(v["verdict"], "too close to call")
        self.assertIn("points above break-even", v["reason"])

    def test_grade(self):
        # 85%: difference = 62.441 - 0.041625 - 52.05 = +10.349375 ; cushion 14 points
        m = self.card("0.85")
        self.assertEqual(m.edge(), D("10.349375"))
        self.assertEqual(self.decide(m)["verdict"], "grade")

    def test_a_certain_ten_that_loses_is_sell_raw(self):
        m = psa_model("100", [("10", "1", "110"), ("9", "0", "90")])
        self.assertEqual(self.decide(m)["verdict"], "sell raw")

    def test_cli_verdict_and_inputs(self):
        code, out, _ = run(["ev", "--raw", "800", "--p10", "0.55", "--v10", "16200", "--p9", "0.35",
                            "--v9", "2500", "--p8", "0.10", "--v8", "900", "--grader", "psa",
                            "--tier", "value", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["verdict"], "grade")
        self.assertEqual(res["expected_value_grading"], "8136.46")
        self.assertEqual(res["raw_now_after_fee"], "694.00")
        self.assertEqual(res["difference"], "7442.46")
        self.assertEqual(res["breakeven_chance_of_10"]["kind"], "always")
        self.assertEqual(res["min_price_of_10"]["kind"], "always")
        # Value does not cover 800: Standard is used, 70 bd x 7/5 + 14 days = 112 days = 3.7 months
        self.assertEqual(res["lockup_months"], "3.7")
        origins = dict((i["name"], i["origin"]) for i in res["inputs"])
        self.assertTrue(origins["raw price"].startswith("user-supplied"))
        self.assertTrue(origins["selling fee, graded sale"].startswith("default"))
        self.assertTrue(origins["shipping and insurance"].startswith("default"))
        self.assertEqual(origins["grading tier"], "user-supplied")
        self.assertIn("third-party", origins["tier price"])
        self.assertIn("2026-12-21", origins["tier price"])
        self.assertTrue(any("wide gap" in w for w in res["warnings"]))
        self.assertTrue(any("floor" in w for w in res["warnings"]))

    def test_cli_text_report(self):
        code, out, _ = run(["ev", "--raw", "60", "--p10", "0.5", "--v10", "140", "--p9", "0.5",
                            "--v9", "55", "--grader", "psa", "--tier", "value", "--ship", "8",
                            "--n10", "2", "--n-raw", "9", "--months", "4"])
        self.assertEqual(code, 0)
        self.assertIn("VERDICT: sell raw", out)
        self.assertIn("-15.46 USD", out)
        self.assertIn("Chance of a 10 needed: 71.0%", out)
        self.assertIn("About 4 months", out)
        self.assertIn("Thin sample: the PSA 10 price rests on 2 sales", out)
        self.assertIn("Only the grading company grades", out)
        self.assertIn("user-supplied", out)

    def test_input_errors(self):
        base = ["ev", "--raw", "100", "--v10", "300", "--v9", "110"]
        code, _, err = run(base + ["--p10", "0.7", "--p9", "0.5", "--grader", "psa"])
        self.assertEqual(code, 2)
        self.assertIn("above 100%", err)
        code, _, err = run(base + ["--p10", "0.5", "--p9", "0.5"])
        self.assertEqual(code, 2)
        self.assertIn("--grader", err)
        code, _, err = run(base + ["--p10", "0.5", "--p9", "0.4", "--p8", "0.1", "--grader", "psa"])
        self.assertEqual(code, 2)
        self.assertIn("--p8 and --v8", err)
        code, _, err = run(base + ["--p10", "0.5", "--p9", "0.5", "--grader", "psa", "--tier", "gold"])
        self.assertEqual(code, 2)
        self.assertIn("unknown tier", err)
        # yen grader without a shipping figure: the 25 USD default must not be used
        code, _, err = run(base + ["--p10", "0.5", "--p9", "0.5", "--grader", "ars"])
        self.assertEqual(code, 2)
        self.assertIn("--ship is required", err)

    def test_percent_inputs(self):
        self.assertEqual(grade.prob("55%", "p"), D("0.55"))
        self.assertEqual(grade.prob("55", "p"), D("0.55"))
        self.assertEqual(grade.prob("0.55", "p"), D("0.55"))
        self.assertEqual(grade.rate("13.25", "r"), D("0.1325"))
        self.assertEqual(grade.dec("$1,250.50", "x"), D("1250.50"))
        with self.assertRaises(grade.GradeError):
            grade.prob("140", "p")


class Tiers(unittest.TestCase):

    def pick(self, grader, value):
        t = grade.required_tier(grader, D(value))["tier"]
        return t["id"] if t else None

    def test_psa_tier_by_declared_value(self):
        self.assertEqual(self.pick(PSA, "1"), "value")
        self.assertEqual(self.pick(PSA, "500"), "value")
        self.assertEqual(self.pick(PSA, "500.01"), "standard")
        self.assertEqual(self.pick(PSA, "1000"), "standard")
        self.assertEqual(self.pick(PSA, "1500"), "priority")
        self.assertEqual(self.pick(PSA, "2500"), "express")
        self.assertEqual(self.pick(PSA, "2500.01"), "super-express")
        self.assertEqual(self.pick(PSA, "10000"), "premier")
        res = grade.required_tier(PSA, D("10000.01"))
        self.assertIsNone(res["tier"])
        self.assertEqual(res["top"]["id"], "premier")

    def test_tiers_with_conditions_are_offered_not_picked(self):
        # PSA Bulk (membership, 15 cards) is cheaper than Value but never picked by itself
        res = grade.required_tier(PSA, D("400"))
        self.assertEqual(res["tier"]["id"], "value")
        self.assertEqual([t["id"] for t in res["restricted"]], ["bulk"])
        self.assertEqual(self.pick(CGC, "400"), "economy")       # Bulk needs 25 cards
        self.assertEqual(self.pick(CGC, "2500"), "standard")
        self.assertEqual(self.pick(CGC, "50000"), "walkthrough")
        self.assertEqual(self.pick(TAG, "400"), "standard")      # Value cap 250, Base needs 5 cards
        self.assertFalse(grade.required_tier(BGS, D("400"))["has_caps"])

    def test_fee_for_value(self):
        value_tier = grade.get_tier(PSA, "value")
        fee, tier, flag = grade.fee_for_value(PSA, value_tier, D("450"))
        self.assertEqual((fee, tier["id"], flag), (D("39.99"), "value", "base"))
        fee, tier, flag = grade.fee_for_value(PSA, value_tier, D("900"))
        self.assertEqual((fee, tier["id"], flag), (D("59.99"), "standard", "upcharge"))
        fee, tier, flag = grade.fee_for_value(PSA, grade.get_tier(PSA, "bulk"), D("2000"))
        self.assertEqual((fee, tier["id"], flag), (D("199"), "express", "upcharge"))
        fee, tier, flag = grade.fee_for_value(PSA, value_tier, D("20000"))
        self.assertEqual((fee, tier["id"], flag), (D("599"), "premier", "above-all-caps"))
        # a tier that is already higher than needed keeps its own price
        fee, tier, flag = grade.fee_for_value(PSA, grade.get_tier(PSA, "express"), D("100"))
        self.assertEqual((fee, flag), (D("199"), "base"))
        # no cap on file: nothing can be checked
        fee, tier, flag = grade.fee_for_value(BGS, grade.get_tier(BGS, "base"), D("99999"))
        self.assertEqual((fee, flag), (D("14.95"), "cap-unknown"))

    def test_tier_lookup(self):
        self.assertEqual(grade.get_tier(PSA, "Super Express")["id"], "super-express")
        self.assertEqual(grade.get_grader(GRADERS, "PSA")[0], "psa")
        with self.assertRaises(grade.GradeError):
            grade.get_grader(GRADERS, "sgc")

    def test_lockup(self):
        # PSA Value 75-85 business days: 85 x 7 / 5 = 119 days + 14 in the post = 133 days
        # 133 / 30.44 = 4.369... months
        months = grade.lockup_months(grade.get_tier(PSA, "value"), 14)
        self.assertEqual(months.quantize(D("0.01")), D("4.37"))
        self.assertIsNone(grade.lockup_months(GRADERS["graders"]["ars"]["tiers"][0], 14))

    def test_tiers_command_and_stale_warning(self):
        code, out, _ = run(["tiers", "--grader", "psa", "--value", "1500", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        psa = res["graders"][0]
        self.assertEqual(psa["required_for_value"]["tier"], "priority")
        self.assertEqual(len(psa["tiers"]), 7)
        self.assertFalse(res["any_stale"])
        self.assertTrue(all(t["source"].startswith("https://") for t in psa["tiers"]))
        self.assertTrue(all(t["status"] in ("primary", "third-party") for t in psa["tiers"]))
        self.assertEqual(psa["tiers"][0]["age_days"], 0)
        # 31 days later the rows are stale (limit 30 days); 30 days later they are not
        out_io = io.StringIO()
        with contextlib.redirect_stdout(out_io):
            grade.main(["tiers", "--refs", str(FIX), "--today", "2027-01-21"])
        self.assertIn("STALE", out_io.getvalue())
        out_io = io.StringIO()
        with contextlib.redirect_stdout(out_io):
            grade.main(["tiers", "--refs", str(FIX), "--today", "2027-01-20"])
        self.assertNotIn("STALE:", out_io.getvalue())
        self.assertIsNotNone(grade.stale_line("2026-12-21", datetime.date(2027, 1, 21), 30, "x"))
        self.assertIsNone(grade.stale_line("2026-12-21", datetime.date(2027, 1, 20), 30, "x"))

    def test_stale_row_warns_in_ev(self):
        out_io = io.StringIO()
        with contextlib.redirect_stdout(out_io):
            grade.main(["ev", "--raw", "100", "--p10", "0.5", "--v10", "300", "--p9", "0.5", "--v9", "110",
                        "--grader", "cgc", "--refs", str(FIX), "--today", "2027-03-01"])
        self.assertIn("STALE: the CGC Economy row was checked on 2026-12-21, 70 days ago", out_io.getvalue())


class Centering(unittest.TestCase):

    def cap(self, gid, front, back=None, tol="0.5"):
        f = grade.side_ratios(*[D(x) for x in front])
        b = grade.side_ratios(*[D(x) for x in back]) if back else None
        res = grade.centering_cap(CENTERING["graders"][gid], f, b, D(tol))
        return res["grade"]["grade"] if res["grade"] else None

    def test_ratios(self):
        # left 2.1, right 1.8 -> 2.1 / 3.9 = 53.846...% ; top 2.6, bottom 2.4 -> 2.6 / 5.0 = 52%
        s = grade.side_ratios(D("2.1"), D("1.8"), D("2.6"), D("2.4"))
        self.assertEqual(s["left_right"], D("210") / D("3.9"))
        self.assertEqual(s["top_bottom"], D("52"))
        self.assertEqual(s["worst"].quantize(D("0.01")), D("53.85"))
        self.assertEqual(s["best"], D("52"))
        self.assertEqual((s["wider_lr"], s["wider_tb"]), ("left", "top"))
        self.assertEqual(grade.ratio_text(s["worst"]), "53.8/46.2")
        # units cancel out: millimetres or pixels give the same ratios
        px = grade.side_ratios(D("21"), D("18"), D("26"), D("24"))
        self.assertEqual(px["worst"], s["worst"])
        # 60/40 exactly, and a perfectly even side
        self.assertEqual(grade.side_ratios(D("6"), D("4"), D("5"), D("5"))["worst"], D("60"))
        even = grade.side_ratios(D("3"), D("3"), D("4"), D("4"))
        self.assertEqual((even["worst"], even["wider_lr"]), (D("50"), "even"))
        with self.assertRaises(grade.GradeError):
            grade.side_ratios(D("0"), D("0"), D("1"), D("1"))

    def test_measuring_error_range(self):
        # +/-0.1 on each border: worse axis between 2.0/3.9 = 51.28% and 2.2/3.9 = 56.41%
        s = grade.side_ratios(D("2.1"), D("1.8"), D("2.6"), D("2.4"), D("0.1"))
        self.assertEqual(s["worst_lo"].quantize(D("0.01")), D("51.28"))
        self.assertEqual(s["worst_hi"].quantize(D("0.01")), D("56.41"))

    def test_highest_grade_per_grader(self):
        front = ("2.1", "1.8", "2.6", "2.4")     # 53.8/46.2 and 52/48
        back = ("2.9", "1.6", "2.3", "2.2")      # 64.4/35.6 and 51.1/48.9
        self.assertEqual(self.cap("psa", front, back), "10")            # 55/45 front, 75/25 back
        self.assertEqual(self.cap("cgc", front, back), "Gem Mint 10")   # Pristine needs 50/50
        self.assertEqual(self.cap("bgs", front, back), "9")             # 9.5 needs 50/50 one way, back 60/40
        self.assertEqual(self.cap("tag", front, back), "Gem Mint 10")   # back 64.4 inside 65/35
        # front exactly 60/40, back not measured
        front = ("6", "4", "5", "5")
        self.assertEqual(self.cap("psa", front), "9")
        self.assertEqual(self.cap("cgc", front), "9")
        self.assertEqual(self.cap("bgs", front), "8")                   # 9 needs 55/45 both ways
        self.assertEqual(self.cap("tag", front), "9")
        # a bad back pulls a clean front down: back 80/20 -> PSA 9 (90/10), not 10 (75/25)
        self.assertEqual(self.cap("psa", ("5", "5", "5", "5"), ("8", "2", "5", "5")), "9")
        # worse than every limit on file
        self.assertIsNone(self.cap("psa", ("19", "1", "5", "5")))

    def test_bgs_two_axis_rule(self):
        # 9.5 = "50/50 one way, 55/45 the other"
        self.assertEqual(self.cap("bgs", ("5", "5", "55", "45")), "9.5")
        self.assertEqual(self.cap("bgs", ("5", "5", "5", "5")), "10")
        self.assertEqual(self.cap("bgs", ("52", "48", "55", "45")), "9")

    def test_half_point_tolerance(self):
        # 55.4/44.6 reads as 55/45, 55.5/44.5 does not
        self.assertEqual(self.cap("psa", ("554", "446", "500", "500")), "10")
        self.assertEqual(self.cap("psa", ("555", "445", "500", "500")), "9")
        # with no tolerance 55.4 fails the 55 limit
        self.assertEqual(self.cap("psa", ("554", "446", "500", "500"), tol="0"), "9")
        # 50.4/49.6 reads as 50/50 for CGC Pristine
        self.assertEqual(self.cap("cgc", ("504", "496", "500", "500")), "Pristine 10")

    def test_centering_command(self):
        code, out, _ = run(["centering", "--front", "2.1", "1.8", "2.6", "2.4",
                            "--back", "2.9", "1.6", "2.3", "2.2", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        caps = dict((g["grader"], g["highest_grade_allowed"]) for g in res["graders"])
        self.assertEqual(caps, {"psa": "10", "cgc": "Gem Mint 10", "bgs": "9", "tag": "Gem Mint 10"})
        self.assertEqual(res["front"]["worst"], "53.85")
        self.assertIn("adapted from Jakeschincariol/card-skill, MIT", res["attribution"])
        status = dict((g["grader"], g["status"]) for g in res["graders"])
        self.assertEqual(status["cgc"], "primary")
        self.assertEqual(status["psa"], "third-party")
        code, out, _ = run(["centering", "--front", "6", "4", "5", "5"])
        self.assertEqual(code, 0)
        self.assertIn("PSA 9 Mint", out)
        self.assertIn("not measured", out)
        self.assertIn("sports and non-sports cards only", out)
        self.assertIn("Only the grader grades", out)


class Population(unittest.TestCase):

    def test_gem_rate(self):
        # 4,421 tens out of 5,177 graded = 85.397...%
        s = grade.pop_split(4421, 650, 80, 5177)
        self.assertEqual(s["p10"].quantize(D("0.0001")), D("0.8540"))
        self.assertEqual(s["p9"].quantize(D("0.0001")), D("0.1256"))
        # 5,177 - 4,421 - 650 - 80 = 26 lower grades = 0.502...%
        self.assertEqual(s["low"].quantize(D("0.0001")), D("0.0050"))
        with self.assertRaises(grade.GradeError):
            grade.pop_split(10, 10, 0, 15)

    def test_growth(self):
        # 3,000 -> 6,000 tens in 30.44 days: +100% per month, doubles in 1 month
        g = grade.pop_growth(6000, 3000, 30.44)
        self.assertEqual(g["growth_over_period"], 1.0)
        self.assertEqual(g["months_to_double"], 1.0)
        self.assertEqual(g["added"], 3000)

    def test_pop_command(self):
        code, out, _ = run(["pop", "--g10", "4421", "--g9", "650", "--g8", "80", "--total", "5177"])
        self.assertEqual(code, 0)
        self.assertIn("85.4%", out)
        self.assertIn("--p10 0.854 --p9 0.126 --p8 0.015", out)
        self.assertIn("never a promise", out)


class CardLabel(unittest.TestCase):

    def setUp(self):
        self._old = os.environ.get("BOUNTY_DATA_DIR")
        os.environ["BOUNTY_DATA_DIR"] = str(FIX)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("BOUNTY_DATA_DIR", None)
        else:
            os.environ["BOUNTY_DATA_DIR"] = self._old

    def test_bare_code_lists_versions_and_warns(self):
        info = grade.card_versions("OP05-119")
        self.assertTrue(info["bare"])
        self.assertEqual(len(info["versions"]), 10)
        self.assertIn("op05-119-p1", [v["slug"] for v in info["versions"]])
        lines, _ = grade.card_lines("op05-119")
        text = "\n".join(lines)
        self.assertIn("lists 10 versions of OP05-119", text)
        self.assertIn("a bare card code is not a version", text)

    def test_named_version_is_not_bare(self):
        info = grade.card_versions("OP05-119 Luffy manga, English, near mint")
        self.assertFalse(info["bare"])
        self.assertEqual(info["code"], "OP05-119")
        self.assertEqual(grade.card_versions("a Luffy card")["code"], None)
        self.assertIn("not in the Bountypedia card index", grade.card_versions("ZZ99-999")["note"])

    def test_a_code_inside_another_code_is_not_a_match(self):
        # P05-119 (OP05-119 misread) must not borrow the versions of OP05-119: the EV would be of another card
        info = grade.card_versions("P05-119")
        self.assertEqual(info["code"], "P05-119")
        self.assertEqual(info["versions"], [])
        self.assertIn("not in the Bountypedia card index", info["note"])

    def test_a_damaged_index_skips_the_version_list(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "cards-index.json").write_text("{not json", encoding="utf-8")
            os.environ["BOUNTY_DATA_DIR"] = folder
            info = grade.card_versions("OP05-119")
        self.assertEqual(info["versions"], [])
        self.assertIn("could not be read", info["note"])


class ReferenceFilesAndCode(unittest.TestCase):

    def load(self, name):
        with (SKILL_DIR / "references" / name).open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def test_graders_file(self):
        data = self.load("graders.json")
        self.assertEqual(data["stale_after_days"], 30)
        for gid in ("psa", "cgc", "bgs", "tag", "ars"):
            self.assertIn(gid, data["graders"])
        for gid, g in data["graders"].items():
            self.assertTrue(g["tiers"], gid)
            for t in g["tiers"]:
                where = "%s/%s" % (gid, t.get("id"))
                self.assertGreater(grade.tier_price(t), 0, where)
                self.assertIn(t["status"], ("primary", "third-party"), where)
                self.assertTrue(t["source"].startswith("https://"), where)
                self.assertIsNotNone(grade.parse_date(t["checked"]), where)
                cap = grade.tier_cap(t)
                self.assertTrue(cap is None or cap > 0, where)
                days = t["turnaround_business_days"]
                self.assertTrue(days is None or (len(days) == 2 and days[0] <= days[1]), where)

    def test_centering_file(self):
        data = self.load("centering.json")
        self.assertIn("adapted from Jakeschincariol/card-skill, MIT", data["attribution"])
        for gid in ("psa", "cgc", "bgs"):
            g = data["graders"][gid]
            self.assertIn(g["status"], ("primary", "third-party"))
            self.assertTrue(g["sources"] and g["sources"][0].startswith("https://"))
            fronts = [x["front"] for x in g["grades"]]
            self.assertEqual(fronts, sorted(fronts), gid)     # listed from strictest to loosest
        psa10 = data["graders"]["psa"]["grades"][0]
        self.assertEqual((psa10["front"], psa10["back"]), (55, 75))

    def test_fixture_copies_have_the_same_shape(self):
        self.assertEqual(sorted(self.load("graders.json")["graders"]), sorted(GRADERS["graders"]))
        self.assertEqual(sorted(self.load("centering.json")["graders"]), sorted(CENTERING["graders"]))

    def test_tool_is_stdlib_only_python38_and_offline(self):
        source = TOOL.read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 8))
        allowed = {"__future__", "argparse", "datetime", "json", "math", "os", "re", "sys",
                   "unicodedata", "decimal", "pathlib"}
        seen = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                seen.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom):
                seen.add((node.module or "").split(".")[0])
        self.assertEqual(seen - allowed, set())
        for word in ("urllib", "socket", "http.client", "requests", "subprocess"):
            self.assertNotIn(word, source)

    def test_skill_md_frontmatter(self):
        text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---\n")[1]
        fields = dict(line.split(":", 1) for line in front.strip().splitlines() if ":" in line)
        self.assertEqual(fields["name"].strip(), "bounty-grade")
        desc = fields["description"].strip()
        self.assertLess(len(desc), 900)
        self.assertIn("One Piece Card Game", desc)
        self.assertIn("OPTCG", desc)
        self.assertIn("scripts/grade.py", text)
        self.assertNotIn("\u2014", text)                       # no em dash


class ReviewFixes(unittest.TestCase):
    """One test per bug found in review (2026-12-21)."""

    EV = ["ev", "--raw", "800", "--p10", "0.3", "--v10", "3000", "--p9", "0.6", "--v9", "900"]

    def test_currency_mismatch_is_refused(self):
        # PSA prices and caps are in USD. With yen amounts the tool used to print
        # "tier Bulk: 32 JPY, cap 500 JPY" and a verdict. It must refuse instead.
        yen = ["ev", "--raw", "230000", "--p10", "0.4", "--v10", "600000", "--p9", "0.5",
               "--v9", "250000", "--grader", "psa", "--currency", "JPY", "--ship", "9000"]
        code, out, err = run(yen)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("does not convert currencies", err)
        self.assertIn("JPY", err)
        self.assertIn("USD", err)
        code, _, err = run(self.EV + ["--grader", "psa", "--currency", "EUR", "--ship", "30"])
        self.assertEqual(code, 2)
        self.assertIn("does not convert currencies", err)
        # the grader's own currency is fine: ARS is priced in yen
        code, _, _ = run(yen[:-6] + ["--grader", "ars", "--ship", "3000", "--json"])
        self.assertEqual(code, 0)

    def test_own_fee_in_another_currency(self):
        # with --fee in yen nothing from the USD table enters the arithmetic:
        #   keep(10) = 600000 x 0.9 - 6000 - 9000 = 525,000
        code, out, _ = run(["ev", "--raw", "230000", "--p10", "0.4", "--v10", "600000", "--p9", "0.5",
                            "--v9", "250000", "--grader", "psa", "--currency", "JPY", "--ship", "9000",
                            "--fee", "6000", "--sell-fee", "0.10", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["currency"], "JPY")
        self.assertEqual(res["outcomes"][0]["keep"], "525000")
        self.assertFalse(res["declared_value_check"]["checked"])

    def test_usd_only_fee_notes_stay_out_of_other_currencies(self):
        # 600,000 yen is not "above 7,500 USD": that note and its --sell-fee-over
        # 7500 advice only mean something for dollar amounts
        code, out, _ = run(["ev", "--raw", "230000", "--p10", "0.4", "--v10", "600000", "--p9", "0.5",
                            "--v9", "250000", "--grader", "ars", "--ship", "3000", "--json"])
        self.assertEqual(code, 0)
        warnings = json.loads(out)["warnings"]
        self.assertFalse(any("7,500 USD" in w for w in warnings))
        self.assertTrue(any("eBay US default (13.25%), applied to amounts in JPY" in w for w in warnings))
        # the condition of the ARS row is "Resident of Japan": it has no minimum
        # order and no membership, and used to be left out of the warnings
        self.assertIn("Tier condition: Resident of Japan.", warnings)
        # and in USD the note is still there
        code, out, _ = run(["ev", "--raw", "800", "--p10", "0.3", "--v10", "16200", "--p9", "0.6",
                            "--v9", "900", "--grader", "psa", "--json"])
        self.assertEqual(code, 0)
        self.assertTrue(any("7,500 USD" in w for w in json.loads(out)["warnings"]))

    def test_comma_is_only_a_thousands_separator(self):
        self.assertEqual(grade.dec("1,250", "x"), D("1250"))
        self.assertEqual(grade.dec("1,250,000.5", "x"), D("1250000.5"))
        self.assertEqual(grade.dec("$16,200", "x"), D("16200"))
        # "12,50" used to be read as 1250 and "1.250,50" as 1.2505
        for bad in ("12,50", "1.250,50", "2,1", "1,25", "1,2500", ",500"):
            with self.assertRaises(grade.GradeError):
                grade.dec(bad, "x")
        code, _, err = run(["ev", "--raw", "12,50", "--p10", "0.5", "--v10", "300", "--p9", "0.5",
                            "--v9", "20", "--grader", "psa"])
        self.assertEqual(code, 2)
        self.assertIn("ambiguous", err)
        code, _, err = run(["centering", "--front", "2,1", "1,8", "2,6", "2,4"])
        self.assertEqual(code, 2)
        self.assertIn("ambiguous", err)

    def test_default_tier_above_every_cap_is_the_highest_one(self):
        # 12,000 USD is above PSA's highest cap on file (10,000). The default tier
        # used to be Bulk (cheapest row: membership, 15 cards minimum).
        #   keep(10) = 40000 x 0.8675 - 599 - 25 = 34,076.00
        code, out, _ = run(["ev", "--raw", "12000", "--p10", "0.3", "--v10", "40000", "--p9", "0.6",
                            "--v9", "15000", "--grader", "psa", "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["tier"], "premier")
        self.assertEqual(res["outcomes"][0]["keep"], "34076.00")
        self.assertEqual(set(o["fee_flag"] for o in res["outcomes"]), {"above-all-caps"})
        self.assertFalse(any(w.startswith("Tier condition") for w in res["warnings"]))
        origins = dict((i["name"], i["origin"]) for i in res["inputs"])
        self.assertIn("highest tier on file", origins["grading tier"])
        # no cap on file at all (BGS): cheapest tier open to anyone
        code, out, _ = run(self.EV + ["--grader", "bgs", "--json"])
        self.assertEqual(json.loads(out)["tier"], "base")

    def test_warnings_cover_the_tiers_that_are_billed(self):
        # spec example: Value is chosen, but Standard, Express and Premier are billed
        code, out, _ = run(["ev", "--raw", "800", "--p10", "0.55", "--v10", "16200", "--p9", "0.35",
                            "--v9", "2500", "--p8", "0.10", "--v8", "900", "--grader", "psa",
                            "--tier", "value", "--json"])
        warnings = json.loads(out)["warnings"]
        also = [w for w in warnings if w.startswith("Also third-party")]
        self.assertEqual(len(also), 1)
        for name in ("Standard", "Express", "Premier"):
            self.assertIn(name, also[0])
        self.assertTrue(any(w.startswith("PSA Express, billed in the outcomes. Conflict on price")
                            for w in warnings))
        # a stale row that is only billed, never chosen, is reported too
        out_io = io.StringIO()
        with contextlib.redirect_stdout(out_io):
            grade.main(["ev", "--raw", "800", "--p10", "0.5", "--v10", "3000", "--p9", "0.5",
                        "--v9", "900", "--grader", "cgc", "--refs", str(FIX), "--today", "2027-03-01"])
        self.assertIn("STALE: the CGC Economy row", out_io.getvalue())
        self.assertIn("STALE: the CGC Standard row", out_io.getvalue())

    def test_pop_flags_never_add_up_to_more_than_100(self):
        # 667, 667 and 666 out of 2,000 round to 0.334 + 0.334 + 0.333 = 1.001,
        # which `ev` refuses. The excess comes off the lowest grade.
        t = D(2000)
        flags = grade.pop_flags(D(667) / t, D(667) / t, D(666) / t)
        self.assertEqual(flags, (D("0.334"), D("0.334"), D("0.332")))
        self.assertEqual(sum(flags), D("1.000"))
        code, out, _ = run(["pop", "--g10", "667", "--g9", "667", "--g8", "666"])
        self.assertIn("--p10 0.334 --p9 0.334 --p8 0.332", out)
        code, _, err = run(["ev", "--raw", "100", "--v10", "300", "--v9", "110", "--v8", "90",
                            "--p10", "0.334", "--p9", "0.334", "--p8", "0.332", "--grader", "psa"])
        self.assertEqual((code, err), (0, ""))
        # shares that already fit are left alone
        self.assertEqual(grade.pop_flags(D("0.85397"), D("0.12556"), D("0.01545")),
                         (D("0.854"), D("0.126"), D("0.015")))

    def test_asking_source_and_price_date_warnings(self):
        base = self.EV + ["--grader", "psa", "--json"]
        code, out, _ = run(base + ["--graded-source", "eBay asking prices", "--as-of", "2026-10-01"])
        warnings = json.loads(out)["warnings"]
        self.assertTrue(any("reads like asking prices" in w and "graded prices" in w for w in warnings))
        # 2026-10-01 to 2026-12-21 = 30 + 30 + 21 = 81 days
        self.assertTrue(any(w.startswith("OLD PRICES") and "81 days ago" in w for w in warnings))
        code, out, _ = run(base + ["--raw-source", "Mercari \u51fa\u54c1\u4e2d"])
        warnings = json.loads(out)["warnings"]
        self.assertTrue(any("reads like asking prices" in w and "raw price" in w for w in warnings))
        self.assertTrue(any(w.startswith("Price date not given") for w in warnings))
        code, out, _ = run(base + ["--raw-source", "eBay sold listings, median", "--as-of", "2026-12-20"])
        warnings = json.loads(out)["warnings"]
        self.assertFalse(any("asking prices" in w or "OLD PRICES" in w or "Price date" in w
                             for w in warnings))
        code, out, _ = run(base + ["--as-of", "last week"])
        self.assertTrue(any("is not a date" in w for w in json.loads(out)["warnings"]))

    def test_output_streams_are_set_to_utf8(self):
        # a Japanese card label came out as question marks on a Windows pipe
        class Recorder(io.StringIO):
            seen = None

            def reconfigure(self, **kw):
                Recorder.seen = kw

        with contextlib.redirect_stdout(Recorder()):
            grade.main(["pop", "--g10", "5", "--g9", "2"])
        self.assertEqual(Recorder.seen, {"encoding": "utf-8", "errors": "replace"})


class CardLabelInTitles(unittest.TestCase):
    """Codes inside listing titles, and version slugs (bugs found in review)."""

    def setUp(self):
        self._old = os.environ.get("BOUNTY_DATA_DIR")
        os.environ["BOUNTY_DATA_DIR"] = str(FIX)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("BOUNTY_DATA_DIR", None)
        else:
            os.environ["BOUNTY_DATA_DIR"] = self._old

    def test_code_inside_a_japanese_title(self):
        luffy, parallel = "\u30eb\u30d5\u30a3", "\u30d1\u30e9\u30ec\u30eb"
        titles = [
            luffy + " OP05-119\u3010SEC\u3011" + parallel,      # bracket glued to the code
            luffy + "OP05-119" + parallel,                      # no space at all
            "OP05-119/SEC " + luffy,
            "\u3010PSA10\u3011" + luffy + "(OP05-119)SEC-P",
            "\uff2f\uff30\uff10\uff15\uff0d\uff11\uff11\uff19 " + luffy,   # full-width code
            "#OP05-119 PSA-10 2026-12-20",
        ]
        for title in titles:
            info = grade.card_versions(title)
            self.assertEqual(info["code"], "OP05-119", title)
            self.assertEqual(len(info["versions"]), 10, title)
            self.assertFalse(info["bare"], title)
            self.assertIsNone(info["note"], title)
        self.assertEqual(grade.code_tokens("PSA-10 2026-12-20 SEC-P OP05-119"), ["OP05-119"])
        # punctuation around a lone code does not hide that it is bare
        self.assertTrue(grade.card_versions("#OP05-119.")["bare"])

    def test_a_version_slug_names_one_version(self):
        # "OP05-119-P1" is the slug bounty returns. It used to be reported as
        # "not in the Bountypedia card index" with the bare-code warning.
        for label in ("OP05-119-P1", "op05-119-p1 Japanese, near mint"):
            info = grade.card_versions(label)
            self.assertEqual(info["code"], "OP05-119", label)
            self.assertEqual(info["exact"]["slug"], "op05-119-p1", label)
            self.assertFalse(info["bare"], label)
            self.assertEqual(len(info["versions"]), 10, label)
        text = "\n".join(grade.card_lines("op05-119-p1")[0])
        self.assertIn("The label names one version", text)
        self.assertIn("op05-119-p1, Secret Rare (Parallel), OP-05 Awakening of the New Era", text)
        self.assertIn("OP05-119 has 9 other versions on file", text)
        self.assertNotIn("a bare card code", text)
        self.assertNotIn("not in the Bountypedia card index", text)
        # the bare code is still the code, not the base version whose slug is the same
        self.assertIsNone(grade.card_versions("OP05-119")["exact"])

    def test_an_unknown_suffix_names_no_version(self):
        info = grade.card_versions("OP05-119-P9")
        self.assertEqual(info["code"], "OP05-119")
        self.assertIsNone(info["exact"])
        self.assertTrue(info["bare"])
        self.assertEqual(len(info["versions"]), 10)
        self.assertIn("is not one version on file", info["note"])

    def test_cli_report_names_the_version(self):
        code, out, _ = run(["ev", "--card", "op05-119-p1 Japanese", "--raw", "800", "--p10", "0.3",
                            "--v10", "3000", "--p9", "0.6", "--v9", "900", "--grader", "psa", "--json"])
        self.assertEqual(code, 0)
        lookup = json.loads(out)["card"]["lookup"]
        self.assertEqual(lookup["exact"]["slug"], "op05-119-p1")
        self.assertFalse(lookup["bare"])


class Portability(unittest.TestCase):
    """Other agents, other systems: no home folder, no index, no traceback."""

    def setUp(self):
        self._old = os.environ.pop("BOUNTY_DATA_DIR", None)

    def tearDown(self):
        if self._old is not None:
            os.environ["BOUNTY_DATA_DIR"] = self._old

    def test_home_dir_is_none_when_there_is_none(self):
        for error in (RuntimeError("no home"), KeyError("HOME"), OSError("no passwd entry")):
            with mock.patch.object(Path, "home", side_effect=error):
                self.assertIsNone(grade.home_dir(), type(error).__name__)
        with mock.patch.object(Path, "home", return_value=Path(tempfile.gettempdir()) / "a-home"):
            self.assertIsNotNone(grade.home_dir())

    def test_home_is_not_asked_when_the_copy_next_to_the_script_exists(self):
        beside = grade.HERE.parent.parent / "bounty" / "data" / "cards-index.json"
        self.assertTrue(beside.is_file(), "the pack ships the card index in skills/bounty/data/")
        with mock.patch.object(Path, "home", side_effect=RuntimeError("no home")) as home:
            self.assertEqual(grade.index_candidates(), [beside])
            self.assertEqual(len(grade.card_versions("OP05-119")["versions"]), 10)
        home.assert_not_called()

    def test_no_home_and_no_index_runs_with_a_note(self):
        with tempfile.TemporaryDirectory() as folder:
            lonely = Path(folder) / "bounty-grade" / "scripts"
            with mock.patch.object(Path, "home", side_effect=KeyError("HOME")), \
                    mock.patch.object(grade, "HERE", lonely):
                self.assertEqual(grade.index_candidates(),
                                 [Path(folder) / "bounty" / "data" / "cards-index.json"])
                info = grade.card_versions("OP05-119")
                self.assertEqual(info["versions"], [])
                self.assertIn("Card index not found", info["note"])
                code, out, err = run(["ev", "--card", "OP05-119", "--raw", "800", "--p10", "0.3",
                                      "--v10", "3000", "--p9", "0.6", "--v9", "900", "--grader", "psa"])
                self.assertEqual(code, 0, err)
                self.assertIn("version list was skipped", " ".join(out.split()))
            # with a home folder, the cache place comes after the copy next to the script
            with mock.patch.object(grade, "HERE", lonely), \
                    mock.patch.object(Path, "home", return_value=Path(folder) / "home"):
                places = grade.index_candidates()
            self.assertEqual(len(places), 2)
            self.assertEqual(places[1].parts[-3:], (".cache", "bounty-skill", "cards-index.json"))

    def test_bounty_data_dir_comes_first(self):
        os.environ["BOUNTY_DATA_DIR"] = str(FIX)
        try:
            self.assertEqual(grade.index_candidates()[0], FIX / "cards-index.json")
        finally:
            os.environ.pop("BOUNTY_DATA_DIR", None)

    def test_an_unexpected_failure_is_one_line_and_exit_1(self):
        with mock.patch.object(grade, "run_tiers", side_effect=ZeroDivisionError("boom")):
            code, out, err = run(["tiers"])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertNotIn("Traceback", err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("unexpected failure (ZeroDivisionError: boom)", err)

    def test_ctrl_c_is_one_line_and_exit_1(self):
        with mock.patch.object(grade, "run_tiers", side_effect=KeyboardInterrupt()):
            code, out, err = run(["tiers"])
        self.assertEqual(code, 1)
        self.assertEqual(err, "error: stopped.\n")

    def test_an_unreadable_reference_table_is_a_refused_input(self):
        with mock.patch.object(Path, "open", side_effect=PermissionError("denied")):
            with self.assertRaises(grade.GradeError) as caught:
                grade.load_ref(argparse.Namespace(refs=str(FIX)), "graders.json")
        self.assertIn("cannot be read", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
