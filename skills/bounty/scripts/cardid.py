#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cardid.py - settle WHICH EXACT CARD before any price (bounty skill).

Part of "The Bounty skill" by Bountypedia (https://bountypedia.com), an
unofficial open-source pack for the ONE PIECE CARD GAME.

Works on the Bountypedia card index (cards-index.json), offline. This tool
never opens a network connection and never prints a price.

Commands
  code   <code>        every version of a card code, grouped by set
  search <text>        name / Japanese name / title search
  parse  "<listing>"   codes and hints from a marketplace title, ranked cards
  set    <line>/<set>  list a set (count by rarity), or the sets of a line
  stats                what the index holds

Python 3.8+, standard library only. One self-contained file on purpose.
"""
from __future__ import print_function

import argparse
import datetime
import difflib
import json
import os
import re
import sys
import textwrap
import unicodedata
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

VERSION = "0.1"
SITE = "https://bountypedia.com"
LANGS = ("en", "fr", "es", "it")
INDEX_NAME = "cards-index.json"
ERAS = ("modern", "vintage")

EXIT_OK = 0
EXIT_NOT_FOUND = 1
EXIT_ERROR = 2


class ToolError(Exception):
    """A problem the user can fix (missing index, unknown line...)."""


# --------------------------------------------------------------------------
# Text normalisation
# --------------------------------------------------------------------------

# Hyphen-like characters people and listing sites type instead of "-".
# U+30FC (the katakana long vowel mark) is NOT here: it is part of names.
_DASHES = re.compile(u"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212\uFE58\uFE63\uFF0D]")
_KANA_OR_HAN = re.compile(u"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")
_KANA = re.compile(u"[\u3040-\u30ff\uff66-\uff9f]")


def nfkc(s):
    """Full-width and half-width forms to their plain form, dashes unified."""
    return _DASHES.sub("-", unicodedata.normalize("NFKC", s or ""))


def norm_code(s):
    """Code key the way a human types it: case, spaces, dashes, dots and
    underscores do not count. "OP05-119", "op05119", "OP-05-119" -> OP05119.
    """
    return re.sub(r"[^A-Z0-9]", "", nfkc(s).upper())


def loose_code(s):
    """Looser key: leading zeros of each number are dropped as well.
    "C-01" and "C1" give the same key. Two numbers that touch keep a dash so
    that "OP01-012" and "OP10-12" stay different. Only used as a fallback and
    always reported as approximate.
    """
    runs = re.findall(r"[A-Z]+|[0-9]+", nfkc(s).upper())
    out = []
    prev_digit = False
    for run in runs:
        is_digit = run.isdigit()
        if is_digit:
            run = run.lstrip("0") or "0"
            if prev_digit:
                out.append("-")
        out.append(run)
        prev_digit = is_digit
    return "".join(out)


def _strip_latin_accents(s):
    out = []
    for ch in s:
        if ord(ch) < 0x250:
            for d in unicodedata.normalize("NFD", ch):
                if not unicodedata.combining(d):
                    out.append(d)
        else:
            # Kana keep their voiced marks: NFD would turn ZO into SO.
            out.append(ch)
    return "".join(out)


def fold(s):
    """Latin fold: case and accents removed, punctuation to spaces.
    "Monkey.D.Luffy" and "monkey d. luffy" give "monkey d luffy".
    """
    s = _strip_latin_accents(nfkc(s)).casefold()
    return " ".join(re.findall(u"[0-9a-z]+|[\u3040-\u30ff\u3400-\u9fff]+", s))


def fold_ja(s):
    """Japanese fold: keep letters and digits only, lower case.
    The middle dots and spaces of Japanese names disappear.
    """
    s = nfkc(s).casefold()
    return "".join(ch for ch in s if unicodedata.category(ch)[0] in ("L", "N"))


def latin_words(s):
    return re.findall(r"[0-9a-z]+", fold(s))


def has_japanese(s):
    return bool(_KANA_OR_HAN.search(s or ""))


def natural_key(s):
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", s or "")]


# --------------------------------------------------------------------------
# Index
# --------------------------------------------------------------------------

def home_folder():
    """The home folder, or None where the environment has none (a service, a
    container or a sandbox without HOME or USERPROFILE). Python raises
    RuntimeError, KeyError or OSError there, depending on the version."""
    try:
        return Path.home()
    except (RuntimeError, KeyError, OSError):
        return None


def _user_path(text):
    """A path typed by the user. "~" is expanded only when there is a home folder."""
    p = Path(text)
    if not str(text).startswith("~"):
        return p
    if home_folder() is None:
        return p
    try:
        return p.expanduser()
    except (RuntimeError, KeyError, OSError):
        return p


def _script_folder():
    try:
        return Path(__file__).resolve().parent
    except OSError:
        return Path(os.path.abspath(__file__)).parent


def _index_places():
    """Where the card index is looked for, in order. A generator, so that the
    home folder is asked for only when the copy next to the script is missing."""
    env = os.environ.get("BOUNTY_DATA_DIR")
    if env:
        p = _user_path(env)
        yield p if p.suffix.lower() == ".json" else p / INDEX_NAME
        return
    # <skills folder>/bounty/scripts/cardid.py -> <skills folder>/bounty/data/
    yield _script_folder().parent / "data" / INDEX_NAME
    home = home_folder()
    if home is not None:        # no home folder: the copy inside the skill is the only place
        yield home / ".cache" / "bounty-skill" / INDEX_NAME


def index_locations():
    """Where the card index is looked for, in order."""
    return list(_index_places())


def _is_file(p):
    try:
        return p.is_file()
    except OSError:             # a folder this user may not open
        return False


def find_index(explicit=None):
    places = []
    for p in ([_user_path(explicit)] if explicit else _index_places()):
        places.append(p)
        if _is_file(p):
            return p
    looked = "; ".join(str(p).replace("\\", "/") for p in places)
    raise ToolError(
        "Card index not found (looked in: %s). It is the file %s that ships in the "
        "data/ folder of this skill: copy it to one of these places "
        "or set BOUNTY_DATA_DIR to the folder that holds it." % (looked, INDEX_NAME))


class Index(object):
    """The Bountypedia card index plus the lookup tables built from it."""

    def __init__(self, data, path=None):
        self.path = path
        self.meta = OrderedDict((k, data.get(k)) for k in
                                ("name", "source", "generated", "note", "counts"))
        self.lines = data.get("lines") or {}
        self.sets = data.get("sets") or {}
        self.cards = data.get("cards") or []
        if not isinstance(self.cards, list) or not self.cards:
            raise ToolError("The card index holds no cards: %s" % path)
        self.line_order = dict((k, i) for i, k in enumerate(self.lines))
        self.set_order = dict((k, i) for i, k in enumerate(self.sets))
        self.by_path = {}
        self.by_norm = defaultdict(list)
        self.by_loose = defaultdict(list)
        self.by_slug = defaultdict(list)
        self.by_set = defaultdict(list)
        for c in self.cards:
            p = c["s"] + "/" + c["g"]
            self.by_path[p] = c
            self.by_norm[norm_code(c["c"])].append(c)
            self.by_loose[loose_code(c["c"])].append(c)
            self.by_slug[c["g"].lower()].append(c)
            self.by_set[c["s"]].append(c)
        # version links: family root of every print that is not a base card
        self._vo = {}
        self.versions = defaultdict(list)   # family root -> prints that are versions
        for c in self.cards:
            p = self.path_of(c)
            base = c.get("of")
            if base and base not in self.by_path:
                base = None
            if not base and self.suffix(c):
                # modern print with a -pN / -rN slug but no link: same code,
                # plain slug, same line
                for o in self.by_slug.get(c["c"].lower(), ()):
                    if o["c"] == c["c"] and self.line_of(o) == self.line_of(c):
                        base = self.path_of(o)
                        break
                if not base:
                    # the plain base print is not in the index: the versions
                    # still belong together (root that is not a card path)
                    base = "%s/~/%s" % (self.line_of(c), c["c"].lower())
            if base and base != p:
                self._vo[p] = base
                self.versions[base].append(c)
        self._search_fields = None
        self._name_table = None

    # ---- small accessors -------------------------------------------------
    @staticmethod
    def path_of(c):
        return c["s"] + "/" + c["g"]

    @staticmethod
    def line_of(c):
        return c["s"].split("/", 1)[0]

    def era(self, c):
        return (self.lines.get(self.line_of(c)) or {}).get("era") or "vintage"

    def suffix(self, c):
        """"p1", "r2"... for a modern print whose slug is <code>-pN / -rN."""
        if self.era(c) != "modern":
            return None
        base = c["c"].lower()
        g = c["g"].lower()
        if g.startswith(base + "-"):
            m = re.match(r"^([pr])(\d+)$", g[len(base) + 1:])
            if m:
                return m.group(1) + m.group(2)
        return None

    def version_of(self, c):
        """Path of the base card this print is a version of. None for a base
        card, and for a version whose base print is not in the index."""
        root = self._vo.get(self.path_of(c))
        return root if root in self.by_path else None

    def is_base(self, c):
        return self.path_of(c) not in self._vo

    def family(self, c):
        """Path of the base card of the family this print belongs to."""
        return self._vo.get(self.path_of(c)) or self.path_of(c)

    def family_members(self, root):
        out = []
        if root in self.by_path:
            out.append(self.by_path[root])
        out.extend(self.versions.get(root, ()))
        return out

    def date(self, c):
        """(year, month, where the date comes from)."""
        if c.get("y"):
            return c.get("y"), c.get("m"), "card"
        s = self.sets.get(c["s"]) or {}
        if s.get("y"):
            return s.get("y"), s.get("m"), "set"
        return None, None, None

    def sort_date(self, c):
        y, m, _ = self.date(c)
        return (y or 9999, m or 99)

    def url(self, c, lang="en"):
        return "%s/%s/one-piece/%s/%s/%s/" % (SITE, lang, self.era(c), c["s"], c["g"])

    def set_url(self, set_key, lang="en"):
        line = set_key.split("/", 1)[0]
        era = (self.lines.get(line) or {}).get("era") or "vintage"
        return "%s/%s/one-piece/%s/%s/" % (SITE, lang, era, set_key)

    def line_url(self, line, lang="en"):
        era = (self.lines.get(line) or {}).get("era") or "vintage"
        return "%s/%s/one-piece/%s/%s/" % (SITE, lang, era, line)

    def variant_id(self, c):
        """Id of this print on the official Japanese card list: the code, or
        code_pN / code_rN. Derived from the slug. English prints number
        their parallels differently, so it is a Japanese-release id only."""
        if self.era(c) != "modern":
            return None
        suf = self.suffix(c)
        if suf:
            return "%s_%s" % (c["c"], suf)
        if c["g"].lower() == c["c"].lower():
            return c["c"]
        return None

    def describe(self, c, lang="en"):
        """One card as a plain dict (the --json shape of a card)."""
        line = self.line_of(c)
        linfo = self.lines.get(line) or {}
        sinfo = self.sets.get(c["s"]) or {}
        y, m, src = self.date(c)
        d = OrderedDict()
        d["code"] = c["c"]
        d["name"] = c.get("n")
        d["name_ja"] = c.get("ja")
        d["title"] = c.get("t")
        d["rarity"] = c.get("r")
        d["category"] = c.get("k")
        d["colors"] = c.get("col")
        d["era"] = self.era(c)
        d["line"] = line
        d["line_name"] = linfo.get("name")
        d["publisher"] = linfo.get("publisher")
        d["set"] = c["s"]
        d["set_name"] = sinfo.get("name")
        d["set_kind"] = sinfo.get("kind")
        d["slug"] = c["g"]
        d["path"] = self.path_of(c)
        d["year"] = y
        d["month"] = m
        d["date_from"] = src
        d["distribution"] = c.get("d")
        d["base"] = self.is_base(c)
        vo = self.version_of(c)
        if vo:
            b = self.by_path[vo]
            d["version_of"] = OrderedDict([
                ("path", vo), ("code", b["c"]), ("name", b.get("n")),
                ("set_name", (self.sets.get(b["s"]) or {}).get("name")),
                ("rarity", b.get("r")), ("url", self.url(b, lang))])
        else:
            d["version_of"] = None
        d["other_versions"] = len(self.family_members(self.family(c))) - 1
        d["variant_id"] = self.variant_id(c)
        d["url"] = self.url(c, lang)
        return d

    # ---- resolving lines and sets ----------------------------------------
    def resolve_line(self, text):
        """Line slug from what a human typed ("hyper battle", "OPTCG")."""
        if not text:
            return None
        key = norm_code(text)
        for slug, info in self.lines.items():
            if norm_code(slug) == key or norm_code(info.get("name") or "") == key:
                return slug
        hits = [slug for slug, info in self.lines.items()
                if key and (key in norm_code(slug) or key in norm_code(info.get("name") or ""))]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise ToolError("Line \"%s\" fits several lines: %s. Use one of these slugs."
                            % (text, ", ".join(hits)))
        raise ToolError("Unknown line \"%s\". Run \"stats --lines\" to see the %d lines."
                        % (text, len(self.lines)))

    def resolve_sets(self, text):
        """Set keys ("line/set") that fit what was typed. Several can fit."""
        t = nfkc(text).strip().strip("/")
        m = re.search(r"/one-piece/(?:modern|vintage)/(.+)$", t)
        if m:
            t = m.group(1).strip("/")
        parts = [p for p in t.split("/") if p]
        if len(parts) >= 2:
            lk, sk = norm_code(parts[0]), norm_code(parts[1])
            hits = [k for k in self.sets
                    if norm_code(k.split("/")[0]) == lk and norm_code(k.split("/")[1]) == sk]
            if hits:
                return hits
            try:
                line = self.resolve_line(parts[0])
            except ToolError:
                line = None
            if line:
                return [k for k, v in self.sets.items()
                        if k.startswith(line + "/")
                        and sk in (norm_code(k.split("/")[1]), norm_code(v.get("name") or ""))]
            return []
        key = norm_code(t)
        hits = [k for k in self.sets if norm_code(k.split("/")[1]) == key]
        if not hits:
            hits = [k for k, v in self.sets.items() if norm_code(v.get("name") or "") == key]
        if not hits and key:
            hits = [k for k, v in self.sets.items()
                    if norm_code(v.get("name") or "").startswith(key)]
        return hits

    def modern_set(self, text):
        """Key of the modern set written like "OP05" or "ST-01", else None."""
        key = norm_code(text)
        if not re.match(r"^(?:OP|ST|EB|PRB)[0-9]{2}$", key):
            return None
        for k in self.sets:
            line, slug = k.split("/", 1)
            if norm_code(slug) == key and (self.lines.get(line) or {}).get("era") == "modern":
                return k
        return None

    def resolve_path(self, text):
        """A card from a Bountypedia URL or a line/set/slug path, else None."""
        t = nfkc(text).strip()
        m = re.search(r"/one-piece/(?:modern|vintage)/([^?#\s]+)", t)
        if m:
            t = m.group(1)
        t = t.strip("/").lower()
        if t.count("/") == 2 and t in self.by_path:
            return self.by_path[t]
        return None

    # ---- search helpers --------------------------------------------------
    def search_fields(self):
        if self._search_fields is None:
            rows = []
            for c in self.cards:
                sinfo = self.sets.get(c["s"]) or {}
                linfo = self.lines.get(self.line_of(c)) or {}
                name_fold = fold(c.get("n") or "")
                rows.append({
                    "name": name_fold,
                    "name_words": name_fold.split(),
                    "ja": fold_ja(c.get("ja") or ""),
                    "title_words": fold(c.get("t") or "").split(),
                    "set_words": set(fold("%s %s %s" % (sinfo.get("name") or "",
                                                         linfo.get("name") or "",
                                                         c["s"].replace("/", " "))).split()),
                    "code": norm_code(c["c"]),
                })
            self._search_fields = rows
        return self._search_fields


def load_index(explicit=None):
    path = find_index(explicit)
    try:
        with open(str(path), "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ToolError("Cannot read the card index %s: %s" % (path, exc))
    if not isinstance(data, dict) or "cards" not in data:
        raise ToolError("Not a Bountypedia card index (no \"cards\" list): %s" % path)
    try:
        return Index(data, path)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ToolError("The card index is damaged (a card, set or line record without its "
                        "code, set or slug: %s): %s. Copy the file again from the data/ folder "
                        "of this skill." % (exc, path))


# --------------------------------------------------------------------------
# Code lookup
# --------------------------------------------------------------------------

_S = r"[\s\-_.]"
_MOD_RE = re.compile(
    r"^(OP|ST|EB|PRB)%s*([0-9O]{1,2})%s+([0-9O]{1,3})(?:%s*([PR])%s?([0-9]{1,2}))?$"
    % (_S, _S, _S, _S))
_MOD_TIGHT_RE = re.compile(
    r"^(OP|ST|EB|PRB)([0-9O]{2})([0-9O]{3})(?:%s*([PR])%s?([0-9]{1,2}))?$" % (_S, _S))
_PROMO_RE = re.compile(
    r"^P%s*([0-9O]{1,3})(?:%s*([PR])%s?([0-9]{1,2}))?$" % (_S, _S, _S))


def parse_modern(text):
    """Read a string as a modern code: OP05-119, op5-119, OPO5-119 (letter O
    typed for zero), P-1, OP05-119_p1. Returns None when it is not one.
    {"code": "OP05-119", "suffix": "p1" or None, "fixed": True when the
    reading changed digits (padding or O for 0)}.
    """
    t = nfkc(text).strip().upper()
    fixed = False
    if t.startswith("0P"):
        t = "OP" + t[2:]
        fixed = True
    m = _MOD_TIGHT_RE.match(t) or _MOD_RE.match(t)
    if m and not re.search(r"[0-9]", m.group(2) + m.group(3)):
        return None     # "OPOO-OOO": letters only, not a code
    if m:
        a, b = m.group(2), m.group(3)
        if "O" in a or "O" in b:
            fixed = True
        a, b = a.replace("O", "0"), b.replace("O", "0")
        if len(a) != 2 or len(b) != 3:
            fixed = True
        code = "%s%02d-%03d" % (m.group(1), int(a), int(b))
        suf = (m.group(4) + m.group(5)).lower() if m.group(4) else None
        if suf:
            suf = suf[0] + str(int(suf[1:]))
        return {"code": code, "suffix": suf, "fixed": fixed}
    m = _PROMO_RE.match(t)
    if m and not re.search(r"[0-9]", m.group(1)):
        return None     # "PO", "POO": a word, not the promo code P-000
    if m:
        a = m.group(1)
        if "O" in a or len(a) != 3:
            fixed = True
        code = "P-%03d" % int(a.replace("O", "0"))
        suf = (m.group(2) + m.group(3)).lower() if m.group(2) else None
        if suf:
            suf = suf[0] + str(int(suf[1:]))
        return {"code": code, "suffix": suf, "fixed": fixed}
    return None


def _card_filter(ix, cards, era=None, line=None, set_key=None):
    out = []
    for c in cards:
        if era and ix.era(c) != era:
            continue
        if line and ix.line_of(c) != line:
            continue
        if set_key and c["s"] != set_key:
            continue
        out.append(c)
    return out


def _sort_matches(ix, cards, spelled=None, tail=()):
    """Display order: exact spelling first, modern before vintage, then by
    line, then sets by first date, base before versions."""
    tail_ids = set(id(c) for c in tail)
    first_date = {}
    for c in cards:
        d = ix.sort_date(c)
        if c["s"] not in first_date or d < first_date[c["s"]]:
            first_date[c["s"]] = d

    def key(c):
        if id(c) in tail_ids:
            rank = 2
        elif spelled is None or nfkc(c["c"]).upper() == spelled:
            rank = 0
        else:
            rank = 1
        return (rank,
                0 if ix.era(c) == "modern" else 1,
                ix.line_order.get(ix.line_of(c), 9999),
                first_date[c["s"]],
                ix.set_order.get(c["s"], 99999),
                0 if ix.is_base(c) else 1,
                natural_key(c["g"]))
    return sorted(cards, key=key)


def _reprinted_as(ix, c, lang):
    out = []
    for o in ix.versions.get(ix.path_of(c), ()):
        if norm_code(o["c"]) != norm_code(c["c"]):
            out.append(OrderedDict([
                ("code", o["c"]), ("path", ix.path_of(o)),
                ("set_name", (ix.sets.get(o["s"]) or {}).get("name")),
                ("rarity", o.get("r")), ("url", ix.url(o, lang))]))
    return out


def suggest_codes(ix, text, limit=8):
    key = norm_code(text)
    if not key:
        return []
    keys = list(ix.by_norm)
    picks = []
    if len(key) >= 2:
        picks.extend(sorted((k for k in keys if k.startswith(key)), key=natural_key)[:limit])
    for k in difflib.get_close_matches(key, keys, n=limit, cutoff=0.8):
        if k not in picks:
            picks.append(k)
    out = []
    for k in picks[:limit]:
        c = ix.by_norm[k][0]
        lines = sorted(set(ix.line_of(x) for x in ix.by_norm[k]),
                       key=lambda s: ix.line_order.get(s, 9999))
        out.append(OrderedDict([("code", c["c"]), ("name", c.get("n")),
                                ("lines", lines), ("cards", len(ix.by_norm[k]))]))
    return out


def lookup_code(ix, query, era=None, line=None, set_key=None, lang="en"):
    """Every card that carries this code. Never picks one silently."""
    q = nfkc(query).strip()
    key = norm_code(q)
    notes = []
    cards, tail, selected = [], [], None
    match, read_as = "none", None
    spelled = q.upper()
    generated = ix.meta.get("generated") or "date unknown"

    by_path = ix.resolve_path(q)
    if by_path is not None:
        cards = list(ix.by_norm[norm_code(by_path["c"])])
        selected, match, spelled = by_path, "path", None
    elif key:
        cards = list(ix.by_norm.get(key, ()))
        mod = parse_modern(q)
        mcards = list(ix.by_norm.get(norm_code(mod["code"]), ())) if mod else []
        if cards:
            match = "exact"
            if mod and norm_code(mod["code"]) != key and mcards:
                tail = mcards
                cards = cards + mcards
                notes.append("\"%s\" can also be read as the modern code %s: those versions "
                             "are listed last." % (query, mod["code"]))
        elif mod and mcards:
            cards, match, spelled = mcards, "read-as", None
            read_as = mod["code"]
            if mod["fixed"]:
                notes.append("Read \"%s\" as %s (zero padding or letter O typed for zero). "
                             "Check the code printed on the card." % (query, mod["code"]))
            if mod["suffix"]:
                want = ("%s-%s" % (mod["code"], mod["suffix"])).lower()
                for c in mcards:
                    if c["g"].lower() == want:
                        selected = c
                        break
                if selected is None:
                    notes.append("No version \"%s\" of %s in the index: every version is "
                                 "listed instead." % (mod["suffix"], mod["code"]))
                else:
                    notes.append("The suffix %s is the Japanese-release numbering. The "
                                 "English release numbers its parallels differently."
                                 % mod["suffix"])
        elif mod:
            notes.append("\"%s\" reads as the modern code %s, which is not in the index "
                         "(generated %s). It can be a set newer than the index, a card "
                         "with no Japanese release, or a misread code."
                         % (query, mod["code"], generated))
        else:
            slug_hits = ix.by_slug.get(q.lower(), [])
            if slug_hits:
                codes = set(norm_code(c["c"]) for c in slug_hits)
                cards = [c for k in codes for c in ix.by_norm[k]]
                match, spelled = "slug", None
                if len(slug_hits) == 1:
                    selected = slug_hits[0]
            else:
                loose = ix.by_loose.get(loose_code(q), [])
                if loose:
                    cards, match, spelled = list(loose), "loose", None
                    notes.append("No card has the code exactly as typed. Ignoring leading "
                                 "zeros, these fit. Treat them as possibilities.")

    as_set = ix.modern_set(q) if by_path is None else None
    if as_set:
        notes.append("\"%s\" is also how the modern set %s is written. For the set, run: "
                     "set %s." % (query, (ix.sets.get(as_set) or {}).get("name"), as_set))

    found = len(cards)
    kept = _card_filter(ix, cards, era, line, set_key)
    if found and not kept:
        where = sorted(set(ix.line_of(c) for c in cards),
                       key=lambda s: ix.line_order.get(s, 9999))
        notes.append("%d card(s) carry this code, none inside the filter. They are in: %s."
                     % (found, ", ".join(where)))
        match = "outside-filter"
    if selected is not None and not any(c is selected for c in kept):
        selected = None
    kept = _sort_matches(ix, kept, spelled, tail)

    spellings = []
    tail_ids = set(id(c) for c in tail)
    for c in kept:
        if c["c"] not in spellings and id(c) not in tail_ids:
            spellings.append(c["c"])
    if match == "exact" and len(spellings) > 1:
        notes.append("Collections write this code differently: %s. All are listed."
                     % ", ".join(spellings))

    out_cards = []
    for i, c in enumerate(kept):
        d = ix.describe(c, lang)
        d["n"] = i + 1
        d["reprinted_as"] = _reprinted_as(ix, c, lang)
        d["selected"] = c is selected
        out_cards.append(d)

    families = []
    for c in kept:
        f = ix.family(c)
        if f not in families:
            families.append(f)
    set_keys = []
    for c in kept:
        if c["s"] not in set_keys:
            set_keys.append(c["s"])
    line_keys = []
    for c in kept:
        if ix.line_of(c) not in line_keys:
            line_keys.append(ix.line_of(c))

    if kept and len(families) == 1 and not any(ix.is_base(c) for c in kept) \
            and not (era or line or set_key):
        notes.append("The base version of %s is not in the index: only these versions "
                     "are." % kept[0]["c"])

    res = OrderedDict()
    res["query"] = query
    res["normalized"] = key
    res["match"] = match
    res["read_as"] = read_as
    res["found"] = len(kept) > 0
    res["counts"] = OrderedDict([("versions", len(kept)), ("cards", len(families)),
                                 ("sets", len(set_keys)), ("lines", len(line_keys))])
    res["selected"] = ix.path_of(selected) if selected is not None else None
    res["notes"] = notes
    res["prompt"] = _pick_prompt(ix, kept, families, line_keys, selected, query)
    res["cards"] = out_cards
    res["suggestions"] = [] if kept else suggest_codes(ix, q)
    res["index"] = _index_stamp(ix)
    return res


INDEX_MAX_AGE_DAYS = 30


def _today():
    """Today, or the date in BOUNTY_TODAY (YYYY-MM-DD): the tests set it."""
    raw = os.environ.get("BOUNTY_TODAY")
    if raw:
        try:
            return datetime.date.fromisoformat(raw)
        except ValueError:
            pass
    return datetime.date.today()


def _index_age_days(generated):
    """Days since the card index was generated, or None when it carries no date."""
    text = str(generated)[:10]
    if not re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$", text):
        return None                 # the same reading on every Python version
    try:
        return (_today() - datetime.date.fromisoformat(text)).days
    except ValueError:
        return None


def _index_stamp(ix):
    age = _index_age_days(ix.meta.get("generated"))
    return OrderedDict([("name", ix.meta.get("name") or "Bountypedia card index"),
                        ("source", ix.meta.get("source") or SITE),
                        ("generated", ix.meta.get("generated")),
                        ("cards", len(ix.cards)),
                        ("age_days", age),
                        ("stale", bool(age is not None and age > INDEX_MAX_AGE_DAYS))])


def _pick_prompt(ix, cards, families, line_keys, selected, query):
    n = len(cards)
    if n == 0:
        return None
    if selected is not None:
        return ("Selected: %s (%s). Confirm art, rarity mark and language with the user "
                "before any price." % (selected["g"], selected.get("r") or "rarity not recorded"))
    if n == 1:
        return ("One card carries this code in the index. Confirm name, art and language "
                "with the user before any price.")
    if len(families) == 1:
        return ("Pick a version: %d versions of %s. Ask the user which one (1-%d or slug): "
                "no single price before the version is picked." % (n, cards[0]["c"], n))
    if len(line_keys) > 1:
        return ("Pick a card: %d cards in %d collections carry the code \"%s\". Ask which "
                "collection or character (or use --line)." % (n, len(line_keys), query))
    return ("Pick a card: %d different cards carry the code \"%s\". Ask the user which one "
            "(1-%d or slug)." % (len(families), query, n))


# --------------------------------------------------------------------------
# Search by name
# --------------------------------------------------------------------------

MATCH_LABELS = {0: "exact name", 1: "name", 2: "name (start of a word)",
                3: "title", 4: "code or set"}


def _token_class(f, kind, tok):
    """How well one query word fits one card. None = no fit."""
    if kind == "ja":
        return 1 if tok and tok in f["ja"] else None
    if tok in f["name_words"]:
        return 1
    if len(tok) >= 2 and any(w.startswith(tok) for w in f["name_words"]):
        return 2
    if tok in f["title_words"]:
        return 3
    if len(tok) >= 3 and any(w.startswith(tok) for w in f["title_words"]):
        return 3
    if any(ch.isdigit() for ch in tok):
        up = tok.upper()
        if f["code"].startswith(up) or f["code"].endswith(up):
            return 4
    if tok in f["set_words"]:
        return 4
    return None


def search_cards(ix, text, era=None, line=None, limit=20, all_versions=False, lang="en"):
    """Token AND search on name, Japanese name and title (code and set name
    as a last resort). Case and accent insensitive."""
    q = nfkc(text).strip()
    tokens = []
    for raw in q.split():
        if has_japanese(raw):
            tokens.append(("ja", fold_ja(raw)))
        else:
            for w in latin_words(raw):
                tokens.append(("la", w))
    if not tokens:
        raise ToolError("Nothing to search for: give a name, a Japanese name or a title.")
    exact_la, exact_ja = fold(q), fold_ja(q)
    fields = ix.search_fields()

    hits = []
    for i, c in enumerate(ix.cards):
        if era and ix.era(c) != era:
            continue
        if line and ix.line_of(c) != line:
            continue
        f = fields[i]
        cls = 0
        for kind, tok in tokens:
            tc = _token_class(f, kind, tok)
            if tc is None:
                cls = None
                break
            cls = max(cls, tc)
        if cls is None:
            continue
        if (f["name"] and f["name"] == exact_la) or (f["ja"] and f["ja"] == exact_ja):
            cls = 0
        hits.append((cls, c))

    by_line = Counter(ix.line_of(c) for _, c in hits)
    era_cards = Counter(ix.era(c) for _, c in hits)

    def order(item):
        cls, c = item
        return (cls, 0 if ix.is_base(c) else 1, ix.sort_date(c),
                ix.set_order.get(c["s"], 99999), natural_key(c["g"]))

    entries = []
    if all_versions:
        for cls, c in sorted(hits, key=order):
            entries.append({"cls": cls, "card": c, "matched": 1})
    else:
        groups = OrderedDict()
        for item in sorted(hits, key=order):
            root = ix.family(item[1])
            if root in groups:
                groups[root]["matched"] += 1
            else:
                groups[root] = {"cls": item[0], "card": item[1], "matched": 1}
        entries = list(groups.values())

    pools = OrderedDict((e, [x for x in entries if ix.era(x["card"]) == e]) for e in ERAS)
    limit = max(1, int(limit))
    if era:
        take = {era: min(len(pools[era]), limit)}
    else:
        # Modern is listed first. The limit is shared so that a vintage card
        # with the same name is never hidden by the modern ones, and back.
        tv = min(len(pools["vintage"]), limit // 2)
        tm = min(len(pools["modern"]), limit - tv)
        tv = min(len(pools["vintage"]), limit - tm)
        take = {"modern": tm, "vintage": tv}

    results = []
    for e in ERAS:
        for x in pools[e][:take.get(e, 0)]:
            c = x["card"]
            d = ix.describe(c, lang)
            d["match"] = MATCH_LABELS[x["cls"]]
            d["versions_in_family"] = len(ix.family_members(ix.family(c)))
            d["versions_matched"] = x["matched"]
            results.append(d)

    notes = []
    if any(ch.isdigit() for ch in q) and norm_code(q) in ix.by_norm:
        notes.append("\"%s\" is also a card code: run \"code %s\" to see its versions."
                     % (text, text))
    res = OrderedDict()
    res["query"] = text
    res["filters"] = OrderedDict([("era", era), ("line", line)])
    res["counts"] = OrderedDict([
        ("cards", len(hits)), ("entries", len(entries)),
        ("modern_cards", era_cards.get("modern", 0)),
        ("vintage_cards", era_cards.get("vintage", 0)),
        ("shown", len(results))])
    res["grouped"] = not all_versions
    res["lines"] = OrderedDict(by_line.most_common())
    res["notes"] = notes
    res["results"] = results
    res["index"] = _index_stamp(ix)
    return res


# --------------------------------------------------------------------------
# Text rendering (shared)
# --------------------------------------------------------------------------

def _ym(y, m):
    if not y:
        return None
    return "%04d-%02d" % (y, m) if m else "%04d" % y


def _name_bits(d):
    s = d.get("name") or "(no name)"
    if d.get("name_ja"):
        s += " (%s)" % d["name_ja"]
    if d.get("title"):
        s += " \"%s\"" % d["title"]
    return s


def _set_label(d):
    bits = [d.get("set") or ""]
    if d.get("set_kind"):
        bits.append(d["set_kind"])
    return bits


def _group_header(ix, d):
    """Header of one set block: line > set (slug, kind, date)."""
    sinfo = ix.sets.get(d["set"]) or {}
    left = d.get("line_name") or d["line"]
    if d.get("publisher") and d["era"] == "vintage":
        left += " (%s)" % d["publisher"]
    bits = _set_label(d)
    when = _ym(sinfo.get("y"), sinfo.get("m"))
    if when:
        bits.append("released %s" % when)
    return "[%s] %s > %s (%s)" % (d["era"], left, d.get("set_name") or d["set"],
                                  ", ".join(b for b in bits if b))


def _wrap(prefix, text, width=100):
    return textwrap.wrap(text, width=width, initial_indent=prefix,
                         subsequent_indent=" " * len(prefix), break_on_hyphens=False,
                         break_long_words=False) or [prefix]


def _version_tag(d):
    if d.get("version_of"):
        vo = d["version_of"]
        tag = "version of %s" % vo["path"].rsplit("/", 1)[-1]
        if vo.get("code") and norm_code(vo["code"]) != norm_code(d["code"]):
            tag = "reprint of %s %s" % (vo["code"], vo.get("name") or "")
        return tag.strip()
    if not d.get("base"):
        return "version (base version not in the index)"
    if d.get("other_versions"):
        # counted in the whole index: with --set or --line some are not listed below
        return "BASE (%d other version%s in all sets)" % (
            d["other_versions"], "" if d["other_versions"] == 1 else "s")
    return "BASE"


def _card_lines(d, num=None, show_code=True, show_name=True, extra=None, mark=False,
                compact=False):
    """Text block of one card: a head line, then distribution and URL."""
    head = []
    if show_code:
        head.append(d["code"])
    if d["slug"].lower() != (d["code"] or "").lower() or not show_code:
        head.append(d["slug"])
    if show_name:
        head.append(_name_bits(d))
    head.append(d.get("rarity") or "rarity not recorded")
    if d.get("date_from") == "card":
        head.append(_ym(d.get("year"), d.get("month")))
    if not (compact and d.get("version_of")):
        head.append(_version_tag(d))
    if d.get("variant_id") and not d.get("base"):
        head.append("JP id %s" % d["variant_id"])
    lead = ("%s[%d] " % (">>" if mark else "  ", num)) if num is not None else "  "
    lines = [lead + " | ".join(h for h in head if h)]
    pad = " " * len(lead)
    if extra:
        lines.extend(_wrap(pad + "Why: ", extra))
    if d.get("distribution"):
        lines.extend(_wrap(pad + "Distribution: ", d["distribution"]))
    for r in d.get("reprinted_as") or ():
        lines.append("%sAlso reprinted as %s (%s)" % (pad, r["code"], r.get("set_name") or ""))
    lines.append(pad + d["url"])
    return lines


def _index_line(stamp):
    line = ("Data: %s (%s), generated %s, %d cards. Modern cards are the Japanese release."
            % (stamp.get("name"), stamp.get("source"), stamp.get("generated") or "date unknown",
               stamp.get("cards") or 0))
    if stamp.get("stale"):
        line += ("\nThis card list is %d days old: sets released after %s are missing. "
                 "Update the skill (see Updates in the README)."
                 % (stamp.get("age_days"), stamp.get("generated")))
    return line


def render_code(ix, res):
    out = []
    cards = res["cards"]
    n = res["counts"]
    if not cards:
        out.append("No card with the code \"%s\" in the index." % res["query"])
        for note in res["notes"]:
            out.extend(_wrap("Note: ", note))
        if res["suggestions"]:
            out.append("Closest codes:")
            for s in res["suggestions"]:
                out.append("  %s  %s  (%s%s)" % (
                    s["code"], s.get("name") or "", ", ".join(s["lines"][:3]),
                    ", ..." if len(s["lines"]) > 3 else ""))
        out.append("Nothing was assumed. Read the code again on the card (bottom right on "
                   "modern cards) or try: search <name>.")
        out.append(_index_line(res["index"]))
        return out

    one_family = n["cards"] == 1
    same_code = len(set(c["code"] for c in cards)) == 1
    same_name = len(set((fold(c.get("name") or ""), fold_ja(c.get("name_ja") or ""))
                        for c in cards)) == 1
    first = cards[0]
    if one_family:
        head = "%s | %s" % (first["code"], _name_bits(first) if same_name else first["name"])
        extra = [x for x in (first.get("category"), first.get("colors")) if x]
        if extra:
            head += " | " + " | ".join(extra)
        out.append(head)
        out.append("%d version%s in %d set%s." % (
            n["versions"], "" if n["versions"] == 1 else "s",
            n["sets"], "" if n["sets"] == 1 else "s"))
    else:
        out.append("Code \"%s\": %d cards carry it (%d different cards, %d sets, %d collection%s)."
                   % (res["query"], n["versions"], n["cards"], n["sets"], n["lines"],
                      "" if n["lines"] == 1 else "s"))
    for note in res["notes"]:
        out.extend(_wrap("Note: ", note))
    out.append("")
    last_set = None
    for d in cards:
        if d["set"] != last_set:
            out.append(_group_header(ix, d))
            last_set = d["set"]
        out.extend(_card_lines(d, num=d["n"], show_code=not same_code,
                               show_name=not (one_family and same_name),
                               mark=d.get("selected")))
    out.append("")
    if res["prompt"]:
        out.append(res["prompt"])
    if one_family and n["versions"] > 1 and first["era"] == "modern":
        out.extend(_wrap("", "The index names versions as Parallel N / Reprint N. It does not "
                             "say which one is the manga or the alt art. Give the pages to the "
                             "user, who compares the pictures with the card in hand. Never pick "
                             "a page by its rank: for one set, give every page of that set."))
    out.append(_index_line(res["index"]))
    return out


def render_search(ix, res):
    out = []
    n = res["counts"]
    if not n["cards"]:
        out.append("Search \"%s\": no card matches every word." % res["query"])
        out.append("Try fewer words, the Japanese name, or the code with: code <code>.")
        out.append(_index_line(res["index"]))
        return out
    head = "Search \"%s\": %s" % (
        res["query"], "1 card matches" if n["cards"] == 1 else "%d cards match" % n["cards"])
    scope = [x for x in (res["filters"]["era"], res["filters"]["line"]) if x]
    if scope:
        head += " in %s" % " / ".join(scope)
    else:
        head += " (%d modern, %d vintage)" % (n["modern_cards"], n["vintage_cards"])
    if res["grouped"]:
        head += ", %d entr%s once versions are grouped" % (
            n["entries"], "y" if n["entries"] == 1 else "ies")
    out.append(head + ". Showing %d." % n["shown"])
    if n["shown"] < n["entries"]:
        top = ", ".join("%s %d" % kv for kv in list(res["lines"].items())[:5])
        out.extend(_wrap("", "Not everything is shown. Narrow with --era, --line <slug> or "
                             "more words, or raise --limit. Lines with most matches: %s." % top))
    for note in res["notes"]:
        out.extend(_wrap("Note: ", note))
    last_era = None
    for d in res["results"]:
        if d["era"] != last_era:
            out.append("")
            out.append("Modern (One Piece Card Game, 2022 and later, Japanese release)"
                       if d["era"] == "modern" else "Vintage (1999-2023)")
            last_era = d["era"]
        when = _ym(d.get("year"), d.get("month"))
        where = "%s > %s" % (d.get("line_name") or d["line"], d.get("set_name") or d["set"])
        tail = "%s (%s%s)" % (where, d["set"], ", " + when if when else "")
        out.append("  %s | %s" % (d["code"], _name_bits(d)))
        line2 = "      %s | %s" % (d.get("rarity") or "rarity not recorded", tail)
        out.append(line2)
        if res["grouped"] and d["versions_in_family"] > 1:
            out.append("      %d versions of this card: run \"code %s\" and pick one"
                       % (d["versions_in_family"], d["code"]))
        elif not res["grouped"]:
            out.append("      slug %s | %s" % (d["slug"], _version_tag(d)))
        out.append("      " + d["url"])
    out.append("")
    out.append(_index_line(res["index"]))
    return out


# --------------------------------------------------------------------------
# Listing parser: hint tables
# --------------------------------------------------------------------------

def _w(*words):
    """ASCII words with ASCII boundaries, so "JP版" and "PSA10鑑定" still hit."""
    return r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % "|".join(words)


_KATA = u"[\u30a1-\u30f6\u30fc]"


def _compile(ci=(), cs=()):
    return ([re.compile(p, re.I) for p in ci], [re.compile(p) for p in cs])


def _hit(compiled, text):
    """The first matched string, or None."""
    for group in compiled:
        for rx in group:
            m = rx.search(text)
            if m:
                return m.group(0)
    return None


LANG_HINTS = [
    ("Japanese", _compile([_w("japanese", "jpn", "jap"), u"日本語", u"日本版", u"日版"],
                          [_w("JP")])),
    ("English", _compile([_w("english"), u"英語", u"英版"], [_w("EN", "ENG", "Eng")])),
    ("French", _compile([_w("french", u"fran[cç]aise?"), u"フランス語", u"仏語"], [_w("FR")])),
    ("Chinese", _compile([_w("chinese"), u"中国語", u"中文", u"簡体", u"繁体"], [_w("CN")])),
    ("Korean", _compile([_w("korean"), u"韓国語", u"韓国版"], [_w("KR")])),
]

# key, label shown, patterns
VARIANT_HINTS = [
    ("parallel", "parallel / alt art", _compile(
        [_w("parallel", "paralel", r"alt(?:ernate)?[ \-]?art"), u"パラレル",
         u"(?<!%s)パラ(?!%s)" % (_KATA, _KATA)], [_w("AA")])),
    ("manga", "manga art", _compile(
        [_w("manga", "comic"), u"コミパラ", u"コミック", u"漫画", u"マンガ"])),
    ("sp", "SP (special card)", _compile(
        [_w("special card", "sp card"), u"スペシャル", u"SPカード"], [_w("SP")])),
    ("treasure", "treasure rare", _compile(
        [_w(r"treasure(?!\s*(?:cup|pack|world|cruise))"),
         u"トレジャー(?!ワールド|カップ|パック|クルーズ)"],
        [_w("TR")])),
    ("promo", "promo", _compile([_w("promo", "promos", "promotional"), u"プロモ", u"非売品"])),
    ("serial", "serial numbered", _compile(
        [_w("serial", "serialized", "serialised", "numbered"), u"シリアル", u"ナンバリング"])),
    ("reprint", "reprint", _compile([_w("reprint", "reprinted"), u"再録"])),
    ("wanted", "wanted poster", _compile([_w("wanted"), u"手配書", u"ウォンテッド"])),
    ("winner", "winner prize", _compile(
        [_w("winner", "1st place", "first place", "champion"), u"(?<!準)優勝",
         u"チャンピオン(?!シップ)"])),
    ("finalist", "top-rank prize", _compile(
        [_w("finalist", r"runner[ \-]?up", "2nd place", r"top ?\d{1,3}", r"best ?\d{1,3}"),
         u"準優勝", u"ベスト\\s?\\d+", u"トップ\\s?\\d+"])),
    ("judge", "judge card", _compile([_w("judge"), u"ジャッジ"])),
    ("signed", "signature", _compile(
        [_w("signed", r"autograph(?:ed)?", "signature"), u"サイン", u"直筆"])),
    ("sealed", "sealed", _compile([_w("sealed", "unopened"), u"未開封"])),
    ("stamp", "stamp", _compile(
        [_w(r"stamp(?:ed)?", r"pre[ \-]?release"), u"刻印", u"スタンプ", u"プレリリース"])),
    ("error", "print error", _compile(
        [_w("misprint", "miscut", "error card"), u"エラー"])),
]
# Words that say "this is not the plain base card".
NONBASE_KEYS = ("parallel", "manga", "sp", "treasure", "serial", "wanted",
                "winner", "finalist", "judge", "reprint")
# Words the index has no field for: they are reported, never scored.
UNSCORED_KEYS = ("wanted", "judge", "signed", "sealed", "stamp", "error")

# key = the word looked for in the distribution text and the set name
EVENT_HINTS = [
    ("flagship", _compile([_w("flagship"), u"フラッグシップ", u"フラシ"])),
    ("championship", _compile([_w("championship"), u"チャンピオンシップ"])),
    ("standard battle", _compile([_w("standard battle"), u"スタンダードバトル", u"スタバ"])),
    ("premium card collection", _compile(
        [_w("premium card collection"), u"プレミアムカードコレクション"])),
    ("promotion pack", _compile(
        [_w("promotion pack", "promo pack"), u"プロモーションパック", u"プロモパック"])),
    ("jump", _compile([_w("jump", r"v[ \-]?jump"), u"ジャンプ"])),
    ("anniversary", _compile([_w("anniversary", "anniv"), u"周年", u"アニバーサリー"])),
    ("film red", _compile([_w("film red"), u"フィルムレッド"])),
    ("7-eleven", _compile([_w(r"7[ \-]?eleven", r"seven[ \-]?eleven"),
                           u"セブン[\\-]?イレブン"])),
    ("meet-up", _compile([_w(r"meet[ \-]?up"), u"交流会"])),
    ("tutorial", _compile([_w("tutorial"), u"チュートリアル"])),
    ("regionals", _compile([_w("regionals?"), u"エリア大会"])),
]

# label, rarity prefixes it fits in the index, patterns
RARITY_HINTS = [
    ("Secret Rare", ("Secret",), _compile(
        [_w("secret rare", "secret"), u"シークレット"], [_w("SEC")])),
    ("Super Rare", ("Super Rare",), _compile([_w("super rare"), u"スーパーレア"], [_w("SR")])),
    ("Uncommon", ("Uncommon",), _compile([_w("uncommon"), u"アンコモン"], [_w("UC")])),
    ("Common", ("Common",), _compile([_w("common"), u"(?<!アン)コモン"])),
    ("Leader", ("Leader",), _compile([_w("leader"), u"リーダー"])),
    ("Holo / Prism", ("Holo", "Prism", "Hidden Holo"), _compile(
        [_w("holo", "holographic", "prism"), u"ホロ", u"プリズム",
         u"(?<!%s)キラ(?!%s)" % (_KATA, _KATA)])),
]

# Vintage collections sellers name in a title. Most specific first.
COLLECTION_ALIASES = [
    ("carddass-masters", _compile([_w("carddass masters", "cardass masters"),
                                   u"カードダスマスターズ", u"マスターズ"])),
    ("hyper-battle", _compile([_w("hyper battle", "hyperbattle"), u"ハイパーバトル"])),
    ("visual-adventure", _compile([_w("visual adventure"), u"ビジュアルアドベンチャー"])),
    ("one-py-berry-match-ic", _compile([_w("berry match ic"), u"ベリーマッチIC"])),
    ("one-py-berry-match-w", _compile([_w("berry match w", "berry match double"),
                                       u"ベリーマッチW", u"ベリーマッチダブル"])),
    ("one-py-berry-match", _compile([_w("berry match"), u"ベリーマッチ"])),
    ("one-py-treasure-world", _compile([_w("treasure world"), u"トレジャーワールド"])),
    ("kizuna-boost", _compile([_w("kizuna boost"), u"キズナブースト"])),
    ("panini", _compile([_w("panini"), u"パニーニ"])),
    ("lamincards", _compile([_w("lamincards?"), u"ラミンカード"])),
]
BERRY_FAMILY = ("one-py-berry-match", "one-py-berry-match-w", "one-py-berry-match-ic")
CARDDASS_WORD = _compile([_w("carddass", "cardass"), u"カードダス"])
MODERN_WORDS = _compile([_w("optcg", "tcg", "one piece card game", "booster"),
                         u"ワンピースカード", u"ワンピカ", u"ブースター"])
VINTAGE_WORDS = _compile([_w("vintage", "carddass", "cardass"), u"カードダス", u"当時物",
                          u"レトロ"])

_GRADERS = "PSA|BGS|CGC|ARS|SGC|TAG"
_GRADE_RE = re.compile(
    r"(?<![A-Za-z])(%s)\s*[-:]?\s*(10|[1-9](?:\.5)?)(?![0-9])(\+)?" % _GRADERS, re.I)
_GRADER_ONLY_RE = re.compile(r"(?<![A-Za-z0-9])(PSA|BGS|CGC|ARS|SGC)(?![A-Za-z0-9])")
_CLAIM_AFTER_RE = re.compile(
    u"^\\s*(?:相当|級|狙|候補|クラス|くらい|"
    u"(?:candidate|contender|potential|worthy|ready|quality|equivalent|chance)\\b|\\?)", re.I)
_CLAIM_BEFORE_RE = re.compile(r"(?:possible|potential|maybe|future)\s*$", re.I)
_GRADE_LABEL_RE = re.compile(r"(black label|pristine|gem mint|gem[ \-]?mt)", re.I)
_RAW_RE = _compile([_w("raw", "ungraded"), u"未鑑定", u"素体"])
_CERT_RE = re.compile(u"(?:cert(?:ificate)?(?:\\s*(?:no|number|#))?|認定番号|鑑定番号|証明番号)"
                      u"\\s*[.:#]?\\s*([0-9]{7,10})", re.I)
_SERIAL_FRAC_RE = re.compile(r"(?<![A-Za-z0-9/])([0-9]{1,4})\s?/\s?([0-9]{2,5})(?![0-9/])")
_SERIAL_OF_RE = re.compile(r"(?<![A-Za-z0-9/])/\s?([0-9]{2,5})(?![0-9/])")

_MOD_TEXT_RE = re.compile(
    u"(?<![A-Za-z0-9])(OP|ST|EB|PRB)\\s?[-_.\u30fc]?\\s?([0-9]{2})\\s?[-_.\u30fc]?\\s?([0-9]{3})"
    u"(?![0-9])(?:[-_]([PR])([0-9]{1,2})(?![A-Za-z0-9]))?", re.I)
_PROMO_TEXT_RE = re.compile(
    u"(?<![A-Za-z0-9])(P)\\s?[-_.\u30fc]?\\s?([0-9]{3})(?![0-9])"
    u"(?:[-_]([PR])([0-9]{1,2})(?![A-Za-z0-9]))?", re.I)
_SET_TEXT_RE = re.compile(
    r"(?<![A-Za-z0-9])(OP|ST|EB|PRB)\s?-?\s?([0-9]{2})(?![A-Za-z0-9])(?!\s?[-_.]\s?[0-9])", re.I)
_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-./][A-Za-z0-9]+)*")
_NUMBER_FORM_RE = re.compile(r"^(?:NO|NR)[.\-]?([0-9]+)$", re.I)

_NAME_STOP = set("the and of one piece card cards game collection vs de la le les des du et "
                 "no with in on to for".split())
# Words of any listing title. One of them alone never counts as "part of
# the card name is in the text".
_LISTING_WORDS = set(
    "rare super secret special holo promo promos japanese english japan parallel manga alt "
    "art sealed mint near new lot set box pack packs booster anime graded grade gem psa bgs "
    "cgc tcg optcg vintage foil leader common uncommon treasure winner flagship championship "
    "battle edition first limited original official bandai carddass pirate pirates king red "
    "blue green black yellow purple gold silver film movie".split())


def _mask(text, start, end):
    return text[:start] + " " * (end - start) + text[end:]


def _date_like(a, b):
    """"12/25", "1/31": month/day of a shipping or sale date, or a small
    count. Never taken for a serial number on its own."""
    return len(a) <= 2 and len(b) <= 2 and 1 <= int(a) <= 12 and 1 <= int(b) <= 31


# A bare number next to one of these is a count, a date or a series number
# ("第1弾" = series 1, "2枚" = two cards, "100円"), never a card number.
_COUNT_BEFORE = u"第全計約"
_COUNT_AFTER_RE = re.compile(
    u"^(?:[弾枚円年月個点箱袋回期種冊組位名]|日(?!本)|本(?!物)|セット|パック|ボックス|カートン|周年)")


def _is_count(work, start, end):
    """True when the digits at work[start:end] are a count or a date."""
    if start > 0 and work[start - 1] in _COUNT_BEFORE:
        return True
    return bool(_COUNT_AFTER_RE.match(work[end:end + 6]))


def _merge_repeats(ix, found):
    """One entry per card code. A title that writes its code twice is one
    card, not a lot. Two different suffixes of one code stay apart."""
    out = []
    for g in found:
        paths = frozenset(ix.path_of(c) for c in g["cards"])
        twin = None
        for o in out:
            if o["_paths"] == paths and (not g.get("suffix") or not o.get("suffix")
                                         or g["suffix"] == o["suffix"]):
                twin = o
                break
        if twin is None:
            g["_paths"] = paths
            out.append(g)
        elif g.get("suffix") and not twin.get("suffix"):
            twin["suffix"] = g["suffix"]
            if g.get("code"):
                twin["code"] = g["code"]
    for g in out:
        del g["_paths"]
    return out


# --------------------------------------------------------------------------
# Listing parser: reading the text
# --------------------------------------------------------------------------

def read_grade(text):
    """Grade words in the text. Returns (hints, text with them blanked)."""
    work = text
    out = []
    for m in _CERT_RE.finditer(work):
        out.append(OrderedDict([("kind", "cert"), ("cert", m.group(1)),
                                ("text", m.group(0).strip())]))
    for m in list(_CERT_RE.finditer(work)):
        work = _mask(work, m.start(), m.end())
    for m in list(_GRADE_RE.finditer(work)):
        after = work[m.end():m.end() + 14]
        before = work[max(0, m.start() - 12):m.start()]
        claim = bool(_CLAIM_AFTER_RE.search(after) or _CLAIM_BEFORE_RE.search(before))
        label = _GRADE_LABEL_RE.search(work)
        g = OrderedDict()
        g["kind"] = "claim" if claim else "graded"
        g["grader"] = m.group(1).upper()
        g["grade"] = m.group(2) + (m.group(3) or "")
        g["label"] = label.group(1) if label else None
        g["text"] = m.group(0)
        out.append(g)
    for m in list(_GRADE_RE.finditer(work)):
        work = _mask(work, m.start(), m.end())
    for m in list(_GRADER_ONLY_RE.finditer(work)):
        out.append(OrderedDict([("kind", "grader-only"), ("grader", m.group(1)),
                                ("grade", None), ("label", None), ("text", m.group(0))]))
        work = _mask(work, m.start(), m.end())
    raw = _hit(_RAW_RE, work)
    if raw:
        out.append(OrderedDict([("kind", "raw"), ("text", raw)]))
    return out, work


def read_language(text):
    explicit = []
    for name, compiled in LANG_HINTS:
        hit = _hit(compiled, text)
        if hit:
            explicit.append(OrderedDict([("language", name), ("text", hit)]))
    inferred = None
    if _KANA.search(text):
        inferred = "Japanese"
    return OrderedDict([("stated", explicit), ("text_written_in", inferred)])


def read_collections(ix, text):
    """Vintage collections named in the text: {line slug: word seen}."""
    found = OrderedDict()
    for slug, compiled in COLLECTION_ALIASES:
        if slug not in ix.lines:
            continue
        hit = _hit(compiled, text)
        if hit:
            found[slug] = hit
    # the generic "berry match" also fires on its W and IC lines
    if "one-py-berry-match" in found:
        specific = [s for s in BERRY_FAMILY[1:] if s in found]
        if specific:
            del found["one-py-berry-match"]
        else:
            for s in BERRY_FAMILY[1:]:
                if s in ix.lines:
                    found[s] = found["one-py-berry-match"]
    # line names written in full ("Grand Log Card", "Kizuna Boost Card Battle")
    folded = " %s " % fold(text)
    for slug, info in ix.lines.items():
        if slug in found or info.get("era") != "vintage":
            continue
        name = fold(info.get("name") or "")
        if len(name.split()) >= 2 and not name.startswith("one piece card game") \
                and (" %s " % name) in folded:
            found[slug] = info.get("name")
    return found


def _accept_token(ix, raw, hinted):
    """Cards for one piece of text that may be a code. Pure numbers and
    "No.12" forms only count inside a collection named in the text."""
    key = norm_code(raw)
    if not key:
        return None
    m = _NUMBER_FORM_RE.match(raw.replace(" ", ""))
    digits = m.group(1) if m else (key if key.isdigit() else None)
    if digits is not None:
        if len(re.findall(r"[0-9]+", raw)) != 1:
            # "11 2", "No.11 2", "12/25": two numbers are never glued into one
            # card number. A long product code in one piece ("783-2060-05")
            # is the exception, and only when the index has it as written.
            if m is None and " " not in raw and len(key) >= 6 and key in ix.by_norm:
                return {"raw": raw, "how": "exact", "cards": list(ix.by_norm[key])}
            return None
        if not hinted:
            return {"raw": raw, "how": "number-no-collection", "cards": []}
        want = digits.lstrip("0") or "0"
        cards = [c for c in ix.by_loose.get(want, ()) if ix.line_of(c) in hinted]
        if m:
            cards += [c for c in ix.by_norm.get(key, ())
                      if ix.line_of(c) in hinted and c not in cards]
        if cards:
            return {"raw": raw, "how": "number", "cards": cards}
        return None
    if not (re.search(r"[A-Z]", key) and re.search(r"[0-9]", key)):
        return None
    cards = ix.by_norm.get(key)
    if cards:
        return {"raw": raw, "how": "exact", "cards": list(cards)}
    mod = parse_modern(raw)
    if mod:
        cards = ix.by_norm.get(norm_code(mod["code"]))
        if cards:
            return {"raw": raw, "how": "read-as", "cards": list(cards),
                    "code": mod["code"], "suffix": mod["suffix"]}
        return {"raw": raw, "how": "not-in-index", "cards": [], "code": mod["code"]}
    if hinted:
        cards = [c for c in ix.by_loose.get(loose_code(raw), ()) if ix.line_of(c) in hinted]
        if cards:
            return {"raw": raw, "how": "loose", "cards": cards}
    return None


def read_codes(ix, work, hinted, set_hints=None):
    """Card codes in the text. Returns (found list, leftovers, masked text).
    A modern set name ("OP05", "ST-01") is a hint, not a card code, unless a
    vintage collection is named: old sticker sets use the same letters."""
    found, leftovers = [], []
    for rx, promo in ((_MOD_TEXT_RE, False), (_PROMO_TEXT_RE, True)):
        for m in list(rx.finditer(work)):
            if promo:
                code = "P-%s" % m.group(2)
                suf = (m.group(3) + str(int(m.group(4)))).lower() if m.group(3) else None
            else:
                code = "%s%s-%s" % (m.group(1).upper(), m.group(2), m.group(3))
                suf = (m.group(4) + str(int(m.group(5)))).lower() if m.group(4) else None
            cards = ix.by_norm.get(norm_code(code))
            raw = m.group(0).strip()
            if cards:
                found.append({"raw": raw, "how": "exact", "cards": list(cards),
                              "code": code, "suffix": suf, "pos": m.start()})
            elif not promo:
                leftovers.append({"raw": raw, "how": "not-in-index", "code": code})
            else:
                continue
            work = _mask(work, m.start(), m.end())

    if set_hints is not None and not hinted:
        for m in list(_SET_TEXT_RE.finditer(work)):
            key = ix.modern_set(m.group(1) + m.group(2))
            if key:
                set_hints.setdefault(key, m.group(0))
                work = _mask(work, m.start(), m.end())

    tokens = [(m.group(0), m.start(), m.end()) for m in _TOKEN_RE.finditer(work)]
    i = 0
    while i < len(tokens):
        taken = 0
        # Longest first, so that "c a2" and "PB-017-W Wanted" are read whole.
        for span in (3, 2, 1):
            if i + span > len(tokens):
                continue
            chunk = tokens[i:i + span]
            if any(work[chunk[j][2]:chunk[j + 1][1]].strip() or
                   chunk[j + 1][1] - chunk[j][2] > 2 for j in range(span - 1)):
                continue
            raw = " ".join(t[0] for t in chunk)
            if span == 1 and raw.isdigit() and _is_count(work, chunk[0][1], chunk[0][2]):
                continue
            got = _accept_token(ix, raw, hinted)
            if got is None:
                continue
            if span > 1 and not got["cards"]:
                continue
            if span > 1 and chunk[-1][0].isdigit():
                # "C10 2": when the text before the last number is a card by
                # itself, that number is a count, not the end of code C102
                head = _accept_token(ix, " ".join(t[0] for t in chunk[:-1]), hinted)
                if head is not None and head["cards"]:
                    continue
            got["pos"] = chunk[0][1]
            if got["cards"]:
                got.setdefault("code", got["cards"][0]["c"])
                found.append(got)
                work = _mask(work, chunk[0][1], chunk[-1][2])
            else:
                leftovers.append(got)
            taken = span
            break
        i += taken or 1
    found.sort(key=lambda g: g["pos"])
    return _merge_repeats(ix, found), leftovers, work


def read_hints(work):
    variants = OrderedDict()
    for key, label, compiled in VARIANT_HINTS:
        hit = _hit(compiled, work)
        if hit:
            variants[key] = OrderedDict([("label", label), ("text", hit)])
    m = _SERIAL_FRAC_RE.search(work)
    if m and int(m.group(2)) == 10:
        m = None        # "9/10", "10/10": a condition score
    if m and "serial" not in variants and _date_like(m.group(1), m.group(2)):
        m = None        # "12/25": a date or a count, unless the text says serial
    if m and int(m.group(1)) <= int(m.group(2)):
        variants["serial"] = OrderedDict([
            ("label", "serial numbered"), ("text", m.group(0)),
            ("number", "%s/%s" % (m.group(1), m.group(2)))])
    else:
        m = _SERIAL_OF_RE.search(work)
        if m and int(m.group(1)) != 10:
            if "serial" in variants:
                variants["serial"]["number"] = "/%s" % m.group(1)
            else:
                variants["serial"] = OrderedDict([
                    ("label", "serial numbered"), ("text", m.group(0).strip()),
                    ("number", "/%s" % m.group(1))])
    events = OrderedDict()
    for key, compiled in EVENT_HINTS:
        hit = _hit(compiled, work)
        if hit:
            events[key] = hit
    rarity = []
    for label, prefixes, compiled in RARITY_HINTS:
        hit = _hit(compiled, work)
        if hit:
            rarity.append(OrderedDict([("label", label), ("text", hit),
                                       ("fits", list(prefixes))]))
    return variants, events, rarity


# --------------------------------------------------------------------------
# Listing parser: scoring candidates
# --------------------------------------------------------------------------

# The franchise name is in nearly every Japanese title. It is never evidence
# of a card name: without this, "ワン" (One, Two, Jango) matched "ワンピース".
_FRANCHISE_JA = u"ワンピース"


def _no_franchise(ja):
    return ja.replace(_FRANCHISE_JA, "|")


def _name_info(ix, c):
    cache = ix.__dict__.setdefault("_name_cache", {})
    p = ix.path_of(c)
    info = cache.get(p)
    if info is None:
        ja_raw = nfkc(c.get("ja") or "")
        segs = [_no_franchise(fold_ja(s)).strip("|")
                for s in re.split(u"[\u30fb\uff65.\\s]+", ja_raw)]
        sig = [w for w in latin_words(c.get("n") or "")
               if len(w) >= 3 and w not in _NAME_STOP and not w.isdigit()]
        ja = _no_franchise(fold_ja(ja_raw)).strip("|")
        info = {"ja": ja if _KANA_OR_HAN.search(ja) else "",
                "segs": [s for s in segs if len(s) >= 2 and _KANA_OR_HAN.search(s)],
                "sig": sig}
        cache[p] = info
    return info


def name_evidence(ix, c, ctx):
    """2 = the full name is in the text, 1 = part of it, 0 = nothing."""
    info = _name_info(ix, c)
    if len(info["ja"]) >= 2 and info["ja"] in ctx["ja"]:
        return 2, c.get("ja")
    if info["sig"] and all(w in ctx["words"] for w in info["sig"]):
        return 2, c.get("n")
    for seg in info["segs"]:
        if seg in ctx["ja"]:
            return 1, seg
    for w in info["sig"]:
        if w in ctx["words"] and w not in _LISTING_WORDS:
            return 1, w
    return 0, None


def variant_fits(ix, c, key):
    """True, "weak" or False: does this print fit a version word?"""
    r = c.get("r") or ""
    d = (c.get("d") or "").lower()
    sinfo = ix.sets.get(c["s"]) or {}
    if key == "parallel":
        return "(Parallel" in r
    if key == "manga":
        # the index does not label manga art: any non-base print may be it
        return "weak" if not ix.is_base(c) else False
    if key == "sp":
        return r.startswith("Special")
    if key == "treasure":
        return r.startswith("Treasure") or "treasure" in (sinfo.get("name") or "").lower()
    if key == "promo":
        return bool(c.get("d")) or r.startswith("Promo") or r == "Campaign" \
            or sinfo.get("kind") in ("promo", "tournament", "pcc")
    if key == "serial":
        return "serial" in d
    if key == "reprint":
        return "(Reprint" in r or sinfo.get("kind") == "reprint-pack" \
            or (ix.era(c) == "vintage" and bool(ix.version_of(c)))
    if key == "winner":
        return "winner" in d
    if key == "finalist":
        return bool(re.search(r"best \d+|top ", d))
    return False


def score_card(ix, c, base, ctx):
    """(score, why, flags, name evidence, hits). hits counts the version and
    event words this print is labelled for ("hard") and the words it could
    answer without a label in the index ("weak")."""
    score = base
    why = []
    flags = []
    hits = {"hard": 0, "weak": 0}
    ev, what = name_evidence(ix, c, ctx)
    if ev == 2:
        score += 20
        why.append("name \"%s\" is in the text" % what)
    elif ev == 1:
        score += 14
        why.append("part of the name (\"%s\") is in the text" % what)

    line = ix.line_of(c)
    era = ix.era(c)
    if ctx["lines"]:
        if line in ctx["lines"]:
            score += 25
            why.append("collection \"%s\" is named in the text" % ctx["lines"][line])
        else:
            score -= 30
            flags.append("other collection than the one named in the text")
    elif ctx["era_hint"]:
        if era == ctx["era_hint"]:
            score += 8
        else:
            score -= 8

    sinfo = ix.sets.get(c["s"]) or {}
    set_fold = fold(sinfo.get("name") or "")
    set_short = re.sub(r"^(?:op|st|eb|prb) [0-9]+ ", "", set_fold)   # "Romance Dawn"
    if c["s"] in ctx["sets"]:
        score += 12
        why.append("set \"%s\" is named in the text" % ctx["sets"][c["s"]])
    elif any(len(x) >= 6 and (" %s " % x) in ctx["fold"] for x in (set_fold, set_short)):
        score += 12
        why.append("set \"%s\" is named in the text" % sinfo.get("name"))

    variants = ctx["variants"]
    scored_any = False
    for key, info in variants.items():
        if key in UNSCORED_KEYS:
            continue
        fit = variant_fits(ix, c, key)
        if fit is True:
            score += 15
            scored_any = True
            hits["hard"] += 1
            why.append("fits \"%s\"" % info["text"])
        elif fit == "weak":
            score += 5
            hits["weak"] += 1
            why.append("could be the \"%s\" version (not labelled in the index)" % info["text"])
    nonbase = [k for k in variants if k in NONBASE_KEYS]
    if nonbase and ix.is_base(c) and not scored_any:
        score -= 10
        flags.append("the text names a special version, this is the plain base card")
    several = len(ix.family_members(ix.family(c))) > 1
    if not variants and not ctx["events"] and ix.is_base(c):
        score += 5
        if several:
            why.append("no version word in the text (base assumed, not confirmed)")

    r = c.get("r") or ""
    for hint in ctx["rarity"]:
        if any(r.startswith(p) for p in hint["fits"]):
            score += 8
            why.append("rarity fits \"%s\"" % hint["text"])
        elif r and not ctx.get("multi"):
            score -= 4
            flags.append("the text says %s, the index says %s" % (hint["label"], r))

    hay = ("%s %s" % (c.get("d") or "", sinfo.get("name") or "")).lower()
    for key, text in ctx["events"].items():
        if key in hay:
            score += 10
            hits["hard"] += 1
            why.append("distribution fits \"%s\"" % text)
    if c.get("d") and several and not ctx["events"] and not any(
            k in variants for k in ("promo", "winner", "finalist", "serial")):
        score -= 3
        flags.append("event or promo version, no such word in the text")
    return score, why, flags, ev, hits


def _names_in_text(ix, ctx, skip_paths, limit=3):
    """Full card names found in the text that belong to other cards."""
    seen = []
    for c in ix.cards:
        if ix.path_of(c) in skip_paths:
            continue
        ev, what = name_evidence(ix, c, ctx)
        if ev == 2:
            label = c.get("n") or what
            if label not in seen:
                seen.append(label)
                if len(seen) >= limit:
                    break
    return seen


# --------------------------------------------------------------------------
# Listing parser: the answer
# --------------------------------------------------------------------------

_LEVELS = ("low", "medium", "high")


def _down(level):
    return _LEVELS[max(0, _LEVELS.index(level) - 1)]


def _pages(n):
    return "%d page%s" % (n, "" if n == 1 else "s")


def _group_confidence(ix, group, ctx):
    """How sure the card is, and whether the version is settled."""
    cands = group["scored"]
    if not cands:
        return OrderedDict([("card", "none"), ("version", "open"),
                            ("note", "No card in the index fits.")])
    top_score = cands[0]["score"]
    top = [x for x in cands if x["score"] == top_score]
    best = cands[0]
    families = []
    for x in cands:
        f = ix.family(x["card"])
        if f not in families:
            families.append(f)
    top_families = []
    for x in top:
        f = ix.family(x["card"])
        if f not in top_families:
            top_families.append(f)
    name_ok = any(x["name_ev"] > 0 for x in top)
    line_ok = bool(ctx["lines"]) and ix.line_of(best["card"]) in ctx["lines"]
    bits = []

    if group["how"] == "name-only":
        return OrderedDict([
            ("card", "low"), ("version", "open"),
            ("note", "No code in the text: the cards below fit by name only (%d card%s). "
                     "Ask for the code printed on the card." % (
                         len(families), "" if len(families) == 1 else "s"))])
    if len(families) == 1:
        if name_ok:
            card = "high"
            bits.append("Code and name agree.")
        else:
            others = _names_in_text(ix, ctx, set(ix.path_of(x["card"]) for x in cands))
            if others:
                card = "low"
                bits.append("The code belongs to %s but the text names %s: the title may "
                            "be wrong or copied from another listing."
                            % (best["card"].get("n"), ", ".join(others)))
            else:
                card = "medium"
                bits.append("Code found, no name in the text to cross-check.")
    else:
        if len(top_families) == 1 and name_ok and line_ok:
            card = "high"
            bits.append("The code is shared by %d cards; collection and name both point "
                        "to one." % len(families))
        elif len(top_families) == 1 and (name_ok or line_ok):
            card = "medium"
            bits.append("The code is shared by %d cards; the %s points to one."
                        % (len(families), "name" if name_ok else "collection"))
        else:
            card = "low"
            bits.append("The code is shared by %d cards and the text does not say which."
                        % len(families))
            if not name_ok:
                others = _names_in_text(ix, ctx, set(ix.path_of(x["card"]) for x in cands))
                if others:
                    bits.append("The text names %s, which none of these cards carries."
                                % ", ".join(others))
    if group["how"] in ("loose", "read-as") and card != "low":
        card = _down(card)
        bits.append("The code was read loosely (\"%s\")." % group["raw"])
    elif group["how"] == "number":
        bits.append("A bare number, read inside the collection named in the text.")

    fam_members = [x for x in cands if ix.family(x["card"]) == ix.family(best["card"])]
    in_index = len(ix.family_members(ix.family(best["card"])))
    # a rarity word ("SEC") is on every version of the card: it does not
    # count as a version word
    told = [k for k in ctx["variants"] if k not in UNSCORED_KEYS] or list(ctx["events"])
    if len(top_families) > 1:
        version = "open"
    elif group.get("suffix_card") is not None:
        version = "stated"
        bits.append("The text gives a version suffix (%s, Japanese-release numbering)."
                    % group["suffix_card"]["g"])
    elif in_index <= 1:
        version = "single"
        bits.append("Only one version of it in the index.")
    else:
        # 3 points is the soft "event print, no event word" penalty: prints
        # within that margin fit the words just as well
        fam_top = [x for x in fam_members if x["score"] >= fam_members[0]["score"] - 3]
        # version words the index has no field for (wanted poster, stamp...)
        unlabelled = [v["label"] for k, v in ctx["variants"].items()
                      if k in UNSCORED_KEYS and k != "sealed"]
        words = ", ".join("\"%s\"" % v["text"] for k, v in ctx["variants"].items()
                          if k not in UNSCORED_KEYS)
        words = words or ", ".join("\"%s\"" % t for t in ctx["events"].values())
        if not told and unlabelled:
            version = "open"
            bits.append("%d versions exist. The text says %s, which the index does not label "
                        "on any version: %s to compare."
                        % (in_index, ", ".join(unlabelled), _pages(in_index)))
        elif not told:
            version = "open"
            bits.append("%d versions exist and the text has no version word. A title with "
                        "no version word is often the base card, but sellers leave words "
                        "out: %s to compare." % (in_index, _pages(in_index)))
        elif not any(x["hits"]["hard"] or x["hits"]["weak"] for x in fam_top):
            version = "open"
            bits.append("%d versions exist and the index labels none of them for the words "
                        "in the text (%s): %s to compare." % (in_index, words, _pages(in_index)))
        elif len(fam_top) > 1 and not any(x["hits"]["hard"] for x in fam_top):
            version = "open"
            bits.append("%d of the %d versions could be it. The index does not label this "
                        "kind of version (%s): %s to compare."
                        % (len(fam_top), in_index, words, _pages(len(fam_top))))
        elif len(fam_top) == 1:
            version = "narrowed"
            bits.append("The words point to one version (%s). Confirm with the art."
                        % (fam_top[0]["card"].get("r") or fam_top[0]["card"]["g"]))
        else:
            version = "open"
            bits.append("%d of the %d versions fit the words: %s to compare."
                        % (len(fam_top), in_index, _pages(len(fam_top))))
    return OrderedDict([("card", card), ("version", version), ("note", " ".join(bits))])


def parse_listing(ix, text, limit=10, lang="en", era=None, line=None):
    """Codes, hints and ranked candidate cards from a listing title."""
    t = nfkc(text).strip()
    if not t:
        raise ToolError("Nothing to parse: give the listing title or text.")
    grades, work = read_grade(t)
    language = read_language(work)
    lines_hint = read_collections(ix, t)
    if line:
        lines_hint = OrderedDict([(line, (ix.lines.get(line) or {}).get("name") or line)])
    carddass = _hit(CARDDASS_WORD, t)
    number_lines = OrderedDict(lines_hint)
    if carddass and not lines_hint:
        for slug, info in ix.lines.items():
            if "carddass" in (info.get("name") or "").lower():
                number_lines[slug] = carddass
    set_hints = OrderedDict()
    found, leftovers, work = read_codes(ix, work, number_lines, set_hints)
    variants, events, rarity = read_hints(work)
    dates = []
    if "serial" not in variants:
        for m in _SERIAL_FRAC_RE.finditer(work):
            if int(m.group(2)) != 10 and _date_like(m.group(1), m.group(2)) \
                    and m.group(0) not in dates:
                dates.append(m.group(0))

    era_hint = era
    if not era_hint and not lines_hint:
        if _hit(VINTAGE_WORDS, t):
            era_hint = "vintage"
        elif set_hints or _hit(MODERN_WORDS, t):
            era_hint = "modern"
    ctx = {"ja": _no_franchise(fold_ja(t)), "words": set(latin_words(t)),
           "fold": " %s " % fold(t),
           "variants": variants, "events": events, "rarity": rarity,
           "lines": lines_hint, "sets": set_hints, "era_hint": era_hint,
           "multi": len(found) > 1}

    groups = []
    for g in found:
        cards = g["cards"]
        if era:
            cards = [c for c in cards if ix.era(c) == era]
        dropped = 0
        if lines_hint:
            inside = [c for c in cards if ix.line_of(c) in lines_hint]
            if inside:
                dropped = len(cards) - len(inside)
                cards = inside
        if not cards:
            continue
        base = {"exact": 100, "read-as": 90, "loose": 60, "number": 60}.get(g["how"], 80)
        order = dict((id(c), i) for i, c in enumerate(_sort_matches(ix, cards)))
        scored = []
        suffix_card = None
        for c in cards:
            s, why, flags, ev, hits = score_card(ix, c, base, ctx)
            if g.get("suffix") and c["g"].lower() == ("%s-%s" % (g["code"], g["suffix"])).lower():
                s += 40
                why.insert(0, "the text gives the suffix %s" % g["suffix"])
                suffix_card = c
            scored.append({"card": c, "score": s, "why": why, "flags": flags, "name_ev": ev,
                           "hits": hits})
        scored.sort(key=lambda x: (-x["score"], order[id(x["card"])]))
        groups.append({"raw": g["raw"], "code": g.get("code") or cards[0]["c"],
                       "how": g["how"], "scored": scored, "dropped": dropped,
                       "suffix_card": suffix_card})

    missing = [x for x in leftovers if x["how"] == "not-in-index"]
    if not groups and not missing:
        # no usable code: fall back on names, clearly marked as weak
        scored = []
        for c in ix.cards:
            if era and ix.era(c) != era:
                continue
            ev, _ = name_evidence(ix, c, ctx)
            if not ev:
                continue
            base = 0 if (ctx["lines"] or ctx["era_hint"]) else (6 if ix.era(c) == "modern" else 0)
            s, why, flags, ev, hits = score_card(ix, c, base, ctx)
            scored.append({"card": c, "score": s, "why": why, "flags": flags, "name_ev": ev,
                           "hits": hits})
        if scored:
            order = dict((id(c), i) for i, c in
                         enumerate(_sort_matches(ix, [x["card"] for x in scored])))
            scored.sort(key=lambda x: (-x["score"], order[id(x["card"])]))
            groups.append({"raw": None, "code": None, "how": "name-only", "scored": scored,
                           "dropped": 0, "suffix_card": None})

    limit = max(1, int(limit))
    out_groups = []
    for g in groups:
        conf = _group_confidence(ix, g, ctx)
        cands = []
        for i, x in enumerate(g["scored"][:limit]):
            d = ix.describe(x["card"], lang)
            d["rank"] = i + 1
            d["score"] = x["score"]
            d["why"] = x["why"]
            d["flags"] = x["flags"]
            cands.append(d)
        og = OrderedDict()
        og["code"] = g["code"]
        og["text"] = g["raw"]
        og["read"] = g["how"]
        og["total_candidates"] = len(g["scored"])
        og["confidence"] = conf
        og["candidates"] = cands
        if g["dropped"]:
            og["dropped_other_collections"] = g["dropped"]
        out_groups.append(og)

    res = OrderedDict()
    res["text"] = text
    res["codes"] = [OrderedDict([("code", g["code"]), ("text", g["raw"]), ("read", g["how"])])
                    for g in groups if g["code"]]
    res["codes_not_in_index"] = []
    for x in leftovers:
        if x["how"] == "not-in-index" and x["code"] not in res["codes_not_in_index"]:
            res["codes_not_in_index"].append(x["code"])
    res["hints"] = OrderedDict([
        ("language", language), ("grade", grades),
        ("variants", OrderedDict((k, v) for k, v in variants.items())),
        ("events", events), ("rarity", rarity),
        ("sets", OrderedDict(
            (k, OrderedDict([("name", (ix.sets.get(k) or {}).get("name")), ("text", word)]))
            for k, word in set_hints.items())),
        ("collections", OrderedDict(
            (slug, OrderedDict([("name", (ix.lines.get(slug) or {}).get("name")),
                                ("text", word)])) for slug, word in lines_hint.items())),
        ("carddass_word", carddass), ("era", era_hint),
        ("date_like", dates)])
    res["groups"] = out_groups
    res["confidence"] = out_groups[0]["confidence"] if out_groups else OrderedDict(
        [("card", "none"), ("version", "open"), ("note", "No card in the index fits.")])
    res["unknown"] = _unknowns(ix, res, leftovers, groups)
    res["next"] = _next_step(res)
    res["index"] = _index_stamp(ix)
    return res


def _unknowns(ix, res, leftovers, groups):
    """What the text alone cannot settle. Said out loud, never guessed."""
    out = []
    hints = res["hints"]
    conf = res["confidence"]
    if not groups:
        numbers = [x["raw"] for x in leftovers if x["how"] == "number-no-collection"
                   and len(norm_code(x["raw"])) <= 4]
        if res["codes_not_in_index"]:
            out.append("The code %s is not in the index (generated %s): newer set, a card "
                       "with no Japanese release, or a misread code."
                       % (", ".join(res["codes_not_in_index"]),
                          ix.meta.get("generated") or "date unknown"))
        elif numbers:
            out.append("Only a bare number (%s) was found. Bare numbers repeat across many "
                       "vintage collections: the collection name is needed."
                       % ", ".join(numbers[:4]))
        else:
            out.append("No card code and no known card name in the text. Ask for the code "
                       "printed on the card or a photo.")
        return out
    if len(groups) > 1:
        out.append("%d codes in the text: this may be a lot of several cards. Each one is "
                   "handled apart." % len(groups))
    if conf["card"] == "low" and groups[0]["how"] != "name-only":
        out.append("Which card it is: the code alone does not settle it here.")
    if groups[0]["how"] == "name-only":
        out.append("The card code. A name alone fits many cards.")
    elif conf["version"] in ("open", "narrowed"):
        out.append("Which version it is: " + (
            "narrowed by the words, to confirm with the art."
            if conf["version"] == "narrowed"
            else "open. Ask the user, or compare the pages with the photo."))
    if "manga" in hints["variants"] or "parallel" in hints["variants"]:
        out.append("Which version is the manga or the alt art: the index names versions "
                   "Parallel N and does not label the art. Compare the pages with the photo.")
    if "wanted" in hints["variants"]:
        out.append("Wanted poster art is not labelled in the index either.")
    if "serial" in hints["variants"]:
        out.append("Serial number: the index holds no serial ranges. Read it on the card.")
    elif hints.get("date_like"):
        out.append("\"%s\" was read as a date or a count, not as a serial number. If the "
                   "card is serial numbered, the title should say so."
                   % "\", \"".join(hints["date_like"]))
    cannot = (
        ("signed", "Signature (\"%s\"): printed on the card or signed by hand, the index "
                   "cannot tell."),
        ("stamp", "Stamp (\"%s\"): stamped versions are not labelled in the index."),
        ("error", "Print error (\"%s\"): not something the index records."),
        ("sealed", "Sealed (\"%s\"): said by the seller, to check on the photo."),
        ("judge", "Judge card (\"%s\"): not labelled in the index."))
    for key, sentence in cannot:
        if key in hints["variants"]:
            out.append(sentence % hints["variants"][key]["text"])
    if len(groups) > 1 and (hints["rarity"] or hints["variants"]):
        out.append("With several codes in one text, the version and rarity words may belong "
                   "to any of the cards.")
    stated = [x["language"] for x in hints["language"]["stated"]]
    modern = any(c["era"] == "modern" for g in res["groups"] for c in g["candidates"][:1])
    if len(stated) > 1:
        out.append("Language: the text names several (%s). Ask which one the card is."
                   % ", ".join(stated))
    elif not stated:
        if hints["language"]["text_written_in"]:
            out.append("Language of the card: not stated. The text is written in Japanese, "
                       "which suggests a Japanese card but does not prove it.")
        else:
            out.append("Language of the card: not stated. Japanese and English cards of "
                       "one code sell at different prices.")
    elif stated[0] != "Japanese" and modern:
        out.append("The card is said to be %s. The index lists the Japanese release: the "
                   "code is shared, but the list of parallels and promos can differ."
                   % stated[0])
    kinds = [g["kind"] for g in hints["grade"]]
    if "graded" in kinds or "grader-only" in kinds:
        if "cert" not in kinds:
            out.append("Grade: stated by the seller, cert number not given. A slab is "
                       "checked on the grader's own site, by hand.")
        else:
            out.append("Grade: a cert number is given. Check it on the grader's own site, "
                       "by hand.")
        if "grader-only" in kinds and "graded" not in kinds:
            out.append("A grading company is named but no grade.")
    elif "claim" in kinds:
        out.append("Condition: the text claims a grade level for an ungraded card. Treat it "
                   "as raw.")
    elif "raw" in kinds:
        out.append("Said to be raw (ungraded). The condition is not something a title proves.")
    else:
        out.append("Raw or graded, and the condition: not stated.")
    out.append("The photo: this reading uses the text only. The code, the rarity mark and "
               "the art on the photo must match.")
    return out


def _next_step(res):
    conf = res["confidence"]
    if conf["card"] == "none":
        return "Ask the user for the code printed on the card, or run: search <name>."
    if conf["version"] in ("single", "stated") and conf["card"] == "high":
        return ("Show the Bountypedia page and ask the user to confirm it is this card. "
                "Then get the prices: prices.py for an English card, bounty-japan for a "
                "Japanese card, links.py for sold prices and listings.")
    return ("Show the candidates, ask the user which one it is, then run: code <slug> to "
            "lock it. There is no single price before the version is picked.")


def render_parse(ix, res):
    out = []
    out.extend(_wrap("Text: ", res["text"]))
    h = res["hints"]
    if res["codes"]:
        out.append("Codes found: " + ", ".join(
            "%s%s" % (c["code"], "" if c["read"] == "exact" else " (read from \"%s\")" % c["text"])
            for c in res["codes"]))
    else:
        out.append("Codes found: none")
    if res["codes_not_in_index"]:
        out.append("Looks like a code but not in the index: "
                   + ", ".join(res["codes_not_in_index"]))
    out.append("Hints read in the text")
    lang = h["language"]
    if lang["stated"]:
        out.append("  language   : " + ", ".join(
            "%s (\"%s\")" % (x["language"], x["text"]) for x in lang["stated"]))
    elif lang["text_written_in"]:
        out.append("  language   : not stated (the text itself is written in Japanese)")
    else:
        out.append("  language   : not stated")
    if h["grade"]:
        bits = []
        for g in h["grade"]:
            if g["kind"] == "graded":
                bits.append("%s %s%s, as stated by the seller" % (
                    g["grader"], g["grade"], " " + g["label"] if g.get("label") else ""))
            elif g["kind"] == "claim":
                bits.append("\"%s\" is a claim about an ungraded card" % g["text"])
            elif g["kind"] == "grader-only":
                bits.append("%s named, no grade" % g["grader"])
            elif g["kind"] == "cert":
                bits.append("cert number %s" % g["cert"])
            elif g["kind"] == "raw":
                bits.append("raw (\"%s\")" % g["text"])
        out.append("  grade      : " + "; ".join(bits))
    else:
        out.append("  grade      : none")
    if h["variants"]:
        out.append("  version    : " + ", ".join(
            "%s (\"%s\")" % (v["label"], v["text"]) for v in h["variants"].values()))
    else:
        out.append("  version    : no version word")
    if h["rarity"]:
        out.append("  rarity     : " + ", ".join(
            "%s (\"%s\")" % (r["label"], r["text"]) for r in h["rarity"]))
    if h["events"]:
        out.append("  event      : " + ", ".join(
            "%s (\"%s\")" % kv for kv in h["events"].items()))
    if h["sets"]:
        out.append("  set        : " + ", ".join(
            "%s = %s (\"%s\")" % (k, v["name"], v["text"]) for k, v in h["sets"].items()))
    if h["collections"]:
        out.append("  collection : " + ", ".join(
            "%s = %s (\"%s\")" % (slug, v["name"], v["text"])
            for slug, v in h["collections"].items()))
    elif h["carddass_word"]:
        out.append("  collection : \"%s\" = a Bandai Carddass product, no series named"
                   % h["carddass_word"])
    for g in res["groups"]:
        out.append("")
        title = "Candidates for %s" % g["code"] if g["code"] else "Candidates by name only"
        shown = len(g["candidates"])
        if g["total_candidates"] > shown:
            title += " (best %d of %d)" % (shown, g["total_candidates"])
        out.append(title)
        for d in g["candidates"]:
            why = "; ".join(d["why"]) or "code only"
            if d["flags"]:
                why += ". Against: " + "; ".join(d["flags"])
            block = _card_lines(d, num=d["rank"], extra=why, compact=True)
            where = "%s > %s (%s)" % (d.get("line_name") or d["line"],
                                      d.get("set_name") or d["set"], d["set"])
            block.insert(1, " " * len("  [%d] " % d["rank"]) + where)
            out.extend(block)
        c = g["confidence"]
        out.extend(_wrap("Confidence: ", "card %s, version %s. %s"
                         % (c["card"].upper(), c["version"].upper(), c["note"])))
    if not res["groups"]:
        out.append("")
        out.append("Confidence: card NONE. " + res["confidence"]["note"])
    out.append("")
    out.append("Still unknown")
    for u in res["unknown"]:
        out.extend(_wrap("  - ", u))
    out.extend(_wrap("Next: ", res["next"]))
    out.append(_index_line(res["index"]))
    return out


# --------------------------------------------------------------------------
# Sets, lines, stats
# --------------------------------------------------------------------------

def _set_row(ix, key, lang):
    v = ix.sets.get(key) or {}
    return OrderedDict([
        ("set", key), ("name", v.get("name")), ("kind", v.get("kind")),
        ("year", v.get("y")), ("month", v.get("m")),
        ("cards", len(ix.by_set.get(key, ()))), ("url", ix.set_url(key, lang))])


def _line_view(ix, line, lang):
    info = ix.lines.get(line) or {}
    sets = [_set_row(ix, k, lang) for k in ix.sets if k.split("/", 1)[0] == line]
    res = OrderedDict()
    res["kind"] = "line"
    res["line"] = line
    res["name"] = info.get("name")
    res["era"] = info.get("era")
    res["publisher"] = info.get("publisher")
    res["url"] = ix.line_url(line, lang)
    res["cards"] = sum(s["cards"] for s in sets)
    res["sets"] = sets
    res["index"] = _index_stamp(ix)
    return res


def set_view(ix, text, limit=40, lang="en"):
    """A set (count by rarity and its cards), or the sets of a line."""
    t = nfkc(text).strip()
    key = norm_code(t)
    if not key:
        raise ToolError("Give a set as <line>/<set> (optcg/op-05) or a line (hyper-battle).")
    is_path = "/" in t.strip("/")
    if not is_path:
        for slug, info in ix.lines.items():
            if norm_code(slug) == key or norm_code(info.get("name") or "") == key:
                return _line_view(ix, slug, lang)
    keys = ix.resolve_sets(t)
    if len(keys) > 1:
        res = OrderedDict()
        res["kind"] = "choices"
        res["query"] = text
        res["sets"] = [_set_row(ix, k, lang) for k in keys]
        res["index"] = _index_stamp(ix)
        return res
    if not keys:
        if not is_path:
            try:
                return _line_view(ix, ix.resolve_line(t), lang)
            except ToolError:
                pass
        raise ToolError("No set or line fits \"%s\". Write it as <line>/<set>, for example "
                        "optcg/op-05 or hyper-battle/promos. \"stats --lines\" lists the lines."
                        % text)
    skey = keys[0]
    def guest(c):
        # a print of a card whose base sits in another set goes after the set's own cards
        vo = ix.version_of(c)
        return 1 if vo and ix.by_path[vo]["s"] != skey else 0

    cards = sorted(ix.by_set.get(skey, ()),
                   key=lambda c: (guest(c), natural_key(norm_code(c["c"])),
                                  natural_key(c["g"])))
    line = skey.split("/", 1)[0]
    linfo = ix.lines.get(line) or {}
    sinfo = ix.sets.get(skey) or {}
    by_rarity = Counter(c.get("r") or "(rarity not recorded)" for c in cards)
    base = sum(1 for c in cards if ix.is_base(c))
    limit = int(limit)
    shown = cards if limit <= 0 else cards[:limit]
    res = OrderedDict()
    res["kind"] = "set"
    res["set"] = skey
    res["name"] = sinfo.get("name")
    res["set_kind"] = sinfo.get("kind")
    res["year"] = sinfo.get("y")
    res["month"] = sinfo.get("m")
    res["line"] = line
    res["line_name"] = linfo.get("name")
    res["era"] = linfo.get("era")
    res["publisher"] = linfo.get("publisher")
    res["url"] = ix.set_url(skey, lang)
    res["counts"] = OrderedDict([("cards", len(cards)), ("base", base),
                                 ("versions_of_other_cards", len(cards) - base),
                                 ("shown", len(shown))])
    res["by_rarity"] = OrderedDict(sorted(by_rarity.items(), key=lambda kv: (-kv[1], kv[0])))
    res["cards"] = [ix.describe(c, lang) for c in shown]
    res["index"] = _index_stamp(ix)
    return res


def render_set(ix, res):
    out = []
    if res["kind"] == "choices":
        out.append("\"%s\" fits %d sets. Pick one and run: set <line>/<set>"
                   % (res["query"], len(res["sets"])))
        for s in res["sets"]:
            when = _ym(s["year"], s["month"])
            out.append("  %-44s %s | %s%s | %d cards" % (
                s["set"], s["name"], s["kind"] or "", ", " + when if when else "", s["cards"]))
        out.append(_index_line(res["index"]))
        return out
    if res["kind"] == "line":
        out.append("%s (%s) | %s%s | %d sets, %d cards" % (
            res["name"], res["line"], res["era"],
            ", " + res["publisher"] if res.get("publisher") else "",
            len(res["sets"]), res["cards"]))
        out.append(res["url"])
        out.append("")
        for s in res["sets"]:
            when = _ym(s["year"], s["month"]) or "no date"
            out.append("  %-44s %s | %s, %s | %d cards" % (
                s["set"], s["name"], s["kind"] or "kind not recorded", when, s["cards"]))
        out.append("")
        out.append("List one with: set <line>/<set>")
        out.append(_index_line(res["index"]))
        return out
    n = res["counts"]
    when = _ym(res["year"], res["month"])
    out.append("%s > %s (%s)" % (res["line_name"] or res["line"], res["name"], res["set"]))
    out.append("%s%s | %s | %d cards: %d base, %d versions of other cards" % (
        res["era"], ", " + res["publisher"] if res.get("publisher") else "",
        ", ".join(x for x in (res["set_kind"], "released " + when if when else None) if x)
        or "no date recorded",
        n["cards"], n["base"], n["versions_of_other_cards"]))
    out.append(res["url"])
    out.append("")
    out.append("Count by rarity")
    for label, count in res["by_rarity"].items():
        out.append("  %4d  %s" % (count, label))
    out.append("")
    out.append("Cards (%d of %d)" % (n["shown"], n["cards"]))
    for d in res["cards"]:
        bits = [d["code"]]
        if d["slug"].lower() != d["code"].lower():
            bits.append(d["slug"])
        bits.append(_name_bits(d))
        bits.append(d.get("rarity") or "rarity not recorded")
        if d.get("version_of"):
            bits.append(_version_tag(d))
        out.append("  " + " | ".join(bits))
    if n["shown"] < n["cards"]:
        out.append("  ... %d more: add --limit 0 to list them all" % (n["cards"] - n["shown"]))
    out.append("")
    out.append(_index_line(res["index"]))
    return out


def stats_view(ix, all_lines=False):
    era_cards = Counter(ix.era(c) for c in ix.cards)
    shared = sum(1 for v in ix.by_norm.values() if len(v) > 1)
    across = sum(1 for v in ix.by_norm.values() if len(set(ix.line_of(c) for c in v)) > 1)
    most = sorted(ix.by_norm.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5]
    modern_codes = [v for v in ix.by_norm.values() if ix.era(v[0]) == "modern"]
    kinds = Counter((ix.sets.get(c["s"]) or {}).get("kind") or "(none)" for c in ix.cards)
    lines = []
    per_line = Counter(ix.line_of(c) for c in ix.cards)
    for slug, info in ix.lines.items():
        years = [v.get("y") for k, v in ix.sets.items()
                 if k.split("/", 1)[0] == slug and v.get("y")]
        years += [c["y"] for c in ix.cards if c.get("y") and ix.line_of(c) == slug]
        lines.append(OrderedDict([
            ("line", slug), ("name", info.get("name")), ("era", info.get("era")),
            ("publisher", info.get("publisher")),
            ("sets", sum(1 for k in ix.sets if k.split("/", 1)[0] == slug)),
            ("cards", per_line.get(slug, 0)),
            ("first_year", min(years) if years else None),
            ("last_year", max(years) if years else None)]))
    lines.sort(key=lambda l: (-l["cards"], l["line"]))
    res = OrderedDict()
    res["index"] = _index_stamp(ix)
    res["index"]["path"] = str(ix.path).replace("\\", "/") if ix.path else None
    res["counts"] = OrderedDict([
        ("cards", len(ix.cards)), ("sets", len(ix.sets)), ("lines", len(ix.lines)),
        ("modern_cards", era_cards.get("modern", 0)),
        ("vintage_cards", era_cards.get("vintage", 0)),
        ("with_japanese_name", sum(1 for c in ix.cards if c.get("ja"))),
        ("with_distribution_text", sum(1 for c in ix.cards if c.get("d")))])
    res["codes"] = OrderedDict([
        ("distinct", len(ix.by_norm)),
        ("carried_by_several_cards", shared),
        ("shared_across_collections", across),
        ("modern_codes", len(modern_codes)),
        ("modern_codes_with_several_versions", sum(1 for v in modern_codes if len(v) > 1)),
        ("most_cards_on_one_code", [OrderedDict([("code", v[0]["c"]), ("cards", len(v))])
                                    for _, v in most])])
    res["cards_by_set_kind"] = OrderedDict(kinds.most_common())
    res["lines_shown"] = len(lines) if all_lines else min(10, len(lines))
    res["lines"] = lines if all_lines else lines[:10]
    return res


def render_stats(ix, res):
    out = []
    i, n, c = res["index"], res["counts"], res["codes"]
    out.append("%s (%s), generated %s" % (i["name"], i["source"], i["generated"] or "date unknown"))
    out.append("File: %s" % i.get("path"))
    out.append("")
    out.append("%d cards, %d sets, %d lines" % (n["cards"], n["sets"], n["lines"]))
    out.append("  modern  : %d cards (One Piece Card Game from 2022, Japanese release)"
               % n["modern_cards"])
    out.append("  vintage : %d cards (1999-2023)" % n["vintage_cards"])
    out.append("  %d cards have a Japanese name, %d have a distribution text"
               % (n["with_japanese_name"], n["with_distribution_text"]))
    out.append("")
    out.append("Codes: %d distinct. %d are carried by several cards, %d are shared across "
               "collections." % (c["distinct"], c["carried_by_several_cards"],
                                 c["shared_across_collections"]))
    out.append("Modern: %d codes, %d of them with several versions."
               % (c["modern_codes"], c["modern_codes_with_several_versions"]))
    out.append("Most cards on one code: " + ", ".join(
        "%s (%d)" % (x["code"], x["cards"]) for x in c["most_cards_on_one_code"]))
    out.append("")
    out.append("Cards by kind of set: " + ", ".join(
        "%s %d" % kv for kv in res["cards_by_set_kind"].items()))
    out.append("")
    out.append("Lines (%d of %d, by number of cards)" % (res["lines_shown"], n["lines"]))
    for l in res["lines"]:
        span = ""
        if l["first_year"]:
            span = ", %s" % l["first_year"] if l["first_year"] == l["last_year"] \
                else ", %s-%s" % (l["first_year"], l["last_year"])
        out.append("  %-28s %-42s %s%s | %d sets, %d cards" % (
            l["line"], l["name"], l["era"], span, l["sets"], l["cards"]))
    if res["lines_shown"] < n["lines"]:
        out.append("  ... add --lines to list all %d" % n["lines"])
    return out


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="machine output (JSON) instead of text")
    common.add_argument("--lang", choices=LANGS, default=argparse.SUPPRESS,
                        help="language of the Bountypedia links (default en)")
    common.add_argument("--index", metavar="FILE", default=argparse.SUPPRESS,
                        help="path of cards-index.json (default: the folder named by "
                             "BOUNTY_DATA_DIR when it is set, else the data/ folder of this "
                             "skill, then ~/.cache/bounty-skill/)")

    p = argparse.ArgumentParser(
        prog="cardid.py", parents=[common],
        description="Settle which exact ONE PIECE CARD GAME card and version this is, "
                    "before any price. Offline, on the Bountypedia card index. Unofficial.",
        epilog="Examples: cardid.py code OP05-119 | cardid.py search \"shanks\" --era modern | "
               "cardid.py parse \"One Piece OP05-119 Luffy SEC Manga PSA 10 Japanese\" | "
               "cardid.py parse --file listing.txt | "
               "cardid.py set optcg/op-05 | cardid.py stats")
    p.add_argument("--version", action="version", version="cardid.py " + VERSION)
    sub = p.add_subparsers(dest="command", metavar="command")

    c = sub.add_parser("code", parents=[common],
                       help="every version of a card code, grouped by set",
                       description="Tolerant code lookup. Case, spaces, dashes, dots and "
                                   "underscores do not count: OP05-119, op05119, \"c a2\". A "
                                   "Bountypedia URL, a line/set/slug path or a code with a "
                                   "suffix (OP05-119_p1) selects one version.")
    c.add_argument("code", nargs="+", help="the code as typed or read on the card")
    c.add_argument("--era", choices=ERAS, help="keep one era")
    c.add_argument("--line", help="keep one collection (line slug, for example hyper-battle)")
    c.add_argument("--set", dest="set_key", help="keep one set (<line>/<set>)")

    s = sub.add_parser("search", parents=[common],
                       help="name, Japanese name or title search",
                       description="Every word must match (name, Japanese name, title; code "
                                   "and set name as a last resort). Exact names first. "
                                   "Without --era the limit is shared between modern and "
                                   "vintage, modern listed first.")
    s.add_argument("text", nargs="+", help="words to look for")
    s.add_argument("--era", choices=ERAS, help="keep one era")
    s.add_argument("--line", help="keep one collection (line slug)")
    s.add_argument("--limit", type=int, default=20, help="rows shown (default 20)")
    s.add_argument("--all-versions", action="store_true",
                   help="one row per version instead of one row per card")

    a = sub.add_parser("parse", parents=[common],
                       help="read a marketplace listing title",
                       description="Extract codes and hints (language, grade, version, "
                                   "collection) from messy English or Japanese text and "
                                   "rank the cards that fit. Text from the arguments, from "
                                   "--file, or from standard input when the text is \"-\".")
    a.add_argument("text", nargs="*",
                   help="the listing title or text (\"-\" reads standard input as UTF-8)")
    a.add_argument("--file", metavar="PATH",
                   help="read the text from a UTF-8 file. Use it for long or Japanese text, "
                        "and in PowerShell or cmd, which have no \"<\" to feed a file")
    a.add_argument("--era", choices=ERAS, help="keep one era")
    a.add_argument("--line", help="the collection, when the user already knows it")
    a.add_argument("--limit", type=int, default=10, help="candidates shown per code (default 10)")

    t = sub.add_parser("set", parents=[common],
                       help="list a set (count by rarity), or the sets of a line",
                       description="set optcg/op-05 lists the set. set hyper-battle lists the "
                                   "sets of that line.")
    t.add_argument("target", nargs="+", help="<line>/<set>, a set slug, or a line slug")
    t.add_argument("--limit", type=int, default=40,
                   help="cards listed (default 40, 0 = all)")

    st = sub.add_parser("stats", parents=[common], help="what the index holds")
    st.add_argument("--lines", action="store_true", help="list every line")
    return p


def _read_stdin():
    """Standard input read as bytes and decoded as UTF-8, never through the
    console code page (which turns Japanese text into question marks)."""
    stream = sys.stdin
    try:
        if stream is None or stream.isatty():
            raise ToolError("Give the listing text, or write it to a UTF-8 file and use "
                            "--file <path>.")
    except (AttributeError, ValueError):
        raise ToolError("Standard input cannot be read here. Write the text to a UTF-8 file "
                        "and use --file <path>.")
    try:
        data = stream.buffer.read() if hasattr(stream, "buffer") else stream.read()
    except (OSError, ValueError) as exc:
        raise ToolError("Cannot read standard input (%s). Write the text to a UTF-8 file and "
                        "use --file <path>." % exc)
    if isinstance(data, bytes):
        data = data.decode("utf-8-sig", "replace")
    return data


def _read_file(name):
    """The text of a UTF-8 file (a byte order mark is allowed)."""
    path = _user_path(name)
    try:
        with open(str(path), "rb") as fh:
            data = fh.read()
    except OSError as exc:
        reason = exc.strerror or exc.__class__.__name__
        raise ToolError("Cannot read the file %s: %s." % (name, reason))
    try:
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            # Windows PowerShell 5.1 writes "text > file" as UTF-16 with a byte order mark
            return data.decode("utf-16")
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ToolError("The file %s is not UTF-8 text. Save it as UTF-8 and run the "
                        "command again." % name)


def _read_text(args):
    words = list(args.text or [])
    name = getattr(args, "file", None)
    if name is not None:
        if words:
            raise ToolError("Give the listing text or --file, not both.")
        if name == "-":
            return _read_stdin()
        if not name.strip():
            raise ToolError("--file needs the path of a UTF-8 text file.")
        return _read_file(name)
    if not words or words == ["-"]:
        return _read_stdin()
    return " ".join(words)


def run(argv=None):
    """Run one command. Returns (exit code, text or JSON string)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        return EXIT_ERROR, parser.format_help().rstrip()
    lang = getattr(args, "lang", None) or os.environ.get("BOUNTY_LANG") or "en"
    if lang not in LANGS:
        lang = "en"
    as_json = getattr(args, "json", False)
    ix = load_index(getattr(args, "index", None))

    if args.command == "code":
        line = ix.resolve_line(args.line) if args.line else None
        set_key = None
        if args.set_key:
            keys = ix.resolve_sets(args.set_key)
            if len(keys) != 1:
                raise ToolError("--set \"%s\" fits %d sets: write it as <line>/<set>."
                                % (args.set_key, len(keys)))
            set_key = keys[0]
        res = lookup_code(ix, " ".join(args.code), era=args.era, line=line,
                          set_key=set_key, lang=lang)
        code = EXIT_OK if res["found"] else EXIT_NOT_FOUND
        lines = render_code(ix, res)
    elif args.command == "search":
        line = ix.resolve_line(args.line) if args.line else None
        res = search_cards(ix, " ".join(args.text), era=args.era, line=line,
                           limit=args.limit, all_versions=args.all_versions, lang=lang)
        code = EXIT_OK if res["results"] else EXIT_NOT_FOUND
        lines = render_search(ix, res)
    elif args.command == "parse":
        line = ix.resolve_line(args.line) if args.line else None
        res = parse_listing(ix, _read_text(args), limit=args.limit, lang=lang,
                            era=args.era, line=line)
        code = EXIT_OK if res["groups"] else EXIT_NOT_FOUND
        lines = render_parse(ix, res)
    elif args.command == "set":
        res = set_view(ix, " ".join(args.target), limit=args.limit, lang=lang)
        code = EXIT_OK
        lines = render_set(ix, res)
    else:
        res = stats_view(ix, all_lines=args.lines)
        code = EXIT_OK
        lines = render_stats(ix, res)
    if as_json:
        return code, json.dumps(res, ensure_ascii=False, indent=2)
    return code, "\n".join(lines)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        code, text = run(argv)
    except ToolError as exc:
        _say_error(str(exc))
        return EXIT_ERROR
    except KeyboardInterrupt:
        _say_error("stopped.")
        return EXIT_ERROR
    except Exception as exc:        # never end in a traceback: one plain line instead
        _say_error("unexpected failure (%s: %s). Nothing was assumed. Run the command again; "
                   "if it fails the same way, report it." % (exc.__class__.__name__, exc))
        return EXIT_ERROR
    try:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
    except (OSError, ValueError):
        return EXIT_ERROR           # the reader closed the pipe
    return code


def _say_error(text):
    try:
        sys.stderr.write("error: %s\n" % text)
    except (OSError, ValueError):
        pass


if __name__ == "__main__":
    sys.exit(main())
