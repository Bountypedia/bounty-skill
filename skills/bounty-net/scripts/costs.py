#!/usr/bin/env python3
"""bounty-net: the cost engine of the Bounty skill (ONE PIECE CARD GAME, unofficial).

What the seller keeps after fees, what a cross-border buy really costs, and the
price needed to break even. Arithmetic on dated, sourced tables. Nothing is
bought, listed or sold by this tool.

Commands
  net        what you keep on one venue, every fee line shown
  compare    the same card on several venues, net side by side, ranked
  breakeven  listing price needed to get your money back, or to reach a target
  landed     landed cost of a cross-border buy (shipping, proxy, duty, VAT)
  tables     every fee table with source, checked date and status
  fx         one exchange rate with its source and date

Formulas
  buyer pays   = price + shipping charged
  order total  = buyer pays * (1 + buyer tax rate)        (fee base on some venues)
  net          = price + shipping charged - fees - your shipping cost - other costs
  profit       = net - buy price
  return on cost = profit / buy price ; margin on sale = profit / price
  break-even   = lowest listing price where net >= buy price
  landed cost  = goods + shipping + proxy fees + duty + VAT + handling + other
  duty         = duty rate * duty base     (base: goods + shipping unless stated)
  VAT          = VAT rate * (goods + shipping + duty)

Rules
  Money math uses Decimal. Each fee line is rounded to the currency's smallest
  unit the way a platform bills it, and totals are the sum of the printed lines.
  Rates are fractions: 0.2 is 20% ("20%" is accepted too).
  A fee with no sourced number is null in fees.json. The tool then stops and
  asks for a flag. It does not guess.
  Network: none, except one optional file, the ECB daily reference rates, when a
  conversion is needed and no --fx is given. Cached 20 hours. --offline uses the
  cache only. Timeout 10 seconds (env BOUNTY_TIMEOUT, in seconds).

Cache folder
  BOUNTY_CACHE if set, else ~/.cache/bounty-skill. When that folder cannot be
  written, bounty-skill in the system temp folder. When none can be written, the
  tool runs with no cache and prints one note line. A read never creates a folder.

Exit codes
  0 done. 2 a refused input: one line that starts with "STOP:" (a missing number
  also says which flag to give); also no command, a file that is not usable and an
  unexpected error, each in one STOP line. 3 the site refused (HTTP 403 or 429, a challenge
  page). 4 --offline and the file is not in the cache. 5 the network or the
  sandbox blocks the host. landed prints what it knows and exits 2 when a duty
  or VAT rate is missing. compare prints the venues it could compute and exits 4
  or 5 when the rate file could not be had.

Standard library only. Python 3.8+.
"""

import argparse
import datetime as _dt
import errno
import json
import os
import socket
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation, ROUND_DOWN, ROUND_HALF_UP, getcontext
from pathlib import Path

getcontext().prec = 34

VERSION = "0.1"
UA = "bounty-skill/0.1 (+https://bountypedia.com)"
TIMEOUT = 10  # seconds; env BOUNTY_TIMEOUT changes it
ECB_HOST = "www.ecb.europa.eu"
SOURCE_HOSTS = (ECB_HOST,)
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ECB_CACHE_NAME = "ecb-eurofxref-daily.xml"
ECB_TTL_HOURS = 20
ZERO_DECIMAL = {"JPY", "KRW"}
ASK = "unknown, ask the user"
DISCLAIMER = (
    "Estimate, not financial or tax advice. This is arithmetic on the numbers shown. "
    "A card can sell for less than you paid."
)
ZERO = Decimal(0)
ONE = Decimal(1)


# --------------------------------------------------------------------------- errors

class CostError(Exception):
    """Wrong or impossible input: a refused input. Exit code 2."""
    exit_code = 2
    kind = "refused_input"


class MissingInput(CostError):
    """A number the tool refuses to guess. Exit code 2."""
    exit_code = 2
    kind = "missing_input"


class NetStop(CostError):
    """The site said no (403, 429, challenge page). Never worked around. Exit code 3."""
    exit_code = 3
    kind = "site_refused"


class CacheMiss(CostError):
    """--offline and the file is not in the cache. Exit code 4."""
    exit_code = 4
    kind = "not_in_cache"


class NoNetwork(CostError):
    """The network or the sandbox blocks the host. Exit code 5."""
    exit_code = 5
    kind = "network_blocked"

    def __init__(self, message, detail=None):
        CostError.__init__(self, message)
        self.detail = detail


def blocked_sentence(host):
    """The fixed stop line of the three network tools, with the hosts this tool reads."""
    return "The sandbox or the network blocks %s. Allow %s, or run with --offline, or give --fx." % (
        host, ", ".join(SOURCE_HOSTS))


# --------------------------------------------------------------------------- numbers

def dec(text):
    """Parse a money amount. '1250', '1250.50', '1,250.50' are accepted."""
    if isinstance(text, Decimal):
        return text
    raw = str(text).strip().replace(" ", "")
    if "," in raw and "." in raw:
        raw = raw.replace(",", "")
    elif "," in raw:
        raise CostError(
            "amount '%s': write decimals with a dot and no thousands separator, for example 1250.50" % text
        )
    try:
        value = Decimal(raw)
    except InvalidOperation:
        if any(ch.isalpha() for ch in raw):
            raise CostError(
                "amount '%s' is not a number. Give the number alone: the currency goes in --currency. "
                "If this is a card code or a listing title: this tool takes prices, not cards. "
                "Find the exact version and its price with bounty first." % text
            )
        raise CostError("amount '%s' is not a number. Give digits only, for example 1250.50." % text)
    if not value.is_finite():
        raise CostError("amount '%s' is not a number" % text)
    return value


def money_arg(text):
    try:
        value = dec(text)
    except CostError as exc:
        raise argparse.ArgumentTypeError(str(exc))
    if value < 0:
        raise argparse.ArgumentTypeError("amount '%s' must not be negative" % text)
    return value


def rate_arg(text):
    """Parse a rate given as a fraction (0.2) or with a percent sign (20%)."""
    raw = str(text).strip()
    try:
        if raw.endswith("%"):
            value = Decimal(raw[:-1].strip()) / Decimal(100)
        else:
            value = Decimal(raw)
    except InvalidOperation:
        raise argparse.ArgumentTypeError("rate '%s' is not a number" % text)
    if not value.is_finite():
        raise argparse.ArgumentTypeError("rate '%s' is not a number" % text)
    if value < 0:
        raise argparse.ArgumentTypeError("rate '%s' must not be negative" % text)
    if value >= 1 and not raw.endswith("%"):
        raise argparse.ArgumentTypeError(
            "rate '%s': give a fraction, for example 0.2 for 20%%, or write 20%%" % text
        )
    return value


CURRENCY_ALIASES = {"YEN": "JPY", "EURO": "EUR", "EUROS": "EUR"}


def cur_code(text):
    """A three-letter currency code. 'yen' becomes JPY, so that yen are never shown with cents."""
    raw = str(text).strip().upper()
    raw = CURRENCY_ALIASES.get(raw, raw)
    if len(raw) != 3 or not raw.isalpha() or not raw.isascii():
        raise CostError("currency '%s': give the three-letter code, for example USD, EUR, JPY, GBP, MYR." % text)
    return raw


def minor_digits(currency):
    return 0 if (currency or "").upper() in ZERO_DECIMAL else 2


def unit_of(currency):
    return ONE.scaleb(-minor_digits(currency))


def q(amount, currency, rounding=ROUND_HALF_UP):
    """Round to the smallest unit of the currency."""
    return amount.quantize(unit_of(currency), rounding=rounding)


def money(amount, currency):
    amount = q(amount, currency)
    return "{:,}".format(amount) + " " + currency


def neg(amount, currency):
    """A deduction: shown with a minus sign unless it is zero."""
    return money(amount, currency) if q(amount, currency) == 0 else "-" + money(amount, currency)


def pct(rate, places=2):
    value = (rate * 100).quantize(ONE.scaleb(-places), rounding=ROUND_HALF_UP)
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text + "%"


def plain(amount):
    text = format(amount, "f")
    return text


# --------------------------------------------------------------------------- tables

def default_fees_path():
    return Path(__file__).resolve().parent.parent / "references" / "fees.json"


def load_fees(path=None):
    chosen = path or os.environ.get("BOUNTY_FEES") or default_fees_path()
    chosen = Path(chosen)
    if not chosen.exists():
        raise CostError(
            "fee tables not found at %s. They ship with the skill in references/fees.json; "
            "pass --fees PATH if you moved them." % chosen.as_posix()
        )
    try:
        with chosen.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (ValueError, OSError) as exc:
        raise CostError("fee tables at %s cannot be read as JSON (%s)." % (chosen.as_posix(), exc))
    if not isinstance(data, dict) or not isinstance(data.get("venues"), dict) or not isinstance(data.get("import"), dict):
        raise CostError(
            "fee tables at %s have no 'venues' and 'import' sections. Start from the references/fees.json "
            "that ships with the skill." % chosen.as_posix()
        )
    for part in ("eu", "destinations", "defaults"):
        if not isinstance(data["import"].get(part), dict):
            raise CostError("fee tables at %s: the 'import' section has no '%s' part." % (chosen.as_posix(), part))
    data["_path"] = chosen.as_posix()
    return data


def today_date(text=None):
    raw = text or os.environ.get("BOUNTY_TODAY")
    if raw:
        try:
            return _dt.date.fromisoformat(raw)
        except ValueError:
            raise CostError("--today '%s' is not a date like 2026-12-21" % raw)
    return _dt.date.today()


def age_days(checked, today):
    try:
        return (today - _dt.date.fromisoformat(checked)).days
    except (TypeError, ValueError):
        return None


def stale_warnings(entries, today, limit):
    """entries: list of (label, checked). One warning line per stale entry."""
    out = []
    seen = set()
    for label, checked in entries:
        if not checked or (label, checked) in seen:
            continue
        seen.add((label, checked))
        days = age_days(checked, today)
        if days is None:
            out.append("%s: the checked date '%s' cannot be read. Check the source." % (label, checked))
        elif days > limit:
            out.append(
                "%s: checked %s, %d days ago (limit %d). Fees change: read the source again before you rely on it."
                % (label, checked, days, limit)
            )
    return out


def walk_checked(node, trail=""):
    """Yield (label, entry) for every dict that carries a source and a checked date."""
    if isinstance(node, dict):
        if "checked" in node and "source" in node:
            yield trail, node
        for key, value in node.items():
            if key.startswith("_") or not isinstance(value, (dict, list)):
                continue
            step = trail if key == "fees" else ((trail + " / " + key) if trail else key)
            for found in walk_checked(value, step):
                yield found
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, dict):
                name = item.get("label") or item.get("id") or ""
                for found in walk_checked(item, (trail + " / " + name) if name else trail):
                    yield found


def norm_key(text):
    return str(text).strip().lower().replace("_", "-").replace(" ", "-")


def resolve_venue(fees, name, currency=None, fee_rate=None):
    key = norm_key(name)
    if key == "custom":
        if fee_rate is None:
            raise MissingInput(
                "--venue custom needs --fee-rate: the share the venue takes, as a fraction (0 if it takes nothing)."
            )
        if not currency:
            raise MissingInput("--venue custom needs --currency, for example --currency GBP.")
        return "custom", {
            "name": "Custom venue",
            "currency": currency.upper(),
            "seller_profile": "Fee supplied by you.",
            "good_for": "A venue that is not in the tables, with your own numbers.",
            "fees": [
                {
                    "id": "commission",
                    "label": "Commission",
                    "kind": "percent",
                    "base": "item",
                    "rate": None,
                    "overridable": True,
                    "rule": "User-supplied rate.",
                    "source": None,
                    "checked": None,
                    "status": "user-supplied",
                }
            ],
            "not_included": ["Anything you did not pass as a flag"],
            "notes": [],
        }
    venues = fees["venues"]
    for vid, venue in venues.items():
        names = [vid] + [norm_key(a) for a in venue.get("aliases", [])]
        if key in names:
            venue = dict(venue)
            if venue.get("currency") is None:
                venue["currency"] = (currency or "USD").upper()
                venue["_currency_from_user"] = bool(currency)
                venue["_currency_defaulted"] = not currency
            return vid, venue
    raise CostError(
        "unknown venue '%s'. Known venues: %s, custom." % (name, ", ".join(sorted(venues)))
    )


BASE_LABEL = {
    "item": "sale price",
    "item_plus_shipping": "sale price + shipping charged",
    "order_total": "order total (sale price + shipping charged + buyer tax)",
    "goods": "goods price",
}


# --------------------------------------------------------------------------- sale math

def fee_amount(line, bases, currency, fee_rate=None, range_end="high"):
    """Return (amount, facts) for one fee line. Raises MissingInput on a null number."""
    kind = line.get("kind")
    base_name = line.get("base", "item")
    base = bases.get(base_name, bases["item"])
    facts = {"base": base_name, "base_amount": base, "user_supplied": False, "from_range": None}
    rounding = ROUND_DOWN if line.get("round") == "down" else ROUND_HALF_UP
    if kind == "percent":
        if line.get("overridable") and fee_rate is not None:
            amount = base * fee_rate
            facts["user_supplied"] = True
            facts["rate"] = fee_rate
        elif line.get("tiers"):
            amount = ZERO
            floor = ZERO
            for tier in line["tiers"]:
                ceiling = dec(tier["up_to"]) if tier.get("up_to") is not None else None
                if ceiling is None or base <= ceiling:
                    part = base - floor
                else:
                    part = ceiling - floor
                if part > 0:
                    amount += part * dec(tier["rate"])
                if ceiling is None or base <= ceiling:
                    break
                floor = ceiling
        elif line.get("rate") is not None:
            facts["rate"] = dec(line["rate"])
            amount = base * facts["rate"]
        elif line.get("rate_range"):
            low, high = [dec(x) for x in line["rate_range"]]
            facts["from_range"] = (low, high)
            facts["rate"] = high if range_end == "high" else low
            amount = base * facts["rate"]
        else:
            raise MissingInput(_missing_fee_text(line))
        if line.get("cap") is not None:
            cap = dec(line["cap"])
            if amount > cap:
                amount = cap
                facts["capped"] = cap
        if line.get("plus_fixed") is not None:
            amount += dec(line["plus_fixed"])
    elif kind == "fixed":
        if line.get("bands"):
            amount = None
            for band in line["bands"]:
                if band.get("up_to") is None or base <= dec(band["up_to"]):
                    amount = dec(band["amount"])
                    break
        elif line.get("amount") is not None:
            amount = dec(line["amount"])
        else:
            raise MissingInput(_missing_fee_text(line))
    else:
        raise CostError("fees.json: unknown fee kind '%s' in line '%s'" % (kind, line.get("id")))
    return q(amount, currency, rounding), facts


def _missing_fee_text(line):
    return "%s: %s. %s" % (line.get("label", line.get("id")), ASK, line.get("rule", ""))


def compute_sale(venue, price, shipping_charged=ZERO, buyer_tax_rate=ZERO, fee_rate=None,
                 fee_fixed=None, include_payout=False, range_end="high", flag="--fee-rate"):
    """Fees and what is left on one sale. All amounts in the venue currency."""
    currency = venue["currency"]
    buyer_pays = price + shipping_charged
    bases = {
        "item": price,
        "item_plus_shipping": buyer_pays,
        "order_total": buyer_pays * (ONE + buyer_tax_rate),
    }
    lines = []
    skipped = []
    for line in venue.get("fees", []):
        if line.get("applies") == "per_payout" and not include_payout:
            skipped.append(line)
            continue
        try:
            amount, facts = fee_amount(line, bases, currency, fee_rate=fee_rate, range_end=range_end)
        except MissingInput as exc:
            text = "%s: %s Give %s, a fraction such as 0.10 for 10%%." % (venue["name"], exc, flag)
            if line.get("note"):
                text += " Note: " + line["note"]
            raise MissingInput(text)
        rule = line.get("rule", "")
        status = line.get("status")
        source = line.get("source")
        checked = line.get("checked")
        if facts["user_supplied"]:
            rule = "User-supplied rate: %s of the %s." % (pct(facts["rate"]), BASE_LABEL.get(facts["base"], facts["base"]))
            if line.get("cap") is not None:
                rule += " The table cap of %s still applies." % money(dec(line["cap"]), currency)
            status, source, checked = "user-supplied", None, None
        elif facts["from_range"]:
            low, high = facts["from_range"]
            rule += " Used here: %s, the %s end of the published range %s to %s." % (
                pct(facts["rate"]), "top" if range_end == "high" else "bottom", pct(low), pct(high))
        lines.append({
            "id": line.get("id"),
            "label": line.get("label", line.get("id")),
            "amount": amount,
            "base": facts["base"],
            "base_amount": q(facts["base_amount"], currency),
            "rule": rule,
            "source": source,
            "checked": checked,
            "status": status,
            "note": None if facts["user_supplied"] else line.get("note"),
            "from_range": [plain(x) for x in facts["from_range"]] if facts["from_range"] else None,
        })
    if fee_rate is not None and fee_rate > 0 and not any(l.get("overridable") for l in venue.get("fees", [])):
        # A venue with no commission line of its own (local cash sale): the rate
        # the user gave is charged on the sale price. It is never dropped in silence.
        lines.append({
            "id": "user_rate_fee", "label": "Fee at your rate", "amount": q(price * fee_rate, currency),
            "base": "item", "base_amount": q(price, currency),
            "rule": "User-supplied rate: %s of the sale price. This venue has no fee line of its own in the table." % pct(fee_rate),
            "source": None, "checked": None, "status": "user-supplied", "note": None, "from_range": None,
        })
    if fee_fixed is not None and fee_fixed > 0:
        lines.append({
            "id": "user_fixed_fee", "label": "Extra fixed fee", "amount": q(fee_fixed, currency),
            "base": "item", "base_amount": q(price, currency),
            "rule": "User-supplied fixed fee per sale.", "source": None, "checked": None,
            "status": "user-supplied", "note": None, "from_range": None,
        })
    total = sum((l["amount"] for l in lines), ZERO)
    return {
        "currency": currency,
        "price": price,
        "shipping_charged": shipping_charged,
        "buyer_pays": buyer_pays,
        "order_total": bases["order_total"],
        "fee_lines": lines,
        "total_fees": total,
        "skipped_lines": skipped,
    }


def net_of(sale, shipping_cost=ZERO, other=ZERO):
    return sale["price"] + sale["shipping_charged"] - sale["total_fees"] - shipping_cost - other


def solve_price(gap, currency):
    """Lowest price, in the smallest currency unit, where gap(price) >= 0."""
    unit = unit_of(currency)

    def g(n):
        return gap(unit * n)

    if g(0) >= 0:
        return ZERO
    hi = 1
    for _ in range(90):
        if g(hi) >= 0:
            break
        hi *= 2
    else:
        raise CostError(
            "no listing price reaches this target: fees and the target margin together take 100% of the price or more."
        )
    lo = hi // 2
    while hi - lo > 1:
        mid = (hi + lo) // 2
        if g(mid) >= 0:
            hi = mid
        else:
            lo = mid
    return unit * hi


def price_for_target(venue, buy_price, target_margin=ZERO, margin_basis="cost", shipping_charged=ZERO,
                     shipping_cost=ZERO, other=ZERO, buyer_tax_rate=ZERO, fee_rate=None, fee_fixed=None,
                     include_payout=False):
    """Listing price where profit >= target margin. Margin basis: 'cost' or 'sale'."""
    def gap(price):
        sale = compute_sale(venue, price, shipping_charged, buyer_tax_rate, fee_rate, fee_fixed, include_payout)
        profit = net_of(sale, shipping_cost, other) - buy_price
        if margin_basis == "sale":
            return profit - target_margin * price
        return profit - target_margin * buy_price

    return solve_price(gap, venue["currency"])


def sale_assumptions(venue, vid, sale, buyer_tax_rate, include_payout):
    out = [
        "The sale price, shipping and buy price are your numbers (user-supplied). If the price comes from an asking price, the card may sell for less.",
        "One item sold in one order.",
    ]
    if venue.get("seller_profile"):
        out.append("Seller profile: %s" % venue["seller_profile"])
    uses_total = any(l.get("base") == "order_total" for l in venue.get("fees", []))
    if uses_total and buyer_tax_rate == 0:
        out.append(
            "Buyer tax at checkout: 0%%. %s charges fees on the total the buyer pays, tax included, so the real fee is higher when tax applies. Add --buyer-tax-rate (for example 0.08) to see it."
            % venue["name"]
        )
    elif uses_total:
        out.append("Buyer tax at checkout: %s (user-supplied). It raises the fee base, and it is not your money." % pct(buyer_tax_rate))
    for line in sale["fee_lines"]:
        if line.get("from_range"):
            out.append(
                "%s: your real rate is not known. The top of the published range was used, which is the cautious case. Give --fee-rate with the rate shown in your seller account."
                % line["label"]
            )
    for line in sale["skipped_lines"]:
        out.append("%s is not counted (%s). Pass --include-payout to count it once." % (line["label"], line["rule"]))
    if venue.get("_currency_from_user"):
        out.append("Currency: %s, taken from --currency." % venue["currency"])
    elif venue.get("_currency_defaulted"):
        out.append(
            "Currency: %s by default. This venue has no currency of its own: pass --currency, for example --currency MYR."
            % venue["currency"]
        )
    out.append("Each fee line is rounded to the smallest unit of %s. The total is the sum of the lines." % venue["currency"])
    out.append("Income tax or VAT you may owe on your sales is not included.")
    return out


def run_net(fees, args, today):
    vid, venue = resolve_venue(fees, args.venue, args.currency, args.fee_rate)
    cur = venue["currency"]
    if args.currency and args.currency.upper() != cur:
        raise CostError(
            "%s pays out in %s. Give the amounts in %s, or use 'compare --currency %s' to convert."
            % (venue["name"], cur, cur, args.currency.upper())
        )
    sale = compute_sale(venue, args.price, args.shipping_charged, args.buyer_tax_rate, args.fee_rate,
                        args.fee_fixed, args.include_payout)
    net = net_of(sale, args.shipping_cost, args.other)
    result = {
        "command": "net",
        "venue": vid,
        "venue_name": venue["name"],
        "currency": cur,
        "today": today.isoformat(),
        "inputs": {
            "price": q(args.price, cur), "shipping_charged": q(args.shipping_charged, cur),
            "shipping_cost": q(args.shipping_cost, cur), "other": q(args.other, cur),
            "buy_price": q(args.buy_price, cur) if args.buy_price is not None else None,
            "buyer_tax_rate": args.buyer_tax_rate, "kind": "user-supplied",
        },
        "buyer_pays": q(sale["buyer_pays"], cur),
        "fee_lines": sale["fee_lines"],
        "total_fees": sale["total_fees"],
        "fee_share_of_price": (sale["total_fees"] / args.price) if args.price > 0 else None,
        "net": q(net, cur),
        "good_for": venue.get("good_for"),
        "not_included": list(venue.get("not_included", [])),
        "venue_notes": list(venue.get("notes", [])),
    }
    if any(l.get("from_range") for l in sale["fee_lines"]):
        best = compute_sale(venue, args.price, args.shipping_charged, args.buyer_tax_rate, args.fee_rate,
                            args.fee_fixed, args.include_payout, range_end="low")
        result["net_if_lowest_rate"] = q(net_of(best, args.shipping_cost, args.other), cur)
    if args.buy_price is not None:
        profit = net - args.buy_price
        result["profit"] = q(profit, cur)
        result["return_on_cost"] = (profit / args.buy_price) if args.buy_price > 0 else None
        result["margin_on_sale"] = (profit / args.price) if args.price > 0 else None
        result["breakeven_price"] = price_for_target(
            venue, args.buy_price, ZERO, "cost", args.shipping_charged, args.shipping_cost, args.other,
            args.buyer_tax_rate, args.fee_rate, args.fee_fixed, args.include_payout)
    result["assumptions"] = sale_assumptions(venue, vid, sale, args.buyer_tax_rate, args.include_payout)
    result["warnings"] = stale_warnings(
        [("%s / %s" % (venue["name"], l["label"]), l["checked"]) for l in sale["fee_lines"]],
        today, int(fees.get("stale_after_days", 30)))
    unverified = [l["label"] for l in sale["fee_lines"] if l["status"] == "third-party, verify"]
    if unverified:
        result["warnings"].append(
            "Not read on the official page (third-party, verify): %s. Check the source before a large sale." % ", ".join(unverified))
    result["disclaimer"] = DISCLAIMER
    return result, 0


def run_breakeven(fees, args, today):
    vid, venue = resolve_venue(fees, args.venue, args.currency, args.fee_rate)
    cur = venue["currency"]
    if args.currency and args.currency.upper() != cur:
        raise CostError("%s pays out in %s. Give the amounts in %s." % (venue["name"], cur, cur))
    common = dict(shipping_charged=args.shipping_charged, shipping_cost=args.shipping_cost, other=args.other,
                  buyer_tax_rate=args.buyer_tax_rate, fee_rate=args.fee_rate, fee_fixed=args.fee_fixed,
                  include_payout=args.include_payout)

    def check(price):
        sale = compute_sale(venue, price, args.shipping_charged, args.buyer_tax_rate, args.fee_rate,
                            args.fee_fixed, args.include_payout)
        net = net_of(sale, args.shipping_cost, args.other)
        return sale, {"price": q(price, cur), "total_fees": sale["total_fees"], "net": q(net, cur),
                      "profit": q(net - args.buy_price, cur)}

    be_price = price_for_target(venue, args.buy_price, ZERO, "cost", **common)
    sale, be = check(be_price)
    result = {
        "command": "breakeven",
        "venue": vid,
        "venue_name": venue["name"],
        "currency": cur,
        "today": today.isoformat(),
        "inputs": {
            "buy_price": q(args.buy_price, cur), "shipping_charged": q(args.shipping_charged, cur),
            "shipping_cost": q(args.shipping_cost, cur), "other": q(args.other, cur),
            "buyer_tax_rate": args.buyer_tax_rate, "kind": "user-supplied",
        },
        "breakeven": be,
        "markup_needed": ((be_price / args.buy_price) - ONE) if args.buy_price > 0 else None,
        "fee_lines": sale["fee_lines"],
    }
    if args.target_margin is not None:
        t_price = price_for_target(venue, args.buy_price, args.target_margin, args.margin_basis, **common)
        _, target = check(t_price)
        target["target_margin"] = args.target_margin
        target["margin_basis"] = args.margin_basis
        target["meaning"] = (
            "profit of at least %s of the %s" % (pct(args.target_margin), "sale price" if args.margin_basis == "sale" else "buy price")
        )
        result["target"] = target
    assumptions = sale_assumptions(venue, vid, sale, args.buyer_tax_rate, args.include_payout)
    assumptions.insert(1, "The buy price is your full cost of the card. For an import, use the landed cost from 'costs.py landed'.")
    assumptions.append("A listing price is a price you ask. The card may sell lower or not at all.")
    result["assumptions"] = assumptions
    result["not_included"] = list(venue.get("not_included", []))
    result["warnings"] = stale_warnings(
        [("%s / %s" % (venue["name"], l["label"]), l["checked"]) for l in sale["fee_lines"]],
        today, int(fees.get("stale_after_days", 30)))
    unverified = [l["label"] for l in sale["fee_lines"] if l["status"] == "third-party, verify"]
    if unverified:
        result["warnings"].append(
            "Not read on the official page (third-party, verify): %s." % ", ".join(unverified))
    result["disclaimer"] = DISCLAIMER
    return result, 0


# --------------------------------------------------------------------------- network (one door)

def home_dir():
    """The home folder, or None when the system cannot say (no HOME, no passwd entry)."""
    try:
        return Path.home()
    except (RuntimeError, KeyError, OSError):
        return None


def temp_cache_dir():
    """The fallback cache folder: bounty-skill in the system temp folder, or None.

    When no temp folder can be written, Python offers the current folder: that is
    the user's project, so it is not used.
    """
    try:
        temp = Path(tempfile.gettempdir())
        if temp.resolve() == Path.cwd().resolve():
            return None
        return temp / "bounty-skill"
    except (OSError, RuntimeError):
        return None


def cache_dirs():
    """Cache folders in order of preference. Nothing is created here."""
    folders = []
    root = os.environ.get("BOUNTY_CACHE")
    if root:
        folders.append(Path(root))
    else:
        home = home_dir()
        if home is not None:
            folders.append(home / ".cache" / "bounty-skill")
    temp = temp_cache_dir()
    if temp is not None and temp not in folders:
        folders.append(temp)
    return folders


def can_write(folder):
    """True when this folder could be written: it is a folder this user may write, or the
    nearest folder above it that exists is one. Nothing is created."""
    path = Path(folder)
    try:
        while not path.exists():
            if path.parent == path:
                return False
            path = path.parent
        return path.is_dir() and os.access(str(path), os.W_OK)
    except OSError:
        return False


def read_dirs():
    """The folders a cached file is read from. A folder named by BOUNTY_CACHE is read alone,
    as in prices.py and japan.py, unless it cannot be written: then this tool writes in the
    temp folder, and reads it too."""
    folders = cache_dirs()
    root = os.environ.get("BOUNTY_CACHE")
    if root and folders and can_write(folders[0]):
        return folders[:1]
    return folders


def cache_dir():
    """The preferred cache folder (it may not exist yet), or None when no folder is known."""
    folders = cache_dirs()
    return folders[0] if folders else None


def _owned_by_me(folder):
    """The temp folder is shared on some systems: use it only when this user owns it."""
    if not hasattr(os, "getuid"):
        return True
    try:
        return folder.stat().st_uid == os.getuid()
    except OSError:
        return False


def _trusted(folder):
    temp = temp_cache_dir()
    if temp is not None and folder == temp:
        return _owned_by_me(folder)
    return True


def find_cached(cache_name):
    """Path of a cached file in the first cache folder that holds it, or None. Never creates a folder."""
    for folder in read_dirs():
        target = folder / cache_name
        try:
            if target.is_file() and _trusted(folder):
                return target
        except OSError:
            continue
    return None


_CACHE_STATE = {"key": None, "folder": None}


def writable_cache_dir():
    """The first cache folder that can be created and written, or None. Prints one note when none can."""
    folders = cache_dirs()
    key = tuple(f.as_posix() for f in folders)
    if _CACHE_STATE["key"] == key:
        return _CACHE_STATE["folder"]
    _CACHE_STATE["key"] = key
    _CACHE_STATE["folder"] = None
    tried = []
    for folder in folders:
        tried.append(folder.as_posix())
        try:
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not _trusted(folder):
                continue
            probe = folder / (".write-test-%d" % os.getpid())
            probe.write_bytes(b"")
            probe.unlink()
        except OSError:
            continue
        _CACHE_STATE["folder"] = folder
        return folder
    print("Note: no cache folder can be written (tried: %s). Running with no cache. "
          "Set BOUNTY_CACHE to a folder you can write." % ("; ".join(tried) or "none known"), file=sys.stderr)
    return None


def timeout_seconds():
    """10 seconds, or BOUNTY_TIMEOUT when it is a number above zero. Anything else is ignored."""
    raw = os.environ.get("BOUNTY_TIMEOUT")
    if raw:
        try:
            value = float(raw.strip())
        except ValueError:
            return TIMEOUT
        if value > 0 and value == value and value != float("inf"):
            return value
    return TIMEOUT


_BLOCKED_ERRNOS = set(code for code in (
    getattr(errno, "ECONNREFUSED", None), getattr(errno, "ENETUNREACH", None),
    getattr(errno, "EHOSTUNREACH", None), getattr(errno, "EACCES", None), getattr(errno, "EPERM", None),
    getattr(errno, "ETIMEDOUT", None),
    10013, 10051, 10060, 10061, 10065,  # Windows: access denied, network or host unreachable, timeout, refused
) if code is not None)


def blocked_kind(exc):
    """'timeout', 'blocked' or None: does this error mean the network or a sandbox stops the host?"""
    reason = getattr(exc, "reason", None)
    for item in (exc, reason):
        if item is None or isinstance(item, str):
            continue
        if isinstance(item, ssl.SSLError):
            return None  # a certificate problem is not a blocked host, even with errno 1
        if isinstance(item, (socket.timeout, TimeoutError)):
            return "timeout"
        if isinstance(item, (socket.gaierror, ConnectionRefusedError)):
            return "blocked"
        if isinstance(item, OSError) and getattr(item, "errno", None) in _BLOCKED_ERRNOS:
            return "timeout" if item.errno in (getattr(errno, "ETIMEDOUT", -1), 10060) else "blocked"
    text = ("%s %s" % (exc, reason or "")).lower()
    if "timed out" in text:
        return "timeout"
    if "tunnel connection failed" in text or "name or service not known" in text \
            or "nodename nor servname" in text or "getaddrinfo failed" in text \
            or "temporary failure in name resolution" in text:
        return "blocked"
    return None


def _try_write(path, data):
    try:
        path.write_bytes(data)
        return True
    except OSError:
        return False


def http_get(url, cache_name, ttl_hours, offline=False, min_interval=1.0, validate=None):
    """The only network door of this tool. Returns (bytes, info).

    Disk cache with a TTL, an honest user agent, at least min_interval seconds
    between requests to one host, one retry at most, and a full stop on 403,
    429 or a challenge page. --offline reads the cache only. validate(body) is
    called before the cache is written: when it raises, nothing is cached.
    A read never creates a folder. When no cache folder can be written, the
    tool runs with no cache.
    """
    host = urllib.parse.urlparse(url).netloc
    cached = find_cached(cache_name)
    if cached is not None:
        try:
            age_h = (time.time() - cached.stat().st_mtime) / 3600.0
            if offline or age_h < ttl_hours:
                return cached.read_bytes(), {"from_cache": True, "age_hours": round(age_h, 1),
                                             "path": cached.as_posix()}
        except OSError:
            pass
    if offline:
        raise CacheMiss(
            "--offline: no cached copy of %s in %s. Run once without --offline, or give the rate with --fx."
            % (url, "; ".join(f.as_posix() for f in cache_dirs()) or "no cache folder")
        )
    folder = writable_cache_dir()
    stamp = folder / (".last-request-" + host.replace(":", "_")) if folder is not None else None
    if stamp is not None:
        try:
            wait = min_interval - (time.time() - stamp.stat().st_mtime)
        except OSError:
            wait = 0
        if 0 < wait <= min_interval:
            time.sleep(wait)
    body = None
    problem = None
    blocked = None
    for attempt in (1, 2):
        if stamp is not None:
            _try_write(stamp, str(time.time()).encode("utf-8"))
        request = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds()) as response:
                body = response.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                raise NetStop(
                    "%s answered HTTP %d. The tool stops here and does not work around it. Give the number by hand (--fx)."
                    % (host, exc.code)
                )
            problem = "HTTP %d" % exc.code
            blocked = None
            if exc.code < 500:
                break
        except (urllib.error.URLError, OSError) as exc:
            problem = " ".join(str(getattr(exc, "reason", exc)).split())
            blocked = blocked_kind(exc)
            if blocked:
                # a refused tunnel, a name that does not resolve, a refused connection, a timeout:
                # a second try gives the same answer and costs one more wait, as in prices.py and japan.py
                break
        if attempt == 1:
            time.sleep(max(min_interval, 1.0))
    if body is None:
        if blocked:
            raise NoNetwork(blocked_sentence(host), detail=problem)
        raise CostError("could not fetch %s (%s). Give the number by hand (--fx) or try again later."
                        % (url, problem))
    head = body[:2000].lower()
    if b"just a moment" in head or b"captcha" in head or b"attention required" in head:
        raise NetStop("%s answered with a challenge page. The tool stops here. Give the number by hand (--fx)." % host)
    if validate is not None:
        validate(body)
    if folder is not None and _try_write(folder / cache_name, body):
        return body, {"from_cache": False, "age_hours": 0.0, "path": (folder / cache_name).as_posix()}
    return body, {"from_cache": False, "age_hours": 0.0, "path": None}


def parse_ecb(body):
    """Return (date, {currency: units per 1 EUR})."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise CostError("the ECB file could not be read as XML. Give the rate with --fx.")
    date = None
    rates = {"EUR": ONE}
    for node in root.iter():
        if not node.tag.endswith("Cube"):
            continue
        if node.get("time"):
            date = node.get("time")
        if node.get("currency") and node.get("rate"):
            try:
                value = Decimal(node.get("rate"))
            except InvalidOperation:
                value = None
            if value is None or not value.is_finite() or value <= 0:
                raise CostError("the ECB file has a rate that is not a number (%s). Give the rate with --fx." % node.get("currency"))
            rates[node.get("currency").upper()] = value
    if date is None or len(rates) < 2:
        raise CostError("the ECB file has no rates in it. Give the rate with --fx.")
    return date, rates


class Fx(object):
    """Exchange rates: user-supplied pairs first, then the ECB daily reference file."""

    def __init__(self, pairs=None, offline=False, today=None):
        self.user = {}
        self.offline = offline
        self.today = today or _dt.date.today()
        self._ecb = None
        self._ecb_error = None
        self.used = {}
        self.warnings = []
        for item in pairs or []:
            for chunk in str(item).split(","):
                chunk = chunk.strip()
                if not chunk:
                    continue
                self._add_pair(chunk)

    def _add_pair(self, chunk):
        if "=" not in chunk:
            raise CostError("--fx '%s': write it as EUR/USD=1.07, meaning 1 EUR = 1.07 USD." % chunk)
        left, right = chunk.split("=", 1)
        left = left.strip().upper().replace("/", "").replace("-", "").replace(":", "")
        if len(left) != 6 or not left.isalpha():
            raise CostError("--fx '%s': write it as EUR/USD=1.07, meaning 1 EUR = 1.07 USD." % chunk)
        try:
            value = Decimal(right.strip())
        except InvalidOperation:
            raise CostError("--fx '%s': the rate is not a number." % chunk)
        if not value.is_finite():
            raise CostError("--fx '%s': the rate is not a number." % chunk)
        if value <= 0:
            raise CostError("--fx '%s': the rate must be above zero." % chunk)
        self.user[(left[:3], left[3:])] = value

    def _load_ecb(self):
        if self._ecb is None and self._ecb_error is not None:
            raise self._ecb_error  # one failed attempt per run, not one per venue
        if self._ecb is None:
            try:
                body, info = http_get(ECB_URL, ECB_CACHE_NAME, ECB_TTL_HOURS, offline=self.offline,
                                      validate=parse_ecb)
            except (NetStop, CacheMiss) as exc:
                self._ecb_error = exc
                raise
            except CostError as exc:
                old_copy = find_cached(ECB_CACHE_NAME)
                body = None
                if not self.offline and old_copy is not None:
                    try:
                        body = old_copy.read_bytes()
                    except OSError:
                        body = None
                if body is None:
                    self._ecb_error = exc
                    raise
                info = {"from_cache": True, "path": old_copy.as_posix()}
                self.warnings.append("The ECB file could not be refreshed (%s). The cached copy is used." % exc)
            date, rates = parse_ecb(body)
            self._ecb = (date, rates, info)
            days = age_days(date, self.today)
            if days is not None and days > 7:
                self.warnings.append(
                    "The ECB rates in use are dated %s, %d days ago. Give a fresh rate with --fx." % (date, days))
        return self._ecb

    def rate(self, src, dst):
        """How many dst for 1 src."""
        src, dst = src.upper(), dst.upper()
        if src == dst:
            return ONE
        if (src, dst) in self.user:
            value = self.user[(src, dst)]
            self.used[(src, dst)] = {"rate": value, "kind": "user-supplied rate", "date": None, "source": "--fx"}
            return value
        if (dst, src) in self.user:
            value = ONE / self.user[(dst, src)]
            self.used[(src, dst)] = {"rate": value, "kind": "user-supplied rate (inverted)", "date": None, "source": "--fx"}
            return value
        try:
            date, rates, _info = self._load_ecb()
        except NetStop:
            raise
        except NoNetwork as exc:
            raise NoNetwork("%s A %s to %s rate is needed: --fx %s/%s=RATE." % (exc, src, dst, src, dst),
                            detail=exc.detail)
        except CacheMiss as exc:
            raise CacheMiss("%s A %s to %s rate is needed: --fx %s/%s=RATE." % (exc, src, dst, src, dst))
        except CostError as exc:
            raise MissingInput(
                "A %s to %s rate is needed and none is available (%s). Give --fx %s/%s=RATE." % (src, dst, exc, src, dst))
        if src not in rates or dst not in rates:
            missing = src if src not in rates else dst
            raise MissingInput(
                "The ECB file has no rate for %s. Give --fx %s/%s=RATE." % (missing, src, dst))
        value = rates[dst] / rates[src]
        self.used[(src, dst)] = {
            "rate": value, "kind": "ECB euro reference rate (not a rate you can trade at)",
            "date": date, "source": ECB_URL,
        }
        return value

    def convert(self, amount, src, dst):
        return amount * self.rate(src, dst)

    def notes(self):
        out = []
        told = set()
        for (src, dst), info in sorted(self.used.items()):
            if (dst, src) in told:
                continue
            told.add((src, dst))
            rate = info["rate"]
            shown = rate.quantize(Decimal("0.000001")) if rate < 10 else rate.quantize(Decimal("0.0001"))
            text = "1 %s = %s %s, %s" % (src, format(shown.normalize(), "f"), dst, info["kind"])
            if info["date"]:
                text += " of %s" % info["date"]
            text += ". A bank, card or payment app converts at a worse rate."
            out.append(text)
        return out

    def as_json(self):
        return [
            {"from": s, "to": d, "rate": plain(i["rate"].quantize(Decimal("0.00000001"))), "kind": i["kind"],
             "date": i["date"], "source": i["source"]}
            for (s, d), i in sorted(self.used.items())
        ]


# --------------------------------------------------------------------------- compare

def parse_assignments(items, kind):
    out = {}
    for item in items or []:
        for chunk in str(item).split(","):
            chunk = chunk.strip()
            if not chunk:
                continue
            if "=" not in chunk:
                raise CostError("'%s': write it as venue=value, for example cardmarket=980." % chunk)
            key, value = chunk.split("=", 1)
            try:
                out[norm_key(key)] = rate_arg(value) if kind == "rate" else money_arg(value)
            except argparse.ArgumentTypeError as exc:
                raise CostError(str(exc))
    return out


def run_compare(fees, args, today):
    show = (args.currency or "USD").upper()
    fx = Fx(args.fx, args.offline, today)
    names = [n for n in (args.venues or ",".join(fees["venues"].keys())).split(",") if n.strip()]
    price_at_raw = parse_assignments(args.price_at, "money")
    rate_at_raw = parse_assignments(args.fee_rate_at, "rate")
    rows, failed, stale_src = [], [], []
    net_code = 0
    seen = set()
    resolved = []
    for name in names:
        if norm_key(name) == "custom":
            raise CostError("'custom' cannot be used in compare. Use 'net --venue custom' for it.")
        vid, venue = resolve_venue(fees, name, show)
        if vid in seen:
            continue
        seen.add(vid)
        resolved.append((vid, venue))
    alias_to_id = {}
    for vid, venue in resolved:
        alias_to_id[vid] = vid
        for alias in venue.get("aliases", []):
            alias_to_id[norm_key(alias)] = vid
    price_at, rate_at = {}, {}
    for source, dest, label in ((price_at_raw, price_at, "--price-at"), (rate_at_raw, rate_at, "--fee-rate-at")):
        for key, value in source.items():
            if key not in alias_to_id:
                raise CostError("%s names '%s', which is not one of the compared venues." % (label, key))
            dest[alias_to_id[key]] = value
    for vid, venue in resolved:
        cur = venue["currency"]
        try:
            to_venue = fx.rate(show, cur)
            own_price = vid in price_at
            price = price_at[vid] if own_price else q(args.price * to_venue, cur)
            ship_charged = q(args.shipping_charged * to_venue, cur)
            ship_cost = q(args.shipping_cost * to_venue, cur)
            other = q(args.other * to_venue, cur)
            sale = compute_sale(venue, price, ship_charged, args.buyer_tax_rate, rate_at.get(vid), None, False,
                                flag="--fee-rate-at %s=RATE" % vid)
            net = net_of(sale, ship_cost, other)
            net_show = net * fx.rate(cur, show)
        except (MissingInput, CacheMiss, NoNetwork) as exc:
            failed.append({"venue": vid, "venue_name": venue["name"], "currency": cur, "reason": str(exc),
                           "good_for": venue.get("good_for")})
            if isinstance(exc, (CacheMiss, NoNetwork)) and not net_code:
                net_code = exc.exit_code  # the ranking is printed, and the exit code says why a row is missing
            continue
        row = {
            "venue": vid, "venue_name": venue["name"], "currency": cur,
            "price": q(price, cur),
            "price_kind": "user-supplied price for this venue" if own_price else (
                "user-supplied price" if cur == show else "user-supplied price converted to %s" % cur),
            "total_fees": sale["total_fees"],
            "fee_share_of_price": (sale["total_fees"] / price) if price > 0 else None,
            "net": q(net, cur),
            "net_in_display_currency": q(net_show, show),
            "fee_lines": sale["fee_lines"],
            "good_for": venue.get("good_for"),
            "listing_limit": venue.get("listing_limit"),
            "statuses": sorted(set(l["status"] for l in sale["fee_lines"] if l.get("status"))),
            "used_range": any(l.get("from_range") for l in sale["fee_lines"]),
        }
        if args.buy_price is not None:
            profit = net_show - args.buy_price
            row["profit_in_display_currency"] = q(profit, show)
            row["return_on_cost"] = (profit / args.buy_price) if args.buy_price > 0 else None
        rows.append(row)
        stale_src.extend(("%s / %s" % (venue["name"], l["label"]), l["checked"]) for l in sale["fee_lines"])
    rows.sort(key=lambda r: r["net_in_display_currency"], reverse=True)
    for index, row in enumerate(rows, 1):
        row["rank"] = index
    assumptions = [
        "The price is your number (user-supplied), not a quote from any venue.",
        "The same price is assumed on every venue, converted at the reference rate. Real prices differ by market: pass --price-at venue=amount, in the venue's currency, when you have the venue's own price (bounty gives it).",
        "Shipping and other costs are assumed equal on every venue. One item, one order. Buyer tax at checkout: %s." % pct(args.buyer_tax_rate),
        "The ranking is on what you keep, in %s. It does not rank how fast the card sells or how safe the sale is." % show,
        "Selling on a venue in another currency or country adds conversion and shipping costs that are not counted.",
    ]
    limits = ["%s: %s" % (r["venue_name"], r["listing_limit"]) for r in rows if r.get("listing_limit")]
    if limits and len(rows) > 1:
        assumptions.append(
            "One card is one version in one language, and not every venue can list it. %s Drop the venues that cannot take your card, and never carry the price of one language to another."
            % " ".join(limits))
    if any(r["used_range"] for r in rows):
        assumptions.append("Where a venue publishes a range of rates, the top of the range was used. Pass --fee-rate-at venue=rate with your real rate.")
    assumptions.extend(fx.notes())
    warnings = stale_warnings(stale_src, today, int(fees.get("stale_after_days", 30)))
    warnings.extend(fx.warnings)
    if any("third-party, verify" in r["statuses"] for r in rows):
        warnings.append("Some fee lines are 'third-party, verify': not read on the official page. Run 'costs.py tables' for the sources.")
    result = {
        "command": "compare",
        "currency": show,
        "today": today.isoformat(),
        "inputs": {
            "price": q(args.price, show), "shipping_charged": q(args.shipping_charged, show),
            "shipping_cost": q(args.shipping_cost, show), "other": q(args.other, show),
            "buy_price": q(args.buy_price, show) if args.buy_price is not None else None,
            "buyer_tax_rate": args.buyer_tax_rate, "kind": "user-supplied",
        },
        "rows": rows,
        "not_computed": failed,
        "fx": fx.as_json(),
        "assumptions": assumptions,
        "warnings": warnings,
        "disclaimer": DISCLAIMER,
    }
    return result, net_code


# --------------------------------------------------------------------------- landed cost

COUNTRY_ALIASES = {"UK": "GB", "EL": "GR", "USA": "US", "JPN": "JP", "JAPAN": "JP", "GREAT BRITAIN": "GB"}


def norm_country(code, fees=None):
    """Two-letter country code. Country names of the tables are understood.

    Anything else that is not two letters is refused: a name or a typo must
    never be read as 'a country that is not in the tables'.
    """
    raw = " ".join(str(code).strip().upper().replace("_", " ").replace("-", " ").split())
    if raw in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[raw]
    if fees is not None:
        names = {}
        for cc, member in fees["import"]["eu"].get("members", {}).items():
            names[str(member.get("name", cc)).upper()] = cc
        for cc, rules in fees["import"]["destinations"].items():
            full = str(rules.get("name", cc)).upper()
            names[full] = cc
            names[full.split(" (")[0]] = cc
            for alias in rules.get("aliases", []):
                names[str(alias).upper()] = cc
        if raw in names:
            return names[raw]
    if len(raw) != 2 or not raw.isalpha() or not raw.isascii():
        raise CostError(
            "country '%s': give the two-letter ISO code, for example JP, US, GB, FR, DE, MY." % code)
    return raw


def import_rules(fees, country):
    """Return (territory, rules, vat_rate_entry). rules is None when the destination is not in the tables."""
    imp = fees["import"]
    eu = imp["eu"]
    if country in eu["members"]:
        rules = dict(eu)
        member = eu["members"][country]
        vat = dict(eu["vat"])
        vat["rate"] = member["vat"]
        vat["rule"] = "%s standard VAT rate %s. %s" % (member["name"], pct(dec(member["vat"])), eu["vat"]["rule"])
        rules["vat"] = vat
        rules["name"] = "%s (European Union)" % member["name"]
        return "EU", rules
    for code, rules in imp["destinations"].items():
        if country == code or country in [a.upper() for a in rules.get("aliases", [])]:
            return code, rules
    return country, None


def territory_of(fees, country):
    return "EU" if country in fees["import"]["eu"]["members"] else country


def sourced(entry, extra_rule=None):
    return {
        "rule": extra_rule or entry.get("rule"),
        "source": entry.get("source"),
        "checked": entry.get("checked"),
        "status": entry.get("status"),
        "note": entry.get("note"),
    }


def user_line(label, amount, rule="User-supplied."):
    return {"label": label, "amount": amount, "rule": rule, "source": None, "checked": None,
            "status": "user-supplied", "note": None}


def compute_landed(fees, fx, p):
    """p: dict of inputs. Returns the result dict; result['complete'] is False when a rate is missing."""
    cur = p["currency"].upper()
    goods, shipping = p["price"], p["shipping"]
    origin, dest = norm_country(p["origin"], fees), norm_country(p["dest"], fees)
    imp = fees["import"]
    d_terr, rules = import_rules(fees, dest)
    o_terr = territory_of(fees, origin)
    same = (o_terr == d_terr)
    lines = [user_line("Goods price", q(goods, cur), "User-supplied. The price you pay the seller for all the items."),
             user_line("Shipping", q(shipping, cur), "User-supplied. International shipping and insurance.")]
    asks, assumptions, notes, stale_src = [], [], [], []
    scenarios = []

    # proxy service fees
    if p.get("proxy"):
        key = norm_key(p["proxy"])
        proxy = fees.get("proxies", {}).get(key)
        if not proxy:
            raise CostError("unknown proxy '%s'. Known: %s." % (p["proxy"], ", ".join(sorted(fees.get("proxies", {})))))
        pcur = proxy["currency"]
        back = fx.rate(pcur, cur)
        for line in proxy["fees"]:
            if line.get("when") and line["when"] != p.get("bought_on", "marketplace"):
                continue
            if line["kind"] == "fixed":
                count = p.get("items", 1) if line.get("per") == "item" else 1
                amount = dec(line["amount"]) * count * back
                how = "%s x %d" % (money(dec(line["amount"]), pcur), count) if line.get("per") == "item" else ""
            else:
                amount = goods * dec(line["rate"])
                how = "%s of the goods price" % pct(dec(line["rate"]))
            entry = sourced(line, ("%s (%s)" % (line["rule"], how)) if how else line["rule"])
            entry.update({"label": line["label"], "amount": q(amount, cur)})
            lines.append(entry)
            stale_src.append((line["label"], line.get("checked")))
        assumptions.append(
            "Proxy: %s, %d item(s), one parcel, bought on a %s. Domestic shipping inside Japan, storage, consolidation and payment fees of the proxy are not counted: add them with --other."
            % (proxy["name"], p.get("items", 1), p.get("bought_on", "marketplace")))

    duty = vat = None
    duty_rate = p.get("duty_rate")
    vat_rate = p.get("vat_rate")
    base_choice = p.get("duty_base")
    if same:
        duty = vat = ZERO
        where = "the European Union" if d_terr == "EU" else dest
        lines.append({"label": "Customs duty", "amount": ZERO, "rule": "Seller and buyer are both in %s: no customs duty." % where,
                      "source": None, "checked": None, "status": "same customs territory", "note": None})
        lines.append({"label": "Import VAT", "amount": ZERO, "rule": "No import VAT inside the same territory. Any VAT is already in the seller's price.",
                      "source": None, "checked": None, "status": "same customs territory", "note": None})
        if duty_rate is not None or vat_rate is not None:
            notes.append("--duty-rate and --vat-rate were ignored: origin and destination are in the same customs territory.")
    else:
        if base_choice is None:
            if rules and rules.get("duty_base"):
                base_choice = rules["duty_base"]["value"]
                assumptions.append("Duty base: %s (%s, checked %s, %s)" % (
                    rules["duty_base"]["rule"], rules["duty_base"]["source"], rules["duty_base"]["checked"], rules["duty_base"]["status"]))
                stale_src.append(("%s / duty base" % rules["name"], rules["duty_base"].get("checked")))
            else:
                base_choice = imp["defaults"]["duty_base"]
                assumptions.append("Duty base: goods + shipping, the cautious default of this tool. Some countries charge duty on the goods only: pass --duty-base goods.")
        else:
            assumptions.append("Duty base: %s (your choice)." % base_choice.replace("_", " "))
        duty_base = goods + shipping if base_choice == "goods_plus_shipping" else goods

        low = rules.get("low_value") if rules else None
        relief = False
        vat_waived = False
        if low and not p.get("ignore_thresholds"):
            limit = dec(low["amount"])
            goods_there = fx.convert(goods, cur, low["currency"])
            if goods_there <= limit:
                relief = True
                vat_waived = bool(low.get("vat_waived"))
                entry = sourced(low)
                kind = low["duty"]["kind"]
                if kind == "none":
                    duty = ZERO
                elif kind == "flat_per_item_type":
                    types = p.get("item_types", 1)
                    duty = dec(low["duty"]["amount"]) * types * fx.rate(low["duty"]["currency"], cur)
                    entry["rule"] += " Counted: %d item type(s)." % types
                    assumptions.append("A parcel that holds only trading cards is counted as %d item type(s). Change it with --item-types." % types)
                else:
                    raise CostError("fees.json: unknown low-value duty kind '%s'" % kind)
                entry.update({"label": "Customs duty", "amount": q(duty, cur)})
                lines.append(entry)
                stale_src.append(("%s / low-value rule" % rules["name"], low.get("checked")))
                assumptions.append("Goods value %s is at or under the %s limit, so the low-value rule is used. Pass --ignore-thresholds to apply a duty rate instead." % (
                    money(goods_there, low["currency"]), money(limit, low["currency"])))
                if duty_rate is not None:
                    notes.append("--duty-rate was not used: the low-value rule applies.")
            else:
                assumptions.append("Goods value %s is above the %s low-value limit of %s." % (
                    money(goods_there, low["currency"]), money(limit, low["currency"]), rules["name"]))
        if not relief:
            if duty_rate is not None:
                duty = duty_base * duty_rate
                lines.append(user_line("Customs duty", q(duty, cur), "User-supplied rate: %s of %s." % (
                    pct(duty_rate), "goods + shipping" if base_choice == "goods_plus_shipping" else "the goods price")))
            elif rules and rules.get("duty", {}).get("rate") is not None:
                rate = dec(rules["duty"]["rate"])
                duty = duty_base * rate
                entry = sourced(rules["duty"])
                entry.update({"label": "Customs duty", "amount": q(duty, cur)})
                lines.append(entry)
                stale_src.append(("%s / duty" % rules["name"], rules["duty"].get("checked")))
            else:
                text = "Customs duty for %s: %s. " % (rules["name"] if rules else dest, ASK)
                if rules and rules.get("duty"):
                    text += rules["duty"]["rule"] + " (source %s, checked %s, %s) " % (
                        rules["duty"]["source"], rules["duty"]["checked"], rules["duty"]["status"])
                else:
                    text += "This destination is not in the tables. "
                text += "Give --duty-rate, a fraction such as 0.05 for 5%, or 0 if no duty applies."
                asks.append({"flag": "--duty-rate", "text": text})
                for hint in (rules or {}).get("duty", {}).get("hints", []):
                    if hint.get("origin") in ("*", origin):
                        scenarios.append(hint)

        if vat_waived and vat_rate is None:
            vat = ZERO
            lines.append(dict(sourced(low), label="VAT / GST", amount=ZERO))
        else:
            vat_entry = None
            if vat_rate is not None:
                rate = vat_rate
            elif rules and rules.get("vat", {}).get("rate") is not None:
                rate = dec(rules["vat"]["rate"])
                vat_entry = rules["vat"]
            else:
                rate = None
                asks.append({"flag": "--vat-rate", "text": "VAT or GST at import for %s: %s. Give --vat-rate, a fraction such as 0.2 for 20%%, or 0 if none applies." % (
                    rules["name"] if rules else dest, ASK)})
            if rate is not None and duty is not None:
                vat = (goods + shipping + duty) * rate
                if vat_entry is not None:
                    entry = sourced(vat_entry)
                    entry.update({"label": "VAT / GST", "amount": q(vat, cur)})
                    if rate > 0:
                        entry["rule"] += " Charged here on goods + shipping + duty."
                    stale_src.append(("%s / VAT" % rules["name"], vat_entry.get("checked")))
                else:
                    entry = user_line("VAT / GST", q(vat, cur), "User-supplied rate: %s of goods + shipping + duty." % pct(rate))
                lines.append(entry)
            p["_vat_rate_known"] = rate
        if rules and rules.get("vat_base"):
            assumptions.append("VAT base: %s (%s, checked %s, %s)" % (
                rules["vat_base"]["rule"], rules["vat_base"]["source"], rules["vat_base"]["checked"], rules["vat_base"]["status"]))
        else:
            assumptions.append("VAT base: goods + shipping + duty, the default of this tool.")

    handling, other = p.get("handling", ZERO), p.get("other", ZERO)
    if handling:
        lines.append(user_line("Handling or clearance fee", q(handling, cur), "User-supplied. What the carrier or post office charges to clear the parcel."))
    else:
        assumptions.append("Carrier handling or clearance fee: none counted. Carriers often charge one on taxed parcels: add it with --handling.")
    if other:
        lines.append(user_line("Other costs", q(other, cur)))
    for note in (rules or {}).get("notes", []):
        notes.append(note)
    assumptions.insert(0, "Prices and shipping are your numbers (user-supplied), in %s." % cur)
    if not same:
        assumptions.append("Proxy fees and the handling fee are kept out of the duty and VAT bases.")
        assumptions.append("The payment conversion spread of your bank or card is not counted.")

    known = sum((l["amount"] for l in lines), ZERO)
    result = {
        "command": "landed",
        "from": origin, "to": dest,
        "destination_name": rules["name"] if rules else dest,
        "currency": cur,
        "lines": lines,
        "complete": not asks,
        "asks": asks,
        "assumptions": assumptions,
        "notes": notes,
        "_stale": stale_src,
    }
    if asks:
        result["known_subtotal"] = q(known, cur)
        if duty is None and not same:
            known_vat = p.get("_vat_rate_known")
            per_point = duty_base * Decimal("0.01") * (ONE + (known_vat or ZERO))
            result["each_duty_point_adds"] = q(per_point, cur)
            result["duty_point_includes_vat"] = known_vat is not None
            if known_vat:
                floor_vat = q((goods + shipping) * known_vat, cur)
                result["vat_not_in_subtotal"] = {
                    "rate": known_vat, "vat_if_duty_is_zero": floor_vat,
                    "landed_if_duty_is_zero": q(known, cur) + floor_vat,
                }
        result["scenarios"] = []
        if [a["flag"] for a in asks] == ["--duty-rate"]:
            for hint in scenarios:
                if not hint.get("rate"):
                    continue
                trial = dict(p)
                trial["duty_rate"] = dec(hint["rate"])
                sub = compute_landed(fees, fx, trial)
                if sub["complete"]:
                    result["scenarios"].append({
                        "duty_rate": dec(hint["rate"]), "text": hint["text"], "source": hint.get("source"),
                        "status": "third-party, verify", "landed": sub["landed"],
                        "landed_out": sub.get("landed_out"), "out_currency": sub.get("out_currency"),
                    })
        result["hints"] = [h["text"] for h in scenarios if not h.get("rate")]
    else:
        result["landed"] = q(known, cur)
        result["added_on_top_of_goods"] = q(known - goods, cur)
        result["added_share_of_goods"] = ((known - goods) / goods) if goods > 0 else None
        items = p.get("items", 1)
        if items and items > 1:
            result["landed_per_item"] = q(known / items, cur)
    out_cur = (p.get("out_currency") or cur).upper()
    if out_cur != cur and not asks:
        result["out_currency"] = out_cur
        result["landed_out"] = q(fx.convert(known, cur, out_cur), out_cur)
    return result


def run_landed(fees, args, today):
    fx = Fx(args.fx, args.offline, today)
    p = {
        "price": args.price, "currency": args.currency, "origin": args.origin, "dest": args.dest,
        "shipping": args.shipping, "duty_rate": args.duty_rate, "vat_rate": args.vat_rate,
        "proxy": args.proxy, "bought_on": args.bought_on, "items": args.items, "item_types": args.item_types,
        "handling": args.handling, "other": args.other,
        "duty_base": {"goods": "goods", "goods-plus-shipping": "goods_plus_shipping", None: None}[args.duty_base],
        "ignore_thresholds": args.ignore_thresholds, "out_currency": args.out_currency,
    }
    result = compute_landed(fees, fx, p)
    result["today"] = today.isoformat()
    result["fx"] = fx.as_json()
    result["assumptions"].extend(fx.notes())
    result["warnings"] = stale_warnings(result.pop("_stale"), today, int(fees.get("stale_after_days", 30)))
    result["warnings"].extend(fx.warnings)
    third = [l["label"] for l in result["lines"] if l.get("status") == "third-party, verify"]
    if third:
        result["warnings"].append("Not read on an official page (third-party, verify): %s." % ", ".join(third))
    result["disclaimer"] = DISCLAIMER + " Customs decides the real duty and tax when the parcel arrives."
    return result, (0 if result["complete"] else 2)


# --------------------------------------------------------------------------- tables, fx

def run_tables(fees, args, today):
    limit = int(fees.get("stale_after_days", 30))
    only = norm_key(args.venue) if getattr(args, "venue", None) else None
    venues = []
    for vid, venue in fees["venues"].items():
        if only and only != vid and only not in [norm_key(a) for a in venue.get("aliases", [])]:
            continue
        venues.append({"id": vid, "name": venue["name"], "currency": venue.get("currency"),
                       "seller_profile": venue.get("seller_profile"), "good_for": venue.get("good_for"),
                       "payment_processing": venue.get("payment_processing"),
                       "fees": venue.get("fees", []), "not_included": venue.get("not_included", []),
                       "notes": venue.get("notes", [])})
    if only and not venues:
        raise CostError("unknown venue '%s'. Known venues: %s." % (args.venue, ", ".join(sorted(fees["venues"]))))
    entries = []
    for trail, entry in walk_checked({k: v for k, v in fees.items() if k in ("venues", "proxies", "import", "fx")}):
        entries.append((trail, entry))
    stale = stale_warnings([(t, e.get("checked")) for t, e in entries], today, limit)
    unknown = [t for t, e in entries if e.get("ask")]
    counts = {}
    for _t, e in entries:
        counts[e.get("status")] = counts.get(e.get("status"), 0) + 1
    result = {
        "command": "tables",
        "file": fees.get("_path"),
        "compiled": fees.get("compiled"),
        "today": today.isoformat(),
        "stale_after_days": limit,
        "venues": venues,
        "proxies": {} if only else fees.get("proxies", {}),
        "import": {} if only else fees.get("import", {}),
        "fx": None if only else fees.get("fx"),
        "entries_total": len(entries),
        "entries_by_status": counts,
        "unknown_entries": unknown,
        "warnings": stale,
        "how_to_read": fees.get("how_to_read", []),
    }
    return result, 0


def run_fx(fees, args, today):
    fx = Fx(args.fx, args.offline, today)
    src, dst = args.src.upper(), args.dst.upper()
    rate = fx.rate(src, dst)
    info = fx.used.get((src, dst), {"kind": "same currency", "date": None, "source": None})
    result = {
        "command": "fx", "from": src, "to": dst, "rate": rate.quantize(Decimal("0.00000001")),
        "kind": info["kind"], "date": info["date"], "source": info["source"],
        "notes": fx.notes(), "warnings": list(fx.warnings), "today": today.isoformat(),
    }
    if args.amount is not None:
        result["amount"] = q(args.amount, src)
        result["converted"] = q(args.amount * rate, dst)
    return result, 0


# --------------------------------------------------------------------------- text output

W_LABEL = 44
W_AMOUNT = 20


def row(label, value, indent=0):
    label = (" " * indent) + label
    return label.ljust(W_LABEL) + str(value).rjust(W_AMOUNT)


def src_text(line):
    if line.get("status") == "user-supplied":
        return "user-supplied"
    parts = []
    if line.get("source"):
        parts.append("source: %s" % line["source"])
    if line.get("checked"):
        parts.append("checked %s" % line["checked"])
    if line.get("status"):
        parts.append(line["status"])
    return " | ".join(parts)


def bullets(title, items):
    if not items:
        return []
    out = ["", title]
    for item in items:
        out.append("- " + item)
    return out


def fee_block(lines, cur):
    out = []
    for line in lines:
        out.append(row(line["label"], neg(line["amount"], cur), 2))
        out.append("      rule: " + line["rule"])
        out.append("      " + src_text(line))
    return out


def text_net(r):
    cur = r["currency"]
    i = r["inputs"]
    out = ["NET PROCEEDS on %s (%s), amounts in %s" % (r["venue_name"], r["venue"], cur), ""]
    out.append(row("Sale price (user-supplied)", money(i["price"], cur)))
    out.append(row("Shipping charged to the buyer", money(i["shipping_charged"], cur)))
    out.append("")
    out.append("Fees")
    if r["fee_lines"]:
        out.extend(fee_block(r["fee_lines"], cur))
    else:
        out.append("  none")
    share = r.get("fee_share_of_price")
    out.append(row("Total fees" + (" (%s of the sale price)" % pct(share) if share is not None else ""),
                   neg(r["total_fees"], cur)))
    out.append(row("Your shipping cost (user-supplied)", neg(i["shipping_cost"], cur)))
    out.append(row("Other costs (user-supplied)", neg(i["other"], cur)))
    out.append("-" * (W_LABEL + W_AMOUNT))
    out.append(row("YOU KEEP (net proceeds)", money(r["net"], cur)))
    if "net_if_lowest_rate" in r:
        out.append(row("  with the lowest rate of the range", money(r["net_if_lowest_rate"], cur)))
    if "profit" in r:
        out.append("")
        out.append(row("Buy price (user-supplied)", money(i["buy_price"], cur)))
        out.append(row("Profit (estimate)", money(r["profit"], cur)))
        if r.get("return_on_cost") is not None:
            out.append(row("Return on cost (profit / buy price)", pct(r["return_on_cost"], 1)))
        if r.get("margin_on_sale") is not None:
            out.append(row("Margin on sale (profit / sale price)", pct(r["margin_on_sale"], 1)))
        out.append(row("Break-even sale price on this venue", money(r["breakeven_price"], cur)))
    else:
        out.append("")
        out.append("No buy price given: this is what you keep, not a profit. Add --buy-price to get profit and break-even.")
    if r.get("good_for"):
        out.extend(["", "About this venue: " + r["good_for"]])
    out.extend(bullets("Assumptions", r["assumptions"]))
    out.extend(bullets("Not included", r["not_included"]))
    out.extend(bullets("Venue notes", r.get("venue_notes", [])))
    out.extend(bullets("Warnings", r["warnings"]))
    out.extend(["", r["disclaimer"]])
    return "\n".join(out)


def text_breakeven(r):
    cur = r["currency"]
    i = r["inputs"]
    be = r["breakeven"]
    out = ["BREAK-EVEN on %s (%s), amounts in %s" % (r["venue_name"], r["venue"], cur), ""]
    out.append(row("Buy price (user-supplied)", money(i["buy_price"], cur)))
    out.append(row("Shipping charged to the buyer", money(i["shipping_charged"], cur)))
    out.append(row("Your shipping cost", money(i["shipping_cost"], cur)))
    out.append(row("Other costs", money(i["other"], cur)))
    out.append("")
    out.append(row("BREAK-EVEN SALE PRICE", money(be["price"], cur)))
    out.append(row("  fees at that price", neg(be["total_fees"], cur)))
    out.append(row("  you keep", money(be["net"], cur)))
    out.append(row("  profit", money(be["profit"], cur)))
    if r.get("markup_needed") is not None:
        out.append("The card must sell %s above your buy price before you earn anything." % pct(r["markup_needed"], 1))
    if "target" in r:
        t = r["target"]
        out.append("")
        out.append(row("PRICE FOR THE TARGET (%s)" % pct(t["target_margin"]), money(t["price"], cur)))
        out.append("  target: " + t["meaning"])
        out.append(row("  fees at that price", neg(t["total_fees"], cur)))
        out.append(row("  you keep", money(t["net"], cur)))
        out.append(row("  profit", money(t["profit"], cur)))
    out.append("")
    out.append("Fee rules used")
    for line in r["fee_lines"]:
        out.append("  %s: %s" % (line["label"], line["rule"]))
        out.append("      " + src_text(line))
    if not r["fee_lines"]:
        out.append("  none")
    out.extend(bullets("Assumptions", r["assumptions"]))
    out.extend(bullets("Not included", r["not_included"]))
    out.extend(bullets("Warnings", r["warnings"]))
    out.extend(["", r["disclaimer"]])
    return "\n".join(out)


def text_compare(r):
    show = r["currency"]
    i = r["inputs"]
    out = ["WHERE TO SELL: one card at %s (user-supplied price), what you keep per venue" % money(i["price"], show), ""]
    has_profit = i["buy_price"] is not None
    head = "%-3s %-22s %18s %16s %7s %18s %18s" % ("#", "Venue", "Sale price", "Fees", "Fee %", "You keep", "In " + show)
    if has_profit:
        head += " %16s %8s" % ("Profit " + show, "Return")
    out.append(head)
    out.append("-" * len(head))
    for x in r["rows"]:
        cur = x["currency"]
        line = "%-3d %-22s %18s %16s %7s %18s %18s" % (
            x["rank"], x["venue_name"][:22], money(x["price"], cur), money(x["total_fees"], cur),
            pct(x["fee_share_of_price"], 1) if x["fee_share_of_price"] is not None else "n/a",
            money(x["net"], cur), money(x["net_in_display_currency"], show))
        if has_profit:
            line += " %16s %8s" % (money(x["profit_in_display_currency"], show),
                                  pct(x["return_on_cost"], 1) if x.get("return_on_cost") is not None else "n/a")
        if x["used_range"]:
            line += "  (top of rate range)"
        out.append(line)
    if has_profit:
        out.append("")
        out.append("Buy price (user-supplied): %s. Profit is an estimate." % money(i["buy_price"], show))
    if r["not_computed"]:
        out.extend(["", "Not computed"])
        for x in r["not_computed"]:
            out.append("- %s: %s" % (x["venue"], x["reason"]))
    out.extend(["", "What each venue is good for"])
    for x in r["rows"] + r["not_computed"]:
        if x.get("good_for"):
            flag = ""
            if "third-party, verify" in x.get("statuses", []):
                flag = " [fees: third-party, verify]"
            out.append("- %s: %s%s" % (x["venue_name"], x["good_for"], flag))
    out.extend(bullets("Assumptions", r["assumptions"]))
    out.extend(bullets("Warnings", r["warnings"]))
    out.extend(["", r["disclaimer"]])
    return "\n".join(out)


def text_landed(r):
    cur = r["currency"]
    out = ["LANDED COST: %s -> %s (%s), amounts in %s" % (r["from"], r["to"], r["destination_name"], cur), ""]
    for line in r["lines"]:
        out.append(row(line["label"], money(line["amount"], cur)))
        out.append("      rule: " + (line.get("rule") or ""))
        out.append("      " + src_text(line))
        if line.get("note"):
            out.append("      note: " + line["note"])
    out.append("-" * (W_LABEL + W_AMOUNT))
    if r["complete"]:
        out.append(row("LANDED COST (estimate)", money(r["landed"], cur)))
        if r.get("landed_out") is not None:
            out.append(row("  in %s" % r["out_currency"], money(r["landed_out"], r["out_currency"])))
        if r.get("added_share_of_goods") is not None:
            out.append(row("  added on top of the goods price", "%s (%s)" % (money(r["added_on_top_of_goods"], cur), pct(r["added_share_of_goods"], 1))))
        if r.get("landed_per_item") is not None:
            out.append(row("  per item", money(r["landed_per_item"], cur)))
        out.append("")
        out.append("Use the landed cost as --buy-price in 'costs.py net' or 'costs.py breakeven'.")
    else:
        out.append(row("Known so far (not the landed cost)", money(r["known_subtotal"], cur)))
        out.append("")
        out.append("MISSING: the landed cost cannot be given yet.")
        for ask in r["asks"]:
            out.append("- " + ask["text"])
        pending = r.get("vat_not_in_subtotal")
        if pending:
            out.append(
                "VAT / GST at %s is not in the subtotal above: it is charged on goods + shipping + duty. "
                "With a duty of 0 it is %s, for a landed cost of at least %s."
                % (pct(pending["rate"]), money(pending["vat_if_duty_is_zero"], cur), money(pending["landed_if_duty_is_zero"], cur)))
        if r.get("each_duty_point_adds") is not None:
            if pending:
                tail = " (VAT on the duty included)"
            elif r.get("duty_point_includes_vat"):
                tail = ""
            else:
                tail = " (before any VAT or GST on the duty)"
            out.append("Each 1 point of duty adds about %s%s." % (money(r["each_duty_point_adds"], cur), tail))
        for hint in r.get("hints", []):
            out.append("Hint, not verified: " + hint)
        if r.get("scenarios"):
            out.append("")
            out.append("Scenarios with rates quoted by third parties. The sources disagree. Not verified.")
            for s in r["scenarios"]:
                text = "- duty %s -> landed %s" % (pct(s["duty_rate"]), money(s["landed"], cur))
                if s.get("landed_out") is not None:
                    text += " (%s)" % money(s["landed_out"], s["out_currency"])
                out.append(text + ". " + s["text"] + (" (%s)" % s["source"] if s.get("source") else ""))
    out.extend(bullets("Assumptions", r["assumptions"]))
    out.extend(bullets("Notes for this destination", r["notes"]))
    out.extend(bullets("Warnings", r["warnings"]))
    out.extend(["", r["disclaimer"]])
    return "\n".join(out)


def value_text(line, cur):
    if line.get("display"):
        return line["display"]
    if line.get("per_member"):
        return "per country, see the rates above"
    if line.get("value"):
        return str(line["value"]).replace("_", " ")
    if line.get("kind") == "percent":
        if line.get("tiers"):
            parts = []
            for tier in line["tiers"]:
                parts.append("%s %s" % (pct(dec(tier["rate"])), ("up to %s" % tier["up_to"]) if tier.get("up_to") else "above"))
            text = ", ".join(parts)
        elif line.get("rate") is not None:
            text = pct(dec(line["rate"]))
        elif line.get("rate_range"):
            text = "%s to %s, yours: %s" % (pct(dec(line["rate_range"][0])), pct(dec(line["rate_range"][1])), ASK)
        else:
            text = ASK
        if line.get("cap") is not None:
            text += ", cap %s %s" % (line["cap"], cur or "")
        if line.get("plus_fixed") is not None:
            text += " + %s %s" % (line["plus_fixed"], cur or "")
        return text.strip()
    if line.get("bands"):
        return ", ".join("%s %s" % (b["amount"], ("up to %s" % b["up_to"]) if b.get("up_to") else "above") for b in line["bands"])
    if line.get("amount") is not None:
        return "%s %s" % (line["amount"], cur or "")
    if line.get("rate") is not None:
        return pct(dec(line["rate"]))
    return ASK


def low_text(low):
    limit = "%s %s or less" % (low["amount"], low["currency"])
    duty = low.get("duty", {})
    if duty.get("kind") == "flat_per_item_type":
        what = "flat duty of %s %s per item type" % (duty["amount"], duty["currency"])
    else:
        what = "no customs duty"
    if low.get("vat_waived"):
        what += ", no tax"
    return "%s: %s" % (limit, what)


def entry_lines(label, entry, cur, today, limit, indent="  "):
    days = age_days(entry.get("checked"), today)
    flag = ""
    if days is not None and days > limit:
        flag = "  ** STALE: %d days old **" % days
    out = ["%s%s: %s" % (indent, label, value_text(entry, cur))]
    if entry.get("rule"):
        out.append("%s    rule: %s" % (indent, entry["rule"]))
    out.append("%s    source: %s" % (indent, entry.get("source")))
    out.append("%s    checked %s | %s%s" % (indent, entry.get("checked"), entry.get("status"), flag))
    if entry.get("note"):
        out.append("%s    note: %s" % (indent, entry["note"]))
    return out


def text_tables(r):
    today = _dt.date.fromisoformat(r["today"])
    limit = r["stale_after_days"]
    out = ["FEE AND IMPORT TABLES", "file: %s" % r["file"],
           "compiled %s | today %s | a line is stale after %d days" % (r["compiled"], r["today"], limit), ""]
    if r["warnings"]:
        out.append("STALE TABLES: %d line(s) are older than %d days. Read the sources again before you rely on them." % (len(r["warnings"]), limit))
        for w in r["warnings"]:
            out.append("- " + w)
        out.append("")
    out.append("SELLING VENUES")
    for v in r["venues"]:
        out.append("")
        out.append("%s (%s), %s" % (v["name"], v["id"], v["currency"] or "your currency"))
        if v.get("seller_profile"):
            out.append("  profile: " + v["seller_profile"])
        if v.get("payment_processing"):
            out.append("  payment processing: " + v["payment_processing"])
        if not v["fees"]:
            out.append("  no fee line")
        for line in v["fees"]:
            out.extend(entry_lines(line["label"], line, v["currency"], today, limit))
        if v["not_included"]:
            out.append("  not included: " + "; ".join(v["not_included"]))
        for note in v["notes"]:
            out.append("  note: " + note)
    if r["proxies"]:
        out.extend(["", "PROXY SERVICES (buying from Japan)"])
        for pid, proxy in r["proxies"].items():
            out.append("")
            out.append("%s (%s), %s" % (proxy["name"], pid, proxy["currency"]))
            for line in proxy["fees"]:
                out.extend(entry_lines(line["label"] + " per " + line.get("per", "order") if line.get("kind") == "fixed" else line["label"],
                                       line, proxy["currency"], today, limit))
    imp = r["import"]
    if imp:
        out.extend(["", "IMPORT RULES (duty and VAT at the border)"])
        out.append("  " + imp["defaults"]["note"])
        eu = imp["eu"]
        out.extend(["", "European Union (27 countries), EUR"])
        out.append("  standard VAT rates: " + ", ".join("%s %s" % (c, pct(dec(m["vat"]))) for c, m in sorted(eu["members"].items())))
        out.extend(entry_lines("VAT", dict(eu["vat"], kind="percent"), "EUR", today, limit))
        out.extend(entry_lines("VAT base", eu["vat_base"], "EUR", today, limit))
        out.extend(entry_lines("Customs duty above the limit", dict(eu["duty"], kind="percent"), "EUR", today, limit))
        for hint in eu["duty"].get("hints", []):
            out.append("      hint, not verified: " + hint["text"])
        out.extend(entry_lines("Low-value rule", dict(eu["low_value"], display=low_text(eu["low_value"])), "EUR", today, limit))
        for note in eu.get("notes", []):
            out.append("  note: " + note)
        for code, d in imp["destinations"].items():
            out.extend(["", "%s (%s), %s" % (d["name"], code, d["currency"])])
            out.extend(entry_lines("VAT / GST", dict(d["vat"], kind="percent"), d["currency"], today, limit))
            out.extend(entry_lines("Customs duty", dict(d["duty"], kind="percent"), d["currency"], today, limit))
            for hint in d["duty"].get("hints", []):
                out.append("      hint, not verified: " + hint["text"] + (" (%s)" % hint["source"] if hint.get("source") else ""))
            if d.get("duty_base"):
                out.extend(entry_lines("Duty base", d["duty_base"], d["currency"], today, limit))
            if d.get("low_value"):
                low = d["low_value"]
                out.extend(entry_lines("Low-value rule", dict(low, display=low_text(low)), low["currency"], today, limit))
            for note in d.get("notes", []):
                out.append("  note: " + note)
    if r.get("fx"):
        out.extend(["", "EXCHANGE RATES"])
        out.extend(entry_lines(r["fx"]["name"], dict(r["fx"], display="one file per working day"), "", today, limit))
    out.append("")
    out.append("%d sourced entries: %s." % (r["entries_total"], ", ".join(
        "%d %s" % (n, s) for s, n in sorted(r["entries_by_status"].items(), key=lambda kv: str(kv[0])))))
    if r["unknown_entries"]:
        out.append("%d entries have no sourced number (%s): the tool asks for a flag there." % (len(r["unknown_entries"]), ASK))
    if not r["warnings"]:
        out.append("No line is older than %d days." % limit)
    out.extend(bullets("How to read", r["how_to_read"]))
    return "\n".join(out)


def text_fx(r):
    out = []
    shown = format(r["rate"].normalize(), "f")
    out.append("1 %s = %s %s" % (r["from"], shown, r["to"]))
    out.append("kind: %s%s" % (r["kind"], (", date %s" % r["date"]) if r["date"] else ""))
    if r["source"]:
        out.append("source: %s" % r["source"])
    if "converted" in r:
        out.append("%s = %s" % (money(r["amount"], r["from"]), money(r["converted"], r["to"])))
    out.append("A bank, card or payment app converts at a worse rate than a reference rate.")
    for w in r["warnings"]:
        out.append("Warning: " + w)
    return "\n".join(out)


TEXT = {"net": text_net, "breakeven": text_breakeven, "compare": text_compare, "landed": text_landed,
        "tables": text_tables, "fx": text_fx}
RUN = {"net": run_net, "breakeven": run_breakeven, "compare": run_compare, "landed": run_landed,
       "tables": run_tables, "fx": run_fx}


# --------------------------------------------------------------------------- CLI

def json_default(value):
    if isinstance(value, Decimal):
        return plain(value)
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    if isinstance(value, tuple):
        return list(value)
    raise TypeError("cannot serialise %r" % (value,))


class Parser(argparse.ArgumentParser):
    """argparse with a one-line stop: 'STOP: ...' on stderr, exit code 2."""

    def error(self, message):
        text = " ".join(str(message).split()).rstrip(".")
        sys.stderr.write("STOP: %s. Run 'python costs.py%s --help' to see the flags.\n"
                         % (text, self.prog[len("costs.py"):] if self.prog.startswith("costs.py") else ""))
        sys.exit(2)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine output")
    common.add_argument("--fees", metavar="PATH", help="another fees.json (default: references/fees.json, or env BOUNTY_FEES)")
    common.add_argument("--today", metavar="YYYY-MM-DD", help="date used for the stale-table check (default: today)")

    fxp = argparse.ArgumentParser(add_help=False)
    fxp.add_argument("--fx", action="append", metavar="EUR/USD=1.07",
                     help="exchange rate you supply: 1 EUR = 1.07 USD. Repeatable. Replaces the ECB file.")
    fxp.add_argument("--offline", action="store_true", help="no network: use the cached ECB file or --fx only")

    sale = argparse.ArgumentParser(add_help=False)
    sale.add_argument("--shipping-charged", type=money_arg, default=ZERO, metavar="N", help="shipping the buyer pays you (default 0)")
    sale.add_argument("--shipping-cost", type=money_arg, default=ZERO, metavar="N", help="what shipping costs you (default 0)")
    sale.add_argument("--other", type=money_arg, default=ZERO, metavar="N", help="other costs of the sale: sleeve, mailer, grading fee (default 0)")
    sale.add_argument("--buyer-tax-rate", type=rate_arg, default=ZERO, metavar="R",
                      help="sales tax or VAT added to the buyer at checkout, as a fraction. It raises the fee base on some venues (default 0)")

    one = argparse.ArgumentParser(add_help=False)
    one.add_argument("--venue", required=True, help="ebay-us, ebay-uk, tcgplayer, cardmarket, whatnot, mercari-jp, snkrdunk, local, custom")
    one.add_argument("--currency", help="needed for local and custom; other venues have their own currency")
    one.add_argument("--fee-rate", type=rate_arg, metavar="R", help="your real commission rate as a fraction; replaces the main fee line of the venue")
    one.add_argument("--fee-fixed", type=money_arg, metavar="N", help="an extra fixed fee per sale")
    one.add_argument("--include-payout", action="store_true", help="count per-withdrawal fees once")

    parser = Parser(
        prog="costs.py",
        description="bounty-net %s: net proceeds, break-even and landed cost for trading card sales. "
                    "Arithmetic on dated, sourced tables. Nothing is bought or sold." % VERSION)
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("net", parents=[common, sale, one], help="what you keep on one venue")
    p.add_argument("--price", type=money_arg, required=True, help="sale price of the card, in the venue currency")
    p.add_argument("--buy-price", type=money_arg, metavar="N", help="what the card cost you, all in")

    p = sub.add_parser("compare", parents=[common, sale, fxp], help="the same card on several venues, ranked by what you keep")
    p.add_argument("--price", type=money_arg, required=True, help="sale price, in --currency")
    p.add_argument("--venues", help="comma-separated list (default: all)")
    p.add_argument("--currency", default="USD", help="currency of your amounts and of the ranking (default USD)")
    p.add_argument("--buy-price", type=money_arg, metavar="N", help="what the card cost you, in --currency")
    p.add_argument("--price-at", action="append", metavar="VENUE=N", help="the real price on one venue, in that venue's currency. Repeatable.")
    p.add_argument("--fee-rate-at", action="append", metavar="VENUE=R", help="your commission rate on one venue. Repeatable.")

    p = sub.add_parser("breakeven", parents=[common, sale, one], help="sale price needed to break even or reach a target")
    p.add_argument("--buy-price", type=money_arg, required=True, help="what the card cost you, all in")
    p.add_argument("--target-margin", type=rate_arg, metavar="R", help="target profit as a fraction, for example 0.2")
    p.add_argument("--margin-basis", choices=["cost", "sale"], default="cost",
                   help="what the target is a share of: your buy price (default) or the sale price")

    p = sub.add_parser("landed", parents=[common, fxp], help="landed cost of a cross-border buy")
    p.add_argument("--price", type=money_arg, required=True, help="what you pay the seller for the goods")
    p.add_argument("--currency", required=True, help="currency of --price, --shipping, --handling, --other")
    p.add_argument("--from", dest="origin", required=True, metavar="CC", help="country the parcel leaves, ISO code: JP, DE, US, GB")
    p.add_argument("--to", dest="dest", required=True, metavar="CC", help="country it arrives in")
    p.add_argument("--shipping", type=money_arg, default=ZERO, metavar="N", help="international shipping and insurance (default 0)")
    p.add_argument("--duty-rate", type=rate_arg, metavar="R", help="customs duty rate as a fraction")
    p.add_argument("--vat-rate", type=rate_arg, metavar="R", help="VAT or GST rate at import as a fraction")
    p.add_argument("--duty-base", choices=["goods", "goods-plus-shipping"], help="what duty is charged on")
    p.add_argument("--proxy", help="proxy service used in Japan: buyee, zenmarket, neokyo")
    p.add_argument("--bought-on", choices=["marketplace", "shop"], default="marketplace", help="where the proxy bought (default marketplace)")
    p.add_argument("--items", type=int, default=1, metavar="N", help="number of items in the parcel (default 1)")
    p.add_argument("--item-types", type=int, default=1, metavar="N", help="number of different kinds of goods, for the EU flat duty (default 1)")
    p.add_argument("--handling", type=money_arg, default=ZERO, metavar="N", help="carrier clearance or handling fee (default 0)")
    p.add_argument("--other", type=money_arg, default=ZERO, metavar="N", help="any other cost (default 0)")
    p.add_argument("--ignore-thresholds", action="store_true", help="do not apply low-value rules")
    p.add_argument("--out-currency", metavar="CUR", help="also show the landed cost in this currency")

    p = sub.add_parser("tables", parents=[common], help="print every table with source and checked date")
    p.add_argument("--venue", help="only this venue")

    p = sub.add_parser("fx", parents=[common, fxp], help="one exchange rate with its source and date")
    p.add_argument("--from", dest="src", required=True, metavar="CUR")
    p.add_argument("--to", dest="dst", required=True, metavar="CUR")
    p.add_argument("--amount", type=money_arg, metavar="N")
    return parser


def utf8_streams():
    """Print UTF-8 on every system, whatever the console code page."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass


def one_line(text):
    return " ".join(str(text).split())


def main(argv=None):
    """Run one command. Never ends in a traceback: an unexpected error is one STOP line, exit 2."""
    utf8_streams()
    try:
        return _main(argv)
    except Exception as exc:  # a bug or an error type nobody expected: still one plain line
        first = str(exc).splitlines()[0] if str(exc) else "no detail"
        print("STOP: costs.py met an unexpected error (%s: %s). Nothing was computed."
              % (type(exc).__name__, first), file=sys.stderr)
        return 2


def _main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        print("STOP: give a command: net, compare, breakeven, landed, tables or fx. "
              "Run 'python costs.py --help' to see them.", file=sys.stderr)
        return 2
    as_json = getattr(args, "json", False)
    try:
        if args.command == "landed" and (args.items < 1 or args.item_types < 1):
            raise CostError("--items and --item-types must be 1 or more.")
        for name in ("currency", "out_currency", "src", "dst"):
            if getattr(args, name, None):
                setattr(args, name, cur_code(getattr(args, name)))
        today = today_date(args.today)
        fees = load_fees(args.fees)
        result, code = RUN[args.command](fees, args, today)
    except MissingInput as exc:
        if as_json:
            print(json.dumps({"command": args.command, "error": "missing_input", "ask_the_user": one_line(exc),
                              "kind": exc.kind, "exit_code": exc.exit_code}, indent=2, ensure_ascii=False))
        else:
            print("STOP: MISSING INPUT: %s" % one_line(exc), file=sys.stderr)
        return exc.exit_code
    except CostError as exc:
        if as_json:
            out = {"command": args.command, "error": "stopped", "message": one_line(exc),
                   "kind": exc.kind, "exit_code": exc.exit_code}
            if getattr(exc, "detail", None):
                out["detail"] = exc.detail
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            print("STOP: %s" % one_line(exc), file=sys.stderr)
        return exc.exit_code
    if as_json:
        print(json.dumps(result, indent=2, default=json_default, ensure_ascii=False))
    else:
        print(TEXT[args.command](result))
    return code


if __name__ == "__main__":
    utf8_streams()
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("STOP: interrupted.", file=sys.stderr)
        sys.exit(2)
