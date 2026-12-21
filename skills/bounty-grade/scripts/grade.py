#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bounty-grade / grade.py : grade it or sell it raw.

Part of "The Bounty skill" by Bountypedia (https://bountypedia.com), an
unofficial pack of agent skills for the ONE PIECE CARD GAME (OPTCG).
License: MIT. Python 3.8+, standard library only. This tool makes no network
request at all: prices and gem rates come from the user, fees and centering
limits come from the dated tables in ../references/. It converts no currency:
every amount must be in the grader's currency (USD, or JPY for ARS), or the
grading fee must be given with --fee in the currency of the prices.

COMMANDS
  ev         expected value of grading versus selling raw now, with a verdict
  breakeven  the gem rate (chance of a 10) that grading needs
  centering  centering ratios from four border measurements, and the highest
             grade each grader's published limits allow
  tiers      grading tiers, declared-value caps, dates, sources, stale warning
  pop        gem rate and grade split from a population report row

FORMULAS (all money in Decimal)
  selling fee(v)   = v x rate                      (flat), or with --sell-fee-over T R:
                     min(v, T) x rate + max(v - T, 0) x R
  grading fee(v)   = price of the tier you chose, or, when the card's value is
                     above that tier's cap, the price of the cheapest tier on
                     file whose cap covers max(v, declared value)
  keep(grade)      = v - selling fee(v) - grading fee(v) - shipping
  EV(grading)      = sum over grades of chance x keep(grade)
  raw now          = raw - raw x raw fee rate
  difference       = EV(grading) - raw now
  break-even 10    = (raw now - N) / (keep(10) - N), where N is the average
                     keep of the non-10 outcomes in the proportions you gave
  lock-up          = turnaround (upper estimate, business days x 7/5)
                     + transit days, in months of 30.44 days

VERDICT RULE
  band = margin x raw now (margin 10% unless --margin)
  "grade"             difference >= band, and your chance of a 10 is at least
                      10 points above the break-even chance
  "sell raw"          difference <= -band, or even a certain 10 loses
  "too close to call" anything else. A tie goes to selling raw: that money
                      is certain and immediate.

CARD INDEX (read only, for the version list)
  $BOUNTY_DATA_DIR/cards-index.json, else the copy that ships with the bounty
  skill (<script>/../../bounty/data/cards-index.json), else
  ~/.cache/bounty-skill/cards-index.json, looked at only when the copy next to
  the script is missing and a home folder exists. Without an index the run
  goes on and says the version list was skipped.

EXIT CODES
  0 done, 2 a refused input or a missing reference table (one line),
  1 an unexpected failure (one plain line, no traceback). Output is UTF-8.

Nothing here is a promise. Only the grading company grades. Not financial
advice.
"""
from __future__ import print_function

import argparse
import datetime
import json
import math
import os
import re
import sys
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_UP
from pathlib import Path

VERSION = "0.1"
HERE = Path(__file__).resolve().parent
REF_DIR = HERE.parent / "references"

ZERO_DECIMAL_CURRENCIES = ("JPY", "KRW")
ZERO = Decimal("0")
ONE = Decimal("1")
HUNDRED = Decimal("100")
CENT = Decimal("0.01")

DEFAULT_SELL_FEE = Decimal("0.1325")
DEFAULT_SELL_FEE_NOTE = (
    "default: eBay US final value fee on trading card singles, 13.25% of the "
    "sale up to 7,500 USD per item and 2.35% above (checked 2026-12-21, "
    "https://export.ebay.com/en/resources/seller-news/releases-archive/"
    "2025-january-seller-update/fees-and-financials/). Replace with your venue's rate"
)
DEFAULT_SHIP = Decimal("25")
DEFAULT_SHIP_NOTE = (
    "default: rough figure for one card, tracked and insured to the grader "
    "and back. Replace with your own quote, or the parcel cost divided by the "
    "number of cards"
)
DEFAULT_TRANSIT_DAYS = 14
DEFAULT_MARGIN = Decimal("0.10")
CUSHION = Decimal("0.10")
DAYS_PER_MONTH = Decimal("30.44")
THIN_SAMPLE = 3
PRICE_STALE_DAYS = 30
# words in --raw-source / --graded-source that point to asking prices, not sales
# (the last two are Japanese: "on sale now" as written on Mercari and shop pages)
ASKING_WORDS = ("asking", "ask price", "active listing", "for sale", "unsold", "buy it now",
                "list price", "listed price", "\u51fa\u54c1\u4e2d", "\u8ca9\u58f2\u4e2d")
WIDE_GAP_10 = Decimal("5")
WIDE_GAP_9 = Decimal("2")
GRADER_ORDER = ("psa", "cgc", "bgs", "tag", "ars")

DISCLAIMER = (
    "Estimate from the numbers above, not advice and not a promise. Only the "
    "grading company grades. Most cards do not clear the grading fee, and a "
    "population that grows fast pulls the graded premium down."
)


class GradeError(Exception):
    """Input or reference-data problem, shown to the user in one line."""


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------

GROUPED_NUMBER = re.compile(r"^[+-]?\d{1,3}(,\d{3})+(\.\d+)?$")


def dec(text, what):
    """Parse a money amount or a plain number into Decimal.

    A comma is accepted only as a thousands separator (1,250 or 1,250.50).
    '12,50' and '1.250,50' are refused: read as 1250 and 1.25 they would be
    wrong by a factor of 100 or 1,000 without a word.
    """
    s = str(text).strip().replace("_", "").replace("$", "")
    if "," in s:
        if not GROUPED_NUMBER.match(s):
            raise GradeError("%s: '%s' is ambiguous. Write the decimal point as a dot and "
                             "leave out the thousands separator, e.g. 1250.50" % (what, text))
        s = s.replace(",", "")
    try:
        v = Decimal(s)
    except (InvalidOperation, ValueError):
        raise GradeError("%s: '%s' is not a number" % (what, text))
    if not v.is_finite():
        raise GradeError("%s: '%s' is not a finite number" % (what, text))
    return v


def prob(text, what):
    """Parse a chance. Accepts 0.55, 55% or 55 (a value above 1 is a percent)."""
    s = str(text).strip()
    is_pct = s.endswith("%")
    v = dec(s.rstrip("%"), what)
    if is_pct or v > ONE:
        v = v / HUNDRED
    if v < ZERO or v > ONE:
        raise GradeError("%s: a chance must be between 0 and 1 (or 0%% and 100%%)" % what)
    return v


def rate(text, what):
    """Parse a fee rate. Accepts 0.1325 or 13.25 (a value above 1 is a percent)."""
    v = dec(str(text).strip().rstrip("%"), what)
    if str(text).strip().endswith("%") or v > ONE:
        v = v / HUNDRED
    if v < ZERO or v >= ONE:
        raise GradeError("%s must be between 0 and 1 (0.1325 = 13.25%%)" % what)
    return v


def places(cur):
    return 0 if cur in ZERO_DECIMAL_CURRENCIES else 2


def q_money(x, cur):
    return x.quantize(ONE.scaleb(-places(cur)), rounding=ROUND_HALF_UP)


def fmt_num(x, cur, sign=False):
    """Money without the currency code, for table cells."""
    q = q_money(x, cur)
    body = "{:,.{p}f}".format(abs(q), p=places(cur))
    prefix = "-" if q < 0 else ("+" if sign else "")
    return prefix + body


def fmt_money(x, cur, sign=False):
    return "%s %s" % (fmt_num(x, cur, sign), cur)


def fmt_pct(x, digits=1, sign=False):
    q = (x * HUNDRED).quantize(ONE.scaleb(-digits), rounding=ROUND_HALF_UP)
    prefix = "+" if (sign and q > 0) else ""
    return "%s%s%%" % (prefix, "{:,.{p}f}".format(q, p=digits))


def num_text(d):
    """A Decimal without trailing zeros: 55 -> '55', 62.5 -> '62.5'."""
    d = Decimal(str(d))
    if d == d.to_integral_value():
        return "{:f}".format(d.quantize(ONE))
    return "{:f}".format(d.normalize())


def fmt_rate(x):
    """A fee rate such as 0.1325 -> '13.25%'."""
    return num_text((x * HUNDRED).quantize(CENT, rounding=ROUND_HALF_UP)) + "%"


def table(rows, right=()):
    """Plain text table. rows = list of lists of str. right = right-aligned columns."""
    if not rows:
        return []
    widths = [0] * max(len(r) for r in rows)
    for r in rows:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], len(cell))
    out = []
    for r in rows:
        cells = []
        for i, cell in enumerate(r):
            cells.append(cell.rjust(widths[i]) if i in right else cell.ljust(widths[i]))
        out.append(("  " + "  ".join(cells)).rstrip())
    return out


def parse_date(text):
    try:
        return datetime.date(*[int(p) for p in str(text).split("-")])
    except (ValueError, TypeError):
        return None


def get_today(args):
    text = getattr(args, "today", None) or os.environ.get("BOUNTY_TODAY")
    if not text:
        return datetime.date.today()
    d = parse_date(text)
    if d is None:
        raise GradeError("--today must look like 2026-12-21")
    return d


def jsonable(obj):
    if isinstance(obj, Decimal):
        return "{:f}".format(obj)
    if isinstance(obj, dict):
        return dict((str(k), jsonable(v)) for k, v in obj.items())
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (datetime.date, Path)):
        return str(obj)
    return obj


# --------------------------------------------------------------------------
# reference tables
# --------------------------------------------------------------------------

def refs_dir(args):
    d = getattr(args, "refs", None) or os.environ.get("BOUNTY_GRADE_REFS")
    return Path(d) if d else REF_DIR


def load_ref(args, name):
    path = refs_dir(args) / name
    if not path.is_file():
        raise GradeError(
            "reference file not found: %s (it ships with the skill in "
            "skills/bounty-grade/references/)" % path.as_posix())
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as exc:
        raise GradeError("reference file %s is not valid JSON: %s" % (path.as_posix(), exc))
    except OSError as exc:
        raise GradeError("reference file %s cannot be read: %s" % (path.as_posix(), exc))


def get_grader(data, gid):
    graders = data.get("graders", {})
    key = str(gid).strip().lower()
    if key in graders:
        return key, graders[key]
    for k, g in graders.items():
        if str(g.get("name", "")).lower() == key:
            return k, g
    raise GradeError("unknown grader '%s'. On file: %s" % (gid, ", ".join(sorted(graders))))


def get_tier(grader, tid):
    key = str(tid).strip().lower().replace(" ", "-").replace("_", "-")
    for t in grader.get("tiers", []):
        if t["id"].lower() == key or t["name"].lower().replace(" ", "-") == key:
            return t
    raise GradeError("unknown tier '%s' for %s. On file: %s" % (
        tid, grader.get("name", "?"), ", ".join(t["id"] for t in grader.get("tiers", []))))


def tier_price(t):
    return dec(t["price"], "tier price")


def tier_cap(t):
    return None if t.get("max_value") in (None, "") else dec(t["max_value"], "tier cap")


def tier_restricted(t):
    """True when the tier needs a membership or a minimum number of cards.

    Such a tier is never picked automatically and never used for an upcharge.
    """
    return bool(t.get("membership")) or int(t.get("min_cards") or 1) > 1


def tier_age(t, today, fallback_checked=None):
    checked = parse_date(t.get("checked") or fallback_checked)
    if checked is None:
        return None
    return (today - checked).days


def stale_line(checked, today, limit, what):
    d = parse_date(checked)
    if d is None:
        return "%s has no check date. Read the source before relying on it." % what
    age = (today - d).days
    if age > limit:
        return ("STALE: %s was checked on %s, %d days ago (limit %d days). Read the "
                "grader's page again before relying on it." % (what, checked, age, limit))
    return None


def required_tier(grader, value):
    """Cheapest tier whose cap covers `value`.

    Returns a dict: tier (cheapest tier open to anyone, or None), restricted
    (cheaper tiers that also cover it but need a membership or a minimum
    order), top (the tier with the highest cap), has_caps.
    """
    capped = [t for t in grader.get("tiers", []) if tier_cap(t) is not None]
    if not capped:
        return {"tier": None, "restricted": [], "top": None, "has_caps": False}
    top = max(capped, key=lambda t: (tier_cap(t), -tier_price(t)))
    covering = [t for t in capped if tier_cap(t) >= value]
    open_ = sorted([t for t in covering if not tier_restricted(t)],
                   key=lambda t: (tier_price(t), tier_cap(t)))
    best = open_[0] if open_ else None
    restricted = sorted(
        [t for t in covering if tier_restricted(t)
         and (best is None or tier_price(t) < tier_price(best))],
        key=tier_price)
    return {"tier": best, "restricted": restricted, "top": top, "has_caps": True}


def fee_for_value(grader, base, value):
    """Grading fee billed for a card worth `value`, submitted at tier `base`.

    Returns (fee, tier_used, flag). flag is one of:
      base            the chosen tier covers the value
      upcharge        a higher tier is needed; its price is billed
      above-all-caps  the value is above every cap on file; the highest tier's
                      price is used as a floor
      cap-unknown     the chosen tier has no cap on file; no check possible
    """
    base_price = tier_price(base)
    cap = tier_cap(base)
    if cap is None:
        return base_price, base, "cap-unknown"
    if value <= cap:
        return base_price, base, "base"
    candidates = [t for t in grader.get("tiers", [])
                  if tier_cap(t) is not None and tier_cap(t) >= value
                  and not tier_restricted(t) and tier_price(t) >= base_price]
    if candidates:
        t = min(candidates, key=lambda x: (tier_price(x), tier_cap(x)))
        return tier_price(t), t, "upcharge"
    capped = [t for t in grader.get("tiers", []) if tier_cap(t) is not None]
    top = max(capped, key=lambda t: (tier_cap(t), -tier_price(t)))
    return max(tier_price(top), base_price), top, "above-all-caps"


def turnaround_text(t):
    days = t.get("turnaround_business_days")
    if not days:
        return "turnaround not on file"
    lo, hi = days[0], days[-1]
    if lo == hi:
        return "about %d business days" % lo
    return "%d to %d business days" % (lo, hi)


def lockup_months(tier, transit_days):
    """Months from posting the card to holding the slab (upper estimate)."""
    days = tier.get("turnaround_business_days") if tier else None
    if not days:
        return None
    calendar = Decimal(days[-1]) * Decimal(7) / Decimal(5) + Decimal(transit_days)
    return calendar / DAYS_PER_MONTH


# --------------------------------------------------------------------------
# money model
# --------------------------------------------------------------------------

def sale_fee(amount, fee_rate, over=None):
    """Selling fee on a sale of `amount`. over = (threshold, rate above it)."""
    if amount <= 0:
        return ZERO
    if over is None or amount <= over[0]:
        return amount * fee_rate
    return over[0] * fee_rate + (amount - over[0]) * over[1]


def gross_for_net(net, fee_rate, over=None):
    """Sale price whose after-fee amount equals `net` (inverse of sale_fee)."""
    if net <= 0:
        return ZERO
    gross = net / (ONE - fee_rate)
    if over is None or gross <= over[0]:
        return gross
    return over[0] + (net - over[0] * (ONE - fee_rate)) / (ONE - over[1])


class Model(object):
    """One grade-or-sell decision. Pure arithmetic, no input or output.

    outcomes is a list of dicts with key, label, p (chance) and v (sale
    price). The first outcome is the 10. fee_fn maps a graded value to
    (grading fee, tier or None, flag).
    """

    def __init__(self, raw, outcomes, fee_fn, sell_rate, ship,
                 sell_over=None, raw_rate=None, raw_over=None):
        self.raw = raw
        self.outcomes = outcomes
        self.fee_fn = fee_fn
        self.sell_rate = sell_rate
        self.sell_over = sell_over
        self.raw_rate = sell_rate if raw_rate is None else raw_rate
        self.raw_over = raw_over
        self.ship = ship

    def raw_net(self):
        return self.raw - sale_fee(self.raw, self.raw_rate, self.raw_over)

    def keep(self, value):
        fee, tier, flag = self.fee_fn(value)
        sf = sale_fee(value, self.sell_rate, self.sell_over)
        return {"sell_fee": sf, "grading_fee": fee, "tier": tier, "flag": flag,
                "net": value - sf - fee - self.ship}

    def rows(self, scale=ONE):
        out = []
        for o in self.outcomes:
            row = dict(o)
            row["v"] = o["v"] * scale
            row.update(self.keep(row["v"]))
            out.append(row)
        return out

    def ev(self, probs=None, scale=ONE):
        total = ZERO
        for i, row in enumerate(self.rows(scale)):
            p = row["p"] if probs is None else probs[i]
            total += p * row["net"]
        return total

    def edge(self, probs=None, scale=ONE):
        return self.ev(probs, scale) - self.raw_net()

    def probs_with_p10(self, p10):
        """Chances with a new chance of a 10; the misses keep their proportions."""
        rest = [o["p"] for o in self.outcomes[1:]]
        rest_sum = sum(rest, ZERO)
        if rest_sum <= 0:
            shares = [ONE] + [ZERO] * (len(rest) - 1)
        else:
            shares = [r / rest_sum for r in rest]
        return [p10] + [s * (ONE - p10) for s in shares]

    def breakeven_p10(self):
        """Chance of a 10 at which grading equals selling raw."""
        rows = self.rows()
        net10 = rows[0]["net"]
        probs = self.probs_with_p10(ZERO)
        miss = sum((probs[i] * rows[i]["net"] for i in range(1, len(rows))), ZERO)
        raw_net = self.raw_net()
        gap = net10 - miss
        base = {"p": None, "net10": net10, "miss_net": miss}
        if gap <= 0:
            base["kind"] = "always" if miss >= raw_net else "never"
            return base
        p = (raw_net - miss) / gap
        if p <= 0:
            base["kind"] = "always"
        elif p > ONE:
            base["kind"] = "never"
        else:
            base["kind"] = "solved"
            base["p"] = p
        return base

    def min_v10(self, boundaries=()):
        """Smallest price of a 10 at which grading equals selling raw.

        boundaries = the caps where the grading fee steps up.
        """
        p10 = self.outcomes[0]["p"]
        if p10 <= 0:
            return {"kind": "no-chance", "v": None}
        rows = self.rows()
        rest = sum((r["p"] * r["net"] for r in rows[1:]), ZERO)
        target = (self.raw_net() - rest) / p10      # keep(10) must reach this
        edges = [ZERO] + sorted(set(b for b in boundaries if b > 0))
        for i, lo in enumerate(edges):
            hi = edges[i + 1] if i + 1 < len(edges) else None
            probe = hi if hi is not None else lo + ONE
            fee, _tier, flag = self.fee_fn(probe)
            gross = gross_for_net(target + fee + self.ship, self.sell_rate, self.sell_over)
            if gross <= lo:
                gross = lo + CENT if lo > 0 else ZERO
            if hi is None or gross <= hi:
                if gross <= 0:
                    return {"kind": "always", "v": None}
                return {"kind": "solved", "flag": flag,
                        "v": gross.quantize(CENT, rounding=ROUND_CEILING)}
        return {"kind": "never", "v": None}

    def raw_matching_grading(self):
        """Raw sale price whose after-fee amount equals EV(grading)."""
        return gross_for_net(self.ev(), self.raw_rate, self.raw_over)

    def price_drop_tolerance(self):
        """Uniform fall of all graded prices that brings the difference to zero."""
        if self.edge() <= 0:
            return None
        step = Decimal("0.005")
        h = ZERO
        prev = ZERO
        while h < ONE:
            h += step
            if self.edge(scale=ONE - h) <= 0:
                lo, hi = prev, h
                for _ in range(20):
                    mid = (lo + hi) / 2
                    if self.edge(scale=ONE - mid) <= 0:
                        hi = mid
                    else:
                        lo = mid
                return lo
            prev = h
        return ONE


def decide(edge, raw_net, be, p10, margin=DEFAULT_MARGIN, cushion=CUSHION):
    """Verdict from the difference, the break-even chance and the margin."""
    band = margin * raw_net if raw_net > 0 else ZERO
    if be["kind"] == "never":
        return {"verdict": "sell raw", "band": band, "cushion": None,
                "reason": "even a certain 10 keeps less than selling raw now"}
    cushion_pts = None if be["p"] is None else p10 - be["p"]
    if edge < 0 and edge <= -band:
        return {"verdict": "sell raw", "band": band, "cushion": cushion_pts,
                "reason": "grading keeps less than selling raw, by more than the margin"}
    if edge > 0 and edge >= band:
        if be["kind"] == "always" or cushion_pts >= cushion:
            return {"verdict": "grade", "band": band, "cushion": cushion_pts,
                    "reason": "grading keeps more than selling raw, by more than the margin"}
        return {"verdict": "too close to call", "band": band, "cushion": cushion_pts,
                "reason": "the difference is positive but your chance of a 10 is less "
                          "than %s points above break-even" % num_text(cushion * HUNDRED)}
    return {"verdict": "too close to call", "band": band, "cushion": cushion_pts,
            "reason": "the difference is inside the margin; a tie goes to selling raw, "
                      "which is certain and immediate"}


# --------------------------------------------------------------------------
# card label and version list (read-only use of the Bountypedia index)
# --------------------------------------------------------------------------

def home_dir():
    """The user's home folder, or None where none is defined (a service, a
    container, a sandbox)."""
    try:
        return Path.home()
    except (RuntimeError, KeyError, OSError):
        return None


def index_candidates():
    """Places where cards-index.json is looked for, in order. The home folder
    is asked for only when the copy next to the script is missing, and that
    place is skipped when there is no home folder."""
    paths = []
    env = os.environ.get("BOUNTY_DATA_DIR")
    if env:
        paths.append(Path(env) / "cards-index.json")
    # <skills folder>/bounty-grade/scripts/ -> <skills folder>/bounty/data/
    beside = HERE.parent.parent / "bounty" / "data" / "cards-index.json"
    paths.append(beside)
    if beside.is_file():
        return paths
    home = home_dir()
    if home is not None:
        paths.append(home / ".cache" / "bounty-skill" / "cards-index.json")
    return paths


CODE_RE = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)+")
DATE_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")
GRADE_PREFIXES = ("PSA-", "BGS-", "CGC-", "TAG-", "ARS-")


def norm_label(label):
    """Upper case, with full-width letters and digits folded to plain ones."""
    return unicodedata.normalize("NFKC", str(label)).upper()


def code_tokens(label):
    """Everything in `label` that looks like a card code or a version slug.

    Only plain letters, digits and dashes count, so a code is found inside a
    listing title with no space around it (Japanese text, brackets, slashes).
    Dates and grade mentions such as PSA-10 are left out.
    """
    out = []
    for m in CODE_RE.finditer(norm_label(label)):
        t = m.group(0)
        if not any(ch.isdigit() for ch in t) or not 3 <= len(t) <= 16:
            continue
        if DATE_RE.match(t) or t.startswith(GRADE_PREFIXES):
            continue
        if t not in out:
            out.append(t)
    return out


def card_versions(label):
    """Look the card code of `label` up in the index. Never fails the run.

    Returns code, versions (every version on file for that code), exact (the
    one version the label names by its slug, or None), bare (the label is a
    code and nothing else) and note.
    """
    tokens = code_tokens(label)
    if not tokens:
        return {"code": None, "versions": [], "note": None, "bare": False, "exact": None}
    bare = norm_label(label).strip(" \t.:#") == tokens[0]
    path = None
    for p in index_candidates():
        if p.is_file():
            path = p
            break
    if path is None:
        return {"code": tokens[0], "versions": [], "bare": bare, "exact": None,
                "note": "Card index not found, so the version list was skipped. It ships with "
                        "the bounty skill (bounty/data/cards-index.json): install that skill "
                        "next to this one, or set BOUNTY_DATA_DIR to the folder that holds it."}
    try:
        with path.open("r", encoding="utf-8") as fh:
            idx = json.load(fh)
        cards = [c for c in idx.get("cards", []) if isinstance(c, dict)]
        sets = idx.get("sets", {}) or {}
    except (OSError, ValueError, AttributeError):
        return {"code": tokens[0], "versions": [], "bare": bare, "exact": None,
                "note": "Card index at %s could not be read; version list skipped." % path.as_posix()}

    def version(c):
        return {"slug": c.get("g"), "name": c.get("n"), "rarity": c.get("r") or "",
                "set": (sets.get(c.get("s"), {}) or {}).get("name") or c.get("s")}

    def with_code(code):
        return [c for c in cards if str(c.get("c") or "").upper() == code]

    def with_slug(slug):
        return [c for c in cards if str(c.get("g") or "").upper() == slug]

    for tok in tokens:
        # 1. the token is a card code: every version of it is a candidate
        found = with_code(tok)
        if found:
            return {"code": tok, "versions": [version(c) for c in found], "bare": bare,
                    "exact": None, "note": None, "index_date": idx.get("generated")}
        # 2. the whole token is the slug of one version (op05-119-p1)
        hit = with_slug(tok)
        if len(hit) == 1:
            code = str(hit[0].get("c") or "").upper()
            return {"code": code, "bare": False, "exact": version(hit[0]), "note": None,
                    "versions": [version(c) for c in (with_code(code) or hit)],
                    "index_date": idx.get("generated")}
        # 3. a code or a slug with something unknown after it (op05-119-p9,
        #    op05-119-p1-jp): list the versions of the code, name none of them
        parts = tok.split("-")
        for n in range(len(parts), 1, -1):
            head = "-".join(parts[:n])
            found = (with_code(head) if n < len(parts) else []) or with_slug(head)
            if found:
                code = str(found[0].get("c") or "").upper() or head
                return {"code": code, "versions": [version(c) for c in (with_code(code) or found)],
                        "bare": bare, "exact": None, "index_date": idx.get("generated"),
                        "note": "'%s' is not one version on file. The versions of %s are "
                                "listed instead." % (tok, code)}
    return {"code": tokens[0], "versions": [], "bare": bare, "exact": None,
            "note": "Code %s is not in the Bountypedia card index (it lists vintage cards and "
                    "Japanese-version modern cards)." % tokens[0]}


def card_lines(label):
    info = card_versions(label)
    lines = ["Card: %s (as typed, not verified)" % label]
    date = info.get("index_date") or "undated"
    shown = []
    if info.get("exact"):
        e = info["exact"]
        lines.append("  The label names one version in the Bountypedia card index (%s): %s, %s, %s." % (
            date, e["slug"], e["rarity"] or "rarity not on file", e["set"] or "set not on file"))
        shown = [v for v in info["versions"] if v["slug"] != e["slug"]]
        if shown:
            lines.append("  %s has %d other version%s on file. Different cards, different prices:" % (
                info["code"], len(shown), "" if len(shown) == 1 else "s"))
    elif info["versions"]:
        shown = info["versions"]
        lines.append("  The Bountypedia card index (%s) lists %d version%s of %s:" % (
            date, len(shown), "" if len(shown) == 1 else "s", info["code"]))
    if shown:
        rows = [[v["slug"] or "", v["rarity"], v["set"] or ""] for v in shown[:12]]
        lines.extend("  " + r for r in table(rows))
        if len(shown) > 12:
            lines.append("    ... and %d more" % (len(shown) - 12))
    if info["versions"]:
        lines.append("  The index lists Japanese-version cards for modern sets. An English or other "
                     "language copy is a different market again.")
        lines.append("  Raw price, graded prices and gem rate must all be for the same version and "
                     "the same language. Settle the version with bounty.")
    if info["bare"]:
        lines.append("  WARNING: a bare card code is not a version. The numbers below only mean "
                     "something for one exact version.")
    if info["note"]:
        lines.append("  " + info["note"])
    return lines, info


# --------------------------------------------------------------------------
# ev / breakeven
# --------------------------------------------------------------------------

def origin(value, default_note):
    return "user-supplied" if value is not None else default_note


def build_setup(args, need_probs):
    """Resolve fees, tiers, currency and the money model from the arguments."""
    today = get_today(args)
    warnings = []
    inputs = []
    grader = None
    gid = None
    tier = None
    tier_origin = None
    data = None
    if args.grader:
        data = load_ref(args, "graders.json")
        gid, grader = get_grader(data, args.grader)
    elif args.fee is None:
        raise GradeError("give --grader (psa, cgc, bgs, tag, ars) or your own --fee")
    cur = (args.currency or (grader or {}).get("currency") or "USD").upper()
    grader_cur = str((grader or {}).get("currency") or "USD").upper()
    if grader and args.fee is None and cur != grader_cur:
        # a tier price or a cap in one currency must never meet a card price in another
        raise GradeError(
            "your amounts are in %s but %s prices its tiers and caps in %s, and this tool does "
            "not convert currencies. Give every amount in %s, or pass your own grading fee in "
            "%s with --fee (the declared-value check is then skipped)." % (
                cur, grader["name"], grader_cur, grader_cur, cur))

    raw = dec(args.raw, "--raw")
    if raw <= 0:
        raise GradeError("--raw must be above zero")
    v10 = dec(args.v10, "--v10")
    v9 = dec(args.v9, "--v9")
    v8 = dec(args.v8, "--v8") if args.v8 is not None else None
    for name, v in (("--v10", v10), ("--v9", v9), ("--v8", v8)):
        if v is not None and v < 0:
            raise GradeError("%s cannot be negative" % name)
    label_prefix = grader["name"] if grader else "Grade"

    sell_rate = rate(args.sell_fee, "--sell-fee") if args.sell_fee is not None else DEFAULT_SELL_FEE
    sell_over = None
    if args.sell_fee_over:
        sell_over = (dec(args.sell_fee_over[0], "--sell-fee-over threshold"),
                     rate(args.sell_fee_over[1], "--sell-fee-over rate"))
    raw_rate = sell_rate
    raw_over = sell_over
    if args.raw_fee is not None:
        raw_rate = rate(args.raw_fee, "--raw-fee")
        raw_over = None
    if args.ship is not None:
        ship = dec(args.ship, "--ship")
    elif cur == "USD":
        ship = DEFAULT_SHIP
    else:
        raise GradeError("--ship is required when amounts are not in USD (the 25 USD "
                         "default would be wrong)")
    if ship < 0:
        raise GradeError("--ship cannot be negative")

    # grading fee
    fee_override = dec(args.fee, "--fee") if args.fee is not None else None
    if fee_override is not None and fee_override < 0:
        raise GradeError("--fee cannot be negative")
    declared = dec(args.declared, "--declared") if args.declared is not None else raw
    if grader:
        if args.tier:
            tier = get_tier(grader, args.tier)
            tier_origin = "user-supplied"
        else:
            req = required_tier(grader, declared)
            if req["tier"] is not None:
                tier = req["tier"]
                tier_origin = ("default: cheapest tier on file, open to anyone, that covers "
                               "the declared value")
            elif req["has_caps"]:
                # never fall back to a cheap tier that needs a membership or a
                # minimum order: the highest tier is the nearest real one
                tier = req["top"]
                tier_origin = "default: highest tier on file (%s)" % (
                    "only tiers with conditions cover the declared value" if req["restricted"]
                    else "the declared value is above every cap on file")
            else:
                by_price = sorted(grader["tiers"], key=tier_price)
                tier = ([t for t in by_price if not tier_restricted(t)] or by_price)[0]
                tier_origin = ("default: cheapest tier on file open to anyone (no cap on file, so "
                               "the declared value could not be matched to a tier)")
    upcharge = not args.no_upcharge
    # the tier the card really travels in: the chosen one, or the cheapest one
    # that covers the declared value when the chosen one does not
    used_tier = tier
    if grader and fee_override is None and upcharge:
        used_tier = fee_for_value(grader, tier, declared)[1]

    if fee_override is not None:
        def fee_fn(value):
            return fee_override, None, "override"
    elif upcharge:
        def fee_fn(value):
            return fee_for_value(grader, tier, max(value, declared))
    else:
        def fee_fn(value):
            return tier_price(tier), tier, "flat"

    # outcomes
    if need_probs:
        if (args.p8 is None) != (args.v8 is None):
            raise GradeError("--p8 and --v8 go together")
        p10 = prob(args.p10, "--p10")
        p9 = prob(args.p9, "--p9")
        p8 = prob(args.p8, "--p8") if args.p8 is not None else ZERO
    else:
        share9 = prob(args.share9, "--share9") if args.share9 is not None else ONE
        p10 = ZERO
        p9 = share9
        p8 = (ONE - share9) if v8 is not None else ZERO
    total = p10 + p9 + p8
    if total > ONE + Decimal("0.0005"):
        raise GradeError("the chances add up to %s, above 100%%" % fmt_pct(total))
    p_low = ONE - total
    if p_low < Decimal("0.0005"):
        p_low = ZERO
    graded_values = [v for v in (v10, v9, v8) if v is not None]
    if args.vlow is not None:
        vlow = dec(args.vlow, "--vlow")
        if vlow < 0:
            raise GradeError("--vlow cannot be negative")
    else:
        vlow = min([raw] + graded_values)
    show_low = p_low > 0 or (not need_probs and v8 is None)
    outcomes = [{"key": "10", "label": "%s 10" % label_prefix, "p": p10, "v": v10},
                {"key": "9", "label": "%s 9" % label_prefix, "p": p9, "v": v9}]
    if v8 is not None:
        outcomes.append({"key": "8", "label": "%s 8" % label_prefix, "p": p8, "v": v8})
    if show_low:
        outcomes.append({"key": "low", "label": "below %s" % ("8" if v8 is not None else "9"),
                         "p": p_low, "v": vlow})

    model = Model(raw, outcomes, fee_fn, sell_rate, ship, sell_over, raw_rate, raw_over)

    # inputs, each one marked user-supplied or default
    as_of = args.as_of

    def price_origin(n, src):
        return ", ".join(["user-supplied", src if src else "source not given",
                          "n=%s" % n if n is not None else "sample size not given",
                          "data date: %s" % as_of if as_of else "data date not given"])

    low_note = "default: the lowest of the raw price and the graded prices you gave"
    inputs.append(["raw price", fmt_money(raw, cur), price_origin(args.n_raw, args.raw_source)])
    inputs.append(["%s 10 price" % label_prefix, fmt_money(v10, cur),
                   price_origin(args.n10, args.graded_source)])
    inputs.append(["%s 9 price" % label_prefix, fmt_money(v9, cur),
                   price_origin(args.n9, args.graded_source)])
    if v8 is not None:
        inputs.append(["%s 8 price" % label_prefix, fmt_money(v8, cur),
                       price_origin(args.n8, args.graded_source)])
    if need_probs:
        inputs.append(["chance of a 10", fmt_pct(p10), "user-supplied estimate"])
        inputs.append(["chance of a 9", fmt_pct(p9), "user-supplied estimate"])
        if v8 is not None:
            inputs.append(["chance of an 8", fmt_pct(p8), "user-supplied estimate"])
        if show_low:
            inputs.append(["chance of a lower grade", fmt_pct(p_low),
                           "computed: what is left to reach 100%"])
            inputs.append(["price at a lower grade", fmt_money(vlow, cur), origin(args.vlow, low_note)])
    else:
        inputs.append(["misses that grade 9", fmt_pct(p9), origin(
            args.share9, "default: every card that misses the 10 is taken as a 9 (optimistic)")])
        if show_low:
            inputs.append(["price at a lower grade", fmt_money(vlow, cur), origin(args.vlow, low_note)])
    over_txt = ""
    if sell_over:
        over_txt = ", %s above %s" % (fmt_rate(sell_over[1]), fmt_money(sell_over[0], cur))
    inputs.append(["selling fee, graded sale", fmt_rate(sell_rate) + over_txt,
                   origin(args.sell_fee, DEFAULT_SELL_FEE_NOTE)])
    inputs.append(["selling fee, raw sale", fmt_rate(raw_rate) + (over_txt if raw_over else ""),
                   origin(args.raw_fee, "default: same rate as the graded sale")])
    inputs.append(["shipping and insurance", fmt_money(ship, cur), origin(args.ship, DEFAULT_SHIP_NOTE)])
    if fee_override is not None:
        inputs.append(["grading fee", fmt_money(fee_override, cur),
                       "user-supplied (--fee); no cap check on it"])
    else:
        inputs.append(["grading tier", "%s %s" % (grader["name"], tier["name"]), tier_origin])
        inputs.append(["tier price", fmt_money(tier_price(tier), cur),
                       "graders.json, %s figure, checked %s, %s" % (
                           tier.get("status", "unverified"), tier.get("checked", "no date"),
                           tier.get("source", "no source"))])
        inputs.append(["declared value", fmt_money(declared, cur), origin(
            args.declared, "default: the raw price (a card is not declared below what it sells for raw)")])

    # warnings from the reference data and the inputs
    if grader and fee_override is None:
        limit = int(data.get("stale_after_days", 30))
        line = stale_line(tier.get("checked") or data.get("checked"), today, limit,
                          "the %s %s row" % (grader["name"], tier["name"]))
        if line:
            warnings.append(line)
        if tier.get("status") != "primary":
            warnings.append("The %s %s price is a third-party figure, not read on %s's own page. "
                            "Check %s before you submit." % (
                                grader["name"], tier["name"], grader["name"],
                                grader.get("pricing_page", "the grader's page")))
        if tier.get("availability") not in (None, "open"):
            detail = " ".join(tier.get("notes") or grader.get("notes", [])[:2])
            warnings.append("Tier availability is '%s' in graders.json. %s" % (
                tier.get("availability"), detail))
        if tier_restricted(tier) or tier.get("requires"):
            warnings.append("Tier condition: %s." % (tier.get("requires") or (
                "%s cards minimum" % tier.get("min_cards"))))
        for note in tier.get("notes") or []:
            if note.lower().startswith("conflict"):
                warnings.append(note)
        # the other tiers the numbers really use: the one the declared value
        # forces, and the ones billed outcome by outcome
        others = []
        for t in [used_tier] + [r["tier"] for r in model.rows()
                                if r["p"] > 0 or r["key"] == "10"]:
            if t is not None and t is not tier and all(t is not o for o in others):
                others.append(t)
        for t in others:
            line = stale_line(t.get("checked") or data.get("checked"), today, limit,
                              "the %s %s row" % (grader["name"], t["name"]))
            if line:
                warnings.append(line)
        third = [t["name"] for t in others if t.get("status") != "primary"]
        if third:
            warnings.append("Also third-party: the %s price%s billed in the outcomes (%s)." % (
                grader["name"], "" if len(third) == 1 else "s", ", ".join(third)))
        for t in others:
            if t.get("availability") not in (None, "open"):
                warnings.append("Availability of %s %s, billed in the outcomes, is '%s' in "
                                "graders.json." % (grader["name"], t["name"], t.get("availability")))
            for note in t.get("notes") or []:
                if note.lower().startswith("conflict"):
                    warnings.append("%s %s, billed in the outcomes. %s" % (
                        grader["name"], t["name"], note))
    if gid in ("cgc", "tag", "bgs"):
        warnings.append("%s has more than one top grade: %s. The 10 price and the chance of a 10 "
                        "must be for the same one." % (grader["name"], grader.get("top_grade", "")))
    if (args.sell_fee is None and cur == "USD" and sell_over is None
            and any(o["v"] > Decimal("7500") for o in outcomes)):
        warnings.append("A price is above 7,500 USD, where the flat default rate overstates the "
                        "eBay US fee. To model the lower rate add: --sell-fee-over 7500 0.0235")
    if args.sell_fee is None and cur == "USD":
        warnings.append("eBay charges its fee on the total the buyer pays, shipping and sales tax "
                        "included. This flat rate leaves that out. Use bounty-net for the exact net.")
    elif args.sell_fee is None:
        warnings.append("The selling fee used is the eBay US default (%s), applied to amounts in "
                        "%s. Pass --sell-fee with the rate of the venue you sell on; bounty-net "
                        "has them." % (fmt_rate(sell_rate), cur))
    for src, what in ((args.raw_source, "raw price"), (args.graded_source, "graded prices")):
        if src and any(w in str(src).lower() for w in ASKING_WORDS):
            warnings.append("The source given for the %s ('%s') reads like asking prices. An "
                            "asking price is not a sale: use sold prices, or treat the verdict "
                            "as unproven." % (what, src))
    if not as_of:
        warnings.append("Price date not given (--as-of). Prices read weeks ago can be far from "
                        "today's.")
    else:
        as_of_date = parse_date(as_of)
        if as_of_date is None:
            warnings.append("--as-of '%s' is not a date like 2026-12-20, so the age of the "
                            "prices could not be checked." % as_of)
        elif as_of_date > today:
            warnings.append("--as-of %s is after today (%s). Check the date of the prices." % (
                as_of, today))
        elif (today - as_of_date).days > PRICE_STALE_DAYS:
            warnings.append("OLD PRICES: the price data is dated %s, %d days ago (limit %d days). "
                            "Read the sold prices again before relying on the verdict." % (
                                as_of, (today - as_of_date).days, PRICE_STALE_DAYS))
    for n, what in ((args.n10, "%s 10 price" % label_prefix), (args.n9, "%s 9 price" % label_prefix),
                    (args.n_raw, "raw price")):
        if n is not None and n < THIN_SAMPLE:
            warnings.append("Thin sample: the %s rests on %d sale%s. Under %d sales a price is "
                            "an anecdote." % (what, n, "" if n == 1 else "s", THIN_SAMPLE))
    if args.n10 is None or args.n_raw is None:
        warnings.append("Sample sizes not given (--n10, --n9, --n-raw). A price read from one or "
                        "two sales can be far from the next sale.")
    gaps = []
    if v10 >= raw * WIDE_GAP_10:
        gaps.append("the 10 at %s times the raw price" % num_text((v10 / raw).quantize(Decimal("0.1"))))
    if v9 >= raw * WIDE_GAP_9:
        gaps.append("the 9 at %s times the raw price" % num_text((v9 / raw).quantize(Decimal("0.1"))))
    if gaps:
        warnings.append("Check the comps: %s is a wide gap. It often means the raw price and the "
                        "graded prices are not for the same version, language or date, or that "
                        "the raw price is for a played copy." % " and ".join(gaps))

    return {
        "used_tier": used_tier,
        "today": today, "cur": cur, "grader": grader, "gid": gid, "tier": tier, "data": data,
        "model": model, "inputs": inputs, "warnings": warnings, "declared": declared,
        "fee_override": fee_override, "upcharge": upcharge, "raw": raw,
        "label_prefix": label_prefix, "vlow": vlow, "p_low": p_low,
    }


def cap_check(setup):
    """Lines and data for the declared-value check."""
    grader, tier, cur = setup["grader"], setup["tier"], setup["cur"]
    model, declared = setup["model"], setup["declared"]
    if setup["fee_override"] is not None or grader is None:
        return {"lines": ["Not run: the grading fee is your own figure (--fee)."],
                "data": {"checked": False}}
    lines = []
    cap = tier_cap(tier)
    name = "%s %s" % (grader["name"], tier["name"])
    data = {"checked": cap is not None, "tier": tier["id"], "cap": cap, "declared": declared,
            "tier_covers_declared": None, "required_for_declared": None, "by_outcome": []}
    if cap is None:
        lines.append("%s has no declared-value cap on file, so the check cannot be done. %s" % (
            name, grader.get("over_cap_rule", "")))
        return {"lines": lines, "data": data}
    req = required_tier(grader, declared)
    covers = declared <= cap
    data["tier_covers_declared"] = covers
    lines.append("%s covers a card declared up to %s. Declared value used: %s." % (
        name, fmt_money(cap, cur), fmt_money(declared, cur)))
    if covers:
        data["required_for_declared"] = tier["id"]
        lines.append("The tier covers the declared value.")
    elif req["tier"] is not None:
        data["required_for_declared"] = req["tier"]["id"]
        lines.append("NOT ENOUGH: this tier is not open to a card worth %s. Cheapest tier on file "
                     "that covers it: %s (%s, cap %s)." % (
                         fmt_money(declared, cur), req["tier"]["name"],
                         fmt_money(tier_price(req["tier"]), cur),
                         fmt_money(tier_cap(req["tier"]), cur)))
    else:
        lines.append("NOT ENOUGH: %s is above the highest cap on file (%s, %s). Ask %s for a quote." % (
            fmt_money(declared, cur), req["top"]["name"], fmt_money(tier_cap(req["top"]), cur),
            grader["name"]))
    for row in model.rows():
        if row["p"] <= 0 and row["key"] != "10":
            continue
        real = fee_for_value(grader, tier, max(row["v"], declared))
        data["by_outcome"].append({
            "outcome": row["key"], "value": row["v"], "required_tier": real[1]["id"],
            "required_fee": real[0], "flag": real[2], "fee_used": row["grading_fee"]})
        applied = "" if setup["upcharge"] else " NOT applied (--no-upcharge)."
        if real[2] == "above-all-caps":
            lines.append("If it comes back %s (%s): above the highest cap on file (%s, %s). The %s "
                         "used is a floor; the real fee is higher.%s" % (
                             row["label"], fmt_money(row["v"], cur), real[1]["name"],
                             fmt_money(tier_cap(real[1]), cur), fmt_money(real[0], cur), applied))
        elif real[2] == "upcharge":
            lines.append("If it comes back %s (%s): tier required %s, %s.%s" % (
                row["label"], fmt_money(row["v"], cur), real[1]["name"],
                fmt_money(real[0], cur), applied))
    if setup["upcharge"]:
        lines.append("Fee model: each outcome is billed at the cheapest tier whose cap covers its "
                     "value. " + (grader.get("over_cap_rule") or ""))
    lines.append("Declaring less than the card is worth also limits what insurance pays if the "
                 "parcel is lost.")
    return {"lines": lines, "data": data}


def stress_rows(model):
    rows = []
    base_p = [o["p"] for o in model.outcomes]
    p10 = base_p[0]

    def add(label, probs, scale):
        e = model.edge(probs, scale)
        rows.append({"case": label, "edge": e, "ahead": e > 0})

    add("as entered", base_p, ONE)
    for pts in (Decimal("0.10"), Decimal("0.20")):
        add("chance of a 10 lower by %d points" % int(pts * 100),
            model.probs_with_p10(max(ZERO, p10 - pts)), ONE)
    for h in (Decimal("0.10"), Decimal("0.20"), Decimal("0.30")):
        add("graded prices lower by %d%%" % int(h * 100), base_p, ONE - h)
    add("10 points lower and prices 20% lower",
        model.probs_with_p10(max(ZERO, p10 - Decimal("0.10"))), Decimal("0.80"))
    return rows


def run_ev(args):
    setup = build_setup(args, need_probs=True)
    model, cur = setup["model"], setup["cur"]
    grader, tier = setup["grader"], setup["tier"]
    rows = model.rows()
    raw_net = model.raw_net()
    ev = model.ev()
    edge = ev - raw_net
    p10 = model.outcomes[0]["p"]
    be = model.breakeven_p10()
    margin = rate(args.margin, "--margin") if args.margin is not None else DEFAULT_MARGIN
    verdict = decide(edge, raw_net, be, p10, margin)
    boundaries = []
    if grader and setup["fee_override"] is None and setup["upcharge"]:
        boundaries = [tier_cap(t) for t in grader["tiers"] if tier_cap(t) is not None]
    minv = model.min_v10(boundaries)
    raw_match = model.raw_matching_grading()
    drop = model.price_drop_tolerance()
    live = [r for r in rows if r["p"] > 0]
    below = sum((r["p"] for r in live if r["net"] < raw_net), ZERO)
    worst = min(live, key=lambda r: r["net"])
    best = max(live, key=lambda r: r["net"])
    months = None
    months_origin = None
    if args.months is not None:
        months = dec(args.months, "--months")
        months_origin = "user-supplied"
    elif tier is not None:
        used = setup["used_tier"]
        months = lockup_months(used, args.transit_days)
        if months is not None:
            months_origin = ("estimate: %s for %s %s (upper figure, %s) plus %d days in the post"
                             % (turnaround_text(used), grader["name"], used["name"],
                                used.get("status", "unverified"), args.transit_days))
            if used is not tier:
                months_origin += "; %s is used because %s does not cover the declared value" % (
                    used["name"], tier["name"])
    cap = cap_check(setup)
    stress = stress_rows(model)
    warnings = list(setup["warnings"])
    if any(r["flag"] == "above-all-caps" for r in live):
        warnings.append("A graded value is above every cap on file: the grading fee used is a "
                        "floor, so the real difference is smaller than shown.")
    if p10 >= Decimal("0.80"):
        warnings.append("A chance of a 10 of 80% or more means the 10 is the common result. Check "
                        "how fast the population grows (grade.py pop): a 10 that most copies "
                        "reach carries a thin premium.")

    card_info = None
    card_text = []
    if args.card:
        card_text, card_info = card_lines(args.card)

    def q4(x):
        return None if x is None else x.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    result = {
        "command": "ev", "currency": cur, "today": setup["today"],
        "card": {"label": args.card, "lookup": card_info} if args.card else None,
        "grader": grader["name"] if grader else None,
        "tier": tier["id"] if (tier and setup["fee_override"] is None) else None,
        "inputs": [{"name": i[0], "value": i[1], "origin": i[2]} for i in setup["inputs"]],
        "outcomes": [{
            "grade": r["key"], "label": r["label"], "chance": q4(r["p"]),
            "sells_for": q_money(r["v"], cur), "selling_fee": q_money(r["sell_fee"], cur),
            "grading_fee": q_money(r["grading_fee"], cur),
            "fee_tier": r["tier"]["id"] if r["tier"] else None, "fee_flag": r["flag"],
            "shipping": q_money(model.ship, cur), "keep": q_money(r["net"], cur),
            "vs_raw": q_money(r["net"] - raw_net, cur)} for r in rows],
        "expected_value_grading": q_money(ev, cur),
        "raw_now_after_fee": q_money(raw_net, cur),
        "difference": q_money(edge, cur),
        "difference_share_of_raw": q4(edge / raw_net) if raw_net > 0 else None,
        "chance_of_keeping_less_than_raw": q4(below),
        "worst_case": {"label": worst["label"], "keep": q_money(worst["net"], cur)},
        "best_case": {"label": best["label"], "keep": q_money(best["net"], cur)},
        "breakeven_chance_of_10": {"kind": be["kind"], "p": q4(be["p"])},
        "min_price_of_10": minv,
        "raw_price_matching_grading": q_money(raw_match, cur),
        "graded_price_fall_tolerated": q4(drop),
        "declared_value_check": cap["data"],
        "lockup_months": months.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if months is not None else None,
        "lockup_origin": months_origin,
        "verdict": verdict["verdict"],
        "verdict_reason": verdict["reason"],
        "margin_rule": {"margin": margin, "band": q_money(verdict["band"], cur),
                        "cushion_points_needed": CUSHION, "cushion_points": q4(verdict["cushion"])},
        "stress": [{"case": s["case"], "difference": q_money(s["edge"], cur), "ahead": s["ahead"]}
                   for s in stress],
        "warnings": warnings,
        "disclaimer": DISCLAIMER,
    }
    if args.json:
        print(json.dumps(jsonable(result), indent=2))
        return 0

    out = []
    out.append("GRADE IT OR SELL IT RAW: estimate of %s" % setup["today"])
    if card_text:
        out.extend(card_text)
    else:
        out.append("Card: not named (--card). Every price must be for one exact version and language.")
    if grader and setup["fee_override"] is None:
        cap_v = tier_cap(tier)
        out.append("Grader: %s, tier %s: %s per card, cap %s, %s. %s figure, checked %s." % (
            grader["name"], tier["name"], fmt_money(tier_price(tier), cur),
            fmt_money(cap_v, cur) if cap_v is not None else "not on file",
            turnaround_text(tier), tier.get("status", "unverified").capitalize(),
            tier.get("checked", "no date")))
        used = setup["used_tier"]
        if used is not tier:
            out.append("  Tier used in the numbers: %s (%s per card, %s), because %s does not cover "
                       "the declared value." % (used["name"], fmt_money(tier_price(used), cur),
                                                turnaround_text(used), tier["name"]))
    out.append("All amounts in %s." % cur)
    out.append("")
    out.append("INPUTS (user-supplied or default)")
    out.extend(table([[i[0], i[1], i[2]] for i in setup["inputs"]], right=(1,)))
    out.append("")
    out.append("DECLARED-VALUE CHECK")
    out.extend("  " + l for l in cap["lines"])
    out.append("")
    out.append("OUTCOMES (what you keep after selling fee, grading fee and shipping)")
    trows = [["grade", "chance", "sells for", "selling fee", "grading fee", "shipping",
              "you keep", "vs raw now"]]
    for r in rows:
        mark = ""
        if r["flag"] == "upcharge":
            mark = " (%s)" % r["tier"]["name"]
        elif r["flag"] == "above-all-caps":
            mark = " (floor)"
        trows.append([r["label"], fmt_pct(r["p"]), fmt_num(r["v"], cur), fmt_num(r["sell_fee"], cur),
                      fmt_num(r["grading_fee"], cur) + mark, fmt_num(model.ship, cur),
                      fmt_num(r["net"], cur), fmt_num(r["net"] - raw_net, cur, sign=True)])
    out.extend(table(trows, right=(1, 2, 3, 5, 6, 7)))
    out.append("")
    res = [["Expected value of grading", fmt_money(ev, cur), "chance-weighted average of 'you keep'"],
           ["Selling raw now, after fee", fmt_money(raw_net, cur), "certain, immediate"],
           ["Difference", fmt_money(edge, cur, sign=True),
            ("%s of the raw sale" % fmt_pct(edge / raw_net, 1, sign=True)) if raw_net > 0 else ""]]
    out.extend(table(res, right=(1,)))
    out.append("  Chance of keeping less than selling raw: %s. Worst case, %s: %s. Best case, %s: %s." % (
        fmt_pct(below), worst["label"], fmt_money(worst["net"], cur),
        best["label"], fmt_money(best["net"], cur)))
    out.append("")
    out.append("BREAK-EVEN")
    if be["kind"] == "solved":
        out.append("  Chance of a 10 needed: %s (you entered %s). The misses keep the split you gave." % (
            fmt_pct(be["p"]), fmt_pct(p10)))
    elif be["kind"] == "always":
        out.append("  Chance of a 10 needed: none. On these prices the lower grades alone keep at "
                   "least as much as selling raw. Check the 9 price before believing it.")
    else:
        out.append("  Chance of a 10 needed: cannot be reached. Even a certain 10 keeps less than "
                   "selling raw now.")
    ten = rows[0]["label"]
    if minv["kind"] == "solved":
        extra = " (above every cap on file: the fee is a floor)" if minv.get("flag") == "above-all-caps" else ""
        out.append("  %s price needed at your chances: %s%s (you entered %s)." % (
            ten, fmt_money(minv["v"], cur), extra, fmt_money(model.outcomes[0]["v"], cur)))
    elif minv["kind"] == "always":
        out.append("  %s price needed at your chances: none. The other outcomes already cover the "
                   "raw sale." % ten)
    elif minv["kind"] == "no-chance":
        out.append("  %s price needed: no answer, your chance of a 10 is zero." % ten)
    else:
        out.append("  %s price needed: no price reaches break-even." % ten)
    out.append("  A raw sale at %s or more keeps as much as grading does on average." % fmt_money(raw_match, cur))
    if drop is not None:
        if drop >= ONE:
            out.append("  Graded prices could fall to zero and the difference would stay positive: "
                       "check the inputs.")
        else:
            out.append("  Graded prices can fall %s across the board before the difference is gone." % fmt_pct(drop))
    out.append("")
    out.append("LOCK-UP")
    if months is not None:
        m = num_text(months.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
        out.append("  About %s months before you hold the slab (%s). Add the time to sell it." % (m, months_origin))
        out.append("  The graded prices above are today's and you sell in %s months or later. A reprint, "
                   "a new set or a growing population can move them in that time." % m)
    else:
        out.append("  Turnaround not on file. Pass --months with the grader's own estimate.")
    out.append("")
    out.append("VERDICT: %s" % verdict["verdict"])
    out.append("  Why: %s." % verdict["reason"])
    mos = "  Margin of safety: difference %s" % fmt_money(edge, cur, sign=True)
    if raw_net > 0:
        mos += ", %s of the raw sale (rule: at least %s either way to call it)" % (
            fmt_pct(edge / raw_net, 1, sign=True), fmt_pct(margin, 0))
    out.append(mos + ".")
    if verdict["cushion"] is not None:
        out.append("  Your chance of a 10 is %s points %s break-even (rule: at least %s points above to grade)." % (
            num_text((abs(verdict["cushion"]) * HUNDRED).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)),
            "above" if verdict["cushion"] >= 0 else "below", num_text(CUSHION * HUNDRED)))
    out.append("")
    out.append("STRESS TEST (difference with selling raw if your numbers are off)")
    srows = [[s["case"], fmt_money(s["edge"], cur, sign=True),
              "grading still ahead" if s["ahead"] else "selling raw ahead"] for s in stress]
    out.extend(table(srows, right=(1,)))
    out.append("")
    if warnings:
        out.append("WARNINGS")
        out.extend("  - " + w for w in warnings)
        out.append("")
    out.append(DISCLAIMER)
    print("\n".join(out))
    return 0


def run_breakeven(args):
    setup = build_setup(args, need_probs=False)
    model, cur = setup["model"], setup["cur"]
    grader, tier = setup["grader"], setup["tier"]
    raw_net = model.raw_net()
    be = model.breakeven_p10()
    ladder = []
    for pct in (10, 20, 30, 40, 50, 60, 70, 80, 90, 100):
        p = Decimal(pct) / HUNDRED
        e = model.edge(model.probs_with_p10(p))
        ladder.append({"gem_rate": p, "ev": e + raw_net, "edge": e})
    splits = []
    split_hint = None
    if len(model.outcomes) > 2 and model.outcomes[2]["v"] >= model.outcomes[1]["v"]:
        split_hint = ("The price for a grade under 9 is not below the 9 price, so the split of the "
                      "misses changes nothing. Give --v8 or --vlow to see what lower grades do.")
    elif len(model.outcomes) > 2 and args.share9 is None:
        for s in (ONE, Decimal("0.75"), Decimal("0.5")):
            outs = [dict(o) for o in model.outcomes]
            outs[1]["p"] = s
            for o in outs[2:]:
                o["p"] = ZERO
            outs[2]["p"] = ONE - s
            m2 = Model(model.raw, outs, model.fee_fn, model.sell_rate, model.ship,
                       model.sell_over, model.raw_rate, model.raw_over)
            splits.append({"share9": s, "other": outs[2]["label"], "be": m2.breakeven_p10()})
    cap = cap_check(setup)
    warnings = list(setup["warnings"])

    def q4(x):
        return None if x is None else x.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    result = {
        "command": "breakeven", "currency": cur, "today": setup["today"],
        "grader": grader["name"] if grader else None,
        "tier": tier["id"] if (tier and setup["fee_override"] is None) else None,
        "inputs": [{"name": i[0], "value": i[1], "origin": i[2]} for i in setup["inputs"]],
        "raw_now_after_fee": q_money(raw_net, cur),
        "keep_if_10": q_money(be["net10"], cur),
        "keep_if_miss": q_money(be["miss_net"], cur),
        "gem_rate_needed": {"kind": be["kind"], "p": q4(be["p"])},
        "by_miss_split": [{"share_of_misses_grading_9": s["share9"], "rest_goes_to": s["other"],
                           "kind": s["be"]["kind"], "p": q4(s["be"]["p"])} for s in splits],
        "ladder": [{"gem_rate": l["gem_rate"], "expected_value": q_money(l["ev"], cur),
                    "difference": q_money(l["edge"], cur)} for l in ladder],
        "declared_value_check": cap["data"],
        "warnings": warnings, "disclaimer": DISCLAIMER,
    }
    if args.json:
        print(json.dumps(jsonable(result), indent=2))
        return 0

    def be_text(b):
        if b["kind"] == "solved":
            return fmt_pct(b["p"])
        if b["kind"] == "always":
            return "none (a miss already keeps as much as selling raw)"
        return "cannot be reached (even a certain 10 keeps less than selling raw)"

    out = []
    out.append("GEM RATE NEEDED: estimate of %s" % setup["today"])
    if args.card:
        out.extend(card_lines(args.card)[0])
    else:
        out.append("Card: not named (--card). Every price must be for one exact version and language.")
    out.append("All amounts in %s." % cur)
    out.append("")
    out.append("INPUTS (user-supplied or default)")
    out.extend(table([[i[0], i[1], i[2]] for i in setup["inputs"]], right=(1,)))
    out.append("")
    out.append("DECLARED-VALUE CHECK")
    out.extend("  " + l for l in cap["lines"])
    out.append("")
    res = [["Selling raw now, after fee", fmt_money(raw_net, cur)],
           ["You keep if it comes back a 10", fmt_money(be["net10"], cur)],
           ["You keep on average if it misses", fmt_money(be["miss_net"], cur)]]
    out.extend(table(res, right=(1,)))
    out.append("")
    out.append("GEM RATE NEEDED (chance of a 10 at which grading equals selling raw): %s" % be_text(be))
    if splits:
        out.append("  The answer moves with what the misses come back as:")
        srows = [["misses that grade 9", "rest goes to", "gem rate needed"]]
        for s in splits:
            srows.append([fmt_pct(s["share9"], 0), s["other"], be_text(s["be"])])
        out.extend("  " + l for l in table(srows, right=(0,)))
    elif split_hint:
        out.append("  " + split_hint)
    out.append("")
    out.append("LADDER (difference with selling raw at each chance of a 10)")
    lrows = [["chance of a 10", "expected value", "difference", ""]]
    for l in ladder:
        lrows.append([fmt_pct(l["gem_rate"], 0), fmt_money(l["ev"], cur),
                      fmt_money(l["edge"], cur, sign=True),
                      "grading ahead" if l["edge"] > 0 else "selling raw ahead"])
    out.extend(table(lrows, right=(0, 1, 2)))
    out.append("")
    out.append("Compare with the card's real gem rate (grade.py pop), then lower it for your own "
               "copy if centering, corners, edges or surface are not clean.")
    if warnings:
        out.append("")
        out.append("WARNINGS")
        out.extend("  - " + w for w in warnings)
    out.append("")
    out.append(DISCLAIMER)
    print("\n".join(out))
    return 0


# --------------------------------------------------------------------------
# centering
# --------------------------------------------------------------------------

def axis_share(a, b):
    """Share of the wider border on one axis, in percent (50 = perfect)."""
    total = a + b
    if total <= 0:
        raise GradeError("two borders on the same axis cannot both be zero")
    return max(a, b) * HUNDRED / total


def side_ratios(left, right, top, bottom, precision=ZERO):
    """Centering of one side from four border widths (any unit)."""
    for v in (left, right, top, bottom):
        if v < 0:
            raise GradeError("a border measurement cannot be negative")
    lr = axis_share(left, right)
    tb = axis_share(top, bottom)

    def spread(a, b):
        total = a + b
        hi = min(HUNDRED, (max(a, b) + precision) * HUNDRED / total)
        lo = max(Decimal("50"), (max(a, b) - precision) * HUNDRED / total)
        return lo, hi

    lr_lo, lr_hi = spread(left, right)
    tb_lo, tb_hi = spread(top, bottom)
    return {
        "left_right": lr, "top_bottom": tb,
        "worst": max(lr, tb), "best": min(lr, tb),
        "wider_lr": "left" if left > right else ("right" if right > left else "even"),
        "wider_tb": "top" if top > bottom else ("bottom" if bottom > top else "even"),
        "worst_lo": max(lr_lo, tb_lo), "worst_hi": max(lr_hi, tb_hi),
        "best_lo": min(lr_lo, tb_lo), "best_hi": min(lr_hi, tb_hi),
    }


def ratio_text(share):
    big = share.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return "%s/%s" % (big, HUNDRED - big)


def limit_text(limit):
    if limit is None:
        return "not stated"
    d = Decimal(str(limit))
    return "%s/%s" % (num_text(d), num_text(HUNDRED - d))


WORST_KEY = {"mid": "worst", "lo": "worst_lo", "hi": "worst_hi"}
BEST_KEY = {"mid": "best", "lo": "best_lo", "hi": "best_hi"}


def check_grade(g, front, back, tol, which="mid"):
    """Does one grade's published limit hold? Returns (ok, list of misses)."""
    misses = []
    if front is not None and g.get("front") is not None:
        lim = Decimal(str(g["front"]))
        if not front[WORST_KEY[which]] < lim + tol:
            misses.append({"side": "front", "limit": lim, "measured": front[WORST_KEY[which]]})
        if g.get("front_other") is not None:
            lim2 = Decimal(str(g["front_other"]))
            if not front[BEST_KEY[which]] < lim2 + tol:
                misses.append({"side": "front, better axis", "limit": lim2,
                               "measured": front[BEST_KEY[which]]})
    if back is not None and g.get("back") is not None:
        lim = Decimal(str(g["back"]))
        if not back[WORST_KEY[which]] < lim + tol:
            misses.append({"side": "back", "limit": lim, "measured": back[WORST_KEY[which]]})
    return (not misses), misses


def centering_cap(grader_tbl, front, back, tol, line=ONE, which="mid"):
    """Highest grade on file whose published centering limits hold."""
    blocked = []
    for g in grader_tbl.get("grades", []):
        ok, misses = check_grade(g, front, back, tol, which)
        if not ok:
            blocked.append({"grade": g, "misses": misses})
            continue
        near = []
        for side_name, side in (("front", front), ("back", back)):
            if side is None or g.get(side_name) is None:
                continue
            room = Decimal(str(g[side_name])) - side[WORST_KEY[which]]
            if room <= line:
                near.append("%s %s is within %s point of the %s limit of this grade" % (
                    side_name, ratio_text(side[WORST_KEY[which]]), num_text(line),
                    limit_text(g[side_name])))
        if blocked:
            first = blocked[-1]
            for m in first["misses"]:
                over = m["measured"] - m["limit"]
                if over <= line + tol:
                    near.append("%s misses %s by %s point: a small measuring error changes the answer" % (
                        m["side"], first["grade"]["label"],
                        over.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)))
        return {"grade": g, "blocked": blocked, "near": near}
    return {"grade": None, "blocked": blocked, "near": []}


def run_centering(args):
    data = load_ref(args, "centering.json")
    today = get_today(args)
    tol = dec(args.tolerance if args.tolerance is not None else data.get("tolerance_points", "0.5"),
              "tolerance")
    line = dec(data.get("on_the_line_points", "1.0"), "on_the_line_points")
    precision = dec(args.precision, "--precision") if args.precision is not None else ZERO
    if precision < 0:
        raise GradeError("--precision cannot be negative")
    f = [dec(x, "--front") for x in args.front]
    front = side_ratios(f[0], f[1], f[2], f[3], precision)
    back = None
    if args.back:
        b = [dec(x, "--back") for x in args.back]
        back = side_ratios(b[0], b[1], b[2], b[3], precision)
    graders = data.get("graders", {})
    wanted = sorted(graders) if not args.grader else [get_grader(data, args.grader)[0]]
    order = [g for g in GRADER_ORDER if g in wanted] + [g for g in wanted if g not in GRADER_ORDER]
    results = []
    for gid in order:
        tbl = graders[gid]
        entry = {"grader": gid, "name": tbl.get("name", gid), "status": tbl.get("status"),
                 "checked": tbl.get("checked"), "sources": tbl.get("sources", []),
                 "cap": centering_cap(tbl, front, back, tol, line)}
        if precision > 0:
            entry["cap_if_better"] = centering_cap(tbl, front, back, tol, line, "lo")
            entry["cap_if_worse"] = centering_cap(tbl, front, back, tol, line, "hi")
        entry["stale"] = stale_line(tbl.get("checked") or data.get("checked"), today,
                                    int(data.get("stale_after_days", 180)),
                                    "the %s centering table" % tbl.get("name", gid))
        results.append(entry)

    def cap_label(c):
        return c["grade"]["label"] if c["grade"] else "below the lowest grade on file"

    def q2(side):
        if side is None:
            return None
        return dict((k, v.quantize(CENT, rounding=ROUND_HALF_UP) if isinstance(v, Decimal) else v)
                    for k, v in side.items())

    if args.json:
        payload = {
            "command": "centering", "today": today, "tolerance_points": tol, "precision": precision,
            "front": q2(front), "back": q2(back),
            "graders": [{
                "grader": r["grader"], "status": r["status"], "checked": r["checked"],
                "sources": r["sources"],
                "highest_grade_allowed": r["cap"]["grade"]["grade"] if r["cap"]["grade"] else None,
                "label": cap_label(r["cap"]),
                "limits": {"front": r["cap"]["grade"].get("front"),
                           "front_other": r["cap"]["grade"].get("front_other"),
                           "back": r["cap"]["grade"].get("back")} if r["cap"]["grade"] else None,
                "tcg_stated": r["cap"]["grade"].get("tcg_stated", True) if r["cap"]["grade"] else None,
                "blocked": [{"grade": b["grade"]["grade"],
                             "misses": [{"side": m["side"], "limit": m["limit"],
                                         "measured": m["measured"].quantize(CENT, rounding=ROUND_HALF_UP)}
                                        for m in b["misses"]]} for b in r["cap"]["blocked"]],
                "on_the_line": r["cap"]["near"],
                "if_measured_better": cap_label(r["cap_if_better"]) if "cap_if_better" in r else None,
                "if_measured_worse": cap_label(r["cap_if_worse"]) if "cap_if_worse" in r else None,
                "stale": r["stale"],
            } for r in results],
            "scope_note": data.get("scope_note"),
            "attribution": data.get("attribution"),
        }
        print(json.dumps(jsonable(payload), indent=2))
        return 0

    def wider(w):
        if w == "even":
            return "even"
        return "wider %s the %s" % ("on" if w in ("left", "right") else "at", w)

    def side_line(name, s):
        text = "  %-6s left/right %s (%s)   top/bottom %s (%s)   worse axis %s" % (
            name, ratio_text(s["left_right"]), wider(s["wider_lr"]),
            ratio_text(s["top_bottom"]), wider(s["wider_tb"]), ratio_text(s["worst"]))
        if precision > 0:
            text += "   (%s to %s with +/-%s on each border)" % (
                ratio_text(s["worst_lo"]), ratio_text(s["worst_hi"]), num_text(precision))
        return text

    out = []
    out.append("CENTERING: ratios from your four border measurements (units cancel out)")
    out.append(side_line("Front", front))
    if back:
        out.append(side_line("Back", back))
    else:
        out.append("  Back   not measured, so no back limit was checked. Measure it: the back counts.")
    out.append("")
    out.append("HIGHEST GRADE THE CENTERING ALONE ALLOWS (published limits, tolerance %s point)" % num_text(tol))
    for r in results:
        cap = r["cap"]
        g = cap["grade"]
        if g:
            lim = "front %s" % limit_text(g.get("front"))
            if g.get("front_other") is not None and g.get("front_other") != g.get("front"):
                lim = "front %s one way and %s the other" % (
                    limit_text(g.get("front_other")), limit_text(g.get("front")))
            lim += ", back %s" % limit_text(g.get("back"))
            out.append("  %-4s %s   (limit: %s)" % (r["name"], g["label"], lim))
            if g.get("tcg_stated") is False:
                out.append("       %s states this ratio for sports and non-sports cards only. It is "
                           "used here as a guide for a TCG card." % r["name"])
        else:
            out.append("  %-4s below the lowest grade on file for this grader" % r["name"])
        if cap["blocked"]:
            b = cap["blocked"][-1]
            why = "; ".join("%s limit %s, measured %s" % (
                m["side"], limit_text(m["limit"]), ratio_text(m["measured"])) for m in b["misses"])
            out.append("       why not %s: %s" % (b["grade"]["label"], why))
        for n in cap["near"]:
            out.append("       on the line: %s" % n)
        if "cap_if_better" in r:
            a, w = cap_label(r["cap_if_better"]), cap_label(r["cap_if_worse"])
            if a != w:
                out.append("       with your measuring error: between %s and %s" % (w, a))
        out.append("       %s figure, checked %s, %s" % (
            (r["status"] or "unverified"), r["checked"], (r["sources"] or ["no source"])[0]))
        if r["stale"]:
            out.append("       " + r["stale"])
    out.append("")
    out.append(data.get("scope_note", ""))
    out.append("Full-art cards have no printed border on the front: measure the frame you can see "
               "and treat the front result as weak. The back always has a border.")
    out.append("Limits: references/centering.json. %s" % (
        data.get("attribution_short") or data.get("attribution", "")))
    print("\n".join(out))
    return 0


# --------------------------------------------------------------------------
# tiers
# --------------------------------------------------------------------------

def run_tiers(args):
    data = load_ref(args, "graders.json")
    today = get_today(args)
    limit = int(data.get("stale_after_days", 30))
    graders = data.get("graders", {})
    if args.grader:
        gids = [get_grader(data, args.grader)[0]]
    else:
        gids = [g for g in GRADER_ORDER if g in graders] + sorted(
            g for g in graders if g not in GRADER_ORDER)
    value = dec(args.value, "--value") if args.value is not None else None
    if value is not None and value < 0:
        raise GradeError("--value cannot be negative")
    payload = {"command": "tiers", "today": today, "file_checked": data.get("checked"),
               "stale_after_days": limit, "warning": data.get("warning"), "graders": []}
    out = []
    out.append("GRADING TIERS: references/graders.json, checked %s (today %s)" % (data.get("checked"), today))
    out.append(data.get("warning", ""))
    out.append("Prices are per card, before shipping, insurance, membership discounts and tax. "
               "Turnaround is the grader's estimate, in business days (bd).")
    any_stale = False
    for gid in gids:
        g = graders[gid]
        cur = g.get("currency", "USD")
        gp = {"grader": gid, "name": g.get("name"), "currency": cur, "tiers": [],
              "notes": g.get("notes", []), "pricing_page": g.get("pricing_page")}
        out.append("")
        out.append("%s (%s), amounts in %s. Own page: %s" % (
            g.get("name"), g.get("full_name", ""), cur, g.get("pricing_page", "not on file")))
        rows = [["tier", "price", "cap", "turnaround", "availability", "status", "checked", "conditions"]]
        sources = []
        for t in g.get("tiers", []):
            age = tier_age(t, today, data.get("checked"))
            stale = age is None or age > limit
            any_stale = any_stale or stale
            cap = tier_cap(t)
            rows.append([t["id"], fmt_num(tier_price(t), cur),
                         fmt_num(cap, cur) if cap is not None else "not on file",
                         turnaround_text(t).replace(" business days", " bd").replace("about ", "~"),
                         t.get("availability", "unknown"), t.get("status", "unverified"),
                         "%s%s" % (t.get("checked", "no date"), " STALE" if stale else ""),
                         t.get("requires") or ""])
            if t.get("source") and t["source"] not in sources:
                sources.append(t["source"])
            gp["tiers"].append({
                "id": t["id"], "name": t["name"], "price": tier_price(t), "max_value": cap,
                "turnaround_business_days": t.get("turnaround_business_days"),
                "min_cards": t.get("min_cards"), "requires": t.get("requires"),
                "availability": t.get("availability"), "status": t.get("status"),
                "checked": t.get("checked"), "age_days": age, "stale": stale,
                "source": t.get("source"), "source_note": t.get("source_note"),
                "notes": t.get("notes", [])})
        out.extend(table(rows, right=(1, 2)))
        for s in sources:
            out.append("  source: %s" % s)
        for n in g.get("notes", []):
            out.append("  note: %s" % n)
        for t in g.get("tiers", []):
            for n in t.get("notes") or []:
                out.append("  note (%s): %s" % (t["id"], n))
        if value is not None:
            req = required_tier(g, value)
            entry = {"value": value, "tier": None, "restricted_alternatives": [], "message": None}
            if not req["has_caps"]:
                msg = "No cap on file for %s: the tier a %s card needs cannot be told from this table." % (
                    g.get("name"), fmt_money(value, cur))
            elif req["tier"] is None and req["restricted"]:
                msg = "A declared value of %s is covered only by tiers with conditions." % fmt_money(value, cur)
            elif req["tier"] is None:
                msg = "A declared value of %s is above the highest cap on file (%s, %s). Ask %s for a quote." % (
                    fmt_money(value, cur), req["top"]["name"], fmt_money(tier_cap(req["top"]), cur),
                    g.get("name"))
            else:
                t = req["tier"]
                entry["tier"] = t["id"]
                msg = "A declared value of %s needs at least: %s (%s, cap %s, %s)." % (
                    fmt_money(value, cur), t["name"], fmt_money(tier_price(t), cur),
                    fmt_money(tier_cap(t), cur), turnaround_text(t))
                if t.get("availability") not in (None, "open"):
                    msg += " Availability: %s." % t.get("availability")
            for t in req["restricted"]:
                entry["restricted_alternatives"].append(t["id"])
                msg += " Cheaper with conditions: %s (%s; %s)." % (
                    t["name"], fmt_money(tier_price(t), cur), t.get("requires") or "minimum order")
            entry["message"] = msg
            gp["required_for_value"] = entry
            out.append("  => " + msg)
        payload["graders"].append(gp)
    payload["any_stale"] = any_stale
    out.append("")
    if any_stale:
        out.append("STALE: at least one row was checked more than %d days ago. Read the grader's "
                   "page again, then edit graders.json (price, 'checked', 'status')." % limit)
    else:
        out.append("All rows were checked within the last %d days. Past that, this command prints "
                   "a STALE warning." % limit)
    out.append("status 'primary' = read on the grader's own page. 'third-party' = reported by "
               "another site: verify before you submit.")
    if args.json:
        print(json.dumps(jsonable(payload), indent=2))
    else:
        print("\n".join(out))
    return 0


# --------------------------------------------------------------------------
# pop
# --------------------------------------------------------------------------

def pop_split(g10, g9, g8=0, total=None):
    """Gem rate and grade split from population counts."""
    for v in (g10, g9, g8):
        if v is None or v < 0:
            raise GradeError("population counts must be zero or more")
    known = g10 + g9 + g8
    if total is None:
        total = known
    if total <= 0:
        raise GradeError("the population total must be above zero")
    if known > total:
        raise GradeError("the 10s, 9s and 8s add up to more than the total")
    t = Decimal(total)
    p10, p9, p8 = Decimal(g10) / t, Decimal(g9) / t, Decimal(g8) / t
    return {"total": total, "known": known, "p10": p10, "p9": p9, "p8": p8,
            "low": ONE - p10 - p9 - p8}


def pop_flags(p10, p9, p8):
    """The three shares rounded to 3 places, trimmed so they never exceed 100%.

    Rounding each share on its own can add up to 1.001 (667 + 667 + 666 out of
    2,000), which `ev` refuses. The excess is taken off the lowest grade given.
    """
    q3 = Decimal("0.001")
    vals = [p10.quantize(q3), p9.quantize(q3), p8.quantize(q3)]
    excess = sum(vals, ZERO) - ONE
    if excess > 0:
        for i in (2, 1, 0):
            if vals[i] >= excess:
                vals[i] -= excess
                break
    return vals[0], vals[1], vals[2]


def pop_growth(g10, prev_g10, days):
    """Growth of the population of 10s between two readings."""
    if not days or days <= 0:
        raise GradeError("--prev-g10 needs --days (days between the two readings)")
    if prev_g10 <= 0 or prev_g10 > g10:
        raise GradeError("--prev-g10 must be above zero and not above --g10")
    ratio = g10 / float(prev_g10)
    monthly = ratio ** (30.44 / days) - 1
    doubling = (math.log(2) / math.log(1 + monthly)) if monthly > 0 else None
    return {"prev_g10": prev_g10, "days": days, "added": g10 - prev_g10,
            "growth_over_period": round(ratio - 1, 4), "growth_per_month": round(monthly, 4),
            "months_to_double": round(doubling, 1) if doubling else None}


def run_pop(args):
    split = pop_split(args.g10, args.g9, args.g8 or 0, args.total)
    total, p10, p9, p8, low = split["total"], split["p10"], split["p9"], split["p8"], split["low"]
    growth = pop_growth(args.g10, args.prev_g10, args.days) if args.prev_g10 is not None else None
    name = (args.grader or "psa").upper()
    warnings = []
    if total < 30:
        warnings.append("Only %d cards graded: the gem rate of such a small population says little." % total)
    if p10 >= Decimal("0.80"):
        warnings.append("At a gem rate of %s the 10 is the normal result. It is not scarce, the "
                        "premium over raw is thin, and a 9 is the losing outcome." % fmt_pct(p10))
    if growth and growth["months_to_double"] is not None and growth["months_to_double"] <= 12:
        warnings.append("At this pace the population of 10s doubles in about %s months. A population "
                        "that grows fast pulls the premium of a 10 down." % growth["months_to_double"])
    f10, f9, f8 = pop_flags(p10, p9, p8)
    flags = "--p10 %s --p9 %s" % (f10, f9)
    if args.g8 is not None:
        flags += " --p8 %s" % f8
    q4 = Decimal("0.0001")
    payload = {
        "command": "pop", "grader": name, "as_of": args.as_of, "source": args.source,
        "counts": {"10": args.g10, "9": args.g9, "8": args.g8 or 0, "total": total},
        "gem_rate": p10.quantize(q4),
        "split": {"10": p10.quantize(q4), "9": p9.quantize(q4), "8": p8.quantize(q4),
                  "lower": low.quantize(q4)},
        "growth": growth, "ev_flags": flags, "warnings": warnings,
    }
    if args.json:
        print(json.dumps(jsonable(payload), indent=2))
        return 0
    out = []
    out.append("POPULATION: %s, user-supplied counts%s%s" % (
        name, ", read %s" % args.as_of if args.as_of else ", date not given",
        ", source: %s" % args.source if args.source else ", source not given"))
    rows = [["grade", "count", "share"],
            ["10", "{:,}".format(args.g10), fmt_pct(p10)],
            ["9", "{:,}".format(args.g9), fmt_pct(p9)]]
    if args.g8 is not None:
        rows.append(["8", "{:,}".format(args.g8), fmt_pct(p8)])
    rows.append(["lower or other", "{:,}".format(total - split["known"]), fmt_pct(low)])
    rows.append(["total graded", "{:,}".format(total), "100.0%"])
    out.extend(table(rows, right=(1, 2)))
    out.append("")
    out.append("Gem rate: %s of the copies that were sent in came back a 10." % fmt_pct(p10))
    out.append("That is the rate for copies people chose to send. A copy picked at random does "
               "worse. A copy you screened (centering, corners, edges, surface) can match it. "
               "It is a starting point, never a promise for your card.")
    if growth:
        out.append("")
        out.append("Growth: %s new 10s in %d days (%s), about %s per month%s." % (
            "{:,}".format(growth["added"]), growth["days"],
            fmt_pct(Decimal(str(growth["growth_over_period"])), 1, sign=True),
            fmt_pct(Decimal(str(growth["growth_per_month"])), 1, sign=True),
            "; at this pace the count doubles in about %s months" % growth["months_to_double"]
            if growth["months_to_double"] else ""))
    out.append("")
    out.append("Starting chances for grade.py ev (lower the 10 for a copy with any flaw):")
    out.append("  " + flags)
    if warnings:
        out.append("")
        out.append("WARNINGS")
        out.extend("  - " + w for w in warnings)
    print("\n".join(out))
    return 0


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------

def add_common(p):
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--today", help="override today's date (YYYY-MM-DD), for the stale check")
    p.add_argument("--refs", help="folder holding graders.json and centering.json "
                                  "(default: ../references next to this script)")


def add_money_args(p, with_probs):
    p.add_argument("--card", help="free text naming the exact version, e.g. "
                                  "'OP05-119 Luffy manga, English'. Printed, and its code is "
                                  "looked up in the Bountypedia index to list the versions")
    p.add_argument("--raw", required=True, help="price the card sells for raw today (before fees)")
    p.add_argument("--v10", required=True, help="price of a 10 (sold, not asked)")
    p.add_argument("--v9", required=True, help="price of a 9")
    p.add_argument("--v8", help="price of an 8")
    p.add_argument("--vlow", help="price if it grades lower than the grades given "
                                  "(default: the lowest of raw and the graded prices)")
    if with_probs:
        p.add_argument("--p10", required=True, help="chance of a 10 for THIS copy: 0.55 or 55%%")
        p.add_argument("--p9", required=True, help="chance of a 9")
        p.add_argument("--p8", help="chance of an 8 (with --v8)")
        p.add_argument("--months", help="lock-up in months, if you know better than the tier estimate")
        p.add_argument("--margin", help="minimum difference, as a share of the raw sale, to call it "
                                        "(default 0.10)")
    else:
        p.add_argument("--share9", help="share of the misses that grade 9 (default 1: all of them); "
                                        "the rest goes to --v8, or to --vlow")
    p.add_argument("--grader", help="psa, cgc, bgs, tag or ars")
    p.add_argument("--tier", help="tier id from 'grade.py tiers' (default: cheapest tier that "
                                  "covers the declared value)")
    p.add_argument("--fee", help="your own grading fee per card; replaces the table and the cap check")
    p.add_argument("--declared", help="declared value (default: the raw price)")
    p.add_argument("--no-upcharge", action="store_true",
                   help="bill the chosen tier's price whatever the graded value is")
    p.add_argument("--sell-fee", help="selling fee rate on the graded sale (default 0.1325)")
    p.add_argument("--sell-fee-over", nargs=2, metavar=("THRESHOLD", "RATE"),
                   help="lower rate above a threshold, e.g. 7500 0.0235")
    p.add_argument("--raw-fee", help="selling fee rate on the raw sale (default: same as --sell-fee; "
                                     "0 for a cash sale or a purchase cost)")
    p.add_argument("--ship", help="shipping and insurance to the grader and back, per card (default 25 USD)")
    p.add_argument("--transit-days", type=int, default=DEFAULT_TRANSIT_DAYS,
                   help="days in the post, both ways, added to the turnaround (default 14)")
    p.add_argument("--currency", help="currency of your amounts (default: the grader's). Nothing is "
                                      "converted: with another currency than the grader's, give "
                                      "your own --fee and --ship in that currency")
    p.add_argument("--as-of", help="date of your price data, e.g. 2026-12-20")
    p.add_argument("--raw-source", help="where the raw price comes from, e.g. 'eBay sold, median'")
    p.add_argument("--graded-source", help="where the graded prices come from")
    p.add_argument("--n-raw", type=int, help="number of raw sales behind --raw")
    p.add_argument("--n10", type=int, help="number of sales behind --v10")
    p.add_argument("--n9", type=int, help="number of sales behind --v9")
    p.add_argument("--n8", type=int, help="number of sales behind --v8")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="grade.py",
        description="Grade it or sell it raw: expected value, break-even gem rate, centering "
                    "limits and grading tiers. No network. Part of The Bounty skill by "
                    "Bountypedia (unofficial, for the ONE PIECE CARD GAME).")
    parser.add_argument("--version", action="version", version="bounty-grade grade.py " + VERSION)
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("ev", help="expected value of grading versus selling raw now")
    add_money_args(p, True)
    add_common(p)
    p.set_defaults(func=run_ev)

    p = sub.add_parser("breakeven", help="the gem rate grading needs")
    add_money_args(p, False)
    add_common(p)
    p.set_defaults(func=run_breakeven)

    p = sub.add_parser("centering", help="centering ratios and the grade each grader's limits allow")
    p.add_argument("--front", nargs=4, required=True, metavar=("L", "R", "T", "B"),
                   help="front borders: left right top bottom, any unit")
    p.add_argument("--back", nargs=4, metavar=("L", "R", "T", "B"), help="back borders, same order")
    p.add_argument("--precision", help="your measuring error on each border, same unit (e.g. 0.1)")
    p.add_argument("--tolerance", help="points of tolerance on a limit (default 0.5, from centering.json)")
    p.add_argument("--grader", help="only this grader (psa, cgc, bgs, tag)")
    add_common(p)
    p.set_defaults(func=run_centering)

    p = sub.add_parser("tiers", help="grading tiers, caps, dates and sources")
    p.add_argument("--grader", help="only this grader")
    p.add_argument("--value", help="declared value: which tier does it need")
    add_common(p)
    p.set_defaults(func=run_tiers)

    p = sub.add_parser("pop", help="gem rate and grade split from a population row")
    p.add_argument("--g10", type=int, required=True, help="number of 10s")
    p.add_argument("--g9", type=int, required=True, help="number of 9s")
    p.add_argument("--g8", type=int, help="number of 8s")
    p.add_argument("--total", type=int, help="total graded (default: the sum of the counts given)")
    p.add_argument("--prev-g10", type=int, help="number of 10s at an earlier reading")
    p.add_argument("--days", type=int, help="days between the two readings")
    p.add_argument("--grader", help="whose population this is (default psa)")
    p.add_argument("--as-of", help="date the counts were read")
    p.add_argument("--source", help="where they were read, e.g. 'PSA pop report, my browser'")
    add_common(p)
    p.set_defaults(func=run_pop)
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except GradeError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 2
    except KeyboardInterrupt:
        sys.stderr.write("error: stopped.\n")
        return 1
    except Exception as exc:  # never a traceback: one plain line and an exit code
        sys.stderr.write("error: unexpected failure (%s: %s). Nothing was computed.\n"
                         % (type(exc).__name__, exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
