#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bounty.py: the one command of the bounty skill.

It prints the whole reply block: the card and its pages, the price of one printing in each
region, the cheapest listing, the links to open and the next step. The agent passes what the
user said as flags and prints the output as it is.

Commands
  bounty.py card <code> [flags]          the block for one card
  bounty.py <code> [flags]               the same
  bounty.py name "<words>" [--set S]     the block when the user has no code yet
  bounty.py sealed <set> [--product "<words>"] [--lang en|jp] [--country C]
  Common flags: --offline (read the price cache only), --json, --help.

It reads the card list with cardid.py, the prices with prices.py (tcgcsv.com,
downloads.s3.cardmarket.com and www.ecb.europa.eu, at most once a day, through the same cache)
and builds the links with links.py. It never opens a marketplace page.

Exit codes: 0 a block was printed, also when a source could not be read (its lines say
"no data"); 2 a usage error, in one line; 1 an unexpected problem, in one line.

Standard library only. Python 3.8+. Unofficial fan-made tool. Not financial advice.
"""

import sys

# The sibling scripts are imported below: no __pycache__ folder may appear inside the skill.
sys.dont_write_bytecode = True

import argparse  # noqa: E402
import datetime as dt  # noqa: E402
import inspect  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
from collections import OrderedDict  # noqa: E402
from decimal import Decimal, ROUND_HALF_UP  # noqa: E402
from pathlib import Path  # noqa: E402
from urllib.parse import urlparse  # noqa: E402

HERE = Path(__file__).resolve().parent
if not sys.path or sys.path[0] != str(HERE):
    sys.path.insert(0, str(HERE))

import cardid  # noqa: E402
import links  # noqa: E402
import prices  # noqa: E402

TOOL = "bounty.py"
VERSION = "0.1"
COL = 14  # the text of the block starts at this column
HEADER_WIDTH = 78
OLD_AFTER_DAYS = 7
TCG_HOST = "tcgcsv.com"
CM_HOST = "downloads.s3.cardmarket.com"

# --------------------------------------------------------------------------
# fixed words of the block
# --------------------------------------------------------------------------
NO_NETWORK = ("no data: no network in this sandbox. Allow tcgcsv.com, downloads.s3.cardmarket.com "
              "and www.ecb.europa.eu, then run again.")
GRADED_NO_DATA = "no data: the price files hold raw cards only"
OTHER_NO_DATA = "no data: the price files hold English and Japanese cards only"
VINTAGE_NO_DATA = "no data: the price files cover the modern game only"
JP_NO_SET = "not settled: the rows of a Japanese card are shown once its set is known"
JP_NO_ART = "not settled: the rows of a Japanese card are shown once its art is named"
NOT_PAIRED = "no data: no Cardmarket row is paired with this printing"
RAW_PREFIX = "Raw copy, not the price of the slab: "
NO_CHEAPEST = "not settled: no cheapest yet"
OPEN_LINKS = "not checked yet: open the links"
OPEN_CM = "not checked yet: open the Cardmarket link"
NO_REFERENCE = "no reference yet"
MEDIAN_REFERENCE = "the reference is the median of the last sales in part 2"
SHIPPING = ", before shipping and import costs"
FOR_REFERENCE = ", for reference"
OLD_DATA = ", old data"
NOT_CHECKED = "not checked yet"

NEXT_BOTH = "Which page above shows your card, and is it English or Japanese?"
NEXT_VERSION = "Which page above shows your card? Compare the picture, then tell me the set and the art."
NEXT_ART = "Which art is your copy: {}?"
NEXT_ART_WORDS = ("Which art is your copy? Name it as the seller or the slab label does, for example "
                  "alternate art or manga.")
NEXT_LANG = "Is your card English or Japanese?"
NEXT_SALES = ("Open the links, then bring back 3 sales or more of this exact card, same language and "
              "grade, each with its date, in one currency.")
NEXT_THIN = "Fewer than 3 recent sales is a thin market: bring more sales if the sites show any."
NEXT_WIDE = ("Check that every sale is this version, language and grade: they are too far apart to be "
             "one card.")
NEXT_UNDATED = "Give the date of each sale."
NEXT_CONDITION = "Tell me the condition of your copy: the prices of part 2 are for a clean one."
NEXT_DEAL = "Give me a listing or a price and I check the deal."
NEXT_CODE = "Which code is printed on your card? It is in a corner of the card, for example OP05-119."
NEXT_MORE_WORDS = "Add the set or one more word of the name: {} entries match."
NEXT_SEALED = "Which product and which language?"
FOOTER = ("Card list of {}. Estimate from public data, not financial advice. Nothing was bought, "
          "bid on, offered or listed.")

WHY = {
    "user": "the printing is named by the user's words, no picture was compared",
    "listing": "the printing is named by the listing's words, no picture was compared",
    "slab": "the printing is named by the slab label, no picture was compared",
    "photo": "the art was read on a photo, no page was compared",
}
WHY_ONE = "this code has one version and one printing"
WHY_SEALED = "set, product and language named by the user"

# The words people write for an art, and the variant name prices.py gives the TCGplayer row.
ART_SYNONYMS = {
    "alt art": "Alternate Art", "alternate art": "Alternate Art", "aa": "Alternate Art",
    "manga": "Manga", "manga rare": "Manga", "manga art": "Manga",
    "sp": "SP", "special": "SP",
    "sp gold": "SP Gold", "gold sp": "SP Gold",
    "wanted": "Wanted Poster", "wanted poster": "Wanted Poster",
    "base": "base", "regular": "base", "normal": "base",
    "reprint": "Reprint",
}

# Sealed products: the words people write, and the type prices.py gives the row.
PRODUCT_SYNONYMS = {
    "box": "booster box", "booster box": "booster box", "bb": "booster box",
    "booster display": "booster box", "display": "booster box",
    "case": "case", "box case": "case", "booster box case": "case", "carton": "case",
    "pack": "booster pack", "booster pack": "booster pack", "booster": "booster pack",
    "sleeved pack": "sleeved pack", "sleeved booster": "sleeved pack",
    "sleeved booster pack": "sleeved pack",
    "double pack": "double pack set", "double pack set": "double pack set",
    "deck": "deck", "starter deck": "deck",
}

# Cardmarket sells in the European Union, the EEA, the United Kingdom and Switzerland.
CARDMARKET_REGION = frozenset(
    "AT BE BG HR CY CZ DK EE FI FR DE GR EL HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE "
    "IS LI NO GB UK CH".split())

# ISO 3166-1 alpha-2: a --country that is not one of these is refused, never read as "abroad".
ISO_COUNTRIES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT
BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH
ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT
HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS
LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI
NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG
SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG
UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW
""".split())
COUNTRY_ALIASES = {"UK": "GB", "EL": "GR"}  # the codes the EU itself uses for these two

LANG_NAMES = {"en": "English", "jp": "Japanese", "chinese": "Chinese", "korean": "Korean",
              "french": "French", "thai": "Thai", "other": "another language",
              "simplified chinese": "Simplified Chinese", "traditional chinese": "Traditional Chinese"}

STATED = "Stated by the user, a listing, a photo or a slab label: leave it out when nobody stated it."


class UsageError(Exception):
    """A usage error: one plain line and exit code 2."""


class HelpWanted(Exception):
    """--help: the text to print, exit code 0."""


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def norm_set(text):
    """A set as typed, compared after removing case, hyphens and spaces: 'op-05' -> 'OP05'."""
    return re.sub(r"[\s_\-]+", "", str(text or "")).upper()


def show_set(code):
    """'OP05' -> 'OP-05', as the card list writes a set. Anything else is kept."""
    m = re.match(r"^([A-Z]{2,4})(\d{2})$", code or "")
    return "{}-{}".format(m.group(1), m.group(2)) if m else (code or "")


def amount(d, cur):
    """An amount as the price tools print it: '13,000.00 USD'."""
    return "{} {}".format(prices.money(d), cur)


def avg_text(name, d):
    return "{} {}".format(name, amount(d, "EUR")) if d is not None else "no {}".format(name)


def as_date(text):
    try:
        return dt.date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def today_of(today=None):
    """Today, or the date in BOUNTY_TODAY (YYYY-MM-DD), the same variable as links.py and cardid.py."""
    if today is not None:
        return today
    raw = os.environ.get("BOUNTY_TODAY")
    if raw:
        day = as_date(raw)
        if day is not None:
            return day
    return dt.date.today()


def section(label, lines):
    """Labels at column 0, text at column 14, continuation lines indented 14 spaces."""
    out = []
    for i, text in enumerate(lines):
        out.append((label.ljust(COL) if i == 0 else " " * COL) + text)
    return out


def header(today):
    day = today.isoformat()
    return "THE BOUNTY" + " " * max(1, HEADER_WIDTH - len("THE BOUNTY") - len(day)) + day


def first_sentence(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return re.split(r"(?<=[A-Za-z)])\.\s", text)[0].rstrip(".")


def reason_of(err, host):
    """The reason printed after 'no data: ' when a source could not be read."""
    if isinstance(err, prices.NoNetwork):
        return "{} could not be reached. Allow it, then run again".format(host)
    if isinstance(err, prices.CacheMiss):
        return "{} is not in the cache, run once without --offline".format(host)
    return first_sentence(err) or err.__class__.__name__


def art_key(text):
    """Art words compared after removing case, hyphens and extra spaces: 'Gold-Stamped' = 'gold stamped'."""
    return re.sub(r"[\s\-_]+", " ", (text or "").lower()).strip()


def art_target(words):
    """The variant name the user's art words stand for: 'alt-art' -> 'Alternate Art'."""
    key = art_key(words)
    return ART_SYNONYMS.get(key, key)


def longer_name(variant, target):
    """True when a variant holds the target words whole and says more: "SP Gold" for "SP",
    "Alternate Art + Gold-Stamped Signature" or "Super Alternate Art" for "Alternate Art". The
    words never name such a row (equality only), but they fit it: it is a candidate or a
    look-alike, never left out."""
    v, t = art_key(variant), art_key(target)
    if not t or v == t:
        return False
    return re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", v) is not None


def variant_name(row):
    name = row["variant"]
    if row.get("sub_count", 1) > 1 and row.get("sub_type"):
        name += " [{}]".format(row["sub_type"])
    return name


def pick_language(text):
    try:
        return links.lang_value(text)
    except argparse.ArgumentTypeError as e:
        raise UsageError("--lang: {}".format(e))


def lang_kind(lang):
    if not lang:
        return None
    return lang if lang in ("en", "jp") else "other"


class Parser(argparse.ArgumentParser):
    """argparse with a one-line error and no exit."""

    def error(self, message):
        raise UsageError("{}. Run bounty.py --help for the flags.".format(message))


def common_flags(p):
    p.add_argument("--offline", action="store_true", help="read the price cache only, open no connection")
    p.add_argument("--json", action="store_true",
                   help="one JSON object: block (the text), label, candidates, pages, links, next")
    p.add_argument("-h", "--help", action="store_true", help="show this help")


def card_parser():
    p = Parser(prog="bounty.py card", add_help=False, allow_abbrev=False,
               description="The block for one card. Every flag carries a fact. " + STATED)
    p.add_argument("code", nargs="?", help="the code printed on the card, for example OP05-119")
    p.add_argument("--set", help="the set of the copy, for example OP-05, op05 or PRB-01. " + STATED)
    p.add_argument("--art", help='the art or version words, for example "alternate art", "manga", '
                                 '"SP", "wanted poster", "base", "reprint". ' + STATED)
    p.add_argument("--lang", help="the language of the card: en, jp, chinese, korean, french, thai "
                                  "or other. " + STATED)
    p.add_argument("--grade", help='grader and grade of a graded card, for example "PSA 10". ' + STATED)
    p.add_argument("--raw", action="store_true",
                   help="the card is raw, not graded. With neither --grade nor --raw the block says "
                        "raw (assumed). " + STATED)
    p.add_argument("--condition", help="the condition of the copy, in the words given. " + STATED)
    p.add_argument("--page", help="the Bountypedia page (slug or address) the user says shows their "
                                  "copy. " + STATED)
    p.add_argument("--said-by", default="user", choices=("user", "listing", "photo", "slab"),
                   help="who named the printing: user (the default), listing, photo or slab. " + STATED)
    p.add_argument("--country", help="the user's country as an ISO code, for example US, FR or GB. "
                                     + STATED)
    p.add_argument("--sale", action="append",
                   help="one sale the user brought back, YYYY-MM-DD:amount. Repeat the flag, with "
                        "--currency. " + STATED)
    p.add_argument("--currency", help="the 3-letter currency of the --sale amounts, for example USD, "
                                      "EUR or JPY. " + STATED)
    p.add_argument("--buy", action="store_true",
                   help="the user asked where to buy or for the cheapest listing. " + STATED)
    p.add_argument("--grader", help="the grader of a slab: psa, cgc or bgs, with --cert. " + STATED)
    p.add_argument("--cert", help="the certificate number of a slab, with --grader. " + STATED)
    p.add_argument("--with-raw", action="store_true",
                   help="the user asked for the raw price next to a slab. " + STATED)
    common_flags(p)
    return p


def name_parser():
    p = Parser(prog="bounty.py name", add_help=False, allow_abbrev=False,
               description="The block when the user has no code yet: the codes that carry a name.")
    p.add_argument("words", nargs="*", help="the name as the user wrote it, for example shanks")
    p.add_argument("--set", help="the set of the copy, for example OP-09. " + STATED)
    common_flags(p)
    return p


def sealed_parser():
    p = Parser(prog="bounty.py sealed", add_help=False, allow_abbrev=False,
               description="The block for a sealed product: a box, a case, a pack.")
    p.add_argument("set", nargs="?", help="the set code, for example OP05")
    p.add_argument("--product", help='the product as named, for example "booster box", "case", '
                                     '"booster pack". ' + STATED)
    p.add_argument("--lang", help="en or jp, the language of the product. " + STATED)
    p.add_argument("--country", help="the user's country as an ISO code, for example US or FR. " + STATED)
    common_flags(p)
    return p


PARSERS = OrderedDict([("card", card_parser), ("name", name_parser), ("sealed", sealed_parser)])


def main_help():
    lines = [
        "usage: bounty.py card <code> [flags]      the block for one card",
        "       bounty.py <code> [flags]           the same",
        "       bounty.py name \"<words>\" [--set S] the block when the user has no code yet",
        "       bounty.py sealed <set> [--product \"<words>\"] [--lang en|jp] [--country C]",
        "",
        "The one command of the bounty skill. Pass what the user said as flags, then print the",
        "output as it is: it is the whole reply. Each flag carries a fact stated by the user, a",
        "listing, a photo or a slab label: leave it out when nobody stated it.",
        "Common flags: --offline (read the price cache only), --json, --help.",
        "bounty.py card --help, bounty.py name --help and bounty.py sealed --help list the flags.",
        "",
        "Exit codes: 0 a block was printed; 2 a usage error, in one line; 1 an unexpected problem.",
    ]
    return "\n".join(lines)


def parse_command(argv):
    """(command, options). A first argument that is not a command name is a code."""
    argv = list(argv)
    if not argv:
        raise UsageError("Give a card code, for example: bounty.py OP05-119. Run bounty.py --help "
                         "for the commands")
    if argv[0] in ("-h", "--help"):
        raise HelpWanted(main_help())
    command = argv[0] if argv[0] in PARSERS else "card"
    rest = argv[1:] if argv[0] in PARSERS else argv
    parser = PARSERS[command]()
    opts = parser.parse_args(rest)
    if opts.help:
        raise HelpWanted(parser.format_help())
    return command, opts


# --------------------------------------------------------------------------
# network: prices.Net with a memory of this run
# --------------------------------------------------------------------------
class BountyNet(prices.Net):
    """prices.Net (same cache, same pauses) that keeps each file it read during this run and the
    error of each host that failed, so that one blocked source leaves the other one readable."""

    def __init__(self, *args, **kwargs):
        prices.Net.__init__(self, *args, **kwargs)
        self.memo = {}
        self.failed = OrderedDict()

    def get(self, url, *args, **kwargs):
        if url in self.memo:
            return self.memo[url]
        try:
            result = prices.Net.get(self, url, *args, **kwargs)
        except prices.ToolError as e:
            self.failed.setdefault(urlparse(url).netloc, e)
            raise
        self.memo[url] = result
        return result


def make_net(offline):
    return BountyNet(offline=offline)


def read_card_prices(net, code):
    """gather() of prices.py for one code. A source that cannot be read leaves the other one.
    Returns (g or None, {'tcg': error, 'cm': error}, fx, units)."""
    errors = {}
    g = None
    try:
        g = prices.gather(net, code)
    except Exception as e:  # noqa: BLE001 - a source that fails never stops the block
        failed = getattr(net, "failed", {}) or {}
        if CM_HOST in failed and TCG_HOST not in failed:
            errors["cm"] = failed[CM_HOST]
            try:
                g = prices.gather(net, code, want_cm=False)
            except Exception as e2:  # noqa: BLE001
                errors["tcg"] = failed.get(TCG_HOST, e2)
        elif TCG_HOST in failed:
            errors["tcg"] = failed[TCG_HOST]
            try:
                g = prices.gather(net, code, want_tcg=False)
            except Exception as e2:  # noqa: BLE001
                errors["cm"] = failed.get(CM_HOST, e2)
        else:
            errors["tcg"] = errors["cm"] = e
    fx, units, fx_error = None, [], None
    if g is not None and g.get("tcg_rows") and g.get("cm_rows"):
        try:
            fx = prices.load_fx(net)
        except Exception as e:  # noqa: BLE001
            fx_error = e
        if fx is None and fx_error is None:  # load_fx gives None when the ECB file is not in the cache
            fx_error = "the ECB file is not in the cache"
        try:
            units = prices.build_units(g["tcg_rows"], g["cm_rows"], fx)[0]
        except Exception:  # noqa: BLE001
            units = []
    return g, errors, fx, units, fx_error


def load_updates():
    """updates.py from the same folder, or None when it is missing or broken."""
    try:
        import updates as module  # noqa: E402
        return module
    except KeyboardInterrupt:
        raise
    except BaseException:  # noqa: BLE001 - a missing or broken updates.py changes nothing, even a SystemExit
        return None


def update_text(updates_module, net):
    """updates.notice(state_dir), never raising. state_dir: the price cache folder this run reads,
    the folder `python updates.py` shows (updates.default_state_dir). No folder: no check."""
    module = updates_module if updates_module is not None else load_updates()
    if module is None:
        return None
    try:
        root = net.read_root() if hasattr(net, "read_root") else getattr(net, "root", None)
        if root is None:
            return None
        text = module.notice(str(root))
    except KeyboardInterrupt:
        raise
    except BaseException:  # noqa: BLE001 - a SystemExit from a broken module still prints the block
        return None
    if not isinstance(text, str) or not text.strip():
        return None
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------
# the card list
# --------------------------------------------------------------------------
def load_card_list():
    """(index or None, reason or None)."""
    try:
        return cardid.load_index(), None
    except Exception as e:  # noqa: BLE001
        return None, first_sentence(e) or e.__class__.__name__


def card_list_date(ix):
    if ix is None:
        return "unknown date"
    return str(ix.meta.get("generated") or "unknown date")[:10]


def set_label(ix, set_key):
    """How a set of the card list is named in the block: 'OP-05', 'Anniversary Sets',
    'Hyper Battle > Promotional Cards'."""
    code = prices.index_set_code(set_key)
    if code:
        return show_set(code)
    info = (ix.sets.get(set_key) if ix is not None else None) or {}
    line = set_key.split("/")[0]
    linfo = (ix.lines.get(line) if ix is not None else None) or {}
    name = info.get("name") or set_key
    if linfo.get("era") == "vintage" and linfo.get("name"):
        return "{} > {}".format(linfo["name"], name)
    return name


def resolve_card(ix, typed, list_problem):
    """The card behind what was typed. Returns a dict: code, modern (bool), era, name, versions
    (cardid's descriptions, in the order of the card list). A text that is not a code is a usage
    error."""
    raw = (typed or "").strip()
    if not raw:
        raise UsageError("Give a card code, for example: bounty.py OP05-119")
    modern = None
    try:
        modern = prices.normalize_code(raw)[0]
    except Exception:  # noqa: BLE001 - not a code of the modern game
        modern = None
    versions, code = [], modern
    if ix is not None:
        res = cardid.lookup_code(ix, modern or raw)
        cards = list(res.get("cards") or [])
        match = res.get("match")
        if modern:
            versions = [c for c in cards if cardid.norm_code(c["code"]) == cardid.norm_code(modern)]
        elif match == "loose" and cards:
            near = []
            for c in cards:
                if c["code"] not in near:
                    near.append(c["code"])
            raise UsageError("No card has the code {} exactly as typed. Closest in the card list: {}. "
                             "Run again with the code printed on the card".format(raw, ", ".join(near[:5])))
        elif cards and match in ("exact", "read-as", "slug", "path"):
            code = cards[0]["code"]
            versions = [c for c in cards if cardid.norm_code(c["code"]) == cardid.norm_code(code)]
    if not code:
        if re.search(r"[A-Z]{1,4}-?\d{2}-\d{3}", raw.upper()):
            raise UsageError("Give the code alone, for example OP05-119: {}. The art words go to --art, the set "
                             "to --set, the language to --lang".format(raw))
        if list_problem and not modern:
            raise UsageError("{} is not a code of the modern game, and the card list that would know an "
                             "older code could not be read ({})".format(raw, list_problem))
        raise UsageError("{} is not a card code. Give the code printed on the card, for example OP05-119 "
                         "or C-A2. For a name, run: bounty.py name \"{}\"".format(raw, raw))
    eras = set(v.get("era") for v in versions)
    era = "modern" if modern and (not versions or "modern" in eras) else ("vintage" if versions else None)
    names = []
    for v in versions:
        if v.get("name") and v["name"] not in names:
            names.append(v["name"])
    return {"code": code, "modern": bool(modern) and era == "modern", "era": era, "versions": versions,
            "names": names}


def resolve_page(ix, text, card):
    """The version the user matched, from a slug or an address. Not a page of the code: usage error."""
    if ix is None:
        raise UsageError("--page {} cannot be checked: the card list could not be read".format(text))
    want = (text or "").strip()
    hits = []
    found = ix.resolve_path(want)
    if found is not None:
        path = ix.path_of(found)
        hits = [v for v in card["versions"] if v["path"] == path]
    else:
        slug = want.strip("/").split("/")[-1].lower()
        hits = [v for v in card["versions"] if v["slug"].lower() == slug]
    if not hits:
        raise UsageError("--page {} is not a page of {}. Give one of the pages listed by: bounty.py {}".format(
            want, card["code"], card["code"]))
    if len(hits) > 1:
        raise UsageError("--page {}: several pages of {} carry this name. Give the address of the page".format(
            want, card["code"]))
    return hits[0]


# --------------------------------------------------------------------------
# the comps calculator of links.py
# --------------------------------------------------------------------------
def run_comps(sale_texts, currency, today):
    """The sales the user brought back, through links.py. Returns None when no sale was given."""
    if not sale_texts:
        return None
    try:
        sales = [links.parse_sale(text) for text in sale_texts]
        cur, _note = links.settle_currency(currency, sales)
        result = links.compute_comps(sales, today)
    except links.ToolError as e:
        raise UsageError("--sale: {}".format(e))
    result["currency"] = cur
    result["sales"] = sales
    return result


def exact_money(value, cur):
    """An amount of the user's sales with every digit kept: the median of an even number of sales
    is never rounded (100.015 USD)."""
    if hasattr(links, "exact_money"):
        return links.exact_money(value, cur)
    return links.money(value, cur)


def sale_number(value, cur):
    return exact_money(value, cur).rsplit(" ", 1)[0]


def last_sales_line(comps):
    if comps is None:
        return "Last sales: " + NOT_CHECKED
    cur = comps["currency"]
    call = comps["call"]
    if call == "usable":
        count = comps["count_recent"] if comps.get("built_on") == "recent" else comps["count"]
        return "Last sales: {}, {} sales from {} to {}, user-supplied".format(
            exact_money(comps["median"], cur), count, comps["oldest"], comps["newest"])
    if call == "thin":
        return "Last sales: {} to {}, {} sales: thin market, no price".format(
            sale_number(comps["low"], cur), exact_money(comps["high"], cur), comps["count"])
    if call == "wide":
        return "Last sales: {} to {}: check first".format(sale_number(comps["low"], cur),
                                                         exact_money(comps["high"], cur))
    return "Last sales: dates missing, no price yet"


def usable(comps):
    return comps is not None and comps["call"] == "usable"


# --------------------------------------------------------------------------
# links
# --------------------------------------------------------------------------
def card_links(ix, code, art, lang, grade, grader, cert):
    """The links of links.py for the card (links.card_links), scoped to its language and era, in
    links.py's order."""
    try:
        if hasattr(links, "card_links"):
            return links.card_links(code, version=art, grade=grade, lang=lang, cert=cert, grader=grader,
                                    index=ix)["links"]
        card = links.resolve(code, index=ix) if ix is not None else links.resolve(code)
        version = links.clean_words(re.sub(r"[,;]+", " ", art)) if art else None
        grade_words = links.clean_words(grade, 20) if grade else None
        words = links.search_words(card["code"], card["focus"], card["era"], lang, version, grade_words, None)
        kwargs = dict(name=None, version=version, grade=grade_words, lang=lang, cert=cert,
                      grader=grader or "psa", words=words)
        try:
            if "era" in inspect.signature(links.build_links).parameters:
                kwargs["era"] = card["era"]
        except (TypeError, ValueError):
            pass
        found = links.build_links(card["code"], **kwargs)
        kept, _lang_out, _era_out = links.scope_links(found, lang, False, card["era"])
    except links.ToolError as e:
        raise UsageError(str(e))
    return kept


def pick_links(all_links, sold, cardmarket, asking, grading, tcgplayer=False):
    """The links of LINKS, in links.py's order. tcgplayer: part 3 cites a TCGplayer low, so the
    TCGplayer link stays even when the last sales no longer need it."""
    out = []
    for link in all_links:
        group = link.get("group")
        site = link.get("site") or ""
        take = ((group == "sold" and (sold or (tcgplayer and site.startswith("TCGplayer"))))
                or (group == "asking" and (asking or (cardmarket and site.startswith("Cardmarket"))))
                or (group == "grading" and grading))
        if take:
            out.append(link)
    return out


# --------------------------------------------------------------------------
# the card block
# --------------------------------------------------------------------------
class CardBlock(object):
    """Everything one card block needs, worked out once, then printed."""

    def __init__(self, opts, today, ix, list_problem, card, net, preface=None):
        self.o = opts
        self.today = today
        self.ix = ix
        self.list_problem = list_problem
        self.card = card
        self.net = net
        self.preface = preface
        self.lang = pick_language(opts.lang) if opts.lang else None
        self.kind = lang_kind(self.lang)
        if opts.grade and opts.raw:
            raise UsageError("--grade and --raw say two different things: give one")
        self.graded = bool(opts.grade)
        self.grade = re.sub(r"\s+", " ", opts.grade).strip() if opts.grade else None
        self.art = re.sub(r"\s+", " ", opts.art).strip() if opts.art else None
        self.condition = re.sub(r"\s+", " ", opts.condition).strip() if opts.condition else None
        self.country = self.read_country(opts.country)
        self.cm_first = self.country in CARDMARKET_REGION
        self.abroad = self.country is not None and self.country != "US"
        self.page = resolve_page(ix, opts.page, card) if opts.page else None
        self.set_norm, self.set_shown = self.read_set()
        self.grader = self.read_grader()
        self.comps = run_comps(opts.sale, opts.currency, today)
        # price data
        self.g, self.errors, self.fx, self.units, self.fx_error = None, {}, None, [], None
        self.read_prices = card["modern"] and self.kind != "other"
        if self.read_prices:
            self.g, self.errors, self.fx, self.units, self.fx_error = read_card_prices(net, card["code"])
        self.notes = []
        self.set_matched = None
        self.art_matched = None
        self.settle()

    # ---- facts ----------------------------------------------------------
    @staticmethod
    def read_country(text):
        if not text:
            return None
        code = re.sub(r"[\s.]+", "", text).upper()
        code = COUNTRY_ALIASES.get(code, code)
        if not re.match(r"^[A-Z]{2}$", code) or code not in ISO_COUNTRIES:
            raise UsageError("--country is a 2-letter ISO country code, for example US, FR or GB: {}".format(text))
        return code

    def read_set(self):
        """(normalized set, set as shown). --set wins; else the set of --page."""
        page_set = prices.index_set_code(self.page["set"]) if self.page else None
        if self.o.set:
            mine = norm_set(self.o.set)
            if not re.match(r"^[A-Z0-9]{2,20}$", mine):
                raise UsageError("--set {} is not a set code, for example OP-05 or PRB-01".format(self.o.set))
            if page_set and norm_set(page_set) != mine:
                raise UsageError("--page {} is a page of {}, but --set says {}: give one set".format(
                    self.o.page, show_set(page_set), self.o.set))
            return mine, show_set(mine)
        if page_set:
            return norm_set(page_set), show_set(page_set)
        return None, None

    def read_grader(self):
        if not self.o.cert:
            return self.o.grader
        if self.o.grader:
            return self.o.grader
        first = (self.grade or "").split(" ")[0].lower()
        if first in ("psa", "cgc", "bgs", "beckett"):
            return first
        raise UsageError("--cert needs --grader: psa, cgc or bgs")

    # ---- the data -------------------------------------------------------
    def tcg_ok(self):
        return self.g is not None and "tcg" not in self.errors

    def cm_ok(self):
        return self.g is not None and "cm" not in self.errors

    def no_network(self):
        return (isinstance(self.errors.get("tcg"), prices.NoNetwork)
                and isinstance(self.errors.get("cm"), prices.NoNetwork))

    def tcg_reason(self):
        if "tcg" in self.errors:
            return reason_of(self.errors["tcg"], TCG_HOST)
        return "no TCGplayer printing of {} in the groups read".format(self.card["code"])

    def cm_reason(self):
        if "cm" in self.errors:
            return reason_of(self.errors["cm"], CM_HOST)
        return "no Cardmarket row of {}".format(self.card["code"])

    def tcg_rows(self):
        return list(self.g["tcg_rows"]) if self.tcg_ok() else []

    def cm_rows(self):
        return list(self.g["cm_rows"]) if self.cm_ok() else []

    def tcg_date_of(self, row):
        stamp = row.get("file_date")  # prices.py dates each row with its own file
        if stamp is not None:
            return stamp.strftime("%Y-%m-%d")
        dates = {}
        if self.g is not None:
            read = self.g.get("groups_read") or []
            stamps = self.g.get("tcg_dates") or []
            if len(read) == len(stamps):
                for gr, stamp in zip(read, stamps):
                    dates[gr.get("id")] = stamp
            elif stamps:
                for gr in read:
                    dates[gr.get("id")] = max(stamps)
        stamp = dates.get(row.get("group_id"))
        return stamp.strftime("%Y-%m-%d") if stamp else "unknown"

    def cm_date(self):
        meta = (self.g or {}).get("cm_meta") or {}
        created = (meta.get("prices") or {}).get("created")
        if created and as_date(created):
            return str(created)[:10]
        stamp = prices.parse_http_date((meta.get("prices") or {}).get("last_modified"))
        return stamp.strftime("%Y-%m-%d") if stamp else "unknown"

    def old(self, day):
        d = as_date(day)
        return OLD_DATA if d is not None and (self.today - d).days > OLD_AFTER_DAYS else ""

    # ---- candidates -----------------------------------------------------
    def english(self):
        """English candidates: (rows or None when the rows cannot be read, notes).

        Sets self.set_matched and self.art_matched: None when the user gave no set (no art),
        True when the words picked rows, False when they picked none or only rows that say more."""
        self.set_matched = None
        self.art_matched = None
        rows = self.tcg_rows()
        if not rows:
            return None, []
        notes = []
        if self.set_norm:
            kept = [r for r in rows if norm_set(r["group"]) == self.set_norm]
            if not kept:
                kept = [r for r in rows if self.set_norm in [norm_set(c) for c in r.get("group_codes") or []]]
            if kept:
                rows = kept
                self.set_matched = True
            else:
                self.set_matched = False
                notes.append('No TCGplayer printing carries the set "{}".'.format(self.set_shown))
        if self.art:
            target = art_target(self.art)
            exact = [r for r in rows if art_key(r["variant"]) == art_key(target)]
            longer = [r for r in rows if longer_name(r["variant"], target)]
            if exact:
                rows = exact
                self.art_matched = True
            elif longer:
                # "SP" when the set has "SP Silver" and "SP Gold" only: the words fit them, name none
                rows = longer
                self.art_matched = False
                notes.append('No TCGplayer printing is named "{}" alone: the candidates are the printings whose '
                             'name holds these words and more.'.format(self.art))
            else:
                self.art_matched = False
                notes.append('No TCGplayer printing carries the words "{}".'.format(self.art))
        return rows, notes

    def japanese(self):
        """Japanese candidates: (OrderedDict expansion -> rows in the tool's order, kept ids, notes).

        (None, None, []) when the Cardmarket rows cannot be read; an empty OrderedDict when they were
        read and hold no Japanese row of this code."""
        if not self.cm_ok():
            return None, None, []
        rows = [r for r in self.cm_rows() if r.get("lang") == "JP"]
        exps = OrderedDict()
        for r in sorted(rows, key=prices.cm_sort_key):
            exps.setdefault(r["id_expansion"], []).append(r)
        kept = [e for e in exps if not self.set_norm or norm_set(exps[e][0].get("set")) == self.set_norm]
        notes = []
        if exps and self.set_norm and not kept:
            sets = []
            for e in exps:
                name = exps[e][0].get("set") or "?"
                name = "a promo expansion" if name in ("MIXED", "P") else show_set(name)
                if name not in sets:
                    sets.append(name)
            notes.append('No Cardmarket Japanese printing carries the set "{}". The Japanese printings of {} are '
                         'in: {}.'.format(self.set_shown, self.card["code"], ", ".join(sets)))
        return exps, kept, notes

    def cm_english_count(self):
        return len([r for r in self.cm_rows() if r.get("lang") == "EN"])

    def settle(self):
        versions = self.card["versions"]
        one_version = len(versions) == 1
        stated = bool(self.art or self.set_norm or self.page)
        self.en_rows, en_notes = self.english() if self.card["modern"] else (None, [])
        if self.card["modern"]:
            self.exps, self.jp_kept, jp_notes = self.japanese()
        else:
            self.exps, self.jp_kept, jp_notes = None, None, []
        self.row = None  # the English printing, when one is named
        self.exp = None  # the Japanese expansion, when one is named
        # English: one row left, the words picked it (none of them matched nothing), and either the
        # user stated something or the code has one version and one printing on both markets
        if self.en_rows is not None:
            words_fit = self.art_matched is not False and self.set_matched is not False
            en_unique = (one_version and len(self.tcg_rows()) == 1 and not stated
                         and self.cm_english_count() <= 1)
            en_named = len(self.en_rows) == 1 and words_fit and (stated or en_unique)
        else:  # the rows cannot be read: the user's words name the printing, the price lines say no data
            en_named = bool(self.set_norm and self.art)
            en_unique = False
        # Japanese
        if self.exps is None or not self.exps:
            # not read, or read with no Japanese row of this code: the words name it, part 2 says no data
            jp_named = bool(self.set_norm and (self.art or self.page))
            jp_unique = False
        elif self.jp_kept:
            jp_named = len(self.jp_kept) == 1 and bool(
                self.art or self.page or len(self.exps[self.jp_kept[0]]) == 1)
            jp_unique = (one_version and len(self.exps) == 1 and len(list(self.exps.values())[0]) == 1
                         and not stated)
        else:  # read, and no Japanese printing in the set given: the set does not fit
            jp_named = False
            jp_unique = False
        other_named = bool(self.set_norm) or one_version
        vintage_named = one_version or self.page is not None
        unique = False
        if self.card["era"] == "vintage":
            self.named = self.kind is not None and vintage_named
            version_named = vintage_named
            unique = one_version and not stated
        elif self.kind == "en":
            self.named = version_named = en_named
            unique = en_unique
        elif self.kind == "jp":
            self.named = version_named = jp_named
            unique = jp_unique
        elif self.kind == "other":
            self.named = version_named = other_named
            unique = one_version and not stated
        else:
            self.named = False
            version_named = en_named or jp_named
        if self.card["modern"]:
            if self.kind == "en":
                self.notes = en_notes
            elif self.kind == "jp":
                self.notes = jp_notes
            elif self.kind is None:
                self.notes = en_notes + jp_notes
        self.version_open = not version_named
        self.lang_open = self.kind is None
        if self.named and self.kind == "en" and self.en_rows is not None:
            self.row = self.en_rows[0]
        if self.named and self.kind == "jp" and self.exps and self.jp_kept:
            self.exp = self.jp_kept[0]
        if self.named and self.page is not None:
            self.label = "confirmed"
        elif self.named:
            self.label = "ASSUMED: " + (WHY_ONE if unique else WHY[self.o.said_by])
        else:
            self.label = "not settled"

    # ---- part 1 ---------------------------------------------------------
    def language_word(self):
        return LANG_NAMES.get(self.lang, self.lang) if self.lang else None

    def state_word(self):
        if self.graded:
            return self.grade
        if self.o.raw:
            return "raw, " + (self.condition or "condition unknown")
        return "raw (assumed), " + (self.condition or "condition unknown")

    def card_name(self):
        names = self.card["names"]
        if len(names) == 1:
            return names[0]
        if len(names) > 1:
            return "({} different cards carry this code)".format(len(names))
        if self.g is not None and self.g.get("name"):
            return self.g["name"]
        return "(name not in the card list)"

    def printing_set(self):
        """The set shown in line 1: the set given, else the set of the named printing."""
        if self.set_shown:
            return self.set_shown
        if self.row is not None and self.row.get("group_codes"):
            return show_set(self.row["group_codes"][0])
        if self.exp is not None:
            first = self.exps[self.exp][0].get("set")
            if first and re.match(r"^[A-Z]{2,4}\d{2}$", first):
                return show_set(first)
        return None

    def line_one(self):
        head = "{} {}".format(self.card["code"], self.card_name())
        if not self.named:
            return head + "   [not settled]"
        art = self.art
        if self.row is not None and (not self.art or not self.art_matched):
            art = self.row["variant"]  # the words matched no printing: the printing named by the set
        parts = [head] + [x for x in (art, self.printing_set(), self.language_word(), self.state_word()) if x]
        return ", ".join(parts) + "   [{}]".format(self.label)

    def facts(self):
        out = []
        if self.art:
            out.append(self.art)
        if self.set_shown and self.o.set:
            out.append(self.set_shown)
        if self.lang:
            out.append(self.language_word())
        if self.graded:
            out.append(self.grade)
        elif self.o.raw:
            out.append("raw")
        if self.condition:
            out.append(self.condition)
        if self.page is not None:
            out.append("page " + self.page["slug"])
        return out

    def lookalikes(self):
        """The printings to rule out: the same art in another group, and the rows whose name holds
        the art of the printing and says more ("SP Gold" for "SP"). A graded card names them with no
        price. Nothing when the price files were not read (another language, before 2022)."""
        if not self.named or self.kind != "en" or not self.read_prices:
            return ""
        if self.row is None:
            return " Look-alikes: no data."
        out = []
        for r in self.tcg_rows():
            if r is self.row:
                continue
            same_art = r["variant"] == self.row["variant"] and r["group"] != self.row["group"]
            if not (same_art or longer_name(r["variant"], self.row["variant"])):
                continue
            day = self.tcg_date_of(r)
            if self.graded:
                out.append("Look-alike: the {} of {}.".format(variant_name(r), r["group"]))
            elif r["market"] is None and r["low"] is not None:
                out.append("Look-alike: the {} of {} (no recent sales on TCGplayer, lowest asking price {}, "
                           "data {}).".format(variant_name(r), r["group"], amount(r["low"], "USD"), day))
            elif r["market"] is None:
                out.append("Look-alike: the {} of {} (no recent sales on TCGplayer, data {}).".format(
                    variant_name(r), r["group"], day))
            else:
                out.append("Look-alike: the {} of {} ({}, TCGplayer market price, data {}).".format(
                    variant_name(r), r["group"], amount(r["market"], "USD"), day))
        return (" " + " ".join(out)) if out else ""

    def versions_line(self):
        n = len(self.card["versions"])
        if self.ix is None:
            return "The card list could not be read: {}.".format(self.list_problem)
        if n == 0:
            text = "This code is not in the card list."
        else:
            text = "{} version{} of this code in the card list.".format(n, "" if n == 1 else "s")
        return text + self.lookalikes()

    def candidate_set_codes(self):
        """The set codes of the candidates, as lists (one list per candidate); [] for a candidate
        with no set. None: every set."""
        if self.card["era"] == "vintage" or self.kind == "other":
            return [[self.set_norm]] if self.set_norm else None
        groups = []
        langs = [self.kind] if self.kind in ("en", "jp") else ["en", "jp"]
        for lang in langs:
            if lang == "en":
                if self.en_rows is not None:
                    rows = [self.row] if self.row is not None else self.en_rows
                    groups.extend([norm_set(c) for c in (r.get("group_codes") or [])] for r in rows)
                elif self.set_norm:
                    groups.append([self.set_norm])
                else:
                    return None
            else:
                if self.exps is not None and self.jp_kept:
                    kept = [self.exp] if self.exp is not None else self.jp_kept
                    for e in kept:
                        s = norm_set(self.exps[e][0].get("set"))
                        groups.append([s] if s else [])
                elif self.set_norm:
                    groups.append([self.set_norm])
                else:
                    return None
        return groups

    def shown_sets(self):
        """The sets of the card list whose pages are shown, or None for every set."""
        groups = self.candidate_set_codes()
        if groups is None:
            return None
        keys = set()
        for codes in groups:
            hit = [v["set"] for v in self.card["versions"]
                   if norm_set(prices.index_set_code(v["set"]) or "") in codes]
            if not hit:
                return None  # a candidate with no set in the card list: every page stays in view
            keys.update(hit)
        return keys or None

    def page_lines(self):
        if self.ix is None:
            return []
        if self.label == "confirmed":
            return ["Page: " + self.page["url"]]
        versions = self.card["versions"]
        if not versions:
            return []
        by_set = OrderedDict()
        for v in versions:
            by_set.setdefault(v["set"], []).append(v)
        wanted = self.shown_sets()
        keys = [k for k in by_set if wanted is None or k in wanted] or list(by_set)
        out = []
        for k in keys:
            out.append("Pages to compare ({}):".format(set_label(self.ix, k)))
            out.extend(v["url"] for v in by_set[k])
        return out

    def part_one(self):
        lines = []
        if self.preface:
            lines.append(self.preface)
        lines.append(self.line_one())
        if not self.named:
            facts = self.facts()
            if facts:
                lines.append("You said: {}.".format(", ".join(facts)))
        lines.extend(self.notes)
        lines.append(self.versions_line())
        lines.extend(self.page_lines())
        return lines

    # ---- part 2 ---------------------------------------------------------
    def paired(self, row):
        for unit in self.units:
            if unit.get("status") != "paired":
                continue
            for pair in unit.get("pairs") or []:
                if pair.get("tcg") is row:
                    return pair.get("cm")
        return None

    def tcg_line(self, row, name):
        day = self.tcg_date_of(row)
        if row["market"] is None:
            text = "no recent sales   TCGplayer market price, {}, data {}".format(name, day)
        else:
            text = "{}   TCGplayer market price = recent sales average, {}, data {}".format(
                amount(row["market"], "USD"), name, day)
        text += self.old(day)
        flags = [f for f in row.get("flags") or [] if not f.startswith("no recent sales")]
        if flags:
            text += "; " + "; ".join(flags)
        return text

    def cm_line(self, r, name):
        day = self.cm_date()
        if r["trend"] is None:
            text = "no recent sales   Cardmarket trend, {}, data {}".format(name, day)
        else:
            text = "{}   Cardmarket trend ({}, {}), {}, data {}".format(
                amount(r["trend"], "EUR"), avg_text("avg7", r.get("avg7")), avg_text("avg30", r.get("avg30")),
                name, day)
        text += self.old(day)
        flags = [f for f in r.get("flags") or [] if not f.startswith("no trend price")]
        if flags:
            text += "; " + "; ".join(flags)
        return text

    def regions(self, tcg_lines, cm_lines):
        """The user's region first; the other region ends with ', for reference' when the country is known."""
        first, second = (cm_lines, tcg_lines) if self.cm_first else (tcg_lines, cm_lines)
        if self.country:
            second = [line + FOR_REFERENCE for line in second]
        return first + second

    def english_lines(self, row, candidate=False):
        """The two region lines of one English printing (or candidate)."""
        if self.no_network():
            return [NO_NETWORK]
        if row is None:
            tcg = ["no data: " + self.tcg_reason()]
            cm = ["no data: " + self.cm_reason()] if "cm" in self.errors else [NOT_PAIRED]
            return self.regions(tcg, cm)
        word = ("English candidate" if self.kind is None else "candidate") if candidate else "printing"
        label = '{} "{}" of {}'.format(word, variant_name(row), row["group"])
        tcg = [self.tcg_line(row, label)]
        if not self.cm_ok():
            cm = ["no data: " + self.cm_reason()]
        else:
            r = self.paired(row)
            if r is not None:
                rank = "printing {} of {} paired by rank".format(r["position"], r["count"])
                cm = [self.cm_line(r, (label + ", " + rank) if candidate else rank)]
            elif candidate:
                cm = ["no data: no Cardmarket row is paired with " + label]
            elif self.fx is None and self.fx_error is not None:
                cm = [NOT_PAIRED + " (no FX rate to check the pairing)"]
            else:
                cm = [NOT_PAIRED]
        return self.regions(tcg, cm)

    def japanese_lines(self, exp_id):
        if self.no_network():
            return [NO_NETWORK]
        if self.exps is None or exp_id is None:
            if "cm" in self.errors:
                return ["no data: " + self.cm_reason()]
            where = " in {}".format(self.set_shown) if self.set_shown else ""
            return ["no data: no Cardmarket row of a Japanese printing of {}{}".format(self.card["code"], where)]
        rows = self.exps[exp_id]
        out = []
        for r in rows:
            where = "Japanese printing {} of {} of {}".format(r["position"], r["count"], r.get("set") or "?")
            if len(rows) > 1:
                where += ", not matched to an art by the tool"
            out.append(self.cm_line(r, where))
        return out

    def ladder_lines(self, cands):
        """Every line of THE LADDER of prices.py (prices.ladder_groups), in its order, over the
        candidates when a word or a set narrowed them. An English card has no Japanese line."""
        if self.no_network():
            return [NO_NETWORK]
        out = []
        all_tcg = self.tcg_rows()
        langs = [x for x in prices.LANG_TITLES if not (self.kind == "en" and x == "JP")]
        cm = self.cm_rows()
        cm_tied = True
        if cands is not None and len(cands) < len(all_tcg):
            if all(r.get("group_codes") for r in cands):
                codes = set(norm_set(c) for r in cands for c in r["group_codes"])
                cm = [r for r in cm if r.get("lang") == "unknown" or norm_set(r.get("set")) in codes]
            else:
                cm_tied = False  # a promo group has no set: no Cardmarket row can be tied to it
        groups = prices.ladder_groups(cands if cands is not None else all_tcg, cm, langs)
        for name, (rows, key, label_fn, cur) in groups.items():
            if name != "TCGplayer":
                continue
            if not self.tcg_ok():
                out.append("TCGplayer: no data: " + self.tcg_reason())
            else:
                out.append(self.span_line(name, rows, key, cur, label_fn))
        if not self.cm_ok():
            out.append("Cardmarket: no data: " + self.cm_reason())
            return out
        if not cm_tied:
            out.append("Cardmarket: no data: a promo group among these printings has no set, so no "
                       "Cardmarket row can be tied to them")
            return out
        names = [n for n in groups if n != "TCGplayer"]
        if not names:
            out.append("Cardmarket: no data: no printing of {} in the files read".format(self.card["code"]))
        for name in names:
            rows, key, label_fn, cur = groups[name]
            out.append(self.span_line(name, rows, key, cur, label_fn))
        return out

    def japanese_not_settled(self):
        """Part 2 of a Japanese card that is not settled: no row, and why."""
        if self.no_network():
            return NO_NETWORK
        if not self.cm_ok():
            return "no data: " + self.cm_reason()
        if not self.set_norm:
            return JP_NO_SET
        if not self.exps:
            return "no data: no Cardmarket row of a Japanese printing of {}".format(self.card["code"])
        if not self.jp_kept:
            return "no data: no Cardmarket row of a Japanese printing of {} in {}".format(
                self.card["code"], self.set_shown)
        return JP_NO_ART

    def japanese_candidate_lines(self):
        """Part 2 of a card whose language is open: the Japanese side next to the English candidates,
        with the rules of a Japanese card (rows only once the set, and the art or the page, are known)."""
        if self.no_network():
            return []
        if not self.cm_ok():
            return ["Japanese: no data: " + self.cm_reason()]
        if not self.exps:
            return ["Japanese: no data: no Cardmarket row of a Japanese printing of {}".format(self.card["code"])]
        if not self.set_norm:
            return ["Japanese: " + JP_NO_SET]
        if not self.jp_kept:
            return ["Japanese: no data: no Cardmarket row of a Japanese printing of {} in {}".format(
                self.card["code"], self.set_shown)]
        exp = self.jp_kept[0]
        if len(self.jp_kept) > 1 or not (self.art or self.page or len(self.exps[exp]) == 1):
            return ["Japanese: " + JP_NO_ART]
        rows = self.exps[exp]
        out = []
        for r in rows:
            where = "Japanese candidate, printing {} of {} of {}".format(r["position"], r["count"], r.get("set") or "?")
            if len(rows) > 1:
                where += ", not matched to an art by the tool"
            out.append(self.cm_line(r, where))
        return out

    def span_line(self, market, rows, key, cur, label_fn):
        span = prices.ladder_span(rows, key, label_fn, cur)
        if not rows:
            return "{}: no data: no printing of {} in the files read".format(market, self.card["code"])
        if span is None:
            return "{}: no data: none of the {} printings has a price".format(market, len(rows))
        if key == "market":
            days = sorted(set(self.tcg_date_of(r) for r in rows))
            kind = "market prices"
        else:
            days = [self.cm_date()]
            kind = "trend prices"
        when = days[0] if len(days) == 1 else "{} to {}".format(days[0], days[-1])
        return "{}: {} ({}) to {} ({}), {} printings: no single price ({}, data {}{})".format(
            market, amount(span["low"], cur), span["low_label"], amount(span["high"], cur), span["high_label"],
            span["printings"], kind, when, self.old(days[0]))

    def raw_lines(self):
        """The price lines of the raw printing that is named, English or Japanese."""
        if self.kind == "en":
            return self.english_lines(self.row)
        return self.japanese_lines(self.exp)

    def part_two(self):
        era = self.card["era"]
        if not self.named:
            if self.graded:
                lines = [GRADED_NO_DATA]
            elif era == "vintage":
                lines = [VINTAGE_NO_DATA]
            elif self.kind == "other":
                lines = [OTHER_NO_DATA]
            elif self.kind == "jp":
                lines = [self.japanese_not_settled()]
            else:
                cands = self.en_rows
                if cands is not None and 1 <= len(cands) <= 3:
                    lines = []
                    for r in cands:
                        lines.extend(self.english_lines(r, candidate=True))
                    if self.kind is None:  # the language is open: never a lone English price
                        lines.extend(self.japanese_candidate_lines())
                else:
                    narrowed = cands if (cands is not None and len(cands) < len(self.tcg_rows())) else None
                    lines = self.ladder_lines(narrowed)
        elif era == "vintage":
            lines = [VINTAGE_NO_DATA]
        elif self.kind == "other":
            lines = [OTHER_NO_DATA]
        elif self.graded:
            lines = [GRADED_NO_DATA]
            if self.o.with_raw:
                lines.extend(RAW_PREFIX + line for line in self.raw_lines())
        else:
            lines = self.raw_lines()
        lines.append(last_sales_line(self.comps))
        return lines

    # ---- part 3 ---------------------------------------------------------
    def english_priced(self):
        return self.named and self.kind == "en" and not self.graded and self.card["era"] == "modern"

    def part_three(self):
        """(lines, opens the Cardmarket link, opens every asking link)."""
        if not self.named:
            return [NO_CHEAPEST], False, False
        reference = MEDIAN_REFERENCE if usable(self.comps) else NO_REFERENCE
        if not self.english_priced() or self.row is None:
            return [OPEN_LINKS, reference], False, True
        row = self.row
        lines = [OPEN_CM] if self.cm_first else []
        ending = SHIPPING if (self.cm_first or self.abroad) else ""
        flags = list(row.get("flags") or [])
        day = self.tcg_date_of(row)
        if row["low"] is None:
            lines.append("no data: no copy listed on TCGplayer in the file, data {}{}{}".format(
                day, self.old(day), ending))
            if row["market"] is None:
                lines.append(NO_REFERENCE)
            return lines, self.cm_first, False
        text = "{} on TCGplayer, an asking price, data {}{}".format(amount(row["low"], "USD"), day, self.old(day))
        if flags:
            text += "; " + "; ".join(flags)
        lines.append(text + ending)
        if row["market"] is None:
            lines.append(NO_REFERENCE)
        elif not flags:
            gap = (row["market"] - row["low"]) / row["market"] * 100
            whole = abs(gap).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            lines.append("{}% {} the {} of part 2".format(whole, "under" if gap >= 0 else "over",
                                                          amount(row["market"], "USD")))
        return lines, self.cm_first, False

    # ---- next -----------------------------------------------------------
    def needs_sales(self):
        if self.graded or self.card["era"] == "vintage" or self.kind in ("jp", "other"):
            return True
        if self.row is None:
            return True
        if self.row["market"] is None or self.row.get("flags"):
            return True
        cm = self.paired(self.row)
        return bool(cm is not None and cm.get("flags"))

    def next_art(self):
        """NEXT when the user named the page but the art (the price row) is still open."""
        names = []
        for r in self.en_rows or []:
            if r["variant"] not in names:
                names.append(r["variant"])
        if not names:
            return NEXT_ART_WORDS
        if len(names) == 1:
            return NEXT_ART.format(names[0])
        return NEXT_ART.format(", ".join(names[:-1]) + " or " + names[-1])

    def next_step(self):
        if not self.named:
            if self.version_open and self.lang_open:
                return NEXT_BOTH
            if self.lang_open:
                return NEXT_LANG
            if self.page is not None:
                return self.next_art()
            return NEXT_VERSION
        if self.comps is None and self.needs_sales():
            return NEXT_SALES
        if self.comps is not None and not usable(self.comps):
            return {"thin": NEXT_THIN, "wide": NEXT_WIDE}.get(self.comps["call"], NEXT_UNDATED)
        if not self.graded and not self.condition:
            return NEXT_CONDITION
        return NEXT_DEAL

    # ---- the whole block ------------------------------------------------
    def candidates_json(self):
        out = []
        if self.kind in ("en", None) and self.en_rows is not None:
            rows = [self.row] if self.row is not None else self.en_rows
            for r in rows:
                out.append({"market": "TCGplayer", "language": "English", "printing": variant_name(r),
                            "group": r["group"]})
        if self.kind in ("jp", None) and self.exps is not None:
            kept = [self.exp] if self.exp is not None else self.jp_kept
            for e in kept:
                out.append({"market": "Cardmarket", "language": "Japanese", "expansion": e,
                            "set": self.exps[e][0].get("set"), "printings": len(self.exps[e])})
        return out

    def build(self, update):
        part3, open_cm, open_all = self.part_three()
        link_rows = card_links(self.ix, self.card["code"], self.art, self.lang, self.grade, self.grader,
                               self.o.cert)
        cites_tcg = self.english_priced() and self.row is not None and self.row.get("low") is not None
        chosen = pick_links(link_rows, sold=not usable(self.comps), cardmarket=open_cm,
                            asking=bool(self.o.buy) or open_all, grading=bool(self.o.cert),
                            tcgplayer=cites_tcg)
        link_lines = ["{}: {}".format(l["site"], l["url"]) for l in chosen]
        if not link_lines:
            link_lines = ["none: nothing left to open for this request"]
        nxt = self.next_step()
        lines = [header(self.today)]
        lines += section("1. THE CARD", self.part_one())
        lines += section("2. THE PRICE", self.part_two())
        lines += section("3. CHEAPEST", part3)
        lines += section("LINKS", link_lines)
        lines += section("NEXT", [nxt])
        text = update() if update else None
        if text:
            lines += section("UPDATE", [text])
        lines.append(FOOTER.format(card_list_date(self.ix)))
        pages = ([self.page["url"]] if self.label == "confirmed" else
                 [line for line in self.page_lines() if line.startswith("http")])
        return {
            "tool": TOOL, "command": "card", "code": self.card["code"], "block": "\n".join(lines),
            "label": self.label, "settled": self.named, "candidates": self.candidates_json(),
            "pages": pages, "links": [{"label": l["site"], "url": l["url"]} for l in chosen],
            "next": nxt, "update": text,
        }


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def command_card(opts, ctx, preface=None):
    if not opts.code:
        raise UsageError("Give a card code, for example: bounty.py card OP05-119")
    ix, problem = ctx["index"]
    card = resolve_card(ix, opts.code, problem)
    block = CardBlock(opts, ctx["today"], ix, problem, card, ctx["net"], preface=preface)
    return block.build(ctx["update"])


def card_options(code, set_text, offline, as_json):
    return argparse.Namespace(code=code, set=set_text, art=None, lang=None, grade=None, raw=False,
                              condition=None, page=None, said_by="user", country=None, sale=None,
                              currency=None, buy=False, grader=None, cert=None, with_raw=False,
                              offline=offline, json=as_json, help=False)


def command_name(opts, ctx):
    words = re.sub(r"\s+", " ", " ".join(opts.words or [])).strip()
    if not words:
        raise UsageError('Give the name, for example: bounty.py name "shanks"')
    ix, problem = ctx["index"]
    if ix is None:
        raise UsageError("The card list could not be read ({}): a name cannot be searched".format(problem))
    query = words + (" " + show_set(norm_set(opts.set)) if opts.set else "")
    try:
        res = cardid.search_cards(ix, query, limit=20)
    except cardid.ToolError as e:
        raise UsageError(str(e))
    counts = res["counts"]
    results = res["results"]
    codes = []
    for d in results:
        if d["code"] not in codes:
            codes.append(d["code"])
    if counts["entries"] == counts["shown"] and len(codes) == 1:
        sub = card_options(codes[0], opts.set, opts.offline, opts.json)
        out = command_card(sub, ctx, preface="One code carries this name in the card list.")
        out["command"] = "name"
        return out
    part1 = ["{}   [not settled]".format(words)]
    if not counts["cards"]:
        part1.append('No card of the card list matches every word of "{}".'.format(query))
    else:
        part1.append('{} card{} of the card list match "{}" ({} modern, {} from before 2022), {} entr{} '
                     'once versions are grouped.'.format(
                         counts["cards"], "" if counts["cards"] == 1 else "s", query, counts["modern_cards"],
                         counts["vintage_cards"], counts["entries"], "y" if counts["entries"] == 1 else "ies"))
    many = counts["entries"] > 20
    if counts["cards"] and not many:
        for d in results:
            part1.append("{} {}, {}".format(d["code"], d.get("name") or "(no name)", set_label(ix, d["set"])))
    nxt = NEXT_MORE_WORDS.format(counts["entries"]) if many else NEXT_CODE
    lines = [header(ctx["today"])]
    lines += section("1. THE CARD", part1)
    lines += section("2. THE PRICE", ["not settled: no code yet"])
    lines += section("3. CHEAPEST", [NO_CHEAPEST])
    lines += section("LINKS", ["none yet: the code comes first"])
    lines += section("NEXT", [nxt])
    text = ctx["update"]() if ctx["update"] else None
    if text:
        lines += section("UPDATE", [text])
    lines.append(FOOTER.format(card_list_date(ix)))
    return {"tool": TOOL, "command": "name", "block": "\n".join(lines), "label": "not settled",
            "settled": False,
            "candidates": [] if many else [{"code": d["code"], "name": d.get("name"), "set": set_label(ix, d["set"])}
                                           for d in results],
            "pages": [], "links": [], "next": nxt, "update": text}


def sealed_date_tcg(net, group_ids, abbr):
    gid = group_ids.get(abbr)
    url = prices.URL_TCG_GROUP.format(gid=gid, kind="prices")
    memo = getattr(net, "memo", {}) or {}
    meta = memo[url][1] if url in memo else None
    if meta is None:
        try:
            meta = net.read_meta(url)
        except Exception:  # noqa: BLE001
            meta = None
    if not meta:
        return "unknown"
    try:
        return prices.group_file_date(meta, abbr, []).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return "unknown"


def command_sealed(opts, ctx):
    if not opts.set:
        raise UsageError("Give the set code, for example: bounty.py sealed OP05")
    try:
        set_code = prices.normalize_set(opts.set)
    except prices.ToolError as e:
        raise UsageError(str(e))
    lang = None
    if opts.lang:
        lang = {"en": "en", "english": "en", "jp": "jp", "ja": "jp", "japanese": "jp"}.get(opts.lang.strip().lower())
        if lang is None:
            raise UsageError("--lang of a sealed product is en or jp: {}".format(opts.lang))
    country = CardBlock.read_country(opts.country)
    cm_first = country in CARDMARKET_REGION
    abroad = country is not None and country != "US"
    product = re.sub(r"\s+", " ", opts.product).strip() if opts.product else None
    target = PRODUCT_SYNONYMS.get(product.lower(), product.lower()) if product else None
    ix, _problem = ctx["index"]
    net = ctx["net"]
    today = ctx["today"]

    data, error = None, None
    ns = argparse.Namespace(set=set_code, json=True, fx=None, currency=None, offline=opts.offline)
    try:
        data = prices.cmd_sealed(ns, net)
    except Exception as e:  # noqa: BLE001
        error = e
    tcg, cmr, tcg_date, cm_date = [], [], {}, "unknown"
    if data is not None:
        tcg = data["tcgplayer"]["rows"]
        cmr = data["cardmarket"]["rows"]
        # prices.py gives the date of each file in its JSON; the older way stays for an older prices.py
        tcg_date.update(data["tcgplayer"].get("file_dates") or {})
        group_ids = None
        for r in tcg:
            if r["group"] not in tcg_date:
                if group_ids is None:
                    try:
                        groups, _ = prices.load_groups(net)
                        group_ids = {g["abbr"]: g["id"] for g in groups}
                    except Exception:  # noqa: BLE001
                        group_ids = {}
                tcg_date[r["group"]] = sealed_date_tcg(net, group_ids, r["group"])
        cm_date = data["cardmarket"].get("price_guide_date") or "unknown"
        if cm_date == "unknown":
            try:
                guide, _meta = prices.load_json(net, prices.URL_CM_PRICES)
                created = guide.get("createdAt")
                cm_date = str(created)[:10] if created and as_date(created) else "unknown"
            except Exception:  # noqa: BLE001
                cm_date = "unknown"

    def old(day):
        d = as_date(day)
        return OLD_DATA if d is not None and (today - d).days > OLD_AFTER_DAYS else ""

    def tcg_line(r):
        day = tcg_date.get(r["group"], "unknown")
        if r.get("market_usd") is None:
            return "no recent sales   TCGplayer market price, {}, data {}{}".format(r["name"], day, old(day))
        return "{}   TCGplayer market price = recent sales average, {}, data {}{}".format(
            amount(Decimal(r["market_usd"]), "USD"), r["name"], day, old(day))

    def cm_line(r, with_lang):
        tag = ""
        if with_lang:
            tag = ", " + {"EN": "English", "JP": "Japanese"}.get(r.get("lang"), "language unknown") + " product"
        if r.get("trend_eur") is None:
            return "no recent sales   Cardmarket trend, {}{}, data {}{}".format(r["name"], tag, cm_date, old(cm_date))
        return "{}   Cardmarket trend, {}{}, data {}{}".format(
            amount(Decimal(r["trend_eur"]), "EUR"), r["name"], tag, cm_date, old(cm_date))

    def ordered(tcg_lines, cm_lines):
        first, second = (cm_lines, tcg_lines) if cm_first else (tcg_lines, cm_lines)
        if country:
            second = [line + FOR_REFERENCE for line in second]
        return first + second

    shown_set = show_set(set_code)
    lang_word = {"en": "English", "jp": "Japanese"}.get(lang)
    wanted_cm = {"en": ("EN",), "jp": ("JP",)}.get(lang)
    match_tcg = [r for r in tcg if target and r.get("type") == target] if lang in (None, "en") else []
    match_cm = [r for r in cmr if target and r.get("type") == target and (wanted_cm is None or r.get("lang") in wanted_cm)]
    settled = bool(product and lang and (match_tcg or match_cm or data is None))
    errors_line = None
    if data is None:
        if isinstance(error, prices.NoNetwork):
            errors_line = NO_NETWORK
        else:
            failed = getattr(net, "failed", {}) or {}
            host = next(iter(failed)) if failed else ""
            errors_line = "no data: " + (reason_of(error, host) if error is not None else "the files could not be read")
    part1, part2, part3 = [], [], []
    if settled:
        part1.append("{} {}, {}, sealed   [ASSUMED: {}]".format(shown_set, product, lang_word, WHY_SEALED))
        if errors_line:
            part2.append(errors_line)
            part3.append(errors_line)
        else:
            part2.extend(ordered([tcg_line(r) for r in match_tcg],
                                 [cm_line(r, False) for r in match_cm]) or
                         ["no data: no {} product of {} in the files".format(lang_word, shown_set)])
            if lang == "jp":
                part3.append("no data: the price files hold no asking price for a Japanese product")
            elif not match_tcg:
                part3.append("no data: no TCGplayer row for this product")
            for r in match_tcg:
                day = tcg_date.get(r["group"], "unknown")
                ending = SHIPPING if (cm_first or abroad) else ""
                if r.get("low_usd") is None:
                    part3.append("no data: no copy listed on TCGplayer in the file, data {}{}{}".format(day, old(day), ending))
                else:
                    part3.append("{} on TCGplayer, an asking price, {}, data {}{}{}".format(
                        amount(Decimal(r["low_usd"]), "USD"), r["name"], day, old(day), ending))
        nxt = NEXT_DEAL
        label = "ASSUMED: " + WHY_SEALED
    else:
        part1.append("{} sealed products   [not settled]".format(shown_set))
        said = [x for x in (product, lang_word) if x]
        if said:
            part1.append("You said: {}.".format(", ".join(said)))
        if product and data is not None and not (match_tcg or match_cm):
            part1.append('No sealed product of {} is a "{}" in the files.'.format(shown_set, product))
        if errors_line:
            part2.append(errors_line)
        else:
            list_tcg = tcg if lang in (None, "en") else []
            list_cm = [r for r in cmr if wanted_cm is None or r.get("lang") in wanted_cm]
            if product and (match_tcg or match_cm):
                list_tcg, list_cm = match_tcg, match_cm
            part2.extend(ordered([tcg_line(r) for r in list_tcg], [cm_line(r, True) for r in list_cm]) or
                         ["no data: no sealed product of {} in the files".format(shown_set)])
        part3.append(NO_CHEAPEST)
        nxt = NEXT_SEALED
        label = "not settled"
    part2.append("Last sales: no data: the link builder covers single cards")
    lines = [header(today)]
    lines += section("1. THE CARD", part1)
    lines += section("2. THE PRICE", part2)
    lines += section("3. CHEAPEST", part3)
    lines += section("LINKS", ["none: the link builder covers single cards"])
    lines += section("NEXT", [nxt])
    text = ctx["update"]() if ctx["update"] else None
    if text:
        lines += section("UPDATE", [text])
    lines.append(FOOTER.format(card_list_date(ix)))
    return {"tool": TOOL, "command": "sealed", "set": set_code, "block": "\n".join(lines), "label": label,
            "settled": settled, "candidates": [], "pages": [], "links": [], "next": nxt, "update": text}


COMMANDS = {"card": command_card, "name": command_name, "sealed": command_sealed}


def run(argv=None, net=None, today=None, updates=None):
    """Run one command. Returns (exit code, text for stdout, text for stderr). Used by main() and the tests.

    net: a prices.Net to use (the tests give one); today: a date; updates: a module with notice()."""
    argv = sys.argv[1:] if argv is None else list(argv)
    try:
        command, opts = parse_command(argv)
        ctx = {"today": today_of(today), "index": load_card_list(),
               "net": net if net is not None else make_net(opts.offline)}
        ctx["update"] = None if opts.offline else (lambda: update_text(updates, ctx["net"]))
        result = COMMANDS[command](opts, ctx)
    except HelpWanted as h:
        return 0, str(h), ""
    except UsageError as e:
        return 2, "", "Error: {}".format(re.sub(r"\s+", " ", str(e)).strip().rstrip(".") + ".")
    except Exception as e:  # noqa: BLE001 - never a traceback: one line, and no block
        return 1, "", "Error: bounty.py stopped on an unexpected problem ({}: {}). No block was printed.".format(
            e.__class__.__name__, re.sub(r"\s+", " ", str(e)).strip())
    if opts.json:
        return 0, json.dumps(result, ensure_ascii=False, indent=1), ""
    return 0, result["block"], ""


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    code, out, err = run(argv)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
