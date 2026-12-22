# -*- coding: utf-8 -*-
"""Offline tests for skills/bounty/scripts/prices.py.

Run from the repo root:
    python -m unittest discover -s tests -p "test_price.py" -v

The fixtures in tests/fixtures/price/ are small cuts of the real files fetched
on 2026-12-21 (see ABOUT.txt there). No test touches the network.
"""

import importlib.util
import io
import json
import os
import shutil
import socket
import ssl
import sys
import tempfile
import unittest
import unittest.mock
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "skills" / "bounty" / "scripts" / "prices.py"
FIXTURES = ROOT / "tests" / "fixtures" / "price"

sys.dont_write_bytecode = True  # keep the skill folder clean
_spec = importlib.util.spec_from_file_location("bounty_price_prices", str(TOOL))
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)


# No test writes in the real temp folder: the fallback cache place is off unless a test sets one.
REAL_FALLBACK_CACHE_ROOT = P.fallback_cache_root
P.fallback_cache_root = lambda: None


def _no_network(*args, **kwargs):
    raise AssertionError("a test tried to open the network")


class PriceCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-test-"))
        cache = self.tmp / "price"
        cache.mkdir()
        for f in FIXTURES.iterdir():
            if f.is_file() and f.name != "ABOUT.txt":
                shutil.copy(str(f), str(cache / f.name))
        self._env = {k: os.environ.get(k) for k in ("BOUNTY_CACHE", "BOUNTY_DATA_DIR")}
        os.environ["BOUNTY_CACHE"] = str(self.tmp)
        os.environ["BOUNTY_DATA_DIR"] = str(FIXTURES / "index")
        self._urlopen = urllib.request.urlopen
        urllib.request.urlopen = _no_network

    def tearDown(self):
        urllib.request.urlopen = self._urlopen
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def run_tool(self, *argv):
        code, text = P.run(list(argv) + ["--offline"])
        return code, text

    def run_json(self, *argv):
        code, text = self.run_tool(*(list(argv) + ["--json"]))
        self.assertEqual(code, 0, text)
        return json.loads(text)

    def gather(self, code):
        net = P.Net(offline=True)
        g = P.gather(net, code)
        fx = P.load_fx(net)
        return g, fx


class TestCodes(unittest.TestCase):
    def test_normalize_code_forms(self):
        self.assertEqual(P.normalize_code("op05-119"), ("OP05-119", None))
        self.assertEqual(P.normalize_code("OP-05-119"), ("OP05-119", None))
        self.assertEqual(P.normalize_code(" st01 012 "), ("ST01-012", None))
        self.assertEqual(P.normalize_code("p-001"), ("P-001", None))
        self.assertEqual(P.normalize_code("OP05-119_p1"), ("OP05-119", "p1"))
        self.assertEqual(P.normalize_code("PRB01-001"), ("PRB01-001", None))

    def test_bad_code_is_refused(self):
        for bad in ("luffy", "OP05", "119", ""):
            with self.assertRaises(P.ToolError):
                P.normalize_code(bad)

    def test_set_code(self):
        self.assertEqual(P.normalize_set("op-05"), "OP05")
        self.assertEqual(P.normalize_set("PRB01"), "PRB01")
        with self.assertRaises(P.ToolError):
            P.normalize_set("OP05-119")

    def test_cardmarket_number_from_name(self):
        self.assertEqual(P.cm_number("Monkey.D.Luffy (OP05-119)"), "OP05-119")
        self.assertEqual(P.cm_number("Uta ( ST11-001)"), "ST11-001")
        self.assertIsNone(P.cm_number("Don!! (PRB Kid)"))

    def test_group_codes_and_kinds(self):
        gi = P.group_info({"groupId": 1, "abbreviation": "OP14-EB04", "name": "OP14-EB04: The Azure Sea's Seven", "publishedOn": "2026-01-16T00:00:00"})
        self.assertEqual(gi["codes"], ["OP14", "EB04"])
        self.assertEqual(gi["kind"], "booster")
        self.assertEqual(P.group_info({"abbreviation": "ST-01", "name": "ST-01: Starter Deck 1"})["codes"], ["ST01"])
        self.assertEqual(P.group_info({"abbreviation": "ST-01", "name": "ST-01: Starter Deck 1"})["kind"], "starter")
        self.assertEqual(P.group_info({"abbreviation": "OP05 ANN", "name": "OP05: ... Release Event Cards"})["kind"], "release-event")
        self.assertEqual(P.group_info({"abbreviation": "OP-PR", "name": "One Piece Promotion Cards"})["kind"], "promo")


class TestVariants(unittest.TestCase):
    def label(self, name, kind="booster", alias=()):
        v = P.parse_variant(P.name_tokens(name), kind, alias)
        return v["label"], v["tier"]

    def test_variant_from_product_name(self):
        self.assertEqual(self.label("Monkey.D.Luffy (119)"), ("base", Decimal("0")))
        self.assertEqual(self.label("Monkey.D.Luffy (119) (Alternate Art)")[0], "Alternate Art")
        self.assertEqual(self.label("Monkey.D.Luffy (119) (Alternate Art) (Manga)")[0], "Manga")
        self.assertEqual(self.label("Shanks (Parallel) (Manga) (Alternate Art)")[0], "Manga")
        self.assertEqual(self.label("Shanks (004) (Wanted Poster)")[0], "Wanted Poster")
        self.assertEqual(self.label("Monkey.D.Luffy (119) (SP) (Gold)")[0], "SP Gold")
        self.assertEqual(self.label("Shanks - OP09-004 (Reprint)")[0], "Reprint")
        self.assertEqual(self.label("Monkey.D.Luffy (OP05-119) (Reprint)")[0], "Reprint")
        self.assertEqual(self.label("Nami (TR)")[0], "Treasure Rare")

    def test_usual_price_order_of_variants(self):
        base = self.label("X (001)")[1]
        alt = self.label("X (001) (Alternate Art)")[1]
        wanted = self.label("X (001) (Wanted Poster)")[1]
        sp = self.label("X (001) (SP)")[1]
        gold = self.label("X (001) (SP) (Gold)")[1]
        manga = self.label("X (001) (Manga)")[1]
        self.assertTrue(base < alt < wanted < manga)
        self.assertTrue(sp < gold < manga)

    def test_event_stamp_cannot_be_ranked(self):
        label, tier = self.label("Trafalgar Law (Gold-Stamped Signature)")
        self.assertIn("Gold-Stamped Signature", label)
        self.assertIsNone(tier)
        label, tier = self.label("Shanks (004) (English Version 2nd Anniversary Set)", kind="promo")
        self.assertEqual(label, "promo: English Version 2nd Anniversary Set")
        self.assertIsNone(tier)

    def test_square_bracket_tags_stay_in_the_label(self):
        label, tier = self.label("Monkey.D.Luffy (001) (Offline Regional 2024 Vol. 2) [Finalist]", kind="promo")
        self.assertEqual(label, "promo: Offline Regional 2024 Vol. 2 [Finalist]")
        self.assertIsNone(tier)
        label, tier = self.label("Shanks (Championship 2023) [Serial Number]", kind="promo")
        self.assertEqual(label, "promo: Championship 2023 [Serial Number]")

    def test_alias_in_card_name_is_not_a_variant(self):
        self.assertEqual(self.label("Mr.1 (Daz.Bonez)", alias={"Daz.Bonez"})[0], "base")


class TestCardLadder(PriceCase):
    def test_every_printing_of_op05_119_is_listed(self):
        d = self.run_json("card", "OP05-119")
        self.assertEqual(d["code"], "OP05-119")
        self.assertEqual(d["name"], "Monkey.D.Luffy")
        tcg = d["tcgplayer"]["rows"]
        self.assertEqual(len(tcg), 10)
        got = sorted((r["variant"], r["group"]) for r in tcg)
        self.assertIn(("base", "OP05"), got)
        self.assertIn(("Alternate Art", "OP05"), got)
        self.assertIn(("Manga", "OP05"), got)
        self.assertIn(("Reprint", "PRB01"), got)
        self.assertIn(("Wanted Poster", "OP09"), got)
        self.assertIn(("SP", "OP11"), got)
        self.assertIn(("SP Gold", "OP11"), got)
        self.assertIn(("promo: English Version 2nd Anniversary Set", "OP-PR"), got)
        by = {(r["variant"], r["group"]): r for r in tcg}
        self.assertEqual(by[("base", "OP05")]["market_usd"], "21.09")
        self.assertEqual(by[("Alternate Art", "OP05")]["market_usd"], "140.54")
        self.assertEqual(by[("SP Gold", "OP11")]["market_usd"], "13000.00")
        cm = d["cardmarket"]["rows"]
        self.assertEqual(len(cm), 21)
        langs = [r["lang"] for r in cm]
        self.assertEqual((langs.count("EN"), langs.count("JP"), langs.count("unknown")), (9, 10, 2))
        self.assertEqual(len(d["bountypedia_versions"]), 10)
        self.assertTrue(d["bountypedia_versions"][0]["url"].startswith("https://bountypedia.com/en/one-piece/modern/optcg/op-05/"))

    def test_tcgplayer_rows_sorted_cheapest_first_and_empty_market_last(self):
        d = self.run_json("card", "OP05-119")
        rows = d["tcgplayer"]["rows"]
        priced = [Decimal(r["market_usd"]) for r in rows if r["market_usd"] is not None]
        self.assertEqual(priced, sorted(priced))
        self.assertEqual([r["market_usd"] for r in rows[-2:]], [None, None])
        self.assertTrue(all(r["variant"] == "Manga" for r in rows[-2:]))

    def test_cardmarket_rows_sorted_inside_each_language(self):
        d = self.run_json("card", "OP05-119")
        for lang in ("EN", "JP"):
            trends = [Decimal(r["trend_eur"]) for r in d["cardmarket"]["rows"] if r["lang"] == lang and r["trend_eur"]]
            self.assertEqual(trends, sorted(trends))

    def test_expansion_language_comes_from_the_map(self):
        d = self.run_json("card", "OP05-119")
        by_exp = {}
        for r in d["cardmarket"]["rows"]:
            by_exp.setdefault(r["id_expansion"], set()).add(r["lang"])
        self.assertEqual(by_exp[5426], {"EN"})
        self.assertEqual(by_exp[5481], {"JP"})
        self.assertEqual(by_exp[5805], {"EN"})
        self.assertEqual(by_exp[5804], {"JP"})
        self.assertEqual(by_exp[5510], {"unknown"})
        en = {r["id_product"]: r for r in d["cardmarket"]["rows"]}
        self.assertEqual(en[747876]["trend_eur"], "13.25")
        self.assertEqual(en[747878]["trend_eur"], "12008.32")
        self.assertEqual(en[733463]["trend_eur"], "3672.86")

    def test_thin_market_is_flagged_and_an_ask_is_not_a_sale(self):
        d = self.run_json("card", "OP05-119")
        manga = [r for r in d["tcgplayer"]["rows"] if r["variant"] == "Manga" and r["group"] == "OP05"][0]
        self.assertIsNone(manga["market_usd"])
        self.assertEqual(manga["low_usd"], "8500.00")
        self.assertTrue(any("asking price, not a sale" in f for f in manga["flags"]))
        gold = [r for r in d["tcgplayer"]["rows"] if r["variant"] == "SP Gold"][0]
        self.assertTrue(any("few copies listed" in f for f in gold["flags"]))
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0)
        self.assertIn("no recent sales", text)
        self.assertIn("low = lowest asking price, not a sale", text)

    def test_text_names_kind_of_number_currency_and_dates(self):
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0)
        self.assertIn("never to the bare number", text)
        self.assertIn("market = recent sales average", text)
        self.assertIn("file dated 2026-12-20 20:01 UTC", text)
        self.assertIn("price guide file created 2026-12-21T02:47:01+0100", text)
        self.assertIn("trend = Cardmarket trend price", text)
        self.assertIn("market USD", text)
        self.assertIn("trend EUR", text)
        self.assertIn("Never compare these with TCGplayer", text)
        self.assertIn("Which printing is yours?", text)
        self.assertIn("Not financial advice", text)
        self.assertNotIn("\u2014", text)

    def test_ladder_makes_the_variant_trap_visible(self):
        d = self.run_json("card", "OP05-119")
        lad = d["ladder"]["TCGplayer"]
        self.assertEqual((lad["low"], lad["high"]), ("19.66", "13000.00"))
        self.assertGreater(Decimal(lad["multiple"]), 600)
        self.assertEqual(d["ladder"]["Cardmarket EN"]["high"], "12008.32")
        self.assertIn("bare card number is not enough", d["warning"])

    def test_currency_column_uses_ecb_rate_with_its_date(self):
        code, text = self.run_tool("card", "OP05-119", "--currency", "EUR")
        self.assertEqual(code, 0)
        self.assertIn("~market EUR", text)
        self.assertIn("1 EUR = 1.0704 USD (ECB euro reference rate, 2026-12-18)", text)
        d = self.run_json("card", "OP05-119", "--currency", "EUR")
        base = [r for r in d["tcgplayer"]["rows"] if r["variant"] == "base"][0]
        self.assertEqual(base["market_eur_converted"], str((Decimal("21.09") / Decimal("1.0704")).quantize(Decimal("0.01"))))

    def test_price_check_is_user_supplied_and_finds_nearest_printings(self):
        d = self.run_json("card", "OP09-004", "--price", "150", "--currency", "EUR")
        pc = d["price_check"]
        self.assertEqual(pc["kind"], "user-supplied")
        self.assertEqual(pc["price"], "150.00")
        self.assertEqual(pc["nearest"][0]["market"], "Cardmarket JP")
        self.assertTrue(any(r["printing"].startswith("Wanted Poster") for r in pc["nearest"]))

    def test_money_in_json_is_a_decimal_string(self):
        d = self.run_json("card", "OP09-004")
        for r in d["tcgplayer"]["rows"]:
            for k in ("market_usd", "low_usd"):
                if r[k] is not None:
                    self.assertIsInstance(r[k], str)
                    self.assertRegex(r[k], r"^\d+\.\d{2}$")

    def test_unknown_number_gives_empty_markets_not_a_guess(self):
        code, text = self.run_tool("card", "OP05-999")
        self.assertEqual(code, 0)
        self.assertIn("No printing of OP05-999 found", text)
        self.assertIn("No product named (OP05-999)", text)

    def test_missing_index_prints_one_clear_line(self):
        old = P.index_candidates
        P.index_candidates = lambda: [self.tmp / "nowhere" / "cards-index.json"]
        try:
            code, text = self.run_tool("card", "OP05-119")
        finally:
            P.index_candidates = old
        self.assertEqual(code, 0)
        self.assertEqual(text.count("Bountypedia card index not found"), 1)
        self.assertIn("BOUNTY_DATA_DIR", text)
        self.assertNotIn("http://", text.split("Bountypedia card index not found")[1].split("\n")[0])


class TestSpread(PriceCase):
    def unit(self, d, set_code):
        return [u for u in d["units"] if u["set"] == set_code][0]

    def test_shanks_wanted_poster_and_alternate_art_are_not_swapped(self):
        d = self.run_json("spread", "OP09-004")
        u = self.unit(d, "OP09")
        self.assertEqual(u["status"], "paired")
        pairs = {p["variant"]: p for p in u["pairs"]}
        self.assertEqual(sorted(pairs), ["Alternate Art", "Manga", "Wanted Poster", "base"])
        # the real Cardmarket products, by price level
        self.assertEqual(pairs["base"]["cardmarket_id_product"], 802863)
        self.assertEqual(pairs["Alternate Art"]["cardmarket_id_product"], 802864)
        self.assertEqual(pairs["Wanted Poster"]["cardmarket_id_product"], 802865)
        self.assertEqual(pairs["Manga"]["cardmarket_id_product"], 802866)
        self.assertEqual(pairs["Alternate Art"]["tcgplayer_market_usd"], "25.15")
        self.assertEqual(pairs["Alternate Art"]["cardmarket_trend_eur"], "17.64")
        self.assertEqual(pairs["Wanted Poster"]["tcgplayer_market_usd"], "192.66")
        self.assertEqual(pairs["Wanted Poster"]["cardmarket_trend_eur"], "174.65")
        for p in u["pairs"]:
            self.assertTrue(Decimal("0.4") <= Decimal(p["ratio"]) <= Decimal("2.5"))

    def test_naive_id_order_would_have_swapped_them(self):
        """Pairing by product id order, the naive way, gives 5 to 10x errors on this card."""
        g, fx = self.gather("OP09-004")
        tcg = sorted([t for t in g["tcg_rows"] if t["group"] == "OP09"], key=lambda t: t["product_id"])
        cm = sorted([c for c in g["cm_rows"] if c["id_expansion"] == 5755], key=lambda c: c["id_product"])
        naive = {t["variant"]: c["id_product"] for t, c in zip(tcg, cm)}
        self.assertEqual(naive["Manga"], 802864)  # Manga at 1,746.66 USD against a 17.64 EUR row
        self.assertEqual(naive["Wanted Poster"], 802866)
        wrong_ratio = P.eur_to_usd(cm[1]["trend"], fx) / [t for t in tcg if t["variant"] == "Manga"][0]["market"]
        self.assertLess(wrong_ratio, Decimal("0.05"))
        units, _, _ = P.build_units(g["tcg_rows"], g["cm_rows"], fx)
        u = [x for x in units if x["set"] == "OP09"][0]
        safe = {p["tcg"]["variant"]: p["cm"]["id_product"] for p in u["pairs"]}
        self.assertNotEqual(naive, safe)
        self.assertEqual(safe["Manga"], 802866)

    def test_gap_math_is_exact(self):
        d = self.run_json("spread", "OP09-004")
        p = [x for x in self.unit(d, "OP09")["pairs"] if x["variant"] == "Wanted Poster"][0]
        cm_usd = Decimal("174.65") * Decimal("1.0704")
        self.assertEqual(p["cardmarket_trend_usd_converted"], str(cm_usd.quantize(Decimal("0.01"))))
        self.assertEqual(p["gap_usd"], str((cm_usd - Decimal("192.66")).quantize(Decimal("0.01"))))
        self.assertEqual(d["fx"]["eur_usd"], "1.0704")
        self.assertEqual(d["fx"]["date"], "2026-12-18")

    def test_refuses_when_cardmarket_order_conflicts(self):
        d = self.run_json("spread", "OP09-004")
        u = self.unit(d, "OP13")
        self.assertEqual(u["status"], "uncertain")
        self.assertEqual(u["pairs"], [])
        self.assertTrue(any("creation order" in r for r in u["reasons"]))
        self.assertEqual(len(u["tcgplayer_rows"]), 2)
        self.assertEqual(len(u["cardmarket_rows"]), 2)
        code, text = self.run_tool("spread", "OP09-004")
        self.assertEqual(code, 0)
        self.assertIn("pairing uncertain, compare by hand", text)
        self.assertIn("SP Silver", text)
        self.assertIn("1,638.88", text)

    def test_refuses_when_ratio_is_outside_the_window(self):
        d = self.run_json("spread", "OP05-100")
        u = self.unit(d, "OP05")
        self.assertEqual(u["status"], "uncertain")
        self.assertTrue(any("outside the sanity window" in r for r in u["reasons"]))
        self.assertEqual(u["pairs"], [])

    def test_refuses_when_a_printing_has_no_price(self):
        d = self.run_json("spread", "OP09-118")
        u = self.unit(d, "OP09")
        self.assertEqual(u["status"], "uncertain")
        self.assertTrue(any("no price at all" in r for r in u["reasons"]))

    def test_refuses_when_variant_counts_differ(self):
        g, fx = self.gather("OP09-004")
        tcg = [t for t in g["tcg_rows"] if t["group"] == "OP09"]
        cm = [c for c in g["cm_rows"] if c["id_expansion"] == 5755][:-1]
        u = P.evaluate_unit("OP09", "booster", tcg, cm, fx)
        self.assertEqual(u["status"], "uncertain")
        self.assertIn("variant counts differ: TCGplayer 4 vs Cardmarket 3", u["reasons"])

    def test_refuses_two_same_rank_variants_with_close_prices(self):
        d = self.run_json("spread", "OP01-006")
        u = self.unit(d, "PRB01")
        self.assertEqual(u["status"], "uncertain")
        self.assertTrue(u["reasons"])

    def test_same_rank_variants_far_apart_are_paired_with_the_reason_shown(self):
        d = self.run_json("spread", "OP13-080")
        u = self.unit(d, "OP13")
        self.assertEqual(u["status"], "paired")
        self.assertTrue(any("share a usual rank" in e for e in u["evidence"]))
        pairs = {p["variant"]: p for p in u["pairs"]}
        self.assertEqual(pairs["Parallel"]["cardmarket_trend_eur"], "409.99")
        self.assertEqual(pairs["Alternate Art"]["cardmarket_trend_eur"], "20.81")

    def test_manga_without_market_price_gets_no_gap(self):
        d = self.run_json("spread", "OP05-119")
        u = self.unit(d, "OP05")
        self.assertEqual(u["status"], "paired")
        manga = [p for p in u["pairs"] if p["variant"] == "Manga"][0]
        self.assertIsNone(manga["tcgplayer_market_usd"])
        self.assertIsNone(manga["gap_usd"])
        self.assertIn("no gap computed", manga["note"])
        self.assertTrue(any("ranked by its lowest ask" in e for e in u["evidence"]))

    def test_japanese_rows_are_never_paired(self):
        for code in ("OP05-119", "OP09-004"):
            d = self.run_json("spread", code)
            exps, _ = P.load_expansions()
            for u in d["units"]:
                for e in u["cardmarket_expansions"]:
                    self.assertEqual(exps[e]["lang"], "EN")
                for r in u["cardmarket_rows"]:
                    self.assertEqual(r["lang"], "EN")
            self.assertGreater(d["not_paired"]["cardmarket_japanese_rows_left_out"], 0)
        code, text = self.run_tool("spread", "OP05-119")
        self.assertIn("Japanese-version Cardmarket rows are left out on purpose", text)

    def test_promo_printings_are_listed_but_not_paired(self):
        d = self.run_json("spread", "OP05-119")
        left = [r["variant"] for r in d["not_paired"]["tcgplayer_rows"]]
        self.assertEqual(left, ["promo: English Version 2nd Anniversary Set"])
        self.assertEqual(sorted(u["set"] for u in d["units"]), ["OP05", "OP09", "OP11", "PRB01"])

    def test_says_levels_not_arbitrage(self):
        code, text = self.run_tool("spread", "OP09-004")
        self.assertIn("price levels, not executable arbitrage", text)
        self.assertIn("bounty-net", text)
        self.assertIn("market price (recent sales average), USD", text)
        self.assertIn("trend price, EUR", text)

    def test_fx_override_is_marked_user_supplied(self):
        d = self.run_json("spread", "OP09-004", "--fx", "1.10")
        self.assertEqual(d["fx"]["source"], "user-supplied")
        p = [x for x in self.unit(d, "OP09")["pairs"] if x["variant"] == "Wanted Poster"][0]
        self.assertEqual(p["cardmarket_trend_usd_converted"], str((Decimal("174.65") * Decimal("1.10")).quantize(Decimal("0.01"))))
        code, text = P.run(["spread", "OP09-004", "--offline", "--fx", "abc"])
        self.assertEqual(code, 2)

    def test_unmapped_expansion_is_unknown_and_never_paired(self):
        net = P.Net(offline=True)
        cm = P.load_cm(net)
        rows = P.cm_rows_for("OP09-004", cm, {})
        self.assertTrue(rows)
        self.assertTrue(all(r["lang"] == "unknown" and not r["in_map"] for r in rows))
        g, fx = self.gather("OP09-004")
        units, left_tcg, left_cm = P.build_units(g["tcg_rows"], rows, fx)
        self.assertEqual(units, [])
        self.assertEqual(left_cm, [])


class TestSealed(PriceCase):
    def test_sealed_products_on_both_markets(self):
        d = self.run_json("sealed", "OP05")
        tcg = {r["name"]: r for r in d["tcgplayer"]["rows"]}
        self.assertEqual(tcg["Awakening of the New Era - Booster Box"]["market_usd"], "1000.37")
        self.assertEqual(tcg["Awakening of the New Era - Booster Box"]["type"], "booster box")
        self.assertEqual(tcg["Awakening of the New Era - Booster Box Case"]["type"], "case")
        self.assertEqual(tcg["Awakening of the New Era - Booster Pack"]["type"], "booster pack")
        self.assertEqual(tcg["Double Pack Set Volume 2 Display Case"]["type"], "double pack display case")
        self.assertFalse(any(n.upper().startswith("DON!!") for n in tcg))
        self.assertFalse(any("Monkey.D.Luffy" in n for n in tcg))
        cm = {r["name"]: r for r in d["cardmarket"]["rows"]}
        self.assertEqual(cm["Awakening of the New Era Booster Box"]["lang"], "EN")
        self.assertEqual(cm["Awakening of the New Era Booster Box"]["trend_eur"], "650.81")
        self.assertEqual(cm["Awakening of the New Era Booster Box (Non-English)"]["lang"], "JP")
        self.assertEqual(cm["Awakening of the New Era Booster Box (Non-English)"]["trend_eur"], "161.02")
        self.assertFalse(any("Set - " in n for n in cm), "Cardmarket lots are not sealed products")
        self.assertIn("2026-12-20", d["tcgplayer"]["data_date"])
        self.assertIn("2026-12-21", d["cardmarket"]["data_date"])

    def test_sealed_text(self):
        code, text = self.run_tool("sealed", "op-09")
        self.assertEqual(code, 0)
        self.assertIn("OP09  sealed products", text)
        self.assertIn("Emperors in the New World - Booster Box", text)
        self.assertIn("never compare it with TCGplayer", text)
        self.assertIn("says nothing about what a box contains", text)
        low = text.lower()
        for word in ("expected value", "rip", "pull rate"):
            self.assertNotIn(word, low)


class TestSourcesAndCache(PriceCase):
    def test_sources_lists_dates_cache_and_etiquette(self):
        code, text = self.run_tool("sources")
        self.assertEqual(code, 0)
        self.assertIn("bounty-skill/0.1 (+https://bountypedia.com)", text)
        self.assertIn("last build 2026-12-20T20:05:43+0000", text)
        self.assertIn("price guide created 2026-12-21T02:47:01+0100", text)
        self.assertIn("rates of 2026-12-18", text)
        self.assertIn("tcgcsv.com_tcgplayer_68_groups.json", text)
        self.assertIn("stop on HTTP 403 / 429", text)
        d = self.run_json("sources")
        self.assertEqual(len(d["sources"]), 3)
        self.assertGreater(d["expansion_map"]["entries"], 100)

    def test_offline_with_empty_cache_stops_with_a_clear_message(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        os.environ["BOUNTY_CACHE"] = str(empty)
        code, text = P.run(["card", "OP05-119", "--offline"])
        self.assertEqual(code, P.CacheMiss.exit_code)
        self.assertIn("is not in the cache", text)
        self.assertIn("Run once without --offline", text)

    def test_cache_names_are_stable(self):
        self.assertEqual(P.cache_name(P.URL_TCG_GROUPS), "tcgcsv.com_tcgplayer_68_groups.json")
        self.assertEqual(P.cache_name(P.URL_TCG_GROUP.format(gid=23213, kind="prices")), "tcgcsv.com_tcgplayer_68_23213_prices.json")
        self.assertTrue(P.cache_name(P.URL_ECB).endswith("eurofxref-daily.xml"))

    def test_only_the_needed_groups_are_read(self):
        g, _ = self.gather("OP05-119")
        read = [x["group"] for x in g["groups_read"]]
        self.assertEqual(read[0], "OP05")
        self.assertEqual(sorted(read), ["OP-PR", "OP05", "OP09", "OP11", "PRB01"])
        self.assertLessEqual(len(read), P.MAX_GROUPS)
        skipped = {x["group"]: x["why"] for x in g["groups_skipped"]}
        self.assertIn("OP05 ANN", skipped)
        self.assertIn("no release event printing", skipped["OP05 ANN"])

    def test_release_event_group_is_read_when_cardmarket_lists_such_a_printing(self):
        groups, _ = P.load_groups(P.Net(offline=True))
        picked, skipped = P.select_groups(groups, "OP05-002", [("OP05", "release-event", "the Cardmarket catalogue")], set())
        self.assertEqual([g["abbr"] for g, _ in picked], ["OP05", "OP05 ANN"])
        picked, skipped = P.select_groups(groups, "OP05-002", [("HOME-EVENTS", "release-event", "no Cardmarket row")], set())
        self.assertEqual([g["abbr"] for g, _ in picked], ["OP05", "OP05 ANN"])
        picked, skipped = P.select_groups(groups, "P-001", [], set())
        self.assertEqual([g["abbr"] for g, _ in picked], ["OP-PR"])
        picked, skipped = P.select_groups(groups, "EB04-001", [], set())
        self.assertEqual([g["abbr"] for g, _ in picked], ["OP14-EB04"])

    def test_fx_parsing(self):
        fx = P.load_fx(P.Net(offline=True))
        self.assertEqual(fx["USD"], Decimal("1.0704"))
        self.assertEqual(fx["JPY"], Decimal("172.87"))
        self.assertEqual(fx["date"], "2026-12-18")
        self.assertEqual(P.q2(P.eur_to_usd(Decimal("100"), fx)), Decimal("107.04"))


class FakeResponse(object):
    def __init__(self, body, headers=None):
        self._body = body
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class NetworkCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-net-"))
        self._urlopen = urllib.request.urlopen
        self._sleep = P.time.sleep
        self._gap = P.MIN_GAP
        P.time.sleep = lambda s: None
        P.MIN_GAP = 0.0
        self.calls = []

    def tearDown(self):
        urllib.request.urlopen = self._urlopen
        P.time.sleep = self._sleep
        P.MIN_GAP = self._gap
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def fake(self, behaviour):
        def opener(req, timeout=None):
            self.calls.append((req.full_url, dict(req.header_items()), timeout))
            return behaviour(len(self.calls))

        urllib.request.urlopen = opener

    def http_error(self, code):
        return urllib.error.HTTPError("https://tcgcsv.com/x", code, "err", {}, io.BytesIO(b""))


class TestNetworkRules(NetworkCase):
    def test_429_stops_at_once_without_retry(self):
        def behaviour(n):
            raise self.http_error(429)

        self.fake(behaviour)
        net = P.Net(root=self.tmp)
        with self.assertRaises(P.SourceBlocked) as cm:
            net.get(P.URL_TCG_GROUPS)
        self.assertEqual(len(self.calls), 1)
        self.assertIn("HTTP 429", str(cm.exception))
        self.assertIn("not working around it", str(cm.exception))

    def test_403_stops_at_once(self):
        def behaviour(n):
            raise self.http_error(403)

        self.fake(behaviour)
        with self.assertRaises(P.SourceBlocked):
            P.Net(root=self.tmp).get(P.URL_CM_PRICES)
        self.assertEqual(len(self.calls), 1)

    def test_challenge_page_stops(self):
        self.fake(lambda n: FakeResponse(b"<!DOCTYPE html><html><title>Just a moment...</title><div id='cf-chl'></div></html>"))
        with self.assertRaises(P.SourceBlocked):
            P.Net(root=self.tmp).get(P.URL_CM_PRICES)
        self.assertEqual(len(self.calls), 1)
        cached = [f.name for f in self.tmp.glob("*") if not f.name.startswith("_")]
        self.assertEqual(cached, [], "a challenge page must not be cached")

    def test_server_error_is_retried_once_only(self):
        def behaviour(n):
            raise self.http_error(500)

        self.fake(behaviour)
        with self.assertRaises(P.ToolError) as cm:
            P.Net(root=self.tmp).get(P.URL_TCG_GROUPS)
        self.assertNotIsInstance(cm.exception, P.SourceBlocked)
        self.assertEqual(len(self.calls), 2)

    def test_user_agent_timeout_and_cache(self):
        self.fake(lambda n: FakeResponse(b'{"results": []}', {"Last-Modified": "Sun, 20 Dec 2026 20:01:19 GMT"}))
        net = P.Net(root=self.tmp)
        body, meta = net.get(P.URL_TCG_GROUPS)
        self.assertEqual(body, b'{"results": []}')
        self.assertFalse(meta["from_cache"])
        url, headers, timeout = self.calls[0]
        self.assertEqual(headers.get("User-agent"), "bounty-skill/0.1 (+https://bountypedia.com)")
        self.assertEqual(timeout, 10)
        body2, meta2 = net.get(P.URL_TCG_GROUPS)
        self.assertTrue(meta2["from_cache"])
        self.assertEqual(len(self.calls), 1, "a fresh cache entry is not fetched again")
        self.assertEqual(meta2["last_modified"], "Sun, 20 Dec 2026 20:01:19 GMT")

    def test_only_allowed_hosts_are_in_the_tool(self):
        src = TOOL.read_text(encoding="utf-8")
        hosts = set(__import__("re").findall(r"https?://([a-z0-9.-]+)", src))
        self.assertEqual(hosts, {"tcgcsv.com", "downloads.s3.cardmarket.com", "www.ecb.europa.eu", "bountypedia.com"})
        self.assertEqual(src.count("urlopen("), 1, "one http helper only")


class TestExpansionMap(PriceCase):
    def test_map_file_is_complete_and_honest(self):
        data = json.loads((TOOL.parent.parent / "references" / "expansions.json").read_text(encoding="utf-8"))
        self.assertEqual(data["checked"], "2026-12-21")
        exps = data["expansions"]
        self.assertGreaterEqual(len(exps), 150)
        for k, e in exps.items():
            self.assertIn(e["lang"], ("EN", "JP", "unknown"), k)
            self.assertTrue(e["evidence"], k)
            self.assertTrue(e["kind"], k)
            if e["lang"] == "unknown":
                self.assertEqual(e["confidence"], "none", k)
            else:
                self.assertIn(e["confidence"], ("high", "medium", "low"), k)
            if e.get("twin"):
                t = exps[str(e["twin"])]
                self.assertEqual(t["set"], e["set"], k)
                self.assertNotEqual(t["lang"], e["lang"], k)
        for sid, lang, set_code in ((5426, "EN", "OP05"), (5481, "JP", "OP05"), (5229, "EN", "OP01"), (5484, "JP", "OP01"), (5755, "EN", "OP09"), (5887, "JP", "OP09")):
            self.assertEqual((exps[str(sid)]["lang"], exps[str(sid)]["set"]), (lang, set_code))
        self.assertEqual(exps["5426"]["twin"], 5481)
        self.assertEqual(exps["5510"]["lang"], "unknown")

    def test_every_main_booster_set_has_both_languages(self):
        exps, _ = P.load_expansions()
        for n in range(1, 19):
            code = "OP%02d" % n
            langs = sorted(e["lang"] for e in exps.values() if e["set"] == code and e["kind"] == "booster")
            self.assertEqual(langs, ["EN", "JP"], code)

    def test_derivation_reads_the_language_label_of_sealed_products(self):
        net = P.Net(offline=True)
        cm = P.load_cm(net, want_nonsingles=True)
        groups, _ = P.load_groups(net)
        d = P.derive_expansions(cm["singles"], cm["nonsingles"], cm["prices"], groups)
        self.assertEqual((d[5481]["lang"], d[5481]["kind"]), ("JP", "booster"))
        self.assertEqual((d[5426]["lang"], d[5426]["kind"]), ("EN", "booster"))
        self.assertEqual(d[5426]["twin"], 5481)
        self.assertEqual((d[5887]["lang"], d[5755]["lang"]), ("JP", "EN"))
        self.assertEqual(d[5565]["kind"], "release-event")
        self.assertTrue(any("Non-English" in e for e in d[5481]["evidence"]))
        # an expansion with singles but no sealed product has no label to read
        self.assertEqual(d[6033]["lang"], "unknown")

    def test_expansions_check_runs_offline(self):
        code, text = self.run_tool("expansions", "--check")
        self.assertEqual(code, 0)
        self.assertIn("missing from the map: none", text)


class TestReviewFixes(PriceCase):
    """Bugs found in review: each test failed before its fix."""

    def age_cache(self, hours):
        cache = self.tmp / "price"
        for mp in cache.glob("*.meta.json"):
            meta = json.loads(mp.read_text(encoding="utf-8"))
            meta["fetched_at"] = P.time.time() - hours * 3600.0
            mp.write_text(json.dumps(meta), encoding="utf-8")

    def test_price_check_ranks_by_multiple_and_keeps_the_cheaper_printings(self):
        # 45 USD is 2.1 times the base (21.09 USD) and 289 times under the SP Gold (13,000 USD).
        # Sorting on the percent difference listed the dear printings and dropped the base.
        d = self.run_json("card", "OP05-119", "--price", "45")
        near = d["price_check"]["nearest"]
        names = [r["printing"] for r in near]
        self.assertIn("base (OP05)", names)
        self.assertNotIn("SP Gold (OP11)", names)
        self.assertNotIn("SP (OP11)", names)
        price = Decimal("45")
        mult = [max(price / Decimal(r["ref"]), Decimal(r["ref"]) / price) for r in near]
        self.assertEqual(mult, sorted(mult))
        self.assertLess(max(mult), Decimal("2.5"))
        self.assertTrue(all(r["ref_currency"] == "USD" for r in near))
        self.assertTrue(d["price_check"]["currency_assumed"])
        code, text = self.run_tool("card", "OP05-119", "--price", "45")
        self.assertIn("the price was read as USD", text)

    def test_price_check_shows_the_converted_reference(self):
        code, text = self.run_tool("card", "OP09-004", "--price", "150", "--currency", "EUR")
        self.assertEqual(code, 0)
        eur = (Decimal("192.66") / Decimal("1.0704")).quantize(Decimal("0.01"))
        self.assertIn("market price 192.66 USD (~{} EUR after FX)".format(eur), text)
        self.assertNotIn("the price was read as USD", text)

    def test_bad_price_stops_cleanly(self):
        for bad in ("nan", "inf", "-5", "0", "1,25", "abc", "12 USD"):
            code, text = self.run_tool("card", "OP05-119", "--price", bad)
            self.assertEqual(code, 2, bad)
            self.assertTrue(text.startswith("STOP: --price expects"), text)

    def test_price_reads_thousands_separator_and_symbol(self):
        self.assertEqual(P.parse_amount("1,250"), (Decimal("1250"), None))
        self.assertEqual(P.parse_amount("$1,250.50"), (Decimal("1250.50"), "USD"))
        self.assertEqual(P.parse_amount("\u20ac150"), (Decimal("150"), "EUR"))
        self.assertEqual(P.parse_amount(" 16200 "), (Decimal("16200"), None))
        d = self.run_json("card", "OP05-119", "--price", "\u20ac150")
        self.assertEqual((d["price_check"]["price"], d["price_check"]["currency"]), ("150.00", "EUR"))
        self.assertFalse(d["price_check"]["currency_assumed"])
        code, text = self.run_tool("card", "OP05-119", "--price", "\u20ac150", "--currency", "USD")
        self.assertEqual(code, 2)
        self.assertIn("one currency", text)

    def test_bad_fx_stops_every_command(self):
        for bad in ("nan", "inf", "0", "9", "abc", "-1.07"):
            for cmd in (["card", "OP05-119"], ["spread", "OP09-004"], ["sealed", "OP05"]):
                code, text = self.run_tool(*(cmd + ["--fx", bad]))
                self.assertEqual(code, 2, (cmd, bad))
                self.assertTrue(text.startswith("STOP: --fx"), text)

    def test_nan_in_a_source_file_is_a_missing_price(self):
        self.assertIsNone(P.dec(Decimal("NaN")))
        self.assertIsNone(P.dec(float("inf")))
        self.assertIsNone(P.dec(float("nan")))
        self.assertIsNone(P.dec(0))
        self.assertEqual(P.dec(21.09), Decimal("21.09"))

    def test_listing_title_names_the_number_it_holds(self):
        with self.assertRaises(P.ToolError) as cm:
            P.normalize_code("\u3010PSA10\u3011\u30eb\u30d5\u30a3 OP05-119 SEC \u30d1\u30e9\u30ec\u30eb")
        msg = str(cm.exception)
        self.assertIn("The text holds OP05-119", msg)
        self.assertIn("cardid.py parse", msg)
        with self.assertRaises(P.ToolError) as cm:
            P.normalize_code("C-A2")
        self.assertNotIn("The text holds", str(cm.exception))

    def test_old_cache_used_offline_is_announced(self):
        self.age_cache(1)
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0)
        self.assertNotIn("Offline: the cached copy", text)
        self.age_cache(120)
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0)
        self.assertEqual(text.count("Offline: the cached copy of tcgcsv.com"), 1)
        self.assertEqual(text.count("Offline: the cached copy of downloads.s3.cardmarket.com"), 1)
        self.assertIn("downloaded 120 h ago", text)
        self.assertIn("file dated 2026-12-20 20:01 UTC", text, "the date shown stays the date of the data")
        d = self.run_json("spread", "OP09-004")
        self.assertTrue(any("Offline: the cached copy" in n for n in d["notes"]))
        d = self.run_json("sealed", "OP05")
        self.assertTrue(any("Offline: the cached copy" in n for n in d["notes"]))

    def test_download_time_is_not_passed_off_as_the_file_date(self):
        mp = self.tmp / "price" / "tcgcsv.com_tcgplayer_68_23213_prices.json.meta.json"
        meta = json.loads(mp.read_text(encoding="utf-8"))
        meta.pop("last_modified", None)
        mp.write_text(json.dumps(meta), encoding="utf-8")
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0)
        self.assertIn("tcgcsv gave no file date for group OP05", text)
        self.assertIn("the prices can be older", text)

    def test_damaged_sidecar_does_not_crash(self):
        cache = self.tmp / "price"
        (cache / "tcgcsv.com_tcgplayer_68_groups.json.meta.json").write_text("null", encoding="utf-8")
        (cache / "tcgcsv.com_tcgplayer_68_23213_prices.json.meta.json").write_text('{"fetched_at": null}', encoding="utf-8")
        (cache / "tcgcsv.com_tcgplayer_68_23589_prices.json.meta.json").write_text("{not json", encoding="utf-8")
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0, text)
        self.assertIn("TCGPLAYER", text)

    def test_low_confidence_expansion_is_never_paired(self):
        g, fx = self.gather("OP09-004")
        units, _, _ = P.build_units(g["tcg_rows"], g["cm_rows"], fx)
        self.assertEqual([u["status"] for u in units if u["set"] == "OP09" and u["kind"] == "booster"], ["paired"])
        g, fx = self.gather("OP09-004")
        for r in g["cm_rows"]:
            if r["lang"] == "EN" and r["set"] == "OP09" and r["kind"] == "booster":
                r["confidence"] = "low"
        units, _, _ = P.build_units(g["tcg_rows"], g["cm_rows"], fx)
        u = [u for u in units if u["set"] == "OP09" and u["kind"] == "booster"][0]
        self.assertEqual(u["status"], "uncertain")
        self.assertEqual(u["pairs"], [])
        self.assertTrue(any("not established well enough" in r for r in u["reasons"]))
        self.assertTrue(all(r["pairs_with"] is None for r in g["cm_rows"] if r["set"] == "OP09" and r["lang"] == "EN"))

    def test_sealed_names_a_low_confidence_english_expansion(self):
        exps, meta = P.load_expansions()
        self.assertEqual(exps[5426]["lang"], "EN")
        exps[5426] = dict(exps[5426], confidence="low")
        old = P.load_expansions
        P.load_expansions = lambda: (exps, meta)
        try:
            d = self.run_json("sealed", "OP05")
        finally:
            P.load_expansions = old
        self.assertTrue(any("expansion 5426 is read as English with low confidence" in n for n in d["notes"]))
        d = self.run_json("sealed", "OP05")
        self.assertFalse(any("low confidence" in n for n in d["notes"]))

    def test_pairing_evidence_does_not_claim_a_ratio_test_that_did_not_run(self):
        fx = P.load_fx(P.Net(offline=True))
        t = {"group": "PRB01", "sub_count": 1, "market": None, "low": Decimal("5000"), "product_id": 1, "tier": Decimal("3"), "variant": "Manga"}
        c = {"id_expansion": 5805, "confidence": "high", "id_product": 9, "trend": Decimal("8770.54"), "pairs_with": None}
        u = P.evaluate_unit("PRB01", "booster", [t], [c], fx)
        self.assertEqual(u["status"], "paired")
        self.assertIsNone(u["pairs"][0]["gap_usd"])
        self.assertFalse(any("every tested ratio" in e for e in u["evidence"]))
        self.assertTrue(any("no ratio could be tested" in e for e in u["evidence"]))


class TestHeaderCase(unittest.TestCase):
    def test_lower_case_header_names_are_read(self):
        tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-hdr-"))
        old_open, old_sleep, old_gap = urllib.request.urlopen, P.time.sleep, P.MIN_GAP
        P.time.sleep = lambda s: None
        P.MIN_GAP = 0.0
        urllib.request.urlopen = lambda req, timeout=None: FakeResponse(
            b'{"results": []}', {"last-modified": "Sun, 20 Dec 2026 20:01:19 GMT", "etag": '"abc"'}
        )
        try:
            body, meta = P.Net(root=tmp).get(P.URL_TCG_GROUPS)
            self.assertEqual(meta["last_modified"], "Sun, 20 Dec 2026 20:01:19 GMT")
            self.assertEqual(meta["etag"], '"abc"')
            again = P.Net(root=tmp, offline=True).read_meta(P.URL_TCG_GROUPS)
            self.assertEqual(again["last_modified"], "Sun, 20 Dec 2026 20:01:19 GMT")
        finally:
            urllib.request.urlopen, P.time.sleep, P.MIN_GAP = old_open, old_sleep, old_gap
            shutil.rmtree(str(tmp), ignore_errors=True)


class TestSkillFile(unittest.TestCase):
    def test_skill_md_frontmatter(self):
        skill = TOOL.parent.parent
        text = (skill / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        front = text.split("---\n")[1]
        self.assertIn("name: bounty\n", front)
        desc = front.split("description:")[1].split("\nlicense:")[0]
        desc = " ".join(desc.replace(">-", " ").split())
        self.assertLess(len(desc), 900)
        # the subject comes first (hosts cut long descriptions after a few words), then the triggers
        self.assertTrue(desc.startswith("One Piece Card Game (OPTCG"), desc[:40])
        self.assertIn("Use when", desc)
        self.assertIn("One Piece Card Game", desc)
        self.assertIn("OPTCG", desc)
        for phrase in ("how much is", "price of", "worth", "is this price fair", "TCGplayer vs Cardmarket",
                       "find the cheapest listing", "last sold"):
            self.assertIn(phrase, desc)
        self.assertIn("scripts/prices.py card", text)
        self.assertIn("references/prices.md", text)
        self.assertIn("Data: Bountypedia card index (bountypedia.com) and the public sources named above", text)
        self.assertNotIn("\u2014", text)
        # the manual of the tool is a reference note of the skill
        manual = (skill / "references" / "prices.md").read_text(encoding="utf-8")
        self.assertIn("scripts/prices.py", manual)
        self.assertIn("Data: Bountypedia card index (bountypedia.com) and the public sources named above", manual)
        self.assertNotIn("\u2014", manual)


class TestOlderCards(PriceCase):
    """A code from before 2022 has no price row: the tool says so and names the next step."""

    def setUp(self):
        super().setUp()
        os.environ["BOUNTY_DATA_DIR"] = str(ROOT / "tests" / "fixtures" / "id")

    def test_a_code_from_before_2022_says_where_to_go(self):
        code, text = self.run_tool("card", "C-A2")
        self.assertEqual(code, 2)
        self.assertEqual(text.count("\n"), 0)
        self.assertIn("'C-A2' is not a card number of the modern game", text)
        self.assertIn("under Carddass Hyper Battle: a collection from before 2022", text)
        self.assertIn("There is no price row for it.", text)
        self.assertIn("Next: links.py card C-A2 --lang jp, then the last sales", text)

    def test_a_short_code_shared_by_several_collections(self):
        code, text = self.run_tool("card", "11")
        self.assertEqual(code, 2)
        self.assertIn("Visual Adventure", text)
        self.assertIn("Carddass Masters", text)
        self.assertIn("links.py card 11 --lang jp", text)

    def test_a_text_the_card_list_does_not_hold_gets_no_such_line(self):
        for typed in ("ZZZ", "Luffy", "OP05-119 PSA 10"):
            code, text = self.run_tool("card", typed)
            self.assertEqual(code, 2, typed)
            self.assertNotIn("before 2022", text, typed)
        self.assertEqual(P.older_card_hint(""), "")
        self.assertEqual(P.older_card_hint("OP05-119"), "")

    def test_the_japanese_rows_say_they_carry_no_art_name(self):
        code, text = self.run_tool("card", "OP05-119")
        self.assertEqual(code, 0)
        lines = text.splitlines()
        at = [i for i, line in enumerate(lines) if "Japanese printings" in line]
        self.assertEqual(len(at), 1)
        self.assertIn("These rows carry no art name: show every row of an expansion or none, "
                      "never one row picked by its rank or its price.", lines[at[0] + 1])
        self.assertEqual(text.count("These rows carry no art name"), 1)

    def test_no_home_folder_is_not_a_crash(self):
        real_home = P.Path.home

        def no_home():
            raise RuntimeError("Could not determine home directory.")

        P.Path.home = staticmethod(no_home)
        try:
            places = P.index_candidates()
        finally:
            P.Path.home = real_home
        self.assertEqual(len(places), 2)        # the folder of BOUNTY_DATA_DIR and the skill's own


class TestNoNetwork(unittest.TestCase):
    """In a sandbox with no network the tool says which hosts to allow, and gives no price."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-nonet-"))
        self._env = os.environ.get("BOUNTY_CACHE")
        os.environ["BOUNTY_CACHE"] = str(self.tmp)
        self._urlopen = urllib.request.urlopen
        self._sleep = P.time.sleep
        P.time.sleep = lambda seconds: None

    def tearDown(self):
        urllib.request.urlopen = self._urlopen
        P.time.sleep = self._sleep
        if self._env is None:
            os.environ.pop("BOUNTY_CACHE", None)
        else:
            os.environ["BOUNTY_CACHE"] = self._env
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    SENTENCE = (
        "STOP: The sandbox or the network blocks downloads.s3.cardmarket.com. "
        "Allow tcgcsv.com, downloads.s3.cardmarket.com, www.ecb.europa.eu, or run with --offline."
    )

    def blocked_run(self, error):
        calls = []

        def opener(*args, **kwargs):
            calls.append(kwargs.get("timeout"))
            raise error

        urllib.request.urlopen = opener
        code, text = P.run(["card", "OP05-119"])
        return code, text, calls

    def test_no_answer_from_the_host_names_the_three_hosts(self):
        code, text, calls = self.blocked_run(urllib.error.URLError("[Errno 111] Connection refused"))
        self.assertEqual(code, P.NoNetwork.exit_code)
        self.assertEqual(code, 5)
        self.assertEqual(text, self.SENTENCE)
        self.assertEqual(len(calls), 1, "a refused connection is not tried again")
        self.assertNotIn("Traceback", text)

    def test_a_refused_proxy_tunnel(self):
        code, text, calls = self.blocked_run(urllib.error.URLError(OSError("Tunnel connection failed: 403 Forbidden")))
        self.assertEqual((code, text), (5, self.SENTENCE))
        self.assertEqual(len(calls), 1)

    def test_a_name_that_does_not_resolve(self):
        for err in (
            urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")),
            urllib.error.URLError(OSError("[Errno -3] Temporary failure in name resolution")),
        ):
            code, text, calls = self.blocked_run(err)
            self.assertEqual((code, text), (5, self.SENTENCE), err)
            self.assertEqual(len(calls), 1)

    def test_a_timeout(self):
        for err in (urllib.error.URLError(socket.timeout("timed out")), socket.timeout("The read operation timed out"), TimeoutError("timed out")):
            code, text, calls = self.blocked_run(err)
            self.assertEqual((code, text), (5, self.SENTENCE), err)
            self.assertEqual(len(calls), 1, "a timeout is not waited for twice")
            self.assertEqual(calls[0], 10)

    def test_another_network_error_keeps_its_cause_and_the_rule(self):
        err = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed: unable to get local issuer certificate"))
        code, text, calls = self.blocked_run(err)
        self.assertEqual(code, 5)
        self.assertEqual(len(calls), 2, "one retry at most")
        self.assertTrue(text.startswith("STOP: "), text)
        self.assertEqual(text.count("\n"), 0)
        self.assertIn("certificate verify failed", text)
        for host in ("tcgcsv.com", "downloads.s3.cardmarket.com", "www.ecb.europa.eu"):
            self.assertIn(host, text)
        self.assertIn("do not replace it with a number from memory", text)

    def test_the_json_form_carries_the_kind(self):
        def refused(*args, **kwargs):
            raise OSError("Network is unreachable")

        urllib.request.urlopen = refused
        code, text = P.run(["card", "OP05-119", "--json"])
        self.assertEqual(code, 5)
        self.assertEqual(json.loads(text)["kind"], "NoNetwork")

    def test_a_refusal_by_the_site_is_still_a_block(self):
        def blocked(*args, **kwargs):
            raise urllib.error.HTTPError("https://tcgcsv.com/x", 403, "Forbidden", {}, None)

        urllib.request.urlopen = blocked
        code, text = P.run(["card", "OP05-119"])
        self.assertEqual(code, P.SourceBlocked.exit_code)
        self.assertNotIn("sandbox", text)


class TestCacheThatCannotBeWritten(PriceCase):
    def test_the_prices_are_still_shown(self):
        net = P.Net(offline=False)                         # the temp folder is off in these tests
        url = "https://tcgcsv.com/tcgplayer/68/groups"
        net._fetch = lambda u, expect: (b'{"results": []}', {})
        net.root = self.tmp / "a-file-not-a-folder"
        net.root.write_text("x", encoding="utf-8")        # mkdir and every write under it fail
        body, meta = net.get(url)
        self.assertEqual(body, b'{"results": []}')
        self.assertFalse(meta["from_cache"])
        self.assertEqual(len(net.notes), 1)
        self.assertIn("cannot be written", net.notes[0])
        self.assertIn("BOUNTY_CACHE", net.notes[0])
        net.get(url)
        self.assertEqual(len(net.notes), 1)               # said once


class TestCacheFolder(unittest.TestCase):
    """The cache folder: never made on a read; the temp folder when the first place cannot be written."""

    URL = "https://tcgcsv.com/tcgplayer/68/groups"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-cache-"))
        self._env = {k: os.environ.get(k) for k in ("BOUNTY_CACHE", "BOUNTY_DATA_DIR")}
        os.environ.pop("BOUNTY_CACHE", None)
        self._fallback = P.fallback_cache_root
        self._home = P.Path.home
        self._urlopen = urllib.request.urlopen
        urllib.request.urlopen = _no_network
        self.blocker = self.tmp / "a-file-not-a-folder"
        self.blocker.write_text("x", encoding="utf-8")   # mkdir and every write under it fail

    def tearDown(self):
        P.fallback_cache_root = self._fallback
        P.Path.home = self._home
        urllib.request.urlopen = self._urlopen
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def fetching_net(self, **kw):
        net = P.Net(**kw)
        net._fetch = lambda u, expect: (b'{"results": []}', {})
        return net

    def test_a_folder_that_cannot_be_created_falls_back_to_the_temp_folder(self):
        fb = self.tmp / "temp" / "bounty-skill" / "price"
        P.fallback_cache_root = lambda: fb
        net = self.fetching_net(root=self.blocker / "price")
        body, meta = net.get(self.URL)
        self.assertEqual(body, b'{"results": []}')
        self.assertTrue((fb / P.cache_name(self.URL)).is_file())
        self.assertEqual(meta["path"], str(fb / P.cache_name(self.URL)))
        self.assertEqual(net.notes, [], "the temp folder is a quiet fallback")
        again, meta2 = net.get(self.URL)
        self.assertTrue(meta2["from_cache"])

    def test_a_later_run_reads_the_temp_folder(self):
        fb = self.tmp / "temp" / "bounty-skill" / "price"
        P.fallback_cache_root = lambda: fb
        P.Path.home = staticmethod(lambda: self.blocker)    # the home cache cannot be made
        self.fetching_net().get(self.URL)
        self.assertTrue((fb / P.cache_name(self.URL)).is_file())
        later = P.Net(offline=True)
        body, meta = later.get(self.URL)
        self.assertEqual(body, b'{"results": []}')
        self.assertTrue(meta["from_cache"])

    def test_no_folder_at_all_is_one_note(self):
        P.fallback_cache_root = lambda: self.blocker / "temp"
        net = self.fetching_net(root=self.blocker / "price")
        body, meta = net.get(self.URL)
        self.assertEqual(body, b'{"results": []}')
        self.assertFalse(meta["from_cache"])
        net.get(self.URL)
        self.assertEqual(len(net.notes), 1)
        self.assertIn("cannot be written", net.notes[0])
        self.assertIn("nor the one under the temp folder", net.notes[0])
        self.assertIn("BOUNTY_CACHE", net.notes[0])

    def test_a_read_never_creates_a_folder(self):
        P.fallback_cache_root = lambda: self.tmp / "temp"
        root = self.tmp / "nothing" / "price"
        with self.assertRaises(P.CacheMiss):
            P.Net(root=root, offline=True).get(self.URL)
        os.environ["BOUNTY_CACHE"] = str(self.tmp / "named")
        os.environ["BOUNTY_DATA_DIR"] = str(FIXTURES / "index")
        code, text = P.run(["card", "OP05-119", "--offline"])
        self.assertEqual(code, 4)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["a-file-not-a-folder"])

    def test_bounty_cache_keeps_priority(self):
        os.environ["BOUNTY_CACHE"] = str(self.tmp / "mine")
        P.Path.home = staticmethod(lambda: self.tmp / "home")
        self.assertEqual(P.cache_root(), self.tmp / "mine" / "price")
        os.environ.pop("BOUNTY_CACHE")
        self.assertEqual(P.cache_root(), self.tmp / "home" / ".cache" / "bounty-skill" / "price")


class TestNamedFolderAndSharedTemp(unittest.TestCase):
    """A folder named by BOUNTY_CACHE is read alone; the shared temp folder is never the current
    folder and, on a system with user ids, never a folder another user owns."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-named-"))
        self._env = {k: os.environ.get(k) for k in ("BOUNTY_CACHE",)}
        self._fallback = P.fallback_cache_root
        self._urlopen = urllib.request.urlopen
        urllib.request.urlopen = _no_network

    def tearDown(self):
        P.fallback_cache_root = self._fallback
        urllib.request.urlopen = self._urlopen
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def test_a_named_folder_is_read_alone(self):
        fb = self.tmp / "temp" / "bounty-skill" / "price"
        fb.mkdir(parents=True)
        name = P.cache_name(P.URL_TCG_GROUPS)
        shutil.copy(str(FIXTURES / name), str(fb / name))
        shutil.copy(str(FIXTURES / (name + ".meta.json")), str(fb / (name + ".meta.json")))
        P.fallback_cache_root = lambda: fb
        empty = self.tmp / "named"
        empty.mkdir()
        os.environ["BOUNTY_CACHE"] = str(empty)
        with self.assertRaises(P.CacheMiss):
            P.Net(offline=True).get(P.URL_TCG_GROUPS)
        os.environ.pop("BOUNTY_CACHE")
        P.Path.home, home = staticmethod(lambda: self.tmp / "home"), P.Path.home
        try:
            body, meta = P.Net(offline=True).get(P.URL_TCG_GROUPS)  # nobody named a folder: temp is read
        finally:
            P.Path.home = home
        self.assertTrue(meta["from_cache"])

    def test_the_current_folder_is_never_the_temp_fallback(self):
        cwd = os.getcwd()
        os.chdir(str(self.tmp))
        try:
            with unittest.mock.patch.object(P.tempfile, "gettempdir", return_value=str(self.tmp)):
                self.assertIsNone(REAL_FALLBACK_CACHE_ROOT())
            with unittest.mock.patch.object(P.tempfile, "gettempdir", return_value=str(self.tmp / "t")):
                self.assertEqual(REAL_FALLBACK_CACHE_ROOT(), self.tmp / "t" / "bounty-skill" / "price")
            with unittest.mock.patch.object(P.tempfile, "gettempdir", side_effect=OSError("no temp")):
                self.assertIsNone(REAL_FALLBACK_CACHE_ROOT())
        finally:
            os.chdir(cwd)

    def test_a_temp_folder_another_user_owns_is_not_used(self):
        folder = self.tmp / "bounty-skill"
        folder.mkdir()
        mine = os.stat(str(folder)).st_uid
        with unittest.mock.patch.object(P.os, "getuid", create=True, return_value=mine + 1):
            self.assertFalse(P.owned_by_me(folder))
            with unittest.mock.patch.object(P.tempfile, "gettempdir", return_value=str(self.tmp)):
                self.assertIsNone(REAL_FALLBACK_CACHE_ROOT())
        with unittest.mock.patch.object(P.os, "getuid", create=True, return_value=mine):
            self.assertTrue(P.owned_by_me(folder))
            self.assertTrue(P.owned_by_me(self.tmp / "not-made-yet"))


class TestNoHomeFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-home-")).resolve()  # the tools resolve their path (macOS /private/var, Windows short names)
        self._home = P.Path.home
        self._fallback = P.fallback_cache_root
        self._file = P.__file__
        self._env = {k: os.environ.get(k) for k in ("BOUNTY_CACHE", "BOUNTY_DATA_DIR")}

    def tearDown(self):
        P.Path.home = self._home
        P.fallback_cache_root = self._fallback
        P.__file__ = self._file
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(str(self.tmp), ignore_errors=True)

    def no_home(self, error):
        def home():
            raise error

        P.Path.home = staticmethod(home)

    def test_home_dir_is_none_for_each_failure(self):
        for err in (RuntimeError("Could not determine home directory."), KeyError("HOME"), OSError("no passwd entry")):
            self.no_home(err)
            self.assertIsNone(P.home_dir(), err)

    def test_cache_goes_to_the_temp_folder(self):
        os.environ.pop("BOUNTY_CACHE", None)
        self.no_home(KeyError("HOME"))
        P.fallback_cache_root = lambda: self.tmp / "bounty-skill" / "price"
        self.assertEqual(P.cache_root(), self.tmp / "bounty-skill" / "price")
        self.assertEqual(P.Net().root, self.tmp / "bounty-skill" / "price")
        P.fallback_cache_root = lambda: None
        self.assertIsNone(P.cache_root(), "no folder at all: no cache, never the root of the drive")

    def test_no_folder_at_all_runs_with_no_cache_and_one_note(self):
        os.environ.pop("BOUNTY_CACHE", None)
        self.no_home(KeyError("HOME"))
        P.fallback_cache_root = lambda: None
        net = P.Net()
        self.assertIsNone(net.root)
        self.assertIsNone(net.read_root())
        net._fetch = lambda u, expect: (b'{"results": []}', {})
        body, meta = net.get(P.URL_TCG_GROUPS)
        self.assertEqual(body, b'{"results": []}')
        self.assertFalse(meta["from_cache"])
        net.get(P.URL_TCG_GROUPS)
        self.assertEqual(len(net.notes), 1, net.notes)
        self.assertIn("No cache folder is known", net.notes[0])
        offline = P.Net(offline=True)
        with self.assertRaises(P.CacheMiss) as cm:
            offline.get(P.URL_TCG_GROUPS)
        self.assertIn("no cache folder is known", str(cm.exception))

    def test_the_home_folder_is_not_asked_when_the_skill_copy_is_there(self):
        os.environ.pop("BOUNTY_DATA_DIR", None)
        self.no_home(AssertionError("the home folder was asked for"))
        places = P.index_candidates()
        self.assertEqual(places, [Path(self._file).resolve().parents[1] / "data" / "cards-index.json"])

    def test_without_the_skill_copy_and_without_home_that_place_is_skipped(self):
        os.environ.pop("BOUNTY_DATA_DIR", None)
        P.__file__ = str(self.tmp / "bounty" / "scripts" / "prices.py")
        self.no_home(KeyError("HOME"))
        self.assertEqual(P.index_candidates(), [self.tmp / "bounty" / "data" / "cards-index.json"])
        P.Path.home = staticmethod(lambda: self.tmp / "home")
        self.assertEqual(P.index_candidates()[-1], self.tmp / "home" / ".cache" / "bounty-skill" / "cards-index.json")
        index, msg = P.load_index()
        self.assertIsNone(index)
        self.assertIn("BOUNTY_DATA_DIR", msg)

    def test_the_ladder_runs_with_no_home_folder(self):
        cache = self.tmp / "price"
        cache.mkdir()
        for f in FIXTURES.iterdir():
            if f.is_file() and f.name != "ABOUT.txt":
                shutil.copy(str(f), str(cache / f.name))
        os.environ["BOUNTY_CACHE"] = str(self.tmp)
        os.environ["BOUNTY_DATA_DIR"] = str(FIXTURES / "index")
        for err in (RuntimeError("Could not determine home directory."), KeyError("HOME")):
            self.no_home(err)
            code, text = P.run(["card", "OP05-119", "--offline"])
            self.assertEqual(code, 0, text)


class TestTimeoutSetting(unittest.TestCase):
    def setUp(self):
        self._env = os.environ.get("BOUNTY_TIMEOUT")

    def tearDown(self):
        if self._env is None:
            os.environ.pop("BOUNTY_TIMEOUT", None)
        else:
            os.environ["BOUNTY_TIMEOUT"] = self._env

    def test_default_is_ten_seconds(self):
        os.environ.pop("BOUNTY_TIMEOUT", None)
        self.assertEqual(P.TIMEOUT, 10)
        self.assertEqual(P.timeout_seconds(), 10)

    def test_a_number_of_seconds_changes_it(self):
        for raw, want in (("4", 4), (" 25 ", 25), ("2.5", 2.5), ("60.0", 60)):
            os.environ["BOUNTY_TIMEOUT"] = raw
            self.assertEqual(P.timeout_seconds(), want, raw)

    def test_anything_else_is_ignored(self):
        for raw in ("", "abc", "0", "-5", "nan", "inf", "10s", "1,5"):
            os.environ["BOUNTY_TIMEOUT"] = raw
            self.assertEqual(P.timeout_seconds(), 10, raw)

    def test_the_request_gets_it(self):
        tmp = Path(tempfile.mkdtemp(prefix="bounty-prices-timeout-"))
        seen = []
        real, sleep, gap = urllib.request.urlopen, P.time.sleep, P.MIN_GAP

        def opener(req, timeout=None):
            seen.append(timeout)
            return FakeResponse(b'{"results": []}')

        urllib.request.urlopen, P.time.sleep, P.MIN_GAP = opener, (lambda s: None), 0.0
        try:
            os.environ["BOUNTY_TIMEOUT"] = "3"
            P.Net(root=tmp).get(P.URL_TCG_GROUPS)
        finally:
            urllib.request.urlopen, P.time.sleep, P.MIN_GAP = real, sleep, gap
            shutil.rmtree(str(tmp), ignore_errors=True)
        self.assertEqual(seen, [3])


class TestSealedCurrencyColumn(PriceCase):
    """By default the Cardmarket sealed table is in EUR only; a converted column comes on request."""

    def cardmarket_part(self, text):
        return text[text.index("CARDMARKET"):]

    def test_default_table_is_eur_only(self):
        code, text = self.run_tool("sealed", "OP05")
        self.assertEqual(code, 0, text)
        cm = self.cardmarket_part(text)
        self.assertIn("trend EUR", cm)
        self.assertIn("161.02", cm)
        self.assertNotIn("172.36", text)        # 161.02 EUR at 1.0704: the number an agent once copied
        self.assertNotIn("USD", cm)
        self.assertNotIn("trend in", cm)
        self.assertNotIn("FX:", text)
        for flag in (["--currency", "EUR"], ["--currency", "eur"]):
            code, again = self.run_tool("sealed", "OP05", *flag)
            self.assertEqual(again, text)

    def test_currency_usd_adds_the_named_column(self):
        code, text = self.run_tool("sealed", "OP05", "--currency", "USD")
        self.assertEqual(code, 0, text)
        cm = self.cardmarket_part(text)
        self.assertIn("trend in USD at the ECB rate below", cm)
        self.assertNotIn("~trend", text)
        self.assertIn("172.36", cm)
        self.assertIn("FX: 1 EUR = 1.0704 USD (ECB euro reference rate, 2026-12-18)", text)
        self.assertIn("a conversion, not a USD market price", text)

    def test_currency_jpy_uses_the_ecb_yen_rate(self):
        code, text = self.run_tool("sealed", "OP05", "--currency", "jpy")
        self.assertEqual(code, 0, text)
        self.assertIn("trend in JPY at the ECB rate below", text)
        self.assertIn("27,835.53", text)           # 161.02 x 172.87
        self.assertIn("FX: 1 EUR = 172.87 JPY (ECB euro reference rate, 2026-12-18)", text)
        d = self.run_json("sealed", "OP05", "--currency", "JPY")
        box = {r["name"]: r for r in d["cardmarket"]["rows"]}["Awakening of the New Era Booster Box (Non-English)"]
        self.assertEqual(box["trend_eur"], "161.02")
        self.assertEqual(box["trend_jpy_converted"], "27835.53")
        self.assertEqual(box["trend_usd_converted"], "172.36")
        self.assertEqual(d["cardmarket"]["converted"], {"currency": "JPY", "per_eur": "172.87", "source": "ECB euro reference rate", "date": "2026-12-18"})

    def test_json_keys_that_existed_are_kept(self):
        d = self.run_json("sealed", "OP05")
        box = {r["name"]: r for r in d["cardmarket"]["rows"]}["Awakening of the New Era Booster Box (Non-English)"]
        self.assertEqual(box["trend_usd_converted"], "172.36")
        self.assertNotIn("converted", d["cardmarket"])
        self.assertEqual(d["fx"]["eur_usd"], "1.0704")

    def test_a_user_supplied_rate_is_named_so(self):
        code, text = self.run_tool("sealed", "OP05", "--currency", "USD", "--fx", "1.10")
        self.assertEqual(code, 0, text)
        self.assertIn("trend in USD at the user-supplied rate below", text)
        self.assertIn("177.12", text)              # 161.02 x 1.10
        self.assertNotIn("ECB rate below", text)

    def test_refused_currencies(self):
        for argv, words in (
            (["--currency", "XYZ"], "holds no rate for XYZ"),
            (["--currency", "US"], "three-letter currency code"),
            (["--currency", "JPY", "--fx", "1.1"], "--fx gives a USD per EUR rate only"),
        ):
            code, text = self.run_tool("sealed", "OP05", *argv)
            self.assertEqual(code, 2, argv)
            self.assertTrue(text.startswith("STOP: "), text)
            self.assertEqual(text.count("\n"), 0)
            self.assertIn(words, text)

    def test_no_rate_in_the_cache_keeps_eur_only(self):
        for f in (self.tmp / "price").glob("www.ecb.europa.eu*"):
            f.unlink()
        code, text = self.run_tool("sealed", "OP05", "--currency", "USD")
        self.assertEqual(code, 0, text)
        self.assertNotIn("trend in USD", text)
        self.assertIn("No FX rate: the Cardmarket table is in EUR only.", text)


class TestExitCodes(NetworkCase):
    """0 done, 2 refused input or no usable data, 3 the site refused, 4 offline cache miss, 5 blocked network."""

    def test_site_errors_that_are_not_a_refusal_are_code_2(self):
        cases = (
            lambda n: (_ for _ in ()).throw(self.http_error(404)),
            lambda n: (_ for _ in ()).throw(self.http_error(503)),
            lambda n: FakeResponse(b"<!DOCTYPE html><html><body>Maintenance</body></html>"),
            lambda n: FakeResponse(b"not json at all"),
        )
        for behaviour in cases:
            self.calls = []
            self.fake(behaviour)
            with self.assertRaises(P.ToolError) as cm:
                P.Net(root=self.tmp).get(P.URL_TCG_GROUPS)
            self.assertEqual(cm.exception.exit_code, 2, str(cm.exception))
            self.assertNotIsInstance(cm.exception, P.SourceBlocked)

    def test_blocks_by_the_site_are_code_3(self):
        self.assertEqual(P.SourceBlocked.exit_code, 3)
        self.assertEqual(P.CacheMiss.exit_code, 4)
        self.assertEqual(P.NoNetwork.exit_code, 5)
        self.assertEqual(P.ToolError.exit_code, 2)

    def test_a_server_error_ends_the_run_with_code_2(self):
        self.fake(lambda n: (_ for _ in ()).throw(self.http_error(500)))
        env = os.environ.get("BOUNTY_CACHE")
        os.environ["BOUNTY_CACHE"] = str(self.tmp)
        try:
            code, text = P.run(["card", "OP05-119"])
        finally:
            if env is None:
                os.environ.pop("BOUNTY_CACHE", None)
            else:
                os.environ["BOUNTY_CACHE"] = env
        self.assertEqual(code, 2, text)
        self.assertTrue(text.startswith("STOP: "))

    def test_a_bad_argument_is_one_stop_line_with_code_2(self):
        for argv in (["card"], ["card", "OP05-119", "--currency", "GBP"], ["sealed"], ["nothing"]):
            code, text = P.run(argv)
            self.assertEqual(code, 2, argv)
            self.assertTrue(text.startswith("STOP: "), text)
            self.assertEqual(text.count("\n"), 0, text)
            self.assertIn("--help", text)
        code, text = P.run(["card", "--json"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(text)["kind"], "ToolError")

    def test_an_unexpected_error_is_one_line_not_a_traceback(self):
        real = P.run

        def broken(argv=None, net=None):
            raise ValueError("bad data\nsecond line")

        P.run = broken
        out, err = io.StringIO(), io.StringIO()
        old = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = out, err
        try:
            code = P.main(["card", "OP05-119"])
        finally:
            sys.stdout, sys.stderr = old
            P.run = real
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue().count("\n"), 1)
        self.assertIn("STOP: prices.py met an unexpected error (ValueError: bad data)", err.getvalue())

    def test_no_command_is_one_stop_line_with_code_2(self):
        code, text = P.run([])
        self.assertEqual(code, 2)
        self.assertTrue(text.startswith("STOP: No command given."), text)
        self.assertEqual(text.count("\n"), 0)
        out, err = io.StringIO(), io.StringIO()
        old = sys.stdout, sys.stderr
        sys.stdout, sys.stderr = out, err
        try:
            self.assertEqual(P.main([]), 2)
        finally:
            sys.stdout, sys.stderr = old
        self.assertEqual(out.getvalue(), "")
        self.assertIn("STOP: No command given.", err.getvalue())

    def test_blocked_kind_reads_the_error_type_whatever_its_words(self):
        self.assertEqual(P.blocked_kind(urllib.error.URLError(socket.gaierror(-9999, "x"))), "dns")
        self.assertEqual(P.blocked_kind(urllib.error.URLError(TimeoutError())), "timeout")
        self.assertEqual(P.blocked_kind(urllib.error.URLError(socket.timeout())), "timeout")
        self.assertEqual(P.blocked_kind(urllib.error.URLError(ConnectionRefusedError())), "refused")
        self.assertIsNone(P.blocked_kind(urllib.error.URLError(ssl.SSLError(1, "certificate verify failed"))))


class TestDatesAndLadderHelpers(PriceCase):
    def test_each_tcgplayer_row_carries_the_date_of_its_file(self):
        g, fx = self.gather("OP05-119")
        self.assertTrue(g["tcg_rows"])
        for r in g["tcg_rows"]:
            self.assertEqual(r["file_date"].strftime("%Y-%m-%d"), "2026-12-20")
        d = self.run_json("card", "OP05-119")
        self.assertEqual({r["file_date"] for r in d["tcgplayer"]["rows"]}, {"2026-12-20"})

    def test_the_ladder_helper_is_the_ladder_of_the_card_command(self):
        g, fx = self.gather("OP05-119")
        spans = P.ladder(g["tcg_rows"], g["cm_rows"])
        d = self.run_json("card", "OP05-119")
        self.assertEqual(list(spans), list(d["ladder"]))
        for name, span in spans.items():
            self.assertEqual(P.jnum(span["low"]), d["ladder"][name]["low"])
            self.assertEqual(span["low_label"], d["ladder"][name]["low_label"])
        english = P.ladder_groups(g["tcg_rows"], g["cm_rows"], langs=("EN", "unknown"))
        self.assertEqual(list(english), ["TCGplayer", "Cardmarket EN", "Cardmarket language unknown"])

    def test_sealed_json_gives_the_date_of_each_file(self):
        d = self.run_json("sealed", "OP05")
        self.assertEqual(d["cardmarket"]["price_guide_date"], "2026-12-21")
        self.assertTrue(d["tcgplayer"]["file_dates"])
        for row in d["tcgplayer"]["rows"]:
            self.assertEqual(row["file_date"], d["tcgplayer"]["file_dates"][row["group"]])


class TestSpreadOffline(PriceCase):
    def test_spread_without_a_rate_in_the_cache_is_code_4(self):
        for f in (self.tmp / "price").glob("www.ecb.europa.eu*"):
            f.unlink()
        code, text = self.run_tool("spread", "OP09-004")
        self.assertEqual(code, 4, text)
        self.assertIn("Pass --fx", text)


class TestOlderCardTypedWithASpace(PriceCase):
    def setUp(self):
        super().setUp()
        os.environ["BOUNTY_DATA_DIR"] = str(ROOT / "tests" / "fixtures" / "id")

    def test_the_next_command_uses_the_code_of_the_card_list(self):
        for typed in ("c a2", "C A2", "ca2"):
            code, text = self.run_tool("card", typed)
            self.assertEqual(code, 2, typed)
            self.assertIn("Next: links.py card C-A2 --lang jp", text)
            self.assertNotIn("links.py card {} ".format(typed), text)


if __name__ == "__main__":
    unittest.main()
