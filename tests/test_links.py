# -*- coding: utf-8 -*-
"""Offline tests for skills/bounty/scripts/links.py.

Run from the repo root:
    python -m unittest discover -s tests -p "test_links.py" -v

The tool makes no network request, so the tests need none either. The card list used here is
the cut-down fixture of the identifier (tests/fixtures/id/cards-index.json, 64 cards). One
class reads the real card list, to check that every code it holds is accepted.
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "bounty" / "scripts"
SCRIPT = SCRIPTS / "links.py"
INDEX_DIR = Path(__file__).resolve().parent / "fixtures" / "id"
REAL_INDEX = ROOT / "skills" / "bounty" / "data" / "cards-index.json"
GRADERS_FILE = ROOT / "skills" / "bounty-check" / "references" / "graders.json"

sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("bounty_links_tool", str(SCRIPT))
links = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(links)

TODAY = dt.date(2026, 12, 21)
D = Decimal
AGENT_NEVER_OPENS = ("eBay", "Mercari", "Yahoo")


def day(text):
    return dt.date.fromisoformat(text)


class Base(unittest.TestCase):
    ENV = {"BOUNTY_DATA_DIR": str(INDEX_DIR), "BOUNTY_TODAY": TODAY.isoformat()}

    def setUp(self):
        self._env = {key: os.environ.get(key) for key in self.ENV}
        os.environ.update(self.ENV)

    def tearDown(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = links.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def run_json(self, *argv):
        code, out, err = self.run_cli(*(list(argv) + ["--json"]))
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def refused(self, *argv):
        """A refusal is exit code 2, one line on stderr, nothing on stdout, no traceback."""
        code, out, err = self.run_cli(*argv)
        self.assertEqual(code, 2, (argv, out, err))
        self.assertEqual(out, "")
        self.assertNotIn("Traceback", err)
        return err.strip()

    def query(self, url):
        return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}


class Addresses(Base):
    def by_site(self, code="OP05-119", **kwargs):
        return {entry["site"]: entry for entry in links.build_links(code, **kwargs)}

    def test_every_link_says_what_it_shows_who_opens_it_and_where_it_applies(self):
        built = links.build_links("OP05-119", version="manga", grade="PSA 10", lang="jp")
        self.assertEqual(len(built), 13)
        for entry in built:
            for key in ("group", "site", "shows", "kind", "url", "how", "bring_back", "address"):
                self.assertTrue(entry[key], (entry["site"], key))
            self.assertIn(entry["kind"], ("sold", "asking", "certificate"))
            self.assertIn(entry["cards"], ("jp", "en", "both", "any"))
            self.assertIn(entry["eras"], ("modern", "all"))
            self.assertTrue(entry["url"].startswith("https://"), entry["url"])

    def test_the_agent_never_opens_ebay_mercari_or_yahoo(self):
        for entry in links.build_links("OP05-119", lang="jp"):
            if entry["site"].startswith(AGENT_NEVER_OPENS):
                self.assertEqual(entry["how"], links.YOU_ONLY, entry["site"])
                self.assertIn("the agent never opens it", entry["how"])
            else:
                self.assertNotEqual(entry["how"], links.YOU_ONLY, entry["site"])

    def test_ebay_sold_search_is_a_sold_search_newest_first(self):
        sold = self.by_site(version="manga", grade="PSA 10", lang="jp")["eBay, sold listings"]
        query = self.query(sold["url"])
        self.assertEqual(query["_nkw"], "OP05-119 manga PSA 10 japanese")
        self.assertEqual((query["LH_Sold"], query["LH_Complete"], query["_sop"]), ("1", "1", "13"))
        self.assertEqual(sold["kind"], "sold")

    def test_cheapest_listings_are_sorted_lowest_first_and_never_called_sales(self):
        sites = self.by_site(version="manga", lang="jp")
        ebay = sites["eBay, for sale now, lowest price first"]
        self.assertEqual(self.query(ebay["url"])["_sop"], "15")
        self.assertNotIn("LH_Sold", ebay["url"])
        self.assertIn("not sales", ebay["shows"])
        mercari = self.query(sites["Mercari Japan, for sale now, lowest price first"]["url"])
        self.assertEqual((mercari["status"], mercari["sort"], mercari["order"]),
                         ("on_sale", "price", "asc"))
        yahoo = self.query(sites["Yahoo! Auctions Japan, running auctions, lowest price first"]["url"])
        self.assertEqual((yahoo["s1"], yahoo["o1"]), ("cbids", "a"))
        for site, entry in sites.items():
            if "for sale now" in site or "running auctions" in site or "shop" in site:
                self.assertEqual(entry["kind"], "asking", site)

    def test_sold_pages_of_japan(self):
        sites = self.by_site(version="manga", grade="PSA 10", lang="jp")
        mercari = self.query(sites["Mercari Japan, sold items"]["url"])
        self.assertEqual(mercari["status"], "sold_out")
        self.assertEqual(mercari["keyword"], "OP05-119 コミパラ PSA10")
        yahoo = sites["Yahoo! Auctions Japan, closed auctions"]["url"]
        self.assertIn("/closedsearch/closedsearch", yahoo)
        self.assertEqual(self.query(yahoo)["p"], "OP05-119 コミパラ PSA10")

    def test_version_and_grade_go_to_the_marketplace_searches_only(self):
        sites = self.by_site(version="manga", grade="PSA 10", lang="jp")
        for site, entry in sites.items():
            carries = "manga" in entry["url"] or "%E3%82%B3%E3%83%9F" in entry["url"]
            self.assertEqual(carries, site.startswith(AGENT_NEVER_OPENS), site)

    def test_version_words_as_japanese_sellers_write_them(self):
        table = {
            "manga": "コミパラ", "Manga": "コミパラ", "comic parallel": "コミパラ",
            "alt art": "パラレル", "alternate art": "パラレル", "parallel": "パラレル",
            "alternate art parallel": "パラレル", "super parallel": "スーパーパラレル",
            "SP": "SP", "sp": "SP", "treasure rare": "TR", "promo": "プロモ",
            "serial 001/500": "シリアル 001/500", "parallel serial": "パラレル シリアル",
            "Treasure Cup promo": "Treasure Cup プロモ", "sealed": "未開封",
            # whole words only: a word that merely contains a known one is kept as typed
            "non-parallel": "non-parallel", "spring": "spring", "comic con promo": "comic con プロモ",
            "box topper": "box topper", "SP Gold": "SP Gold", "": "",
        }
        for typed, expected in table.items():
            self.assertEqual(links.jp_version(typed), expected, typed)

    def test_checked_addresses_are_the_four_read_on_the_stated_day(self):
        built = links.build_links("OP05-119", lang="jp")
        checked = sorted(e["site"] for e in built if e["address"] == links.CHECKED)
        self.assertEqual(checked, ["Cardrush (Japan, shop)", "SNKRDUNK (Japan), English site",
                                   "SNKRDUNK (Japan), Japanese site", "Yuyu-tei (Japan, shop)"])
        self.assertIn(links.PATTERNS_CHECKED, links.CHECKED)
        for entry in built:
            self.assertEqual(links.address_tag(entry),
                             "[address checked]" if entry["site"] in checked
                             else "[address not checked]")

    def test_exact_product_pages_replace_or_join_the_searches(self):
        page = "https://www.tcgplayer.com/product/527024/one-piece-card-game-op05-monkeydluffy-119"
        sites = self.by_site(lang="en", tcgplayer_url=page, cardmarket_id="735301")
        self.assertEqual(sites["TCGplayer, product page"]["url"], page)
        self.assertNotIn("TCGplayer, search", sites)
        self.assertEqual(self.query(sites["Cardmarket, product page"]["url"])["idProduct"], "735301")
        self.assertIn("Cardmarket, search", sites)

    def test_pricecharting_search_is_a_price_search(self):
        entry = self.by_site(version="manga", grade="PSA 10", lang="jp")["PriceCharting"]
        self.assertTrue(entry["url"].startswith("https://www.pricecharting.com/search-products?"))
        query = self.query(entry["url"])
        self.assertEqual(query, {"q": "OP05-119 one piece", "type": "prices"})
        self.assertEqual(entry["kind"], "sold")

    def test_yuyutei_points_to_the_japan_tool_only_for_a_code_it_reads(self):
        modern = self.by_site(lang="jp")["Yuyu-tei (Japan, shop)"]
        self.assertIn("the Japan tool (bounty-japan) already reads this shop", modern["how"])
        self.assertTrue(modern["bring_back"].startswith("nothing: use bounty-japan"))
        for code, era in (("C-A2", "vintage"), ("11", "vintage"), ("P-001", "vintage"),
                          ("ZZ99-999", None)):
            entry = self.by_site(code, lang="jp", era=era)["Yuyu-tei (Japan, shop)"]
            self.assertEqual(entry["how"], links.YOU, code)
            self.assertNotIn("bounty-japan", entry["how"] + entry["bring_back"], code)
            self.assertEqual(entry["bring_back"],
                             "price and stock of your exact version, if the shop lists it", code)

    def test_the_codes_the_japan_tool_reads(self):
        for code in ("OP05-119", "op05-119", "OP05119", "ST13-003", "EB01-006", "PRB01-001",
                     "P-045", "P045", "OP05_119"):
            self.assertTrue(links.japan_tool_reads(code), code)
            self.assertTrue(links.japan_tool_reads(code, "modern"), code)
            self.assertFalse(links.japan_tool_reads(code, "vintage"), code)
        for code in ("C-A2", "11", "ZZ99-999", "OP05-119-P1", "P-1", ""):
            self.assertFalse(links.japan_tool_reads(code), code)

    def test_where_each_site_applies(self):
        sites = self.by_site(lang="jp")
        self.assertEqual({s for s, e in sites.items() if e["cards"] == "any"},
                         {"eBay, sold listings", "eBay, for sale now, lowest price first"})
        self.assertEqual({s for s, e in sites.items() if e["cards"] == "en"}, {"TCGplayer, search"})
        self.assertEqual({s for s, e in sites.items() if e["cards"] == "both"},
                         {"PriceCharting", "Cardmarket, search"})
        self.assertEqual({s for s, e in sites.items() if e["eras"] == "all"},
                         {s for s in sites if s.startswith(AGENT_NEVER_OPENS)})


class Certificates(Base):
    def test_psa_number_is_in_the_address(self):
        entry = links.cert_link("psa", "8765 4321")
        self.assertEqual(entry["url"], "https://www.psacard.com/cert/87654321")
        self.assertEqual((entry["kind"], entry["group"], entry["cards"], entry["eras"]),
                         ("certificate", "grading", "any", "all"))
        self.assertEqual(links.address_tag(entry), "[address not checked]")

    def test_other_graders_get_the_lookup_page_and_the_number_to_type(self):
        for grader, page in (("cgc", "https://www.cgccards.com/certlookup/"),
                             ("CGC", "https://www.cgccards.com/certlookup/"),
                             ("csg", "https://www.cgccards.com/certlookup/"),
                             ("bgs", "https://www.beckett.com/grading/card-lookup"),
                             ("beckett", "https://www.beckett.com/grading/card-lookup"),
                             ("BVG", "https://www.beckett.com/grading/card-lookup")):
            entry = links.cert_link(grader, "0012345678")
            self.assertEqual(entry["url"], page, grader)
            self.assertNotIn("0012345678", entry["url"])
            self.assertIn("type the number 0012345678", entry["how"])
            self.assertEqual(entry["address"], links.LOOKUP_ONLY)

    def test_a_number_that_cannot_be_one_is_refused(self):
        for grader, cert, words in (("psa", "ABCD1234", "digits only"), ("psa", "12", "4 to 20"),
                                    ("psa", "1" * 21, "4 to 20"), ("psa", "12 34;rm", "4 to 20"),
                                    ("sgc", "1234567", "psa, cgc and bgs"),
                                    ("tag", "A1234567", "psa, cgc and bgs")):
            with self.assertRaises(links.ToolError) as caught:
                links.cert_link(grader, cert)
            self.assertIn(words, str(caught.exception), (grader, cert))

    def test_an_unusual_length_is_said_and_not_refused(self):
        self.assertIn("does not look like a usual PSA number",
                      links.cert_link("psa", "12345")["bring_back"])
        self.assertNotIn("does not look like", links.cert_link("psa", "12345678")["bring_back"])

    def test_the_table_agrees_with_the_one_of_bounty_check(self):
        graders = json.loads(GRADERS_FILE.read_text(encoding="utf-8"))["graders"]
        for key, info in links.GRADERS.items():
            self.assertEqual(info["pattern"], graders[key]["cert_pattern"], key)
            self.assertEqual(info["template"], graders[key]["url_template"], key)
            self.assertEqual(info["lookup"], graders[key]["lookup_page"], key)
        for alias, key in links.GRADER_ALIASES.items():
            self.assertIn(alias, graders[key]["aliases"], alias)

    def test_command_line(self):
        code, out, _ = self.run_cli("card", "OP05-119", "--lang", "en", "--cert", "0012345678",
                                    "--grader", "cgc")
        self.assertEqual(code, 0)
        self.assertIn("THE SLAB: the grader's own record.", out)
        self.assertIn("https://www.cgccards.com/certlookup/", out)
        self.assertIn("ABCD1234", self.refused("card", "OP05-119", "--cert", "ABCD1234"))

    def test_a_grader_without_a_number_is_said_in_one_line(self):
        line = ("! --grader psa without --cert: no lookup page is listed. Read the certificate "
                "number on the slab label and run again with --cert <number>.")
        code, out, err = self.run_cli("card", "OP05-119", "--lang", "jp", "--grader", "psa")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.count(line), 1)
        self.assertNotIn("THE SLAB", out)
        data = self.run_json("card", "OP05-119", "--lang", "jp", "--grader", "Beckett")
        self.assertIn(line.replace("psa", "bgs"), data["warnings"])
        self.assertFalse(any(link["group"] == "grading" for link in data["links"]))
        self.assertIn("psa, cgc and bgs", self.refused("card", "OP05-119", "--grader", "sgc"))
        for argv in (("--cert", "12345678"), ("--cert", "12345678", "--grader", "psa"), ()):
            out = self.run_cli("card", "OP05-119", "--lang", "jp", *argv)[1]
            self.assertNotIn("without --cert", out, argv)
        self.assertIn("https://www.psacard.com/cert/12345678",
                      self.run_cli("card", "OP05-119", "--cert", "12345678")[1])


class Codes(Base):
    def test_a_modern_code_with_its_versions(self):
        for typed in ("OP05-119", "op05-119", " ｏｐ０５－１１９ ", "OP05–119", "op05 119", "OP05119"):
            card = links.resolve(typed)
            self.assertEqual(card["code"], "OP05-119", typed)
            self.assertEqual((card["versions"], card["different_cards"], card["era"]),
                             (10, 1, "modern"), typed)
            self.assertIsNone(card["selected"])
            self.assertIsNone(card["problem"])

    def test_a_version_as_cardid_names_it_or_its_page_address(self):
        for typed, slug in (("op05-119-p1", "op05-119-p1"), ("OP05-119_p2", "op05-119-p2"),
                            ("https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/",
                             "op05-119-p1")):
            card = links.resolve(typed)
            self.assertEqual(card["code"], "OP05-119", typed)
            self.assertEqual(card["selected"]["slug"], slug, typed)
            self.assertEqual(len(card["cards"]), 10)
        rows = links.page_rows(links.resolve("op05-119-p1"))
        self.assertEqual([r for r in rows if r.startswith("  >")][0].split(" | ")[0], "  > op05-119-p1")

    def test_a_card_from_before_2022(self):
        card = links.resolve("C-A2")
        self.assertEqual((card["code"], card["era"], card["versions"]), ("C-A2", "vintage", 1))
        self.assertEqual(card["focus"]["name"], "Zoro")
        self.assertEqual(card["focus"]["line"], "hyper-battle")

    def test_a_short_code_shared_by_several_cards(self):
        card = links.resolve("11")
        self.assertEqual((card["different_cards"], card["era"]), (5, "vintage"))
        self.assertIsNone(card["focus"])
        address = "https://bountypedia.com/en/one-piece/vintage/carddass-masters/series-1/11/"
        one = links.resolve(address)
        self.assertEqual(one["focus"]["url"], address)
        self.assertEqual(one["focus"]["line_name"], "Carddass Masters")

    def test_a_code_the_list_does_not_hold_is_kept_and_flagged(self):
        card = links.resolve("zz99-999")
        self.assertEqual((card["code"], card["cards"], card["era"]), ("ZZ99-999", [], None))
        lines = links.card_warnings(card, None, "en")
        self.assertIn("ZZ99-999 is not in the Bountypedia card index", lines[0])

    def test_a_price_a_title_or_noise_is_not_a_code(self):
        for typed in ("$120", "16200", "12.50", "1,200", "120 USD", "¥23000", "9800円",
                      "OP05-119 manga", "OP05-119 Monkey D Luffy alternate art PSA 10",
                      "x" * 25, "ZZ99/999!", "ZZ99;rm -rf", "", "   ", "---", "y" * 201):
            with self.assertRaises(links.ToolError, msg=typed):
                links.resolve(typed)

    def test_page_language(self):
        card = links.resolve("OP05-119", page_lang="fr")
        self.assertTrue(all("/fr/one-piece/" in c["url"] for c in card["cards"]))

    def test_more_pages_than_the_limit(self):
        rows = links.page_rows(links.resolve("OP05-119"), limit=3)
        self.assertEqual(len(rows), 4)
        self.assertIn("... and 7 more: cardid.py code OP05-119 lists them all", rows[-1])

    def test_pages_carry_the_name_only_when_cards_differ(self):
        self.assertNotIn("Monkey.D.Luffy", "\n".join(links.page_rows(links.resolve("OP05-119"))))
        self.assertIn(" | Brook | ", "\n".join(links.page_rows(links.resolve("11"))))


class CardList(Base):
    """A missing, damaged or undated card list is said in one line: no traceback, no silence."""
    NO_DATE = object()

    def good(self, generated):
        """A one-card list, with the given 'generated' value or without the key."""
        data = {"lines": {"optcg": {"name": "One Piece Card Game", "era": "modern"}}, "sets": {},
                "cards": [{"c": "OP05-119", "n": "Luffy", "s": "optcg/op-05", "g": "op05-119"}]}
        if generated is not self.NO_DATE:
            data["generated"] = generated
        return json.dumps(data)

    def setUp(self):
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(prefix="bounty-links-"))
        os.environ["BOUNTY_DATA_DIR"] = str(self.folder)

    def tearDown(self):
        shutil.rmtree(str(self.folder), ignore_errors=True)
        super().tearDown()

    def write(self, text, bom=False):
        data = text.encode("utf-8")
        (self.folder / "cards-index.json").write_bytes((b"\xef\xbb\xbf" if bom else b"") + data)

    def test_no_list_at_all(self):
        card = links.resolve("OP05-119")
        self.assertIn("Card index not found", card["problem"])
        self.assertEqual((card["code"], card["cards"]), ("OP05-119", []))
        code, out, err = self.run_cli("card", "OP05-119", "--lang", "jp")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("! The card list could not be used: Card index not found", out)
        self.assertIn("1. THE CARD: no Bountypedia page listed", out)
        self.assertIn("https://www.ebay.com/sch/i.html?_nkw=OP05-119+japanese", out)
        self.assertIsNone(self.run_json("card", "OP05-119")["bountypedia_pages"])

    def test_a_list_that_is_not_json_or_lacks_its_records(self):
        for text in ('{"cards": [ this is not json', '{"generated":"2026-12-21","cards":[{"c":"OP05-119"}]}',
                     "[]", ""):
            self.write(text)
            card = links.resolve("OP05-119")
            self.assertTrue(card["problem"], text)
            self.assertEqual(card["cards"], [], text)
            code, out, err = self.run_cli("card", "OP05-119")
            self.assertEqual(code, 0, text)
            self.assertNotIn("Traceback", out + err)
            self.assertIn("! The card list could not be used:", out)

    def test_a_list_saved_with_a_byte_order_mark_is_read(self):
        self.write(self.good("2026-12-21"), bom=True)
        card = links.resolve("OP05-119")
        self.assertIsNone(card["problem"])
        self.assertEqual(card["versions"], 1)

    def test_the_age_of_the_list(self):
        for generated, words in (("2026-11-21", None),               # 30 days: no note
                                 ("2026-11-20", "(31 days ago)"),
                                 ("2025-01-01T08:00:00Z", "dates from 2025-01-01 (719 days ago)"),
                                 ("last tuesday", "carries no readable date"),
                                 (None, "carries no readable date"),
                                 (self.NO_DATE, "carries no readable date")):
            self.write(self.good(generated))
            card = links.resolve("OP05-119")
            self.assertIsNone(card["problem"], generated)
            note = links.index_note(card["stamp"])
            if words is None:
                self.assertIsNone(note, generated)
            else:
                self.assertIn(words, note or "", generated)
                self.assertIn("! " + note, self.run_cli("card", "OP05-119")[1])
                self.assertEqual(self.run_json("card", "OP05-119")["index_note"], note)

    def test_no_note_when_there_is_no_list(self):
        self.assertIsNone(links.index_note(None))


class SearchWords(Base):
    def test_a_modern_code_is_enough_by_itself(self):
        self.assertEqual(links.search_words("OP05-119", era="modern", lang="jp", version="manga",
                                            grade="PSA 10"),
                         ("OP05-119 manga PSA 10 japanese", "OP05-119 コミパラ PSA10"))
        self.assertEqual(links.search_words("OP05-119", lang="en"), ("OP05-119", "OP05-119"))

    def test_a_name_joins_the_searches(self):
        self.assertEqual(links.search_words("OP05-119", lang="en", name="Luffy"),
                         ("OP05-119 Luffy", "OP05-119"))
        self.assertEqual(links.search_words("OP05-119", lang="jp", name="ルフィ")[1], "OP05-119 ルフィ")
        code, out, _ = self.run_cli("card", "OP05-119", "--lang", "en", "--name", "Luffy")
        self.assertIn("_nkw=OP05-119+Luffy&", out)

    def test_a_card_from_before_2022_gets_its_collection_and_its_name(self):
        focus = links.resolve("C-A2")["focus"]
        self.assertEqual(links.search_words("C-A2", focus, "vintage", "jp"),
                         ("one piece Carddass Hyper Battle C-A2 Zoro japanese",
                          "ワンピース ハイパーバトル C-A2 ゾロ"))
        self.assertEqual(links.search_words("C-A2", focus, "vintage", "jp", name="Roronoa Zoro")[0],
                         "one piece Carddass Hyper Battle C-A2 Roronoa Zoro japanese")

    def test_a_long_list_name_or_a_spaced_japanese_name_stays_out(self):
        address = "https://bountypedia.com/en/one-piece/vintage/visual-adventure/part-1/11/"
        focus = links.resolve(address)["focus"]
        self.assertEqual(focus["name"], "Straw Hat Voyage Log, Photo 11")
        self.assertEqual(links.search_words("11", focus, "vintage", "jp"),
                         ("one piece Visual Adventure 11 japanese", "ワンピース ビジュアルアドベンチャー 11"))

    def test_a_shared_code_is_searched_bare_until_the_card_is_chosen(self):
        self.assertEqual(self.run_json("card", "11", "--lang", "jp")["search_words"],
                         {"western": "one piece 11 japanese", "japanese": "ワンピース 11"})

    def test_another_language_goes_into_the_western_words_once(self):
        self.assertEqual(links.search_words("OP05-119", lang="korean", version="manga")[0],
                         "OP05-119 manga korean")
        self.assertEqual(links.search_words("OP05-119", lang="chinese",
                                            version="manga Simplified Chinese")[0],
                         "OP05-119 manga Simplified Chinese")
        self.assertEqual(links.search_words("OP05-119", lang="other", version="manga")[0],
                         "OP05-119 manga")
        self.assertEqual(links.search_words("OP05-119", lang="jp", version="manga japanese")[0],
                         "OP05-119 manga japanese")


class Scope(Base):
    def sites(self, lang, era="modern", all_sites=False):
        kept, by_language, by_era = links.scope_links(links.build_links("OP05-119"), lang,
                                                      all_sites, era)
        return [k["site"] for k in kept], by_language, by_era

    def test_an_english_card_leaves_the_japanese_marketplaces_out(self):
        kept, by_language, by_era = self.sites("en")
        self.assertEqual(len(kept), 5)
        self.assertEqual(len(by_language), 8)
        self.assertEqual(by_era, [])
        self.assertTrue(all("Japan" in site for site in by_language))
        self.assertIn("TCGplayer, search", kept)

    def test_a_japanese_card_leaves_tcgplayer_out(self):
        kept, by_language, _ = self.sites("jp")
        self.assertEqual(by_language, ["TCGplayer, search"])
        self.assertEqual(len(kept), 12)

    def test_a_card_in_another_language_keeps_ebay_only(self):
        kept, by_language, _ = self.sites("korean")
        self.assertEqual(kept, ["eBay, sold listings", "eBay, for sale now, lowest price first"])
        self.assertEqual(len(by_language), 11)

    def test_a_card_from_before_2022_keeps_the_marketplaces_only(self):
        kept, by_language, by_era = self.sites("jp", era="vintage")
        self.assertEqual(len(kept), 6)
        self.assertTrue(all(site.startswith(AGENT_NEVER_OPENS) for site in kept))
        self.assertEqual(len(by_era), 7)
        self.assertEqual(by_language, [])

    def test_no_language_or_all_sites_keeps_everything(self):
        self.assertEqual(len(self.sites(None)[0]), 13)
        self.assertEqual(len(self.sites("en", all_sites=True)[0]), 13)
        self.assertEqual(len(self.sites("jp", era="vintage", all_sites=True)[0]), 13)

    def test_command_line(self):
        data = self.run_json("card", "OP05-119", "--lang", "en")
        self.assertEqual(data["language"], "en")
        self.assertEqual(len(data["links"]), 5)
        self.assertEqual(len(data["sites_left_out_for_language"]), 8)
        self.assertEqual(data["sites_left_out"], data["sites_left_out_for_language"])
        self.assertEqual(len(self.run_json("card", "OP05-119", "--lang", "en", "--all-sites")["links"]), 13)
        vintage = self.run_json("card", "C-A2", "--lang", "jp")
        self.assertEqual((vintage["era"], len(vintage["links"])), ("vintage", 6))
        self.assertEqual(len(vintage["sites_left_out_for_era"]), 7)

    def test_languages_as_people_type_them(self):
        for typed, expected in (("JP", "jp"), ("ja", "jp"), ("Japanese", "jp"), ("EN", "en"),
                                ("english", "en"), ("Chinese", "chinese"), ("zh", "chinese"),
                                ("Simplified Chinese", "simplified chinese"), ("KR", "korean"),
                                ("fr", "french"), ("thai", "thai"), ("other", "other")):
            self.assertEqual(self.run_json("card", "OP05-119", "--lang", typed)["language"],
                             expected, typed)
        self.assertIn("not 'klingon'", self.refused("card", "OP05-119", "--lang", "klingon"))


class Warnings(Base):
    def lines(self, typed, version=None, lang=None):
        card = links.resolve(typed)
        _, by_language, by_era = links.scope_links(links.build_links(card["code"]), lang, False,
                                                   card["era"])
        return "\n".join(links.card_warnings(card, version, lang, by_language, by_era))

    def test_no_version_and_no_language(self):
        text = self.lines("OP05-119")
        self.assertIn("! No version given: one card number carries several cards", text)
        self.assertIn("! No language given", text)
        settled = self.lines("OP05-119", "manga", "jp")
        self.assertNotIn("No version", settled)
        self.assertNotIn("No language", settled)

    def test_a_typed_version_still_needs_the_words_sellers_write(self):
        text = self.lines("op05-119-p1", None, "jp")
        self.assertIn("! No version words given: the searches use the code alone", text)
        self.assertNotIn("No version given", text)
        self.assertIn("Japanese-release numbering", text)

    def test_one_version_asks_for_no_version(self):
        text = self.lines("C-A2", None, "jp")
        self.assertNotIn("No version", text)
        self.assertNotIn("No language given", text)
        self.assertIn("Left out for a card from before 2022", text)
        self.assertIn("the searches carry the collection and the name", text)

    def test_several_cards_under_one_code(self):
        text = self.lines("11", None, "jp")
        self.assertIn("! 5 different cards carry the code 11", text)
        self.assertIn("run again with the address of your card", text)
        self.assertNotIn("No version given", text)
        self.assertNotIn("the searches carry the collection", text)

    def test_why_sites_were_left_out(self):
        self.assertIn("Left out for an English card, because these sites trade Japanese cards: "
                      "SNKRDUNK, Mercari Japan, Yahoo! Auctions Japan, Yuyu-tei, Cardrush.",
                      self.lines("OP05-119", "manga", "en"))
        self.assertIn("Left out for a Japanese card, because these sites list English cards only: "
                      "TCGplayer.", self.lines("OP05-119", "manga", "jp"))
        other = self.lines("OP05-119", "manga", "korean")
        self.assertIn("Left out for a card that is neither Japanese nor English", other)
        self.assertIn("! A sale counts only when the listing shows the language of your card", other)
        self.assertNotIn("No language given", other)


class Amounts(Base):
    def test_amounts_as_people_type_them(self):
        dollars = links.DOLLARS
        table = {
            "16200": (D("16200"), None), "16,200": (D("16200"), None),
            "230 000": (D("230000"), None), "1,234,567": (D("1234567"), None),
            "1250.5": (D("1250.5"), None), "0.50": (D("0.50"), None),
            "$16,200.50": (D("16200.50"), dollars), "16200$": (D("16200"), dollars),
            "US$100": (D("100"), ("USD",)), "¥230,000": (D("230000"), ("JPY", "CNY")),
            "￥２３０，０００": (D("230000"), ("JPY", "CNY")), "16200円": (D("16200"), ("JPY",)),
            "16200 yen": (D("16200"), ("JPY",)), "95 EUR": (D("95"), ("EUR",)),
            "€95": (D("95"), ("EUR",)), "eur 95.5": (D("95.5"), ("EUR",)),
            "£80": (D("80"), ("GBP",)), "RM 500": (D("500"), ("MYR",)),
        }
        for typed, expected in table.items():
            self.assertEqual(links.parse_amount(typed), expected, typed)

    def test_what_is_refused_and_why(self):
        table = {
            "16200 (PSA 10)": "Not a price", "PSA 10": "Not a price", "16200 x2": "Not a price",
            "150/160": "Not a price", "1e5": "Not a price", "abc": "Not a price", "": "Not a price",
            "16200 for the lot": "Not a price", "about 16200": "Not a price",
            "9.800": "Ambiguous price", "1.250,00": "Ambiguous price", "12,5": "Ambiguous price",
            "1.2.3": "Ambiguous price", "1.5k": "Write the full number",
            "230k": "Write the full number", "23万": "Write the full number",
            "2M": "Write the full number", "0": "above zero", "0.00": "above zero",
            "-5": "above zero", "9" * 13: "more than 12 digits", "$100 EUR": "Two currencies",
        }
        for typed, words in table.items():
            with self.assertRaises(links.ToolError, msg=typed) as caught:
                links.parse_amount(typed)
            self.assertIn(words, str(caught.exception), typed)

    def test_a_grade_is_never_glued_into_a_price(self):
        # the defect this replaces: '16200 (PSA 10)' was read as 1,620,010
        for typed in ("16200 (PSA 10)", "16200 PSA10", "16200 10", "16 200 10"):
            with self.assertRaises(links.ToolError, msg=typed):
                links.parse_amount(typed)

    def test_money_is_printed_with_the_decimals_of_the_currency(self):
        self.assertEqual(links.money(D("16200"), "jpy"), "16,200 JPY")
        self.assertEqual(links.money(D("16200.5"), "JPY"), "16,201 JPY")
        self.assertEqual(links.money(D("1250.5"), "USD"), "1,250.50 USD")
        self.assertEqual(links.money(D("0.125"), "EUR"), "0.13 EUR")
        self.assertEqual(links.money(D("1250000"), "KRW"), "1,250,000 KRW")

    def test_the_median_of_an_even_number_of_sales_is_never_rounded(self):
        self.assertEqual(links.exact_money(D("100.015"), "USD"), "100.015 USD")
        self.assertEqual(links.exact_money(D("16000.5"), "JPY"), "16,000.5 JPY")
        self.assertEqual(links.exact_money(D("145.00"), "USD"), "145.00 USD")
        self.assertEqual(links.exact_money(D("16200"), "JPY"), "16,200 JPY")
        today = dt.date(2026, 12, 21)
        sales = [links.parse_sale(t) for t in ("2026-12-10:100.01", "2026-12-09:100.02", "2026-12-08:100.00",
                                               "2026-12-07:100.03")]
        result = links.compute_comps(sales, today)
        self.assertEqual(result["median"], D("100.015"))
        text = links.render_comps(result, "USD", today)
        self.assertIn("median            100.015 USD", text)
        self.assertIn("Use the median, 100.015 USD,", text)


class Sales(Base):
    def test_a_sale_with_and_without_its_date(self):
        for typed in ("2026-12-01:16200", "2026-12-01=16200", "2026-12-01, 16200",
                      "2026-12-01 16200", " 2026-12-01 : 16,200 "):
            sale = links.parse_sale(typed)
            self.assertEqual((sale.day, sale.price, sale.currencies),
                             (day("2026-12-01"), D("16200"), None), typed)
        alone = links.parse_sale("¥16,200")
        self.assertEqual((alone.day, alone.price, alone.currencies), (None, D("16200"), ("JPY", "CNY")))

    def test_a_date_typo_is_called_a_date_typo(self):
        table = {
            "2026/12/01:16200": "Not a date (YYYY-MM-DD): '2026/12/01'",
            "01-12-2026:16200": "Not a date (YYYY-MM-DD)", "2026-12-1:16200": "Not a date (YYYY-MM-DD)",
            "Dec 1: 16200": "Not a date (YYYY-MM-DD): 'Dec 1'", "1 December 16200": "Not a date",
            "2026-13-45:16200": "Not a date (YYYY-MM-DD): '2026-13-45'",
            "2026-02-30:16200": "Not a date (YYYY-MM-DD)",
            "2026-12-01": "No price after the date", "2026-12-01:": "No price after the date",
            "2026-12-01:abc": "Not a price",
        }
        for typed, words in table.items():
            with self.assertRaises(links.ToolError, msg=typed) as caught:
                links.parse_sale(typed)
            self.assertIn(words, str(caught.exception), typed)


class Currency(Base):
    def settle(self, stated, *texts):
        return links.settle_currency(stated, [links.parse_sale(t) for t in texts])

    def test_the_flag_names_the_currency(self):
        self.assertEqual(self.settle("jpy", "2026-12-01:16200"), ("JPY", None))
        self.assertEqual(self.settle("INR", "100", "110"), ("INR", None))
        self.assertEqual(self.settle("JPY", "¥16,200", "15800"), ("JPY", None))

    def test_no_flag_and_no_sign_is_a_question_not_a_guess(self):
        with self.assertRaises(links.ToolError) as caught:
            self.settle(None, "2026-12-01:16200", "2026-11-20:15800")
        self.assertIn("Which currency are these prices in?", str(caught.exception))

    def test_signs_settle_the_currency_when_they_agree(self):
        self.assertEqual(self.settle(None, "16200円", "15800"), ("JPY", None))
        self.assertEqual(self.settle(None, "95 EUR", "€90"), ("EUR", None))
        code, note = self.settle(None, "$100", "$110")
        self.assertEqual(code, "USD")
        self.assertIn("the sign was read as USD", note)
        code, note = self.settle(None, "¥16,200")
        self.assertEqual(code, "JPY")
        self.assertIn("the sign was read as JPY", note)
        self.assertEqual(self.settle(None, "¥16,200", "15800円"), ("JPY", None))

    def test_two_currencies_never_share_a_median(self):
        with self.assertRaises(links.ToolError) as caught:
            self.settle(None, "$100", "¥15,000", "€95")
        self.assertIn("The sales mix currencies (USD, JPY, EUR)", str(caught.exception))
        with self.assertRaises(links.ToolError) as caught:
            self.settle("USD", "2026-12-10:¥230,000")
        self.assertIn("--currency says USD", str(caught.exception))

    def test_a_currency_word_is_not_a_code(self):
        for stated, hint in (("yen", "JPY"), ("euros", "EUR"), ("dollars", "USD")):
            with self.assertRaises(links.ToolError) as caught:
                self.settle(stated, "100")
            self.assertIn("did you mean %s?" % hint, str(caught.exception))
        for stated in ("US", "USDT", "12$", "¥"):
            with self.assertRaises(links.ToolError, msg=stated):
                self.settle(stated, "100")


class Comps(Base):
    def comps(self, *sales, **kwargs):
        return links.compute_comps([links.parse_sale(s) for s in sales], TODAY, **kwargs)

    def test_usable_market(self):
        result = self.comps("2026-12-01:16200", "2026-11-20:15800", "2026-11-02:17000")
        self.assertEqual(result["call"], "usable")
        self.assertEqual(result["median"], D("16200"))
        self.assertEqual((result["low"], result["high"]), (D("15800"), D("17000")))
        self.assertEqual((result["count"], result["count_recent"], result["built_on"]), (3, 3, "recent"))
        self.assertEqual((result["oldest"], result["newest"]), (day("2026-11-02"), day("2026-12-01")))
        self.assertEqual(self.comps("2026-12-01:100", "2026-12-02:200", "2026-12-03:300",
                                    "2026-12-04:400")["median"], D("250"))

    def test_the_spread_limit_is_sixty_percent_of_the_median(self):
        at_limit = self.comps("2026-12-10:7000", "2026-12-11:10000", "2026-12-12:13000")
        self.assertEqual((at_limit["call"], at_limit["spread_pct"]), ("usable", D("60.0")))
        over = self.comps("2026-12-10:7000", "2026-12-11:10000", "2026-12-12:13005")
        self.assertEqual((over["call"], over["spread_pct"]), ("wide", D("60.1")))
        self.assertIn("60.1% of the median apart", over["reason"])
        just_over = self.comps("2026-12-10:7000", "2026-12-11:10000", "2026-12-12:13000.01")
        self.assertEqual((just_over["call"], just_over["spread_pct"]), ("wide", D("60.1")))

    def test_a_sale_counts_for_ninety_days(self):
        on_the_edge = self.comps("2026-09-22:100", "2026-12-01:100", "2026-12-02:100")
        self.assertEqual((on_the_edge["call"], on_the_edge["count_recent"]), ("usable", 3))
        a_day_late = self.comps("2026-09-21:100", "2026-12-01:100", "2026-12-02:100")
        self.assertEqual((a_day_late["call"], a_day_late["count_recent"], a_day_late["count_older"]),
                         ("thin", 2, 1))
        self.assertIn("only 2 sales in the last 90 days (1 older)", a_day_late["reason"])
        self.assertEqual(self.comps("2026-12-21:100", "2026-12-21:101", "2026-12-21:102")["call"],
                         "usable")

    def test_the_price_is_built_on_the_recent_sales_only(self):
        result = self.comps("2026-12-10:100", "2026-12-11:100", "2026-12-12:100",
                            "2025-01-10:150", "2025-01-11:150", "2025-01-12:150", "2025-01-13:150")
        self.assertEqual((result["call"], result["median"]), ("usable", D("100")))
        self.assertEqual((result["low"], result["high"]), (D("100"), D("100")))
        self.assertEqual((result["count"], result["count_recent"], result["count_older"]), (7, 3, 4))
        self.assertIn("4 sales left out of the price (2025-01-10 to 2025-01-13): older than 90 days",
                      result["notes"])

    def test_old_sales_are_thin_even_when_many(self):
        result = self.comps("2026-06-01:100", "2026-05-20:110", "2026-05-02:105", "2026-04-11:99")
        self.assertEqual(result["call"], "thin")
        self.assertIn("only 0 sales in the last 90 days (4 older)", result["reason"])

    def test_fewer_than_three_sales_is_thin(self):
        for sales in (("2026-12-01:16200",), ("2026-12-01:16200", "2026-11-20:15800"), ("16200",)):
            result = self.comps(*sales)
            self.assertEqual(result["call"], "thin", sales)
            self.assertIn("fewer than 3", result["reason"])
        self.assertIn("only 1 sale:", self.comps("16200")["reason"])

    def test_sales_without_dates_never_make_a_price(self):
        result = self.comps("16200", "15800", "17000")
        self.assertEqual((result["call"], result["count_undated"]), ("undated", 3))
        self.assertIn("3 of the 3 sales have no date", result["reason"])
        mixed = self.comps("2026-12-01:16200", "2026-11-20:15800", "17000")
        self.assertEqual(mixed["call"], "undated")
        enough = self.comps("2026-12-01:16200", "2026-11-20:15800", "2026-11-02:17000", "99999")
        self.assertEqual((enough["call"], enough["median"], enough["high"]),
                         ("usable", D("16200"), D("17000")))
        self.assertIn("1 sale without a date left out of the price: add the date to count it",
                      enough["notes"])

    def test_a_sale_typed_twice_counts_once(self):
        result = self.comps("2026-12-10:16200", "2026-12-10:16200", "2026-12-10:16,200")
        self.assertEqual((result["call"], result["count"], result["count_given"], result["repeats"]),
                         ("thin", 1, 3, 2))
        self.assertIn("2 repeated sales left out", result["notes"][0])
        kept = self.comps("2026-12-10:16200", "2026-12-10:16200", "2026-12-10:16200",
                          keep_duplicates=True)
        self.assertEqual((kept["call"], kept["count"], kept["notes"]), ("usable", 3, []))
        undated = self.comps("16200", "16200", "16200")
        self.assertEqual((undated["count"], undated["repeats"]), (3, 0))

    def test_settings(self):
        three = ("2026-12-01:100", "2026-12-02:100", "2026-12-03:100")
        self.assertEqual(self.comps(*three, min_sales=4)["call"], "thin")
        self.assertEqual(self.comps(*three + ("2026-12-04:100",), min_sales=4)["call"], "usable")
        self.assertEqual(self.comps("2026-11-01:100", "2026-12-02:100", "2026-12-03:100",
                                    window_days=30)["call"], "thin")
        self.assertEqual(self.comps("2026-06-01:100", "2026-06-02:100", "2026-06-03:100",
                                    window_days=365)["call"], "usable")

    def test_bad_input(self):
        with self.assertRaises(links.ToolError) as caught:
            self.comps("2026-12-22:100")
        self.assertIn("dated after today", str(caught.exception))
        with self.assertRaises(links.ToolError):
            links.compute_comps([], TODAY)

    def test_what_is_printed_for_each_call(self):
        usable = links.render_comps(self.comps("2026-12-01:16200", "2026-11-20:15800",
                                               "2026-11-02:17000"), "JPY", TODAY)
        self.assertIn("SOLD PRICES YOU SUPPLIED (user-supplied, JPY, read on 2026-12-21)", usable)
        self.assertIn("median            16,200 JPY", usable)
        self.assertIn("CALL: usable. 3 sales in the last 90 days, within 7.4% of the median.", usable)
        self.assertIn("Use the median, 16,200 JPY,", usable)
        wide = links.render_comps(self.comps("2026-12-10:50", "2026-12-11:100", "2026-12-12:400"),
                                  "USD", TODAY)
        self.assertIn("CALL: check first.", wide)
        self.assertIn("Range: 50.00 USD to 400.00 USD. No single price", wide)
        thin = links.render_comps(self.comps("2026-12-01:16200"), "JPY", TODAY)
        self.assertIn("CALL: thin market, no price. Only 1 sale: fewer than 3.", thin)
        undated = links.render_comps(self.comps("16200", "15800", "17000"), "JPY", TODAY)
        self.assertIn("CALL: dates missing, no price yet.", undated)
        self.assertIn("Add the date of each sale (--sale YYYY-MM-DD:price)", undated)
        for text in (wide, thin, undated):
            self.assertNotIn("median   ", text)
            self.assertNotIn("Use the median", text)
        for text in (usable, wide, thin, undated):
            self.assertIn("The tool cannot check that these sales are the same version", text)


class CommandLine(Base):
    def test_card_prints_the_three_parts_and_the_next_step(self):
        code, out, err = self.run_cli("card", "OP05-119", "--version", "manga", "--grade", "PSA 10",
                                      "--lang", "jp")
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "THE BOUNTY LINKS for OP05-119 manga PSA 10 (Japanese)")
        self.assertEqual(lines[1], "This tool opens nothing and reads nothing: it builds the "
                                   "addresses, you open them.")
        for heading in ("1. THE CARD: what it is, on Bountypedia (10 versions of OP05-119)",
                        "2. LAST SALES: what buyers really paid. These are the numbers to use.",
                        "3. CHEAPEST LISTINGS NOW: what you can buy today. An asking price is a "
                        "ceiling, never a sale."):
            self.assertIn(heading, lines)
        self.assertEqual(sum(1 for l in lines if l.startswith("    How: ")), 12)
        self.assertEqual(out.count("[address checked]"), 5)       # four sites and the legend
        self.assertEqual(out.count("[address not checked]"), 9)   # eight sites and the legend
        self.assertIn("  links.py comps --currency JPY --sale 2026-12-01:16200", out)
        self.assertIn("  links.py comps --currency USD --sale",
                      self.run_cli("card", "OP05-119", "--lang", "en")[1])
        self.assertNotIn("THE SLAB", out)

    def test_card_of_a_vintage_code_names_the_card_in_its_title(self):
        out = self.run_cli("card", "C-A2", "--lang", "jp")[1]
        self.assertEqual(out.splitlines()[0], "THE BOUNTY LINKS for C-A2 (Japanese) | Zoro, "
                                              "Carddass Hyper Battle, Promotional Cards")
        self.assertIn("1. THE CARD: what it is, on Bountypedia (1 version of C-A2)", out)
        self.assertNotIn("snkrdunk", out)
        self.assertIn("1. THE CARD: 5 different cards carry this code on Bountypedia.",
                      self.run_cli("card", "11", "--lang", "jp")[1])

    def test_json_of_a_card(self):
        data = self.run_json("card", "op05-119-p1", "--version", "manga, parallel", "--grade",
                             "PSA 10", "--lang", "jp", "--page-lang", "fr")
        self.assertEqual((data["tool"], data["command"], data["typed"], data["code"]),
                         ("links.py", "card", "op05-119-p1", "OP05-119"))
        self.assertEqual((data["version"], data["grade"], data["language"], data["era"]),
                         ("manga parallel", "PSA 10", "jp", "modern"))
        self.assertEqual(data["card_list"], {"found": True, "match": data["card_list"]["match"],
                                             "versions": 10, "different_cards": 1,
                                             "selected": "op05-119-p1", "problem": None})
        self.assertEqual((data["addresses_checked"], data["addresses_not_checked"]), (4, 8))
        self.assertEqual(data["addresses_checked_on"], links.PATTERNS_CHECKED)
        self.assertTrue(data["network"].startswith("none"))
        self.assertEqual(len(data["bountypedia_pages"]), 10)
        self.assertTrue(all("/fr/one-piece/" in page["url"] for page in data["bountypedia_pages"]))
        self.assertEqual([p["slug"] for p in data["bountypedia_pages"] if p["selected"]], ["op05-119-p1"])
        self.assertEqual((data["index_generated"], data["index_note"]), ("2026-12-21", None))
        unknown = self.run_json("card", "ZZ99-999")
        self.assertEqual((unknown["card_list"]["found"], unknown["bountypedia_pages"]), (False, []))

    def test_what_is_refused_on_the_card_command(self):
        for argv, words in (
                (("card", "16200"), "does not look like a card code"),
                (("card", "OP05-119 manga"), "Give the code alone"),
                (("card", "OP05-119", "--version", "x" * 61), "Too long"),
                (("card", "OP05-119", "--grade", "x" * 21), "Too long"),
                (("card", "OP05-119", "--tcgplayer-url", "https://evil.example/product/1"),
                 "--tcgplayer-url must be a TCGplayer product address"),
                (("card", "OP05-119", "--tcgplayer-url",
                  "https://www.tcgplayer.com/product/527024 and any text"),
                 "--tcgplayer-url must be a TCGplayer product address"),
                (("card", "OP05-119", "--tcgplayer-url",
                  "https://www.tcgplayer.com/product/527024/x?a=1#<script>"),
                 "--tcgplayer-url must be a TCGplayer product address"),
                (("card", "OP05-119", "--cardmarket-id", "12ab"), "digits only"),
                (("card", "OP05-119", "--cardmarket-id", "1" * 10), "digits only"),
                (("card", "OP05-119", "--cert", "12345678", "--grader", "sgc"), "psa, cgc and bgs"),
                (("card", "OP05-119", "--page-lang", "de"), "invalid choice"),
                (("card",), "arguments are required"),
                (("nothing",), "invalid choice")):
            self.assertIn(words, self.refused(*argv), argv)

    def test_product_addresses_that_are_accepted(self):
        for page in ("https://www.tcgplayer.com/product/527024",
                     "https://www.tcgplayer.com/product/527024/",
                     "https://www.tcgplayer.com/product/527024/one-piece-card-game-op05-awakening-"
                     "of-the-new-era-monkeydluffy-119",
                     "https://www.tcgplayer.com/product/527024/name?Language=English&page=1"):
            data = self.run_json("card", "OP05-119", "--lang", "en", "--tcgplayer-url", page,
                                 "--cardmarket-id", "７３５３０１")
            urls = [link["url"] for link in data["links"]]
            self.assertIn(page, urls)
            self.assertIn("https://www.cardmarket.com/en/OnePiece/Products?idProduct=735301", urls)

    def test_comps_command(self):
        sales = ["--sale", "2026-12-01:16200", "--sale", "2026-11-20:15800", "--sale", "2026-11-02:17000"]
        code, out, err = self.run_cli("comps", "--currency", "jpy", *sales)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("median            16,200 JPY", out)
        data = self.run_json("comps", "--currency", "JPY", *sales)
        self.assertEqual((data["command"], data["currency"], data["today"]),
                         ("comps", "JPY", "2026-12-21"))
        self.assertEqual(data["kind_of_number"], "user-supplied sold prices")
        self.assertEqual((data["result"]["call"], data["result"]["median"]), ("usable", "16200"))
        self.assertEqual((data["result"]["oldest"], data["result"]["newest"]),
                         ("2026-11-02", "2026-12-01"))
        signed = self.run_json("comps", "--sale", "2026-12-01:$100", "--sale", "2026-12-02:$110",
                               "--sale", "2026-12-03:$105")
        self.assertEqual(signed["currency"], "USD")
        self.assertIn("the sign was read as USD", signed["result"]["notes"][0])

    def test_no_single_number_to_pick_up_when_the_call_is_not_usable(self):
        for sales in (["--sale", "2026-12-01:16200"], ["--sale", "16200", "--sale", "15800", "--sale", "17000"],
                      ["--sale", "2026-12-10:50", "--sale", "2026-12-11:100", "--sale", "2026-12-12:400"]):
            data = self.run_json("comps", "--currency", "USD", *sales)
            self.assertNotEqual(data["result"]["call"], "usable")
            self.assertIsNone(data["result"]["median"], sales)

    def test_what_is_refused_on_the_comps_command(self):
        three = ["--sale", "2026-12-01:100", "--sale", "2026-12-02:100", "--sale", "2026-12-03:100"]
        for argv, words in (
                (["comps"], "Give at least one --sale"),
                (["comps", "--currency", "USD"], "Give at least one --sale"),
                (["comps"] + three, "Which currency are these prices in?"),
                (["comps", "--currency", "yen"] + three, "did you mean JPY?"),
                (["comps", "--currency", "JPY", "--sale", "2026-12-10:16200 (PSA 10)"], "Not a price"),
                (["comps", "--currency", "JPY", "--sale", "2026-12-10:9.800"], "Ambiguous price"),
                (["comps", "--currency", "JPY", "--sale", "2026/12/10:9800"], "Not a date"),
                (["comps", "--currency", "USD", "--sale", "9" * 27], "more than 12 digits"),
                (["comps", "--currency", "USD", "--sale", "2026-12-22:100"], "dated after today"),
                (["comps", "--currency", "USD", "--min-sales", "2"] + three, "cannot go under 3"),
                (["comps", "--currency", "USD", "--min-sales", "x"] + three, "invalid int value"),
                (["comps", "--currency", "USD", "--min-sales", "101"] + three, "100 at most"),
                (["comps", "--currency", "USD", "--min-sales", "99999999999999999999"] + three,
                 "--min-sales is 100 at most, not 99999999999999999999"),
                (["comps", "--currency", "USD", "--window-days", "0"] + three, "1 to 365"),
                (["comps", "--currency", "USD", "--window-days", "366"] + three, "1 to 365"),
                (["comps", "--currency", "USD", "--today", "yesterday"] + three,
                 "--today must be a date"),
                (["comps", "--currency", "USD", "--sale", "2026-12-01:$100", "--sale",
                  "2026-12-02:€95"], "is written in EUR")):
            self.assertIn(words, self.refused(*argv), argv)

    def test_min_sales_up_to_the_bound_is_accepted(self):
        three = ["--sale", "2026-12-01:100", "--sale", "2026-12-02:100", "--sale", "2026-12-03:100"]
        data = self.run_json("comps", "--currency", "USD", "--min-sales", "100", *three)
        self.assertEqual((data["result"]["min_sales"], data["result"]["call"]), (100, "thin"))

    def test_a_card_from_before_2022_with_all_sites(self):
        data = self.run_json("card", "C-A2", "--lang", "jp", "--all-sites")
        sites = {link["site"]: link for link in data["links"]}
        self.assertEqual(len(sites), 13)
        yuyutei = sites["Yuyu-tei (Japan, shop)"]
        self.assertEqual(yuyutei["how"], links.YOU)
        self.assertNotIn("bounty-japan", json.dumps(yuyutei))
        out = self.run_cli("card", "C-A2", "--lang", "jp", "--all-sites")[1]
        self.assertNotIn("already reads this shop", out)
        modern = self.run_cli("card", "OP05-119", "--lang", "jp")[1]
        self.assertIn("already reads this shop", modern)

    def test_the_date_of_today_can_be_given(self):
        sales = ["--sale", "2026-12-01:100", "--sale", "2026-12-02:100", "--sale", "2026-12-03:100"]
        later = self.run_json("comps", "--currency", "USD", "--today", "2027-06-01", *sales)
        self.assertEqual((later["today"], later["result"]["call"]), ("2027-06-01", "thin"))
        kept = self.run_json("comps", "--currency", "USD", "--keep-duplicates", "--sale",
                             "2026-12-01:100", "--sale", "2026-12-01:100", "--sale", "2026-12-01:100")
        self.assertEqual(kept["result"]["call"], "usable")

    def test_sites_command(self):
        code, out, _ = self.run_cli("sites")
        self.assertEqual(code, 0)
        self.assertIn("SITES THIS TOOL SENDS YOU TO (it reads none of them)", out)
        data = self.run_json("sites")
        names = [row["site"] for row in data["sites"]]
        self.assertEqual(len(names), 18)
        self.assertEqual(len(set(names)), 18)
        for name in ("TCGplayer, search", "TCGplayer, product page", "Cardmarket, product page",
                     "PSA certificate lookup", "CGC certificate lookup", "BGS certificate lookup"):
            self.assertIn(name, names)
        rows = {row["site"]: row for row in data["sites"]}
        self.assertEqual(rows["eBay, sold listings"]["cards"], "cards in any language")
        self.assertEqual(rows["eBay, sold listings"]["eras"], "every era")
        self.assertEqual(rows["PriceCharting"]["eras"], "the modern card game (2022 and later)")
        self.assertEqual(rows["Mercari Japan, sold items"]["cards"], "Japanese cards")
        self.assertNotIn("12345678", json.dumps(rows["CGC certificate lookup"]))
        self.assertNotIn("12345678", rows["PSA certificate lookup"]["how"])

    def test_version_help_and_no_command(self):
        code, out, _ = self.run_cli("--version")
        self.assertEqual((code, out.strip()), (0, "links.py %s" % links.VERSION))
        code, out, _ = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("usage: links.py", out)
        self.assertEqual(self.run_cli("card", "--help")[0], 0)

    def test_an_unexpected_failure_is_one_line_and_exit_code_two(self):
        original = links.resolve

        def broken(*args, **kwargs):
            raise RuntimeError("boom")

        links.resolve = broken
        try:
            message = self.refused("card", "OP05-119")
        finally:
            links.resolve = original
        self.assertEqual(message, "Error: links.py stopped on an unexpected problem "
                                  "(RuntimeError: boom). No result was produced.")

    def test_unreadable_characters_are_refused_not_crashed_on(self):
        self.assertIn("Unreadable character",
                      self.refused("card", "OP05-119", "--version", "manga\x00art"))
        self.assertIn("Unreadable character",
                      self.refused("card", "OP05-119", "--name", "Luffy\ud800"))


class AsAProgram(unittest.TestCase):
    """The file run the way an agent runs it: exit codes, and a console that is not UTF-8."""

    def run_tool(self, *argv, **env):
        full = dict(os.environ, BOUNTY_DATA_DIR=str(INDEX_DIR), BOUNTY_TODAY="2026-12-21",
                    PYTHONIOENCODING="cp1252")
        full.update(env)
        done = subprocess.run([sys.executable, "-B", str(SCRIPT)] + list(argv), env=full,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")

    def test_exit_codes(self):
        code, out, err = self.run_tool("card", "OP05-119", "--version", "manga", "--lang", "jp")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("%E3%82%B3%E3%83%9F%E3%83%91%E3%83%A9", out)
        code, out, err = self.run_tool("comps", "--sale", "2026-12-01:16200")
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("Error: Which currency"))
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.run_tool()[0], 2)
        self.assertEqual(self.run_tool("--version")[0], 0)

    def test_japanese_words_are_printed_whatever_the_console(self):
        code, out, err = self.run_tool("card", "C-A2", "--lang", "jp", "--json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["search_words"]["japanese"],
                         "ワンピース ハイパーバトル C-A2 ゾロ")

    def test_without_a_home_folder(self):
        env = {key: "" for key in ("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME")}
        code, out, err = self.run_tool("card", "OP05-119", "--lang", "jp", **env)
        self.assertEqual(code, 0, err)
        self.assertIn("10 versions of OP05-119", out)

    @unittest.skipUnless(REAL_INDEX.is_file(), "the card list of the skill is not in this checkout")
    def test_without_a_home_folder_the_copy_next_to_the_script_is_read(self):
        full = {key: value for key, value in os.environ.items()
                if key not in ("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "BOUNTY_DATA_DIR")}
        full["PYTHONIOENCODING"] = "cp1252"
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "card", "OP05-119", "--json"],
                              env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
        data = json.loads(done.stdout.decode("utf-8"))
        self.assertIsNone(data["card_list"]["problem"])
        self.assertTrue(data["card_list"]["found"])

    def test_no_bytecode_is_written_next_to_the_scripts(self):
        folder = Path(tempfile.mkdtemp(prefix="bounty-links-pyc-"))
        try:
            scripts = folder / "bounty" / "scripts"
            scripts.mkdir(parents=True)
            for name in ("links.py", "cardid.py"):
                shutil.copyfile(str(SCRIPTS / name), str(scripts / name))
            full = {key: value for key, value in os.environ.items()
                    if key not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
            full.update(BOUNTY_DATA_DIR=str(INDEX_DIR), PYTHONIOENCODING="utf-8")
            done = subprocess.run([sys.executable, str(scripts / "links.py"), "card", "OP05-119"],
                                  env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace"))
            self.assertIn(b"10 versions of OP05-119", done.stdout)
            written = [str(p.relative_to(folder)) for p in folder.rglob("*")
                       if p.name == "__pycache__" or p.suffix == ".pyc"]
            self.assertEqual(written, [])
        finally:
            shutil.rmtree(str(folder), ignore_errors=True)


class HomeFolder(unittest.TestCase):
    """The card list is found without the home folder while the copy next to the script is
    there; the home folder is asked for only after, and its absence is no failure."""

    def setUp(self):
        self._saved = os.environ.pop("BOUNTY_DATA_DIR", None)
        self.folder = Path(tempfile.mkdtemp(prefix="bounty-links-home-")).resolve()  # the tools resolve their path (macOS /private/var, Windows short names)
        self.script = self.folder / "skill" / "bounty" / "scripts" / "links.py"
        self.script.parent.mkdir(parents=True)
        self.home = self.folder / "home"

    def tearDown(self):
        if self._saved is not None:
            os.environ["BOUNTY_DATA_DIR"] = self._saved
        shutil.rmtree(str(self.folder), ignore_errors=True)

    def place(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}", encoding="utf-8")
        return path

    def test_home_folder_is_none_when_the_environment_has_none(self):
        for error in (RuntimeError("Could not determine home directory."), KeyError("HOME"),
                      OSError("no passwd entry")):
            with mock.patch.object(links.Path, "home", side_effect=error):
                self.assertIsNone(links.home_folder(), type(error).__name__)
        with mock.patch.object(links.Path, "home", return_value=self.home):
            self.assertEqual(links.home_folder(), self.home)

    def test_the_copy_next_to_the_script_comes_first_and_home_is_not_asked(self):
        beside = self.place(self.script.parent.parent / "data" / "cards-index.json")
        with mock.patch.object(links, "home_folder", side_effect=AssertionError("home asked")):
            self.assertEqual(links.index_file(self.script), beside)

    def test_then_the_copy_in_the_home_cache(self):
        cached = self.place(self.home / ".cache" / "bounty-skill" / "cards-index.json")
        with mock.patch.object(links, "home_folder", return_value=self.home):
            self.assertEqual(links.index_file(self.script), cached)
        empty = self.folder / "empty-home"
        with mock.patch.object(links, "home_folder", return_value=empty):
            self.assertIsNone(links.index_file(self.script))       # cardid.py searches and says where

    def test_no_home_and_no_copy_names_the_place_looked_at(self):
        beside = self.script.parent.parent / "data" / "cards-index.json"
        with mock.patch.object(links, "home_folder", return_value=None):
            self.assertEqual(links.index_file(self.script), beside)
        with mock.patch.object(links, "index_file", return_value=beside):
            card = links.resolve("OP05-119")
        self.assertIn("Card index not found", card["problem"])
        self.assertEqual(card["code"], "OP05-119")

    def test_the_data_folder_variable_is_left_to_cardid(self):
        os.environ["BOUNTY_DATA_DIR"] = str(INDEX_DIR)
        try:
            with mock.patch.object(links, "home_folder", side_effect=AssertionError("home asked")):
                self.assertIsNone(links.index_file(self.script))
                self.assertEqual(links.resolve("OP05-119")["versions"], 10)
        finally:
            os.environ.pop("BOUNTY_DATA_DIR", None)

    @unittest.skipUnless(REAL_INDEX.is_file(), "the card list of the skill is not in this checkout")
    def test_a_missing_home_folder_does_not_hide_the_card_list(self):
        with mock.patch.object(links.Path, "home", side_effect=KeyError("HOME")):
            card = links.resolve("OP05-119")
        self.assertIsNone(card["problem"])
        self.assertTrue(card["cards"])


@unittest.skipUnless(REAL_INDEX.is_file(), "the card list of the skill is not in this checkout")
class RealCardList(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = links.cardid().load_index(str(REAL_INDEX))
        cls.codes = sorted({card["c"] for card in
                            json.loads(REAL_INDEX.read_text(encoding="utf-8"))["cards"]})

    def test_every_code_of_the_list_is_accepted(self):
        self.assertGreater(len(self.codes), 8000)
        refused = []
        for code in self.codes:
            try:
                card = links.resolve(code, index=self.index)
            except links.ToolError as error:
                refused.append((code, str(error)[:50]))
                continue
            if not card["cards"] or card["match"] == "loose":
                refused.append((code, "not found"))
        self.assertEqual(refused, [])

    def test_codes_that_look_like_prices_or_carry_spaces(self):
        shaped = [code for code in self.codes if links._PRICE_SHAPE.match(code)]
        self.assertGreaterEqual(len(shaped), 50)          # six-digit codes of the Showa Note boards
        spaced = [code for code in self.codes if " " in code]
        self.assertGreaterEqual(len(spaced), 100)
        for code in shaped[:5] + spaced[:5]:
            self.assertEqual(links.resolve(code, index=self.index)["code"], code)

    def test_a_code_with_more_pages_than_fit(self):
        card = links.resolve("11", index=self.index)
        self.assertGreater(card["different_cards"], 12)
        rows = links.page_rows(card)
        self.assertEqual(len(rows), 13)
        self.assertIn("... and %d more" % (len(card["cards"]) - 12), rows[-1])


class NoNetwork(unittest.TestCase):
    def test_neither_tool_imports_a_network_client(self):
        for name in ("links.py", "cardid.py"):
            source = (SCRIPTS / name).read_text(encoding="utf-8")
            for word in ("urllib.request", "urlopen", "requests", "http.client", "socket",
                         "subprocess", "webbrowser", "ftplib", "smtplib"):
                self.assertNotIn(word, source, (name, word))


if __name__ == "__main__":
    unittest.main()
