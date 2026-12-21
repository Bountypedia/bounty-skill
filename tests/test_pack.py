# -*- coding: utf-8 -*-
"""Offline checks of the pack itself: the skills that ship, their frontmatter, the commands the
skill files quote, the plugin manifests and the place of the card index.

Run from the repo root:
    python -m unittest discover -s tests -p "test_pack.py" -v
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True  # keep the skill folders clean

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
SHIPPED = ["bounty", "bounty-check", "bounty-grade", "bounty-japan", "bounty-net"]
PARKED = ["bounty-audit", "bounty-promo", "bounty-sealed", "bounty-sell"]      # in upcoming/
RETIRED = ["bounty-id", "bounty-price", "bounty-cost", "bounty-fake"]          # merged or renamed
ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
ROOT_DOCS = ["README.md", "PRINCIPLES.md", "CREDITS.md", "DISCLAIMER.md", "CHANGELOG.md"]


def read(path):
    return path.read_text(encoding="utf-8")


def frontmatter(path):
    """Top-level keys of the YAML frontmatter, each with its text folded on one line."""
    text = read(path)
    if not text.startswith("---\n") or "\n---\n" not in text:
        raise AssertionError("%s needs YAML frontmatter" % path)
    keys, current = {}, None
    for line in text.split("\n---\n", 1)[0][4:].splitlines():
        match = re.match(r"^([A-Za-z-]+):\s*(.*)$", line)
        if match:
            current = match.group(1)
            keys[current] = match.group(2).strip()
        elif current and line.startswith(" "):
            keys[current] = (keys[current] + " " + line.strip()).strip()
    for key in keys:
        keys[key] = re.sub(r"^[>|][+-]?\s*", "", keys[key])
    return keys


def skill_text_files():
    for path in sorted(SKILLS.rglob("*")):
        if path.is_file() and path.suffix in (".md", ".py", ".json") and path.name != "cards-index.json":
            yield path


class Skills(unittest.TestCase):
    def test_five_skills_ship(self):
        folders = sorted(p.name for p in SKILLS.iterdir() if p.is_dir())
        self.assertEqual(folders, SHIPPED)
        for name in SHIPPED:
            self.assertTrue((SKILLS / name / "SKILL.md").is_file(), name)

    def test_parked_skills_do_not_ship(self):
        for name in PARKED:
            self.assertTrue((ROOT / "upcoming" / name / "SKILL.md").is_file(), name)
            self.assertFalse((SKILLS / name).exists(), name)

    def test_frontmatter_follows_the_agent_skills_format(self):
        for name in SHIPPED:
            keys = frontmatter(SKILLS / name / "SKILL.md")
            self.assertLessEqual(set(keys), ALLOWED_KEYS, name)
            self.assertEqual(keys.get("name"), name)
            self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertLessEqual(len(name), 64)
            description = keys.get("description", "")
            self.assertTrue(40 <= len(description) <= 1024, "%s: %d characters" % (name, len(description)))
            self.assertIn("One Piece", description, name)
            self.assertLessEqual(len(keys.get("compatibility", "")), 500, name)

    def test_no_skill_file_names_a_skill_that_does_not_ship(self):
        gone = re.compile(r"bounty-(?:id|price|cost|fake|sell|sealed|promo|audit)(?![\w-])")
        for path in skill_text_files():
            found = sorted(set(gone.findall(read(path))))
            self.assertEqual(found, [], "%s names %s" % (path.relative_to(ROOT), found))

    def test_quoted_commands_point_at_real_files(self):
        quoted = re.compile(r"python3? ((?:\.\./[a-z-]+/)?scripts/[a-z_]+\.py)")
        seen = 0
        for name in SHIPPED:
            folder = SKILLS / name
            for path in [folder / "SKILL.md"] + sorted((folder / "references").glob("*.md")):
                for relative in quoted.findall(read(path)):
                    seen += 1
                    self.assertTrue((folder / relative).resolve().is_file(),
                                    "%s quotes %s" % (path.relative_to(ROOT), relative))
        self.assertGreater(seen, 40)
        from_root = re.compile(r"python3? (skills/[a-z-]+/scripts/[a-z_]+\.py)")
        for doc in ROOT_DOCS + ["tests/README.md"]:
            for relative in from_root.findall(read(ROOT / doc)):
                self.assertTrue((ROOT / relative).is_file(), "%s quotes %s" % (doc, relative))

    def test_the_main_skill_is_the_three_actions(self):
        text = read(SKILLS / "bounty" / "SKILL.md")
        marks = ["## Which action for which request", "## Settling the card", "## 1. Find the card",
                 "## 2. Find the real price", "## 3. Find the cheapest listing", "## The answer",
                 "## The deal check", "## Rules for every number", "## Never"]
        places = [text.find(mark) for mark in marks]
        self.assertNotIn(-1, places, marks)
        self.assertEqual(places, sorted(places))
        for note in ("references/id.md", "references/prices.md", "references/deal-check.md"):
            self.assertIn(note, text)
            self.assertTrue((SKILLS / "bounty" / note).is_file(), note)
        for tool in ("cardid.py", "prices.py", "links.py", "bounty.py", "updates.py"):
            self.assertTrue((SKILLS / "bounty" / "scripts" / tool).is_file(), tool)
        # 17,292 bytes before the second round of tests with fresh agents, which found rules
        # missing (pages and printings, the four calls of comps, the phrases for a missing number).
        self.assertLess(len(text.encode("utf-8")), 19500, "keep the main skill file short")
        for label in ("[confirmed", "ASSUMED: <why>", "not settled]", "Card list of <date of the index>"):
            self.assertIn(label, text)
        for other in SHIPPED[1:]:
            self.assertIn(other, text)

    def test_no_em_dash_in_the_public_text(self):
        files = [ROOT / doc for doc in ROOT_DOCS] + [ROOT / "tests" / "README.md"]
        files += [p for p in SKILLS.rglob("*.md")] + [p for p in (ROOT / "upcoming").rglob("*.md")]
        for path in files:
            self.assertNotIn("\u2014", read(path), str(path.relative_to(ROOT)))


def load_tool(name, relative):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / relative))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def code_blocks(text):
    return re.findall(r"```[a-z]*\n(.*?)```", text, flags=re.S)


class MainSkillText(unittest.TestCase):
    """The text of the main skill says what the tools do, in the words the tools use."""

    def setUp(self):
        self.skill = read(SKILLS / "bounty" / "SKILL.md")
        self.deal = read(SKILLS / "bounty" / "references" / "deal-check.md")
        self.links_source = read(SKILLS / "bounty" / "scripts" / "links.py")

    def test_no_word_that_fits_one_ai_only(self):
        for path in sorted(SKILLS.rglob("*.md")):
            text = read(path)
            for word in ("CLAUDE_SKILL_DIR", "Claude Code", "slash command"):
                self.assertNotIn(word, text, "%s: %s" % (path.relative_to(ROOT), word))

    def test_every_quoted_comps_command_names_its_currency(self):
        files = sorted(SKILLS.rglob("*.md")) + [ROOT / doc for doc in ROOT_DOCS]
        files += [ROOT / "tests" / "README.md"] + sorted((ROOT / "article").glob("*.html"))
        seen = 0
        for path in files:
            for line in read(path).splitlines():
                if "links.py comps" in line and "--sale" in line:
                    seen += 1
                    self.assertIn("--currency", line, "%s: %s" % (path.relative_to(ROOT), line.strip()))
        self.assertGreaterEqual(seen, 2)

    def test_the_four_calls_are_the_calls_of_the_tool(self):
        for call in ("thin market, no price", "check first", "dates missing, no price yet"):
            self.assertIn("CALL: %s" % call, self.links_source, call)
            self.assertIn("`%s`" % call, self.skill, call)
        self.assertIn("CALL: usable", self.links_source)
        self.assertIn("`usable`", self.skill)

    def test_one_ban_for_every_site(self):
        ban = [line for line in self.skill.splitlines() if line.startswith("- Never open, fetch, drive or read")]
        self.assertEqual(len(ban), 1)
        for site in ("eBay", "Mercari", "Yahoo! Auctions", "Cardmarket", "TCGplayer", "PriceCharting",
                     "SNKRDUNK", "Yuyu-tei", "Cardrush", "PSA", "CGC", "BGS"):
            self.assertIn(site, ban[0], site)
        # the notes do not reopen what the main file closes
        self.assertNotIn("it may read the one page", self.deal)
        self.assertIn("You do not open, fetch, drive or read the page yourself, on any site", self.deal)

    def test_the_stops_are_the_same_in_both_files(self):
        stop = ("payment outside the platform's protection (PayPal friends and family, bank transfer, "
                "crypto, gift cards)")
        for text in (self.skill, self.deal):
            self.assertIn(stop, text)
            self.assertIn("risk score of 50 or above", text)
            self.assertIn("\"no reliable price\"", text)
        for call in ("BUY", "OFFER <X>", "MAX BID <X>", "PASS", "SELL HERE AT <Y>", "HOLD"):
            self.assertIn(call, self.skill, call)
            self.assertIn(call, self.deal, call)

    def test_both_blocks_carry_the_links_and_the_next_step(self):
        blocks = code_blocks(self.skill) + code_blocks(self.deal)
        answers = [b for b in blocks if b.startswith("THE BOUNTY")]
        self.assertEqual(len(answers), 4)                 # a template and an example in each file
        for block in answers:
            self.assertRegex(block, r"(?m)^LINKS +\S")
            self.assertRegex(block, r"(?m)^NEXT +\S")
            self.assertIn("Nothing was bought, bid on, offered or listed.", block)
            self.assertRegex(block, r"Card list of (<date of the index>|\d{4}-\d{2}-\d{2})\.")
        for text in (self.skill, self.deal):
            self.assertIn("Pages to compare", text)

    def test_no_rank_of_the_card_list_stands_for_an_art(self):
        for block in code_blocks(self.skill) + code_blocks(self.deal):
            if block.startswith("THE BOUNTY"):
                self.assertNotRegex(block, r"\((?:Parallel|Reprint)(?: \d)?\)", block[:60])


class MainSkillExamples(unittest.TestCase):
    """Every number, page and address of the two worked examples comes out of the tools."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="bounty-pack-test-"))
        (cls.tmp / "price").mkdir()
        for path in (ROOT / "tests" / "fixtures" / "price").iterdir():
            if path.is_file() and path.name != "ABOUT.txt":
                shutil.copy(str(path), str(cls.tmp / "price" / path.name))
        cls.env = {key: os.environ.get(key) for key in ("BOUNTY_CACHE", "BOUNTY_DATA_DIR", "BOUNTY_TODAY")}
        os.environ["BOUNTY_CACHE"] = str(cls.tmp)
        os.environ.pop("BOUNTY_DATA_DIR", None)           # the card list that ships
        os.environ["BOUNTY_TODAY"] = "2026-12-21"
        prices = load_tool("bounty_pack_prices", "skills/bounty/scripts/prices.py")
        cls.links = load_tool("bounty_pack_links", "skills/bounty/scripts/links.py")
        code, cls.ladder = prices.run(["card", "OP05-119", "--offline"])
        assert code == 0, cls.ladder
        cls.skill = read(SKILLS / "bounty" / "SKILL.md")
        cls.deal = read(SKILLS / "bounty" / "references" / "deal-check.md")
        cls.examples = [b for b in code_blocks(cls.skill) + code_blocks(cls.deal)
                        if b.startswith("THE BOUNTY") and "<code>" not in b]

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(str(cls.tmp), ignore_errors=True)

    def test_there_are_two_examples(self):
        self.assertEqual(len(self.examples), 2)

    def test_the_prices_are_printed_by_the_price_tool(self):
        for block in self.examples:
            for amount in ("140.54", "123.94", "155.89", "168.61", "159.34", "198.01"):
                self.assertIn(amount, block)
                self.assertIn(amount, self.ladder, amount)
        self.assertIn("8,500.00", self.examples[1])
        self.assertIn("8,500.00", self.ladder)
        for words in ("paired by rank", "no recent sales", "few copies listed", "moving or thin market",
                      "THE LADDER"):
            self.assertIn(words, self.ladder, words)
            self.assertIn(words, self.skill, words)

    def test_the_addresses_are_printed_by_the_links_tool(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.links.main(["card", "OP05-119", "--version", "alternate art", "--lang", "en", "--json"])
        self.assertEqual(code, 0)
        sold = [(link["site"], link["url"]) for link in json.loads(out.getvalue())["links"]
                if link["group"] == "sold"]
        self.assertEqual(len(sold), 3)
        for block in self.examples:
            for site, url in sold:
                self.assertIn("%s: %s" % (site, url), block)

    def test_the_pages_are_pages_of_the_card_list(self):
        index = json.loads(read(SKILLS / "bounty" / "data" / "cards-index.json"))
        pages = set()
        for card in index["cards"]:
            if card["c"] == "OP05-119":
                pages.add("https://bountypedia.com/en/one-piece/modern/%s/%s/" % (card["s"], card["g"]))
        op05 = sorted(page for page in pages if "/optcg/op-05/" in page)
        self.assertEqual(len(op05), 3)
        found = re.findall(r"https://bountypedia\.com/\S+", self.examples[0])
        self.assertEqual(found, ["https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/"])
        self.assertIn(found[0], pages)
        # nobody compared a picture in the second example: every page of the set, never one
        self.assertEqual(sorted(re.findall(r"https://bountypedia\.com/\S+", self.examples[1])), op05)

    def test_the_arithmetic_of_the_examples(self):
        from decimal import Decimal
        market, low = Decimal("140.54"), Decimal("123.94")
        self.assertEqual(round((market - low) / market * 100), 12)
        self.assertIn("12% under the 140.54 USD of part 2", self.examples[0])
        item, shipping = Decimal("165.00"), Decimal("5.00")
        self.assertIn("ALL-IN    %s USD" % (item + shipping), self.examples[1])
        self.assertIn("VERDICT     OFFER %s USD" % (market - shipping), self.examples[1])
        self.assertLess((item - (market - shipping)) / item, Decimal("0.25"))     # an offer, not a pass


class CardIndex(unittest.TestCase):
    def test_it_ships_inside_the_main_skill(self):
        path = SKILLS / "bounty" / "data" / "cards-index.json"
        self.assertTrue(path.is_file())
        self.assertFalse((ROOT / "data").exists(), "the index no longer lives at the root of the pack")
        with path.open("r", encoding="utf-8") as handle:
            index = json.load(handle)
        self.assertRegex(index["generated"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertGreater(len(index["cards"]), 13000)
        self.assertEqual(index["counts"]["cards"], len(index["cards"]))


class Manifests(unittest.TestCase):
    def setUp(self):
        self.plugin = json.loads(read(ROOT / ".claude-plugin" / "plugin.json"))
        self.market = json.loads(read(ROOT / ".claude-plugin" / "marketplace.json"))

    def test_plugin(self):
        for key in ("name", "description", "author", "license"):
            self.assertTrue(self.plugin.get(key), key)
        self.assertIn("5 Claude skills", self.plugin["description"])
        self.assertNotIn("\u2014", self.plugin["description"])

    def test_no_pinned_version(self):
        # A version pinned in the manifest keeps every user on the copy they have until the string
        # changes. With no version, each commit of the repository is an update (README, Updates).
        self.assertNotIn("version", self.plugin)
        for entry in self.market["plugins"]:
            self.assertNotIn("version", entry)

    def test_marketplace(self):
        self.assertEqual(len(self.market["plugins"]), 1)
        entry = self.market["plugins"][0]
        self.assertEqual(entry["name"], self.plugin["name"])
        self.assertEqual(entry["source"], "./")
        self.assertEqual(entry["description"], self.plugin["description"])


class Readme(unittest.TestCase):
    def setUp(self):
        self.text = read(ROOT / "README.md")

    def test_it_names_the_skills_that_ship(self):
        for name in SHIPPED:
            self.assertIn("`/%s`" % name, self.text)
        for name in RETIRED:
            self.assertNotIn(name, self.text)
        for heading in ("## Three things, one command", "## Install", "## The five", "## Updates",
                        "## What it will not do"):
            self.assertIn(heading, self.text)
        self.assertTrue((ROOT / "CHANGELOG.md").is_file())
        self.assertIn("CHANGELOG.md", self.text)

    def test_the_number_of_tests_is_the_real_one(self):
        stated = re.search(r"with ([\d,]+) offline tests", self.text)
        self.assertTrue(stated, "the README states how many offline tests run")
        real = unittest.TestLoader().discover(str(ROOT / "tests")).countTestCases()
        self.assertEqual(int(stated.group(1).replace(",", "")), real)


if __name__ == "__main__":
    unittest.main()
