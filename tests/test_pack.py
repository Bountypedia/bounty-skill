# -*- coding: utf-8 -*-
"""Offline checks of the pack itself: the nine skills that ship, their frontmatter, the commands the
skill files quote, the words that would tie a skill to one agent, the plugin manifests, the README
(install routes, the update check, the number of tests) and the place of the card index.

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
SHIPPED = ["bounty", "bounty-audit", "bounty-check", "bounty-grade", "bounty-japan", "bounty-net",
           "bounty-promo", "bounty-sealed", "bounty-sell"]
TOOL_SKILLS = ["bounty-check", "bounty-grade", "bounty-japan", "bounty-net"]     # one script each
METHODS = ["bounty-audit", "bounty-promo", "bounty-sealed", "bounty-sell"]       # no script of their own
NEEDS_BOUNTY = ["bounty-check", "bounty-grade", "bounty-japan"] + METHODS        # read its card list or bounty.py
RETIRED = ["bounty-id", "bounty-price", "bounty-cost", "bounty-fake"]            # merged or renamed
ALLOWED_KEYS = {"name", "description", "license", "compatibility"}
ROOT_DOCS = ["README.md", "PRINCIPLES.md", "CREDITS.md", "DISCLAIMER.md", "CHANGELOG.md"]
PYTHON_SENTENCE = "Use python3; if that command does not exist (usual on Windows), use python or py -3."
# Words that tie a skill text to one agent. A skill file must read the same in every agent.
ONE_AGENT_WORDS = ("CLAUDE_", "Claude Code", "slash command", "Codex", "Copilot", "Cursor", "Gemini CLI",
                   "Antigravity", "WebFetch", "WebSearch")
# A slash command: "/name" or "/plugin:name" standing alone (paths such as <skill>/../x or ~/.cache do not match).
SLASH_COMMAND = re.compile(r"(?:^|[\s`(\"'])/[a-z][a-z-]*(?::[a-z-]+)?(?=[\s`)\"',.]|$)", re.M)
# A script quoted in a skill file: python3 (or python, py -3), then the full path in quotes.
QUOTED_SCRIPT = re.compile(r"(?:python3?|py -3)\s+(\"?)([^\s\"]*scripts/[a-z_]+\.py)(\"?)")
FULL_PATH = re.compile(r"^<skill>/((?:\.\./([a-z-]+)/)?scripts/[a-z_]+\.py)$")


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
        if len(keys[key]) >= 2 and keys[key][0] == keys[key][-1] == '"':
            keys[key] = keys[key][1:-1].replace('\\"', '"')
    return keys


def skill_md(name):
    """The SKILL.md of a shipped skill. A missing file is a failure of the test, not an error."""
    path = SKILLS / name / "SKILL.md"
    if not path.is_file():
        raise AssertionError("%s is missing: the nine skills ship in skills/" % path.relative_to(ROOT))
    return path


def skill_text_files():
    for path in sorted(SKILLS.rglob("*")):
        if path.is_file() and path.suffix in (".md", ".py", ".json") and path.name != "cards-index.json":
            yield path


def skill_md_files():
    return sorted(SKILLS.rglob("*.md"))


def plain(text):
    """The text with the backticks of inline code removed, for sentences that may carry them."""
    return text.replace("`", "")


def load_tool(name, relative):
    spec = importlib.util.spec_from_file_location(name, str(ROOT / relative))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def code_blocks(text):
    return re.findall(r"```[a-z]*\n(.*?)```", text, flags=re.S)


def answer_blocks(text):
    return [b for b in code_blocks(text) if b.startswith("THE BOUNTY")]


class Skills(unittest.TestCase):
    def test_nine_skills_ship(self):
        folders = sorted(p.name for p in SKILLS.iterdir() if p.is_dir())
        self.assertEqual(folders, SHIPPED)
        for name in SHIPPED:
            self.assertTrue((SKILLS / name / "SKILL.md").is_file(), name)

    def test_no_upcoming_folder(self):
        self.assertFalse((ROOT / "upcoming").exists(), "the four methods ship in skills/ now")

    def test_frontmatter_follows_the_agent_skills_format(self):
        for name in SHIPPED:
            with self.subTest(skill=name):
                self.check_frontmatter(name)

    def check_frontmatter(self, name):
        keys = frontmatter(skill_md(name))
        self.assertLessEqual(set(keys), ALLOWED_KEYS, name)
        self.assertEqual(keys.get("name"), name)
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
        self.assertEqual(keys.get("license"), "MIT", name)
        description = keys.get("description", "")
        self.assertTrue(40 <= len(description) <= 1024, "%s: %d characters" % (name, len(description)))
        self.assertTrue(description.startswith("One Piece Card Game (OPTCG"),
                        "%s: the description starts with the subject: %s" % (name, description[:60]))
        self.assertIn("Use when", description, name)
        # the upload checks of the chat apps refuse angle brackets in the frontmatter
        self.assertNotRegex(description, r"[<>]", name)
        compatibility = keys.get("compatibility", "")
        self.assertTrue(0 < len(compatibility) <= 500, "%s: %d characters" % (name, len(compatibility)))
        self.assertIn("Python", compatibility, name)
        self.assertNotRegex(compatibility, r"[<>]", name)

    def test_compatibility_names_the_skill_it_needs(self):
        for name in NEEDS_BOUNTY:
            compatibility = frontmatter(skill_md(name)).get("compatibility", "")
            self.assertRegex(compatibility, r"\bbounty\b(?!-)",
                             "%s needs the bounty skill next to it: say so in compatibility" % name)

    def test_skill_files_stay_short(self):
        for name in SHIPPED:
            text = read(skill_md(name))
            self.assertLess(len(text.splitlines()), 500, "%s: keep SKILL.md under 500 lines" % name)

    def test_no_skill_file_names_a_skill_that_does_not_ship(self):
        gone = re.compile(r"bounty-(?:id|price|cost|fake)(?![\w-])")
        for path in skill_text_files():
            found = sorted(set(gone.findall(read(path))))
            self.assertEqual(found, [], "%s names %s" % (path.relative_to(ROOT), found))

    def test_no_word_that_fits_one_agent_only(self):
        for path in skill_md_files():
            text = read(path)
            for word in ONE_AGENT_WORDS:
                self.assertNotIn(word, text, "%s: %s" % (path.relative_to(ROOT), word))
            found = sorted(set(m.group(0).strip() for m in SLASH_COMMAND.finditer(text)))
            self.assertEqual(found, [], "%s: slash command %s" % (path.relative_to(ROOT), found))

    def test_every_skill_says_which_python_to_use(self):
        for name in SHIPPED:
            self.assertIn(PYTHON_SENTENCE, plain(read(skill_md(name))), name)

    def test_quoted_commands_use_the_full_path_and_point_at_real_files(self):
        seen = {}
        for path in skill_md_files():
            folder = path.parent if path.name == "SKILL.md" else path.parent.parent
            for match in QUOTED_SCRIPT.finditer(read(path)):
                where = "%s: %s" % (path.relative_to(ROOT), match.group(0))
                self.assertEqual((match.group(1), match.group(3)), ('"', '"'), "put the path in quotes: " + where)
                full = FULL_PATH.match(match.group(2))
                self.assertTrue(full, "call the script by <skill>/scripts/... or <skill>/../<skill>/scripts/...: "
                                + where)
                sibling = full.group(2)
                if sibling:
                    self.assertIn(sibling, SHIPPED, where)
                self.assertTrue((folder / full.group(1)).resolve().is_file(), where)
                seen[folder.name] = seen.get(folder.name, 0) + 1
        for name in SHIPPED:
            self.assertGreater(seen.get(name, 0), 0, "%s quotes no command" % name)
        self.assertGreater(sum(seen.values()), 30)

    def test_commands_hold_on_one_line(self):
        command = re.compile(r"^\s*(?:python3?|py -3)\s")
        for path in skill_md_files():
            for line in read(path).splitlines():
                if not command.match(line):
                    continue
                where = "%s: %s" % (path.relative_to(ROOT), line.strip()[:90])
                self.assertFalse(line.rstrip().endswith("\\"), "one line, no trailing backslash: " + where)
                self.assertNotRegex(line, r"\s<\s", "no '<' redirect, pass a file with --file or --input: " + where)
                self.assertNotRegex(line, r"\s\|\s", "no pipe: " + where)

    def test_the_root_docs_quote_real_files(self):
        from_root = re.compile(r"python3? (?:-B )?((?:skills/[a-z-]+/scripts|tools)/[a-z_]+\.py)")
        seen = 0
        for doc in ROOT_DOCS + ["tests/README.md"]:
            for relative in from_root.findall(read(ROOT / doc)):
                seen += 1
                self.assertTrue((ROOT / relative).is_file(), "%s quotes %s" % (doc, relative))
        self.assertGreaterEqual(seen, 2)

    def test_no_em_dash_in_the_public_text(self):
        files = [ROOT / doc for doc in ROOT_DOCS] + [ROOT / "tests" / "README.md"] + skill_md_files()
        files += [ROOT / ".claude-plugin" / "plugin.json", ROOT / ".claude-plugin" / "marketplace.json"]
        for path in files:
            self.assertNotIn("\u2014", read(path), str(path.relative_to(ROOT)))


class MainSkillText(unittest.TestCase):
    """The main skill hands the reply to bounty.py: its text holds the rules, the tool prints the block."""

    def setUp(self):
        self.skill = read(SKILLS / "bounty" / "SKILL.md")
        self.deal = read(SKILLS / "bounty" / "references" / "deal-check.md")

    def test_the_one_command(self):
        for tool in ("cardid.py", "prices.py", "links.py", "bounty.py", "updates.py"):
            self.assertTrue((SKILLS / "bounty" / "scripts" / tool).is_file(), tool)
        self.assertIn('"<skill>/scripts/bounty.py"', self.skill)
        marks = ["## Run it", "## The reply", "## Never"]
        places = [self.skill.find(mark) for mark in marks]
        self.assertNotIn(-1, places, marks)
        self.assertEqual(places, sorted(places))
        self.assertLess(len(self.skill.encode("utf-8")), 10000, "keep the main skill file short")
        for note in ("references/deal-check.md", "references/id.md", "references/prices.md"):
            self.assertIn(note, self.skill)
            self.assertTrue((SKILLS / "bounty" / note).is_file(), note)
        for other in TOOL_SKILLS:
            self.assertIn(other, self.skill)
        for label in ("[confirmed]", "[ASSUMED: <why>]", "[not settled]"):
            self.assertIn(label, self.skill)

    def test_one_ban_for_every_site(self):
        ban = [line for line in self.skill.splitlines() if line.startswith("- Never open, fetch, drive or read")]
        self.assertEqual(len(ban), 1)
        for site in ("eBay", "Mercari", "Yahoo! Auctions", "Cardmarket", "TCGplayer", "PriceCharting",
                     "SNKRDUNK", "Yuyu-tei", "Cardrush", "PSA", "CGC", "BGS"):
            self.assertIn(site, ban[0], site)
        # the notes do not reopen what the main file closes
        self.assertNotIn("it may read the one page", self.deal)

    def test_the_stops_and_the_calls_of_the_deal_check(self):
        stop = ("payment outside the platform's protection (PayPal friends and family, bank transfer, "
                "crypto, gift cards)")
        self.assertIn(stop, self.deal)
        self.assertIn("risk score of 50 or above", self.deal)
        self.assertIn("\"no reliable price\"", self.deal)
        for call in ("BUY", "OFFER <X>", "MAX BID <X>", "PASS", "SELL HERE AT <Y>", "HOLD"):
            self.assertIn(call, self.deal, call)

    def test_every_quoted_sale_names_its_currency(self):
        files = skill_md_files() + [ROOT / doc for doc in ROOT_DOCS] + [ROOT / "tests" / "README.md"]
        seen = 0
        for path in files:
            for line in read(path).splitlines():
                if "--sale " in line and re.search(r"--sale \d{4}-\d{2}-\d{2}:", line):
                    seen += 1
                    self.assertIn("--currency", line, "%s: %s" % (path.relative_to(ROOT), line.strip()))
        self.assertGreaterEqual(seen, 1)

    def test_every_block_ends_with_the_closing_line(self):
        blocks = answer_blocks(self.skill) + answer_blocks(self.deal)
        self.assertGreaterEqual(len(blocks), 2)
        for block in blocks:
            self.assertRegex(block, r"(?m)^LINKS +\S")
            self.assertRegex(block, r"(?m)^NEXT +\S")
            self.assertIn("Nothing was bought, bid on, offered or listed.", block)
            self.assertRegex(block, r"Card list of (<date of the index>|\d{4}-\d{2}-\d{2})\.")

    def test_no_rank_of_the_card_list_stands_for_an_art(self):
        for block in answer_blocks(self.skill) + answer_blocks(self.deal):
            self.assertNotRegex(block, r"\((?:Parallel|Reprint)(?: \d)?\)", block[:60])


class MainSkillExamples(unittest.TestCase):
    """Every price, page and address of the worked blocks comes out of the tools."""

    AMOUNT = re.compile(r"(?<![\d.,])(\d{1,3}(?:,\d{3})*\.\d{2}) (?:USD|EUR)\b")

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
        texts = [read(SKILLS / "bounty" / "SKILL.md"), read(SKILLS / "bounty" / "references" / "deal-check.md")]
        cls.examples = [b for text in texts for b in answer_blocks(text) if "<code>" not in b and "OP05-119" in b]

    @classmethod
    def tearDownClass(cls):
        for key, value in cls.env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(str(cls.tmp), ignore_errors=True)

    def test_there_is_a_worked_example(self):
        self.assertGreaterEqual(len(self.examples), 1)

    # The parts of a block that bounty.py prints (the deal check copies them under CARD and PRICES).
    PRICE_PARTS = ("1. THE CARD", "2. THE PRICE", "3. CHEAPEST", "CARD", "PRICES")

    def price_lines(self, block):
        label = None
        for line in block.splitlines():
            if line[:1].strip():
                label = re.split(r"\s{2,}", line, maxsplit=1)[0]
            if label not in self.PRICE_PARTS:
                continue
            text = line.strip()
            if "user-supplied" in text or text.startswith(("JP ", "FX ")):
                continue                                  # sales the user brought back, another tool's lines
            yield line

    def test_the_prices_are_printed_by_the_price_tool(self):
        seen = 0
        for block in self.examples:
            for line in self.price_lines(block):
                for amount in self.AMOUNT.findall(line):
                    seen += 1
                    self.assertIn(amount, self.ladder, "%s is not printed by prices.py: %s" % (amount, line.strip()))
        self.assertGreater(seen, 0)

    def test_the_addresses_are_printed_by_the_links_tool(self):
        printed = set()
        for version in (None, "alternate art", "manga"):
            for lang in ("en", "jp"):
                argv = ["card", "OP05-119", "--json"] + (["--version", version] if version else []) + ["--lang", lang]
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(self.links.main(argv), 0)
                printed.update(link["url"] for link in json.loads(out.getvalue())["links"])
        for block in self.examples:
            part = block.split("\nLINKS", 1)[1].split("\nNEXT", 1)[0]
            urls = re.findall(r"https?://\S+", part)
            self.assertGreater(len(urls), 0)
            for url in urls:
                self.assertIn(url, printed)

    def test_the_pages_are_pages_of_the_card_list(self):
        index = json.loads(read(SKILLS / "bounty" / "data" / "cards-index.json"))
        pages = set()
        for card in index["cards"]:
            if card["c"] == "OP05-119":
                pages.add("https://bountypedia.com/en/one-piece/modern/%s/%s/" % (card["s"], card["g"]))
        for block in self.examples:
            found = re.findall(r"https://bountypedia\.com/\S+", block)
            self.assertGreater(len(found), 0)
            for page in found:
                self.assertIn(page, pages)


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
        self.assertIn("Nine agent skills", self.plugin["description"])
        self.assertIn("any AI agent that reads skills", self.plugin["description"])
        self.assertNotIn("Claude skills", self.plugin["description"])
        self.assertNotIn("claude-skills", self.plugin.get("keywords", []))

    def test_no_pinned_version(self):
        # A version pinned in the manifest keeps every user on the copy they have until the string
        # changes. With no version, each commit of the repository is an update (README, Updates).
        self.assertNotIn("version", self.plugin)
        for entry in self.market["plugins"]:
            self.assertNotIn("version", entry)

    def test_marketplace(self):
        for key in ("name", "owner", "plugins"):
            self.assertTrue(self.market.get(key), key)
        self.assertEqual(len(self.market["plugins"]), 1)
        entry = self.market["plugins"][0]
        self.assertEqual(entry["name"], self.plugin["name"])
        self.assertEqual(entry["source"], "./")
        self.assertEqual(entry["description"], self.plugin["description"])

    def test_the_readme_installs_what_the_manifests_name(self):
        readme = read(ROOT / "README.md")
        self.assertIn("/plugin install %s@%s" % (self.plugin["name"], self.market["name"]), readme)
        self.assertIn("claude plugin update %s@%s" % (self.plugin["name"], self.market["name"]), readme)


class Readme(unittest.TestCase):
    def setUp(self):
        self.text = read(ROOT / "README.md")

    def section(self, heading):
        start = self.text.index(heading + "\n")
        end = self.text.find("\n## ", start + len(heading))
        return self.text[start:] if end == -1 else self.text[start:end]

    def test_it_names_the_nine_skills(self):
        for name in SHIPPED:
            self.assertIn("| `%s` |" % name, self.text, name)
        for name in RETIRED:
            self.assertNotIn(name, self.text)
        for heading in ("## Three things, one request", "## The nine", "## Install", "## Updates",
                        "## What it will not do"):
            self.assertIn(heading, self.text)
        self.assertTrue((ROOT / "CHANGELOG.md").is_file())
        self.assertIn("CHANGELOG.md", self.text)

    def test_it_speaks_to_any_ai(self):
        self.assertIn("Ask your AI:", self.text)
        self.assertIn("\nbounty OP05-119 alternate art, English, raw\n", self.text)
        for words in ("Claude skills", "The five", "five folders", "Coming next"):
            self.assertNotIn(words, self.text)
        self.assertIn("31 rows", self.text)
        self.assertIn("no box breaks", self.text)

    def test_one_route_per_agent(self):
        install = self.section("## Install")
        for route in ("/plugin marketplace add bountypedia/bounty-skill", "gh skill install bountypedia/bounty-skill",
                      "gemini skills install", "~/.agents/skills", "~/.claude/skills", "network_access = true",
                      "DISABLE_TELEMETRY=1"):
            self.assertIn(route, install, route)
        for heading in ("### Claude Code", "### Codex CLI", "### GitHub Copilot CLI", "### Gemini CLI",
                        "### Claude, Gemini and ChatGPT apps", "### By hand", "### What the tools need"):
            self.assertIn(heading, install, heading)

    def test_npx_skills_is_never_an_agent_vendor_command(self):
        # The skills installer is published by Vercel: every block that quotes it follows a sentence
        # that says so, and says it is not a command of the agent's vendor.
        found = 0
        for match in re.finditer(r"```\n(npx skills add [^\n]*)\n```", self.text):
            found += 1
            before = self.text[:match.start()].rsplit("\n\n", 2)[-2:]
            lead = " ".join(before)
            self.assertIn("published by Vercel", lead, match.group(1))
            self.assertIn("it is not a command of", lead, match.group(1))
        self.assertGreaterEqual(found, 1)

    def test_the_archives_come_from_the_build_tool(self):
        apps = self.section("## Install")
        self.assertIn("tools/build_zips.py", apps)
        self.assertTrue((ROOT / "tools" / "build_zips.py").is_file())
        for name in re.findall(r"dist/([a-z-]+)\.zip", self.text):
            self.assertIn(name, SHIPPED)

    def test_the_update_check_is_described_as_the_tool_does_it(self):
        updates = load_tool("bounty_pack_updates", "skills/bounty/scripts/updates.py")
        part = self.section("## Updates")
        self.assertIn(updates.URL, part)
        self.assertIn("User-Agent: %s" % updates.USER_AGENT, part)
        self.assertIn("Timeout %d seconds" % updates.TIMEOUT, part)
        self.assertIn("{:,} bytes".format(updates.MAX_BYTES), part)
        self.assertIn(updates.STATE_FILE, part)
        self.assertIn("%s=0" % updates.ENV_SWITCH, part)
        self.assertIn("once per day", part)
        self.assertIn("--offline", part)
        for value in updates.OFF_VALUES[1:]:
            self.assertIn("`%s`" % value, part)
        for route in ("claude plugin update", "npx skills update", "gh skill update", "git pull", "upload"):
            self.assertIn(route, part, route)

    def test_it_lists_every_host_the_tools_read(self):
        japan = load_tool("bounty_pack_japan", "skills/bounty-japan/scripts/japan.py")
        hosts = set(japan.HOSTS_READ) | {"tcgcsv.com", "downloads.s3.cardmarket.com", "www.ecb.europa.eu",
                                         "bountypedia.com"}
        need = self.section("### What the tools need")
        for host in sorted(hosts):
            self.assertIn(host, need, host)
        self.assertIn("BOUNTY_CACHE", need)
        self.assertIn(PYTHON_SENTENCE, plain(need))

    def test_the_status_line(self):
        self.assertIn("**Status: local prototype of 21 December 2026. Not published.**", self.text)

    def test_the_number_of_tests_is_the_real_one(self):
        stated = re.search(r"with ([\d,]+) offline tests", self.text)
        self.assertTrue(stated, "the README states how many offline tests run")
        real = unittest.TestLoader().discover(str(ROOT / "tests")).countTestCases()
        self.assertEqual(int(stated.group(1).replace(",", "")), real)


class Changelog(unittest.TestCase):
    def test_the_version_2_entry(self):
        text = read(ROOT / "CHANGELOG.md")
        self.assertIn("## 2026-12-21, version 2", text)
        entry = text.split("## 2026-12-21, version 2", 1)[1].split("\n## ", 1)[0]
        for words in ("bounty.py", "updates.py", "build_zips.py", "Nine skills", "BOUNTY_UPDATE_CHECK=0"):
            self.assertIn(words, entry, words)
        for name in METHODS:
            self.assertIn(name, entry, name)


if __name__ == "__main__":
    unittest.main()
