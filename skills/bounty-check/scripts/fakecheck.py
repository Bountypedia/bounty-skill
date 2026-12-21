#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fakecheck.py - risk signs before you pay for a ONE PIECE CARD GAME card, slab or box.

Part of "The Bounty skill" by Bountypedia (https://bountypedia.com). Unofficial.
Standard library only, Python 3.8+, no network: nothing is fetched, bought or sent.

Commands
  exists <code> [--rarity SEC] [--set OP05] [--lang JP|EN]
      Can this card exist? Looks the code up in the Bountypedia card index and lists
      every version (rarity label, set, parallel / reprint / promo). The index holds
      Japanese-version modern cards (from 2022) and vintage (1999-2023). A card that
      is absent is "unknown, not proof of a fake".
  listing --title "..." [--description "..."] --price 120 --currency USD
          [--market-price 800] [--market-source "..."] [--market-date 2026-12-21]
          [--seller-feedback 12] [--seller-age-days 20] [--seller-positive-pct 99.1]
          [--photos stock|own|none] [--returns yes|no] [--ships-from CN]
          [--payment friends-and-family|protected|...] [--sealed] [--lang JP|EN]
          [--cert 12345678] [--observed cert-hidden,label-off,...] [--input file.json]
          [--brief]
      Risk score 0-100 = sum of the weights of the red flags found, capped at 100.
      Bands: 0-19 low, 20-49 medium, 50+ high. Every flag is printed with its weight,
      what triggered it, why it matters and its source. A flag counts once. A flag
      word right after "not", "no", "never" (and the like) is a note, not a flag.
      A low score reads "no risk signs found in what you gave me". The tool never
      says that an item is real.
      A raw card is not compared with a graded price (and a slab not with a raw price):
      when the text and --market-source disagree on that, the price check is listed as
      not checked. "1.250" and "230.000" are read as 1250 and 230000, and the output says so.
  slab --grader psa --cert 12345678 [--code OP05-119] [--grade 10]
      Prints the grader's verification address for the user's own browser and the
      list of what must match. The tool does not open grader pages.
  card-checks [--code OP05-119] [--slab] [--sealed] [--all]
      The in-hand checklist from references/checks.md, plus the card-specific notes
      that have a source ("reported by", never a certainty).
  flags
      The full table of red flags with weights and sources.

Every command takes --json for machine output.

Data
  Card index: $BOUNTY_DATA_DIR/cards-index.json, else the copy that ships with the bounty
  skill (<script>/../../bounty/data/cards-index.json), else ~/.cache/bounty-skill/cards-index.json
  (looked at only when the copy next to the script is missing and a home folder exists).
  Reference tables: <script>/../references/red-flags.json, graders.json, checks.md
  (dated, each entry with its source).

Scoring design (additive weights, bands, negation handling) adapted from card-skill
by Jakeschincariol, MIT licence, https://github.com/Jakeschincariol/card-skill .
Weights are judgment, not measured.

Input files and standard input (--input -) are read as bytes and decoded as UTF-8, with or
without a byte order mark (UTF-16 with its byte order mark is read too), never through the
console code page. Output is UTF-8, JSON included.

Exit codes: 0 = the command ran (whatever the risk level), 2 = bad input or missing data,
1 = an unexpected failure (one plain line, no traceback).
"""

import argparse
import json
import os
import re
import sys
import textwrap
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

TOOL = "fakecheck.py"
VERSION = "0.1"
SITE = "https://bountypedia.com"
INDEX_FILE = "cards-index.json"
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_REFS_DIR = SCRIPT_DIR.parent / "references"
LOCALES = ("en", "fr", "es", "it")

COVERAGE_NOTE = (
    "The index holds Japanese-version modern cards (from 2022) and vintage cards (1999-2023). "
    "A card that is absent is unknown, not proof of a fake."
)
NOT_A_VERDICT = (
    "This is a screen of the text and the facts you gave, with fixed weights. It does not look at "
    "the item. A low score does not show that the item is real, and a high score does not show "
    "that it is a copy."
)
PAY_PROTECTED = (
    "Pay through the platform's checkout or another method with buyer protection, and keep the "
    "conversation on the platform."
)
# Signs on which the bounty skill stops (PASS) whatever the risk band.
STOP_FLAGS = ("unprotected_payment",)
STOP_NOTE = "The bounty skill stops on this sign whatever the band."


class ToolError(Exception):
    """A problem the user can fix: bad input or missing data. Exit code 2."""


# --------------------------------------------------------------------------- text helpers

def norm_text(value):
    """NFKC, lower case, straight quotes, single spaces. Used for all matching."""
    text = unicodedata.normalize("NFKC", value or "")
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = text.lower()
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return text.strip()


def wrap(text, indent="", width=100):
    return textwrap.fill(text, width=width, initial_indent=indent, subsequent_indent=indent,
                         break_long_words=False, break_on_hyphens=False)


def bullet(text, indent="  ", mark="- ", width=100):
    return textwrap.fill(text, width=width, initial_indent=indent + mark,
                         subsequent_indent=indent + " " * len(mark),
                         break_long_words=False, break_on_hyphens=False)


DOT_THOUSANDS_RE = re.compile(r"^[1-9]\d{0,2}(?:\.\d{3})+$")


def _money_digits(raw):
    text = unicodedata.normalize("NFKC", str(raw)).strip()
    return re.sub(r"[^\d.,\-]", "", text)


def reads_dot_as_thousands(raw):
    """True for typed text such as '1.250' or '230.000': read as 1250 and 230000, not 1.25 and 230."""
    return isinstance(raw, str) and bool(DOT_THOUSANDS_RE.match(_money_digits(raw)))


def parse_money(raw, what="amount", dot_thousands=True):
    """'1,200.50' / '1.200,50' / '¥19,000' / '230.000' / '120' -> Decimal. Never float.

    A dot before groups of exactly three digits ('1.250', '230.000', '1.250.000') is a thousands
    separator: no currency handled here has three decimals. A number that comes from JSON is taken
    as it is. dot_thousands=False keeps '99.125' a decimal (used for a percentage).
    """
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, bool):
        raise ToolError("Cannot read %s: %r. Give a plain number such as 120 or 120.50." % (what, raw))
    if isinstance(raw, (int, float)):
        value = Decimal(str(raw))
        if not value.is_finite():
            raise ToolError("Cannot read %s: %r. Give a plain number such as 120 or 120.50." % (what, raw))
        if value < 0:
            raise ToolError("%s cannot be negative: %r." % (what.capitalize(), raw))
        return value
    text = _money_digits(raw)
    if not text or not re.search(r"\d", text):
        raise ToolError("Cannot read %s: %r. Give a plain number such as 120 or 120.50." % (what, raw))
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        if len(tail) == 3 and head.replace(",", "").isdigit():
            text = text.replace(",", "")
        else:
            text = text.replace(",", ".")
    elif dot_thousands and DOT_THOUSANDS_RE.match(text):
        text = text.replace(".", "")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise ToolError("Cannot read %s: %r. Give a plain number such as 120 or 120.50." % (what, raw))
    if value < 0:
        raise ToolError("%s cannot be negative: %r." % (what.capitalize(), raw))
    return value


def fmt_money(value, currency):
    cur = (currency or "").upper()
    if cur in ("JPY", "KRW"):
        text = "{:,.0f}".format(value)
    else:
        text = "{:,.2f}".format(value)
    return "%s %s" % (text, cur) if cur else "%s (currency not given)" % text


# --------------------------------------------------------------------------- card index

MODERN_ARG_RE = re.compile(r"^(OP|ST|EB|PRB)[\s\-_]?(\d{2})[\s\-_]?(\d{3})$")
PROMO_ARG_RE = re.compile(r"^P[\s\-_]?(\d{3})$")
TEXT_CODE_RE = re.compile(r"(?<![A-Z0-9])(?:(OP|ST|EB|PRB)-?(\d{2})-(\d{3})|(P)-(\d{3}))(?!\d)")
RARITY_LABEL_RE = re.compile(r"^(.*?)\s*\((Parallel|Reprint)(?:\s+(\d+))?\)\s*$")

RARITY_ALIASES = {
    "c": "Common", "common": "Common",
    "uc": "Uncommon", "u": "Uncommon", "uncommon": "Uncommon",
    "r": "Rare", "rare": "Rare",
    "sr": "Super Rare", "super rare": "Super Rare",
    "sec": "Secret Rare", "scr": "Secret Rare", "secret": "Secret Rare", "secret rare": "Secret Rare",
    "l": "Leader", "leader": "Leader",
    "sp": "Special", "sp card": "Special", "special": "Special", "special card": "Special",
    "tr": "Treasure Rare", "treasure": "Treasure Rare", "treasure rare": "Treasure Rare",
    "p": "Promo", "pr": "Promo", "promo": "Promo",
}
KIND_ALIASES = {
    "aa": "parallel", "alt": "parallel", "alt art": "parallel", "alternate art": "parallel",
    "alternative art": "parallel", "parallel": "parallel", "para": "parallel",
    "manga": "parallel", "manga art": "parallel", "manga rare": "parallel",
    "reprint": "reprint", "re print": "reprint",
}
LANG_ALIASES = {
    "jp": "JP", "ja": "JP", "jpn": "JP", "japanese": "JP", "japan": "JP",
    "en": "EN", "eng": "EN", "english": "EN",
    "fr": "FR", "french": "FR",
    "cn": "CN", "zh": "CN", "sc": "CN", "chinese": "CN", "tc": "TC",
    "kr": "KR", "ko": "KR", "korean": "KR",
}


def norm_lang(raw):
    if not raw:
        return None
    key = norm_text(str(raw))
    return LANG_ALIASES.get(key, key.upper())


def home_dir():
    """The user's home folder, or None where none is defined (a service, a container, a sandbox)."""
    try:
        return Path.home()
    except (RuntimeError, KeyError, OSError):
        return None


def user_path(raw):
    """A path the user gave, with ~ expanded when a home folder exists."""
    path = Path(raw)
    try:
        return path.expanduser()
    except (RuntimeError, KeyError, OSError):
        return path


def index_candidates(data_dir=None):
    """Places where cards-index.json is looked for, in order.

    The home folder is asked for only when the copy next to the script is missing, and that
    place is skipped when there is no home folder."""
    places = []
    for raw in (data_dir, os.environ.get("BOUNTY_DATA_DIR")):
        if raw:
            path = user_path(raw)
            places.append(path if path.suffix.lower() == ".json" else path / INDEX_FILE)
    if data_dir:
        return places[:1]
    # <skills folder>/bounty-check/scripts/ -> <skills folder>/bounty/data/
    beside = SCRIPT_DIR.parent.parent / "bounty" / "data" / INDEX_FILE
    places.append(beside)
    if beside.is_file():
        return places
    home = home_dir()
    if home is not None:
        places.append(home / ".cache" / "bounty-skill" / INDEX_FILE)
    return places


def index_missing_message(places):
    return (
        "Card index not found. Looked in: %s. Put cards-index.json (the Bountypedia card index "
        "that ships in the data/ folder of the bounty skill) in one of these places, install the "
        "bounty skill next to this one, or set BOUNTY_DATA_DIR to its folder." % "; ".join(p.as_posix() for p in places)
    )


class Index(object):
    """The Bountypedia card index, read once, with lookups by code."""

    def __init__(self, data, path):
        self.path = Path(path)
        self.generated = data.get("generated") or "date not given"
        self.lines = data.get("lines") or {}
        self.sets = data.get("sets") or {}
        self.cards = data.get("cards") or []
        self.by_code = {}
        self.prefix_numbers = {}
        for card in self.cards:
            code = str(card.get("c") or "").strip()
            if not code:
                continue
            self.by_code.setdefault(code.upper(), []).append(card)
            parsed = parse_modern(code)
            if parsed:
                self.prefix_numbers.setdefault(parsed[0], set()).add(parsed[1])

    def describe(self):
        return "Bountypedia card index, generated %s (%s cards)" % (
            self.generated, "{:,}".format(len(self.cards)))

    def era_of(self, set_key):
        line = set_key.split("/")[0]
        return (self.lines.get(line) or {}).get("era") or "modern"

    def card_url(self, card, locale="en"):
        loc = locale if locale in LOCALES else "en"
        set_key = card.get("s") or ""
        return "%s/%s/one-piece/%s/%s/%s/" % (SITE, loc, self.era_of(set_key), set_key, card.get("g") or "")

    def version(self, card, locale="en"):
        set_key = card.get("s") or ""
        line = set_key.split("/")[0]
        set_info = self.sets.get(set_key) or {}
        base, kind, kind_n = split_rarity(card.get("r"))
        return {
            "code": card.get("c"),
            "slug": card.get("g"),
            "name": card.get("n"),
            "name_ja": card.get("ja"),
            "rarity": card.get("r"),
            "base_rarity": base,
            "kind": kind,
            "kind_n": kind_n,
            "set": set_key,
            "set_name": set_info.get("name") or set_key,
            "set_kind": set_info.get("kind"),
            "line": line,
            "line_name": (self.lines.get(line) or {}).get("name") or line,
            "era": self.era_of(set_key),
            "year": card.get("y") or set_info.get("y"),
            "month": card.get("m") or set_info.get("m"),
            "distribution": card.get("d"),
            "category": card.get("k"),
            "colors": card.get("col"),
            "reprint_of": card.get("of"),
            "url": self.card_url(card, locale),
        }

    def versions(self, code, locale="en"):
        return [self.version(card, locale) for card in self.by_code.get(code.upper(), [])]


def load_index(data_dir=None, required=True):
    places = index_candidates(data_dir)
    for path in places:
        if path.is_file():
            try:
                with path.open(encoding="utf-8") as handle:
                    return Index(json.load(handle), path)
            except (ValueError, OSError) as exc:
                raise ToolError("Cannot read the card index at %s: %s" % (path.as_posix(), exc))
    if required:
        raise ToolError(index_missing_message(places))
    return None


def parse_modern(code):
    """'OP05-119' -> ('OP05', 119); 'P-001' -> ('P', 1); anything else -> None."""
    text = unicodedata.normalize("NFKC", str(code or "")).strip().upper()
    match = MODERN_ARG_RE.match(text)
    if match:
        return match.group(1) + match.group(2), int(match.group(3))
    match = PROMO_ARG_RE.match(text)
    if match:
        return "P", int(match.group(1))
    return None


def norm_code(raw):
    """Canonical code: 'op05 119' / 'OP-05-119' -> 'OP05-119'. Other codes: trimmed, as typed."""
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()
    text = re.sub(r"\s+", " ", text)
    upper = text.upper()
    match = re.match(r"^(OP|ST|EB|PRB)[\s\-_]?(\d{2})[\s\-_]?(\d{3})$", upper)
    if match:
        return "%s%s-%s" % match.groups()
    match = PROMO_ARG_RE.match(upper)
    if match:
        return "P-%s" % match.group(1)
    return text


def split_rarity(label):
    """'Secret Rare (Parallel 2)' -> ('Secret Rare', 'parallel', 2). No suffix -> kind 'base'."""
    if not label:
        return None, "base", None
    match = RARITY_LABEL_RE.match(label)
    if not match:
        return label.strip(), "base", None
    number = int(match.group(3)) if match.group(3) else 1
    return match.group(1).strip(), match.group(2).lower(), number


NAME_SUFFIX_RE = re.compile(r"\s*\((?:Parallel|Reprint)(?:\s+\d+)?\)\s*$", re.IGNORECASE)


def base_name(name):
    """'Shanks (Parallel)' -> 'Shanks'. Some index rows carry the version in the card name."""
    return NAME_SUFFIX_RE.sub("", str(name or "")).strip()


def distinct_names(versions):
    """Card names of these versions, version suffix dropped, order kept, no repeats."""
    names = []
    for ver in versions:
        name = base_name(ver.get("name"))
        if name and name not in names:
            names.append(name)
    return names


def find_sets(index, raw):
    """Set keys of the index that fit what the user typed: 'OP05', 'op-05', 'Romance Dawn', a line."""
    want = re.sub(r"[^a-z0-9]", "", norm_text(str(raw)))
    if not want:
        return []
    found = []
    for key, info in index.sets.items():
        line, _, slug = key.partition("/")
        slug_n = re.sub(r"[^a-z0-9]", "", slug.lower())
        line_n = re.sub(r"[^a-z0-9]", "", line.lower())
        name_n = re.sub(r"[^a-z0-9]", "", norm_text(info.get("name") or ""))
        line_name_n = re.sub(r"[^a-z0-9]", "", norm_text((index.lines.get(line) or {}).get("name") or ""))
        if want in (slug_n, line_n, line_n + slug_n):
            found.append(key)
        elif len(want) >= 4 and (want in name_n or want in line_n or want in line_name_n):
            found.append(key)
    return found


def version_line(number, ver):
    when = ""
    if ver.get("year"):
        when = " (%s%s)" % (ver["year"], "-%02d" % ver["month"] if ver.get("month") else "")
    label = ver.get("rarity") or "rarity not recorded"
    where = ver.get("set_name") or ""
    if ver.get("era") == "vintage" and ver.get("line_name") and ver["line_name"] not in where:
        where = "%s, %s" % (ver["line_name"], where)
    return "%2d. %-26s %s%s  [%s]" % (number, label, where, when, ver.get("kind"))


def check_exists(index, raw_code, rarity=None, set_name=None, lang=None, locale="en"):
    """Pure function: does this code exist in the index, and do rarity / set fit?"""
    code = norm_code(raw_code)
    result = {
        "command": "exists",
        "code_input": raw_code,
        "code": code,
        "status": "bad_code",
        "risk_sign": False,
        "summary": "",
        "versions": [],
        "version_count": 0,
        "checks": [],
        "notes": [],
        "index": {"generated": index.generated, "cards": len(index.cards), "coverage": COVERAGE_NOTE},
    }
    if not code:
        result["summary"] = "No code given."
        return result

    modern = parse_modern(code)
    versions = index.versions(code, locale)
    result["shape"] = "modern" if modern else "other"
    lang_n = norm_lang(lang)

    if not versions:
        if modern and modern[0] != "P" and modern[0] in index.prefix_numbers:
            numbers = index.prefix_numbers[modern[0]]
            low, high = min(numbers), max(numbers)
            if modern[1] > high or modern[1] < low:
                result["status"] = "out_of_known_range"
                result["risk_sign"] = True
                result["summary"] = (
                    "%s is not in the index. The index lists %s-%03d to %s-%03d (%d codes). A number "
                    "outside that range is a risk sign. Read the code again on the card: a misread "
                    "digit is the usual cause. Unknown, not proof of a fake."
                    % (code, modern[0], low, modern[0], high, len(numbers)))
            else:
                result["status"] = "not_in_index"
                result["summary"] = (
                    "%s is not in the index, although %s-%03d to %s-%03d are listed. Unknown, not "
                    "proof of a fake." % (code, modern[0], low, modern[0], high))
        elif modern and modern[0] == "P":
            result["status"] = "not_in_index"
            result["summary"] = (
                "%s is not in the index. Promo numbers are shared across regions: a promo released "
                "only outside Japan, or after the index date (%s), is absent. Unknown, not proof of "
                "a fake." % (code, index.generated))
        elif modern:
            known = sorted(p for p in index.prefix_numbers if p[:2] == modern[0][:2] and p != "P")
            span = " The index has %s to %s." % (known[0], known[-1]) if known else ""
            result["status"] = "not_in_index"
            result["summary"] = (
                "%s is not in the index: the set prefix %s is not listed (index generated %s).%s It can "
                "be a newer set or a misread code. Unknown, not proof of a fake."
                % (code, modern[0], index.generated, span))
        else:
            result["status"] = "not_in_index"
            result["summary"] = (
                "%s is not in the index. Vintage and promo codes are printed in many formats, so try "
                "the card name with bounty. Unknown, not proof of a fake." % code)
            short = re.match(r"^(OP|ST|EB|PRB)[\s\-_]?(\d)[\s\-_](\d{3})$", code.upper())
            if short:
                padded = "%s0%s-%s" % short.groups()
                if index.versions(padded):
                    result["did_you_mean"] = padded
                    result["notes"].append(
                        "Modern codes have a two-digit set number. %s is in the index: run the check "
                        "again with that code if it is what the card says." % padded)
        result["notes"].append(COVERAGE_NOTE)
        _lang_note(result, lang_n, modern)
        return result

    # the code exists
    matched_sets = find_sets(index, set_name) if set_name else None
    if matched_sets and len(distinct_names(versions)) > 1:
        # several different cards share this code (vintage lines): keep the ones in the set given,
        # before the checks run, so that every "no. N" below points at a line of the list printed
        kept = [v for v in versions if v["set"] in matched_sets]
        if kept and len(kept) < len(versions):
            result["notes"].append(
                "%d cards carry the code %s across the index. Only the %d in the set you gave are listed."
                % (len(versions), code, len(kept)))
            versions = kept
    if set_name:
        if not matched_sets:
            result["checks"].append({
                "check": "set", "given": set_name, "result": "unknown",
                "detail": "No set of the index fits %r. Set check skipped." % set_name})
        else:
            in_set = [i for i, v in enumerate(versions, 1) if v["set"] in matched_sets]
            if in_set:
                names = sorted({versions[i - 1]["set_name"] for i in in_set})
                result["checks"].append({
                    "check": "set", "given": set_name, "result": "match", "versions": in_set,
                    "detail": "%d of %d versions %s in %s (%s)." % (
                        len(in_set), len(versions), "is" if len(in_set) == 1 else "are", ", ".join(names),
                        ", ".join("no. %d" % i for i in in_set[:12]))})
            else:
                have = sorted({v["set_name"] for v in versions})
                shown = ", ".join(have[:8]) + (" and %d more" % (len(have) - 8) if len(have) > 8 else "")
                result["checks"].append({
                    "check": "set", "given": set_name, "result": "mismatch",
                    "detail": "The index has no version of %s in a set that fits %r. It lists this code "
                              "in: %s." % (code, set_name, shown)})

    if rarity:
        key = re.sub(r"[\s\-_]+", " ", norm_text(str(rarity)))
        if key in KIND_ALIASES:
            kind = KIND_ALIASES[key]
            hits = [i for i, v in enumerate(versions, 1) if v["kind"] == kind]
            label = "%s version" % kind
            extra = ""
            if key.startswith("manga"):
                extra = " The index does not label manga art: it is one of the parallel versions."
        else:
            want = RARITY_ALIASES.get(key)
            if want:
                hits = [i for i, v in enumerate(versions, 1) if (v["base_rarity"] or "").lower() == want.lower()]
                label = want
            else:
                hits = [i for i, v in enumerate(versions, 1)
                        if key in ((v["rarity"] or "").lower(), (v["base_rarity"] or "").lower())]
                label = str(rarity)
            extra = ""
        unrecorded = [v for v in versions if not v["rarity"]]
        if not hits and unrecorded:
            result["checks"].append({
                "check": "rarity", "given": rarity, "reads_as": label, "result": "unknown",
                "detail": "The index records no rarity for %d of the %d version%s listed, so %s can neither "
                          "be confirmed nor ruled out. Rarity check skipped." % (
                              len(unrecorded), len(versions), "" if len(versions) == 1 else "s", label)})
        elif hits:
            result["checks"].append({
                "check": "rarity", "given": rarity, "reads_as": label, "result": "match", "versions": hits,
                "detail": "%s fits %d of %d versions (%s).%s" % (
                    label, len(hits), len(versions), ", ".join("no. %d" % i for i in hits[:12]), extra)})
        else:
            have = sorted({v["rarity"] or "not recorded" for v in versions})
            shown = ", ".join(have[:10]) + (" and %d more" % (len(have) - 10) if len(have) > 10 else "")
            result["checks"].append({
                "check": "rarity", "given": rarity, "reads_as": label, "result": "mismatch",
                "detail": "No version of %s in the index is a %s. The index has: %s. A rarity that does "
                          "not fit the code is a risk sign or a seller mistake: ask for a close photo of "
                          "the code and the rarity mark at the bottom of the card.%s" % (code, label, shown, extra)})

    matched = [c for c in result["checks"] if c["result"] == "match"]
    if len(matched) == 2:
        both = sorted(set(matched[0]["versions"]) & set(matched[1]["versions"]))
        if both:
            result["checks"].append({
                "check": "rarity and set together", "given": "%s + %s" % (rarity, set_name), "result": "match",
                "versions": both,
                "detail": "Version%s %s fit%s both." % (
                    "" if len(both) == 1 else "s", ", ".join("no. %d" % i for i in both[:12]),
                    "s" if len(both) == 1 else "")})
        else:
            result["checks"].append({
                "check": "rarity and set together", "given": "%s + %s" % (rarity, set_name), "result": "mismatch",
                "detail": "The rarity fits some versions and the set fits others, but no single version of %s "
                          "in the index has both. Ask the seller which product the card came from." % code})
    mismatches = [c for c in result["checks"] if c["result"] == "mismatch"]
    result["versions"] = versions
    result["version_count"] = len(versions)
    names = distinct_names(versions)
    set_keys = sorted({v["set"] for v in versions})
    result["names"] = names
    if len(names) > 1:
        result["notes"].append(
            "%d cards in %d sets share the code %s. Give --set (a line or a set) to narrow it down."
            % (len(versions), len(set_keys), code))
    if mismatches:
        result["status"] = "found_with_mismatch"
        result["risk_sign"] = True
        result["summary"] = (
            "%s exists in the index (%d version%s), but what you gave does not fit: %s."
            % (code, len(versions), "" if len(versions) == 1 else "s",
               " and ".join(c["check"] for c in mismatches)))
    else:
        result["status"] = "found"
        if len(names) > 1:
            counted = "%d different cards carry this code" % len(versions)
        else:
            counted = "%d version%s%s" % (len(versions), "" if len(versions) == 1 else "s",
                                          " of " + names[0] if names else "")
        result["summary"] = (
            "%s exists in the index: %s. This says the card can exist. It says nothing "
            "about the copy in front of you." % (code, counted))
    if len(versions) > 1:
        result["notes"].append(
            "A bare code is not enough: pick the version (bounty) before you compare prices. "
            "Versions of one code can sell at very different prices.")
    _lang_note(result, lang_n, modern)
    return result


def _lang_note(result, lang_n, modern):
    if modern:
        if lang_n == "JP":
            result["notes"].append(
                "Language JP: the index lists Japanese-version cards, so this is the right reference. "
                "The newest promos can lag behind the index date.")
        elif lang_n:
            result["notes"].append(
                "Language %s: the index lists Japanese-version cards. Other languages use the same "
                "codes, but sets, release dates, promos and some parallels differ. A version that is "
                "missing here can exist in %s: unknown, not proof of a fake." % (lang_n, lang_n))
        else:
            result["notes"].append(
                "Language not given. The index lists Japanese-version cards; other languages use the "
                "same codes but can have versions that are missing here.")
    elif lang_n:
        result["notes"].append("Vintage lines are listed as released. The index does not split them by language.")
    if lang_n:
        result["lang"] = lang_n


def render_exists(result):
    out = ["Code check: %s" % (result["code"] or "(empty)")]
    idx = result["index"]
    out.append("Index: Bountypedia card index, generated %s (%s cards)." % (
        idx["generated"], "{:,}".format(idx["cards"])))
    out.append("")
    out.append(wrap("Result: " + result["summary"]))
    versions = result["versions"]
    if versions:
        out.append("")
        first = versions[0]
        head = "Versions of %s" % result["code"]
        if len(result.get("names") or []) == 1:
            ja = " (%s)" % first["name_ja"] if first.get("name_ja") else ""
            extra = ", ".join(x for x in (first.get("category"), first.get("colors")) if x)
            head += " %s%s%s" % (result["names"][0], ja, ", " + extra if extra else "")
        out.append(head + ":")
        limit = 30
        for number, ver in enumerate(versions[:limit], 1):
            line = version_line(number, ver)
            if len(result.get("names") or []) > 1:
                line += "  " + (ver.get("name") or "")
            out.append("  " + line)
            if ver.get("distribution"):
                out.append(wrap(ver["distribution"], "      "))
            out.append("      " + ver["url"])
        if len(versions) > limit:
            out.append("  ... and %d more. Use --set to narrow it down, or --json for all." % (len(versions) - limit))
    if result["checks"]:
        out.append("")
        out.append("Checks on what you gave:")
        for check in result["checks"]:
            out.append(wrap("%s %r: %s. %s" % (
                check["check"].capitalize(), check["given"], check["result"].upper(), check["detail"]), "  "))
    if result["notes"]:
        out.append("")
        out.append("Notes:")
        for note in result["notes"]:
            out.append(bullet(note))
    out.append("")
    if result["status"] in ("found", "found_with_mismatch"):
        out.append(wrap("Next: pick the version, then score the listing with `%s listing` and check the "
                        "item in hand with `%s card-checks --code %s`." % (TOOL, TOOL, result["code"])))
    else:
        out.append(wrap("Next: read the code again on the card or in the photos, try bounty with the "
                        "card name, and ask the seller for a close photo of the bottom of the card."))
    return "\n".join(out)


# --------------------------------------------------------------------------- reference tables

def load_refs(refs_dir=None):
    folder = Path(refs_dir) if refs_dir else DEFAULT_REFS_DIR
    path = folder / "red-flags.json"
    if not path.is_file():
        raise ToolError("Reference table not found: %s. It ships next to this tool in references/." % path.as_posix())
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (ValueError, OSError) as exc:
        raise ToolError("Cannot read %s: %s" % (path.as_posix(), exc))


def load_graders(refs_dir=None):
    folder = Path(refs_dir) if refs_dir else DEFAULT_REFS_DIR
    path = folder / "graders.json"
    if not path.is_file():
        raise ToolError("Reference table not found: %s. It ships next to this tool in references/." % path.as_posix())
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (ValueError, OSError) as exc:
        raise ToolError("Cannot read %s: %s" % (path.as_posix(), exc))


def load_checks(refs_dir=None):
    folder = Path(refs_dir) if refs_dir else DEFAULT_REFS_DIR
    path = folder / "checks.md"
    if not path.is_file():
        raise ToolError("Checklist not found: %s. It ships next to this tool in references/." % path.as_posix())
    try:
        return parse_checks(path.read_text(encoding="utf-8"))
    except (ValueError, OSError) as exc:
        raise ToolError("Cannot read %s: %s" % (path.as_posix(), exc))


def parse_checks(markdown):
    """checks.md -> [{'key', 'title', 'items': [...]}]. Sections start with '## [key] Title'."""
    sections = []
    current = None
    for raw in markdown.splitlines():
        line = raw.rstrip()
        head = re.match(r"^##\s+\[([a-z0-9_-]+)\]\s+(.*)$", line)
        if head:
            current = {"key": head.group(1), "title": head.group(2).strip(), "items": []}
            sections.append(current)
            continue
        if current is None or not line.strip():
            continue
        item = re.match(r"^\s*(?:\d+\.|-)\s+(.*)$", line)
        if item:
            current["items"].append(item.group(1).strip())
        elif current["items"]:
            current["items"][-1] += " " + line.strip()
    return sections


# --------------------------------------------------------------------------- listing score

GRADER_TEXT_RE = re.compile(
    r"(?<!price )\b(psa|bgs|cgc|sgc|bvg|ars|tag|beckett)\s*[-:]?\s*(10|9\.5|8\.5|[1-9])(?![\d.])")
RAW_WORD_RE = re.compile(
    r"(?<!not )(?<!no )\braw\b|\bun[\s-]?graded\b|\bunslabbed\b|\bnon[\s-]graded\b|"
    r"\b(?:not|never) (?:been )?(?:graded|slabbed)\b|\bnon grad[ée]e?s?\b|未鑑定")
ASKING_SOURCE_RE = re.compile(
    r"\basking\b|\blist(?:ed|ing|ings)\b|\bbuy it now\b|\bactive\b|\bfor sale\b|出品中|\ben vente\b|\bannonces?\b")
GRADED_WORD_RE = re.compile(
    r"(?<!not )(?<!never )(?<!non )(?<!non-)\bgraded\b|\bslab(?:bed|s)?\b|\bgem[\s-]?(?:mint|mt)\b|鑑定品|鑑定済")
# 7 to 10 digits on their own. "12345678," and "12345678." at the end of a phrase count;
# "12,345,678" and "12345678.50" are amounts and do not.
CERT_TEXT_RE = re.compile(r"(?<!\d)(?<!\d[.,])(\d{7,10})(?![.,]?\d)")
SEALED_TEXT_RE = re.compile(
    r"\bbooster box(?:es)?\b|\bsealed (?:box|case|display)\b|\bdisplay box\b|\bbooster display\b|"
    r"\bbooster packs?\b|\bsealed packs?\b|(?<!デッキ)(?<!ストレージ)ボックス")
# words that also describe a single card ("unopened promo", "sent in a carton"): they mean sealed
# product only when the text carries no card code
SEALED_SOFT_RE = re.compile(r"\bcarton\b|\bdisplays?\b(?! (?:case|stand|frame|piece))|未開封")
COUNTRY_ALIASES = {
    "CHINA": "CN", "MAINLAND CHINA": "CN", "PRC": "CN", "CHINE": "CN", "中国": "CN",
    "HONG KONG": "HK", "HONGKONG": "HK", "香港": "HK",
    "JAPAN": "JP", "JAPON": "JP", "日本": "JP",
    "UNITED STATES": "US", "USA": "US", "UNITED KINGDOM": "GB", "UK": "GB",
}
PROTECTED_PAYMENTS = (
    "protected", "goods-and-services", "platform", "card", "paypal-goods-and-services", "paypal-g&s",
    "g&s", "credit-card", "debit-card", "checkout", "platform-checkout", "buyer-protection")
UNPROTECTED_PAYMENT_ALIASES = (
    "f&f", "ff", "fnf", "paypal-friends-and-family", "paypal-f&f", "paypal-ff", "western-union",
    "moneygram", "cash-app")
LANG_TEXT = (
    ("JP", re.compile(r"\bjapanese\b|\bjapan\b|\bjpn?\b|日本語|日本")),
    ("EN", re.compile(r"\benglish\b|\beng\b|英語")),
    ("CN", re.compile(r"\bchinese\b|简中|簡中|中文")),
    ("KR", re.compile(r"\bkorean\b|한국")),
    ("FR", re.compile(r"\bfrench\b|\bfran[cç]ais\b")),
)
RARITY_CLAIMS = (
    ("Secret Rare", re.compile(r"\bsec\b|\bsecret rare\b")),
    ("Super Rare", re.compile(r"\bsr\b|\bsuper rare\b")),
    ("Treasure Rare", re.compile(r"\btreasure rare\b|\btr\b")),
    ("Special", re.compile(r"\bsp\b|\bsp card\b|\bspecial card\b")),
    ("Uncommon", re.compile(r"\buc\b|\buncommon\b")),
)
PARALLEL_CLAIM_RE = re.compile(r"\bparallel\b|\balt(?:ernate|ernative)?[\s-]?art\b|\baa\b|\bmanga\b|パラレル")
UNPROTECTED_NOTE_PAYMENTS = ("cash-in-person", "cash")
OBSERVED_HELP = "cert-hidden, cert-no-record, cert-mismatch, label-off, photo-mismatch, box-flaps-off, box-contents-loose"


def _compile(patterns):
    return [re.compile(p, re.IGNORECASE | re.UNICODE) for p in patterns or []]


def _is_negated(text, start, end, spans, negation):
    """True when the match at [start, end) sits right after a negation word (or before a Japanese one)."""
    tail = text[end:end + 14].lstrip()
    for post in negation.get("post_ja") or []:
        if tail.startswith(post):
            return True
    negators = set(negation.get("before") or [])
    fillers = set(negation.get("fillers") or [])
    pos = start
    for _ in range(7):
        while pos > 0 and text[pos - 1] in " \t,-\"":
            pos -= 1
        if pos <= 0:
            return False
        jumped = False
        for span_start, span_end in spans:
            if span_end == pos and span_start < start:
                pos = span_start
                jumped = True
                break
        if jumped:
            continue
        match = re.search(r"[^\s,;:.!?|/()\[\]\"]+$", text[:pos])
        if not match:
            return False
        word = match.group(0).strip("'-")
        if word in negators:
            return True
        if word in fillers:
            pos = match.start()
            continue
        return False
    return False


def match_text_flag(flag, text, negation):
    """Returns (evidence, negated): matched words that count, and matched words that were negated."""
    found = []
    for negatable, key in ((True, "patterns"), (False, "patterns_literal")):
        for regex in _compile(flag.get(key)):
            for match in regex.finditer(text):
                if match.end() > match.start():
                    found.append((match.start(), match.end(), match.group(0).strip(), negatable))
    found.sort()
    spans = [(s, e) for s, e, _, _ in found]
    evidence, negated = [], []
    for start, end, word, negatable in found:
        if negatable and _is_negated(text, start, end, spans, negation):
            if word not in negated:
                negated.append(word)
        elif word not in evidence:
            evidence.append(word)
    return evidence, negated


def band_for(refs, score):
    for band in refs.get("bands") or []:
        if band["min"] <= score <= band["max"]:
            return band
    return {"band": "high", "label": "HIGH", "min": 50, "max": 100}


def _tier_weight(tiers, value):
    for tier in tiers:
        if "at_most" in tier and value <= Decimal(str(tier["at_most"])):
            return tier["weight"]
        if "below" in tier and value < Decimal(str(tier["below"])):
            return tier["weight"]
    return 0


def _as_int(raw, what):
    if raw is None or raw == "":
        return None
    if isinstance(raw, float) and raw == int(raw):
        raw = int(raw)
    text = unicodedata.normalize("NFKC", str(raw)).strip()
    if re.match(r"^\d{1,3}(?:[,.' ]\d{3})+$", text):
        text = re.sub(r"[,.' ]", "", text)
    try:
        if isinstance(raw, bool):
            raise ValueError("not a number")
        value = int(text)
    except ValueError:
        raise ToolError("%s must be a whole number, got %r." % (what, raw))
    if value < 0:
        raise ToolError("%s cannot be negative, got %r." % (what, raw))
    return value


def _as_bool(value):
    """True / 'yes' / 'true' / 1 -> True; 'no' / 'false' / '' / None -> False."""
    if isinstance(value, str):
        return norm_text(value) in ("1", "true", "yes", "y", "sealed")
    return bool(value)


def codes_in_text(text):
    """Modern card codes written in a title: 'OP05-119', 'op-05-119', 'P-001'. Order kept, no repeats."""
    upper = unicodedata.normalize("NFKC", text or "").upper()
    codes = []
    for match in TEXT_CODE_RE.finditer(upper):
        code = "%s%s-%s" % (match.group(1), match.group(2), match.group(3)) if match.group(1) else "P-%s" % match.group(5)
        if code not in codes:
            codes.append(code)
    return codes


GENERIC_LINE_WORDS = set(["one", "piece", "card", "cards", "game", "collection", "original", "with", "the"])


def _vintage_metal_line(index, text):
    """Name of a vintage line that has a 'Metal' rarity and is named in the text, else None."""
    lines = getattr(index, "_metal_lines", None)
    if lines is None:
        lines = {}
        for card in index.cards:
            if "metal" in str(card.get("r") or "").lower():
                line = str(card.get("s") or "").split("/")[0]
                info = index.lines.get(line) or {}
                if info.get("era") == "vintage":
                    words = re.split(r"[^a-z0-9]+", norm_text("%s %s" % (info.get("name") or "", info.get("publisher") or "")))
                    lines[info.get("name") or line] = set(w for w in words if len(w) >= 5 and w not in GENERIC_LINE_WORDS)
        index._metal_lines = lines
    tokens = set(re.split(r"[^a-z0-9]+", text))
    for name, words in lines.items():
        if words & tokens:
            return name
    return None


def score_listing(refs, listing, index=None, locale="en"):
    """Pure function. listing = dict of what the user gave. Returns the scored result."""
    sources = refs.get("sources") or {}
    negation = refs.get("negation") or {}
    input_flags = {f["id"]: f for f in refs.get("input_flags") or []}
    observed_flags = {f["key"]: f for f in refs.get("observed_flags") or []}

    title = str(listing.get("title") or "")
    description = str(listing.get("description") or "")
    if not title.strip() and not description.strip():
        raise ToolError("Give the listing text: --title \"...\" (and --description \"...\" if there is one).")
    text = norm_text(title + " \n " + description)

    hits = {}
    order = []
    notes = []
    not_checked = []
    clear = []  # facts that were given, checked, and raised no sign

    def add_hit(flag, weight, evidence):
        fid = flag["id"]
        if fid in hits:
            for item in evidence:
                if item not in hits[fid]["evidence"]:
                    hits[fid]["evidence"].append(item)
            return
        hits[fid] = {
            "id": fid, "group": flag.get("group"), "weight": int(weight), "label": flag.get("label"),
            "evidence": list(evidence), "reason": flag.get("reason"), "ask": flag.get("ask") or "",
            "basis": flag.get("basis"), "sources": list(flag.get("sources") or []),
        }
        order.append(fid)

    # language: the option wins, then the text
    lang = norm_lang(listing.get("lang"))
    lang_from = "option" if lang else None
    if not lang:
        for code, regex in LANG_TEXT:
            if regex.search(text):
                lang, lang_from = code, "text"
                break
    if not lang and re.search(r"[\u3040-\u30ff]", text):
        lang, lang_from = "JP", "script"

    # card codes in the text, read against the index
    codes = codes_in_text(title + " " + description)
    code_reports = []
    reprint_in_index = False
    if codes and index is None:
        notes.append("Card index not found: the code check was skipped. " + COVERAGE_NOTE)
    if index is not None:
        for code in codes[:5]:
            report = check_exists(index, code, locale=locale)
            code_reports.append(report)
            if any(v["kind"] == "reprint" for v in report["versions"]):
                reprint_in_index = True
        if len(codes) > 5:
            notes.append("%d card codes in the text: only the first 5 were read. This looks like a lot." % len(codes))

    # words
    name_words = {}
    for report in code_reports:
        for name in report.get("names") or []:
            for token in re.split(r"[^a-z0-9]+", norm_text(name)):
                if len(token) >= 3:
                    name_words[token] = name
    distributions = []
    for report in code_reports:
        for ver in report["versions"]:
            if ver.get("distribution") and ver["distribution"] not in distributions:
                distributions.append(ver["distribution"])
    metal_line = _vintage_metal_line(index, text) if index is not None else None
    grade_claim = False
    hits_before_text = len(order)
    for flag in refs.get("text_flags") or []:
        evidence, negated = match_text_flag(flag, text, negation)
        in_name = [word for word in evidence if word in name_words]
        for word in in_name:
            notes.append('The word "%s" is part of the card name in the index (%s), so it was not scored.'
                         % (word, name_words[word]))
        evidence = [word for word in evidence if word not in name_words]
        for word in list(evidence):
            origin = [d for d in distributions if word in norm_text(d)]
            if origin:
                notes.append('The index says this card was distributed this way: "%s". The words "%s" fit '
                             'that, so they were not scored.' % (origin[0], word))
                evidence.remove(word)
            elif flag["id"] == "novelty_words" and "metal" in word and metal_line:
                notes.append('The text says "%s". The index lists metal cards in the vintage line %s, so the '
                             'words were not scored. Modern ONE PIECE CARD GAME cards are not metal.'
                             % (word, metal_line))
                evidence.remove(word)
        for word in negated:
            notes.append('The text says "%s" after a negation. A seller\'s statement is not a check, so it '
                         'is not scored.' % word)
        if not evidence:
            continue
        quoted = ['"%s"' % e for e in evidence[:5]]
        if flag["id"] == "reprint_word" and reprint_in_index:
            notes.append("The text says %s. The index lists an official Reprint version of the code in the "
                         "title, so the word was not scored. Confirm which product the card comes from."
                         % ", ".join(quoted))
            continue
        if flag["id"] == "no_shrink" and lang == "JP":
            notes.append("The text says %s. Japanese boxes are reported to be distributed without shrink "
                         "wrap, so this was not scored. Judge the box and its flaps." % ", ".join(quoted))
            continue
        if flag["id"] == "grade_claim_raw":
            grade_claim = True
        add_hit(flag, flag["weight"], ["Text says " + ", ".join(quoted)])
    if len(order) == hits_before_text:
        clear.append("the words of the title and description")

    by_id = {f["id"]: f for f in refs.get("text_flags") or []}

    # what the user observed
    observed = []
    raw_observed = listing.get("observed") or []
    if isinstance(raw_observed, str):
        raw_observed = [raw_observed]
    for raw in raw_observed:
        for key in str(raw).split(","):
            key = norm_text(key).replace("_", "-").replace(" ", "-")
            if key and key not in observed:
                observed.append(key)
    for key in observed:
        if key not in observed_flags:
            raise ToolError("--observed does not know %r. It takes: %s." % (key, OBSERVED_HELP))

    # graded card or raw card? Decided here because the price check needs it.
    scrubbed = text
    for regex in _compile(by_id["grade_claim_raw"].get("patterns_literal")):
        scrubbed = regex.sub(" ", scrubbed)
    grader_match = GRADER_TEXT_RE.search(scrubbed)
    graded = bool(grader_match or GRADED_WORD_RE.search(scrubbed))
    cert_given = re.sub(r"\D", "", str(listing.get("cert") or "")) or None
    cert_found = cert_given
    raw_word = RAW_WORD_RE.search(text)
    raw_with_grade = False
    text_cert = CERT_TEXT_RE.search(text) if graded and not cert_given else None
    if cert_given:
        graded = True
    elif graded and grade_claim and not text_cert:
        # "will grade PSA 10", "PSA 10 candidate": a raw card with a guess, not a slab
        graded = False
        grader_match = None
    elif graded and raw_word and not text_cert:
        # "raw NM, PSA 10 sells for ...": the grade is a comparison, the card is not in a slab
        named = "%s %s" % (grader_match.group(1).upper(), grader_match.group(2)) if grader_match else "a grade"
        notes.append('The text says "%s" and also names %s. Read as a raw card: the grade is a comparison '
                     'or a guess, not this card\'s grade. Compare its price with raw copies, not with slabs. '
                     'If the item is a slab, pass --cert.' % (raw_word.group(0).strip(), named))
        graded = False
        grader_match = None
        raw_with_grade = True
    if graded and not cert_found:
        if text_cert:
            cert_found = text_cert.group(1)
            notes.append("A number that can be a cert number is in the text: %s. Check it with `%s slab`." % (cert_found, TOOL))
    grader_name = grader_match.group(1) if grader_match else None
    if grader_name == "beckett" or grader_name == "bvg":
        grader_name = "bgs"

    # price against the market price the user gave
    currency = (str(listing.get("currency") or "")).upper()
    market_currency = (str(listing.get("market_currency") or currency)).upper()
    price = parse_money(listing.get("price"), "the price") if listing.get("price") not in (None, "") else None
    market = parse_money(listing.get("market_price"), "the market price") \
        if listing.get("market_price") not in (None, "") else None
    market_label = "%s, %s" % (
        listing.get("market_source") or "user-supplied market price, source not given",
        "data date " + str(listing["market_date"]) if listing.get("market_date") else "date not given")
    price_info = None
    if price is not None:
        price_info = {"amount": str(price), "currency": currency or None, "kind": "asking price, user-supplied"}
    market_info = None
    if market is not None:
        market_info = {"amount": str(market), "currency": market_currency or None, "kind": market_label}
    if price is not None and not currency:
        notes.append("Currency not given (--currency): the amounts are shown without one and the "
                     "high-value check was skipped.")
    for what, raw_amount, amount in (("price", listing.get("price"), price),
                                     ("market price", listing.get("market_price"), market)):
        if amount is not None and reads_dot_as_thousands(raw_amount):
            notes.append('The %s "%s" was read as %s: a dot before three digits is taken as a thousands '
                         'separator. If you meant a decimal, write it with two decimals.'
                         % (what, str(raw_amount).strip(), "{:,.0f}".format(amount)))
    source_text = norm_text(str(listing.get("market_source") or ""))
    source_graded = bool(GRADER_TEXT_RE.search(source_text) or GRADED_WORD_RE.search(source_text))
    source_raw = bool(RAW_WORD_RE.search(source_text))
    if market is not None and ASKING_SOURCE_RE.search(source_text):
        notes.append('The market source you gave ("%s") reads like asking prices. An asking price is not a '
                     'sale: sellers can ask any figure, so the price check is weaker. Use sold prices '
                     '(bounty) if you can.' % listing.get("market_source"))
    if price is None:
        not_checked.append("Price: not given, so the price check and the high-value check were skipped.")
    elif market is None:
        not_checked.append("Price against the market: no market price given. Get one for the exact version, "
                           "language and condition (bounty), then pass --market-price.")
    elif market <= 0:
        not_checked.append("Price against the market: the market price is zero, check skipped.")
    elif market_currency != currency:
        not_checked.append("Price against the market: the price is in %s and the market price in %s. Convert "
                           "one of them first (bounty-net), then run again." % (currency or "?", market_currency or "?"))
    elif source_graded and not source_raw and not graded:
        not_checked.append('Price against the market: the market price you gave reads as the price of a graded '
                           'copy ("%s") and the listing reads as a raw card. A raw card is not compared with a '
                           'slab. Get the market price of raw copies of the same version (bounty), then '
                           'run again.' % listing.get("market_source"))
    elif source_raw and not source_graded and graded:
        not_checked.append('Price against the market: the market price you gave reads as the price of a raw '
                           'copy ("%s") and the listing reads as a graded card. A slab is not compared with a '
                           'raw card. Get the sold prices of the same grade (bounty: links.py card, then links.py comps), then run again.'
                           % listing.get("market_source"))
    else:
        flag = input_flags["price_under_market"]
        ratio = price / market
        weight = _tier_weight(flag["tiers"], ratio)
        percent = int(ratio * 100)  # rounded down, so the figure never contradicts the tier
        line = "Price is %d%% of the market price you gave: %s (asking price, user-supplied) against %s (%s)" % (
            percent, fmt_money(price, currency), fmt_money(market, market_currency), market_label)
        if weight:
            add_hit(flag, weight, [line])
        elif ratio > Decimal("1.5"):
            notes.append(line + ". Well above the market: a cost matter, not a fake sign (bounty).")
        else:
            notes.append(line + ". No price sign.")
        if not weight:
            clear.append("price against the market (%d%% of it)" % percent)

    # seller
    feedback = _as_int(listing.get("seller_feedback"), "Seller feedback")
    age_days = _as_int(listing.get("seller_age_days"), "Seller account age in days")
    positive = None
    if listing.get("seller_positive_pct") not in (None, ""):
        positive = parse_money(listing.get("seller_positive_pct"), "the positive-feedback rate",
                               dot_thousands=False)
        if positive > 100:
            raise ToolError("The positive-feedback rate is a percentage from 0 to 100, got %r."
                            % listing.get("seller_positive_pct"))
    if feedback is None:
        not_checked.append("Seller feedback count: not given (--seller-feedback).")
    else:
        flag = input_flags["seller_feedback_low"]
        weight = _tier_weight(flag["tiers"], Decimal(feedback))
        if weight:
            add_hit(flag, weight, ["Seller has %d rating%s" % (feedback, "" if feedback == 1 else "s")])
        else:
            clear.append("seller feedback (%d rating%s)" % (feedback, "" if feedback == 1 else "s"))
    if age_days is None:
        not_checked.append("Seller account age: not given (--seller-age-days).")
    else:
        flag = input_flags["seller_account_new"]
        weight = _tier_weight(flag["tiers"], Decimal(age_days))
        if weight:
            add_hit(flag, weight, ["Account is %d day%s old" % (age_days, "" if age_days == 1 else "s")])
        else:
            clear.append("seller account age (%d day%s)" % (age_days, "" if age_days == 1 else "s"))
    if positive is not None:
        flag = input_flags["seller_positive_low"]
        weight = _tier_weight(flag["tiers"], positive)
        if weight:
            add_hit(flag, weight, ["Positive feedback is %s%%" % positive])
        else:
            clear.append("seller positive feedback (%s%%)" % positive)
    flag = input_flags["high_value_new_seller"]
    threshold = (flag.get("thresholds") or {}).get(currency)
    if price is not None and threshold and price >= Decimal(threshold):
        weak = []
        if feedback is not None and feedback < 10:
            weak.append("%d rating%s" % (feedback, "" if feedback == 1 else "s"))
        if age_days is not None and age_days < 30:
            weak.append("account %d days old" % age_days)
        if weak:
            add_hit(flag, flag["weight"], ["%s (asking price, user-supplied) from a seller with %s" % (
                fmt_money(price, currency), " and ".join(weak))])
        elif feedback is not None or age_days is not None:
            clear.append("high-value check against the seller's history")
    elif price is not None and currency and not threshold and (
            (feedback is not None and feedback < 10) or (age_days is not None and age_days < 30)):
        notes.append("High-value check: no threshold is recorded for %s, so it did not run. Thresholds "
                     "exist for %s." % (currency, ", ".join(sorted(flag.get("thresholds") or {}))))

    # photos
    photos = norm_text(str(listing.get("photos") or "")) or None
    if photos in ("stock", "borrowed", "stock-or-borrowed"):
        add_hit(by_id["stock_photos"], by_id["stock_photos"]["weight"], ["You said the photos are stock or borrowed"])
    elif photos == "none":
        add_hit(input_flags["no_photos"], input_flags["no_photos"]["weight"], ["You said the listing has no photos"])
    elif photos == "own":
        clear.append("photos (the seller's own)")
        notes.append("Photos are the seller's own. For a high price, ask for one more with a paper showing "
                     "the username and today's date.")
    elif photos is None:
        not_checked.append("Photos: not given (--photos stock|own|none). Look at them: are they of the actual item?")
    else:
        raise ToolError("--photos takes stock, own or none, got %r." % listing.get("photos"))

    # returns
    returns = norm_text(str(listing.get("returns") or "")) or None
    if returns in ("no", "none", "false", "0"):
        add_hit(by_id["no_returns"], by_id["no_returns"]["weight"], ["You said the seller takes no returns"])
    elif returns in ("yes", "true", "1"):
        if "no_returns" not in hits:
            clear.append("returns (accepted)")
    elif returns is None:
        if "no_returns" not in hits:
            not_checked.append("Returns: not given (--returns yes|no).")
    else:
        raise ToolError("--returns takes yes or no, got %r." % listing.get("returns"))

    # payment
    payment = norm_text(str(listing.get("payment") or "")).replace("_", "-").replace(" ", "-") or None
    pay_flag = by_id["unprotected_payment"]
    if payment in (pay_flag.get("input") or {}).get("values", []) or payment in UNPROTECTED_PAYMENT_ALIASES:
        add_hit(pay_flag, pay_flag["weight"], ["You said the payment is %s" % payment])
    elif payment in UNPROTECTED_NOTE_PAYMENTS:
        if "unprotected_payment" not in hits:
            clear.append("payment (%s)" % payment)
        notes.append("Cash in person: meet in a public place or a card shop, and check the card in hand "
                     "(`%s card-checks`) before the money changes hands." % TOOL)
    elif payment in PROTECTED_PAYMENTS:
        if "unprotected_payment" not in hits:
            clear.append("payment (%s)" % payment)
    elif payment is None:
        if "unprotected_payment" not in hits:
            not_checked.append("Payment method: not given (--payment protected|friends-and-family|...).")
    else:
        raise ToolError("--payment takes protected, friends-and-family, bank-transfer, wire, crypto, gift-card, "
                        "zelle, venmo, cashapp, unprotected or cash-in-person, got %r." % listing.get("payment"))

    # where it ships from
    ships_from = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(listing.get("ships_from") or ""))).strip().upper() or None
    if ships_from:
        ships_from = COUNTRY_ALIASES.get(ships_from, ships_from)
        flag = input_flags["ships_from_soft"]
        if ships_from in flag.get("countries", []) and (lang or "") not in flag.get("exempt_langs", []):
            add_hit(flag, flag["weight"], ["Ships from %s" % ships_from])
        elif not re.match(r"^[A-Z]{2}$", ships_from):
            notes.append('Ships from "%s": not a two-letter country code, so the origin check did not run. '
                         'Give the code (CN, HK, JP, US, ...).' % ships_from)
        else:
            clear.append("ships from (%s)" % ships_from)
            notes.append("Ships from %s. If that is another country than yours, returns are slower and cost "
                         "postage, and duty or tax can apply (bounty-net)." % ships_from)
    else:
        not_checked.append("Ships from: not given (--ships-from, two-letter country code).")

    # graded card: is there a cert number to check?
    if graded and not cert_found and "cert-hidden" not in observed:
        add_hit(input_flags["slab_no_cert"], input_flags["slab_no_cert"]["weight"],
                ["Graded card%s and no cert number in what you gave" % (
                    " (%s %s)" % (grader_match.group(1).upper(), grader_match.group(2)) if grader_match else "")])
    elif graded and cert_given and not any(key.startswith("cert-") for key in observed):
        clear.append("cert number (%s)" % cert_given)
    for key in observed:
        flag = observed_flags[key]
        add_hit(flag, flag["weight"], ["You observed: %s" % key])

    # card code checks against the index
    if len(code_reports) == 1:
        report = code_reports[0]
        code = report["code"]
        if report["status"] == "out_of_known_range":
            add_hit(input_flags["code_out_of_range"], input_flags["code_out_of_range"]["weight"], [report["summary"]])
        elif report["status"] == "not_in_index":
            notes.append(report["summary"])
        elif report["versions"]:
            _name_and_version_checks(refs, report, text, add_hit, notes, input_flags, lang)
            if "code_name_mismatch" not in hits and "version_claim_mismatch" not in hits:
                clear.append("card code %s against the index" % code)
    elif len(code_reports) > 1:
        for report in code_reports:
            if report["status"] == "out_of_known_range":
                add_hit(input_flags["code_out_of_range"], input_flags["code_out_of_range"]["weight"], [report["summary"]])
        notes.append("%d card codes in the text (%s): name and version checks need one card per listing."
                     % (len(codes), ", ".join(codes[:5])))

    # codes with a reported counterfeit note: said, not scored
    watch = []
    for note in refs.get("card_notes") or []:
        note_code = str(note.get("code") or "").upper()
        if note_code in codes and note_code not in watch:
            watch.append(note_code)
    for note_code in watch:
        who = []
        for note in refs.get("card_notes") or []:
            if str(note.get("code") or "").upper() == note_code:
                label = "%s (%s, %s)" % (note.get("reported_by"), note.get("kind"), note.get("date"))
                if label not in who:
                    who.append(label)
        notes.append("Reports exist about copies of %s: %s. Not scored, because it says nothing about this "
                     "seller. Read them with `%s card-checks --code %s`." % (note_code, "; ".join(who), TOOL, note_code))

    # what kind of item is it
    sealed_opt = _as_bool(listing.get("sealed"))
    sealed_by_text = bool(SEALED_TEXT_RE.search(text)) or (bool(SEALED_SOFT_RE.search(text)) and not codes)
    sealed = sealed_opt or (sealed_by_text and not graded)
    if sealed and not sealed_opt:
        notes.append("Read as sealed product because of the wording. Pass --sealed to say so yourself.")
    item_type = "sealed" if sealed else ("slab" if graded else "single")
    if not codes and item_type != "sealed":
        notes.append("No modern card code (such as OP05-119) in the text. Ask for the code printed at the "
                     "bottom of the card, or identify the card with bounty.")
    if grade_claim and not graded:
        notes.append("The card is sold raw with a grade claim: compare its price with raw copies, not with slabs.")
    if sealed and not any(k in observed for k in ("box-flaps-off", "box-contents-loose")):
        not_checked.append("Box condition: look at the photos for flaps, glue and wrap, then pass "
                           "--observed box-flaps-off or box-contents-loose if you see them.")
    if lang and lang != "JP" and any(r["versions"] for r in code_reports):
        notes.append("The versions listed for the code come from the index of Japanese-version cards. This "
                     "listing reads as %s: other languages use the same codes, but sets, promos and some "
                     "parallels differ, so a version can be missing from the list. Unknown, not proof of a "
                     "fake." % lang)
    if not lang:
        notes.append("Language not stated. Japanese and English versions sell at different prices: ask which it is.")
    elif lang_from == "script":
        notes.append("The text is written in Japanese, so the item was read as the Japanese version. "
                     "Confirm it with the seller, or pass --lang.")

    # score
    raw_sum = sum(hits[fid]["weight"] for fid in order)
    cap = int(refs.get("score_cap") or 100)
    score = min(raw_sum, cap)
    band = band_for(refs, score)
    for fid in order:
        hits[fid]["stops"] = fid in STOP_FLAGS
    flags = sorted((hits[fid] for fid in order), key=lambda h: -h["weight"])
    stop_signs = [fid for fid in order if fid in STOP_FLAGS]

    if band["band"] == "low":
        verdict = "No risk signs found in what you gave me." if not flags else \
            "Few risk signs found in what you gave me."
    elif band["band"] == "medium":
        verdict = "Risk signs found in what you gave me. Get answers from the seller before you pay."
    else:
        verdict = "Strong risk signs in what you gave me. Do not pay unless the seller clears them with proof."

    # questions for the seller
    questions = []
    for hit in flags:
        if hit["ask"] and hit["ask"] not in questions:
            questions.append(hit["ask"])
    baseline = refs.get("baseline_questions") or {}
    wanted = list(baseline.get(item_type) or [])
    if item_type == "slab":
        wanted += (baseline.get("single") or [])[:1]
    for question in wanted:
        if question not in questions:
            questions.append(question)
    if cert_found:
        asked = [re.sub(r"^What is the cert number\?\s*", "", q) for q in questions]
        questions = []
        for question in asked:
            if question and question not in questions:
                questions.append(question)
    questions = questions[:8]

    # what to do next
    next_steps = []
    if band["band"] == "high":
        next_steps.append("Do not pay yet. Send the questions for the seller and wait for answers with photos.")
    next_steps.append(PAY_PROTECTED)
    multi = [r for r in code_reports if r["version_count"] > 1]
    if multi and item_type != "sealed":
        next_steps.append("Pick the exact version of %s first: %d versions share the code. Then "
                          "get the market price of that version. Both come from bounty." % (
                              multi[0]["code"], multi[0]["version_count"]))
    if graded:
        next_steps.append("Check the slab: `%s slab --grader %s --cert %s`, then compare the record with the photos."
                          % (TOOL, grader_name or "<grader>", cert_found or "<number>"))
    arrive = "%s card-checks" % TOOL
    if len(code_reports) == 1 and code_reports[0]["versions"]:
        arrive += " --code %s" % code_reports[0]["code"]
    if item_type == "sealed":
        arrive += " --sealed"
    elif item_type == "slab":
        arrive += " --slab"
    next_steps.append("When the item arrives, check it inside the return window: `%s`." % arrive)

    inputs_total = 7
    inputs_missing = len([n for n in not_checked if not n.startswith("Box condition")])
    used_sources = []
    for hit in flags:
        for sid in hit["sources"]:
            if sid in sources and sid not in used_sources:
                used_sources.append(sid)

    return {
        "command": "listing",
        "tool": "%s %s" % (TOOL, VERSION),
        "title": title,
        "item_type": item_type,
        "lang": lang,
        "lang_from": lang_from,
        "price": price_info,
        "market_price": market_info,
        "score": score,
        "raw_sum": raw_sum,
        "score_cap": cap,
        "band": band["band"],
        "band_label": band["label"],
        "verdict": verdict,
        "flags": flags,
        "checked_no_sign": clear,
        "stop_signs": stop_signs,
        "stop_note": STOP_NOTE if stop_signs else None,
        "notes": notes,
        "not_checked": not_checked,
        "inputs": {"given": max(inputs_total - inputs_missing, 0), "of": inputs_total,
                   "what": "fact checks that had their input: price against market, seller feedback, "
                           "seller age, photos, returns, payment, ships from"},
        "raw_with_grade": raw_with_grade,
        "cert": cert_found,
        "codes_with_reports": watch,
        "codes": [{
            "code": r["code"], "status": r["status"], "names": r.get("names") or [],
            "version_count": r["version_count"], "versions": r["versions"]} for r in code_reports],
        "questions": questions,
        "next_steps": next_steps,
        "sources": dict((sid, sources[sid]) for sid in used_sources),
        "flags_checked": refs.get("checked"),
        "index_generated": index.generated if index is not None else None,
        "disclaimer": NOT_A_VERDICT,
    }


def _name_and_version_checks(refs, report, text, add_hit, notes, input_flags, lang):
    """Title against the index for one code: character named, rarity and version claimed."""
    versions = report["versions"]
    code = report["code"]
    tokens = set(t for t in re.split(r"[^a-z0-9]+", text) if t)
    name_check = refs.get("name_check") or {}
    aliases = name_check.get("aliases") or {}
    tokens_canon = set(aliases.get(t, t) for t in tokens)

    if versions[0].get("category") in ("Character", "Leader"):
        own = set()
        own_ja = []
        for ver in versions:
            for token in re.split(r"[^a-z0-9]+", norm_text(ver.get("name") or "")):
                if len(token) >= 3:
                    own.add(token)
            for part in re.split(r"[・\.\s]+", norm_text(ver.get("name_ja") or "")):
                if len(part) >= 2:
                    own_ja.append(part)
        named = bool(own & tokens_canon) or any(part in text for part in own_ja)
        if not named:
            others = sorted((set(name_check.get("names") or []) & tokens_canon) - own)
            if others:
                add_hit(input_flags["code_name_mismatch"], input_flags["code_name_mismatch"]["weight"], [
                    "The text names %s. The index says %s is %s" % (
                        ", ".join(others), code, " / ".join(report.get("names") or []))])
            else:
                notes.append("The text does not name the character. The index says %s is %s: check that the "
                             "photos show that card." % (code, " / ".join(report.get("names") or [])))

    problems = []
    bases = set((v["base_rarity"] or "").lower() for v in versions)
    for label, regex in RARITY_CLAIMS:
        if regex.search(text) and label.lower() not in bases:
            problems.append("the text says %s, and the index has no %s version of %s" % (label, label, code))
    if PARALLEL_CLAIM_RE.search(text) and not any(v["kind"] == "parallel" for v in versions):
        problems.append("the text says parallel or alternate art, and the index has no parallel version of %s" % code)
    if problems:
        have = sorted(set(v["rarity"] or "not recorded" for v in versions))
        joined = "; ".join(problems)
        add_hit(input_flags["version_claim_mismatch"], input_flags["version_claim_mismatch"]["weight"], [
            "%s. The index has: %s" % (joined[:1].upper() + joined[1:], ", ".join(have[:8]))])


def _published(src):
    when = src.get("published") or "not recorded"
    return "date not recorded" if when == "not recorded" else when


def render_listing(result, refs, brief=False):
    out = ["Listing risk check"]
    out.append(wrap('Title: "%s"' % result["title"]))
    if result["price"]:
        out.append("Price: %s (asking price, user-supplied)" % fmt_money(
            Decimal(result["price"]["amount"]), result["price"]["currency"]))
    if result["market_price"]:
        out.append(wrap("Market price: %s (%s)" % (fmt_money(
            Decimal(result["market_price"]["amount"]), result["market_price"]["currency"]),
            result["market_price"]["kind"])))
    out.append("Read as: %s%s" % (
        {"single": "single card", "slab": "graded card (slab)", "sealed": "sealed product"}[result["item_type"]],
        ", language %s" % result["lang"] if result["lang"] else ", language not stated"))
    out.append("")
    out.append("Risk score: %d / 100  ->  %s" % (result["score"], result["band_label"]))
    out.append(wrap(result["verdict"]))
    by_id = dict((hit["id"], hit) for hit in result["flags"])
    for fid in result.get("stop_signs") or []:
        label = (by_id.get(fid) or {}).get("label") or fid
        out.append(wrap("Stop sign: %s (%s). %s" % (label, fid, result.get("stop_note") or STOP_NOTE)))
    numbered = {}
    for sid in result["sources"]:
        numbered[sid] = len(numbered) + 1
    if result["flags"]:
        out.append("")
        out.append("Risk signs found (each counts once):")
        for hit in result["flags"]:
            refs_txt = "" if brief else "".join(" [%d]" % numbered[s] for s in hit["sources"] if s in numbered)
            out.append("  +%-3d %s  (%s)%s" % (hit["weight"], hit["label"], hit["id"], refs_txt))
            for item in hit["evidence"]:
                out.append(wrap("Found: " + item, "       "))
            if brief:
                continue
            out.append(wrap("Why: " + (hit["reason"] or ""), "       "))
            if hit.get("basis"):
                out.append(wrap("Basis: " + hit["basis"], "       "))
        if result["raw_sum"] > result["score_cap"]:
            out.append("  Sum of weights %d, capped at %d." % (result["raw_sum"], result["score_cap"]))
        else:
            out.append("  Sum of weights: %d." % result["raw_sum"])
    if result.get("checked_no_sign"):
        out.append("")
        out.append(wrap("Checked, no sign: " + ", ".join(result["checked_no_sign"]) + "."))
    for report in result["codes"]:
        if not report["versions"]:
            continue
        out.append("")
        out.append("%s in the index: %s, %d version%s. Which one is for sale?" % (
            report["code"], " / ".join(report["names"]), report["version_count"],
            "" if report["version_count"] == 1 else "s"))
        for number, ver in enumerate(report["versions"][:12], 1):
            out.append("  " + version_line(number, ver))
        if report["version_count"] > 12:
            out.append("  ... and %d more (`%s exists %s`)." % (report["version_count"] - 12, TOOL, report["code"]))
    if result["notes"]:
        out.append("")
        out.append("Notes (not scored):")
        for note in result["notes"]:
            out.append(bullet(note))
    if result["not_checked"]:
        out.append("")
        out.append("Not checked, because the input is missing (%d of %d fact checks ran):" % (
            result["inputs"]["given"], result["inputs"]["of"]))
        for note in result["not_checked"]:
            out.append(bullet(note))
    if result["questions"]:
        out.append("")
        out.append("Questions for the seller:")
        for number, question in enumerate(result["questions"], 1):
            out.append(bullet(question, "  ", "%d. " % number))
    out.append("")
    out.append("Next:")
    for step in result["next_steps"]:
        out.append(bullet(step))
    if numbered and brief:
        out.append("")
        out.append("Reasons and sources: run again without --brief, or read references/red-flags.json.")
    elif numbered:
        out.append("")
        out.append("Sources (red flags checked %s):" % result["flags_checked"])
        for sid, number in numbered.items():
            src = result["sources"][sid]
            out.append(bullet("%s (%s). %s  Read: %s." % (
                src.get("title"), _published(src), src.get("url"), src.get("read")), "  ", "[%d] " % number))
    out.append("")
    out.append(wrap(result["disclaimer"]))
    return "\n".join(out)


# --------------------------------------------------------------------------- slab

def find_grader(graders, raw):
    key = norm_text(str(raw or ""))
    for gid, info in (graders.get("graders") or {}).items():
        if key == gid or key in (info.get("aliases") or []):
            return gid, info
    return None, None


def build_slab(graders, grader, cert, index=None, code=None, grade=None, locale="en"):
    """Pure function: the address to open and what must match. Nothing is fetched."""
    if not str(grader or "").strip():
        raise ToolError("Give the grading company: --grader psa (also bgs, cgc, sgc, tag, ace).")
    cert_clean = re.sub(r"(?i)^\s*(?:cert(?:ificate)?|serial|no\.?|#)+[\s:#.]*", "", str(cert or ""))
    cert_clean = re.sub(r"[\s\-#]", "", unicodedata.normalize("NFKC", cert_clean))
    if not cert_clean:
        raise ToolError("Give the cert number printed on the label: --cert 12345678.")
    gid, info = find_grader(graders, grader)
    sources = graders.get("sources") or {}
    result = {
        "command": "slab",
        "grader_input": grader,
        "grader": gid,
        "cert": cert_clean,
        "url": None,
        "lookup_page": None,
        "known_grader": bool(info),
        "format_warning": None,
        "must_match": graders.get("must_match") or [],
        "outcomes": graders.get("outcomes") or [],
        "notes": [],
        "card": None,
        "fetched": False,
        "checked": graders.get("checked"),
        "sources": sources,
    }
    if not info:
        if not re.match(r"^[A-Za-z0-9]{4,16}$", cert_clean):
            raise ToolError("The cert number %r does not look like a cert number (letters and digits only)." % cert)
        result["grader_name"] = str(grader)
        result["notes"].append(graders.get("unknown_grader") or "")
        known = ", ".join(sorted((graders.get("graders") or {}).keys()))
        result["notes"].append("Graders with a recorded lookup page: %s." % known)
    else:
        result["grader_name"] = info.get("name")
        if not re.match(r"^[A-Za-z0-9]+$", cert_clean):
            raise ToolError("The cert number %r does not look like a %s cert number. Read it again on the label."
                            % (cert, info.get("name")))
        if (info.get("cert_pattern") or "").startswith("^[0-9]") and not cert_clean.isdigit():
            raise ToolError("A %s cert number has digits only, got %r. Read it again on the label."
                            % (info.get("name"), cert))
        if not re.match(info.get("cert_pattern") or r"^[A-Za-z0-9]+$", cert_clean):
            result["format_warning"] = (
                "%s does not look like a usual %s cert number (%s). Read it again on the label before "
                "you draw a conclusion." % (cert_clean, info.get("name"), info.get("cert_usual")))
        result["lookup_page"] = info.get("lookup_page")
        if info.get("url_template"):
            result["url"] = info["url_template"].format(cert=cert_clean)
        result["deep_link_status"] = info.get("deep_link_status")
        result["record_shows"] = info.get("record_shows")
        for extra in info.get("extra") or []:
            result["notes"].append(extra)
    result["notes"].append(graders.get("note") or "")
    result["notes"] = [n for n in result["notes"] if n]
    if grade:
        result["grade"] = str(grade)
    if code:
        canon = norm_code(code)
        card = {"code": canon, "found": False, "versions": []}
        if index is not None:
            report = check_exists(index, canon, locale=locale)
            card["found"] = bool(report["versions"])
            card["names"] = report.get("names") or []
            card["versions"] = report["versions"]
            card["summary"] = report["summary"]
        else:
            card["summary"] = "Card index not found: the card was not looked up."
        result["card"] = card
    return result


def render_slab(result):
    out = ["Slab check: %s, cert %s" % (result["grader_name"], result["cert"])]
    out.append("The tool does not open grader pages. Open the address below in your own browser.")
    out.append("")
    if result["url"]:
        out.append("Open:  " + result["url"])
        if result.get("lookup_page"):
            out.append("or type the number at:  " + result["lookup_page"])
    elif result.get("lookup_page"):
        out.append("Open:  " + result["lookup_page"])
        out.append("and type the number:  " + result["cert"])
    else:
        out.append("No lookup page is recorded for this grader.")
    if result.get("deep_link_status"):
        out.append(wrap(result["deep_link_status"], "  "))
    out.append(wrap("Type the grader's address yourself. Do not use a link or a QR code that the seller sent."))
    if result.get("format_warning"):
        out.append("")
        out.append(wrap("Check the number: " + result["format_warning"]))
    if result.get("record_shows"):
        out.append("")
        out.append(wrap("What the record shows: " + result["record_shows"]))
    out.append("")
    out.append("What must match between the record and the slab in the photos:")
    for number, item in enumerate(result["must_match"], 1):
        line = "%d. %s. %s" % (number, item["what"], item["how"])
        if item["what"] == "Grade" and result.get("grade"):
            line += " The listing says %s." % result["grade"]
        out.append(bullet(line[line.index(" ") + 1:], "  ", "%d. " % number))
    card = result.get("card")
    if card:
        out.append("")
        if card.get("versions"):
            out.append("The record must name this card: %s %s. The index lists %d version%s; the label must fit "
                       "one of them:" % (card["code"], " / ".join(card.get("names") or []), len(card["versions"]),
                                         "" if len(card["versions"]) == 1 else "s"))
            for number, ver in enumerate(card["versions"][:12], 1):
                out.append("  " + version_line(number, ver))
            if len(card["versions"]) > 12:
                out.append("  ... and %d more." % (len(card["versions"]) - 12))
        else:
            out.append(wrap(card.get("summary") or ""))
    out.append("")
    out.append("How to read the result:")
    for item in result["outcomes"]:
        out.append(bullet("%s: %s" % (item["result"], item["meaning"])))
    if result["notes"]:
        out.append("")
        out.append("Notes:")
        for note in result["notes"]:
            out.append(bullet(note))
    out.append("")
    out.append(wrap("After the lookup, score the listing with what you saw: `%s listing ... --cert %s` and, if "
                    "the record is missing or differs, `--observed cert-no-record` or `--observed cert-mismatch`."
                    % (TOOL, result["cert"])))
    out.append("Sources (checked %s):" % result["checked"])
    for src in result["sources"].values():
        out.append(bullet("%s (%s). %s  Read: %s." % (
            src.get("title"), _published(src), src.get("url"), src.get("read"))))
    return "\n".join(out)


# --------------------------------------------------------------------------- card checks

def build_card_checks(sections, refs, index=None, code=None, slab=False, sealed=False, everything=False,
                      locale="en"):
    keys = ["start", "card", "foil"]
    if slab:
        keys = ["start", "slab", "card", "foil"]
    if sealed:
        keys = ["start", "sealed"]
    if slab and sealed:
        keys = ["start", "slab", "card", "foil", "sealed"]
    if everything:
        keys = ["start", "card", "foil", "slab", "sealed"]
    keys.append("never")
    by_key = dict((s["key"], s) for s in sections)
    chosen = [by_key[k] for k in keys if k in by_key]
    result = {
        "command": "card-checks",
        "sections": chosen,
        "card": None,
        "card_notes": [],
        "checked": refs.get("checked"),
        "sources_section": by_key.get("sources"),
        "disclaimer": "These checks find risk signs. A card that passes them is not shown to be real: only "
                      "the grading company or the publisher can say that.",
    }
    if code:
        canon = norm_code(code)
        card = {"code": canon, "versions": [], "names": [], "summary": ""}
        if index is not None:
            report = check_exists(index, canon, locale=locale)
            card["versions"] = report["versions"]
            card["names"] = report.get("names") or []
            card["summary"] = report["summary"]
        else:
            card["summary"] = "Card index not found: the card was not looked up."
        result["card"] = card
        sources = refs.get("sources") or {}
        for note in refs.get("card_notes") or []:
            if str(note.get("code") or "").upper() == canon.upper():
                entry = dict(note)
                entry["source_detail"] = sources.get(note.get("source"))
                result["card_notes"].append(entry)
    return result


def render_card_checks(result, show_sources=False):
    out = ["In-hand checks (checklist checked %s)" % result["checked"]]
    out.append(wrap(result["disclaimer"]))
    card = result.get("card")
    if card:
        out.append("")
        if card["versions"]:
            out.append("Card: %s %s, %d version%s in the index. Check against the version you hold:" % (
                card["code"], " / ".join(card["names"]), len(card["versions"]),
                "" if len(card["versions"]) == 1 else "s"))
            for number, ver in enumerate(card["versions"][:12], 1):
                out.append("  " + version_line(number, ver))
                out.append("      " + ver["url"])
            if len(card["versions"]) > 12:
                out.append("  ... and %d more." % (len(card["versions"]) - 12))
        else:
            out.append(wrap("Card: " + card["summary"]))
        out.append("")
        if result["card_notes"]:
            out.append("Notes reported for %s (reports, not certainties):" % card["code"])
            for note in result["card_notes"]:
                out.append(wrap("* Reported by %s (%s), about: %s. Kind: %s." % (
                    note["reported_by"], note["date"], note["version"], note["kind"]), "  "))
                for point in note.get("points") or []:
                    out.append(bullet(point, "    "))
                if note.get("limits"):
                    out.append(wrap("Limits: " + note["limits"], "    "))
                detail = note.get("source_detail") or {}
                if detail.get("url"):
                    out.append(wrap("Source: %s  Read: %s." % (detail["url"], detail.get("read")), "    "))
        else:
            out.append("No card-specific note with a source is recorded for %s. Use the general checks." % card["code"])
    for section in result["sections"]:
        out.append("")
        out.append(section["title"])
        numbered = section["key"] not in ("start", "never")
        for number, item in enumerate(section["items"], 1):
            out.append(bullet(item, "  ", "%d. " % number if numbered else "- "))
    if show_sources and result.get("sources_section"):
        out.append("")
        out.append("Sources")
        for item in result["sources_section"]["items"]:
            out.append(bullet(item))
    else:
        out.append("")
        out.append("Sources: add --sources, or read references/checks.md.")
    return "\n".join(out)


# --------------------------------------------------------------------------- flags table

def build_flags_table(refs):
    rows = []
    for flag in refs.get("text_flags") or []:
        rows.append({"id": flag["id"], "group": flag.get("group"), "weight": str(flag["weight"]),
                     "label": flag.get("label"), "trigger": "words in the text", "sources": flag.get("sources") or []})
    for flag in refs.get("input_flags") or []:
        if flag.get("tiers"):
            weight = "/".join(str(t["weight"]) for t in flag["tiers"])
        else:
            weight = str(flag["weight"])
        rows.append({"id": flag["id"], "group": flag.get("group"), "weight": weight, "label": flag.get("label"),
                     "trigger": "facts you give or the card index", "sources": flag.get("sources") or []})
    for flag in refs.get("observed_flags") or []:
        rows.append({"id": flag["id"], "group": flag.get("group"), "weight": str(flag["weight"]),
                     "label": flag.get("label"), "trigger": "--observed " + flag["key"],
                     "sources": flag.get("sources") or []})
    return {"command": "flags", "checked": refs.get("checked"), "bands": refs.get("bands"),
            "note": refs.get("note"), "attribution": refs.get("attribution"), "flags": rows,
            "cases": refs.get("cases") or [], "sources": refs.get("sources")}


def render_flags(table):
    out = ["Red flags (checked %s)" % table["checked"], wrap(table["note"] or ""), ""]
    out.append("Bands: " + ", ".join("%d-%d %s" % (b["min"], b["max"], b["band"]) for b in table["bands"]))
    out.append("")
    out.append("%-10s %-8s %-26s %s" % ("weight", "group", "id", "sign"))
    for row in table["flags"]:
        out.append("%-10s %-8s %-26s %s  (%s)" % (
            "+" + row["weight"], row["group"], row["id"], row["label"], row["trigger"]))
    if table.get("cases"):
        out.append("")
        out.append("Documented cases:")
        for case in table["cases"]:
            src = (table.get("sources") or {}).get(case.get("source")) or {}
            out.append(bullet("%s. Reported by %s (%s). %s" % (
                case["what"], case["reported_by"], case["date"], src.get("url") or "")))
            for fact in case.get("facts") or []:
                out.append(bullet(fact, "    "))
            if case.get("limits"):
                out.append(wrap("Limits: " + case["limits"], "    "))
    out.append("")
    out.append(wrap(table["attribution"] or ""))
    out.append("Sources and wording: references/red-flags.json.")
    return "\n".join(out)


# --------------------------------------------------------------------------- command line

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine output")
    common.add_argument("--data-dir", help="folder that holds cards-index.json (default: see the manual)")
    common.add_argument("--refs-dir", help=argparse.SUPPRESS)
    common.add_argument("--locale", default="en", choices=LOCALES, help="language of the card page links")

    parser = argparse.ArgumentParser(
        prog=TOOL,
        description="Risk signs before you pay for a ONE PIECE CARD GAME card, slab or box. Unofficial. "
                    "No network. The tool never says that an item is real.")
    parser.add_argument("--version", action="version", version="%s %s" % (TOOL, VERSION))
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("exists", parents=[common], help="can this card code exist? lists every version")
    p.add_argument("code", help="card code, for example OP05-119 or C-A2")
    p.add_argument("--rarity", help="rarity or version claimed: C, UC, R, SR, SEC, L, SP, TR, P, parallel, manga, reprint")
    p.add_argument("--set", dest="set_name", help="set claimed: OP05, op-09, a set name or a vintage line")
    p.add_argument("--lang", help="language of the card: JP, EN, ...")

    p = sub.add_parser("listing", parents=[common], help="risk score 0-100 for a listing")
    p.add_argument("--title", help="listing title, as written")
    p.add_argument("--description", help="listing description, as written")
    p.add_argument("--input", help="JSON file with the same fields (title, description, price, ...); - for stdin")
    p.add_argument("--price", help="asking price")
    p.add_argument("--currency", help="currency of the price: USD, EUR, JPY, ...")
    p.add_argument("--market-price", help="market price of the exact version, from bounty or your own reading")
    p.add_argument("--market-currency", help="currency of the market price (default: same as --currency)")
    p.add_argument("--market-source", help="what that number is, for example 'TCGplayer market price = recent sales average'")
    p.add_argument("--market-date", help="date of the market data")
    p.add_argument("--seller-feedback", help="number of ratings the seller has")
    p.add_argument("--seller-age-days", help="age of the seller account in days")
    p.add_argument("--seller-positive-pct", help="positive feedback rate, for example 99.2")
    p.add_argument("--photos", help="stock, own or none")
    p.add_argument("--returns", help="yes or no")
    p.add_argument("--ships-from", help="two-letter country code, for example JP, US, CN")
    p.add_argument("--payment", help="protected, friends-and-family, bank-transfer, wire, crypto, gift-card, cash-in-person")
    p.add_argument("--sealed", action="store_true", help="the listing is sealed product")
    p.add_argument("--lang", help="language of the item: JP, EN, ...")
    p.add_argument("--cert", help="cert number of a graded card, if the listing gives one")
    p.add_argument("--observed", action="append", default=[],
                   help="what you saw in the photos or the cert lookup: " + OBSERVED_HELP)
    p.add_argument("--brief", action="store_true", help="flags and weights only, no reasons or sources")

    p = sub.add_parser("slab", parents=[common], help="verification address and checklist for a graded card")
    p.add_argument("--grader", required=True, help="psa, bgs, cgc, sgc, tag, ace")
    p.add_argument("--cert", required=True, help="cert number printed on the label")
    p.add_argument("--code", help="card code the slab should hold, for example OP05-119")
    p.add_argument("--grade", help="grade the listing claims")

    p = sub.add_parser("card-checks", parents=[common], help="in-hand checklist, with sourced card notes")
    p.add_argument("--code", help="card code, for card-specific notes")
    p.add_argument("--slab", action="store_true", help="add the checks for a graded slab")
    p.add_argument("--sealed", action="store_true", help="the checks for a sealed box or packs")
    p.add_argument("--all", dest="everything", action="store_true", help="every section")
    p.add_argument("--sources", action="store_true", help="print the list of sources")

    sub.add_parser("flags", parents=[common], help="table of all red flags with weights")
    return parser


def decode_input(data):
    """Bytes of a listing file or of standard input -> text. UTF-8, with or without a byte order
    mark; UTF-16 when it starts with a UTF-16 byte order mark (PowerShell 5.1 writes that)."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def read_stdin_bytes():
    """Standard input as bytes, never through the console code page."""
    stream = sys.stdin
    if stream is None:
        raise ToolError("No standard input. Write the listing to a file and pass --input FILE.")
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        return buffer.read()
    data = stream.read()
    return data.encode("utf-8") if isinstance(data, str) else data


LISTING_FIELDS = ("title", "description", "price", "currency", "market_price", "market_currency",
                  "market_source", "market_date", "seller_feedback", "seller_age_days", "seller_positive_pct",
                  "photos", "returns", "ships_from", "payment", "sealed", "lang", "cert", "observed")


def listing_from_args(args):
    listing = {}
    if args.input:
        try:
            if args.input == "-":
                loaded = json.loads(decode_input(read_stdin_bytes()))
            else:
                with user_path(args.input).open("rb") as handle:
                    loaded = json.loads(decode_input(handle.read()))
        except (OSError, ValueError) as exc:
            if args.input == "-":
                raise ToolError("Cannot read the listing from standard input: %s. Write it to a file "
                                "and pass --input FILE." % exc)
            raise ToolError("Cannot read the listing file %s: %s" % (args.input, exc))
        if not isinstance(loaded, dict):
            raise ToolError("The listing file must hold one JSON object with fields such as title and price.")
        for key, value in loaded.items():
            listing[key.replace("-", "_")] = value
    for field in LISTING_FIELDS:
        value = getattr(args, field, None)
        if field == "observed":
            merged = list(listing.get("observed") or [])
            if isinstance(listing.get("observed"), str):
                merged = [listing["observed"]]
            listing["observed"] = merged + list(value or [])
        elif field == "sealed":
            listing["sealed"] = bool(value) or _as_bool(listing.get("sealed"))
        elif value not in (None, ""):
            listing[field] = value
    return listing


def emit(payload, as_json, text):
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(text)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if not args.command:
        parser.print_help()
        return 2
    try:
        if args.command == "exists":
            index = load_index(args.data_dir)
            result = check_exists(index, args.code, args.rarity, args.set_name, args.lang, args.locale)
            emit(result, args.json, render_exists(result))
        elif args.command == "listing":
            refs = load_refs(args.refs_dir)
            index = load_index(args.data_dir, required=False)
            result = score_listing(refs, listing_from_args(args), index, args.locale)
            emit(result, args.json, render_listing(result, refs, args.brief))
        elif args.command == "slab":
            graders = load_graders(args.refs_dir)
            index = load_index(args.data_dir, required=False) if args.code else None
            result = build_slab(graders, args.grader, args.cert, index, args.code, args.grade, args.locale)
            emit(result, args.json, render_slab(result))
        elif args.command == "card-checks":
            refs = load_refs(args.refs_dir)
            sections = load_checks(args.refs_dir)
            index = load_index(args.data_dir, required=False) if args.code else None
            result = build_card_checks(sections, refs, index, args.code, args.slab, args.sealed,
                                       args.everything, args.locale)
            emit(result, args.json, render_card_checks(result, args.sources))
        elif args.command == "flags":
            table = build_flags_table(load_refs(args.refs_dir))
            emit(table, args.json, render_flags(table))
    except ToolError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print("fakecheck: %s" % exc, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("fakecheck: stopped.", file=sys.stderr)
        return 1
    except Exception as exc:  # never a traceback: one plain line and an exit code
        print("fakecheck: unexpected failure (%s: %s). Nothing was scored." % (type(exc).__name__, exc),
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
