# -*- coding: utf-8 -*-
"""Offline tests for skills/bounty/scripts/bounty.py, the one command of the bounty skill.

Run from the root of the pack:
    python -m unittest discover -s tests -p "test_bounty.py" -v

The prices come from the fixtures of tests/fixtures/price/ (copied into a temporary cache,
read with --offline or with a Net that never opens a connection). The card list is
tests/fixtures/bounty/cards-index.json (see ABOUT.txt there). No test opens a connection:
urllib.request.urlopen is replaced by a function that fails the test.
"""

import ast
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "bounty" / "scripts"
TOOL = SCRIPTS / "bounty.py"
PRICE_FIXTURES = ROOT / "tests" / "fixtures" / "price"
INDEX_DIR = ROOT / "tests" / "fixtures" / "bounty"
SKILL = ROOT / "skills" / "bounty" / "SKILL.md"
TODAY = dt.date(2026, 12, 21)

sys.dont_write_bytecode = True  # keep the skill folder clean
_spec = importlib.util.spec_from_file_location("bounty_one_command", str(TOOL))
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)
P = B.prices
L = B.links

AMOUNT = r"\d{1,3}(?:,\d{3})*(?:\.\d+)?"
AMOUNT_WITH_CURRENCY = re.compile(r"(?<![\d.,])(" + AMOUNT + r") (USD|EUR|JPY)\b")
RANGE_LOW = re.compile(r"(?<![\d.,])(" + AMOUNT + r") to " + AMOUNT + r" [A-Z]{3}\b")

PAGE = "https://bountypedia.com/en/one-piece/modern/optcg/{}/{}/"
OP05_PAGES = [PAGE.format("op-05", s) for s in ("op05-119", "op05-119-p1", "op05-119-p2")]
PRB01_PAGES = [PAGE.format("prb-01", s) for s in ("op05-119-p3", "op05-119-r1", "op05-119-r2")]
ALL_OP05_119_PAGES = OP05_PAGES + PRB01_PAGES + [
    PAGE.format("op-09", "op05-119-p5"), PAGE.format("op-11", "op05-119-p6"),
    PAGE.format("op-11", "op05-119-p7"), PAGE.format("anniversary-sets", "op05-119-p8")]

WORKED_FLAGS = ("card", "OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--raw",
                "--page", "op05-119-p1")
WORKED_BLOCK = "\n".join([
    "THE BOUNTY" + " " * 58 + "2026-12-21",
    "1. THE CARD   OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, condition unknown   [confirmed]",
    "              10 versions of this code in the card list. Look-alike: the Alternate Art of PRB01 "
    "(198.01 USD, TCGplayer market price, data 2026-12-20).",
    "              Page: https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/",
    "2. THE PRICE  140.54 USD   TCGplayer market price = recent sales average, printing \"Alternate Art\" of "
    "OP05, data 2026-12-20",
    "              155.89 EUR   Cardmarket trend (avg7 168.61 EUR, avg30 159.34 EUR), printing 2 of 3 paired by "
    "rank, data 2026-12-21",
    "              Last sales: not checked yet",
    "3. CHEAPEST   123.94 USD on TCGplayer, an asking price, data 2026-12-20",
    "              12% under the 140.54 USD of part 2",
    "{links}",
    "NEXT          Tell me the condition of your copy: the prices of part 2 are for a clean one.",
    "Card list of 2026-12-21. Estimate from public data, not financial advice. Nothing was bought, bid on, "
    "offered or listed.",
])


def worked_links():
    """The LINKS lines of the worked example: the last-sales links of links.py for the card, in its
    order and with its site names (built from links.py, so a new wording there is not a failure here)."""
    os.environ.setdefault("BOUNTY_DATA_DIR", str(INDEX_DIR))
    found = L.card_links("OP05-119", version="alternate art", lang="en")["links"]
    lines = ["{}: {}".format(l["site"], l["url"]) for l in found if l["group"] == "sold"]
    return [("LINKS".ljust(B.COL) if i == 0 else " " * B.COL) + line for i, line in enumerate(lines)]


def worked_block():
    return WORKED_BLOCK.replace("{links}", "\n".join(worked_links()))


# The literal LINKS lines of the worked example of SKILL.md (2026-12-21): checked against links.py once,
# in TestWorkedExample, so that a change of links.py shows as one clear failure.
SKILL_LINKS = [
    "LINKS         eBay, sold listings: https://www.ebay.com/sch/i.html?_nkw=OP05-119+alternate+art&LH_Sold=1"
    "&LH_Complete=1&_sop=13",
    "              PriceCharting: https://www.pricecharting.com/search-products?q=OP05-119+one+piece&type=prices",
    "              TCGplayer, search: https://www.tcgplayer.com/search/one-piece-card-game/product?productLineName="
    "one-piece-card-game&q=OP05-119&view=grid",
]


def _no_network(*args, **kwargs):
    raise AssertionError("a test tried to open the network")


class StubUpdates(object):
    """Stands for updates.py: notice(state_dir) returns a string or None."""

    def __init__(self, text=None, fail=False):
        self.text = text
        self.fail = fail
        self.calls = []

    def notice(self, state_dir):
        self.calls.append(state_dir)
        if self.fail:
            raise RuntimeError("broken updates module")
        return self.text


class Base(unittest.TestCase):
    ENV = ("BOUNTY_CACHE", "BOUNTY_DATA_DIR", "BOUNTY_TODAY", "BOUNTY_UPDATE_CHECK")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-one-command-test-"))
        cache = self.tmp / "price"
        cache.mkdir()
        for f in PRICE_FIXTURES.iterdir():
            if f.is_file() and f.name != "ABOUT.txt":
                shutil.copy(str(f), str(cache / f.name))
        self._env = {k: os.environ.get(k) for k in self.ENV}
        os.environ["BOUNTY_CACHE"] = str(self.tmp)
        os.environ["BOUNTY_DATA_DIR"] = str(INDEX_DIR)
        os.environ["BOUNTY_TODAY"] = TODAY.isoformat()
        os.environ["BOUNTY_UPDATE_CHECK"] = "0"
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

    def run_tool(self, *argv, **kw):
        argv = list(argv)
        if kw.pop("offline", True):
            argv.append("--offline")
        kw.setdefault("updates", StubUpdates())
        return B.run(argv, today=TODAY, **kw)

    def block(self, *argv, **kw):
        code, out, err = self.run_tool(*argv, **kw)
        self.assertEqual(code, 0, err)
        self.assertEqual(err, "")
        self.assertNotIn("Traceback", out)
        return out

    def refused(self, *argv):
        """A usage error: exit code 2, one plain line on stderr, nothing on stdout."""
        code, out, err = self.run_tool(*argv)
        self.assertEqual(code, 2, (argv, out, err))
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertNotIn("Traceback", err)
        return err

    @staticmethod
    def part(text, label):
        """The lines of one part of the block, without the label and the indent."""
        labels = ("1. THE CARD", "2. THE PRICE", "3. CHEAPEST", "LINKS", "NEXT", "UPDATE")
        out, inside = [], False
        for line in text.splitlines():
            head = line[:B.COL].strip()
            if head:
                inside = head == label
                if inside:
                    out.append(line[B.COL:])
                continue
            if inside and line.startswith(" " * B.COL):
                out.append(line[B.COL:])
            elif inside:
                inside = False
        return out

    @staticmethod
    def amounts(text):
        found = [m.group(1) for m in AMOUNT_WITH_CURRENCY.finditer(text)]
        found += [m.group(1) for m in RANGE_LOW.finditer(text)]
        return found


# --------------------------------------------------------------------------
# a bare code
# --------------------------------------------------------------------------
class TestBareCode(Base):
    def test_a_bare_code_is_not_settled(self):
        text = self.block("OP05-119")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "OP05-119 Monkey.D.Luffy   [not settled]")
        self.assertFalse(any(line.startswith("You said") for line in part1))
        self.assertEqual(self.part(text, "3. CHEAPEST"), ["not settled: no cheapest yet"])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_BOTH])

    def test_the_card_command_and_the_bare_form_print_the_same_block(self):
        self.assertEqual(self.block("OP05-119"), self.block("card", "op05-119"))

    def test_every_line_of_the_ladder_in_its_order(self):
        text = self.block("OP05-119")
        part2 = self.part(text, "2. THE PRICE")
        code, raw = P.run(["card", "OP05-119", "--offline", "--json"])
        self.assertEqual(code, 0, raw)
        ladder = json.loads(raw)["ladder"]
        self.assertEqual([line.split(":")[0] for line in part2[:-1]], list(ladder))
        self.assertEqual(list(ladder)[-1], "Cardmarket language unknown")
        for line, (market, span) in zip(part2, ladder.items()):
            cur = span["currency"]
            low = "{} {} ({})".format(P.money(P.dec(span["low"])), cur, span["low_label"])
            high = "{} {} ({})".format(P.money(P.dec(span["high"])), cur, span["high_label"])
            self.assertEqual(line.split(", data")[0].rsplit(" (", 1)[0],
                             "{}: {} to {}, {} printings: no single price".format(market, low, high, span["printings"]))
        self.assertTrue(part2[0].endswith("(market prices, data 2026-12-20)"))
        self.assertTrue(part2[1].endswith("(trend prices, data 2026-12-21)"))
        self.assertEqual(part2[-1], "Last sales: not checked yet")

    def test_every_page_grouped_by_set_in_the_order_of_the_card_list(self):
        text = self.block("OP05-119")
        part1 = self.part(text, "1. THE CARD")
        self.assertIn("10 versions of this code in the card list.", part1)
        labels = [line for line in part1 if line.startswith("Pages to compare")]
        self.assertEqual(labels, ["Pages to compare (OP-05):", "Pages to compare (PRB-01):",
                                  "Pages to compare (OP-09):", "Pages to compare (OP-11):",
                                  "Pages to compare (Anniversary Sets):"])
        self.assertEqual([line for line in part1 if line.startswith("http")], ALL_OP05_119_PAGES)
        self.assertNotIn("Page: ", text)

    def test_links_of_the_last_sales_for_every_language(self):
        links = self.part(self.block("OP05-119"), "LINKS")
        sites = [line.split(": http")[0] for line in links]
        self.assertIn("eBay, sold listings", sites)
        self.assertIn("SNKRDUNK (Japan), English site", sites)
        self.assertIn("TCGplayer, search", sites)
        self.assertNotIn("eBay, for sale now, lowest price first", sites)

    def test_layout_of_the_block(self):
        text = self.block("OP05-119", "--country", "FR")
        lines = text.splitlines()
        self.assertEqual(len(lines[0]), 78)
        self.assertTrue(lines[0].startswith("THE BOUNTY ") and lines[0].endswith("2026-12-21"))
        self.assertTrue(lines[-1].startswith("Card list of 2026-12-21. Estimate from public data"))
        labels = ("1. THE CARD", "2. THE PRICE", "3. CHEAPEST", "LINKS", "NEXT")
        seen = []
        for line in lines[1:-1]:
            head = line[:B.COL].rstrip()
            if head:
                seen.append(head)
                self.assertIn(head, labels)
            self.assertNotEqual(line[B.COL], " ", line)
        self.assertEqual(seen, list(labels))


# --------------------------------------------------------------------------
# the candidates
# --------------------------------------------------------------------------
class TestCandidates(Base):
    def test_art_without_set_shows_the_candidates_and_only_them(self):
        text = self.block("OP05-119", "--art", "alternate art", "--lang", "en")
        part2 = self.part(text, "2. THE PRICE")
        self.assertEqual(len(part2), 5)
        self.assertTrue(part2[0].startswith('140.54 USD   TCGplayer market price = recent sales average, '
                                            'candidate "Alternate Art" of OP05'))
        self.assertIn('candidate "Alternate Art" of OP05, printing 2 of 3 paired by rank', part2[1])
        self.assertTrue(part2[2].startswith('198.01 USD   TCGplayer market price = recent sales average, '
                                            'candidate "Alternate Art" of PRB01'))
        self.assertIn('candidate "Alternate Art" of PRB01, printing 2 of 3 paired by rank', part2[3])
        self.assertNotIn("Manga", "\n".join(part2))
        self.assertNotIn("8,500.00", text)
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "OP05-119 Monkey.D.Luffy   [not settled]")
        self.assertEqual(part1[1], "You said: alternate art, English.")
        self.assertEqual([line for line in part1 if line.startswith("http")], OP05_PAGES + PRB01_PAGES)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_VERSION])

    def test_art_without_set_or_language(self):
        text = self.block("OP05-119", "--art", "aa")
        part2 = self.part(text, "2. THE PRICE")
        self.assertEqual(len(part2), 6)
        self.assertNotIn("Manga", "\n".join(part2))
        self.assertIn('English candidate "Alternate Art" of OP05', part2[0])
        self.assertEqual(part2[4], "Japanese: " + B.JP_NO_SET)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_BOTH])

    def test_sp_never_matches_sp_gold(self):
        text = self.block("OP05-119", "--art", "SP", "--lang", "en")
        self.assertIn('printing "SP" of OP11', text)
        self.assertNotIn("SP Gold", self.part(text, "2. THE PRICE")[0])
        self.assertIn("[ASSUMED: ", text)

    def test_words_that_match_no_printing(self):
        text = self.block("OP05-119", "--art", "golden pirate", "--set", "OP-05", "--lang", "en")
        part1 = self.part(text, "1. THE CARD")
        self.assertIn('No TCGplayer printing carries the words "golden pirate".', part1)
        self.assertEqual(part1[0], "OP05-119 Monkey.D.Luffy   [not settled]")
        part2 = self.part(text, "2. THE PRICE")
        names = re.findall(r'candidate "([^"]+)" of (\w+), data', "\n".join(part2))
        self.assertEqual(names, [("base", "OP05"), ("Alternate Art", "OP05"), ("Manga", "OP05")])
        self.assertEqual([line for line in part1 if line.startswith("http")], OP05_PAGES)

    def test_art_words_that_match_nothing_leave_the_card_open(self):
        # the set leaves one row, but the words contradict it: the user named no printing
        text = self.block("OP09-004", "--set", "PRB-02", "--art", "manga", "--lang", "en")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "OP09-004 Shanks   [not settled]")
        self.assertIn('No TCGplayer printing carries the words "manga".', part1)
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].startswith('0.94 USD   TCGplayer market price = recent sales average, candidate '
                                            '"Reprint" of PRB02'), part2[0])
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.NO_CHEAPEST])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_VERSION])
        banana = self.block("OP05-119", "--set", "OP-09", "--art", "banana", "--lang", "en")
        self.assertIn("OP05-119 Monkey.D.Luffy   [not settled]", banana)
        self.assertNotIn("425.00 USD on TCGplayer", banana)

    def test_a_set_alone_names_its_one_printing(self):
        text = self.block("OP09-004", "--set", "PRB-02", "--lang", "en")
        self.assertEqual(self.part(text, "1. THE CARD")[0],
                         "OP09-004 Shanks, Reprint, PRB-02, English, raw (assumed), condition unknown   "
                         "[ASSUMED: " + B.WHY["user"] + "]")

    def test_art_words_with_a_hyphen(self):
        self.assertIn('printing "Alternate Art" of OP05',
                      self.block("OP05-119", "--art", "Alt-Art", "--set", "OP-05", "--lang", "en"))

    def test_a_set_that_matches_no_printing(self):
        text = self.block("OP05-119", "--set", "OP-13", "--lang", "en")
        self.assertIn('No TCGplayer printing carries the set "OP-13".', self.part(text, "1. THE CARD"))
        self.assertTrue(self.part(text, "2. THE PRICE")[0].startswith("TCGplayer: 19.66 USD"))

    def test_one_printing_named_with_art_and_set(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "op05", "--lang", "en")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw (assumed), "
                                   "condition unknown   [ASSUMED: " + B.WHY["user"] + "]")
        self.assertEqual(part1[1], "10 versions of this code in the card list. Look-alike: the Alternate Art "
                                   "of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20).")
        self.assertEqual(part1[2:], ["Pages to compare (OP-05):"] + OP05_PAGES)
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].startswith("140.54 USD   TCGplayer market price"))
        self.assertTrue(part2[1].startswith("155.89 EUR   Cardmarket trend (avg7 168.61 EUR, avg30 159.34 EUR)"))
        self.assertNotIn("for reference", text)
        self.assertEqual(self.part(text, "3. CHEAPEST"), ["123.94 USD on TCGplayer, an asking price, data 2026-12-20",
                                                         "12% under the 140.54 USD of part 2"])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_CONDITION])

    def test_the_condition_given_leads_to_the_deal(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--raw",
                          "--condition", "near mint")
        self.assertIn("English, raw, near mint   [ASSUMED", text)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_DEAL])

    def test_who_named_the_printing(self):
        base = ("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en")
        for said, why in (("listing", B.WHY["listing"]), ("slab", B.WHY["slab"]), ("photo", B.WHY["photo"])):
            self.assertIn("[ASSUMED: {}]".format(why), self.block(*(base + ("--said-by", said))))

    def test_language_missing_with_the_version_named(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05")
        self.assertIn("[not settled]", text)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_LANG])
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.NO_CHEAPEST])


# --------------------------------------------------------------------------
# the page and the region
# --------------------------------------------------------------------------
class TestPageAndRegion(Base):
    def test_page_confirms_and_shows_one_page(self):
        text = self.block(*WORKED_FLAGS)
        part1 = self.part(text, "1. THE CARD")
        self.assertTrue(part1[0].endswith("   [confirmed]"))
        self.assertEqual([line for line in part1 if "bountypedia.com" in line],
                         ["Page: https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/"])
        self.assertNotIn("Pages to compare", text)

    def test_the_set_of_the_page_stands_for_the_set(self):
        flags = [x for x in WORKED_FLAGS if x not in ("--set", "OP-05")]
        self.assertEqual(self.block(*flags), self.block(*WORKED_FLAGS))

    def test_a_page_given_as_its_address(self):
        flags = list(WORKED_FLAGS)
        flags[-1] = "https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/"
        self.assertEqual(self.block(*flags), self.block(*WORKED_FLAGS))

    def test_a_page_with_a_printing_still_open(self):
        text = self.block("OP05-119", "--lang", "en", "--page", "op05-119-p1")
        self.assertIn("[not settled]", text)
        self.assertIn("You said: English, page op05-119-p1.", text)
        self.assertNotIn("Page: ", text)
        # the page is named: NEXT asks for the art, not for the page again
        self.assertEqual(self.part(text, "NEXT"), ["Which art is your copy: base, Alternate Art or Manga?"])

    def test_a_country_that_is_not_a_country_is_refused(self):
        err = self.refused("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "XX")
        self.assertIn("ISO country code", err)
        self.refused("OP05-119", "--country", "ZZ")
        greece = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "el")
        self.assertTrue(self.part(greece, "2. THE PRICE")[0].startswith("155.89 EUR"))

    def test_a_user_in_europe(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "FR")
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].startswith("155.89 EUR   Cardmarket trend"))
        self.assertFalse(part2[0].endswith("for reference"))
        self.assertTrue(part2[1].startswith("140.54 USD   TCGplayer market price"))
        self.assertTrue(part2[1].endswith(", for reference"))
        part3 = self.part(text, "3. CHEAPEST")
        self.assertEqual(part3[0], "not checked yet: open the Cardmarket link")
        self.assertEqual(part3[1], "123.94 USD on TCGplayer, an asking price, data 2026-12-20, before shipping "
                                   "and import costs")
        self.assertEqual(part3[2], "12% under the 140.54 USD of part 2")
        links = self.part(text, "LINKS")
        self.assertIn("Cardmarket, search: https://www.cardmarket.com/en/OnePiece/Products/Search?"
                      "searchString=OP05-119", links)
        self.assertFalse(any(line.startswith("eBay, for sale now") for line in links))

    def test_a_user_in_the_united_kingdom_and_in_the_united_states(self):
        uk = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "uk")
        self.assertTrue(self.part(uk, "2. THE PRICE")[0].startswith("155.89 EUR"))
        us = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "US")
        part2 = self.part(us, "2. THE PRICE")
        self.assertTrue(part2[0].startswith("140.54 USD"))
        self.assertTrue(part2[1].endswith(", for reference"))
        self.assertEqual(self.part(us, "3. CHEAPEST")[0], "123.94 USD on TCGplayer, an asking price, data 2026-12-20")

    def test_a_user_outside_europe_and_the_united_states(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "MY")
        self.assertTrue(self.part(text, "2. THE PRICE")[0].startswith("140.54 USD"))
        self.assertTrue(self.part(text, "3. CHEAPEST")[0].endswith(", before shipping and import costs"))

    def test_buy_adds_the_listings_for_sale(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--buy")
        links = self.part(text, "LINKS")
        self.assertTrue(any(line.startswith("eBay, for sale now, lowest price first: ") for line in links))
        self.assertTrue(any(line.startswith("Cardmarket, search: ") for line in links))
        self.assertFalse(any("mercari" in line for line in links))


# --------------------------------------------------------------------------
# graded, Japanese, another language, before 2022
# --------------------------------------------------------------------------
class TestOtherCards(Base):
    def test_a_graded_card_carries_no_amount_of_the_price_files(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en",
                          "--grade", "PSA 10", "--grader", "psa", "--cert", "12345678")
        self.assertEqual(self.amounts(text), [])
        part1 = self.part(text, "1. THE CARD")
        self.assertTrue(part1[0].startswith("OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, PSA 10   "))
        self.assertIn("Look-alike: the Alternate Art of PRB01.", part1[1])
        self.assertEqual(self.part(text, "2. THE PRICE"), [B.GRADED_NO_DATA, "Last sales: not checked yet"])
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.OPEN_LINKS, B.NO_REFERENCE])
        links = self.part(text, "LINKS")
        self.assertIn("PSA certificate lookup: https://www.psacard.com/cert/12345678", links)
        self.assertTrue(any("PSA+10" in line for line in links))
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_SALES])

    def test_a_graded_card_with_the_raw_price(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en",
                          "--grade", "PSA 10", "--with-raw")
        part2 = self.part(text, "2. THE PRICE")
        self.assertEqual(part2[0], B.GRADED_NO_DATA)
        self.assertTrue(part2[1].startswith("Raw copy, not the price of the slab: 140.54 USD   TCGplayer"))
        self.assertTrue(part2[2].startswith("Raw copy, not the price of the slab: 155.89 EUR   Cardmarket"))
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.OPEN_LINKS, B.NO_REFERENCE])

    def test_a_graded_card_not_settled_has_no_candidate_price(self):
        text = self.block("OP05-119", "--grade", "PSA 10", "--with-raw")
        self.assertEqual(self.amounts(text), [])
        self.assertEqual(self.part(text, "2. THE PRICE")[0], B.GRADED_NO_DATA)

    def test_a_japanese_card_with_its_set_and_art(self):
        text = self.block("OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga")
        self.assertNotIn("USD", text)
        self.assertNotIn("TCGplayer", "\n".join(self.part(text, "2. THE PRICE")))
        part2 = self.part(text, "2. THE PRICE")
        self.assertEqual(len(part2), 5)
        for line, (k, trend) in zip(part2, ((1, "0.13"), (2, "6.72"), (3, "160.50"), (4, "973.40"))):
            self.assertTrue(line.startswith("{} EUR   Cardmarket trend (avg7 ".format(trend)), line)
            self.assertIn("Japanese printing {} of 4 of OP09, not matched to an art by the tool, data 2026-12-21"
                          .format(k), line)
        self.assertIn("manga, OP-09, Japanese, raw (assumed), condition unknown   [ASSUMED: ", text)
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.OPEN_LINKS, B.NO_REFERENCE])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_SALES])
        links = self.part(text, "LINKS")
        self.assertTrue(any(line.startswith("Mercari Japan, for sale now") for line in links))
        self.assertFalse(any(line.startswith("TCGplayer") for line in links))
        pages = [line for line in self.part(text, "1. THE CARD") if line.startswith("http")]
        self.assertEqual(pages, [PAGE.format("op-09", s) for s in ("op09-004", "op09-004-p1", "op09-004-p2",
                                                                    "op09-004-p3")])

    def test_a_japanese_expansion_with_one_row(self):
        text = self.block("OP09-004", "--lang", "jp", "--set", "PRB-02")
        part2 = self.part(text, "2. THE PRICE")
        self.assertEqual(part2[0], "0.15 EUR   Cardmarket trend (avg7 0.19 EUR, avg30 0.15 EUR), Japanese printing "
                                   "1 of 1 of PRB02, data 2026-12-21")

    def test_a_japanese_card_not_settled(self):
        no_set = self.block("OP09-004", "--lang", "jp")
        self.assertEqual(self.part(no_set, "2. THE PRICE")[0], B.JP_NO_SET)
        self.assertEqual(self.amounts(no_set), [])
        no_art = self.block("OP09-004", "--lang", "jp", "--set", "OP-09")
        self.assertEqual(self.part(no_art, "2. THE PRICE")[0], B.JP_NO_ART)
        self.assertEqual(self.part(no_art, "NEXT"), [B.NEXT_VERSION])
        self.assertEqual(self.amounts(no_art), [])

    def test_a_japanese_set_with_no_printing_leaves_the_card_open(self):
        for typed in ("OP-13", "OP5"):
            text = self.block("OP05-119", "--lang", "jp", "--set", typed, "--art", "manga")
            part1 = self.part(text, "1. THE CARD")
            self.assertEqual(part1[0], "OP05-119 Monkey.D.Luffy   [not settled]", typed)
            self.assertIn('No Cardmarket Japanese printing carries the set "{}". The Japanese printings of '
                          'OP05-119 are in: PRB-01, OP-05, a promo expansion, OP-09, OP-11.'.format(
                              B.show_set(B.norm_set(typed))), part1)
            self.assertEqual(self.part(text, "2. THE PRICE")[0],
                             "no data: no Cardmarket row of a Japanese printing of OP05-119 in {}".format(
                                 B.show_set(B.norm_set(typed))))
            self.assertEqual(self.part(text, "3. CHEAPEST"), [B.NO_CHEAPEST])
            self.assertEqual(self.part(text, "NEXT"), [B.NEXT_VERSION])
            self.assertEqual(self.amounts(text), [])
            self.assertEqual([line for line in part1 if line.startswith("http")], ALL_OP05_119_PAGES)

    def test_a_japanese_card_on_its_page(self):
        text = self.block("OP05-119", "--lang", "jp", "--page", "op05-119-p2")
        self.assertIn("[confirmed]", text)
        self.assertIn("Japanese printing 3 of 3 of OP05, not matched to an art by the tool", text)
        self.assertIn("lowest ask 5,900.00 EUR is above trend: few copies listed", text)
        self.assertNotIn("USD", text)

    def test_another_language_carries_no_amount(self):
        text = self.block("OP05-119", "--lang", "chinese", "--set", "OP-05", "--art", "alternate art")
        self.assertEqual(self.amounts(text), [])
        self.assertNotRegex(text, r"\d USD|\d EUR")
        self.assertIn("alternate art, OP-05, Chinese, raw (assumed)", text)
        self.assertEqual(self.part(text, "2. THE PRICE"), [B.OTHER_NO_DATA, "Last sales: not checked yet"])
        links = self.part(text, "LINKS")
        self.assertTrue(links)
        self.assertTrue(all(line.startswith("eBay") for line in links), links)
        not_settled = self.block("OP05-119", "--lang", "korean")
        self.assertEqual(self.amounts(not_settled), [])
        self.assertIn("[not settled]", not_settled)

    def test_a_card_from_before_2022(self):
        text = self.block("C-A2", "--lang", "jp")
        self.assertIn("C-A2 Zoro, Japanese, raw (assumed), condition unknown   [ASSUMED: " + B.WHY_ONE + "]", text)
        self.assertIn("1 version of this code in the card list.", text)
        self.assertIn("Pages to compare (Carddass Hyper Battle > Promotional Cards):", text)
        self.assertEqual(self.part(text, "2. THE PRICE"), [B.VINTAGE_NO_DATA, "Last sales: not checked yet"])
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.OPEN_LINKS, B.NO_REFERENCE])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_SALES])
        self.assertNotIn("PriceCharting", text)  # a catalogue of the modern game only
        self.assertEqual(self.amounts(text), [])

    def test_a_card_from_before_2022_has_no_look_alike_line(self):
        text = self.block("C-A2", "--lang", "en")
        self.assertIn("[ASSUMED: " + B.WHY_ONE + "]", text)
        self.assertNotIn("Look-alike", text)
        self.assertIn("1 version of this code in the card list.\n", text)

    def test_a_card_from_before_2022_with_no_language(self):
        text = self.block("C-A2")
        self.assertIn("C-A2 Zoro   [not settled]", text)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_LANG])


# --------------------------------------------------------------------------
# flags of the price tool
# --------------------------------------------------------------------------
class TestFlaggedRows(Base):
    def test_a_flagged_row_has_no_percent(self):
        text = self.block("OP05-119", "--art", "sp gold", "--lang", "en")
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].endswith("data 2026-12-20; lowest ask is 285% above market: few copies listed"))
        self.assertTrue(part2[1].endswith("avg7 and avg30 differ by 63%: moving or thin market"))
        self.assertEqual(self.part(text, "3. CHEAPEST"),
                         ["49,999.95 USD on TCGplayer, an asking price, data 2026-12-20; lowest ask is 285% above "
                          "market: few copies listed"])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_SALES])

    def test_a_printing_with_no_market_price(self):
        text = self.block("OP05-119", "--art", "manga", "--set", "OP-05", "--lang", "en")
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].startswith('no recent sales   TCGplayer market price, printing "Manga" of OP05'))
        part3 = self.part(text, "3. CHEAPEST")
        self.assertTrue(part3[0].startswith("8,500.00 USD on TCGplayer, an asking price, data 2026-12-20"))
        self.assertEqual(part3[1], B.NO_REFERENCE)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_SALES])

    def test_old_data_is_said(self):
        later = dt.date(2027, 1, 5)
        code, out, err = B.run(["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--offline"],
                               today=later, updates=StubUpdates())
        self.assertEqual(code, 0, err)
        self.assertIn("data 2026-12-20, old data", out)
        self.assertIn("data 2026-12-21, old data", out)


# --------------------------------------------------------------------------
# the last sales
# --------------------------------------------------------------------------
class TestSales(Base):
    BASE = ("OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga", "--grade", "PSA 10")

    def sales(self, *sales, **kw):
        argv = list(self.BASE)
        for s in sales:
            argv += ["--sale", s]
        argv += ["--currency", kw.get("currency", "JPY")]
        return self.block(*argv)

    def test_usable(self):
        text = self.sales("2026-12-10:16200", "2026-11-28:15800", "2026-11-02:17000")
        part2 = self.part(text, "2. THE PRICE")
        self.assertEqual(part2[-1], "Last sales: 16,200 JPY, 3 sales from 2026-11-02 to 2026-12-10, user-supplied")
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.OPEN_LINKS, B.MEDIAN_REFERENCE])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_DEAL])
        self.assertFalse(any("sold" in line for line in self.part(text, "LINKS")))

    def test_thin(self):
        text = self.sales("2026-12-10:16200", "2026-11-28:15800")
        self.assertEqual(self.part(text, "2. THE PRICE")[-1],
                         "Last sales: 15,800 to 16,200 JPY, 2 sales: thin market, no price")
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_THIN])
        self.assertTrue(any(line.startswith("eBay, sold listings") for line in self.part(text, "LINKS")))

    def test_too_far_apart(self):
        text = self.sales("2026-12-10:16200", "2026-11-28:5800", "2026-11-02:17000")
        self.assertEqual(self.part(text, "2. THE PRICE")[-1], "Last sales: 5,800 to 17,000 JPY: check first")
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_WIDE])

    def test_dates_missing(self):
        text = self.sales("16200", "15800", "2026-11-02:17000")
        self.assertEqual(self.part(text, "2. THE PRICE")[-1], "Last sales: dates missing, no price yet")
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_UNDATED])

    def test_a_sale_with_no_currency_is_refused(self):
        self.refused("OP05-119", "--sale", "2026-12-10:16200")

    def test_sales_of_a_raw_english_card(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--condition", "mint",
                          "--sale", "2026-12-10:150", "--sale", "2026-12-01:145", "--sale", "2026-11-20:139.99",
                          "--currency", "USD")
        self.assertIn("Last sales: 145.00 USD, 3 sales from 2026-11-20 to 2026-12-10, user-supplied", text)
        self.assertEqual(self.part(text, "3. CHEAPEST")[1], "12% under the 140.54 USD of part 2")
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_DEAL])


# --------------------------------------------------------------------------
# no network, empty cache
# --------------------------------------------------------------------------
class TestNoData(Base):
    def empty_cache(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        os.environ["BOUNTY_CACHE"] = str(empty)
        return empty

    def test_an_empty_cache_still_prints_the_block(self):
        self.empty_cache()
        code, out, err = self.run_tool("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en")
        self.assertEqual(code, 0, err)
        self.assertIn("Look-alikes: no data.", out)
        self.assertEqual(self.part(out, "2. THE PRICE"), [
            "no data: tcgcsv.com is not in the cache, run once without --offline",
            "no data: downloads.s3.cardmarket.com is not in the cache, run once without --offline",
            "Last sales: not checked yet"])
        self.assertEqual([line for line in self.part(out, "1. THE CARD") if line.startswith("http")], OP05_PAGES)
        links = self.part(out, "LINKS")
        self.assertTrue(any(line.startswith("eBay, sold listings: https://") for line in links))
        self.assertTrue(any(line.startswith("Cardmarket, search: https://") for line in links))
        self.assertEqual(self.part(out, "3. CHEAPEST"), [B.OPEN_LINKS, B.NO_REFERENCE])
        self.assertEqual(self.amounts(out), [])

    def test_an_empty_cache_and_a_bare_code(self):
        self.empty_cache()
        out = self.block("OP05-119")
        self.assertIn("TCGplayer: no data: tcgcsv.com is not in the cache", out)
        self.assertEqual([line for line in self.part(out, "1. THE CARD") if line.startswith("http")],
                         ALL_OP05_119_PAGES)

    def test_no_network_at_all(self):
        self.empty_cache()

        def refused(*args, **kwargs):
            raise urllib.error.URLError(OSError("[Errno 101] Network is unreachable"))

        urllib.request.urlopen = refused
        stub = StubUpdates()
        with mock.patch.object(P.time, "sleep"):
            code, out, err = B.run(["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en"],
                                   today=TODAY, updates=stub)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.part(out, "2. THE PRICE"), [B.NO_NETWORK, "Last sales: not checked yet"])
        self.assertEqual([line for line in self.part(out, "1. THE CARD") if line.startswith("http")], OP05_PAGES)
        self.assertTrue(self.part(out, "LINKS"))
        self.assertEqual(len(stub.calls), 1)

    def test_one_source_blocked_leaves_the_other(self):
        for f in (self.tmp / "price").glob("tcgcsv.com*"):
            f.unlink()
        out = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en")
        part2 = self.part(out, "2. THE PRICE")
        self.assertEqual(part2[0], "no data: tcgcsv.com is not in the cache, run once without --offline")
        self.assertEqual(part2[1], B.NOT_PAIRED)
        jp = self.block("OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga")
        self.assertIn("973.40 EUR   Cardmarket trend", jp)


# --------------------------------------------------------------------------
# name and sealed
# --------------------------------------------------------------------------
class TestName(Base):
    def test_few_entries(self):
        text = self.block("name", "shanks", "--set", "OP-09")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "shanks   [not settled]")
        self.assertIn("2 entries once versions are grouped", part1[1])
        self.assertEqual(part1[2:], ["OP09-001 Shanks, OP-09", "OP09-004 Shanks, OP-09"])
        self.assertEqual(self.part(text, "2. THE PRICE"), ["not settled: no code yet"])
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.NO_CHEAPEST])
        self.assertEqual(self.part(text, "LINKS"), ["none yet: the code comes first"])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_CODE])

    def test_many_entries(self):
        text = self.block("name", "shanks")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(len(part1), 2)
        self.assertEqual(self.part(text, "NEXT"), ["Add the set or one more word of the name: 23 entries match."])

    def test_one_code(self):
        text = self.block("name", "zoro")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "One code carries this name in the card list.")
        self.assertEqual(part1[1], "C-A2 Zoro   [not settled]")
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_LANG])

    def test_no_match(self):
        text = self.block("name", "nobody here")
        self.assertIn('No card of the card list matches every word of "nobody here".', text)
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_CODE])

    def test_no_words(self):
        self.refused("name")


class TestSealed(Base):
    def test_one_product(self):
        text = self.block("sealed", "OP05", "--product", "booster box", "--lang", "en")
        self.assertEqual(self.part(text, "1. THE CARD"),
                         ["OP-05 booster box, English, sealed   [ASSUMED: set, product and language named by the user]"])
        self.assertEqual(self.part(text, "2. THE PRICE"), [
            "1,000.37 USD   TCGplayer market price = recent sales average, Awakening of the New Era - Booster Box, "
            "data 2026-12-20",
            "650.81 EUR   Cardmarket trend, Awakening of the New Era Booster Box, data 2026-12-21",
            "Last sales: no data: the link builder covers single cards"])
        self.assertEqual(self.part(text, "3. CHEAPEST"),
                         ["899.00 USD on TCGplayer, an asking price, Awakening of the New Era - Booster Box, "
                          "data 2026-12-20"])
        self.assertEqual(self.part(text, "LINKS"), ["none: the link builder covers single cards"])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_DEAL])
        self.assertNotIn("161.02", text)  # the Japanese box is another product

    def test_europe_first_and_no_converted_amount(self):
        text = self.block("sealed", "op-05", "--product", "case", "--lang", "en", "--country", "DE")
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].startswith("11,496.02 EUR   Cardmarket trend"))
        self.assertTrue(part2[1].startswith("12,924.35 USD") and part2[1].endswith(", for reference"))
        self.assertTrue(self.part(text, "3. CHEAPEST")[0].endswith(", before shipping and import costs"))
        code, raw = P.run(["sealed", "OP05", "--offline", "--json"])
        self.assertEqual(code, 0, raw)
        converted = [r.get("trend_usd_converted") for r in json.loads(raw)["cardmarket"]["rows"]]
        for value in converted:
            if value:
                self.assertNotIn(P.money(P.dec(value)), text)

    def test_a_japanese_product_has_no_tcgplayer_amount(self):
        text = self.block("sealed", "OP05", "--product", "box", "--lang", "jp")
        self.assertNotIn("USD", text)
        self.assertEqual(self.part(text, "2. THE PRICE")[0],
                         "161.02 EUR   Cardmarket trend, Awakening of the New Era Booster Box (Non-English), "
                         "data 2026-12-21")

    def test_no_product_lists_the_products(self):
        text = self.block("sealed", "OP05")
        self.assertIn("OP-05 sealed products   [not settled]", text)
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(any(line.startswith("1,000.37 USD") for line in part2))
        self.assertTrue(any(line.startswith("161.02 EUR") and "Japanese product" in line for line in part2))
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.NO_CHEAPEST])
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_SEALED])
        no_lang = self.block("sealed", "OP05", "--product", "booster box")
        self.assertEqual(self.part(no_lang, "NEXT"), [B.NEXT_SEALED])
        self.assertIn("You said: booster box.", no_lang)

    def test_a_bad_set_is_refused(self):
        self.refused("sealed", "OP05-119")
        self.refused("sealed", "OP05", "--lang", "fr")


# --------------------------------------------------------------------------
# usage errors
# --------------------------------------------------------------------------
class TestUsage(Base):
    def test_a_page_that_is_not_a_page_of_the_code(self):
        err = self.refused("OP05-119", "--page", "op09-004-p1")
        self.assertIn("not a page of OP05-119", err)

    def test_other_refusals(self):
        self.refused("OP05-119", "--unknown-flag")
        self.refused("luffy")
        self.refused("OP05-119", "--grade", "PSA 10", "--raw")
        self.refused("OP05-119", "--page", "op05-119-p1", "--set", "PRB-01")
        self.refused("OP05-119", "--lang", "klingon")
        self.refused("OP05-119", "--country", "France")
        self.refused("OP05-119", "--cert", "12345678")
        self.refused()

    def test_a_code_with_other_words(self):
        err = self.refused("OP05-119 alternate art")
        self.assertIn("--art", err)

    def test_a_code_the_card_list_does_not_hold(self):
        text = self.block("OP99-001")
        self.assertIn("OP99-001 (name not in the card list)   [not settled]", text)
        self.assertIn("This code is not in the card list.", text)
        self.assertEqual(self.part(text, "2. THE PRICE"), [
            "TCGplayer: no data: no printing of OP99-001 in the files read",
            "Cardmarket: no data: no printing of OP99-001 in the files read",
            "Last sales: not checked yet"])

    def test_a_card_list_that_cannot_be_read(self):
        os.environ["BOUNTY_DATA_DIR"] = str(self.tmp / "no-card-list")
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en")
        self.assertIn("The card list could not be read: ", text)
        self.assertIn("140.54 USD   TCGplayer market price", text)
        self.assertTrue(text.splitlines()[-1].startswith("Card list of unknown date."))
        self.refused("C-A2")

    def test_help(self):
        code, out, err = B.run(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("bounty.py name", out)
        code, out, err = B.run(["card", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("--with-raw", out)

    def test_every_flag_of_card_says_it_carries_a_stated_fact(self):
        parser = B.card_parser()
        for action in parser._actions:
            # --reply is the language the user writes in, not a fact about the card
            if not action.option_strings or action.dest in ("offline", "json", "help", "reply"):
                continue
            self.assertIn("leave it out when nobody stated it", action.help, action.dest)


# --------------------------------------------------------------------------
# the update line
# --------------------------------------------------------------------------
class TestUpdate(Base):
    def run_online(self, updates, *argv):
        net = B.BountyNet(offline=True)  # the run is allowed the network, the reader never uses it
        return B.run(list(argv) or ["OP05-119"], net=net, today=TODAY, updates=updates)

    def test_the_update_line(self):
        stub = StubUpdates("version 2027.1.5 of the Bounty skills is out.")
        code, out, err = self.run_online(stub)
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertEqual(lines[-2], "UPDATE        version 2027.1.5 of the Bounty skills is out.")
        self.assertTrue(lines[-3].startswith("NEXT"))
        self.assertEqual(stub.calls, [str(self.tmp / "price")])  # the folder `updates.py` shows

    def test_no_update_line_offline_or_with_nothing_new(self):
        stub = StubUpdates("version 2027.1.5 is out.")
        self.block("OP05-119", updates=stub)
        self.assertEqual(stub.calls, [])
        quiet = StubUpdates(None)
        code, out, err = self.run_online(quiet)
        self.assertNotIn("UPDATE", out)
        self.assertEqual(len(quiet.calls), 1)

    def test_a_broken_updates_module_changes_nothing(self):
        broken = StubUpdates("x", fail=True)
        code, out, err = self.run_online(broken)
        self.assertEqual(code, 0, err)
        self.assertNotIn("UPDATE", out)
        self.assertEqual(out, self.block("OP05-119"))

    def test_a_missing_updates_module_changes_nothing(self):
        with mock.patch.dict(sys.modules, {"updates": None}):
            code, out, err = B.run(["OP05-119"], net=B.BountyNet(offline=True), today=TODAY, updates=None)
        self.assertEqual(code, 0, err)
        self.assertNotIn("UPDATE", out)

    def test_name_and_sealed_carry_the_update_line(self):
        stub = StubUpdates("version 2027.1.5 is out.")
        for argv in (["name", "shanks"], ["sealed", "OP05"]):
            code, out, err = self.run_online(stub, *argv)
            self.assertEqual(code, 0, err)
            self.assertIn("\nUPDATE        version 2027.1.5 is out.\n", out)


# --------------------------------------------------------------------------
# JSON
# --------------------------------------------------------------------------
class TestJson(Base):
    def test_one_object_with_the_block(self):
        code, out, err = self.run_tool(*(WORKED_FLAGS + ("--json",)))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        for key in ("block", "label", "candidates", "pages", "links", "next"):
            self.assertIn(key, data)
        self.assertEqual(data["block"], self.block(*WORKED_FLAGS))
        self.assertEqual(data["label"], "confirmed")
        self.assertTrue(data["settled"])
        self.assertEqual(data["pages"], ["https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/"])
        self.assertEqual(data["candidates"], [{"market": "TCGplayer", "language": "English",
                                               "printing": "Alternate Art", "group": "OP05"}])
        sold = [l for l in L.card_links("OP05-119", version="alternate art", lang="en")["links"] if l["group"] == "sold"]
        self.assertEqual(data["links"], [{"label": l["site"], "url": l["url"]} for l in sold])
        self.assertEqual(data["next"], B.NEXT_CONDITION)

    def test_an_unsettled_card_says_so_in_json(self):
        for argv in (("OP05-119",), ("OP05-119", "--lang", "en"), ("OP05-119", "--art", "alternate art", "--set", "OP-05"),
                     ("OP09-004", "--lang", "jp", "--set", "OP-09"), ("OP05-119", "--lang", "en", "--page", "op05-119-p1")):
            code, out, err = self.run_tool(*(argv + ("--json",)))
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            self.assertEqual(data["label"], "not settled", argv)
            self.assertFalse(data["settled"], argv)
            self.assertIn("[not settled]", data["block"], argv)

    def test_name_and_sealed_json(self):
        for argv in (("name", "shanks", "--set", "OP-09", "--json"), ("sealed", "OP05", "--json")):
            code, out, err = self.run_tool(*argv)
            self.assertEqual(code, 0, err)
            data = json.loads(out)
            self.assertIn("THE BOUNTY", data["block"])
            self.assertEqual(data["label"], "not settled")


# --------------------------------------------------------------------------
# every amount comes from the data or from the user
# --------------------------------------------------------------------------
class TestEveryAmountHasASource(Base):
    VARIANTS = [
        ("OP05-119",),
        ("OP05-119", "--lang", "en"),
        ("OP05-119", "--art", "alternate art"),
        ("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "FR", "--buy"),
        ("OP05-119", "--art", "sp gold", "--lang", "en", "--country", "JP"),
        ("OP05-119", "--art", "manga", "--set", "PRB-01", "--lang", "en", "--grade", "BGS 9.5", "--with-raw"),
        ("OP05-119", "--lang", "jp", "--set", "OP-11", "--art", "sp"),
        ("OP05-119", "--set", "PRB-01"),
        ("OP09-004", "--lang", "en"),
        ("OP09-004", "--lang", "en", "--set", "OP-13"),
        ("OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga", "--sale", "2026-12-10:16200",
         "--sale", "2026-11-28:15800", "--sale", "2026-11-02:17000", "--currency", "JPY"),
        ("OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga", "--sale", "2026-12-10:16200",
         "--sale", "2026-11-28:5800", "--currency", "JPY"),
        ("sealed", "OP05"),
        ("sealed", "OP05", "--product", "case", "--lang", "en", "--country", "FR"),
        ("OP05-119", "--art", "alternate art", "--set", "OP-05"),
        ("OP05-119", "--art", "SP", "--lang", "en", "--buy"),
        ("OP09-004", "--art", "SP", "--lang", "en"),
        ("OP09-004", "--set", "PRB-02"),
        ("OP09-004", "--set", "OP-09", "--lang", "en"),
        ("OP05-119", "--lang", "en", "--page", "op05-119-p1"),
    ]

    def allowed(self):
        net = P.Net(offline=True)
        found = set()
        for code in ("OP05-119", "OP09-004"):
            g = P.gather(net, code)
            for r in g["tcg_rows"]:
                found.update(P.money(r[k]) for k in ("market", "low", "mid", "high") if r[k] is not None)
            for r in g["cm_rows"]:
                found.update(P.money(r[k]) for k in ("trend", "avg7", "avg30", "avg1", "low") if r[k] is not None)
        code, raw = P.run(["sealed", "OP05", "--offline", "--json"])
        data = json.loads(raw)
        for r in data["tcgplayer"]["rows"]:
            found.update(P.money(P.dec(r[k])) for k in ("market_usd", "low_usd") if r[k])
        for r in data["cardmarket"]["rows"]:
            found.update(P.money(P.dec(r[k])) for k in ("trend_eur", "avg_eur", "low_eur_note_only") if r[k])
        for value, cur in ((16200, "JPY"), (15800, "JPY"), (17000, "JPY"), (5800, "JPY")):
            found.add(L.money(P.Decimal(value), cur).rsplit(" ", 1)[0])
        return found

    def test_every_amount_printed_is_an_amount_of_the_data_or_a_sale_of_the_user(self):
        allowed = self.allowed()
        for argv in self.VARIANTS:
            text = self.block(*argv)
            for value in self.amounts(text):
                self.assertIn(value, allowed, "{} in the block of {}".format(value, " ".join(argv)))

    def test_the_check_would_catch_an_invented_amount(self):
        self.assertEqual(self.amounts("about 141 USD, 15,800 to 16,200 JPY"), ["141", "16,200", "15,800"])


# --------------------------------------------------------------------------
# the worked example of SKILL.md
# --------------------------------------------------------------------------
def skill_example():
    """The block of the worked example in SKILL.md, or None when the file holds none."""
    text = SKILL.read_text(encoding="utf-8")
    for block in re.findall(r"```\n(THE BOUNTY .*?)```", text, flags=re.S):
        if "2026-12-21" in block.splitlines()[0]:
            return block.rstrip("\n")
    return None


class TestWorkedExample(Base):
    def test_the_whole_block_of_the_worked_example(self):
        self.assertEqual(self.block(*WORKED_FLAGS), worked_block())

    def test_the_links_of_the_worked_example_are_those_of_skill_md(self):
        self.assertEqual(worked_links(), SKILL_LINKS)

    def test_it_is_the_block_of_skill_md_apart_from_the_next_line(self):
        example = skill_example()
        if example is None:
            self.skipTest("SKILL.md holds no worked example of 2026-12-21")
        missing = [a for a in ("140.54", "123.94", "155.89", "168.61", "159.34", "198.01") if a not in example]
        self.assertEqual(missing, [], "the worked example of SKILL.md must hold the numbers of the fixtures "
                                      "(the block bounty.py prints for them): rewrite it from this test's block")
        mine = [line for line in worked_block().splitlines() if not line.startswith("NEXT")]
        theirs = [line for line in example.splitlines() if not line.startswith("NEXT")]
        self.assertEqual(mine, theirs)


# --------------------------------------------------------------------------
# review fixes: words that fit more than one printing, the language, the dates
# --------------------------------------------------------------------------
STAMP = dt.datetime(2026, 12, 20, 20, 1, tzinfo=dt.timezone.utc)


def tcg_row(variant, group, market, low, codes=None, flags=None):
    """A TCGplayer row in the shape prices.py gives it, for the cases the fixtures do not hold."""
    return {"variant": variant, "group": group, "group_codes": [group] if codes is None else codes,
            "group_kind": "booster", "market": None if market is None else P.Decimal(market),
            "low": None if low is None else P.Decimal(low), "mid": None, "high": None,
            "flags": list(flags or []), "sub_count": 1, "sub_type": None, "file_date": STAMP}


def cm_row(lang, set_code, exp, position, count, trend):
    return {"lang": lang, "set": set_code, "kind": "booster", "id_expansion": exp, "position": position,
            "count": count, "trend": P.Decimal(trend), "avg7": None, "avg30": None, "avg1": None, "low": None,
            "flags": []}


def made_prices(tcg, cm):
    g = {"tcg_rows": tcg, "cm_rows": cm, "groups_read": [], "tcg_dates": [STAMP],
         "cm_meta": {"prices": {"created": "2026-12-21T02:47:01+0100"}}, "name": None}
    return lambda net, code: (g, {}, None, [], None)


class TestWordsThatFitMore(Base):
    def test_the_rule_of_longer_names(self):
        self.assertTrue(B.longer_name("Alternate Art + Gold-Stamped Signature", "Alternate Art"))
        self.assertTrue(B.longer_name("Super Alternate Art", "alternate art"))
        self.assertTrue(B.longer_name("SP Gold", "SP"))
        self.assertFalse(B.longer_name("SP", "SP"))
        self.assertFalse(B.longer_name("Manga", "Alternate Art"))
        self.assertFalse(B.longer_name("Spanish Promo", "SP"))

    def test_sp_names_the_sp_and_shows_the_sp_gold(self):
        text = self.block("OP05-119", "--art", "SP", "--lang", "en")
        self.assertIn('printing "SP" of OP11', text)
        self.assertEqual(self.part(text, "1. THE CARD")[1],
                         "10 versions of this code in the card list. Look-alike: the SP Gold of OP11 "
                         "(13,000.00 USD, TCGplayer market price, data 2026-12-20).")

    def test_words_that_only_start_longer_names_are_candidates(self):
        text = self.block("OP09-004", "--art", "SP", "--lang", "en")
        part1 = self.part(text, "1. THE CARD")
        self.assertEqual(part1[0], "OP09-004 Shanks   [not settled]")
        self.assertIn('No TCGplayer printing is named "SP" alone: the candidates are the printings whose name '
                      'holds these words and more.', part1)
        names = re.findall(r'candidate "([^"]+)" of (\w+), data', "\n".join(self.part(text, "2. THE PRICE")))
        self.assertEqual(names, [("SP Silver", "OP13"), ("SP Gold", "OP13")])
        self.assertEqual(self.part(text, "3. CHEAPEST"), [B.NO_CHEAPEST])

    def test_a_signed_alternate_art_is_never_hidden(self):
        # the rows of ST01-012 in OP05 on 2026-12-21: the signed copy trades near 9,000 USD
        tcg = [tcg_row("base", "ST01", "0.35", "0.10"),
               tcg_row("Alternate Art", "OP05", "26.88", "21.50"),
               tcg_row("Alternate Art + Gold-Stamped Signature", "OP05", None, "8999.99",
                       flags=["no recent sales: the low is an asking price, not a sale"])]
        with mock.patch.object(B, "read_card_prices", made_prices(tcg, [])):
            text = self.block("ST01-012", "--lang", "en", "--art", "alternate art", "--set", "OP-05")
        part1 = self.part(text, "1. THE CARD")
        self.assertIn("[ASSUMED: " + B.WHY["user"] + "]", part1[0])
        self.assertIn("Look-alike: the Alternate Art + Gold-Stamped Signature of OP05 (no recent sales on TCGplayer, "
                      "lowest asking price 8,999.99 USD, data 2026-12-20).", part1[1])
        with mock.patch.object(B, "read_card_prices", made_prices(tcg, [])):
            signed = self.block("ST01-012", "--lang", "en", "--art", "Alternate Art + Gold-Stamped Signature")
        self.assertIn('printing "Alternate Art + Gold-Stamped Signature" of OP05', signed)

    def test_one_printing_is_said_only_when_both_markets_agree(self):
        one = [tcg_row("base", "OP06", "0.10", "0.05")]
        three = [cm_row("EN", "OP06", 1, 1, 2, "0.04"), cm_row("EN", "OP06", 1, 2, 2, "0.07"),
                 cm_row("EN", "OP06", 2, 1, 1, "0.11")]
        with mock.patch.object(B, "read_card_prices", made_prices(one, three)):
            text = self.block("OP06-007", "--lang", "en")
        self.assertIn("[not settled]", text)
        self.assertNotIn(B.WHY_ONE, text)
        with mock.patch.object(B, "read_card_prices", made_prices(one, three[:1])):
            text = self.block("OP06-007", "--lang", "en")
        self.assertIn("[ASSUMED: " + B.WHY_ONE + "]", text)

    def test_nothing_stated_and_one_row_read_is_not_a_named_printing(self):
        # ten versions in the card list, one TCGplayer row read: the user named nothing
        with mock.patch.object(B, "read_card_prices", made_prices([tcg_row("base", "OP05", "21.09", "17.99")], [])):
            text = self.block("OP05-119", "--lang", "en")
        self.assertIn("OP05-119 Monkey.D.Luffy   [not settled]", text)


class TestLanguageOpen(Base):
    def test_never_a_lone_english_price(self):
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05")
        part2 = self.part(text, "2. THE PRICE")
        self.assertTrue(part2[0].startswith('140.54 USD   TCGplayer market price = recent sales average, English '
                                            'candidate "Alternate Art" of OP05'))
        self.assertIn('English candidate "Alternate Art" of OP05, printing 2 of 3 paired by rank', part2[1])
        for line, (k, trend) in zip(part2[2:5], ((1, "4.02"), (2, "87.41"), (3, "3,672.86"))):
            self.assertTrue(line.startswith("{} EUR   Cardmarket trend".format(trend)), line)
            self.assertIn("Japanese candidate, printing {} of 3 of OP05, not matched to an art by the tool".format(k),
                          line)
        self.assertEqual(part2[-1], "Last sales: not checked yet")
        self.assertEqual(self.part(text, "NEXT"), [B.NEXT_LANG])

    def test_the_japanese_side_follows_the_japanese_rules(self):
        one_row = self.part(self.block("OP09-004", "--set", "PRB-02"), "2. THE PRICE")
        self.assertEqual(one_row[2], "0.15 EUR   Cardmarket trend (avg7 0.19 EUR, avg30 0.15 EUR), Japanese "
                                     "candidate, printing 1 of 1 of PRB02, data 2026-12-21")
        no_art = self.part(self.block("OP09-004", "--set", "OP-09", "--art", "wanted poster"), "2. THE PRICE")
        self.assertIn("Japanese candidate, printing 4 of 4 of OP09", "\n".join(no_art))
        no_set = self.part(self.block("OP05-119", "--art", "alternate art"), "2. THE PRICE")
        self.assertIn("Japanese: " + B.JP_NO_SET, no_set)


class TestLadder(Base):
    def test_an_english_ladder_has_no_japanese_line(self):
        en = self.part(self.block("OP09-004", "--lang", "en"), "2. THE PRICE")
        self.assertFalse([l for l in en if l.startswith("Cardmarket JP:")], en)
        open_language = self.part(self.block("OP09-004"), "2. THE PRICE")
        self.assertTrue([l for l in open_language if l.startswith("Cardmarket JP:")], open_language)

    def test_four_candidates_are_a_ladder_three_are_lines(self):
        four = self.part(self.block("OP09-004", "--set", "OP-09", "--lang", "en"), "2. THE PRICE")
        self.assertTrue(four[0].startswith("TCGplayer: 1.89 USD (base, OP09) to 1,746.66 USD (Manga, OP09), "
                                           "4 printings: no single price"), four[0])
        self.assertTrue(four[1].startswith("Cardmarket EN: 0.87 EUR (expansion 5755 printing 1 of 4)"), four[1])
        three = self.part(self.block("OP05-119", "--set", "OP-05", "--lang", "en"), "2. THE PRICE")
        self.assertTrue(three[0].startswith("21.09 USD   TCGplayer market price = recent sales average, candidate "
                                            '"base" of OP05'), three[0])

    def test_promo_candidates_tie_no_cardmarket_row(self):
        net = P.Net(offline=True)
        opts = B.card_parser().parse_args(["OP05-119", "--lang", "en"])
        ix, problem = B.load_card_list()
        card = B.resolve_card(ix, "OP05-119", problem)
        blk = B.CardBlock(opts, TODAY, ix, problem, card, net)
        rows = blk.tcg_rows()
        promo = [r for r in rows if not r["group_codes"]]
        self.assertTrue(promo)
        lines = blk.ladder_lines(promo + [r for r in rows if r["group"] == "OP05"])
        self.assertTrue(lines[0].startswith("TCGplayer: "))
        self.assertEqual(lines[1:], ["Cardmarket: no data: a promo group among these printings has no set, so "
                                     "no Cardmarket row can be tied to them"])
        self.assertNotIn("12,008.32", "\n".join(lines))
        boosters = blk.ladder_lines([r for r in rows if r["group"] in ("OP05", "PRB01")])
        self.assertTrue([l for l in boosters if l.startswith("Cardmarket EN: ")])
        self.assertNotIn("10,397.47", "\n".join(boosters))  # an OP11 row: not a candidate


class TestDates(Base):
    def test_old_data_starts_after_seven_days(self):
        flags = ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--offline"]
        code, seven, err = B.run(flags, today=dt.date(2026, 12, 27), updates=StubUpdates())
        self.assertEqual(code, 0, err)
        self.assertNotIn("data 2026-12-20, old data", seven)
        code, eight, err = B.run(flags, today=dt.date(2026, 12, 28), updates=StubUpdates())
        self.assertIn("data 2026-12-20, old data", eight)

    def test_each_row_carries_the_date_of_its_own_file(self):
        meta = self.tmp / "price" / "tcgcsv.com_tcgplayer_68_23496_prices.json.meta.json"  # PRB01
        data = json.loads(meta.read_text(encoding="utf-8"))
        data["last_modified"] = "Thu, 10 Dec 2026 20:01:19 GMT"
        meta.write_text(json.dumps(data), encoding="utf-8")
        text = self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en")
        self.assertIn("Look-alike: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-10).",
                      text)
        self.assertIn('printing "Alternate Art" of OP05, data 2026-12-20\n', text)
        ladder = self.block("OP05-119", "--lang", "en")
        self.assertIn("(market prices, data 2026-12-10 to 2026-12-20, old data)", ladder)

    def test_no_fx_rate_is_said_on_the_pairing_line(self):
        for f in (self.tmp / "price").glob("www.ecb.europa.eu*"):
            f.unlink()
        part2 = self.part(self.block("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en"),
                          "2. THE PRICE")
        self.assertEqual(part2[1], B.NOT_PAIRED + " (no FX rate to check the pairing)")


class TestReviewFixes(Base):
    def test_an_even_number_of_sales_keeps_the_exact_median(self):
        text = self.block("OP05-119", "--lang", "en", "--set", "OP-05", "--art", "alternate art",
                          "--sale", "2026-12-10:100.01", "--sale", "2026-12-09:100.02", "--sale", "2026-12-08:100.00",
                          "--sale", "2026-12-07:100.03", "--currency", "USD")
        self.assertIn("Last sales: 100.015 USD, 4 sales from 2026-12-07 to 2026-12-10, user-supplied", text)

    def test_buy_with_usable_sales_keeps_the_tcgplayer_link_of_part_3(self):
        text = self.block("OP05-119", "--lang", "en", "--set", "OP-05", "--art", "alternate art", "--buy",
                          "--sale", "2026-12-10:150", "--sale", "2026-12-09:145", "--sale", "2026-12-08:148",
                          "--currency", "USD")
        self.assertTrue(self.part(text, "3. CHEAPEST")[0].startswith("123.94 USD on TCGplayer"))
        links = self.part(text, "LINKS")
        self.assertTrue(any(l.startswith("TCGplayer, search: ") for l in links), links)
        self.assertFalse(any(l.startswith("eBay, sold listings") for l in links), links)

    def test_a_flagged_tcgplayer_row_asks_for_sales_alone(self):
        blk = B.CardBlock.__new__(B.CardBlock)
        blk.graded, blk.kind, blk.card = False, "en", {"era": "modern"}
        blk.row = {"market": P.Decimal("10"), "flags": ["lowest ask is 285% above market: few copies listed"]}
        blk.units = []
        self.assertTrue(blk.needs_sales())
        blk.row = {"market": P.Decimal("10"), "flags": []}
        self.assertFalse(blk.needs_sales())

    def test_one_host_blocked_online_leaves_the_other(self):
        now = __import__("time").time()
        for meta in (self.tmp / "price").glob("*.meta.json"):
            data = json.loads(meta.read_text(encoding="utf-8"))
            data["fetched_at"] = now  # fresh: the run reads them from the cache
            meta.write_text(json.dumps(data), encoding="utf-8")
        for f in (self.tmp / "price").glob("tcgcsv.com*"):
            f.unlink()
        asked = []

        def fake(req, *a, **k):
            url = getattr(req, "full_url", req)
            asked.append(url)
            if "tcgcsv.com" in url:
                raise urllib.error.URLError(__import__("socket").gaierror(-2, "Name or service not known"))
            raise AssertionError("only tcgcsv.com may be asked: " + url)

        urllib.request.urlopen = fake
        with mock.patch.object(P.time, "sleep"):
            code, out, err = B.run(["OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga"],
                                   net=B.BountyNet(offline=False), today=TODAY, updates=StubUpdates())
        self.assertEqual(code, 0, err)
        self.assertTrue(asked)
        self.assertNotIn(B.NO_NETWORK, out)
        self.assertIn("973.40 EUR   Cardmarket trend", out)

    def test_a_notice_that_raises_system_exit_still_prints_the_block(self):
        class Exits(object):
            def notice(self, state_dir):
                raise SystemExit(3)

        code, out, err = B.run(["OP05-119"], net=B.BountyNet(offline=True), today=TODAY, updates=Exits())
        self.assertEqual(code, 0, err)
        self.assertNotIn("UPDATE", out)
        self.assertTrue(out.startswith("THE BOUNTY"))

    def test_bounty_and_updates_keep_one_state_file(self):
        os.environ.pop("BOUNTY_UPDATE_CHECK", None)
        module = B.load_updates()
        self.assertIsNotNone(module)
        with mock.patch.object(module, "request_latest", return_value="2026.12.22"):
            code, out, err = B.run(["OP05-119"], net=B.BountyNet(offline=True), today=TODAY, updates=module)
        self.assertEqual(code, 0, err)
        state = self.tmp / "price" / module.STATE_FILE
        self.assertTrue(state.is_file())
        self.assertEqual(module.default_state_dir(), self.tmp / "price")
        self.assertNotIn("last check: never", module.describe(module.default_state_dir()))

    def test_an_unexpected_problem_is_one_line_and_exit_1(self):
        with mock.patch.object(B.CardBlock, "build", side_effect=RuntimeError("boom")):
            code, out, err = self.run_tool("OP05-119")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("RuntimeError: boom", err)
        self.assertNotIn("Traceback", err)


# --------------------------------------------------------------------------
# --reply: the language of the fixed sentences of the block
# --------------------------------------------------------------------------
OTHER_REPLIES = ("fr", "es", "it")
PLACEHOLDER = re.compile(r"\{(\w*)\}")

# The words that stay as they are in every language: the labels of the block, the bracket words, the site
# and market names, the price fields of Cardmarket. The names the price files and the card list give, the
# words the user typed and the addresses are added per block (kept_phrases).
KEPT_WORDS = ["THE BOUNTY", "1. THE CARD", "2. THE PRICE", "3. CHEAPEST", "LINKS", "NEXT", "UPDATE",
              "[confirmed]", "[not settled]", "[ASSUMED:", "TCGplayer", "Cardmarket", "avg7", "avg30",
              "--offline"]

# Every block the existing tests print: each is checked in the four languages.
REPLY_FIXTURES = [list(v) for v in TestEveryAmountHasASource.VARIANTS] + [
    list(WORKED_FLAGS),
    ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--grade", "PSA 10", "--grader", "psa",
     "--cert", "12345678"],
    ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--grade", "PSA 10", "--with-raw"],
    ["OP05-119", "--grade", "PSA 10", "--with-raw"],
    ["OP05-119", "--art", "aa"],
    ["OP05-119", "--art", "golden pirate", "--set", "OP-05", "--lang", "en"],
    ["OP09-004", "--set", "PRB-02", "--art", "manga", "--lang", "en"],
    ["OP05-119", "--set", "OP-13", "--lang", "en"],
    ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--raw", "--condition", "near mint"],
    ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--said-by", "slab"],
    ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--said-by", "photo"],
    ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en", "--country", "MY"],
    ["OP05-119", "--art", "manga", "--set", "OP-05", "--lang", "en"],
    ["OP09-004", "--lang", "jp", "--set", "PRB-02"],
    ["OP09-004", "--lang", "jp"],
    ["OP09-004", "--lang", "jp", "--set", "OP-09"],
    ["OP05-119", "--lang", "jp", "--set", "OP-13", "--art", "manga"],
    ["OP05-119", "--lang", "jp", "--page", "op05-119-p2"],
    ["OP05-119", "--lang", "chinese", "--set", "OP-05", "--art", "alternate art"],
    ["OP05-119", "--lang", "korean"],
    ["C-A2", "--lang", "jp"],
    ["C-A2", "--lang", "en"],
    ["C-A2"],
    ["OP09-004", "--set", "OP-09", "--art", "wanted poster"],
    ["OP99-001"],
    ["OP09-004", "--lang", "jp", "--set", "OP-09", "--art", "manga", "--grade", "PSA 10", "--sale", "16200",
     "--sale", "15800", "--sale", "2026-11-02:17000", "--currency", "JPY"],
    ["OP05-119", "--lang", "en", "--set", "OP-05", "--art", "alternate art", "--sale", "2026-12-10:100.01",
     "--sale", "2026-12-09:100.02", "--sale", "2026-12-08:100.00", "--sale", "2026-12-07:100.03", "--currency", "USD"],
    ["name", "shanks", "--set", "OP-09"],
    ["name", "shanks"],
    ["name", "zoro"],
    ["name", "nobody here"],
    ["sealed", "OP05", "--product", "booster box", "--lang", "en"],
    ["sealed", "op-05", "--product", "case", "--lang", "en", "--country", "DE"],
    ["sealed", "OP05", "--product", "box", "--lang", "jp"],
    ["sealed", "OP05", "--product", "booster box"],
    ["sealed", "OP05", "--product", "playmat", "--lang", "en"],
]

_NAMES = []


def data_names():
    """The names the price files and the card list give for the codes of the fixtures: they stay as they are."""
    if _NAMES:
        return list(_NAMES)
    found = set()
    net = P.Net(offline=True)
    for code in ("OP05-119", "OP09-004"):
        g = P.gather(net, code)
        for r in g["tcg_rows"]:
            found.update(x for x in (r.get("variant"), r.get("group"), r.get("sub_type"), B.variant_name(r)) if x)
        for r in g["cm_rows"]:
            found.update(x for x in (r.get("set"),) if x)
    code, raw = P.run(["sealed", "OP05", "--offline", "--json"])
    data = json.loads(raw)
    for part in ("tcgplayer", "cardmarket"):
        found.update(r["name"] for r in data[part]["rows"] if r.get("name"))
    ix, problem = B.load_card_list()
    for code in ("OP05-119", "OP09-004", "C-A2"):
        card = B.resolve_card(ix, code, problem)
        found.update(card["names"])
        found.update(B.set_label(ix, v["set"]) for v in card["versions"])
    for words in ("shanks", "zoro"):
        for d in B.cardid.search_cards(ix, words, limit=20)["results"]:
            found.update(x for x in (d.get("name"), B.set_label(ix, d["set"])) if x)
    _NAMES.extend(sorted(found, key=len, reverse=True))
    return list(_NAMES)


def template_words(text):
    """The words of a fixed sentence, its placeholders left out, in lower case."""
    return set(w.lower() for w in re.findall(r"[^\W\d_]+", PLACEHOLDER.sub(" ", text)))


# The words of the English sentences that are also words of a language of the site, or names that stay
# (site names, hosts, --offline, the art words of the example "alternate art or manga"). Fixed here on
# purpose: a sentence left in English in the table or in the block shows as a word outside this list.
SHARED_WORDS = {
    "fr": "a alternate art avg cache candidate candidates cardmarket code com date dates downloads ecb eu europa "
          "grade manga offline op page pages photo promo s set sites slab tcgcsv tcgplayer version versions www",
    "es": "a alternate art avg cardmarket com downloads ecb eu europa manga no offline op promo s set slab tcgcsv "
          "tcgplayer www",
    "it": "a alternate art avg cache candidate cardmarket com data date downloads ecb eu europa file i in link "
          "manga offline op promo s set slab tcgcsv tcgplayer www",
}


def english_words():
    words = set()
    for texts in B.TEXT.values():
        words |= template_words(texts["en"])
    return words


def english_only(lang):
    """The words of the English sentences that a block in `lang` never holds."""
    return english_words() - set(SHARED_WORDS[lang].split())


def without_kept(text, argv):
    """The block without what stays as it is: link lines and addresses, the kept words, the names of the
    price files and the card list, the words the user typed."""
    lines = []
    for line in text.splitlines():
        body = line[B.COL:] if line[:B.COL].strip() else line.strip()
        if re.match(r"^.+: https?://\S+$", body):
            continue  # a link: the site name of links.py and its address
        lines.append(line)
    text = re.sub(r"https?://\S+", " ", "\n".join(lines))
    typed = [a for a in argv if not a.startswith("-")]
    for phrase in KEPT_WORDS + data_names() + sorted(typed, key=len, reverse=True):
        text = re.sub(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", " ", text, flags=re.I)
    return text


def numbers(text):
    """Every number of the block (amounts, counts, dates, percents), addresses left out, sorted."""
    text = re.sub(r"https?://\S+", " ", text)
    return sorted(re.findall(r"(?<![^\W\d_]|[\d.,])\d(?:[\d,]*\d)?(?:\.\d+)?", text))


class TestReplyTable(unittest.TestCase):
    def test_every_key_has_the_four_languages(self):
        self.assertEqual(B.REPLY_LANGS, ("en", "fr", "es", "it"))
        for key, texts in B.TEXT.items():
            self.assertEqual(sorted(texts), sorted(B.REPLY_LANGS), key)
            for lang, text in texts.items():
                self.assertTrue(isinstance(text, str) and text.strip(), (key, lang))

    def test_the_same_placeholders_in_each_language(self):
        for key, texts in B.TEXT.items():
            want = sorted(PLACEHOLDER.findall(texts["en"]))
            for lang in OTHER_REPLIES:
                self.assertEqual(sorted(PLACEHOLDER.findall(texts[lang])), want, (key, lang))

    def test_plain_punctuation_and_the_tone_of_the_site(self):
        for key, texts in B.TEXT.items():
            for lang, text in texts.items():
                for mark in ("\u2014", "\u2013", "\u00ab", "\u00bb", "  {", "..."):
                    self.assertNotIn(mark, text, (key, lang))
            fr = " {} ".format(re.sub(r"[^\w']+", " ", texts["fr"].lower()))
            for word in (" tu ", " ton ", " ta ", " tes ", " toi "):
                self.assertNotIn(word, fr, (key, "French says vous"))
            self.assertNotIn("usted", texts["es"].lower(), (key, "Spanish says tu"))
            self.assertNotRegex(texts["it"], r"\b(?:Lei|Suo|Sua)\b", (key, "Italian says tu"))
        self.assertIn("votre", B.TEXT["next_lang"]["fr"].lower())
        self.assertIn("tu ", B.TEXT["next_lang"]["es"].lower())
        self.assertIn("tua", B.TEXT["next_lang"]["it"])

    def test_the_english_names_are_the_english_sentences_of_the_table(self):
        for name, key in (("NO_NETWORK", "no_network"), ("GRADED_NO_DATA", "graded_no_data"),
                          ("JP_NO_SET", "jp_no_set"), ("JP_NO_ART", "jp_no_art"), ("NO_CHEAPEST", "no_cheapest"),
                          ("NEXT_BOTH", "next_both"), ("NEXT_SALES", "next_sales"), ("NEXT_DEAL", "next_deal"),
                          ("WHY_ONE", "why_one"), ("WHY_SEALED", "why_sealed")):
            self.assertEqual(getattr(B, name), B.TEXT[key]["en"], name)
        self.assertEqual(B.WHY["slab"], B.TEXT["why_slab"]["en"])

    def test_the_sentences_of_each_language_hold_no_english_word(self):
        for lang in OTHER_REPLIES:
            banned = english_only(lang)
            for key, texts in B.TEXT.items():
                self.assertEqual(sorted(template_words(texts[lang]) & banned), [], (key, lang))

    def test_every_flag_of_prices_py_is_read_back(self):
        samples = {"pct": "285", "amount": "5,900.00 EUR"}
        en = B.Words("en")
        for pattern, key in B.FLAG_PATTERNS:
            text = B.TEXT[key]["en"].format(**samples)
            self.assertRegex(text, pattern)
            self.assertEqual(en.flag(text), text)
            for lang in OTHER_REPLIES:
                said = B.Words(lang).flag(text)
                self.assertNotEqual(said, text, (key, lang))
                for value in PLACEHOLDER.findall(B.TEXT[key]["en"]):
                    self.assertIn(samples[value], said, (key, lang))
        self.assertEqual(B.Words("fr").flag("a flag prices.py has not written yet"), "a flag prices.py has not written yet")


class TestReply(Base):
    def reply(self, argv, lang):
        return self.block(*(list(argv) + ["--reply", lang]))

    def test_english_is_the_default_and_the_english_blocks_do_not_change(self):
        for argv in (WORKED_FLAGS, ("OP05-119",), ("sealed", "OP05"), ("name", "shanks")):
            self.assertEqual(self.reply(argv, "en"), self.block(*argv))
            self.assertEqual(self.reply(argv, "EN"), self.block(*argv))
        self.assertEqual(self.block(*WORKED_FLAGS), worked_block())

    def test_the_bountypedia_page_follows_the_reply_language(self):
        english = self.block(*WORKED_FLAGS)
        self.assertIn("https://bountypedia.com/en/one-piece/", english)
        for lang in OTHER_REPLIES:
            text = self.reply(WORKED_FLAGS, lang)
            self.assertIn("https://bountypedia.com/%s/one-piece/" % lang, text)
            self.assertNotIn("https://bountypedia.com/en/", text)
        bare = self.reply(("OP05-119",), "fr")
        self.assertNotIn("https://bountypedia.com/en/", bare)
        self.assertIn("https://bountypedia.com/fr/one-piece/", bare)

    def test_a_language_that_is_not_one_of_the_site_is_refused(self):
        for value in ("de", "english", ""):
            err = self.refused("OP05-119", "--reply", value)
            self.assertIn("--reply", err)

    def test_the_blocks_hold_no_english_sentence(self):
        for lang in OTHER_REPLIES:
            banned = english_only(lang)
            for argv in REPLY_FIXTURES:
                text = self.reply(argv, lang)
                left = without_kept(text, argv)
                found = sorted(set(w for w in re.findall(r"[^\W\d_]+", left.lower()) if w in banned))
                self.assertEqual(found, [], "{} --reply {}:\n{}".format(" ".join(argv), lang, text))

    def test_the_check_would_catch_an_english_sentence(self):
        banned = english_only("fr")
        left = without_kept("NEXT          Give the date of each sale.", [])
        self.assertTrue(set(re.findall(r"[^\W\d_]+", left.lower())) & banned)

    def test_amounts_dates_and_addresses_are_the_same_in_the_four_languages(self):
        for argv in REPLY_FIXTURES:
            english = self.block(*argv)
            for lang in OTHER_REPLIES:
                text = self.reply(argv, lang)
                where = "{} --reply {}".format(" ".join(argv), lang)
                self.assertEqual(numbers(text), numbers(english), where)
                self.assertEqual(sorted(m.group(0) for m in AMOUNT_WITH_CURRENCY.finditer(text)),
                                 sorted(m.group(0) for m in AMOUNT_WITH_CURRENCY.finditer(english)), where)
                self.assertEqual(sorted(re.findall(r"\d{4}-\d{2}-\d{2}", text)),
                                 sorted(re.findall(r"\d{4}-\d{2}-\d{2}", english)), where)
                # the same addresses, a Bountypedia page in the language of the reply (the site has the four)
                same = [u.replace("https://bountypedia.com/en/", "https://bountypedia.com/%s/" % lang)
                        for u in re.findall(r"https?://\S+", english)]
                self.assertEqual(re.findall(r"https?://\S+", text), same, where)
                # one line for one line, under the same labels
                self.assertEqual([l[:B.COL] for l in text.splitlines()[:-1]],
                                 [l[:B.COL] for l in english.splitlines()[:-1]], where)
                self.assertEqual(text.splitlines()[0], english.splitlines()[0], where)
                self.assertNotEqual(self.part(text, "NEXT"), self.part(english, "NEXT"), where)

    def test_the_bracket_words_stay(self):
        fr = self.reply(WORKED_FLAGS, "fr")
        self.assertTrue(self.part(fr, "1. THE CARD")[0].endswith("   [confirmed]"))
        es = self.reply(("OP05-119",), "es")
        self.assertEqual(self.part(es, "1. THE CARD")[0], "OP05-119 Monkey.D.Luffy   [not settled]")
        it = self.reply(("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en"), "it")
        self.assertIn("   [ASSUMED: " + B.TEXT["why_user"]["it"] + "]", it)

    def test_the_french_worked_example(self):
        text = self.reply(WORKED_FLAGS, "fr")
        self.assertEqual(self.part(text, "1. THE CARD")[0],
                         "OP05-119 Monkey.D.Luffy, alternate art, OP-05, en anglais, non gradée, état inconnu   "
                         "[confirmed]")
        self.assertEqual(self.part(text, "2. THE PRICE")[0],
                         '140.54 USD   prix du marché TCGplayer = moyenne des ventes récentes, impression '
                         '"Alternate Art" de OP05, données du 2026-12-20')
        self.assertEqual(self.part(text, "3. CHEAPEST"),
                         ["123.94 USD sur TCGplayer, un prix demandé, données du 2026-12-20",
                          "12 % sous les 140.54 USD de la partie 2"])
        self.assertEqual(self.part(text, "NEXT"), [B.TEXT["next_condition"]["fr"]])
        self.assertEqual(self.part(text, "LINKS"), [line[B.COL:] for line in worked_links()])
        self.assertTrue(text.splitlines()[-1].startswith("Liste des cartes : 2026-12-21. "))

    def test_no_data_in_each_language(self):
        os.environ["BOUNTY_CACHE"] = str(self.tmp / "empty")
        (self.tmp / "empty").mkdir()
        argv = ("OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en")
        for lang in OTHER_REPLIES:
            part2 = self.part(self.reply(argv, lang), "2. THE PRICE")
            words = B.Words(lang)
            self.assertEqual(part2, [
                words("no_data", reason=words("host_not_cached", host="tcgcsv.com")),
                words("no_data", reason=words("host_not_cached", host="downloads.s3.cardmarket.com")),
                words("sales_not_checked")])

    def test_no_network_in_each_language(self):
        os.environ["BOUNTY_CACHE"] = str(self.tmp / "empty")
        (self.tmp / "empty").mkdir()

        def refused(*args, **kwargs):
            raise urllib.error.URLError(OSError("[Errno 101] Network is unreachable"))

        urllib.request.urlopen = refused
        for lang in OTHER_REPLIES:
            with mock.patch.object(P.time, "sleep"):
                code, out, err = B.run(["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en",
                                        "--reply", lang], today=TODAY, updates=StubUpdates())
            self.assertEqual(code, 0, err)
            self.assertEqual(self.part(out, "2. THE PRICE"),
                             [B.TEXT["no_network"][lang], B.TEXT["sales_not_checked"][lang]])

    def test_the_update_line_stays_in_english(self):
        stub = StubUpdates("version 2027.1.5 of the Bounty skills is out.")
        code, out, err = B.run(["OP05-119", "--reply", "fr"], net=B.BountyNet(offline=True), today=TODAY,
                               updates=stub)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[-2], "UPDATE        version 2027.1.5 of the Bounty skills is out.")

    def test_json_carries_the_same_data_with_the_language_named(self):
        for argv in (list(WORKED_FLAGS), ["OP05-119", "--art", "alternate art", "--set", "OP-05", "--lang", "en"],
                     ["OP05-119"], ["name", "shanks", "--set", "OP-09"], ["name", "zoro"],
                     ["sealed", "OP05", "--product", "booster box", "--lang", "en"], ["sealed", "OP05"]):
            code, raw, err = self.run_tool(*(argv + ["--json"]))
            self.assertEqual(code, 0, err)
            english = json.loads(raw)
            self.assertEqual(english["reply"], "en")
            for lang in OTHER_REPLIES:
                code, raw, err = self.run_tool(*(argv + ["--json", "--reply", lang]))
                self.assertEqual(code, 0, err)
                data = json.loads(raw)
                self.assertEqual(data["reply"], lang)
                self.assertEqual(sorted(data), sorted(english))
                for key in ("tool", "command", "code", "set", "settled", "candidates", "links", "update"):
                    self.assertEqual(data.get(key), english.get(key), (argv, lang, key))
                # the pages are the same pages, in the language of the reply
                self.assertEqual(data.get("pages"), [u.replace("https://bountypedia.com/en/", "https://bountypedia.com/%s/" % lang)
                                                     for u in (english.get("pages") or [])] if english.get("pages") is not None else None,
                                 (argv, lang, "pages"))
                if english["label"].startswith("ASSUMED: "):
                    self.assertTrue(data["label"].startswith("ASSUMED: "))
                    self.assertNotEqual(data["label"], english["label"])
                else:
                    self.assertEqual(data["label"], english["label"])
                self.assertEqual(data["block"], self.reply(argv, lang))
                self.assertIn("\nNEXT          " + data["next"] + "\n", data["block"])
                self.assertNotEqual(data["next"], english["next"])


# --------------------------------------------------------------------------
# rules of the pack
# --------------------------------------------------------------------------
class TestCodeRules(unittest.TestCase):
    def test_python_3_8_and_no_f_string(self):
        source = TOOL.read_text(encoding="utf-8")
        tree = ast.parse(source, feature_version=(3, 8))
        self.assertFalse([n for n in ast.walk(tree) if isinstance(n, ast.JoinedStr)])
        for word in ("subprocess", "input(", "webbrowser", "\u2014"):
            self.assertNotIn(word, source)
        self.assertLess(source.index("sys.dont_write_bytecode = True"), source.index("import cardid"))


if __name__ == "__main__":
    unittest.main()
