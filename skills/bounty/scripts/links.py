#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""links.py: pre-filled links to the pages where the real prices of a card can be seen,
and a small calculator for the sold prices the user brings back.

Part of The Bounty skill by Bountypedia (https://bountypedia.com). Unofficial, for the
ONE PIECE CARD GAME. Standard library only. This tool makes NO network call: it builds
addresses, the user opens them in their own browser.

Why it exists: sold prices of graded cards, eBay sales and Japanese marketplace sales cannot
be read by a tool (login walls, anti-bot pages, terms that forbid automated reading). The
honest way is to send the user to the exact search, let them read the page, and do the math
on what they bring back.

Commands
  links.py card <code> [--version V] [--grade "PSA 10"] [--lang jp|en] [--name N]
                       [--cert N --grader psa] [--tcgplayer-url URL] [--cardmarket-id ID]
  links.py comps --currency JPY --sale 2026-12-01:16200 --sale 2026-11-20:15800 ...
  links.py sites

<code> is the code printed on the card, a version as cardid.py names it (op05-119-p1) or the
address of its Bountypedia page. It is read the way cardid.py reads it, from the same card list.

Exit codes: 0 done, 2 usage or bad input. There is no network code: this tool needs none,
so it works the same in a sandbox with no network.
"""
from __future__ import print_function

import sys

# cardid.py is imported below: no __pycache__ folder may appear inside the installed skill.
sys.dont_write_bytecode = True

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import unicodedata
from collections import namedtuple
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import quote, urlencode

TOOL = "links.py"
VERSION = "0.1"
PATTERNS_CHECKED = "2026-12-21"

EXIT_OK, EXIT_USAGE = 0, 2

# How the address of each site was established.
CHECKED = "address checked on %s" % PATTERNS_CHECKED
STANDARD = ("usual address of the site, not checked by a script (the site refuses scripted "
            "reads): if it fails, type the words in the site's own search box")
LOOKUP_ONLY = ("lookup page of the grader, not checked by a script: no address with the number "
               "filled in is verified for this grader")

# Who opens a page: always the user. The first three sites forbid automated reading outright.
YOU_ONLY = "open it yourself: this site forbids automated reading, so the agent never opens it"
YOU = "open it yourself, then paste or screenshot what you see: the agent does not open it"

# Version words as Japanese sellers write them (for searches on Japanese sites).
JP_VERSION_WORDS = [
    (("manga rare", "manga art", "manga", "comic parallel", "comic para"), "コミパラ"),
    (("super parallel", "sp parallel"), "スーパーパラレル"),
    (("alternate art", "alt art", "parallel", "aa"), "パラレル"),
    (("special", "sp"), "SP"),
    (("treasure rare", "tr"), "TR"),
    (("promo", "promotion"), "プロモ"),
    (("serialized", "serial", "numbered"), "シリアル"),
    (("sealed", "unopened"), "未開封"),
]
JP_WORD = dict((key, word) for keys, word in JP_VERSION_WORDS for key in keys)
JP_PHRASE_MAX = max(len(key.split()) for key in JP_WORD)

# Collections from before 2022 as Japanese sellers write them. Other collections get no word.
JP_LINE_WORDS = {
    "hyper-battle": "ハイパーバトル",
    "carddass-masters": "カードダスマスターズ",
    "visual-adventure": "ビジュアルアドベンチャー",
    "one-py-berry-match": "ベリーマッチ",
    "one-py-berry-match-w": "ベリーマッチW",
    "one-py-berry-match-ic": "ベリーマッチIC",
    "one-py-treasure-world": "トレジャーワールド",
    "kizuna-boost": "キズナブースト",
}

# Graders whose certificate page this tool points to. Same facts as
# bounty-check/references/graders.json (a test compares the two).
GRADERS = {
    "psa": {"name": "PSA", "pattern": r"^[0-9]{6,10}$", "usual": "6 to 10 digits",
            "template": "https://www.psacard.com/cert/{cert}",
            "lookup": "https://www.psacard.com/certverification"},
    "cgc": {"name": "CGC", "pattern": r"^[0-9]{6,12}$", "usual": "6 to 12 digits",
            "template": None, "lookup": "https://www.cgccards.com/certlookup/"},
    "bgs": {"name": "BGS", "pattern": r"^[0-9]{6,10}$", "usual": "6 to 10 digits",
            "template": None, "lookup": "https://www.beckett.com/grading/card-lookup"},
}
GRADER_ALIASES = {"beckett": "bgs", "bvg": "bgs", "bccg": "bgs", "csg": "cgc"}

# Currencies. A sign can stand for several: $ is read as US dollars unless --currency says else.
DOLLARS = ("USD", "AUD", "CAD", "SGD", "HKD", "NZD", "TWD", "MXN")
SIGN_CURRENCIES = {
    "$": DOLLARS, "US$": ("USD",), "A$": ("AUD",), "AU$": ("AUD",), "C$": ("CAD",),
    "CA$": ("CAD",), "S$": ("SGD",), "HK$": ("HKD",), "NZ$": ("NZD",), "NT$": ("TWD",),
    "€": ("EUR",), "£": ("GBP",), "¥": ("JPY", "CNY"), "円": ("JPY",), "元": ("CNY",),
    "₩": ("KRW",), "₱": ("PHP",), "฿": ("THB",), "RM": ("MYR",),
    "YEN": ("JPY",), "EURO": ("EUR",), "EUROS": ("EUR",), "POUND": ("GBP",), "POUNDS": ("GBP",),
    "DOLLAR": DOLLARS, "DOLLARS": DOLLARS, "RINGGIT": ("MYR",), "WON": ("KRW",), "BAHT": ("THB",),
}
ISO_CURRENCIES = frozenset(
    "USD EUR JPY GBP MYR SGD AUD CAD CHF HKD CNY KRW THB PHP IDR TWD NZD MXN BRL PLN SEK NOK DKK "
    "INR AED SAR VND CZK HUF RON TRY ZAR ILS CLP COP ARS PEN".split())
CURRENCY_WORD_HINTS = {"YEN": "JPY", "EURO": "EUR", "EUROS": "EUR", "DOLLAR": "USD", "DOLLARS": "USD",
                       "POUND": "GBP", "POUNDS": "GBP", "RM": "MYR", "RINGGIT": "MYR"}
NO_DECIMALS = frozenset(("JPY", "KRW", "VND", "IDR"))

LANGUAGES = {"jp": "jp", "ja": "jp", "jpn": "jp", "japanese": "jp", "japan": "jp",
             "en": "en", "eng": "en", "english": "en"}
# A card in another language: the word goes into the eBay searches, the only pages listed.
OTHER_LANGUAGES = {"zh": "chinese", "cn": "chinese", "chinese": "chinese",
                   "simplified-chinese": "simplified chinese", "traditional-chinese": "traditional chinese",
                   "ko": "korean", "kr": "korean", "korean": "korean", "fr": "french",
                   "french": "french", "th": "thai", "thai": "thai", "other": "other"}

MIN_SALES_FLOOR = 3
MIN_SALES_MAX = 100
INDEX_NAME = "cards-index.json"
WINDOW_DAYS_MAX = 365
SPREAD_LIMIT = Decimal("60")


class ToolError(Exception):
    pass


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

_DASHES = re.compile("[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uFE58\uFE63\uFF0D]")
_JAPANESE = re.compile("[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")


def plain(text):
    """Full-width forms to their plain form, dash variants to a hyphen, spaces single."""
    text = _DASHES.sub("-", unicodedata.normalize("NFKC", text or ""))
    return re.sub(r"\s+", " ", text).strip()


def letters_and_digits(text):
    return re.sub(r"[^A-Z0-9]", "", plain(text).upper())


def clean_words(text, limit=60):
    words = plain(text)
    if len(words) > limit:
        raise ToolError("Too long (%d characters, %d at most): %r" % (len(words), limit, words))
    if any(unicodedata.category(ch) in ("Cc", "Cs", "Co", "Cn") for ch in words):
        raise ToolError("Unreadable character in what you typed: type the words again.")
    return words


def jp_version(version):
    """Version words as Japanese sellers write them. Known words are translated, word by
    word and on whole words; the others are kept as typed."""
    words = (version or "").split()
    if not words:
        return ""
    keys = [w.lower().strip(",;") for w in words]
    out, i = [], 0
    while i < len(words):
        for size in range(min(JP_PHRASE_MAX, len(words) - i), 0, -1):
            word = JP_WORD.get(" ".join(keys[i:i + size]))
            if word:
                out.append(word)
                i += size
                break
        else:
            out.append(words[i].strip(",;"))
            i += 1
    kept = []
    for word in out:
        if word and (not kept or kept[-1] != word):
            kept.append(word)
    return " ".join(kept)


def grade_compact(grade):
    """'PSA 10' -> 'PSA10' (Japanese listings write the grade without a space)."""
    return re.sub(r"\s+", "", grade or "")


def join_words(*parts):
    return " ".join(p for p in (str(x).strip() for x in parts if x) if p)


def url_with(base, params):
    return base + "?" + urlencode(params)


def plural(count, word):
    return "%d %s%s" % (count, word, "" if count == 1 else "s")


def today_date():
    """Today, or the date in BOUNTY_TODAY (YYYY-MM-DD): the tests set it."""
    raw = os.environ.get("BOUNTY_TODAY")
    if raw:
        try:
            return dt.date.fromisoformat(raw)
        except ValueError:
            pass
    return dt.date.today()


# --------------------------------------------------------------------------
# the card: read with cardid.py, from the same card list
# --------------------------------------------------------------------------

_CARDID = []


def home_folder():
    """The home folder, or None where the environment defines none (a service, a container,
    a user id with no entry). Asked for only when a path really needs it."""
    try:
        return Path.home()
    except (RuntimeError, KeyError, OSError):
        return None


def _is_file(path):
    try:
        return path.is_file()
    except OSError:
        return False


def index_file(here=None):
    """The card list for cardid.py to read, found in the same order as cardid.py looks for it,
    without asking for the home folder while the copy next to this script is there.
    Returns a path, or None to let cardid.py search (and name the places it looked)."""
    if os.environ.get("BOUNTY_DATA_DIR"):
        return None                     # cardid.py reads that folder and only that one
    beside = Path(here or __file__).resolve().parent.parent / "data" / INDEX_NAME
    if _is_file(beside):
        return beside
    home = home_folder()
    if home is None:
        return beside                   # no home folder: the copy next to the script is the only place
    cached = home / ".cache" / "bounty-skill" / INDEX_NAME
    return cached if _is_file(cached) else None


def cardid():
    """cardid.py, the identifier that sits next to this file. One reading of codes for both."""
    if not _CARDID:
        path = Path(__file__).resolve().parent / "cardid.py"
        spec = importlib.util.spec_from_file_location("bounty_cardid_for_links", str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _CARDID.append(module)
    return _CARDID[0]


_PRICE_SHAPE = re.compile(
    r"^(?:[$€£¥]\s*[0-9][0-9.,]*"
    r"|[0-9][0-9.,]*\s*(?:YEN|JPY|USD|EUR|GBP|MYR|DOLLARS?|EUROS?|円)"
    r"|[0-9]+[.,][0-9]+(?:[.,][0-9]+)*"
    r"|[0-9]{5,})$", re.I)
NOT_A_CODE = ("This does not look like a card code: %r. A price goes to comps --sale, a listing "
              "title goes to cardid.py parse.")


def unknown_code(text):
    """A code the card list does not know, tidied for the searches. Refuses what is clearly
    not a code: a price, several words, a listing title."""
    code = plain(text).upper()
    if _PRICE_SHAPE.match(code):
        raise ToolError(NOT_A_CODE % text)
    if " " in code:
        raise ToolError("%r is not a code of the card list and has several words. Give the code "
                        "alone: version words go to --version, a listing title goes to "
                        "cardid.py parse." % text)
    if len(code) > 24 or not re.match(r"^[A-Z0-9][A-Z0-9._/-]*$", code):
        raise ToolError(NOT_A_CODE % text)
    return code


def resolve(typed, page_lang="en", index=None):
    """The card behind what was typed, as the card list knows it. index: a card list already
    loaded with cardid.py (the tests pass one), else the list is loaded here.

    Returns a dict: code (the spelling used in the searches), cards (every version the list
    holds, as cardid.py describes them), versions and different_cards (counts), selected and
    focus (one card, or None), era ('modern', 'vintage' or None), match, notes, stamp (date of
    the list) and problem (one sentence when the list could not be used)."""
    text = plain(typed)
    if not text or not re.search(r"[A-Za-z0-9]", text) or len(text) > 200:
        raise ToolError("Give a card code such as OP05-119, ST01-012, P-001 or C-A2.")
    card = {"typed": typed, "code": None, "cards": [], "versions": 0, "different_cards": 0,
            "selected": None, "focus": None, "era": None, "match": "none", "notes": [],
            "stamp": None, "problem": None}
    found = None
    try:
        tool = cardid()
        if index is None:
            where = index_file()
            index = tool.load_index(str(where) if where else None)
        found = tool.lookup_code(index, text, lang=page_lang)
    except Exception as error:      # list missing, unreadable or damaged; cardid.py missing
        card["problem"] = re.sub(r"\s+", " ", str(error)).strip() or type(error).__name__
    if found:
        card["stamp"] = found.get("index")
        card["notes"] = list(found.get("notes") or [])
        card["match"] = found.get("match") or "none"
        cards = list(found.get("cards") or [])
        if cards and card["match"] != "loose":
            same_spelling = any(plain(c["code"]).upper() == text.upper() for c in cards)
            same_letters = any(letters_and_digits(c["code"]) == letters_and_digits(text) for c in cards)
            if _PRICE_SHAPE.match(text) and not same_spelling:
                raise ToolError(NOT_A_CODE % typed)
            if " " in text and not same_letters and card["match"] != "path":
                raise ToolError("Give the code alone: %r. Version words go to --version, a listing "
                                "title goes to cardid.py parse." % typed)
        card["cards"] = cards
        counts = found.get("counts") or {}
        card["versions"] = counts.get("versions") or len(cards)
        card["different_cards"] = counts.get("cards") or (1 if cards else 0)
    cards = card["cards"]
    if not cards or card["match"] == "loose":
        card["code"] = unknown_code(text)
        return card
    card["selected"] = next((c for c in cards if c.get("selected")), None)
    if card["selected"] is not None or card["different_cards"] == 1:
        card["focus"] = card["selected"] or cards[0]
    eras = set(c.get("era") for c in cards)
    card["era"] = card["focus"]["era"] if card["focus"] else (eras.pop() if len(eras) == 1 else None)
    if card["focus"]:
        card["code"] = card["focus"]["code"]
    else:
        spellings = []
        for c in cards:
            if c["code"] not in spellings:
                spellings.append(c["code"])
        card["code"] = next((s for s in spellings if s.upper() == text.upper()), spellings[0])
    return card


def index_note(stamp):
    """One line when the card list is old enough to miss recent sets, or carries no date."""
    if not stamp:
        return None
    if stamp.get("age_days") is None:
        return ("The card list of this skill carries no readable date: it may miss recent sets. "
                "Update the skill (see Updates in the README).")
    if stamp.get("stale"):
        return ("The card list of this skill dates from %s (%d days ago). Sets released after that "
                "date are missing: update the skill (see Updates in the README)."
                % (str(stamp.get("generated"))[:10], stamp["age_days"]))
    return None


def search_words(code, focus=None, era=None, lang=None, version=None, grade=None, name=None):
    """(western, japanese): the words for the Western and for the Japanese marketplaces.
    A modern code is enough by itself. A code from before 2022 is short and shared between
    collections, so the collection and the name go with it."""
    lang = (lang or "").lower()
    focus = focus or {}
    language_word = "japanese" if lang == "jp" else "" if lang in ("", "en", "other") else lang
    said = " %s " % " ".join((version or "").lower().split())
    if language_word and " %s " % language_word in said:
        language_word = ""              # the version words already say the language
    jp_name = name if name and _JAPANESE.search(name) else None
    if era == "vintage":
        list_name = focus.get("name") or ""
        if len(list_name.split()) > 3:
            list_name = ""
        list_name_ja = focus.get("name_ja") or ""
        if " " in list_name_ja.strip():
            list_name_ja = ""
        western = join_words("one piece", focus.get("line_name"), code, name or list_name, version,
                             grade, language_word)
        japanese = join_words("ワンピース", JP_LINE_WORDS.get(focus.get("line")), code,
                              jp_name or list_name_ja, jp_version(version), grade_compact(grade))
    else:
        western = join_words(code, name, version, grade, language_word)
        japanese = join_words(code, jp_name, jp_version(version), grade_compact(grade))
    return western, japanese


# --------------------------------------------------------------------------
# the links
# --------------------------------------------------------------------------

def grader_key(grader):
    """psa, cgc or bgs for what was typed (an alias counts), or a one-line refusal."""
    key = (grader or "psa").strip().lower()
    key = GRADER_ALIASES.get(key, key)
    if key not in GRADERS:
        raise ToolError("Grader %r: this tool knows psa, cgc and bgs. For another grader run "
                        "fakecheck.py slab (bounty-check)." % grader)
    return key


def cert_link(grader, cert):
    """The entry for the grader's own record of a slab. PSA has an address with the number in
    it. For the other graders the lookup page is given and the user types the number."""
    info = GRADERS[grader_key(grader)]
    number = re.sub(r"\s+", "", plain(str(cert)))
    if not re.match(r"^[A-Za-z0-9-]{4,20}$", number):
        raise ToolError("A certificate number is 4 to 20 letters and digits: %r" % cert)
    if not re.match(r"^[0-9]+$", number):
        raise ToolError("A %s certificate number has digits only: %r. Read it again on the label."
                        % (info["name"], cert))
    bring_back = "card, grade and certificate number must match the slab and the listing"
    if not re.match(info["pattern"], number):
        bring_back += (". %s does not look like a usual %s number (%s): read it again on the label"
                       % (number, info["name"], info["usual"]))
    if info["template"]:
        url, how, status = info["template"].format(cert=quote(number)), YOU, STANDARD
    else:
        url, status = info["lookup"], LOOKUP_ONLY
        how = "open it yourself and type the number %s: the agent does not open it" % number
    return {"group": "grading", "site": "%s certificate lookup" % info["name"],
            "shows": "the grader's own record of this slab", "kind": "certificate", "url": url,
            "how": how, "bring_back": bring_back, "address": status, "cards": "any",
            "eras": "all"}


# The codes the Japan tool (bounty-japan) reads the Yuyu-tei price of: the same forms japan.py
# accepts. Any other code (a card from before 2022, a code the list does not hold) it refuses.
JAPAN_TOOL_CODE = re.compile(r"^(?:(?:OP|ST|EB|PRB)-?[0-9]{2}-?[0-9]{3}|P-?[0-9]{3})$")


def japan_tool_reads(code, era=None):
    """True when bounty-japan reads the Yuyu-tei price of this code."""
    if era == "vintage":
        return False
    shape = unicodedata.normalize("NFKC", code or "").strip().upper()
    return bool(JAPAN_TOOL_CODE.match(re.sub(r"[\s_]+", "", shape)))


def build_links(code, name=None, version=None, grade=None, lang=None, cert=None,
                grader="psa", tcgplayer_url=None, cardmarket_id=None, words=None, era=None):
    """The list of pages to open for one card. Each entry says what the page shows (sold,
    asking, certificate), who opens it, what to bring back, which cards trade there ("cards":
    jp for Japanese marketplaces, en for English-only catalogues, both for the sites that list
    Japanese and English cards, any for eBay, where a card in any language is sold) and which
    eras it lists ("eras": modern for the catalogues of the card game, all for marketplaces).
    era: 'vintage' for a card from before 2022, which the Japan tool does not read."""
    lang = (lang or "").lower()
    western, japanese = words or search_words(code, lang=lang, version=version, grade=grade,
                                              name=name)
    links = []

    def add(group, site, shows, kind, url, how, bring_back, status, cards="both", eras="modern"):
        links.append({"group": group, "site": site, "shows": shows, "kind": kind, "url": url,
                      "how": how, "bring_back": bring_back, "address": status, "cards": cards,
                      "eras": eras})

    # ---- sold prices -----------------------------------------------------
    add("sold", "eBay, sold listings", "what buyers paid, with the date of each sale", "sold",
        url_with("https://www.ebay.com/sch/i.html",
                 [("_nkw", western), ("LH_Sold", "1"), ("LH_Complete", "1"), ("_sop", "13")]),
        YOU_ONLY,
        "the last sales that are this exact version, language and grade: date and price of each",
        STANDARD, "any", eras="all")
    add("sold", "SNKRDUNK (Japan), English site",
        "the Japanese marketplace: sale history per grade on the card page", "sold",
        url_with("https://snkrdunk.com/en/search/result", [("keyword", code)]),
        YOU, "open the right card, then the last sales for your grade: date and price",
        CHECKED, "jp")
    add("sold", "SNKRDUNK (Japan), Japanese site", "the same card pages, prices in yen", "sold",
        url_with("https://snkrdunk.com/search", [("keywords", code)]),
        YOU, "the last sales in yen for your grade", CHECKED, "jp")
    add("sold", "Mercari Japan, sold items", "items already sold on Mercari Japan", "sold",
        url_with("https://jp.mercari.com/search", [("keyword", japanese), ("status", "sold_out")]),
        YOU_ONLY, "the sold items that match the photo of your version: price, and date if shown",
        STANDARD, "jp", eras="all")
    add("sold", "Yahoo! Auctions Japan, closed auctions", "closing prices of finished auctions",
        "sold",
        url_with("https://auctions.yahoo.co.jp/closedsearch/closedsearch",
                 [("p", japanese), ("va", japanese)]),
        YOU_ONLY, "the closing prices of auctions for the same version, with their dates",
        STANDARD, "jp", eras="all")
    add("sold", "PriceCharting", "ungraded, grade 9 and PSA 10 values with a list of sales",
        "sold",
        url_with("https://www.pricecharting.com/search-products",
                 [("q", join_words(code, "one piece")), ("type", "prices")]),
        YOU, "the page of your exact version: the sales list for your grade (date, price)",
        STANDARD)
    if tcgplayer_url:
        add("sold", "TCGplayer, product page", "latest sales of this exact English printing",
            "sold", tcgplayer_url, YOU, "the latest sales shown on the page: date, condition, price",
            "address from the TCGplayer product list (tcgcsv)", "en")
    else:
        add("sold", "TCGplayer, search", "English cards: each printing has a page with latest sales",
            "sold",
            url_with("https://www.tcgplayer.com/search/one-piece-card-game/product",
                     [("productLineName", "one-piece-card-game"), ("q", code), ("view", "grid")]),
            YOU, "open your exact printing, then the latest sales: date, condition, price",
            STANDARD, "en")

    # ---- asking prices ---------------------------------------------------
    if cardmarket_id:
        add("asking", "Cardmarket, product page", "offers of European sellers for this product",
            "asking",
            url_with("https://www.cardmarket.com/en/OnePiece/Products", [("idProduct", str(cardmarket_id))]),
            YOU, "the lowest offers in your condition and language, and the price trend shown",
            STANDARD)
    add("asking", "Cardmarket, search", "every Cardmarket product with this number", "asking",
        url_with("https://www.cardmarket.com/en/OnePiece/Products/Search", [("searchString", code)]),
        YOU, "pick your expansion and version, then the lowest offers and the trend", STANDARD)
    if japan_tool_reads(code, era):
        yuyutei_how = "optional: the Japan tool (bounty-japan) already reads this shop for you"
        yuyutei_back = "nothing: use bounty-japan for the shop price and the buy-list price"
    else:                               # bounty-japan refuses this code: the user reads the shop
        yuyutei_how = YOU
        yuyutei_back = "price and stock of your exact version, if the shop lists it"
    add("asking", "Yuyu-tei (Japan, shop)", "shop asking price and stock", "asking",
        url_with("https://yuyu-tei.jp/sell/opc/s/search", [("search_word", code)]),
        yuyutei_how, yuyutei_back, CHECKED, "jp")
    add("asking", "Cardrush (Japan, shop)", "shop asking price and exact stock count", "asking",
        url_with("https://www.cardrush-op.jp/product-list", [("keyword", code)]),
        YOU, "price and stock of your exact version", CHECKED, "jp")
    add("asking", "eBay, for sale now, lowest price first", "what sellers ask today (not sales)",
        "asking",
        url_with("https://www.ebay.com/sch/i.html", [("_nkw", western), ("_sop", "15")]),
        YOU_ONLY, "the cheapest listings that are really this version: price, shipping, seller",
        STANDARD, "any", eras="all")
    add("asking", "Mercari Japan, for sale now, lowest price first",
        "items on sale on Mercari Japan", "asking",
        url_with("https://jp.mercari.com/search",
                 [("keyword", japanese), ("status", "on_sale"), ("sort", "price"), ("order", "asc")]),
        YOU_ONLY, "the cheapest items whose photo shows your version: price and condition words",
        STANDARD, "jp", eras="all")
    add("asking", "Yahoo! Auctions Japan, running auctions, lowest price first",
        "auctions and fixed-price items open now", "asking",
        url_with("https://auctions.yahoo.co.jp/search/search",
                 [("p", japanese), ("va", japanese), ("s1", "cbids"), ("o1", "a")]),
        YOU_ONLY, "current price, end time, and whether a buy-now price is set", STANDARD, "jp",
        eras="all")

    # ---- grading ---------------------------------------------------------
    if cert:
        links.append(cert_link(grader, cert))
    return links


def scope_links(links, lang=None, all_sites=False, era=None):
    """Keep the sites where this card trades. Returns (kept, left out for the language, left
    out for the era). A card from before 2022 keeps the marketplaces and leaves the catalogues
    of the modern game out. A card that is neither Japanese nor English keeps eBay only: the
    other sites were looked at for Japanese and English cards. With all_sites nothing is left
    out."""
    lang = (lang or "").lower()
    if all_sites:
        return list(links), [], []
    wanted = None if not lang else ("any", "both", lang) if lang in ("jp", "en") else ("any",)
    kept, by_language, by_era = [], [], []
    for link in links:
        if era == "vintage" and link.get("eras", "all") == "modern":
            by_era.append(link["site"])
        elif wanted and link.get("cards", "both") not in wanted:
            by_language.append(link["site"])
        else:
            kept.append(link)
    return kept, by_language, by_era


def short_names(sites):
    names = []
    for site in sites:
        short = re.split(r",| \(", site)[0]
        if short not in names:
            names.append(short)
    return ", ".join(names)


def card_warnings(card, version, lang, by_language=(), by_era=()):
    """The lines printed under the title: what is not settled, what was left out and why."""
    lines = []
    code, cards = card["code"], card["cards"]
    if card["problem"]:
        lines.append("! The card list could not be used: %s No Bountypedia page is listed and the "
                     "searches use the code as typed." % (card["problem"].rstrip(".") + "."))
    elif not cards:
        lines.append("! %s is not in the Bountypedia card index. Check the code with cardid.py "
                     "before you trust these searches." % code)
    elif card["match"] == "loose":
        lines.append("! No card has the code exactly as typed. The cards under 1 are the closest: "
                     "check the code on the card, then run again with the right one.")
    for note in card["notes"]:
        lines.append("! " + note)
    several = card["different_cards"] > 1 and card["focus"] is None and card["match"] != "loose"
    if several:
        lines.append("! %d different cards carry the code %s. The searches below cannot tell them "
                     "apart: run again with the address of your card (the list under 1) in place "
                     "of the code." % (card["different_cards"], code))
    if not version:
        if card["selected"] is not None:
            lines.append("! No version words given: the searches use the code alone. Add --version "
                         "with the words sellers write (manga, alternate art, SP) so that the "
                         "listings match your card.")
        elif not (cards and card["versions"] == 1 and card["match"] != "loose") and not several:
            lines.append("! No version given: one card number carries several cards. Settle the "
                         "version first (cardid.py code lists them), or the pages below will mix "
                         "their prices.")
    if not lang and card["era"] != "vintage":
        lines.append("! No language given: Japanese and English copies of the same art sell at "
                     "different prices. Compare like with like.")
    if by_language:
        why = ("an English card, because these sites trade Japanese cards" if lang == "en"
               else "a Japanese card, because these sites list English cards only" if lang == "jp"
               else "a card that is neither Japanese nor English, because these sites were only "
                    "looked at for Japanese and English cards")
        lines.append("Left out for %s: %s. Add --all-sites to list them."
                     % (why, short_names(by_language)))
    if by_era:
        lines.append("Left out for a card from before 2022, because these sites list the modern "
                     "card game and were not checked for older cards: %s. Add --all-sites to list "
                     "them." % short_names(by_era))
    if lang and lang not in ("jp", "en"):
        lines.append("! A sale counts only when the listing shows the language of your card: the "
                     "same art in Japanese or in English sells at another price.")
    if card["era"] == "vintage" and card["focus"] is not None:
        lines.append("A card from before 2022: the searches carry the collection and the name, "
                     "because the code alone is too short. If a search comes back empty, take "
                     "words out.")
    note = index_note(card["stamp"])
    if note:
        lines.append("! " + note)
    return lines


def page_rows(card, limit=12):
    """The Bountypedia pages of the code, one per line."""
    cards = card["cards"]
    with_names = card["different_cards"] > 1 or card["match"] == "loose"
    rows = []
    for item in cards[:limit]:
        where = item.get("set_name") or item.get("set") or ""
        if item.get("era") == "vintage":
            where = join_words(item.get("line_name"), ("> " + where) if where else "")
        bits = [item["slug"]]
        if with_names:
            bits.append(item.get("name") or "(no name)")
        bits += [item.get("rarity") or "rarity not recorded", where, item["url"]]
        rows.append("  %s %s" % (">" if item.get("selected") else " ", " | ".join(b for b in bits if b)))
    if len(cards) > limit:
        rows.append("    ... and %d more: cardid.py code %s lists them all"
                    % (len(cards) - limit, card["code"]))
    return rows


def pages_payload(card):
    if card["problem"]:
        return None
    return [{"slug": c["slug"], "name": c.get("name"), "rarity": c.get("rarity"), "set": c.get("set"),
             "set_name": c.get("set_name"), "collection": c.get("line_name"), "era": c.get("era"),
             "selected": bool(c.get("selected")), "url": c["url"]} for c in card["cards"]]


GROUP_TITLES = [
    ("sold", "2. LAST SALES: what buyers really paid. These are the numbers to use."),
    ("asking", "3. CHEAPEST LISTINGS NOW: what you can buy today. An asking price is a ceiling, "
               "never a sale."),
    ("grading", "THE SLAB: the grader's own record."),
]


def address_tag(link):
    return "[address checked]" if link["address"] == CHECKED else "[address not checked]"


def render_links(card, links, grade, version, lang, warnings=()):
    code, cards = card["code"], card["cards"]
    lines = []
    described = join_words(code, version, grade, "(Japanese)" if lang == "jp" else
                           "(English)" if lang == "en" else
                           "(language: %s)" % lang if lang else "")
    focus = card["focus"]
    if focus and focus.get("era") == "vintage":
        described += " | %s" % ", ".join(
            x for x in (focus.get("name"), focus.get("line_name"), focus.get("set_name")) if x)
    lines.append("THE BOUNTY LINKS for %s" % described)
    lines.append("This tool opens nothing and reads nothing: it builds the addresses, you open them.")
    lines.extend(warnings)
    lines.append("")
    if card["problem"]:
        lines.append("1. THE CARD: no Bountypedia page listed, because the card list could not be "
                     "read.")
    elif not cards:
        lines.append("1. THE CARD: no Bountypedia page for this code. Run cardid.py to check it.")
    else:
        if card["match"] == "loose":
            lines.append("1. THE CARD: the closest codes on Bountypedia")
        elif card["different_cards"] > 1:
            lines.append("1. THE CARD: %d different cards carry this code on Bountypedia. Yours "
                         "is one of them." % card["different_cards"])
        else:
            lines.append("1. THE CARD: what it is, on Bountypedia (%s of %s)"
                         % (plural(card["versions"], "version"), code))
        if card["selected"] is not None:
            lines.append("  The line marked > is the version you typed.")
        lines.extend(page_rows(card))
    for key, title in GROUP_TITLES:
        group = [l for l in links if l["group"] == key]
        if not group:
            continue
        lines.append("")
        lines.append(title)
        for link in group:
            lines.append("  %s: %s %s" % (link["site"], link["shows"], address_tag(link)))
            lines.append("    %s" % link["url"])
            lines.append("    How: %s." % link["how"])
            lines.append("    Bring back: %s." % link["bring_back"])
    example = "JPY" if (lang == "jp" or card["era"] == "vintage") else "USD"
    lines.append("")
    lines.append("Then: note 3 sales or more of the SAME version, language and grade, with their "
                 "dates. Keep the sales of one currency together and run, for example")
    lines.append("  links.py comps --currency %s --sale 2026-12-01:16200 --sale 2026-11-20:15800 "
                 "--sale 2026-11-02:17000" % example)
    lines.append("Fewer than 3 sales in the last 90 days means a thin market: a range, not a price.")
    lines.append("[address checked]: opened on %s and it answered. [address not checked]: the usual "
                 "address of the site, never opened by a script because the site refuses scripted "
                 "reads. If one fails, type the words in the site's own search box."
                 % PATTERNS_CHECKED)
    return "\n".join(lines)


# --------------------------------------------------------------------------
# comps: the sold prices the user brings back
# --------------------------------------------------------------------------

Sale = namedtuple("Sale", "day price currencies text")

PRICE_FORMS = "Write the number alone or with its currency: 16200, 16,200.50, ¥230,000, 95 EUR."
_CURRENCY_TOKEN = r"(?:[A-Za-z]{1,2}\$|[$€£¥₩₱฿円元]|[A-Za-z]{2,7})"
_AMOUNT = re.compile(
    r"^(?P<pre>" + _CURRENCY_TOKEN + r")?\s*"
    r"(?P<whole>[0-9]{1,3}(?:[ ,][0-9]{3})+|[0-9]+)"
    r"(?:\.(?P<cents>[0-9]{1,2}))?"
    r"\s*(?P<post>" + _CURRENCY_TOKEN + r")?$")
_ISO_DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_OTHER_DATE = re.compile(
    r"^(?:[0-9]{1,4}[/.-][0-9]{1,2}[/.-][0-9]{1,4}|" + _MONTH + r"\.?\s*[0-9]{1,2}|[0-9]{1,2}\s+"
    + _MONTH + r")", re.I)


def token_currencies(token):
    """The currencies a sign, a word or a code can stand for, or None when it is none."""
    key = token.upper()
    if key in SIGN_CURRENCIES:
        return tuple(SIGN_CURRENCIES[key])
    if key in ISO_CURRENCIES:
        return (key,)
    return None


def parse_amount(text):
    """A money amount typed by a person -> (Decimal, currencies or None).
    Read: 16200, 16,200, 230 000, $16,200.50, ¥230,000, 95 EUR, 16200円.
    Refused, never guessed: 1.250,00 and 12,5 (decimal comma), 9.800 (three digits after a dot),
    1.5k and 23万 (short forms), and any text around the number such as '16200 (PSA 10)'."""
    raw = plain(text)
    if not raw or not re.search(r"[0-9]", raw):
        raise ToolError("Not a price: %r. %s" % (text, PRICE_FORMS))
    if re.match(r"^-\s*[0-9]", raw):
        raise ToolError("A sale price must be above zero: %r" % text)
    match = _AMOUNT.match(raw)
    if not match:
        if re.search(r"[0-9]\s*[kKmM]$", raw) or "万" in raw or "千" in raw:
            raise ToolError("Write the full number: %r is not read (230000, not 230k or 23万)." % text)
        comma_last = "," in raw and "." in raw and raw.rfind(",") > raw.rfind(".")
        decimal_comma = re.search(r"(^|[^0-9.,])[0-9]+,[0-9]{1,2}($|[^0-9.,])", raw)
        three_after_dot = re.search(r"(^|[^0-9.,])[0-9]{1,3}\.[0-9]{3}($|[^0-9.,])", raw)
        if comma_last or decimal_comma or three_after_dot or raw.count(".") > 1:
            raise ToolError("Ambiguous price %r: write decimals with a dot and thousands without "
                            "a dot, such as 9800 or 1250.50" % text)
        raise ToolError("Not a price: %r. %s" % (text, PRICE_FORMS))
    currencies = None
    for token in (match.group("pre"), match.group("post")):
        if not token:
            continue
        found = token_currencies(token)
        if found is None:
            raise ToolError("Not a price: %r. %s" % (text, PRICE_FORMS))
        currencies = found if currencies is None else tuple(c for c in currencies if c in found)
        if not currencies:
            raise ToolError("Two currencies in one price: %r" % text)
    digits = re.sub(r"[ ,]", "", match.group("whole"))
    if len(digits.lstrip("0")) > 12:
        raise ToolError("Not a price (more than 12 digits): %r" % text)
    try:
        value = Decimal(digits + ("." + match.group("cents") if match.group("cents") else ""))
    except InvalidOperation:
        raise ToolError("Not a price: %r. %s" % (text, PRICE_FORMS))
    if value <= 0:
        raise ToolError("A sale price must be above zero: %r" % text)
    return value, currencies


def parse_sale(text):
    """'2026-12-01:16200' or '16200' -> Sale(day or None, price, currencies or None, text)."""
    raw = plain(text)
    match = re.match(r"^(" + _ISO_DATE + r")\s*(?:[:=,;]\s*|\s+)(\S.*)$", raw)
    if match:
        try:
            day = dt.date.fromisoformat(match.group(1))
        except ValueError:
            raise ToolError("Not a date (YYYY-MM-DD): %r" % match.group(1))
        price, currencies = parse_amount(match.group(2))
        return Sale(day, price, currencies, raw)
    if re.match(r"^" + _ISO_DATE + r"\s*[:=,;]?$", raw):
        raise ToolError("No price after the date: %r. Write --sale YYYY-MM-DD:price." % text)
    other = _OTHER_DATE.match(raw)
    if other:
        raise ToolError("Not a date (YYYY-MM-DD): %r. Write --sale YYYY-MM-DD:price."
                        % other.group(0))
    price, currencies = parse_amount(raw)
    return Sale(None, price, currencies, raw)


def settle_currency(stated, sales):
    """One currency for all the sales, or a one-line refusal. Returns (code, note or None).
    The tool converts nothing, so sales in two currencies never go into one median."""
    flag = None
    if stated:
        flag = stated.strip().upper()
        if flag in CURRENCY_WORD_HINTS or not re.match(r"^[A-Z]{3}$", flag):
            hint = CURRENCY_WORD_HINTS.get(flag)
            raise ToolError("--currency is a 3-letter code such as USD, EUR or JPY: %r%s"
                            % (stated, " (did you mean %s?)" % hint if hint else ""))
    marked = [sale for sale in sales if sale.currencies]
    if flag:
        for sale in marked:
            if flag not in sale.currencies:
                raise ToolError("The sale %r is written in %s, but --currency says %s. Give the "
                                "sales of one currency together." % (sale.text, " or ".join(sale.currencies), flag))
        return flag, None
    if not marked:
        raise ToolError("Which currency are these prices in? Add --currency with its 3-letter "
                        "code, for example --currency USD, --currency JPY or --currency EUR.")
    common = set(marked[0].currencies)
    for sale in marked[1:]:
        common &= set(sale.currencies)
    if not common:
        seen = []
        for sale in marked:
            label = sale.currencies[0]
            if label not in seen:
                seen.append(label)
        raise ToolError("The sales mix currencies (%s). The tool converts nothing: give the sales "
                        "of one currency together." % ", ".join(seen))
    code = next(c for c in marked[0].currencies if c in common)
    note = None
    if len(common) > 1:
        note = ("the sign was read as %s: add --currency if these prices are in another currency"
                % code)
    return code, note


def median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def shown_percent(value, limit=None):
    """One decimal. A value above the limit never shows as the limit itself."""
    shown = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if limit is not None and value > limit and shown <= limit:
        shown = limit + Decimal("0.1")
    return shown


def compute_comps(sales, today, min_sales=3, window_days=90, keep_duplicates=False):
    """Median, range and a plain call on sold prices supplied by the user.

    The price is built on the dated sales of the last window_days only. Older sales and sales
    without a date are shown and left out. Calls: usable, wide (check first), thin (too few
    recent sales) and undated (enough sales, but their dates are missing)."""
    if not sales:
        raise ToolError("Give at least one --sale.")
    pairs = [(sale[0], sale[1]) for sale in sales]
    future = sorted(day for day, _ in pairs if day is not None and day > today)
    if future:
        raise ToolError("A sale is dated after today (%s): %s" % (today, future[0]))
    notes = []
    repeats = 0
    if not keep_duplicates:
        seen, unique = set(), []
        for day, price in pairs:
            if day is not None and (day, price) in seen:
                repeats += 1
                continue
            if day is not None:
                seen.add((day, price))
            unique.append((day, price))
        pairs = unique
        if repeats:
            notes.append("%s left out: same date and same price as a sale already counted. "
                         "If they are different sales, add --keep-duplicates"
                         % plural(repeats, "repeated sale"))
    recent = [(d, p) for d, p in pairs if d is not None and (today - d).days <= window_days]
    older = [(d, p) for d, p in pairs if d is not None and (today - d).days > window_days]
    undated = [p for d, p in pairs if d is None]
    enough = len(recent) >= min_sales
    used = recent if enough else [(d, p) for d, p in pairs]
    prices = [p for _, p in used]
    med, low, high = median(prices), min(prices), max(prices)
    spread = (high - low) / med * 100
    if enough:
        if spread > SPREAD_LIMIT:
            call = "wide"
            reason = ("lowest and highest sale are %s%% of the median apart: check that all sales "
                      "are the same version, language and grade" % shown_percent(spread, SPREAD_LIMIT))
        else:
            call = "usable"
            reason = ("%d sales in the last %d days, within %s%% of the median"
                      % (len(recent), window_days, shown_percent(spread)))
        if older:
            notes.append("%s left out of the price (%s to %s): older than %d days"
                         % (plural(len(older), "sale"), min(d for d, _ in older),
                            max(d for d, _ in older), window_days))
        if undated:
            notes.append("%s without a date left out of the price: add the date to count %s"
                         % (plural(len(undated), "sale"), "it" if len(undated) == 1 else "them"))
    elif len(pairs) < min_sales:
        call, reason = "thin", "only %s: fewer than %d" % (plural(len(pairs), "sale"), min_sales)
    elif undated and len(recent) + len(undated) >= min_sales:
        call = "undated"
        reason = ("%d of the %s have no date, so the tool cannot tell whether they are recent"
                  % (len(undated), plural(len(pairs), "sale")))
    else:
        call = "thin"
        reason = "only %s in the last %d days" % (plural(len(recent), "sale"), window_days)
        if older:
            reason += " (%d older)" % len(older)
    dated_used = [d for d, _ in used if d is not None]
    return {
        "count_given": len(sales), "count": len(pairs), "count_recent": len(recent),
        "count_older": len(older), "count_undated": len(undated), "repeats": repeats,
        "built_on": "recent" if enough else "all", "window_days": window_days,
        "min_sales": min_sales, "median": med, "low": low, "high": high,
        "spread_pct": shown_percent(spread, SPREAD_LIMIT if spread > SPREAD_LIMIT else None),
        "oldest": min(dated_used, default=None), "newest": max(dated_used, default=None),
        "call": call, "reason": reason, "notes": notes,
    }


def money(value, currency):
    quant = Decimal("1") if currency.upper() in NO_DECIMALS else Decimal("0.01")
    return "%s %s" % ("{:,}".format(value.quantize(quant, rounding=ROUND_HALF_UP)), currency.upper())


def exact_money(value, currency):
    """Like money(), but never rounds: the median of an even number of sales (100.015 USD) or a
    sale typed with more digits keeps every digit. Nothing is rounded away."""
    quant = Decimal("1") if currency.upper() in NO_DECIMALS else Decimal("0.01")
    if value == value.quantize(quant):
        return money(value, currency)
    return "%s %s" % (format(value.normalize(), ",f"), currency.upper())


def render_comps(result, currency, today):
    low, high = exact_money(result["low"], currency), exact_money(result["high"], currency)
    lines = ["SOLD PRICES YOU SUPPLIED (user-supplied, %s, read on %s)" % (currency.upper(), today)]
    lines.append("  sales counted     %d (%d in the last %d days)"
                 % (result["count"], result["count_recent"], result["window_days"]))
    if result["built_on"] == "recent":
        lines.append("  built on          the %s of the last %d days, %s to %s"
                     % (plural(result["count_recent"], "sale"), result["window_days"],
                        result["oldest"], result["newest"]))
    elif result["oldest"]:
        lines.append("  dates             %s to %s" % (result["oldest"], result["newest"]))
    if result["call"] == "usable":
        lines.append("  median            %s" % exact_money(result["median"], currency))
    lines.append("  lowest, highest   %s, %s" % (low, high))
    for note in result["notes"]:
        lines.append("  note: %s" % note)
    lines.append("")
    reason = result["reason"][:1].upper() + result["reason"][1:]
    if result["call"] == "usable":
        lines.append("CALL: usable. %s." % reason)
        lines.append("Use the median, %s, as the sold price of this exact version and grade."
                     % exact_money(result["median"], currency))
    elif result["call"] == "wide":
        lines.append("CALL: check first. %s." % reason)
        lines.append("Range: %s to %s. No single price until the sales are checked." % (low, high))
    elif result["call"] == "undated":
        lines.append("CALL: dates missing, no price yet. %s." % reason)
        lines.append("Range seen: %s to %s. Add the date of each sale (--sale YYYY-MM-DD:price) "
                     "and run again." % (low, high))
    else:
        lines.append("CALL: thin market, no price. %s." % reason)
        lines.append("Range seen: %s to %s. Do not use one number from this." % (low, high))
    lines.append("The tool cannot check that these sales are the same version, language and "
                 "grade: that check is yours.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

TCGPLAYER_PRODUCT = re.compile(
    r"^https://www\.tcgplayer\.com/product/[0-9]{1,12}(?:/[A-Za-z0-9._~%-]+)*/?"
    r"(?:\?[A-Za-z0-9._~%&=+-]*)?$")


def emit(payload, as_json, text):
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=1, default=str))
    else:
        print(text)


def card_links(code, version=None, grade=None, lang=None, cert=None, grader=None, name=None,
               page_lang="en", index=None, tcgplayer_url=None, cardmarket_id=None, all_sites=False):
    """The links of the card command for one card, in the order of this tool, kept to the
    language and the era of the card. Returns a dict: card, version, grade, name, lang, grader,
    words, links, by_language, by_era, warnings. cmd_card prints it; bounty.py calls it, so the
    two cannot drift apart. Raises ToolError on a refused input."""
    card = resolve(code, page_lang, index=index)
    version = clean_words(re.sub(r"[,;]+", " ", version)) if version else None
    grade = clean_words(grade, 20) if grade else None
    name = clean_words(name) if name else None
    lang = lang or None
    tcgplayer_url = (tcgplayer_url or "").strip() or None
    if tcgplayer_url and not TCGPLAYER_PRODUCT.match(tcgplayer_url):
        raise ToolError("--tcgplayer-url must be a TCGplayer product address, as prices.py --json "
                        "gives it (https://www.tcgplayer.com/product/<number>/<name>).")
    cardmarket_id = plain(str(cardmarket_id)) if cardmarket_id else None
    if cardmarket_id and not re.match(r"^[0-9]{1,9}$", cardmarket_id):
        raise ToolError("--cardmarket-id is the Cardmarket product number (digits only).")
    grader_used = grader_key(grader) if grader else "psa"
    words = search_words(card["code"], card["focus"], card["era"], lang, version, grade, name)
    found = build_links(card["code"], name=name, version=version, grade=grade, lang=lang,
                        cert=cert, grader=grader_used, tcgplayer_url=tcgplayer_url,
                        cardmarket_id=cardmarket_id, words=words, era=card["era"])
    kept, by_language, by_era = scope_links(found, lang, all_sites, card["era"])
    warnings = card_warnings(card, version, lang, by_language, by_era)
    if grader and not cert:
        warnings.append("! --grader %s without --cert: no lookup page is listed. Read the "
                        "certificate number on the slab label and run again with --cert <number>."
                        % grader_used)
    return {"card": card, "version": version, "grade": grade, "name": name, "lang": lang,
            "grader": grader_used, "words": words, "links": kept, "by_language": by_language,
            "by_era": by_era, "warnings": warnings}


def cmd_card(args):
    res = card_links(args.code, version=args.version, grade=args.grade, lang=args.lang,
                     cert=args.cert, grader=args.grader, name=args.name, page_lang=args.page_lang,
                     tcgplayer_url=args.tcgplayer_url, cardmarket_id=args.cardmarket_id,
                     all_sites=args.all_sites)
    card, version, grade, name, lang = res["card"], res["version"], res["grade"], res["name"], res["lang"]
    words, links, warnings = res["words"], res["links"], res["warnings"]
    by_language, by_era = res["by_language"], res["by_era"]
    checked = sum(1 for link in links if link["address"] == CHECKED)
    stamp = card["stamp"] or {}
    payload = {
        "tool": TOOL, "command": "card", "typed": args.code, "code": card["code"], "name": name,
        "version": version, "grade": grade, "language": lang, "era": card["era"],
        "card_list": {"found": bool(card["cards"]) and card["match"] != "loose",
                      "match": card["match"], "versions": card["versions"],
                      "different_cards": card["different_cards"],
                      "selected": (card["selected"] or {}).get("slug"), "problem": card["problem"]},
        "search_words": {"western": words[0], "japanese": words[1]},
        "addresses_checked_on": PATTERNS_CHECKED, "addresses_checked": checked,
        "addresses_not_checked": len(links) - checked,
        "network": "none: the tool builds addresses, the user opens them",
        "links": links, "sites_left_out": by_language + by_era,
        "sites_left_out_for_language": by_language, "sites_left_out_for_era": by_era,
        "bountypedia_pages": pages_payload(card), "warnings": warnings,
        "index_generated": stamp.get("generated"), "index_note": index_note(card["stamp"]),
        "next": "note 3 or more sales of the same version, language and grade, in one currency, "
                "then run comps",
    }
    emit(payload, args.json, render_links(card, links, grade, version, lang, warnings))
    return EXIT_OK


def cmd_comps(args):
    try:
        today = dt.date.fromisoformat(args.today) if args.today else today_date()
    except ValueError:
        raise ToolError("--today must be a date (YYYY-MM-DD): %r" % args.today)
    if args.min_sales < MIN_SALES_FLOOR:
        raise ToolError("--min-sales cannot go under %d: fewer sales do not make a price."
                        % MIN_SALES_FLOOR)
    if args.min_sales > MIN_SALES_MAX:
        raise ToolError("--min-sales is %d at most, not %d: give a number from %d to %d."
                        % (MIN_SALES_MAX, args.min_sales, MIN_SALES_FLOOR, MIN_SALES_MAX))
    if not 1 <= args.window_days <= WINDOW_DAYS_MAX:
        raise ToolError("--window-days is 1 to %d." % WINDOW_DAYS_MAX)
    sales = [parse_sale(text) for text in (args.sale or [])]
    if not sales:
        raise ToolError("Give at least one --sale.")
    currency, currency_note = settle_currency(args.currency, sales)
    result = compute_comps(sales, today, min_sales=args.min_sales, window_days=args.window_days,
                           keep_duplicates=args.keep_duplicates)
    if currency_note:
        result["notes"].append(currency_note)
    shown = dict(result)
    if result["call"] != "usable":
        shown["median"] = None          # no single number to pick up when the call is not usable
    payload = {
        "tool": TOOL, "command": "comps", "kind_of_number": "user-supplied sold prices",
        "currency": currency, "today": str(today),
        "result": {k: (str(v) if isinstance(v, (Decimal, dt.date)) else v) for k, v in shown.items()},
    }
    emit(payload, args.json, render_comps(result, currency, today))
    return EXIT_OK


def site_rows():
    """Every site the tool can send the user to, with what trades there."""
    sample = dict(version="manga", grade="PSA 10")
    rows, seen = [], set()
    listed = (build_links("OP05-119", **sample)
              + build_links("OP05-119", tcgplayer_url="https://www.tcgplayer.com/product/1",
                            cardmarket_id="1", **sample)
              + [cert_link(key, "12345678") for key in ("psa", "cgc", "bgs")])
    for link in listed:
        if link["site"] in seen:
            continue
        seen.add(link["site"])
        cards = {"jp": "Japanese cards", "en": "English cards",
                 "any": "cards in any language"}.get(link["cards"], "Japanese and English cards")
        eras = "the modern card game (2022 and later)" if link["eras"] == "modern" else "every era"
        how = link["how"]
        if link["group"] == "grading":
            how = re.sub(r" and type the number [0-9]+", " and type the number", how)
        rows.append({"site": link["site"], "shows": link["shows"], "kind": link["kind"],
                     "cards": cards, "eras": eras, "how": how, "address": link["address"]})
    return rows


def cmd_sites(args):
    rows = site_rows()
    lines = ["SITES THIS TOOL SENDS YOU TO (it reads none of them)"]
    for row in rows:
        lines.append("  %s [%s]" % (row["site"], row["kind"]))
        lines.append("    shows: %s" % row["shows"])
        lines.append("    for: %s, %s" % (row["cards"], row["eras"]))
        lines.append("    %s" % row["how"])
        lines.append("    %s" % row["address"])
    emit({"tool": TOOL, "command": "sites", "addresses_checked_on": PATTERNS_CHECKED, "sites": rows},
         args.json, "\n".join(lines))
    return EXIT_OK


def lang_value(text):
    key = re.sub(r"[\s_]+", "-", (text or "").strip().lower())
    if key in LANGUAGES:
        return LANGUAGES[key]
    if key in OTHER_LANGUAGES:
        return OTHER_LANGUAGES[key]
    raise argparse.ArgumentTypeError(
        "use jp for a Japanese card, en for an English card, or chinese, korean, french, thai "
        "or other for a card in another language, not %r" % text)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="links.py",
        description="Pre-filled links to the pages that show a card's real prices, and a "
                    "calculator for the sold prices you bring back. No network.")
    parser.add_argument("--version", action="version", version="links.py %s" % VERSION)
    sub = parser.add_subparsers(dest="command")

    card = sub.add_parser("card", help="the pages to open for one card")
    card.add_argument("code", help="code printed on the card (OP05-119, C-A2), a version as "
                                   "cardid.py names it (op05-119-p1) or its Bountypedia address")
    card.add_argument("--version", help="version words as sellers write them: manga, alternate art, SP, promo")
    card.add_argument("--grade", help='grade for graded cards, for example "PSA 10"')
    card.add_argument("--lang", type=lang_value,
                      help="jp or en, the language of the card: keeps the sites where it trades. "
                           "chinese, korean, french, thai or other: the eBay searches only")
    card.add_argument("--name", help="card name, added to the eBay searches. A card from before "
                                     "2022 gets its name from the card list")
    card.add_argument("--all-sites", action="store_true",
                      help="list every site, whatever the language and the era of the card")
    card.add_argument("--cert", help="certificate number of a slab")
    card.add_argument("--grader", help="psa, cgc or bgs, with --cert (psa when left out)")
    card.add_argument("--tcgplayer-url", help="exact TCGplayer product page: the url of the matching row in prices.py --json")
    card.add_argument("--cardmarket-id", help="Cardmarket product number: id_product of the matching row in prices.py --json")
    card.add_argument("--page-lang", choices=("en", "fr", "es", "it"), default="en",
                      help="language of the Bountypedia pages")
    card.add_argument("--json", action="store_true")
    card.set_defaults(func=cmd_card)

    comps = sub.add_parser("comps", help="median and confidence of sold prices you noted")
    comps.add_argument("--sale", action="append",
                       help="one sale: YYYY-MM-DD:price. Repeat the flag. A sale without a date "
                            "is shown but never makes a price")
    comps.add_argument("--currency", help="3-letter code of the currency of every sale: USD, JPY, "
                                          "EUR. Needed unless each price carries its sign")
    comps.add_argument("--today", help="date used for the recency check (default: today)")
    comps.add_argument("--min-sales", type=int, default=3, help="sales needed for a price (3 to 100)")
    comps.add_argument("--window-days", type=int, default=90, help="how far back a sale counts (1 to 365)")
    comps.add_argument("--keep-duplicates", action="store_true",
                       help="count two sales with the same date and price as two sales")
    comps.add_argument("--json", action="store_true")
    comps.set_defaults(func=cmd_comps)

    sites = sub.add_parser("sites", help="the sites, what each shows, who opens it")
    sites.add_argument("--json", action="store_true")
    sites.set_defaults(func=cmd_sites)
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code not in (0, None) else EXIT_OK
    if not getattr(args, "func", None):
        parser.print_help()
        return EXIT_USAGE
    try:
        return args.func(args)
    except ToolError as error:
        print("Error: %s" % error, file=sys.stderr)
        return EXIT_USAGE
    except Exception as error:      # never a traceback: one line, and no result printed as valid
        print("Error: links.py stopped on an unexpected problem (%s: %s). No result was produced."
              % (type(error).__name__, error), file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
