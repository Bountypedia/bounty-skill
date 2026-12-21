# -*- coding: utf-8 -*-
"""Tests for skills/bounty/scripts/cardid.py. Offline, standard library only.

Run from the repository root:
    python -m unittest discover -s tests -p "test_id.py" -v
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "bounty" / "scripts" / "cardid.py"
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "id"
FIXTURE = FIXTURE_DIR / "cards-index.json"


def _load():
    spec = importlib.util.spec_from_file_location("cardid_under_test", str(SCRIPT))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cardid = _load()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ix = cardid.load_index(str(FIXTURE))
        cls._old_env = os.environ.get("BOUNTY_DATA_DIR")
        os.environ["BOUNTY_DATA_DIR"] = str(FIXTURE_DIR)
        cls._old_today = os.environ.get("BOUNTY_TODAY")
        os.environ["BOUNTY_TODAY"] = "2026-12-21"        # the day the fixture index was generated

    @classmethod
    def tearDownClass(cls):
        if cls._old_env is None:
            os.environ.pop("BOUNTY_DATA_DIR", None)
        else:
            os.environ["BOUNTY_DATA_DIR"] = cls._old_env
        if cls._old_today is None:
            os.environ.pop("BOUNTY_TODAY", None)
        else:
            os.environ["BOUNTY_TODAY"] = cls._old_today

    def run_cli(self, *argv):
        """(exit code, output) of one command, on the fixture index."""
        return cardid.run(list(argv))

    def run_json(self, *argv):
        code, text = cardid.run(list(argv) + ["--json"])
        return code, json.loads(text)


class TestNormalisation(Base):
    def test_code_key_ignores_case_spaces_dashes_dots_underscores(self):
        want = cardid.norm_code("OP05-119")
        for typed in ("op05119", "OP-05-119", "op05 119", "Op05.119", "OP05_119", " op05-119 ",
                      u"ＯＰ０５－１１９", u"OP05\u2013119"):
            self.assertEqual(cardid.norm_code(typed), want, typed)
        self.assertEqual(cardid.norm_code("C-A2"), cardid.norm_code("c a2"))
        self.assertEqual(cardid.norm_code("C-A2"), "CA2")

    def test_loose_key_drops_leading_zeros_but_keeps_numbers_apart(self):
        self.assertEqual(cardid.loose_code("C-01"), cardid.loose_code("c1"))
        self.assertEqual(cardid.loose_code("C001"), cardid.loose_code("C1"))
        self.assertNotEqual(cardid.loose_code("OP01-012"), cardid.loose_code("OP10-12"))
        self.assertNotEqual(cardid.norm_code("C01"), cardid.norm_code("C001"))

    def test_fold_removes_accents_and_punctuation(self):
        self.assertEqual(cardid.fold(u"Bell-mère"), "bell mere")
        self.assertEqual(cardid.fold("Monkey.D.Luffy"), cardid.fold("monkey d. LUFFY"))

    def test_japanese_fold_keeps_voiced_kana(self):
        # an accent-stripping bug would turn ZO into SO
        self.assertNotEqual(cardid.fold_ja(u"ゾロ"), cardid.fold_ja(u"ソロ"))
        self.assertEqual(cardid.fold_ja(u"モンキー・Ｄ・ルフィ"), cardid.fold_ja(u"モンキー・D・ルフィ"))
        self.assertEqual(cardid.fold(u"ゾロ"), u"ゾロ")

    def test_parse_modern_reads_padding_letter_o_and_suffix(self):
        self.assertEqual(cardid.parse_modern("op5-119")["code"], "OP05-119")
        fixed = cardid.parse_modern("OPO5-119")
        self.assertEqual((fixed["code"], fixed["fixed"]), ("OP05-119", True))
        self.assertEqual(cardid.parse_modern("P-1")["code"], "P-001")
        suf = cardid.parse_modern("OP05-119_p1")
        self.assertEqual((suf["code"], suf["suffix"], suf["fixed"]), ("OP05-119", "p1", False))
        self.assertEqual(cardid.parse_modern("prb01 001")["code"], "PRB01-001")
        self.assertIsNone(cardid.parse_modern("C-A2"))
        self.assertIsNone(cardid.parse_modern("Luffy"))


class TestCode(Base):
    def test_every_spelling_gives_the_ten_versions_of_op05_119(self):
        for typed in ("OP05-119", "op05119", "OP-05-119", "op05 119", u"ＯＰ０５－１１９"):
            res = cardid.lookup_code(self.ix, typed)
            self.assertTrue(res["found"], typed)
            self.assertEqual(res["match"], "exact", typed)
            self.assertEqual(res["counts"]["versions"], 10, typed)
            self.assertEqual(res["counts"]["cards"], 1, typed)
            self.assertEqual(res["counts"]["sets"], 5, typed)
        slugs = set(c["slug"] for c in res["cards"])
        self.assertEqual(slugs, {"op05-119", "op05-119-p1", "op05-119-p2", "op05-119-p3",
                                 "op05-119-r1", "op05-119-r2", "op05-119-p5", "op05-119-p6",
                                 "op05-119-p7", "op05-119-p8"})

    def test_base_version_is_marked_and_listed_first(self):
        res = cardid.lookup_code(self.ix, "OP05-119")
        bases = [c for c in res["cards"] if c["base"]]
        self.assertEqual(len(bases), 1)
        first = res["cards"][0]
        self.assertEqual(first["slug"], "op05-119")
        self.assertTrue(first["base"])
        self.assertIsNone(first["version_of"])
        self.assertEqual(first["rarity"], "Secret Rare")
        self.assertEqual(first["set"], "optcg/op-05")
        self.assertEqual((first["year"], first["month"], first["date_from"]), (2023, 8, "set"))
        p1 = [c for c in res["cards"] if c["slug"] == "op05-119-p1"][0]
        self.assertFalse(p1["base"])
        self.assertEqual(p1["rarity"], "Secret Rare (Parallel)")
        self.assertEqual(p1["version_of"]["path"], "optcg/op-05/op05-119")
        self.assertEqual(p1["variant_id"], "OP05-119_p1")
        self.assertEqual([c["n"] for c in res["cards"]], list(range(1, 11)))

    def test_more_than_one_version_asks_to_pick(self):
        res = cardid.lookup_code(self.ix, "OP05-119")
        self.assertIn("Pick a version", res["prompt"])
        self.assertIn("10 versions", res["prompt"])
        self.assertIsNone(res["selected"])
        code, text = self.run_cli("code", "OP05-119")
        self.assertEqual(code, 0)
        self.assertIn("Pick a version", text)
        self.assertIn("BASE", text)
        self.assertIn("Secret Rare (Parallel 2)", text)
        self.assertIn("does not say which one is the manga", text)

    def test_promo_shows_distribution_and_card_date(self):
        res = cardid.lookup_code(self.ix, "OP05-119")
        p8 = [c for c in res["cards"] if c["slug"] == "op05-119-p8"][0]
        self.assertIn("2nd Anniversary Set", p8["distribution"])
        self.assertEqual((p8["year"], p8["month"], p8["date_from"]), (2025, 9, "card"))
        self.assertEqual(p8["set_kind"], "promo")

    def test_c_a2_is_the_hyper_battle_promo_zoro(self):
        for typed in ("C-A2", "CA2", "c a2", "c-a2", "C.A2"):
            res = cardid.lookup_code(self.ix, typed)
            self.assertEqual(res["counts"]["versions"], 1, typed)
            c = res["cards"][0]
            self.assertEqual((c["code"], c["name"], c["name_ja"]), ("C-A2", "Zoro", u"ゾロ"))
            self.assertEqual(c["set"], "hyper-battle/promos")
            self.assertEqual(c["line_name"], "Carddass Hyper Battle")
            self.assertEqual(c["set_name"], "Promotional Cards")
            self.assertEqual(c["era"], "vintage")
            self.assertEqual(c["distribution"], "Included inside the Piece 2 DVD & Video Release")
            self.assertEqual(
                c["url"], "https://bountypedia.com/en/one-piece/vintage/hyper-battle/promos/c-a2/")

    def test_url_follows_the_language(self):
        for lang in ("en", "fr", "es", "it"):
            res = cardid.lookup_code(self.ix, "OP05-119", lang=lang)
            self.assertEqual(
                res["cards"][0]["url"],
                "https://bountypedia.com/%s/one-piece/modern/optcg/op-05/op05-119/" % lang)
        code, data = self.run_json("code", "C-A2", "--lang", "fr")
        self.assertIn("/fr/one-piece/vintage/hyper-battle/promos/c-a2/", data["cards"][0]["url"])

    def test_other_modern_codes(self):
        for typed, n in (("P-001", 6), ("p001", 6), ("ST01-012", 8), ("st01012", 8),
                         ("EB01-006", 6), ("PRB01-001", 2), ("prb-01-001", 2),
                         ("OP01-120", 7)):
            res = cardid.lookup_code(self.ix, typed)
            self.assertEqual(res["counts"]["versions"], n, typed)
            self.assertEqual(len([c for c in res["cards"] if c["base"]]), 1, typed)

    def test_versions_without_a_link_still_point_to_the_base(self):
        # P-014 parallels carry no "of" in the index
        res = cardid.lookup_code(self.ix, "P-014")
        self.assertEqual(res["counts"]["versions"], 4)
        self.assertEqual(res["counts"]["cards"], 1)
        bases = [c for c in res["cards"] if c["base"]]
        self.assertEqual([c["slug"] for c in bases], ["p-014"])
        for c in res["cards"]:
            if not c["base"]:
                self.assertEqual(c["version_of"]["path"], "optcg/movies-events-campaigns/p-014")

    def test_versions_stay_together_when_the_base_print_is_missing(self):
        # P-081 has a parallel, a second parallel and a reprint, and no plain print
        res = cardid.lookup_code(self.ix, "P-081")
        self.assertEqual(res["counts"]["versions"], 3)
        self.assertEqual(res["counts"]["cards"], 1)
        self.assertEqual([c["base"] for c in res["cards"]], [False, False, False])
        self.assertEqual([c["version_of"] for c in res["cards"]], [None, None, None])
        self.assertTrue(any("base version of P-081 is not in the index" in n
                            for n in res["notes"]))
        self.assertIn("Pick a version", res["prompt"])
        code, text = self.run_cli("code", "P-081")
        self.assertNotIn("BASE", text)

    def test_duplicated_vintage_code_lists_every_collection(self):
        res = cardid.lookup_code(self.ix, "11")
        self.assertEqual(res["counts"]["versions"], 5)
        self.assertEqual(res["counts"]["cards"], 5)
        self.assertEqual(res["counts"]["lines"], 3)
        lines = set(c["line"] for c in res["cards"])
        self.assertEqual(lines, {"carddass-masters", "visual-adventure", "kizuna-boost"})
        self.assertIn("Pick a card", res["prompt"])
        self.assertIn("3 collections", res["prompt"])
        code, text = self.run_cli("code", "11")
        self.assertIn("Carddass Masters (Bandai) > Series 2", text)
        self.assertIn("Visual Adventure (Bandai) > Part 1", text)

    def test_line_and_era_filters(self):
        res = cardid.lookup_code(self.ix, "11", line="carddass-masters")
        self.assertEqual(res["counts"]["versions"], 3)
        self.assertEqual(set(c["set"] for c in res["cards"]),
                         {"carddass-masters/series-1", "carddass-masters/series-2",
                          "carddass-masters/series-3"})
        code, data = self.run_json("code", "11", "--line", "carddass masters")
        self.assertEqual(data["counts"]["versions"], 3)
        res = cardid.lookup_code(self.ix, "11", era="modern")
        self.assertFalse(res["found"])
        self.assertEqual(res["match"], "outside-filter")
        self.assertTrue(any("none inside the filter" in n for n in res["notes"]))

    def test_two_spellings_of_one_key_are_both_listed(self):
        res = cardid.lookup_code(self.ix, "C10")
        self.assertEqual([c["code"] for c in res["cards"]], ["C10", "C-10"])
        self.assertTrue(any("write this code differently" in n for n in res["notes"]))
        res = cardid.lookup_code(self.ix, "C-10")
        self.assertEqual([c["code"] for c in res["cards"]], ["C-10", "C10"])
        self.assertEqual(res["cards"][0]["line"], "panini")

    def test_zero_padding_is_only_a_flagged_fallback(self):
        exact = cardid.lookup_code(self.ix, "C01")
        self.assertEqual([c["set"] for c in exact["cards"]], ["hyper-battle/first-stage"])
        self.assertEqual(exact["match"], "exact")
        loose = cardid.lookup_code(self.ix, "C1")
        self.assertEqual(loose["match"], "loose")
        self.assertEqual(set(c["code"] for c in loose["cards"]), {"C01", "C001"})
        self.assertTrue(any("Ignoring leading zeros" in n for n in loose["notes"]))

    def test_suffix_url_and_slug_select_one_version(self):
        res = cardid.lookup_code(self.ix, "OP05-119_p2")
        self.assertEqual(res["selected"], "optcg/op-05/op05-119-p2")
        self.assertEqual(res["counts"]["versions"], 10)
        self.assertEqual([c["slug"] for c in res["cards"] if c["selected"]], ["op05-119-p2"])
        self.assertTrue(any("Japanese-release numbering" in n for n in res["notes"]))
        res = cardid.lookup_code(
            self.ix, "https://bountypedia.com/fr/one-piece/modern/optcg/prb-01/op05-119-r1/")
        self.assertEqual(res["selected"], "optcg/prb-01/op05-119-r1")
        res = cardid.lookup_code(self.ix, "optcg/op-01/op01-120-p1")
        self.assertEqual(res["selected"], "optcg/op-01/op01-120-p1")
        res = cardid.lookup_code(self.ix, "op01-120-p4")
        self.assertEqual(res["selected"], "optcg/flagship-battle/op01-120-p4")
        res = cardid.lookup_code(self.ix, "OP05-119_p9")
        self.assertIsNone(res["selected"])
        self.assertEqual(res["counts"]["versions"], 10)
        self.assertTrue(any("No version" in n for n in res["notes"]))

    def test_misread_codes_are_reported_not_guessed(self):
        res = cardid.lookup_code(self.ix, "OPO5-119")
        self.assertEqual(res["match"], "read-as")
        self.assertEqual(res["read_as"], "OP05-119")
        self.assertTrue(any("letter O typed for zero" in n for n in res["notes"]))
        res = cardid.lookup_code(self.ix, "P-1")
        self.assertEqual((res["match"], res["read_as"]), ("read-as", "P-001"))

    def test_unknown_code_finds_nothing_and_says_so(self):
        res = cardid.lookup_code(self.ix, "OP99-999")
        self.assertFalse(res["found"])
        self.assertEqual(res["cards"], [])
        self.assertTrue(any("not in the index" in n for n in res["notes"]))
        code, text = self.run_cli("code", "OP99-999")
        self.assertEqual(code, 1)
        self.assertIn("Nothing was assumed", text)
        res = cardid.lookup_code(self.ix, "OP05-11")
        self.assertFalse(res["found"])
        self.assertIn("OP05-119", [s["code"] for s in res["suggestions"]])

    def test_reprint_under_another_code_is_linked_both_ways(self):
        rc = cardid.lookup_code(self.ix, "RC-01")["cards"][0]
        self.assertFalse(rc["base"])
        self.assertEqual(rc["version_of"]["code"], "C05")
        self.assertEqual(rc["version_of"]["path"], "hyper-battle/first-stage/c05")
        c05 = cardid.lookup_code(self.ix, "C05")["cards"][0]
        self.assertTrue(c05["base"])
        self.assertEqual([r["code"] for r in c05["reprinted_as"]], ["RC-01"])
        code, text = self.run_cli("code", "C05")
        self.assertIn("Also reprinted as RC-01", text)

    def test_text_output_carries_no_price(self):
        for argv in (("code", "OP05-119"), ("code", "11"), ("search", "luffy"),
                     ("parse", "One Piece OP05-119 Luffy SEC Manga Alt Art PSA 10 Japanese")):
            code, text = self.run_cli(*argv)
            for sign in ("$", u"€", u"¥", "USD", "EUR", "JPY"):
                self.assertNotIn(sign, text, argv)
            self.assertIn("Data: Bountypedia card index (https://bountypedia.com), generated "
                          "2026-12-21", text)


class TestSearch(Base):
    def test_exact_name_comes_first(self):
        res = cardid.search_cards(self.ix, "shanks")
        first = res["results"][0]
        self.assertEqual((first["code"], first["slug"]), ("OP01-120", "op01-120"))
        self.assertEqual(first["match"], "exact name")
        self.assertEqual(first["versions_in_family"], 7)
        self.assertEqual(res["counts"]["cards"], 7)
        self.assertEqual(res["counts"]["entries"], 1)

    def test_modern_is_listed_before_vintage_and_both_show(self):
        res = cardid.search_cards(self.ix, "luffy", limit=6)
        eras = [r["era"] for r in res["results"]]
        self.assertIn("modern", eras)
        self.assertIn("vintage", eras)
        self.assertEqual(eras, sorted(eras, key=lambda e: 0 if e == "modern" else 1))
        self.assertEqual(len(eras), 6)
        self.assertGreater(res["counts"]["modern_cards"], 0)
        self.assertGreater(res["counts"]["vintage_cards"], 0)
        code, text = self.run_cli("search", "luffy", "--limit", "6")
        self.assertLess(text.index("Modern ("), text.index("Vintage ("))

    def test_era_and_line_filters(self):
        res = cardid.search_cards(self.ix, "luffy", era="vintage")
        self.assertTrue(res["results"])
        self.assertEqual(set(r["era"] for r in res["results"]), {"vintage"})
        res = cardid.search_cards(self.ix, "luffy", line="carddass-masters")
        self.assertEqual(set(r["line"] for r in res["results"]), {"carddass-masters"})
        self.assertEqual(len(res["results"]), 2)
        code, data = self.run_json("search", "luffy", "--line", "hyper battle")
        self.assertEqual(set(r["line"] for r in data["results"]), {"hyper-battle"})

    def test_accents_and_case_do_not_matter(self):
        for typed in ("bell mere", u"BELL-MÈRE", "Bell-mere", u"bell mère"):
            res = cardid.search_cards(self.ix, typed)
            codes = set(r["code"] for r in res["results"])
            self.assertEqual(codes, {"OP02-112", "C167"}, typed)
            self.assertEqual(res["results"][0]["era"], "modern", typed)

    def test_japanese_name_and_title(self):
        res = cardid.search_cards(self.ix, u"ゾロ")
        self.assertEqual([r["code"] for r in res["results"]], ["C-A2"])
        res = cardid.search_cards(self.ix, u"モンキー・D・ルフィ", limit=50)
        self.assertEqual(set(r["code"] for r in res["results"]),
                         {"OP05-119", "P-001", "ST01-012"})
        res = cardid.search_cards(self.ix, "future pirate king")
        self.assertEqual([r["code"] for r in res["results"]], ["C01"])
        self.assertEqual(res["results"][0]["match"], "title")

    def test_every_word_must_match(self):
        res = cardid.search_cards(self.ix, "luffy zzzz")
        self.assertEqual(res["results"], [])
        code, text = self.run_cli("search", "luffy", "zzzz")
        self.assertEqual(code, 1)
        self.assertIn("no card matches every word", text)
        # both words must be there, in the name or in the title
        res = cardid.search_cards(self.ix, "luffy pistol")
        self.assertEqual([(r["code"], r["set"]) for r in res["results"]],
                         [("11", "carddass-masters/series-1"),
                          ("C001", "one-py-berry-match/part-1")])
        res = cardid.search_cards(self.ix, "luffy gumgum")
        self.assertEqual([(r["code"], r["set"]) for r in res["results"]],
                         [("11", "carddass-masters/series-1")])

    def test_versions_are_grouped_unless_asked(self):
        grouped = cardid.search_cards(self.ix, "chopper")
        self.assertEqual(len(grouped["results"]), 1)
        self.assertEqual(grouped["results"][0]["versions_in_family"], 6)
        every = cardid.search_cards(self.ix, "chopper", all_versions=True)
        self.assertEqual(len(every["results"]), 6)
        self.assertEqual(every["results"][0]["slug"], "eb01-006")
        code, text = self.run_cli("search", "chopper")
        self.assertIn("6 versions of this card: run \"code EB01-006\"", text)

    def test_result_rows_carry_code_name_set_rarity_url(self):
        r = cardid.search_cards(self.ix, "sanji")["results"][0]
        self.assertEqual(r["code"], "PRB01-001")
        self.assertEqual(r["name"], "Sanji")
        self.assertEqual(r["set_name"], "PRB-01 One Piece Card The Best")
        self.assertEqual(r["rarity"], "Leader")
        self.assertEqual(r["url"],
                         "https://bountypedia.com/en/one-piece/modern/optcg/prb-01/prb01-001/")


class TestParse(Base):
    def parse(self, text, **kw):
        return cardid.parse_listing(self.ix, text, **kw)

    def test_japanese_vintage_listing(self):
        res = self.parse(u"【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ")
        self.assertEqual([c["code"] for c in res["codes"]], ["C-A2"])
        self.assertIn("hyper-battle", res["hints"]["collections"])
        self.assertEqual(res["hints"]["language"]["stated"], [])
        self.assertEqual(res["hints"]["language"]["text_written_in"], "Japanese")
        g = res["groups"][0]
        self.assertEqual(g["total_candidates"], 1)
        top = g["candidates"][0]
        self.assertEqual((top["path"], top["name"]), ("hyper-battle/promos/c-a2", "Zoro"))
        self.assertEqual(res["confidence"]["card"], "high")
        self.assertEqual(res["confidence"]["version"], "single")
        self.assertTrue(any("Language of the card" in u for u in res["unknown"]))

    def test_english_modern_listing_with_grade_and_variants(self):
        res = self.parse("One Piece OP05-119 Luffy SEC Manga Alt Art PSA 10 Japanese")
        self.assertEqual([c["code"] for c in res["codes"]], ["OP05-119"])
        h = res["hints"]
        self.assertEqual([x["language"] for x in h["language"]["stated"]], ["Japanese"])
        self.assertEqual([(g["kind"], g["grader"], g["grade"]) for g in h["grade"]],
                         [("graded", "PSA", "10")])
        self.assertIn("manga", h["variants"])
        self.assertIn("parallel", h["variants"])
        self.assertEqual([r["label"] for r in h["rarity"]], ["Secret Rare"])
        g = res["groups"][0]
        self.assertEqual(g["total_candidates"], 10)
        top4 = set(c["slug"] for c in g["candidates"][:4])
        self.assertEqual(top4, {"op05-119-p1", "op05-119-p2", "op05-119-p3", "op05-119-p8"})
        self.assertNotIn("op05-119", [c["slug"] for c in g["candidates"][:4]])
        self.assertEqual(res["confidence"]["card"], "high")
        self.assertEqual(res["confidence"]["version"], "open")
        joined = " ".join(res["unknown"])
        self.assertIn("does not label the art", joined)
        self.assertIn("cert number not given", joined)
        self.assertNotIn("No price before that", res["next"])
        self.assertIn("no single price before the version is picked", res["next"])

    def test_japanese_modern_listing_with_parallel(self):
        res = self.parse(u"ワンピースカード OP01-120 シャンクス パラレル")
        self.assertEqual([c["code"] for c in res["codes"]], ["OP01-120"])
        self.assertEqual(list(res["hints"]["variants"]), ["parallel"])
        cands = res["groups"][0]["candidates"]
        self.assertEqual(set(c["slug"] for c in cands[:4]),
                         {"op01-120-p1", "op01-120-p2", "op01-120-p5", "op01-120-p4"})
        for c in cands[:4]:
            self.assertIn("(Parallel", c["rarity"])
        # the Flagship winner print fits the word but is listed after the pack prints
        self.assertEqual(cands[3]["slug"], "op01-120-p4")
        self.assertEqual(res["confidence"]["card"], "high")
        self.assertEqual(res["confidence"]["version"], "open")
        self.assertIn("4 of the 7 versions", res["confidence"]["note"])

    def test_event_words_narrow_to_the_winner_print(self):
        res = self.parse("Shanks OP01-120 Flagship Winner promo sealed EN")
        top = res["groups"][0]["candidates"][0]
        self.assertEqual(top["slug"], "op01-120-p4")
        self.assertEqual(res["confidence"]["version"], "narrowed")
        self.assertEqual([x["language"] for x in res["hints"]["language"]["stated"]], ["English"])
        self.assertIn("flagship", res["hints"]["events"])
        self.assertTrue(any("said to be English" in u for u in res["unknown"]))
        self.assertTrue(any(u.startswith("Sealed") for u in res["unknown"]))

    def test_sp_word_ranks_the_special_prints_first(self):
        res = self.parse(u"ワンピースカード ルフィ OP05-119 PSA10相当 SP")
        cands = res["groups"][0]["candidates"]
        self.assertEqual(set(c["slug"] for c in cands[:3]),
                         {"op05-119-p5", "op05-119-p6", "op05-119-p7"})
        grades = res["hints"]["grade"]
        self.assertEqual(grades[0]["kind"], "claim")
        self.assertTrue(any("Treat it as raw" in u for u in res["unknown"]))

    def test_grade_words(self):
        g = self.parse("OP05-119 Luffy BGS 9.5")["hints"]["grade"][0]
        self.assertEqual((g["kind"], g["grader"], g["grade"]), ("graded", "BGS", "9.5"))
        g = self.parse("OP05-119 Luffy CGC slab")["hints"]["grade"][0]
        self.assertEqual((g["kind"], g["grader"], g["grade"]), ("grader-only", "CGC", None))
        g = self.parse("OP05-119 Luffy PSA 10 candidate")["hints"]["grade"][0]
        self.assertEqual(g["kind"], "claim")
        g = self.parse(u"OP05-119 ルフィ PSA10 鑑定品")["hints"]["grade"][0]
        self.assertEqual((g["kind"], g["grade"]), ("graded", "10"))
        kinds = [g["kind"] for g in
                 self.parse("OP05-119 PSA 10 cert 12345678")["hints"]["grade"]]
        self.assertEqual(sorted(kinds), ["cert", "graded"])
        self.assertEqual(self.parse("OP05-119 Luffy")["hints"]["grade"], [])

    def test_grade_number_is_never_read_as_a_card_code(self):
        res = self.parse(u"カードダスマスターズ ルフィ PSA 10")
        self.assertEqual(res["codes"], [])
        res = self.parse(u"カードダスマスターズ ルフィ No.11 PSA 10")
        self.assertEqual([c["code"] for c in res["codes"]], ["11"])

    def test_language_words(self):
        def stated(text):
            return [x["language"] for x in self.parse(text)["hints"]["language"]["stated"]]
        self.assertEqual(stated(u"OP05-119 ルフィ 英語版"), ["English"])
        self.assertEqual(stated(u"OP05-119 ルフィ 日本語"), ["Japanese"])
        self.assertEqual(stated("OP05-119 Luffy JP"), ["Japanese"])
        self.assertEqual(stated("OP05-119 Luffy English"), ["English"])
        self.assertEqual(stated("OP05-119 Luffy"), [])
        both = self.parse("OP05-119 Luffy Japanese English")
        self.assertTrue(any("names several" in u for u in both["unknown"]))

    def test_collection_words(self):
        def lines(text):
            return list(self.parse(text)["hints"]["collections"])
        self.assertEqual(lines(u"カードダスマスターズ ルフィ"), ["carddass-masters"])
        self.assertEqual(lines(u"ビジュアルアドベンチャー 11"), ["visual-adventure"])
        self.assertEqual(lines(u"ワンピース ハイパーバトル ナミ"), ["hyper-battle"])
        self.assertEqual(lines("One Piece Carddass Hyper Battle Nami"), ["hyper-battle"])
        res = self.parse(u"ワンピース カードダス ルフィ")
        self.assertEqual(list(res["hints"]["collections"]), [])
        self.assertEqual(res["hints"]["carddass_word"], u"カードダス")
        self.assertEqual(res["hints"]["era"], "vintage")

    def test_bare_number_needs_the_collection(self):
        res = self.parse(u"ワンピース ルフィ 11")
        self.assertEqual(res["codes"], [])
        res = self.parse(u"カードダスマスターズ ルフィ No.11 キラ")
        self.assertEqual([c["code"] for c in res["codes"]], ["11"])
        g = res["groups"][0]
        self.assertEqual(g["total_candidates"], 3)
        self.assertEqual(set(c["line"] for c in g["candidates"]), {"carddass-masters"})
        # two series have a Luffy numbered 11: not settled, and said so
        self.assertEqual(res["confidence"]["card"], "low")
        self.assertEqual([c["name"] for c in g["candidates"][:2]], ["Luffy", "Luffy"])
        self.assertTrue(any("Holo / Prism" in f for f in g["candidates"][0]["flags"]))
        res = self.parse(u"ビジュアルアドベンチャー No.11")
        self.assertEqual(res["groups"][0]["candidates"][0]["path"], "visual-adventure/part-1/11")

    def test_shared_code_is_settled_by_collection_and_name(self):
        res = self.parse(u"ハイパーバトル C10 ナミ")
        g = res["groups"][0]
        self.assertEqual([c["path"] for c in g["candidates"]], ["hyper-battle/first-stage/c10"])
        self.assertEqual(res["confidence"]["card"], "high")
        res = self.parse("One Piece C10")
        self.assertEqual(res["groups"][0]["total_candidates"], 2)
        self.assertEqual(res["confidence"]["card"], "low")

    def test_code_and_name_disagreeing_lowers_confidence(self):
        res = self.parse("Shanks OP05-119 PSA 10")
        self.assertEqual(res["confidence"]["card"], "low")
        self.assertIn("Shanks", res["confidence"]["note"])

    def test_code_missing_from_the_index_is_not_replaced_by_a_name_guess(self):
        res = self.parse("One Piece OP22-001 Luffy English BGS 9.5")
        self.assertEqual(res["groups"], [])
        self.assertEqual(res["codes_not_in_index"], ["OP22-001"])
        self.assertEqual(res["confidence"]["card"], "none")
        code, text = self.run_cli("parse", "One Piece OP22-001 Luffy English BGS 9.5")
        self.assertEqual(code, 1)
        self.assertIn("not in the index", text)

    def test_name_only_text_is_low_confidence(self):
        res = self.parse(u"ワンピース シャンクス パラレル 美品")
        self.assertEqual(res["codes"], [])
        g = res["groups"][0]
        self.assertEqual(g["read"], "name-only")
        self.assertEqual(set(c["code"] for c in g["candidates"]), {"OP01-120"})
        self.assertEqual(res["confidence"]["card"], "low")
        self.assertEqual(res["confidence"]["version"], "open")
        res = self.parse("lot of rare japanese cards, mint")
        self.assertEqual(res["groups"], [])
        self.assertEqual(res["confidence"]["card"], "none")

    def test_serial_and_suffix_and_loose_spelling(self):
        res = self.parse("OP5-119 luffy parallel 012/500")
        self.assertEqual([c["code"] for c in res["codes"]], ["OP05-119"])
        self.assertEqual(res["codes"][0]["read"], "read-as")
        self.assertEqual(res["hints"]["variants"]["serial"]["number"], "012/500")
        self.assertEqual(res["confidence"]["card"], "medium")
        res = self.parse("OP05-119 Luffy serial /500")
        self.assertEqual(res["hints"]["variants"]["serial"]["number"], "/500")
        self.assertTrue(any("Serial number" in u for u in res["unknown"]))
        res = self.parse("Luffy OP05-119_p2 japanese")
        self.assertEqual(res["groups"][0]["candidates"][0]["slug"], "op05-119-p2")
        self.assertEqual(res["confidence"]["version"], "stated")

    def test_full_width_and_spaced_codes(self):
        for text in (u"ＯＰ０５－１１９ ルフィ", u"OP05 119 ルフィ", u"op05-119 ルフィ", u"OP05ー119 ルフィ",
                     u"【OP05-119】ルフィ"):
            res = self.parse(text)
            self.assertEqual([c["code"] for c in res["codes"]], ["OP05-119"], text)
        res = self.parse(u"ルフィ P-001 プロモ")
        self.assertEqual([c["code"] for c in res["codes"]], ["P-001"])
        self.assertIn("promo", res["hints"]["variants"])

    def test_set_name_is_a_hint_not_a_card_code(self):
        # "OP05" is the set here. An old sticker set also has a card coded OP05.
        res = self.parse("One Piece OP05 Luffy SEC manga japanese 10/10")
        self.assertEqual(res["codes"], [])
        self.assertEqual(list(res["hints"]["sets"]), ["optcg/op-05"])
        self.assertNotIn("serial", res["hints"]["variants"])     # 10/10 is a condition score
        g = res["groups"][0]
        self.assertEqual(g["read"], "name-only")
        self.assertEqual([c["slug"] for c in g["candidates"][:2]],
                         ["op05-119-p1", "op05-119-p2"])
        self.assertEqual(res["confidence"]["card"], "low")
        res = cardid.lookup_code(self.ix, "OP05")
        self.assertTrue(any("set optcg/op-05" in n for n in res["notes"]))

    def test_rarity_word_alone_does_not_settle_the_version(self):
        res = self.parse(u"ワンピースカード ROMANCE DAWN シャンクス OP01-120 シークレット")
        top = res["groups"][0]["candidates"][0]
        self.assertEqual(top["slug"], "op01-120")
        self.assertTrue(any("Romance Dawn" in w for w in top["why"]))
        self.assertEqual(res["confidence"]["version"], "open")
        self.assertIn("no version word", res["confidence"]["note"])

    def test_two_codes_give_two_groups(self):
        res = self.parse("Lot: OP01-120 Shanks parallel + ST01-012 Luffy")
        self.assertEqual([g["code"] for g in res["groups"]], ["OP01-120", "ST01-012"])
        self.assertTrue(any("2 codes in the text" in u for u in res["unknown"]))

    def test_text_report(self):
        code, text = self.run_cli(
            "parse", u"【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ")
        self.assertEqual(code, 0)
        self.assertIn("Codes found: C-A2", text)
        self.assertIn("Confidence: card HIGH, version SINGLE", text)
        self.assertIn("Still unknown", text)
        self.assertIn(
            "https://bountypedia.com/en/one-piece/vintage/hyper-battle/promos/c-a2/", text)


class TestReviewFixes(Base):
    """One test per bug found in review (21 December 2026)."""

    def parse(self, text, **kw):
        return cardid.parse_listing(self.ix, text, **kw)

    def test_a_shipping_date_is_not_a_serial_number(self):
        # "12/25発送" = ships on 25 December. It used to be read as serial 12/25,
        # which pushed the plain base card to the bottom of the list.
        for text, date in ((u"ワンピースカード ルフィ OP05-119 SEC 12/25発送 美品", "12/25"),
                           (u"OP05-119 Luffy SEC 1/31まで値下げ", "1/31")):
            res = self.parse(text)
            self.assertNotIn("serial", res["hints"]["variants"], text)
            self.assertEqual(res["hints"]["date_like"], [date], text)
            self.assertEqual(res["groups"][0]["candidates"][0]["slug"], "op05-119", text)
            self.assertIn("no version word", res["confidence"]["note"], text)
            self.assertTrue(any("not as a serial number" in u for u in res["unknown"]), text)
        # the word "serial" keeps the number, and a padded number is still a serial
        res = self.parse("OP05-119 Luffy serial 12/25")
        self.assertEqual(res["hints"]["variants"]["serial"]["number"], "12/25")
        self.assertEqual(res["hints"]["date_like"], [])
        res = self.parse("OP05-119 Luffy 012/500")
        self.assertEqual(res["hints"]["variants"]["serial"]["number"], "012/500")

    def test_a_code_written_twice_is_one_card(self):
        res = self.parse(u"【OP05-119】ルフィ SEC OP05-119")
        self.assertEqual([g["code"] for g in res["groups"]], ["OP05-119"])
        self.assertFalse(any("codes in the text" in u for u in res["unknown"]))
        # the suffix given on the second mention still selects the version
        res = self.parse(u"【OP05-119】ルフィ SEC OP05-119_p2")
        self.assertEqual(len(res["groups"]), 1)
        self.assertEqual(res["groups"][0]["candidates"][0]["slug"], "op05-119-p2")
        self.assertEqual(res["confidence"]["version"], "stated")
        # two different suffixes are two prints: kept apart
        res = self.parse("OP05-119_p1 OP05-119_p2 Luffy lot")
        self.assertEqual([g["candidates"][0]["slug"] for g in res["groups"]],
                         ["op05-119-p1", "op05-119-p2"])
        res = self.parse("OP99-999 Luffy OP99-999")
        self.assertEqual(res["codes_not_in_index"], ["OP99-999"])

    def test_counts_and_series_numbers_are_not_card_numbers(self):
        # "第11弾" = series 11, not card 11
        res = self.parse(u"ビジュアルアドベンチャー 第11弾 ナミ")
        self.assertEqual(res["codes"], [])
        # "No.1 1枚" = card 1, one copy. It used to be glued into card 11.
        res = self.parse(u"カードダスマスターズ No.1 1枚")
        self.assertEqual(res["codes"], [])
        res = self.parse(u"カードダスマスターズ 1 1")
        self.assertEqual(res["codes"], [])
        # the real number is still read next to a count, a price or a date
        for text in (u"カードダスマスターズ No.11 2枚セット", u"カードダスマスターズ 11 100円",
                     u"カードダスマスターズ 2000年 11", u"カードダスマスターズ 11 12/25発送",
                     u"カードダスマスターズ No 11 ルフィ", u"カードダスマスターズ 11 日本語版"):
            res = self.parse(text)
            self.assertEqual([c["code"] for c in res["codes"]], ["11"], text)
        hinted = {"carddass-masters": "x"}
        self.assertIsNone(cardid._accept_token(self.ix, "No.1 1", hinted))
        self.assertIsNone(cardid._accept_token(self.ix, "1 1", hinted))
        self.assertIsNone(cardid._accept_token(self.ix, "12/25", hinted))
        self.assertEqual(cardid._accept_token(self.ix, "No 11", hinted)["how"], "number")
        # spaced codes are still joined when the first piece alone is no card
        res = self.parse(u"ハイパーバトル c a2 ゾロ")
        self.assertEqual([c["code"] for c in res["codes"]], ["C-A2"])
        res = self.parse(u"ハイパーバトル C 10 ナミ")
        self.assertEqual([c["code"] for c in res["codes"]], ["C10"])

    def test_version_note_says_what_the_words_settle(self):
        # a version word the index has no field for is not "no version word"
        res = self.parse("OP05-119 wanted poster luffy")
        note = res["confidence"]["note"]
        self.assertNotIn("no version word", note)
        self.assertIn("wanted poster", note)
        self.assertIn("does not label", note)
        self.assertEqual(res["confidence"]["version"], "open")
        # no print of EB01-006 is a Treasure Rare: say so, do not say "5 of 6 fit"
        res = self.parse("EB01-006 Chopper treasure rare")
        note = res["confidence"]["note"]
        self.assertIn("labels none of them", note)
        self.assertNotIn("fit the words", note)
        self.assertEqual(res["confidence"]["version"], "open")
        # manga art is not labelled: "could be", never "fit"
        res = self.parse("OP05119 luffy manga")
        note = res["confidence"]["note"]
        self.assertIn("could be it", note)
        self.assertNotIn("fit the words", note)
        # a labelled word still narrows
        res = self.parse("OP16-042 treasure rare")
        self.assertEqual(res["groups"][0]["candidates"][0]["slug"], "op16-042-p1")
        self.assertEqual(res["confidence"]["version"], "narrowed")

    def test_treasure_cruise_is_a_pack_name(self):
        res = self.parse("ST01-012 Luffy Treasure Cruise edition")
        self.assertNotIn("treasure", res["hints"]["variants"])
        res = self.parse(u"ST01-012 ルフィ トレジャークルーズ")
        self.assertNotIn("treasure", res["hints"]["variants"])

    def test_a_word_is_not_read_as_the_promo_code(self):
        for word in ("po", "POO", "OPOO-OOO", "p"):
            self.assertIsNone(cardid.parse_modern(word), word)
        res = cardid.lookup_code(self.ix, "po")
        self.assertFalse(res["found"])
        self.assertFalse(any("P-000" in n for n in res["notes"]))
        self.assertEqual(cardid.parse_modern("P-1")["code"], "P-001")
        self.assertEqual(cardid.parse_modern("OPO5-119")["code"], "OP05-119")

    def test_the_franchise_name_is_not_a_card_name(self):
        # "ワン" (One, Two, Jango) used to match the "ワンピース" of every Japanese title
        fake = {"c": "ZZ99-001", "s": "optcg/op-05", "g": "zz99-001",
                "n": "One, Two, Jango", "ja": u"ワン・ツー・ジャンゴ"}
        ctx = {"ja": cardid._no_franchise(cardid.fold_ja(u"ワンピースカード ゾロ")),
               "words": set()}
        self.assertEqual(cardid.name_evidence(self.ix, fake, ctx), (0, None))
        ctx = {"ja": cardid._no_franchise(cardid.fold_ja(u"ワンピースカード ジャンゴ")),
               "words": set()}
        self.assertEqual(cardid.name_evidence(self.ix, fake, ctx)[0], 1)
        res = self.parse(u"ワンピース 第1弾 レア")
        self.assertEqual(res["groups"], [])
        self.assertEqual(res["confidence"]["card"], "none")
        code, text = self.run_cli("parse", u"ワンピース 第1弾 レア")
        self.assertEqual(code, 1)

    def test_damaged_index_is_one_clear_line(self):
        folder = tempfile.mkdtemp()
        bad = os.path.join(folder, "cards-index.json")
        try:
            with io.open(bad, "w", encoding="utf-8") as fh:
                fh.write(u'{"lines": {}, "sets": {}, "cards": [{"c": "X1", "n": "no set"}]}')
            with self.assertRaises(cardid.ToolError) as ctx:
                cardid.load_index(bad)
            self.assertIn("damaged", str(ctx.exception))
            self.assertNotIn("\n", str(ctx.exception))
            err = io.StringIO()
            real = sys.stderr
            sys.stderr = err
            try:
                self.assertEqual(cardid.main(["stats", "--index", bad]), 2)
            finally:
                sys.stderr = real
            self.assertTrue(err.getvalue().startswith("error: The card index is damaged"))
        finally:
            os.remove(bad)
            os.rmdir(folder)

    def test_skill_file_matches_the_tool(self):
        skill = ROOT / "skills" / "bounty"
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        head = text.split("---")[1]
        self.assertIn("name: bounty\n", head)
        desc = " ".join(l.strip() for l in head.split("description: >-")[1]
                        .split("license:")[0].splitlines())
        self.assertLess(len(desc.strip()), 900)
        self.assertFalse(u"\u2014" in text)      # no em dash
        self.assertTrue("## Never" in text)
        self.assertIn("scripts/cardid.py code", text)
        self.assertIn("references/id.md", text)
        # the manual of the tool is a reference note of the skill
        manual = (skill / "references" / "id.md").read_text(encoding="utf-8")
        self.assertFalse(u"\u2014" in manual)
        self.assertTrue("## Never" in manual)
        # with BOUNTY_DATA_DIR set, only that folder is looked in: the manual says so
        self.assertTrue("only that folder" in manual)
        self.assertEqual(len(cardid.index_locations()), 1)

    def test_the_index_ships_inside_the_skill(self):
        old = os.environ.pop("BOUNTY_DATA_DIR")
        real_home = cardid.Path.home
        cardid.Path.home = staticmethod(lambda: Path(tempfile.gettempdir()) / "a-home")  # stated, not the machine's
        try:
            places = [str(p).replace("\\", "/") for p in cardid.index_locations()]
        finally:
            os.environ["BOUNTY_DATA_DIR"] = old
            cardid.Path.home = real_home
        self.assertTrue(places[0].endswith("skills/bounty/data/cards-index.json"), places)
        self.assertTrue(places[-1].endswith(".cache/bounty-skill/cards-index.json"), places)

    def test_an_old_index_says_so(self):
        old = os.environ.get("BOUNTY_TODAY")
        try:
            os.environ["BOUNTY_TODAY"] = "2026-12-25"
            fresh = cardid._index_stamp(self.ix)
            self.assertEqual((fresh["age_days"], fresh["stale"]), (4, False))
            self.assertNotIn("days old", cardid._index_line(fresh))
            os.environ["BOUNTY_TODAY"] = "2027-03-01"
            stale = cardid._index_stamp(self.ix)
            self.assertEqual((stale["age_days"], stale["stale"]), (70, True))
            line = cardid._index_line(stale)
            self.assertIn("This card list is 70 days old", line)
            self.assertIn("sets released after 2026-12-21 are missing", line)
            self.assertIn("Update the skill", line)
        finally:
            if old is None:
                os.environ.pop("BOUNTY_TODAY", None)
            else:
                os.environ["BOUNTY_TODAY"] = old


class TestSetAndStats(Base):
    def test_set_counts_by_rarity(self):
        res = cardid.set_view(self.ix, "optcg/op-05")
        self.assertEqual(res["kind"], "set")
        self.assertEqual(res["name"], "OP-05 Awakening of the New Era")
        self.assertEqual((res["year"], res["month"]), (2023, 8))
        self.assertEqual(res["counts"]["cards"], 5)      # 3 Luffy + 2 ST01-012 parallels
        self.assertEqual(sum(res["by_rarity"].values()), 5)
        self.assertEqual(res["by_rarity"]["Secret Rare"], 1)
        self.assertEqual(res["counts"]["base"], 1)
        self.assertEqual(res["url"], "https://bountypedia.com/en/one-piece/modern/optcg/op-05/")
        # the set's own cards come before prints of cards from other sets
        self.assertEqual([c["slug"] for c in res["cards"]][:3],
                         ["op05-119", "op05-119-p1", "op05-119-p2"])

    def test_set_is_found_from_loose_spellings(self):
        for typed in ("OP05", "op-05", "optcg/op05", "OPTCG/OP-05",
                      "https://bountypedia.com/en/one-piece/modern/optcg/op-05/"):
            self.assertEqual(cardid.set_view(self.ix, typed)["set"], "optcg/op-05", typed)

    def test_line_lists_its_sets(self):
        res = cardid.set_view(self.ix, "hyper-battle")
        self.assertEqual(res["kind"], "line")
        self.assertEqual(res["era"], "vintage")
        self.assertEqual([s["set"] for s in res["sets"]],
                         ["hyper-battle/first-stage", "hyper-battle/4th-stage",
                          "hyper-battle/treasure-pack-vol-1", "hyper-battle/promos"])
        code, text = self.run_cli("set", "hyper battle")
        self.assertIn("Carddass Hyper Battle (hyper-battle) | vintage, Bandai", text)

    def test_ambiguous_set_gives_choices_and_unknown_is_an_error(self):
        res = cardid.set_view(self.ix, "part-1")
        self.assertEqual(res["kind"], "choices")
        self.assertEqual(set(s["set"] for s in res["sets"]),
                         {"visual-adventure/part-1", "one-py-berry-match/part-1"})
        with self.assertRaises(cardid.ToolError):
            cardid.set_view(self.ix, "no-such-set")

    def test_stats(self):
        code, data = self.run_json("stats")
        self.assertEqual(code, 0)
        self.assertEqual(data["counts"]["cards"], 64)
        self.assertEqual(data["counts"]["modern_cards"], 49)
        self.assertEqual(data["counts"]["vintage_cards"], 15)
        self.assertEqual(data["counts"]["lines"], 8)
        self.assertEqual(data["index"]["generated"], "2026-12-21")
        self.assertEqual(data["codes"]["most_cards_on_one_code"][0],
                         {"code": "OP05-119", "cards": 10})
        code, text = self.run_cli("stats", "--lines")
        self.assertIn("64 cards, 32 sets, 8 lines", text)


class TestIndexAndCli(Base):
    def test_missing_index_is_one_clear_line(self):
        empty = tempfile.mkdtemp()
        old = os.environ["BOUNTY_DATA_DIR"]
        os.environ["BOUNTY_DATA_DIR"] = empty
        try:
            with self.assertRaises(cardid.ToolError) as ctx:
                cardid.load_index()
            msg = str(ctx.exception)
            self.assertIn("Card index not found", msg)
            self.assertIn("BOUNTY_DATA_DIR", msg)
            self.assertNotIn("http", msg)       # no invented download address
            self.assertNotIn("\n", msg)
            err = io.StringIO()
            real = sys.stderr
            sys.stderr = err
            try:
                self.assertEqual(cardid.main(["stats"]), 2)
            finally:
                sys.stderr = real
            self.assertTrue(err.getvalue().startswith("error: Card index not found"))
        finally:
            os.environ["BOUNTY_DATA_DIR"] = old
            os.rmdir(empty)

    def test_env_folder_and_explicit_file(self):
        self.assertEqual(cardid.find_index(), FIXTURE)
        self.assertEqual(len(cardid.load_index().cards), 64)
        code, data = self.run_json("stats", "--index", str(FIXTURE))
        self.assertEqual(data["counts"]["cards"], 64)

    def test_json_output_is_valid_and_keeps_japanese(self):
        code, text = cardid.run(["code", "c a2", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(text)
        self.assertEqual(data["cards"][0]["name_ja"], u"ゾロ")
        self.assertIn(u"ゾロ", text)
        for key in ("query", "normalized", "match", "counts", "selected", "notes", "prompt",
                    "cards", "suggestions", "index"):
            self.assertIn(key, data)
        code, text = cardid.run(["--json", "search", "shanks"])
        self.assertEqual(json.loads(text)["results"][0]["code"], "OP01-120")

    def test_command_line_end_to_end(self):
        env = dict(os.environ)
        env["BOUNTY_DATA_DIR"] = str(FIXTURE_DIR)
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        out = subprocess.run([sys.executable, str(SCRIPT), "code", "c a2"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        text = out.stdout.decode("utf-8")
        self.assertIn(u"C-A2 | Zoro (ゾロ)", text)
        listing = u"ワンピースカード OP01-120 シャンクス パラレル".encode("utf-8")
        out = subprocess.run([sys.executable, str(SCRIPT), "parse", "-", "--json"],
                             input=listing, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout.decode("utf-8"))
        self.assertEqual(data["codes"][0]["code"], "OP01-120")
        self.assertEqual(data["text"], u"ワンピースカード OP01-120 シャンクス パラレル")
        out = subprocess.run([sys.executable, str(SCRIPT), "code", "OP99-999"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 1)
        out = subprocess.run([sys.executable, str(SCRIPT)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 2)

    def test_fixture_is_small_and_documented(self):
        self.assertLess(FIXTURE.stat().st_size, 40 * 1024)
        about = (FIXTURE_DIR / "ABOUT.txt").read_text(encoding="utf-8")
        self.assertIn("2026-12-21", about)
        self.assertIn("%d cards" % len(self.ix.cards), about)

    def test_tool_has_no_network_code(self):
        source = SCRIPT.read_text(encoding="utf-8")
        for word in ("urllib", "http.client", "socket", "requests", "subprocess"):
            self.assertNotIn("import " + word, source)
            self.assertNotIn("from " + word, source)


REAL_INDEX = ROOT / "skills" / "bounty" / "data" / "cards-index.json"


@unittest.skipUnless(REAL_INDEX.is_file(), "the full card index is not in skills/bounty/data/")
class TestRealIndex(unittest.TestCase):
    """Same rules on the full index when it is there. Still offline."""

    @classmethod
    def setUpClass(cls):
        cls.ix = cardid.load_index(str(REAL_INDEX))

    def test_every_code_finds_its_own_card(self):
        seen = set()
        for c in self.ix.cards:
            if c["c"] in seen:
                continue
            seen.add(c["c"])
            res = cardid.lookup_code(self.ix, c["c"])
            self.assertEqual(res["match"], "exact", c["c"])
            self.assertIn(self.ix.path_of(c), [x["path"] for x in res["cards"]], c["c"])
            squeezed = "".join(ch for ch in c["c"].lower() if ch.isalnum())
            res = cardid.lookup_code(self.ix, squeezed)
            self.assertIn(c["c"], [x["code"] for x in res["cards"]], squeezed)

    def test_every_modern_code_is_one_card_with_at_most_one_base(self):
        modern = {}
        for c in self.ix.cards:
            if self.ix.era(c) == "modern":
                modern.setdefault(c["c"], []).append(c)
        self.assertGreater(len(modern), 1000)
        for code, cards in modern.items():
            self.assertEqual(len(set(self.ix.family(c) for c in cards)), 1, code)
            self.assertLessEqual(sum(1 for c in cards if self.ix.is_base(c)), 1, code)

    def test_the_cards_named_in_the_skill(self):
        res = cardid.lookup_code(self.ix, "OP05-119")
        self.assertEqual(res["counts"]["versions"], 10)
        res = cardid.lookup_code(self.ix, "c a2")
        self.assertEqual([c["path"] for c in res["cards"]], ["hyper-battle/promos/c-a2"])
        res = cardid.parse_listing(
            self.ix, u"\u3010\u6fc0\u30ec\u30a2\u3011\u30ef\u30f3\u30d4\u30fc\u30b9 "
                     u"\u30ab\u30fc\u30c9\u30c0\u30b9 \u30cf\u30a4\u30d1\u30fc\u30d0\u30c8\u30eb "
                     u"C-A2 \u30be\u30ed")
        self.assertEqual(res["groups"][0]["candidates"][0]["path"], "hyper-battle/promos/c-a2")
        self.assertEqual(res["confidence"]["card"], "high")

    def test_a_count_after_a_code_does_not_change_the_card(self):
        # C102 exists in Hyper Battle: "C10 2枚" (two copies of C10) used to be read as C102
        res = cardid.parse_listing(self.ix, u"ハイパーバトル C10 2枚")
        self.assertEqual([c["code"] for c in res["codes"]], ["C10"])
        # card 112 exists in Visual Adventure: "No.11 2枚セット" used to be read as 112
        res = cardid.parse_listing(self.ix, u"ビジュアルアドベンチャー No.11 2枚セット")
        self.assertEqual([c["code"] for c in res["codes"]], ["11"])
        res = cardid.parse_listing(self.ix, u"ワンピース ビジュアルアドベンチャー 第1弾 C10 ナミ")
        self.assertEqual([c["code"] for c in res["codes"]], ["C10"])

    def test_the_franchise_name_is_not_a_card_name(self):
        res = cardid.parse_listing(self.ix, u"ワンピースカード 第1弾 レア")
        self.assertEqual(res["groups"], [])
        # OP03-039 is One, Two, Jango: a title that names Zoro must not read as "agree"
        res = cardid.parse_listing(self.ix, u"ワンピースカード OP03-039 ゾロ")
        self.assertEqual(res["confidence"]["card"], "low")
        res = cardid.parse_listing(self.ix, u"ワンピースカード OP03-039 ジャンゴ")
        self.assertEqual(res["confidence"]["card"], "high")

    def test_a_long_product_code_is_read_as_written(self):
        res = cardid.parse_listing(self.ix, u"783-2060-05 下敷き")
        self.assertEqual([c["code"] for c in res["codes"]], ["783-2060-05"])
        self.assertEqual(res["codes"][0]["read"], "exact")

    def test_no_listing_shape_crashes_the_parser(self):
        for text in (u"OP05-119 " * 50, u"12/25 1/31 9/10 /500 012/500", u"第1弾 2枚 100円",
                     u"PSA PSA10 PSA 10 相当 BGS9.5", u"A4 B5 C1 ST1 No.1 No 2 1 2 3",
                     u"\U0001f480\U0001f525", u"A" * 3000):
            res = cardid.parse_listing(self.ix, text)
            self.assertIn("unknown", res)
            self.assertTrue(cardid.render_parse(self.ix, res))


class TestListFile(Base):
    """The card list as a file: where it is looked for and how its date is read."""

    def test_no_home_folder_is_not_a_crash(self):
        old = os.environ.pop("BOUNTY_DATA_DIR")
        real_home = cardid.Path.home

        def no_home():
            raise RuntimeError("Could not determine home directory.")

        cardid.Path.home = staticmethod(no_home)
        try:
            places = cardid.index_locations()
        finally:
            cardid.Path.home = real_home
            os.environ["BOUNTY_DATA_DIR"] = old
        self.assertEqual([str(p) for p in places],
                         [str(SCRIPT.resolve().parents[1] / "data" / "cards-index.json")])

    def test_with_a_home_folder_the_cache_copy_comes_second(self):
        old = os.environ.pop("BOUNTY_DATA_DIR")
        real_home = cardid.Path.home
        cardid.Path.home = staticmethod(lambda: Path(tempfile.gettempdir()) / "a-home")
        try:
            places = cardid.index_locations()
        finally:
            os.environ["BOUNTY_DATA_DIR"] = old
            cardid.Path.home = real_home
        self.assertEqual(len(places), 2)
        self.assertTrue(str(places[1]).replace("\\", "/").endswith(".cache/bounty-skill/cards-index.json"))

    def test_a_list_saved_with_a_byte_order_mark_is_read(self):
        folder = tempfile.mkdtemp()
        path = Path(folder) / "cards-index.json"
        path.write_bytes(b"\xef\xbb\xbf" + FIXTURE.read_bytes())
        ix = cardid.load_index(str(path))
        self.assertEqual(len(ix.cards), len(self.ix.cards))

    def test_the_date_of_the_list(self):
        self.assertEqual(cardid._index_age_days("2026-12-21"), 0)
        self.assertEqual(cardid._index_age_days("2026-11-20"), 31)
        self.assertEqual(cardid._index_age_days("2025-01-01T08:00:00Z"), 719)
        for unreadable in (None, "", "last tuesday", 20261221, "21/12/2026"):
            self.assertIsNone(cardid._index_age_days(unreadable), unreadable)


JA_LISTING = u"ワンピースカード OP01-120 シャンクス パラレル"


class TestParseFromAFile(Base):
    """parse --file: the form that works in PowerShell and cmd, which have no "<"."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def tearDown(self):
        for p in self.folder.iterdir():
            p.unlink()
        self.folder.rmdir()

    def write(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return str(path)

    def test_a_japanese_file_is_read_as_utf8(self):
        for name, data in (("plain.txt", JA_LISTING.encode("utf-8")),
                           ("bom.txt", b"\xef\xbb\xbf" + JA_LISTING.encode("utf-8")),
                           ("lines.txt", (JA_LISTING + u"\r\n").encode("utf-8"))):
            code, res = self.run_json("parse", "--file", self.write(name, data))
            self.assertEqual(code, 0, name)
            self.assertEqual(res["text"].strip(), JA_LISTING, name)
            self.assertEqual(res["codes"][0]["code"], "OP01-120", name)
            self.assertIn("parallel", res["hints"]["variants"], name)

    def test_a_file_written_by_windows_powershell_is_read(self):
        # Windows PowerShell 5.1 writes "text > file" as UTF-16 with a byte order mark
        path = self.write("ps.txt", JA_LISTING.encode("utf-16"))
        code, res = self.run_json("parse", "--file", path)
        self.assertEqual(code, 0)
        self.assertEqual(res["text"], JA_LISTING)

    def test_a_file_that_is_not_utf8_is_one_line(self):
        path = self.write("cp932.txt", JA_LISTING.encode("cp932"))
        with self.assertRaises(cardid.ToolError) as ctx:
            self.run_cli("parse", "--file", path)
        self.assertIn("is not UTF-8 text", str(ctx.exception))
        self.assertNotIn("\n", str(ctx.exception))

    def test_a_missing_file_is_one_line_and_exit_2(self):
        err = io.StringIO()
        real = sys.stderr
        sys.stderr = err
        try:
            code = cardid.main(["parse", "--file", str(self.folder / "nowhere.txt")])
        finally:
            sys.stderr = real
        self.assertEqual(code, 2)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("error: Cannot read the file "), lines)
        self.assertNotIn("Traceback", err.getvalue())

    def test_text_and_file_together_are_refused(self):
        path = self.write("a.txt", b"OP05-119")
        with self.assertRaises(cardid.ToolError) as ctx:
            self.run_cli("parse", "OP01-120", "--file", path)
        self.assertIn("not both", str(ctx.exception))

    def test_command_line_with_the_file_form(self):
        path = self.write("listing.txt", JA_LISTING.encode("utf-8"))
        env = dict(os.environ)
        env["BOUNTY_DATA_DIR"] = str(FIXTURE_DIR)
        env["PYTHONIOENCODING"] = "cp1252"          # a console that is not UTF-8
        env.pop("PYTHONUTF8", None)
        out = subprocess.run([sys.executable, "-B", str(SCRIPT), "parse", "--file", path, "--json"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout.decode("utf-8"))      # UTF-8 out, whatever the console
        self.assertEqual(data["text"], JA_LISTING)

    def test_standard_input_is_read_as_bytes_not_through_the_console(self):
        env = dict(os.environ)
        env["BOUNTY_DATA_DIR"] = str(FIXTURE_DIR)
        env["PYTHONIOENCODING"] = "cp1252"
        env.pop("PYTHONUTF8", None)
        out = subprocess.run([sys.executable, "-B", str(SCRIPT), "parse", "-", "--json"],
                             input=JA_LISTING.encode("utf-8"), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout.decode("utf-8"))["text"], JA_LISTING)
        # "--file -" is standard input too
        out = subprocess.run([sys.executable, "-B", str(SCRIPT), "parse", "--file", "-", "--json"],
                             input=JA_LISTING.encode("utf-8"), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout.decode("utf-8"))["text"], JA_LISTING)

    def test_the_help_names_the_file_form(self):
        self.assertIn("--file", cardid.build_parser().format_help())


class TestNoHomeFolder(Base):
    """A service, a container or a sandbox with no home folder."""

    def test_a_place_that_cannot_be_opened_counts_as_missing(self):
        home = Path(tempfile.mkdtemp(prefix="bounty-id-home-"))
        self.addCleanup(shutil.rmtree, str(home), True)
        copy = home / ".cache" / "bounty-skill" / "cards-index.json"
        copy.parent.mkdir(parents=True)
        copy.write_bytes(FIXTURE.read_bytes())
        real_is_file, real_home = cardid.Path.is_file, cardid.Path.home

        def is_file(path):
            if path.parent.name == "data":
                raise PermissionError(13, "Permission denied")
            return real_is_file(path)

        cardid.Path.is_file = is_file
        cardid.Path.home = staticmethod(lambda: home)
        old = os.environ.pop("BOUNTY_DATA_DIR")
        try:
            self.assertEqual(cardid.find_index(), copy)
        finally:
            cardid.Path.is_file, cardid.Path.home = real_is_file, real_home
            os.environ["BOUNTY_DATA_DIR"] = old

    def test_a_closed_pipe_ends_quietly(self):
        class Closed(object):
            def write(self, text):
                raise BrokenPipeError(32, "Broken pipe")

            def flush(self):
                raise BrokenPipeError(32, "Broken pipe")

        with mock.patch.object(sys, "stdout", Closed()), mock.patch.object(sys, "stderr", Closed()):
            self.assertEqual(cardid.main(["code", "OP05-119"]), 2)       # the reader closed stdout
            missing = str(Path(tempfile.gettempdir()) / "no-such-listing-file.txt")
            self.assertEqual(cardid.main(["parse", "--file", missing]), 2)  # an error, stderr closed too

    def without_home(self, error):
        real_home = cardid.Path.home
        calls = []

        def no_home():
            calls.append(1)
            raise error

        cardid.Path.home = staticmethod(no_home)
        self.addCleanup(setattr, cardid.Path, "home", real_home)
        return calls

    def test_each_kind_of_failure_means_no_home(self):
        for error in (RuntimeError("Could not determine home directory."),
                      KeyError("HOME"), OSError("no passwd entry")):
            real_home = cardid.Path.home
            cardid.Path.home = staticmethod(lambda: (_ for _ in ()).throw(error))
            try:
                self.assertIsNone(cardid.home_folder(), error)
                old = os.environ.pop("BOUNTY_DATA_DIR")
                try:
                    places = cardid.index_locations()
                finally:
                    os.environ["BOUNTY_DATA_DIR"] = old
            finally:
                cardid.Path.home = real_home
            self.assertEqual([str(p) for p in places],
                             [str(SCRIPT.resolve().parents[1] / "data" / "cards-index.json")])

    @unittest.skipUnless((SCRIPT.resolve().parents[1] / "data" / "cards-index.json").is_file(),
                         "the card list is not next to the script")
    def test_the_home_folder_is_not_asked_when_the_list_is_next_to_the_script(self):
        calls = self.without_home(KeyError("HOME"))
        old = os.environ.pop("BOUNTY_DATA_DIR")
        try:
            found = cardid.find_index()
        finally:
            os.environ["BOUNTY_DATA_DIR"] = old
        self.assertEqual(found, SCRIPT.resolve().parents[1] / "data" / "cards-index.json")
        self.assertEqual(calls, [])

    def test_a_tilde_path_with_no_home_is_one_line(self):
        self.without_home(RuntimeError("Could not determine home directory."))
        with self.assertRaises(cardid.ToolError) as ctx:
            cardid.load_index("~/nowhere/cards-index.json")
        self.assertIn("Card index not found", str(ctx.exception))
        with self.assertRaises(cardid.ToolError):
            self.run_cli("parse", "--file", "~/nowhere.txt")

    def test_command_line_with_no_home_folder(self):
        env = dict(os.environ)
        for name in ("HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "BOUNTY_DATA_DIR"):
            env.pop(name, None)
        env["BOUNTY_DATA_DIR"] = str(FIXTURE_DIR)
        out = subprocess.run([sys.executable, "-B", str(SCRIPT), "code", "c a2"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotIn(b"Traceback", out.stderr)
        out = subprocess.run([sys.executable, "-B", str(SCRIPT), "stats",
                              "--index", "~/nowhere.json"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        self.assertEqual(out.returncode, 2)
        self.assertNotIn(b"Traceback", out.stderr)
        self.assertEqual(len(out.stderr.decode("utf-8").strip().splitlines()), 1)


class TestNoTraceback(Base):
    def test_an_unexpected_failure_is_one_line(self):
        real_run = cardid.run

        def broken(argv=None):
            raise ValueError("something odd")

        cardid.run = broken
        err = io.StringIO()
        real = sys.stderr
        sys.stderr = err
        try:
            code = cardid.main(["stats"])
        finally:
            sys.stderr = real
            cardid.run = real_run
        self.assertEqual(code, 2)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("error: unexpected failure (ValueError"), lines)


@unittest.skipUnless(REAL_INDEX.is_file(), "the full card index is not in skills/bounty/data/")
class TestCardListOneCardPerLine(unittest.TestCase):
    """cards-index.json is safe to meet by accident: a search returns a few lines, not 1.9 MB."""

    @classmethod
    def setUpClass(cls):
        cls.raw = REAL_INDEX.read_bytes()
        cls.text = cls.raw.decode("utf-8")
        cls.data = json.loads(cls.text)

    def test_plain_utf8_with_unix_line_ends(self):
        self.assertFalse(self.raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", self.raw)
        self.assertTrue(self.raw.endswith(b"}\n"))

    def test_each_card_is_on_its_own_line_in_order(self):
        lines = self.text.split("\n")
        start = lines.index('"cards":[')
        rows = lines[start + 1:start + 1 + len(self.data["cards"])]
        self.assertEqual(lines[start + 1 + len(self.data["cards"]):], ["]", "}", ""])
        parsed = [json.loads(row.rstrip(",")) for row in rows]
        self.assertEqual(parsed, self.data["cards"])
        # the key order of each card is the order of the line
        for row, card in zip(rows[:200], self.data["cards"][:200]):
            self.assertEqual(row.rstrip(","), json.dumps(card, ensure_ascii=False,
                                                          separators=(",", ":")))

    def test_the_same_content_and_key_order(self):
        self.assertEqual(list(self.data.keys()),
                         ["name", "source", "generated", "note", "counts", "lines", "sets",
                          "cards"])
        self.assertEqual(self.data["counts"]["cards"], len(self.data["cards"]))
        self.assertEqual(self.data["counts"]["sets"], len(self.data["sets"]))
        self.assertEqual(self.data["counts"]["lines"], len(self.data["lines"]))
        # one compact form, the same text as the file without its line breaks
        compact = json.dumps(self.data, ensure_ascii=False, separators=(",", ":"))
        self.assertEqual(compact, self.text.replace("\n", ""))

    def test_a_search_in_the_file_returns_a_few_short_lines(self):
        lines = self.text.split("\n")
        self.assertGreater(len(lines), len(self.data["cards"]))
        self.assertLess(max(len(l.encode("utf-8")) for l in lines), 4096)
        hits = [l for l in lines if "OP05-119" in l]
        self.assertEqual(len(hits), 10)
        self.assertLess(sum(len(l.encode("utf-8")) for l in hits), 8 * 1024)

    def test_the_tool_reads_it(self):
        ix = cardid.load_index(str(REAL_INDEX))
        self.assertEqual(len(ix.cards), len(self.data["cards"]))
        self.assertEqual(cardid.lookup_code(ix, "OP05-119")["counts"]["versions"], 10)


class TestWordsOfTheMessages(Base):
    """The skill calls a row of the card list a version, labels a card "not settled"
    itself, and prices a card that is not settled one line per candidate."""

    LISTINGS = ("OP05-119 luffy parallel", "OP05-119 luffy", "OP05119 luffy manga",
                "EB01-006 Chopper treasure rare", "OP05-119 wanted poster luffy",
                "OP16-042 treasure rare", "P-081 parallel", u"ワンピースカード OP01-120 シャンクス",
                "OP05-119 stamp promo", "OP99-999 luffy")

    def all_text(self):
        out = []
        for t in self.LISTINGS:
            out.append(self.run_cli("parse", t)[1])
        for argv in (("code", "OP05-119"), ("code", "OP05-119", "--set", "optcg/op-05"),
                     ("code", "P-081"), ("code", "OP05-119_p1"), ("code", "OP99-999"),
                     ("search", "luffy", "--all-versions"), ("set", "optcg/op-05")):
            out.append(self.run_cli(*argv)[1])
        return "\n".join(out)

    def test_no_label_and_no_bare_no_price_line(self):
        text = self.all_text()
        self.assertNotIn("not settled", text)
        self.assertNotIn("No price before that", text)

    def test_a_row_of_the_card_list_is_a_version(self):
        import re
        text = self.all_text()
        self.assertEqual(re.findall(r"\bprints?\b", text, flags=re.I), [])

    def test_how_many_versions_fit_and_how_many_pages(self):
        note = cardid.parse_listing(self.ix, "OP05-119 luffy parallel")["confidence"]["note"]
        self.assertIn("7 of the 10 versions fit the words: 7 pages to compare.", note)
        note = cardid.parse_listing(self.ix, "P-081 parallel")["confidence"]["note"]
        self.assertIn("2 of the 3 versions fit the words: 2 pages to compare.", note)
        note = cardid.parse_listing(self.ix, "OP05-119 luffy")["confidence"]["note"]
        self.assertIn("10 versions exist and the text has no version word", note)
        self.assertIn("10 pages to compare.", note)
        note = cardid.parse_listing(self.ix, "OP05119 luffy manga")["confidence"]["note"]
        self.assertIn("9 of the 10 versions could be it", note)
        self.assertIn("9 pages to compare.", note)
        note = cardid.parse_listing(self.ix, "EB01-006 Chopper treasure rare")["confidence"]["note"]
        self.assertIn("labels none of them", note)
        self.assertIn("6 pages to compare.", note)
        unknown = " ".join(cardid.parse_listing(self.ix, "OP05-119 luffy")["unknown"])
        self.assertIn("Which version it is: open. Ask the user, or compare the pages", unknown)

    def test_the_closing_lines_say_no_single_price(self):
        res = cardid.parse_listing(self.ix, "OP05-119 luffy parallel")
        self.assertIn("no single price before the version is picked", res["next"])
        res = cardid.lookup_code(self.ix, "OP05-119")
        self.assertIn("no single price before the version is picked", res["prompt"])
        self.assertNotIn("before any price", res["prompt"])

    def test_the_base_count_says_it_covers_every_set(self):
        code, text = self.run_cli("code", "OP05-119", "--set", "optcg/op-05")
        self.assertEqual(code, 0)
        self.assertIn("BASE (9 other versions in all sets)", text)
        self.assertNotIn("other versions)", text)
        code, text = self.run_cli("code", "OP05-119")
        self.assertIn("BASE (9 other versions in all sets)", text)
        self.assertIn("version (base version not in the index)", self.run_cli("code", "P-081")[1])


if __name__ == "__main__":
    unittest.main()
