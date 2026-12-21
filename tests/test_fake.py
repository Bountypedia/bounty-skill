# -*- coding: utf-8 -*-
"""Offline tests for skills/bounty-check/scripts/fakecheck.py.

Run from the repo root:
    python -m unittest discover -s tests -p "test_fake.py" -v

No network: the tool has no network code, and a test checks that it stays so.
Fixtures: tests/fixtures/fake/ (see ABOUT.txt there).
"""

import ast
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "bounty-check"
TOOL = SKILL / "scripts" / "fakecheck.py"
REFS = SKILL / "references"
FIX = ROOT / "tests" / "fixtures" / "fake"


def load_tool():
    sys.dont_write_bytecode = True      # leave no __pycache__ inside the skill folder
    spec = importlib.util.spec_from_file_location("bounty_fake_fakecheck", str(TOOL))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fc = load_tool()


def run(*argv):
    """Runs the command line. Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fc.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def flat(text):
    """Output is wrapped at 100 columns: join the lines before looking for a sentence."""
    return re.sub(r"\s+", " ", text)


def run_fx(*argv):
    """Same, with the fixture index."""
    return run(*(list(argv) + ["--data-dir", str(FIX)]))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = fc.load_index(str(FIX))
        cls.refs = fc.load_refs()
        cls.graders = fc.load_graders()

    def score(self, **listing):
        return fc.score_listing(self.refs, listing, self.index)

    def flag_ids(self, result):
        return [f["id"] for f in result["flags"]]


# ------------------------------------------------------------------ exists

class TestExists(Base):
    def test_known_code_lists_every_version(self):
        result = fc.check_exists(self.index, "OP05-119")
        self.assertEqual(result["status"], "found")
        self.assertFalse(result["risk_sign"])
        self.assertEqual(result["version_count"], 10)
        self.assertEqual(result["names"], ["Monkey.D.Luffy"])
        kinds = [v["kind"] for v in result["versions"]]
        self.assertEqual(kinds.count("base"), 1)
        self.assertEqual(kinds.count("reprint"), 2)
        self.assertEqual(kinds.count("parallel"), 7)
        self.assertEqual(result["versions"][0]["url"],
                         "https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119/")
        self.assertTrue(any("bare code is not enough" in n for n in result["notes"]))

    def test_code_is_normalised(self):
        for raw in ("op05-119", "OP05 119", "OP-05-119", " op05119 ", "ＯＰ０５-１１９"):
            self.assertEqual(fc.norm_code(raw), "OP05-119", raw)
        self.assertEqual(fc.norm_code("p001"), "P-001")
        self.assertEqual(fc.norm_code("c-a2"), "c-a2")
        self.assertEqual(fc.check_exists(self.index, "c-a2")["status"], "found")

    def test_unknown_inside_the_known_range(self):
        result = fc.check_exists(self.index, "OP05-050")
        self.assertEqual(result["status"], "not_in_index")
        self.assertFalse(result["risk_sign"])
        self.assertIn("Unknown, not proof of a fake", result["summary"])

    def test_number_outside_the_known_range_is_a_risk_sign_not_a_verdict(self):
        result = fc.check_exists(self.index, "OP05-150")
        self.assertEqual(result["status"], "out_of_known_range")
        self.assertTrue(result["risk_sign"])
        self.assertIn("OP05-001 to OP05-119", result["summary"])
        self.assertIn("Unknown, not proof of a fake", result["summary"])

    def test_unknown_set_prefix_and_unknown_promo(self):
        result = fc.check_exists(self.index, "OP77-001")
        self.assertEqual(result["status"], "not_in_index")
        self.assertIn("set prefix OP77 is not listed", result["summary"])
        self.assertIn("not proof of a fake", result["summary"])
        promo = fc.check_exists(self.index, "P-999")
        self.assertEqual(promo["status"], "not_in_index")
        self.assertFalse(promo["risk_sign"])

    def test_wrong_rarity(self):
        result = fc.check_exists(self.index, "OP01-001", rarity="SEC")
        self.assertEqual(result["status"], "found_with_mismatch")
        self.assertTrue(result["risk_sign"])
        check = [c for c in result["checks"] if c["check"] == "rarity"][0]
        self.assertEqual(check["result"], "mismatch")
        self.assertIn("Leader", check["detail"])

    def test_right_rarity_and_aliases(self):
        sec = fc.check_exists(self.index, "OP05-119", rarity="sec")
        self.assertEqual(sec["status"], "found")
        self.assertEqual(sec["checks"][0]["versions"], [1, 2, 3, 4, 5, 6, 10])
        sp = fc.check_exists(self.index, "OP05-119", rarity="SP")
        self.assertEqual(sp["checks"][0]["versions"], [7, 8, 9])
        manga = fc.check_exists(self.index, "OP05-119", rarity="manga")
        self.assertEqual(manga["checks"][0]["result"], "match")
        self.assertIn("does not label manga art", manga["checks"][0]["detail"])
        reprint = fc.check_exists(self.index, "OP01-026", rarity="reprint")
        self.assertEqual(reprint["status"], "found_with_mismatch")

    def test_set_check(self):
        ok = fc.check_exists(self.index, "OP05-119", set_name="OP09")
        self.assertEqual(ok["status"], "found")
        self.assertEqual(ok["checks"][0]["versions"], [7])
        bad = fc.check_exists(self.index, "OP05-119", set_name="OP06")
        self.assertEqual(bad["status"], "found_with_mismatch")
        unknown = fc.check_exists(self.index, "OP05-119", set_name="no such set")
        self.assertEqual(unknown["status"], "found")
        self.assertEqual(unknown["checks"][0]["result"], "unknown")

    def test_rarity_and_set_must_fit_one_version(self):
        result = fc.check_exists(self.index, "OP05-119", rarity="SEC", set_name="OP09")
        self.assertEqual(result["status"], "found_with_mismatch")
        self.assertEqual(result["checks"][-1]["check"], "rarity and set together")
        fine = fc.check_exists(self.index, "OP05-119", rarity="SP", set_name="OP09")
        self.assertEqual(fine["status"], "found")

    def test_language_notes(self):
        en = fc.check_exists(self.index, "OP05-119", lang="EN")
        self.assertTrue(any("Language EN" in n and "not proof of a fake" in n for n in en["notes"]))
        jp = fc.check_exists(self.index, "OP05-119", lang="japanese")
        self.assertEqual(jp["lang"], "JP")
        none = fc.check_exists(self.index, "OP05-119")
        self.assertTrue(any("Language not given" in n for n in none["notes"]))

    def test_vintage_code_and_shared_code(self):
        vintage = fc.check_exists(self.index, "C-A2")
        self.assertEqual(vintage["version_count"], 1)
        self.assertEqual(vintage["versions"][0]["era"], "vintage")
        self.assertIn("/one-piece/vintage/hyper-battle/promos/c-a2/", vintage["versions"][0]["url"])
        shared = fc.check_exists(self.index, "1")
        self.assertEqual(shared["version_count"], 4)
        self.assertIn("different cards carry this code", shared["summary"])
        narrowed = fc.check_exists(self.index, "1", set_name="animetopia")
        self.assertLess(narrowed["version_count"], 4)
        self.assertTrue(all(v["line"] == "animetopia-pencil-boards" for v in narrowed["versions"]))

    def test_cli_text_and_json(self):
        code, out, _ = run_fx("exists", "OP05-119", "--rarity", "SEC")
        self.assertEqual(code, 0)
        self.assertIn("Secret Rare (Parallel 2)", out)
        self.assertIn("generated 2026-12-21", out)
        code, out, _ = run_fx("exists", "OP05-150", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["status"], "out_of_known_range")
        self.assertIn("Japanese-version modern cards", data["index"]["coverage"])
        code, out, _ = run_fx("exists", "OP05-119", "--locale", "fr", "--json")
        self.assertIn("https://bountypedia.com/fr/one-piece/modern/", json.loads(out)["versions"][0]["url"])

    def test_missing_index_is_one_clear_line(self):
        with tempfile.TemporaryDirectory() as empty:
            code, out, err = run("exists", "OP05-119", "--data-dir", empty)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("Card index not found", err)
        self.assertNotIn("http", err)

    def test_index_from_environment(self):
        old = os.environ.get("BOUNTY_DATA_DIR")
        os.environ["BOUNTY_DATA_DIR"] = str(FIX)
        try:
            index = fc.load_index()
        finally:
            if old is None:
                del os.environ["BOUNTY_DATA_DIR"]
            else:
                os.environ["BOUNTY_DATA_DIR"] = old
        self.assertEqual(len(index.cards), 61)


# ------------------------------------------------------------------ listing

class TestListing(Base):
    def test_clean_listing_is_low_and_never_called_real(self):
        code, out, _ = run_fx("listing", "--input", str(FIX / "listing-clean.json"))
        self.assertEqual(code, 0)
        self.assertIn("Risk score: 0 / 100  ->  LOW", out)
        self.assertIn("No risk signs found in what you gave me.", out)
        lowered = flat(out).lower()
        for word in ("authentic", "is genuine", "is real.", "legit", "safe to buy", "guarantee"):
            self.assertNotIn(word, lowered)
        self.assertIn("does not show that the item is real", lowered)
        self.assertIn("buyer protection", lowered)
        self.assertIn("10 versions", out)

    def test_scam_listing_is_high(self):
        code, out, _ = run_fx("listing", "--input", str(FIX / "listing-scam.json"), "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["band"], "high")
        self.assertEqual(data["score"], 100)
        self.assertGreater(data["raw_sum"], 100)
        ids = [f["id"] for f in data["flags"]]
        for wanted in ("price_under_market", "fake_words", "custom_words", "read_description",
                       "unprotected_payment", "off_platform_contact", "stock_photos", "no_returns",
                       "seller_feedback_low", "seller_account_new", "ships_from_soft"):
            self.assertIn(wanted, ids)
        self.assertTrue(data["questions"])
        self.assertIn("Do not pay yet", data["next_steps"][0])

    def test_each_flag_counts_once(self):
        result = self.score(title="PROXY proxy Proxy replica orica fan made card", photos="stock",
                            description="stock photo, proxy again, stock image")
        ids = self.flag_ids(result)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids.count("fake_words"), 1)
        self.assertEqual(ids.count("stock_photos"), 1)
        fake = [f for f in result["flags"] if f["id"] == "fake_words"][0]
        self.assertEqual(fake["weight"], 40)
        self.assertEqual(result["raw_sum"], 40 + 20)
        # the same sign given twice, in words and as an option, still counts once
        twice = self.score(title="Nami OP01-016 no returns, friends and family", returns="no",
                           payment="friends-and-family")
        ids = self.flag_ids(twice)
        self.assertEqual(ids.count("no_returns"), 1)
        self.assertEqual(ids.count("unprotected_payment"), 1)
        self.assertEqual(twice["raw_sum"], 10 + 35)

    def test_every_text_flag_fires_alone_on_its_example(self):
        for flag in self.refs["text_flags"]:
            with self.subTest(flag=flag["id"]):
                result = fc.score_listing(self.refs, {"title": flag["example"]}, None)
                hit = [f for f in result["flags"] if f["id"] == flag["id"]]
                self.assertEqual(len(hit), 1, flag["example"])
                self.assertEqual(hit[0]["weight"], flag["weight"])
                self.assertTrue(hit[0]["reason"])

    def test_negated_word_is_a_note_not_a_flag(self):
        for flag in self.refs["text_flags"]:
            if "negated_example" not in flag:
                continue
            with self.subTest(flag=flag["id"]):
                result = fc.score_listing(self.refs, {"title": flag["negated_example"]}, None)
                self.assertNotIn(flag["id"], self.flag_ids(result), flag["negated_example"])
                self.assertTrue(any("after a negation" in n for n in result["notes"]))
        chain = self.score(title="OP05-119 Luffy official card, not a proxy or replica, never resealed")
        self.assertEqual(self.flag_ids(chain), [])
        ja = self.score(title="OP05-119 ルフィ 正規品 オリカではありません")
        self.assertNotIn("fake_words", self.flag_ids(ja))
        # a negation in another sentence does not cancel the word
        other = self.score(title="No returns. Proxy card of OP05-119 Luffy")
        self.assertIn("fake_words", self.flag_ids(other))

    def test_words_that_look_like_flags_but_are_not(self):
        harmless = [
            "OP05-119 Luffy alt art card, no customs fees inside the EU",
            "Luffy custom sleeves 60 pack",
            "Bought through a proxy service in Japan, OP05-119 Luffy",
            "OP05-119 Luffy unsearchable card researched carefully",
            "PSA 10 OP05-119 Luffy cert 12345678",
        ]
        for title in harmless:
            with self.subTest(title=title):
                result = self.score(title=title)
                for fid in ("fake_words", "custom_words", "novelty_words", "weighed_words"):
                    self.assertNotIn(fid, self.flag_ids(result))

    def test_other_languages(self):
        self.assertIn("fake_words", self.flag_ids(self.score(title="ワンピースカード ルフィ オリカ")))
        self.assertIn("no_returns", self.flag_ids(self.score(title="OP01-001 ゾロ ノークレームノーリターン")))
        self.assertIn("fake_words", self.flag_ids(self.score(title="Carte Luffy réplique non officielle")))
        self.assertIn("fake_words", self.flag_ids(self.score(title="Carta Luffy no oficial")))
        for italian in ("OP05-119 Luffy contraffatto", "carta contraffatta", "contraffazione OP05-119",
                        "riproduzione Luffy", "carte Luffy falsi"):
            self.assertIn("fake_words", self.flag_ids(self.score(title=italian)), italian)
        self.assertNotIn("fake_words", self.flag_ids(self.score(title="OP05-119 Luffy non contraffatto")))
        self.assertIn("fake_words", self.flag_ids(self.score(title="Ｌｕｆｆｙ ＰＲＯＸＹ")))

    def test_price_tiers_use_exact_decimals(self):
        cases = [("239.99", 45), ("240", 35), ("399.99", 35), ("400", 20), ("559.99", 20),
                 ("560", 8), ("679.99", 8), ("680", 0), ("800", 0)]
        for price, weight in cases:
            with self.subTest(price=price):
                result = self.score(title="OP05-119 Luffy", price=price, currency="USD", market_price="800")
                hit = [f for f in result["flags"] if f["id"] == "price_under_market"]
                self.assertEqual(hit[0]["weight"] if hit else 0, weight)
        self.assertEqual(fc.parse_money("1,200.50"), Decimal("1200.50"))
        self.assertEqual(fc.parse_money("1.200,50"), Decimal("1200.50"))
        self.assertEqual(fc.parse_money("¥19,000"), Decimal("19000"))
        self.assertEqual(fc.parse_money("12,5"), Decimal("12.5"))
        self.assertIsInstance(fc.parse_money("0.1"), Decimal)

    def test_price_line_says_what_each_number_is(self):
        result = self.score(title="OP05-119 Luffy", price="120", currency="USD", market_price="800",
                            market_source="TCGplayer market price = recent sales average",
                            market_date="2026-12-20")
        found = result["flags"][0]["evidence"][0]
        self.assertIn("120.00 USD (asking price, user-supplied)", found)
        self.assertIn("800.00 USD (TCGplayer market price = recent sales average, data date 2026-12-20)", found)
        self.assertIn("same version, language and condition", result["flags"][0]["reason"])
        bare = self.score(title="OP05-119 Luffy", price="120", currency="USD", market_price="800")
        self.assertIn("source not given, date not given", bare["flags"][0]["evidence"][0])

    def test_missing_market_price_is_not_checked_not_guessed(self):
        result = self.score(title="OP05-119 Luffy", price="120", currency="USD")
        self.assertNotIn("price_under_market", self.flag_ids(result))
        self.assertTrue(any("no market price given" in n for n in result["not_checked"]))
        mixed = self.score(title="OP05-119 Luffy", price="15000", currency="JPY", market_price="800",
                           market_currency="USD")
        self.assertNotIn("price_under_market", self.flag_ids(mixed))
        self.assertTrue(any("Convert" in n for n in mixed["not_checked"]))

    def test_seller_tiers(self):
        def weights(**kw):
            result = self.score(title="OP05-119 Luffy", **kw)
            return dict((f["id"], f["weight"]) for f in result["flags"])
        self.assertEqual(weights(seller_feedback=0)["seller_feedback_low"], 20)
        self.assertEqual(weights(seller_feedback=9)["seller_feedback_low"], 15)
        self.assertEqual(weights(seller_feedback=12)["seller_feedback_low"], 6)
        self.assertNotIn("seller_feedback_low", weights(seller_feedback=50))
        self.assertEqual(weights(seller_age_days=29)["seller_account_new"], 15)
        self.assertEqual(weights(seller_age_days=30)["seller_account_new"], 8)
        self.assertNotIn("seller_account_new", weights(seller_age_days=90))
        self.assertEqual(weights(seller_positive_pct="94.9")["seller_positive_low"], 15)
        self.assertEqual(weights(seller_positive_pct="97.5")["seller_positive_low"], 8)
        self.assertNotIn("seller_positive_low", weights(seller_positive_pct="99.2"))
        combo = weights(price="300", currency="USD", seller_feedback=3)
        self.assertEqual(combo["high_value_new_seller"], 10)
        self.assertNotIn("high_value_new_seller", weights(price="300", currency="USD", seller_feedback=500))
        self.assertNotIn("high_value_new_seller", weights(price="3000", currency="JPY", seller_feedback=3))

    def test_photos_returns_payment_origin(self):
        self.assertIn("stock_photos", self.flag_ids(self.score(title="OP05-119 Luffy", photos="stock")))
        self.assertIn("no_photos", self.flag_ids(self.score(title="OP05-119 Luffy", photos="none")))
        self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", photos="own")), [])
        self.assertIn("no_returns", self.flag_ids(self.score(title="OP05-119 Luffy", returns="no")))
        self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", returns="yes")), [])
        for pay in ("friends-and-family", "crypto", "bank-transfer", "gift-card"):
            self.assertIn("unprotected_payment", self.flag_ids(self.score(title="OP05-119 Luffy", payment=pay)))
        self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", payment="protected")), [])
        self.assertIn("ships_from_soft", self.flag_ids(self.score(title="OP05-119 Luffy", ships_from="cn")))
        self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", ships_from="JP")), [])
        self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", ships_from="CN", lang="CN")), [])
        with self.assertRaises(fc.ToolError):
            self.score(title="OP05-119 Luffy", photos="blurry")
        with self.assertRaises(fc.ToolError):
            self.score(title="OP05-119 Luffy", payment="barter")

    def test_bands(self):
        self.assertEqual(fc.band_for(self.refs, 0)["band"], "low")
        self.assertEqual(fc.band_for(self.refs, 19)["band"], "low")
        self.assertEqual(fc.band_for(self.refs, 20)["band"], "medium")
        self.assertEqual(fc.band_for(self.refs, 49)["band"], "medium")
        self.assertEqual(fc.band_for(self.refs, 50)["band"], "high")
        self.assertEqual(fc.band_for(self.refs, 100)["band"], "high")
        low = self.score(title="OP05-119 Luffy", returns="no")
        self.assertEqual((low["score"], low["band"]), (10, "low"))
        self.assertEqual(low["verdict"], "Few risk signs found in what you gave me.")
        medium = self.score(title="OP05-119 Luffy", photos="stock")
        self.assertEqual((medium["score"], medium["band"]), (20, "medium"))
        high = self.score(title="OP05-119 Luffy proxy", returns="no")
        self.assertEqual((high["score"], high["band"]), (50, "high"))

    def test_graded_listing_needs_a_cert_number(self):
        no_cert = self.score(title="PSA 10 OP05-119 Luffy manga")
        self.assertEqual(no_cert["item_type"], "slab")
        self.assertIn("slab_no_cert", self.flag_ids(no_cert))
        self.assertTrue(any("cert number" in q for q in no_cert["questions"]))
        in_text = self.score(title="PSA 10 OP05-119 Luffy manga cert 98765432")
        self.assertNotIn("slab_no_cert", self.flag_ids(in_text))
        self.assertTrue(any("slab --grader psa --cert 98765432" in s for s in in_text["next_steps"]))
        option = self.score(title="BGS 9.5 OP05-119 Luffy manga", cert="0012345678")
        self.assertNotIn("slab_no_cert", self.flag_ids(option))
        raw = self.score(title="OP05-119 Luffy manga PSA 10 candidate")
        self.assertEqual(raw["item_type"], "single")
        self.assertEqual(self.flag_ids(raw), ["grade_claim_raw"])

    def test_observed_signs(self):
        result = self.score(title="PSA 10 OP05-119 Luffy manga", cert="98765432",
                            observed=["cert-no-record,label-off"])
        ids = self.flag_ids(result)
        self.assertIn("slab_cert_no_record", ids)
        self.assertIn("slab_label_off", ids)
        self.assertEqual(result["band"], "high")
        hidden = self.score(title="PSA 10 OP05-119 Luffy manga", observed=["cert-hidden"])
        self.assertIn("slab_cert_hidden", self.flag_ids(hidden))
        self.assertNotIn("slab_no_cert", self.flag_ids(hidden))
        with self.assertRaises(fc.ToolError):
            self.score(title="PSA 10 OP05-119 Luffy", observed=["looks-weird"])
        for flag in self.refs["observed_flags"]:
            with self.subTest(key=flag["key"]):
                one = self.score(title="OP05-119 Luffy", observed=[flag["key"]])
                self.assertEqual(self.flag_ids(one), [flag["id"]])

    def test_sealed_listing(self):
        result = self.score(title="OP-09 booster box english resealed, loose packs also available", sealed=True)
        self.assertEqual(result["item_type"], "sealed")
        ids = self.flag_ids(result)
        self.assertIn("resealed_words", ids)
        self.assertIn("loose_packs", ids)
        self.assertTrue(any("six sides" in q for q in result["questions"]))
        self.assertTrue(any("card-checks --sealed" in s for s in result["next_steps"]))
        by_words = self.score(title="OP-13 booster box japanese")
        self.assertEqual(by_words["item_type"], "sealed")
        en = self.score(title="OP-07 english booster box no shrink wrap")
        self.assertIn("no_shrink", self.flag_ids(en))
        jp = self.score(title="OP-07 japanese booster box no shrink wrap")
        self.assertNotIn("no_shrink", self.flag_ids(jp))
        self.assertTrue(any("without shrink" in n for n in jp["notes"]))

    def test_index_checks_in_a_title(self):
        out_of_range = self.score(title="OP05-150 Luffy secret rare")
        self.assertIn("code_out_of_range", self.flag_ids(out_of_range))
        wrong_name = self.score(title="OP05-119 Zoro SEC")
        self.assertIn("code_name_mismatch", self.flag_ids(wrong_name))
        alias = self.score(title="OP05-119 Ruffy SEC")
        self.assertNotIn("code_name_mismatch", self.flag_ids(alias))
        ja = self.score(title="OP05-119 ルフィ SEC")
        self.assertNotIn("code_name_mismatch", self.flag_ids(ja))
        no_name = self.score(title="OP05-119 SEC manga")
        self.assertNotIn("code_name_mismatch", self.flag_ids(no_name))
        self.assertTrue(any("does not name the character" in n for n in no_name["notes"]))
        event = self.score(title="OP01-026 Luffy event card")
        self.assertNotIn("code_name_mismatch", self.flag_ids(event))
        wrong_rarity = self.score(title="OP01-001 Zoro SEC")
        self.assertIn("version_claim_mismatch", self.flag_ids(wrong_rarity))
        no_parallel = self.score(title="OP01-026 Red Hawk alt art")
        self.assertIn("version_claim_mismatch", self.flag_ids(no_parallel))
        fine = self.score(title="OP05-119 Luffy SEC SP parallel")
        self.assertEqual(self.flag_ids(fine), [])

    def test_reprint_word_is_read_against_the_index(self):
        official = self.score(title="OP06-118 Zoro SEC reprint")
        self.assertNotIn("reprint_word", self.flag_ids(official))
        self.assertTrue(any("official Reprint version" in n for n in official["notes"]))
        no_reprint = self.score(title="OP01-001 Zoro leader reprint")
        self.assertIn("reprint_word", self.flag_ids(no_reprint))
        no_index = fc.score_listing(self.refs, {"title": "OP06-118 Zoro SEC reprint"}, None)
        self.assertIn("reprint_word", self.flag_ids(no_index))
        self.assertTrue(any("code check was skipped" in n for n in no_index["notes"]))

    def test_flag_words_that_the_index_explains_are_notes(self):
        # the card is really called "Fake Straw Hat Crew"
        named = self.score(title="EB02-005 Fake Straw Hat Crew C japanese")
        self.assertEqual(self.flag_ids(named), [])
        self.assertTrue(any("part of the card name" in n for n in named["notes"]))
        still = self.score(title="EB02-005 Fake Straw Hat Crew proxy")
        self.assertIn("fake_words", self.flag_ids(still))
        # P-080 really came in a lucky bag
        promo = self.score(title="P-080 Luffy promo MOS Burger lucky bag")
        self.assertNotIn("repack_words", self.flag_ids(promo))
        self.assertTrue(any("distributed this way" in n for n in promo["notes"]))
        self.assertIn("repack_words", self.flag_ids(self.score(title="One Piece lucky bag 10 packs")))
        # metal cards exist in one vintage line of the index
        panini = self.score(title="Panini One Piece Epic Journey 13 Metal card")
        self.assertNotIn("novelty_words", self.flag_ids(panini))
        modern = self.score(title="One Piece Luffy gear 5 gold metal card")
        self.assertIn("novelty_words", self.flag_ids(modern))

    def test_item_type_from_words(self):
        self.assertEqual(self.score(title="Display OP-09 scellé")["item_type"], "sealed")
        self.assertEqual(self.score(title="OP05-119 Luffy manga, will grade PSA 10 for sure")["item_type"], "single")
        self.assertEqual(self.score(title="PSA 10 OP-09 booster box")["item_type"], "slab")
        self.assertEqual(self.score(title="OP05-119 Luffy SEC")["item_type"], "single")
        self.assertEqual(self.score(title="OP05-119 Luffy SEC raw, not graded")["item_type"], "single")
        self.assertEqual(self.score(title="OP05-119 Luffy SEC ungraded")["item_type"], "single")
        self.assertEqual(self.score(title="OP05-119 Luffy SEC graded 10")["item_type"], "slab")
        script = self.score(title="ワンピースカード ルフィ OP05-119")
        self.assertEqual((script["lang"], script["lang_from"]), ("JP", "script"))
        self.assertEqual(self.score(title="OP05-119 Luffy english")["lang"], "EN")
        self.assertEqual(self.score(title="OP05-119 Luffy english", lang="jp")["lang"], "JP")

    def test_input_file_and_stdin(self):
        code, out, _ = run_fx("listing", "--input", str(FIX / "listing-scam.json"), "--price", "700", "--json")
        data = json.loads(out)
        self.assertEqual(data["price"]["amount"], "700")          # the option wins over the file
        self.assertNotIn("price_under_market", [f["id"] for f in data["flags"]])
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(json.dumps({"title": "OP05-119 Luffy proxy", "observed": "photo-mismatch"}))
        try:
            code, out, _ = run_fx("listing", "--input", "-", "--json")
        finally:
            sys.stdin = old_stdin
        self.assertEqual(code, 0)
        self.assertEqual(sorted(f["id"] for f in json.loads(out)["flags"]), ["fake_words", "photo_mismatch"])
        with tempfile.TemporaryDirectory() as folder:
            broken = Path(folder) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            code, out, err = run_fx("listing", "--input", str(broken))
            self.assertEqual(code, 2)
            self.assertIn("Cannot read the listing file", err)
            code, out, err = run_fx("listing", "--title", "OP05-119 Luffy", "--price", "abc", "--json")
            self.assertEqual(code, 2)
            self.assertIn("error", json.loads(out))

    def test_codes_in_text(self):
        self.assertEqual(fc.codes_in_text("op05-119 and OP-06-118, P-001, ST01-001 x2"),
                         ["OP05-119", "OP06-118", "P-001", "ST01-001"])
        self.assertEqual(fc.codes_in_text("OP-09 100 cards lot, SP-001, PSA-10"), [])

    def test_reports_about_a_code_are_said_not_scored(self):
        result = self.score(title="OP05-119 Luffy SEC manga japanese", payment="protected")
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["codes_with_reports"], ["OP05-119"])
        self.assertTrue(any("Reports exist about copies of OP05-119" in n and "CGC" in n for n in result["notes"]))

    def test_questions_and_next_steps(self):
        result = self.score(title="OP05-119 Luffy proxy", photos="stock", price="100", currency="USD",
                            market_price="800")
        self.assertLessEqual(len(result["questions"]), 8)
        self.assertEqual(len(result["questions"]), len(set(result["questions"])))
        self.assertIn("Why is the price this far under the market", result["questions"][0])
        self.assertTrue(any("buyer protection" in s for s in result["next_steps"]))
        self.assertTrue(any("bounty" in s for s in result["next_steps"]))

    def test_needs_some_text(self):
        with self.assertRaises(fc.ToolError):
            self.score(title="  ")
        code, _, err = run_fx("listing", "--price", "10")
        self.assertEqual(code, 2)
        self.assertIn("--title", err)

    def test_cli_options_and_brief(self):
        code, out, _ = run_fx("listing", "--title", "OP05-119 Luffy Manga PROXY", "--price", "120",
                              "--currency", "USD", "--market-price", "800", "--seller-feedback", "12",
                              "--seller-age-days", "20", "--photos", "stock", "--returns", "no",
                              "--ships-from", "CN", "--payment", "friends-and-family")
        self.assertEqual(code, 0)
        self.assertIn("->  HIGH", out)
        self.assertIn("+45", out)
        self.assertIn("Why:", out)
        self.assertIn("Sources (red flags checked 2026-12-21)", out)
        self.assertIn("capped at 100", out)
        code, brief, _ = run_fx("listing", "--title", "OP05-119 Luffy Manga PROXY", "--brief")
        self.assertEqual(code, 0)
        self.assertNotIn("Why:", brief)
        self.assertIn("+40", brief)


# ------------------------------------------------------------------ slab

class TestSlab(Base):
    def test_psa_address_is_built_not_fetched(self):
        result = fc.build_slab(self.graders, "psa", "12345678")
        self.assertEqual(result["url"], "https://www.psacard.com/cert/12345678")
        self.assertFalse(result["fetched"])
        self.assertIsNone(result["format_warning"])
        whats = [m["what"] for m in result["must_match"]]
        for wanted in ("Cert number", "Card", "Grade", "Label style"):
            self.assertIn(wanted, whats)
        self.assertTrue(any("Population" in w for w in whats))

    def test_cert_is_cleaned(self):
        for raw in ("#1234 5678", "cert 12345678", "Cert #: 1234-5678", "１２３４５６７８"):
            self.assertEqual(fc.build_slab(self.graders, "PSA", raw)["cert"], "12345678", raw)

    def test_bad_cert(self):
        with self.assertRaises(fc.ToolError):
            fc.build_slab(self.graders, "psa", "12AB5678")
        with self.assertRaises(fc.ToolError):
            fc.build_slab(self.graders, "psa", "   ")
        with self.assertRaises(fc.ToolError):
            fc.build_slab(self.graders, "psa", "1234/../x")
        odd = fc.build_slab(self.graders, "psa", "123")
        self.assertIn("does not look like a usual PSA cert number", odd["format_warning"])
        code, out, err = run("slab", "--grader", "psa", "--cert", "abc")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("digits only", err)

    def test_graders_without_a_verified_address_get_the_lookup_page(self):
        bgs = fc.build_slab(self.graders, "Beckett", "0015010357")
        self.assertEqual(bgs["grader"], "bgs")
        self.assertIsNone(bgs["url"])
        self.assertEqual(bgs["lookup_page"], "https://www.beckett.com/grading/card-lookup")
        self.assertEqual(bgs["cert"], "0015010357")
        cgc = fc.build_slab(self.graders, "cgc", "4012345678")
        self.assertIsNone(cgc["url"])
        self.assertTrue(cgc["lookup_page"].startswith("https://www.cgccards.com/"))

    def test_unknown_grader(self):
        result = fc.build_slab(self.graders, "ars", "123456")
        self.assertFalse(result["known_grader"])
        self.assertIsNone(result["url"])
        self.assertTrue(any("no public lookup" in n for n in result["notes"]))

    def test_cli_text(self):
        code, out, _ = run_fx("slab", "--grader", "psa", "--cert", "12345678", "--code", "OP05-119",
                              "--grade", "10")
        self.assertEqual(code, 0)
        out = flat(out)
        self.assertIn("https://www.psacard.com/cert/12345678", out)
        self.assertIn("does not open grader pages", out)
        self.assertIn("Do not use a link or a QR code that the seller sent", out)
        self.assertIn("The record must name this card: OP05-119 Monkey.D.Luffy", out)
        self.assertIn("The listing says 10.", out)
        self.assertIn("No record", out)
        self.assertIn("Record exists, item differs", out)
        self.assertNotIn("authentic", out.lower())
        code, out, _ = run("slab", "--grader", "psa", "--cert", "12345678", "--json")
        self.assertEqual(json.loads(out)["url"], "https://www.psacard.com/cert/12345678")


# ------------------------------------------------------------------ card checks

class TestCardChecks(Base):
    def test_checklist_has_the_required_checks(self):
        sections = fc.load_checks()
        keys = [s["key"] for s in sections]
        for wanted in ("start", "card", "foil", "slab", "sealed", "never", "sources"):
            self.assertIn(wanted, keys)
        card = " ".join([s for s in sections if s["key"] == "card"][0]["items"]).lower()
        for wanted in ("print quality", "rosette", "font and spacing", "copyright line", "card stock",
                       "thickness", "light test", "known genuine common from the same set"):
            self.assertIn(wanted, card)
        foil = " ".join([s for s in sections if s["key"] == "foil"][0]["items"]).lower()
        self.assertIn("foil pattern", foil)
        self.assertIn("texture", foil)
        for section in sections:
            self.assertTrue(section["items"], section["key"])

    def test_default_sections(self):
        code, out, _ = run_fx("card-checks")
        self.assertEqual(code, 0)
        out = flat(out)
        self.assertIn("Single card in hand", out)
        self.assertIn("What not to do", out)
        self.assertNotIn("Sealed box or packs", out)
        self.assertIn("is not shown to be real", out)
        code, sealed, _ = run_fx("card-checks", "--sealed")
        self.assertIn("Sealed box or packs", sealed)
        self.assertIn("do not open the box", flat(sealed))
        self.assertNotIn("Single card in hand", sealed)
        code, slab, _ = run_fx("card-checks", "--slab")
        self.assertIn("Graded slab in hand", slab)
        code, everything, _ = run_fx("card-checks", "--all", "--sources")
        for title in ("Single card in hand", "Graded slab in hand", "Sealed box or packs", "Sources"):
            self.assertIn(title, everything)

    def test_card_notes_are_reports_with_a_source(self):
        code, out, _ = run_fx("card-checks", "--code", "op05-119")
        self.assertEqual(code, 0)
        out = flat(out)
        self.assertIn("reports, not certainties", out)
        self.assertIn("Reported by CGC (2024-08-08)", out)
        self.assertIn("strong blue", out)
        self.assertIn("https://www.cgcgrading.com/news/articles/", out)
        self.assertIn("10 versions in the index", out)
        code, none, _ = run_fx("card-checks", "--code", "OP01-001")
        self.assertIn("No card-specific note with a source is recorded for OP01-001", flat(none))
        code, data, _ = run_fx("card-checks", "--code", "OP06-118", "--json")
        notes = json.loads(data)["card_notes"]
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0]["source_detail"]["url"].startswith("https://"))

    def test_every_card_note_has_who_when_and_where(self):
        sources = self.refs["sources"]
        self.assertTrue(self.refs["card_notes"])
        for note in self.refs["card_notes"]:
            with self.subTest(code=note["code"]):
                self.assertTrue(note["reported_by"])
                self.assertRegex(note["date"], r"^\d{4}-\d{2}-\d{2}$")
                self.assertIn(note["source"], sources)
                self.assertTrue(sources[note["source"]]["url"].startswith("https://"))
                self.assertTrue(note["points"])
                self.assertTrue(note["limits"])

    def test_a_note_whose_code_the_index_contradicts_says_so(self):
        notes = [n for n in self.refs["card_notes"] if n.get("code_unconfirmed")]
        self.assertTrue(notes)
        for note in notes:
            self.assertIn("not confirmed", note["limits"])
        self.assertEqual(self.index.versions("OP11-119")[0]["name"], "Koby")
        self.assertEqual(self.index.versions("OP11-118")[0]["name"], "Monkey.D.Luffy")


# ------------------------------------------------------------------ reference tables and repo rules

class TestReferences(Base):
    def all_flags(self):
        return self.refs["text_flags"] + self.refs["input_flags"] + self.refs["observed_flags"]

    def test_flags_are_complete(self):
        ids = [f["id"] for f in self.all_flags()]
        self.assertEqual(len(ids), len(set(ids)))
        sources = self.refs["sources"]
        for flag in self.all_flags():
            with self.subTest(flag=flag["id"]):
                self.assertTrue(flag["label"])
                self.assertTrue(flag["reason"])
                weights = [t["weight"] for t in flag["tiers"]] if "tiers" in flag else [flag["weight"]]
                for weight in weights:
                    self.assertIsInstance(weight, int)
                    self.assertTrue(1 <= weight <= 50)
                for sid in flag.get("sources") or []:
                    self.assertIn(sid, sources)
                self.assertTrue(flag.get("sources") or flag.get("basis"),
                                "a flag needs a source or a stated basis")

    def test_sources_are_dated_and_linked(self):
        self.assertRegex(self.refs["checked"], r"^\d{4}-\d{2}-\d{2}$")
        for sid, src in self.refs["sources"].items():
            with self.subTest(source=sid):
                self.assertTrue(src["url"].startswith("https://"))
                self.assertTrue(src["title"])
                self.assertTrue(src["published"])
                self.assertTrue(src["read"])
        for gid, grader in self.graders["graders"].items():
            with self.subTest(grader=gid):
                self.assertTrue(grader["lookup_page"].startswith("https://"))
                re.compile(grader["cert_pattern"])
                self.assertTrue(grader["deep_link_status"])
        self.assertRegex(self.graders["checked"], r"^\d{4}-\d{2}-\d{2}$")

    def test_bands_cover_0_to_100(self):
        bands = self.refs["bands"]
        self.assertEqual([b["band"] for b in bands], ["low", "medium", "high"])
        self.assertEqual(bands[0]["min"], 0)
        self.assertEqual(bands[-1]["max"], 100)
        for left, right in zip(bands, bands[1:]):
            self.assertEqual(left["max"] + 1, right["min"])

    def test_patterns_compile_and_never_match_nothing(self):
        for flag in self.refs["text_flags"]:
            for key in ("patterns", "patterns_literal"):
                for pattern in flag.get(key) or []:
                    re.compile(pattern)
                    self.assertFalse(re.compile(pattern).match(""), pattern)

    def test_flags_table_lists_every_flag(self):
        code, out, _ = run("flags")
        self.assertEqual(code, 0)
        for flag in self.all_flags():
            self.assertIn(flag["id"], out)
        self.assertIn("card-skill by Jakeschincariol, MIT", flat(out))
        code, data, _ = run("flags", "--json")
        self.assertEqual(len(json.loads(data)["flags"]), len(self.all_flags()))

    def test_the_tool_has_no_network_code_and_only_the_standard_library(self):
        source = TOOL.read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 8))
        allowed = {"argparse", "json", "os", "re", "sys", "textwrap", "unicodedata", "decimal", "pathlib"}
        seen = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                seen.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                seen.add((node.module or "").split(".")[0])
        self.assertTrue(seen <= allowed, seen - allowed)
        for word in ("urlopen", "urllib", "socket", "http.client", "requests", "subprocess"):
            self.assertNotIn(word, source)

    def test_skill_file(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        self.assertTrue(match, "SKILL.md needs YAML frontmatter")
        front = match.group(1)
        name = re.search(r"^name:\s*(.+)$", front, re.M).group(1).strip()
        self.assertEqual(name, "bounty-check")
        self.assertEqual(name, SKILL.name)
        desc = re.search(r"^description:\s*(.+)$", front, re.M).group(1).strip().strip('"')
        self.assertLess(len(desc), 900)
        for wanted in ("One Piece Card Game", "OPTCG", "is this fake", "is this card real", "is this legit",
                       "resealed box", "fake slab", "check this listing"):
            self.assertIn(wanted, desc)
        body = text[match.end():]
        for wanted in ("fakecheck.py exists", "fakecheck.py listing", "fakecheck.py slab",
                       "fakecheck.py card-checks", "## Never", "bounty",
                       "Data: Bountypedia card index (bountypedia.com) and the public sources named above",
                       "buyer protection"):
            self.assertIn(wanted, body)

    def test_text_style(self):
        files = [SKILL / "SKILL.md", REFS / "checks.md", REFS / "red-flags.json", REFS / "graders.json", TOOL]
        for path in files:
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("\u2014", text, "no em dash")
                self.assertNotIn("\u2013", text, "no en dash")
                self.assertFalse(re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", text), "no emoji")
                for path_word in ("C:/Users", "C:\\\\Users", "/Users/"):
                    self.assertNotIn(path_word, text)

    def test_fixtures_are_small(self):
        for path in FIX.iterdir():
            self.assertLess(path.stat().st_size, 40 * 1024, path.name)
        self.assertTrue((FIX / "ABOUT.txt").is_file())


# ------------------------------------------------------------------ fixes from the review of 2026-12-21

# Rows copied unchanged from the real index (skills/bounty/data/cards-index.json, generated 2026-12-21).
# The prize version carries "(Parallel)" in its name: it is the same card, not another one.
SHANKS_ROWS = [
    {"c": "OP01-120", "n": "Shanks", "s": "optcg/op-01", "g": "op01-120", "ja": "シャンクス",
     "r": "Secret Rare", "k": "Character", "col": "Red"},
    {"c": "OP01-120", "n": "Shanks", "s": "optcg/op-01", "g": "op01-120-p1", "ja": "シャンクス",
     "r": "Secret Rare (Parallel)", "k": "Character", "col": "Red", "of": "optcg/op-01/op01-120"},
    {"c": "OP01-120", "n": "Shanks", "s": "optcg/prb-01", "g": "op01-120-r1", "ja": "シャンクス",
     "r": "Secret Rare (Reprint)", "k": "Character", "col": "Red", "of": "optcg/op-01/op01-120"},
    {"c": "OP01-120", "n": "Shanks (Parallel)", "s": "optcg/flagship-battle", "g": "op01-120-p4",
     "ja": "シャンクス", "r": "Secret Rare (Parallel 4)", "y": 2023, "m": 7,
     "d": "Winner prize of the July 2023 Flagship Battles.", "k": "Character", "col": "Red",
     "of": "optcg/op-01/op01-120"},
]


class TestReviewFixes(Base):
    def shanks_index(self):
        data = json.loads((FIX / "cards-index.json").read_text(encoding="utf-8"))
        data["cards"] = SHANKS_ROWS
        return fc.Index(data, "memory")

    # --- exists

    def test_version_suffix_in_a_name_is_not_another_card(self):
        self.assertEqual(fc.base_name("Shanks (Parallel)"), "Shanks")
        self.assertEqual(fc.base_name("Usopp (Reprint 2)"), "Usopp")
        self.assertEqual(fc.base_name("Mr.2.Bon.Kurei(Bentham)"), "Mr.2.Bon.Kurei(Bentham)")
        index = self.shanks_index()
        result = fc.check_exists(index, "OP01-120")
        self.assertEqual(result["names"], ["Shanks"])
        self.assertIn("4 versions of Shanks", result["summary"])
        self.assertNotIn("different cards", result["summary"])
        self.assertFalse(any("share the code" in n for n in result["notes"]))
        # with a set, every version stays listed and the numbers point at the list
        narrowed = fc.check_exists(index, "OP01-120", rarity="parallel", set_name="OP01")
        self.assertEqual(narrowed["version_count"], 4)
        by_check = dict((c["check"], c) for c in narrowed["checks"])
        self.assertEqual(by_check["set"]["versions"], [1, 2])
        self.assertEqual(by_check["rarity"]["versions"], [2, 4])
        self.assertEqual(by_check["rarity and set together"]["versions"], [2])
        listing = fc.score_listing(self.refs, {"title": "OP01-120 Shanks SEC parallel"}, index)
        self.assertEqual(listing["codes"][0]["names"], ["Shanks"])

    def test_shared_code_numbers_point_at_the_list_printed(self):
        narrowed = fc.check_exists(self.index, "1", set_name="animetopia", rarity="normal")
        count = narrowed["version_count"]
        self.assertEqual(count, 3)
        for check in narrowed["checks"]:
            for number in check.get("versions") or []:
                self.assertTrue(1 <= number <= count)
            self.assertNotIn("of 4 versions", check["detail"])
        self.assertTrue(any("4 cards carry the code 1" in n for n in narrowed["notes"]))

    def test_rarity_the_index_does_not_record_is_unknown_not_a_mismatch(self):
        result = fc.check_exists(self.index, "1", set_name="animetopia", rarity="normal")
        check = [c for c in result["checks"] if c["check"] == "rarity"][0]
        self.assertEqual(check["result"], "unknown")
        self.assertEqual(result["status"], "found")
        self.assertFalse(result["risk_sign"])

    def test_one_digit_set_number_gets_a_hint(self):
        result = fc.check_exists(self.index, "OP5-119")
        self.assertEqual(result["status"], "not_in_index")
        self.assertEqual(result["did_you_mean"], "OP05-119")
        self.assertTrue(any("OP05-119 is in the index" in n for n in result["notes"]))
        self.assertNotIn("did_you_mean", fc.check_exists(self.index, "OP5-777"))

    # --- money and numbers

    def test_dot_before_three_digits_is_a_thousands_separator(self):
        self.assertEqual(fc.parse_money("230.000"), Decimal("230000"))
        self.assertEqual(fc.parse_money("1.250"), Decimal("1250"))
        self.assertEqual(fc.parse_money("1.250.000"), Decimal("1250000"))
        self.assertEqual(fc.parse_money("€ 1.250"), Decimal("1250"))
        self.assertEqual(fc.parse_money("0.500"), Decimal("0.500"))
        self.assertEqual(fc.parse_money("12.50"), Decimal("12.50"))
        self.assertEqual(fc.parse_money("1250.5"), Decimal("1250.5"))
        self.assertEqual(fc.parse_money("99.125", dot_thousands=False), Decimal("99.125"))
        # a number that comes from JSON is taken as it is
        self.assertEqual(fc.parse_money(1.125), Decimal("1.125"))
        self.assertEqual(fc.parse_money(120), Decimal("120"))
        with self.assertRaises(fc.ToolError):
            fc.parse_money(True)
        with self.assertRaises(fc.ToolError):
            fc.parse_money(-3)
        jp = self.score(title="OP05-119 ルフィ", price="230.000", currency="JPY", market_price="250000")
        self.assertEqual(jp["price"]["amount"], "230000")
        self.assertNotIn("price_under_market", self.flag_ids(jp))
        self.assertTrue(any('"230.000" was read as 230,000' in n for n in jp["notes"]))
        plain = self.score(title="OP05-119 Luffy", price="230000", currency="JPY", market_price="250000")
        self.assertFalse(any("thousands separator" in n for n in plain["notes"]))

    def test_seller_numbers_as_people_type_them(self):
        def weights(**kw):
            result = self.score(title="OP05-119 Luffy", **kw)
            return dict((f["id"], f["weight"]) for f in result["flags"])
        self.assertEqual(weights(seller_feedback="2,100"), {})
        self.assertEqual(weights(seller_feedback="1 250"), {})
        self.assertEqual(weights(seller_feedback=12.0), {"seller_feedback_low": 6})
        for bad in ("12.5", "many", True):
            with self.subTest(bad=bad):
                with self.assertRaises(fc.ToolError):
                    self.score(title="OP05-119 Luffy", seller_feedback=bad)
        with self.assertRaises(fc.ToolError):
            self.score(title="OP05-119 Luffy", seller_positive_pct="995")
        self.assertEqual(weights(seller_positive_pct="100"), {})
        self.assertEqual(weights(seller_positive_pct="97.125"), {"seller_positive_low": 8})

    def test_high_value_check_says_when_it_has_no_threshold(self):
        result = self.score(title="OP05-119 Luffy", price="7000", currency="MYR", seller_feedback=0,
                            seller_age_days=2)
        self.assertNotIn("high_value_new_seller", self.flag_ids(result))
        self.assertTrue(any("no threshold is recorded for MYR" in n for n in result["notes"]))
        quiet = self.score(title="OP05-119 Luffy", price="7000", currency="MYR", seller_feedback=900)
        self.assertFalse(any("no threshold" in n for n in quiet["notes"]))

    # --- raw card, slab, and the price that goes with each

    def test_raw_card_that_names_a_grade_is_not_a_slab(self):
        title = "OP05-119 Luffy Manga Alt Art SEC Japanese raw NM - PSA 10 sells for $16,200"
        raw = self.score(title=title, price="$800", currency="USD")
        self.assertEqual(raw["item_type"], "single")
        self.assertTrue(raw["raw_with_grade"])
        self.assertNotIn("slab_no_cert", self.flag_ids(raw))
        self.assertTrue(any("Read as a raw card" in n and "PSA 10" in n for n in raw["notes"]))
        self.assertFalse(any("fakecheck.py slab" in s for s in raw["next_steps"]))
        for other in ("OP05-119 Luffy ungraded, would be a BGS 9.5", "OP05-119 Luffy never slabbed PSA 9 comp",
                      "OP05-119 ルフィ 未鑑定 PSA10 と同等"):
            with self.subTest(title=other):
                self.assertEqual(self.score(title=other)["item_type"], "single")
        # a slab stays a slab: cert given, cert in the text, or no word that says raw
        self.assertEqual(self.score(title=title, cert="12345678")["item_type"], "slab")
        self.assertEqual(self.score(title="PSA 10 OP05-119 Luffy cert 12345678, raw copy also for sale")["item_type"], "slab")
        self.assertEqual(self.score(title="PSA 10 OP05-119 Luffy, not raw")["item_type"], "slab")
        self.assertEqual(self.score(title="OP05-119 Luffy with price tag 5 dollars")["item_type"], "single")
        self.assertEqual(self.score(title="OP05-119 Luffy TAG 10")["item_type"], "slab")

    def test_raw_price_is_not_compared_with_a_slab_price(self):
        title = "OP05-119 Luffy manga raw NM, PSA 10 sells for $16,200"
        mixed = self.score(title=title, price="800", currency="USD", market_price="16200",
                           market_source="PSA 10 last sale", market_date="2026-12-01")
        self.assertEqual(mixed["score"], 0)
        self.assertNotIn("price_under_market", self.flag_ids(mixed))
        self.assertTrue(any("graded copy" in n and "raw card" in n for n in mixed["not_checked"]))
        self.assertEqual(mixed["market_price"]["kind"], "PSA 10 last sale, data date 2026-12-01")
        same = self.score(title=title, price="800", currency="USD", market_price="4000",
                          market_source="raw NM sold average", market_date="2026-12-01")
        self.assertIn("price_under_market", self.flag_ids(same))
        slab_vs_raw = self.score(title="PSA 10 OP05-119 Luffy manga", cert="12345678", price="800",
                                 currency="USD", market_price="4000", market_source="ungraded NM sold average")
        self.assertNotIn("price_under_market", self.flag_ids(slab_vs_raw))
        self.assertTrue(any("raw copy" in n and "graded card" in n for n in slab_vs_raw["not_checked"]))
        slab_vs_slab = self.score(title="PSA 10 OP05-119 Luffy manga", cert="12345678", price="800",
                                  currency="USD", market_price="16200", market_source="PSA 10 last sale")
        self.assertIn("price_under_market", self.flag_ids(slab_vs_slab))

    def test_asking_prices_given_as_the_market_are_called_out(self):
        result = self.score(title="OP05-119 Luffy", price="500", currency="USD", market_price="800",
                            market_source="eBay active listings")
        self.assertTrue(any("asking prices" in n and "not a sale" in n for n in result["notes"]))
        sold = self.score(title="OP05-119 Luffy", price="500", currency="USD", market_price="800",
                          market_source="eBay sold, 3 sales average")
        self.assertFalse(any("asking prices" in n for n in sold["notes"]))

    def test_cert_number_is_not_asked_for_twice(self):
        found = self.score(title="PSA 10 OP05-119 Luffy manga cert 98765432")
        self.assertEqual(found["cert"], "98765432")
        self.assertFalse(any(q.startswith("What is the cert number") for q in found["questions"]))
        self.assertTrue(any("whole label" in q for q in found["questions"]))
        missing = self.score(title="PSA 10 OP05-119 Luffy manga")
        self.assertTrue(any(q.startswith("What is the cert number") for q in missing["questions"]))
        # a cert number at the end of a phrase is still a cert number; an amount is not one
        for title in ("PSA 10 OP05-119 Luffy manga, cert 98765432.", "PSA 10 OP05-119 Luffy (98765432), fast shipping"):
            with self.subTest(title=title):
                result = self.score(title=title)
                self.assertEqual(result["cert"], "98765432")
                self.assertNotIn("slab_no_cert", self.flag_ids(result))
        for title in ("PSA 10 OP05-119 Luffy manga, worth 16,200,000 yen", "PSA 10 OP05-119 Luffy 1234567.50 JPY"):
            with self.subTest(title=title):
                result = self.score(title=title)
                self.assertIsNone(result["cert"])
                self.assertIn("slab_no_cert", self.flag_ids(result))

    # --- what kind of item, where from, how paid

    def test_soft_sealed_words_next_to_a_card_code_are_a_single_card(self):
        self.assertEqual(self.score(title="P-001 ルフィ プロモ 未開封")["item_type"], "single")
        self.assertEqual(self.score(title="Carte OP05-119 Luffy SEC, envoi sous carton rigide")["item_type"], "single")
        self.assertEqual(self.score(title="OP05-119 ルフィ デッキボックス付き")["item_type"], "single")
        self.assertEqual(self.score(title="ワンピースカード OP-09 新品未開封")["item_type"], "sealed")
        self.assertEqual(self.score(title="ワンピースカード 四皇 ボックス")["item_type"], "sealed")
        self.assertEqual(self.score(title="OP05-119 Luffy + OP-05 booster box")["item_type"], "sealed")

    def test_sealed_field_of_a_listing_file(self):
        for value, kind in (("false", "single"), ("no", "single"), (False, "single"), (0, "single"),
                            ("yes", "sealed"), ("true", "sealed"), (True, "sealed")):
            with self.subTest(value=value):
                self.assertEqual(self.score(title="OP05-119 Luffy", sealed=value)["item_type"], kind)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "listing.json"
            path.write_text(json.dumps({"title": "OP05-119 Luffy", "sealed": "false"}), encoding="utf-8")
            code, out, _ = run_fx("listing", "--input", str(path), "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["item_type"], "single")

    def test_observed_given_as_one_string(self):
        result = self.score(title="PSA 10 OP05-119 Luffy", observed="cert-hidden, label_off")
        self.assertEqual(sorted(self.flag_ids(result)), ["slab_cert_hidden", "slab_label_off"])

    def test_ships_from_takes_country_names(self):
        for place in ("China", "hong kong", "CN", "中国"):
            with self.subTest(place=place):
                self.assertIn("ships_from_soft", self.flag_ids(self.score(title="OP05-119 Luffy", ships_from=place)))
        self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", ships_from="Japan")), [])
        odd = self.score(title="OP05-119 Luffy", ships_from="somewhere in Asia")
        self.assertEqual(self.flag_ids(odd), [])
        self.assertTrue(any("not a two-letter country code" in n for n in odd["notes"]))

    def test_payment_names_as_people_type_them(self):
        for pay in ("PayPal Goods and Services", "paypal g&s", "credit card", "checkout"):
            with self.subTest(pay=pay):
                self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", payment=pay)), [])
        for pay in ("PayPal Friends and Family", "paypal f&f", "Western Union", "cash app"):
            with self.subTest(pay=pay):
                self.assertEqual(self.flag_ids(self.score(title="OP05-119 Luffy", payment=pay)), ["unprotected_payment"])

    def test_listing_in_another_language_says_the_index_is_japanese(self):
        en = self.score(title="OP05-119 Luffy SEC manga english")
        self.assertTrue(any("index of Japanese-version cards" in n and "EN" in n for n in en["notes"]))
        jp = self.score(title="OP05-119 Luffy SEC manga japanese")
        self.assertFalse(any("index of Japanese-version cards" in n for n in jp["notes"]))
        code, out, _ = run_fx("listing", "--title", "OP05-119 Luffy SEC manga english")
        self.assertIn("index of Japanese-version cards", flat(out))


# ------------------------------------------------------------------ other agents, other systems

JP_TITLE = "\u30ef\u30f3\u30d4\u30fc\u30b9\u30ab\u30fc\u30c9 OP05-119 \u30eb\u30d5\u30a3 \u30ec\u30d7\u30ea\u30ab"  # "... replica"


@contextlib.contextmanager
def stdin_from(stream):
    old = sys.stdin
    sys.stdin = stream
    try:
        yield
    finally:
        sys.stdin = old


@contextlib.contextmanager
def no_home():
    """Path.home() fails, as in a service or a container with no home folder."""
    with mock.patch.object(Path, "home", side_effect=RuntimeError("Could not determine home directory.")) as home:
        yield home


@contextlib.contextmanager
def env_without(name):
    old = os.environ.pop(name, None)
    try:
        yield
    finally:
        if old is not None:
            os.environ[name] = old


class TestPortability(unittest.TestCase):

    def test_home_dir_is_none_when_there_is_none(self):
        for error in (RuntimeError("no home"), KeyError("HOME"), OSError("no passwd entry")):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(Path, "home", side_effect=error):
                    self.assertIsNone(fc.home_dir())
        with mock.patch.object(Path, "home", return_value=Path(tempfile.gettempdir()) / "a-home"):
            self.assertIsNotNone(fc.home_dir())

    def test_home_is_not_asked_when_the_copy_next_to_the_script_exists(self):
        beside = fc.SCRIPT_DIR.parent.parent / "bounty" / "data" / fc.INDEX_FILE
        self.assertTrue(beside.is_file(), "the pack ships the card index in skills/bounty/data/")
        with env_without("BOUNTY_DATA_DIR"), no_home() as home:
            places = fc.index_candidates()
            index = fc.load_index()
        self.assertEqual(places, [beside])
        self.assertIsNotNone(index)
        home.assert_not_called()

    def test_no_home_and_no_index_skips_the_home_place(self):
        with tempfile.TemporaryDirectory() as folder:
            lonely = Path(folder) / "bounty-check" / "scripts"
            with env_without("BOUNTY_DATA_DIR"), no_home(), mock.patch.object(fc, "SCRIPT_DIR", lonely):
                places = fc.index_candidates()
                self.assertEqual(places, [Path(folder) / "bounty" / "data" / fc.INDEX_FILE])
                code, out, err = run("exists", "OP05-119")
                self.assertEqual(code, 2)
                self.assertIn("Card index not found", err)
                self.assertNotIn("Traceback", err)
                code, out, err = run("listing", "--title", "OP05-119 Luffy SEC", "--json")
                self.assertEqual(code, 0)
                self.assertIn("code check was skipped", flat(out))
            # with a home folder, the cache place is listed after the copy next to the script
            with env_without("BOUNTY_DATA_DIR"), mock.patch.object(fc, "SCRIPT_DIR", lonely), \
                    mock.patch.object(Path, "home", return_value=Path(folder) / "home"):
                places = fc.index_candidates()
                self.assertEqual(len(places), 2)
                self.assertEqual(places[1].parts[-3:], (".cache", "bounty-skill", fc.INDEX_FILE))

    def test_a_tilde_path_without_home_is_kept_as_given(self):
        failing = mock.patch.object(Path, "expanduser", side_effect=RuntimeError("Could not determine home directory."))
        with no_home(), failing:
            self.assertEqual(fc.user_path("~/cards"), Path("~/cards"))
            places = fc.index_candidates("~/cards")
        self.assertEqual(places, [Path("~/cards") / fc.INDEX_FILE])
        # Python 3.8 and 3.9 on Linux and macOS raise KeyError when HOME is unset; some systems OSError
        for error in (KeyError("HOME"), OSError("no passwd entry")):
            with mock.patch.object(Path, "expanduser", side_effect=error):
                self.assertEqual(fc.user_path("~/cards"), Path("~/cards"), repr(error))

    def test_a_checklist_that_cannot_be_opened_is_one_line(self):
        real = Path.read_text

        def read_text(path, *args, **kwargs):
            if path.name == "checks.md":
                raise PermissionError(13, "Permission denied")
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "read_text", read_text):
            code, out, err = run_fx("card-checks")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertIn("checks.md", err)
        self.assertNotIn("Traceback", err)

    def test_stdin_is_read_as_utf8_bytes_whatever_the_console_code_page(self):
        raw = json.dumps({"title": JP_TITLE}, ensure_ascii=False).encode("utf-8")
        for label, data in (("utf-8", raw), ("utf-8 with BOM", b"\xef\xbb\xbf" + raw),
                            ("utf-16", json.dumps({"title": JP_TITLE}, ensure_ascii=False).encode("utf-16"))):
            with self.subTest(label):
                # a console that would decode with cp1252: the tool must not use it
                with stdin_from(io.TextIOWrapper(io.BytesIO(data), encoding="cp1252")):
                    code, out, err = run_fx("listing", "--input", "-", "--json")
                self.assertEqual(code, 0, err)
                result = json.loads(out)
                self.assertEqual(result["title"], JP_TITLE)
                self.assertIn("fake_words", [f["id"] for f in result["flags"]])
                self.assertEqual(result["lang"], "JP")

    def test_stdin_that_is_not_utf8_or_absent_is_one_plain_line(self):
        with stdin_from(io.TextIOWrapper(io.BytesIO(b'{"title": "OP05-119 \xff\xfa"}'), encoding="cp1252")):
            code, out, err = run_fx("listing", "--input", "-")
        self.assertEqual(code, 2)
        self.assertIn("Cannot read the listing from standard input", err)
        self.assertIn("--input FILE", err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        with stdin_from(None):
            code, out, err = run_fx("listing", "--input", "-")
        self.assertEqual(code, 2)
        self.assertIn("No standard input", err)

    def test_listing_file_with_a_byte_order_mark(self):
        with tempfile.TemporaryDirectory() as folder:
            for label, data in (("utf-8-sig", json.dumps({"title": JP_TITLE}, ensure_ascii=False).encode("utf-8-sig")),
                                ("utf-16", json.dumps({"title": JP_TITLE}, ensure_ascii=False).encode("utf-16"))):
                with self.subTest(label):
                    path = Path(folder) / ("listing-%s.json" % label)
                    path.write_bytes(data)
                    code, out, err = run_fx("listing", "--input", str(path), "--json")
                    self.assertEqual(code, 0, err)
                    self.assertEqual(json.loads(out)["title"], JP_TITLE)

    def test_json_output_keeps_utf8(self):
        code, out, _ = run_fx("listing", "--title", JP_TITLE, "--json")
        self.assertEqual(code, 0)
        self.assertIn(JP_TITLE, out)                     # ensure_ascii stays False

    def test_an_unexpected_failure_is_one_line_and_exit_1(self):
        with mock.patch.object(fc, "score_listing", side_effect=ZeroDivisionError("boom")):
            code, out, err = run_fx("listing", "--title", "OP05-119 Luffy")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertNotIn("Traceback", err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("unexpected failure (ZeroDivisionError: boom)", err)


# ------------------------------------------------------------------ "Checked, no sign" and the stop sign

CLEAN = dict(title="OP05-119 Monkey D. Luffy SEC Japanese", price="500", currency="USD", market_price="560",
             market_source="TCGplayer market price, raw", market_date="2026-12-20", seller_feedback="250",
             seller_age_days="900", seller_positive_pct="99.8", photos="own", returns="yes",
             payment="protected", ships_from="JP")


class TestCheckedNoSign(Base):

    def test_every_clean_fact_is_listed(self):
        result = self.score(**CLEAN)
        self.assertEqual(result["flags"], [])
        self.assertEqual(result["checked_no_sign"], [
            "the words of the title and description",
            "price against the market (89% of it)",
            "seller feedback (250 ratings)",
            "seller account age (900 days)",
            "seller positive feedback (99.8%)",
            "high-value check against the seller's history",
            "photos (the seller's own)",
            "returns (accepted)",
            "payment (protected)",
            "ships from (JP)",
            "card code OP05-119 against the index",
        ])

    def test_a_protected_payment_the_text_contradicts_is_not_listed(self):
        result = self.score(**dict(CLEAN, title="OP05-119 Luffy SEC, PayPal friends and family only"))
        self.assertIn("unprotected_payment", self.flag_ids(result))
        self.assertFalse([x for x in result["checked_no_sign"] if x.startswith("payment")], result["checked_no_sign"])

    def test_a_fact_that_raised_a_sign_or_was_not_given_is_not_listed(self):
        listing = dict(CLEAN, seller_feedback="3", photos="stock", payment="friends-and-family")
        del listing["seller_age_days"]
        del listing["returns"]
        result = self.score(**listing)
        clear = " | ".join(result["checked_no_sign"])
        for absent in ("seller feedback", "seller account age", "photos", "returns", "payment"):
            self.assertNotIn(absent, clear)
        self.assertIn("seller positive feedback (99.8%)", result["checked_no_sign"])
        self.assertIn("ships from (JP)", result["checked_no_sign"])
        # a returns "yes" contradicted by the text is not listed as clean
        said = self.score(title="OP05-119 Luffy SEC, no returns", returns="yes")
        self.assertIn("no_returns", self.flag_ids(said))
        self.assertNotIn("returns (accepted)", said["checked_no_sign"])

    def test_text_words_and_code_check_drop_out_when_they_raise_a_sign(self):
        result = self.score(title="OP05-119 Luffy SEC proxy")
        self.assertNotIn("the words of the title and description", result["checked_no_sign"])
        result = self.score(title="OP05-119 Zoro SEC")
        self.assertIn("code_name_mismatch", self.flag_ids(result))
        self.assertNotIn("card code OP05-119 against the index", result["checked_no_sign"])

    def test_cert_number_given_on_a_slab(self):
        result = self.score(title="OP05-119 Luffy SEC PSA 10", cert="12345678")
        self.assertEqual(result["item_type"], "slab")
        self.assertIn("cert number (12345678)", result["checked_no_sign"])
        doubt = self.score(title="OP05-119 Luffy SEC PSA 10", cert="12345678", observed="cert-no-record")
        self.assertNotIn("cert number (12345678)", doubt["checked_no_sign"])

    def test_the_line_is_printed_after_the_signs_found(self):
        args = []
        for key, value in dict(CLEAN, seller_feedback="3").items():
            args += ["--" + key.replace("_", "-"), value]
        for brief in ([], ["--brief"]):
            with self.subTest(brief=bool(brief)):
                code, out, _ = run_fx("listing", *(args + brief))
                self.assertEqual(code, 0)
                text = flat(out)
                self.assertIn("Checked, no sign: the words of the title and description, price against the "
                              "market (89% of it), seller account age (900 days),", text)
                self.assertLess(text.index("Sum of weights"), text.index("Checked, no sign:"))
                self.assertLess(text.index("Checked, no sign:"), text.index("Notes (not scored)"))
                self.assertNotIn("seller feedback (3 ratings)", text)

    def test_the_line_is_printed_with_no_sign_at_all(self):
        args = []
        for key, value in CLEAN.items():
            args += ["--" + key.replace("_", "-"), value]
        code, out, _ = run_fx("listing", *args)
        text = flat(out)
        self.assertNotIn("Risk signs found (each counts once)", text)
        self.assertIn("Checked, no sign: the words of the title and description,", text)
        code, out, _ = run_fx("listing", *(args + ["--json"]))
        self.assertEqual(len(json.loads(out)["checked_no_sign"]), 11)

    def test_nothing_given_prints_no_line(self):
        result = self.score(title="a card")
        self.assertEqual(result["checked_no_sign"], ["the words of the title and description"])
        result = self.score(title="proxy card")
        self.assertEqual(result["checked_no_sign"], [])
        code, out, _ = run_fx("listing", "--title", "proxy card")
        self.assertNotIn("Checked, no sign", out)


class TestStopSign(Base):
    SENTENCE = "The bounty skill stops on this sign whatever the band."

    def test_payment_outside_protection_carries_the_stop(self):
        for source in (dict(payment="friends-and-family"), dict(description="PayPal friends and family only")):
            with self.subTest(source=source):
                result = self.score(title="OP05-119 Luffy SEC", **source)
                self.assertIn("unprotected_payment", self.flag_ids(result))
                self.assertEqual(result["stop_signs"], ["unprotected_payment"])
                self.assertEqual(result["stop_note"], self.SENTENCE)
                self.assertEqual(result["band"], "medium")
                hit = [f for f in result["flags"] if f["id"] == "unprotected_payment"][0]
                self.assertTrue(hit["stops"])

    def test_other_signs_do_not_carry_it(self):
        result = self.score(title="OP05-119 Luffy SEC proxy", payment="protected", photos="stock")
        self.assertEqual(result["stop_signs"], [])
        self.assertIsNone(result["stop_note"])
        self.assertTrue(result["flags"])
        self.assertFalse(any(f["stops"] for f in result["flags"]))
        code, out, _ = run_fx("listing", "--title", "OP05-119 Luffy SEC proxy")
        self.assertNotIn(self.SENTENCE, flat(out))

    def test_the_sentence_is_printed_next_to_the_band(self):
        for brief in ([], ["--brief"]):
            with self.subTest(brief=bool(brief)):
                code, out, _ = run_fx("listing", "--title", "OP05-119 Luffy SEC", "--price", "120",
                                      "--currency", "USD", "--payment", "friends-and-family", *brief)
                self.assertEqual(code, 0)
                text = flat(out)
                self.assertIn("Stop sign: Payment without buyer protection (unprotected_payment). " + self.SENTENCE, text)
                self.assertLess(text.index("Risk score:"), text.index(self.SENTENCE))
                self.assertLess(text.index(self.SENTENCE), text.index("Risk signs found (each counts once)"))
                code, out, _ = run_fx("listing", "--title", "OP05-119 Luffy SEC", "--payment", "zelle", "--json")
                data = json.loads(out)
                self.assertEqual((data["stop_signs"], data["stop_note"]), (["unprotected_payment"], self.SENTENCE))


if __name__ == "__main__":
    unittest.main()
