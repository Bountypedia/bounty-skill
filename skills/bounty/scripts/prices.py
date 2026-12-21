#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""prices.py: the price ladder for ONE PIECE CARD GAME cards.

One card number has many printings and each printing has its own price.
This tool lists every printing it can find on two markets and says what
kind of number each price is and how old it is.

  TCGplayer (US market, English cards, USD)  read through tcgcsv.com
  Cardmarket (EU market, EUR)                read from its public daily files
  FX                                         ECB daily reference rates

Commands:
  card <code>      the ladder: every printing of one card number on both markets
  spread <code>    TCGplayer vs Cardmarket English printings, only when the pairing is safe
  sealed <set>     sealed products of a set on both markets
  sources          sources, data dates, cache state, etiquette
  expansions       the Cardmarket expansion map (language of each expansion)

Standard library only. Python 3.8+. Unofficial fan-made tool. Not financial advice.
"""

import argparse
import datetime as dt
import email.utils
import http.client
import json
import math
import os
import re
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter, OrderedDict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import urlparse

VERSION = "0.1"
USER_AGENT = "bounty-skill/0.1 (+https://bountypedia.com)"
TIMEOUT = 10  # seconds for one request; BOUNTY_TIMEOUT (a number of seconds) changes it
TTL_DAILY = 20 * 3600  # daily files: 20 hours
TTL_SHORT = 3600  # last-updated.txt
MIN_GAP = 1.0  # seconds between two requests to the same host
MAX_REQUESTS = 40  # hard stop for one run
MAX_GROUPS = 10  # TCGplayer groups read for one card

URL_TCG_GROUPS = "https://tcgcsv.com/tcgplayer/68/groups"
URL_TCG_GROUP = "https://tcgcsv.com/tcgplayer/68/{gid}/{kind}"
URL_TCG_UPDATED = "https://tcgcsv.com/last-updated.txt"
CM_BASE = "https://downloads.s3.cardmarket.com/productCatalog/"
URL_CM_PRICES = CM_BASE + "priceGuide/price_guide_18.json"
URL_CM_SINGLES = CM_BASE + "productList/products_singles_18.json"
URL_CM_NONSINGLES = CM_BASE + "productList/products_nonsingles_18.json"
URL_ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

RATIO_MIN = Decimal("0.4")
RATIO_MAX = Decimal("2.5")
BULK_FLOOR_USD = Decimal("1.00")  # under this on both sides the ratio is not tested
TIE_FACTOR = RATIO_MAX / RATIO_MIN  # 6.25: two same-rank variants this far apart cannot be swapped inside the window
CENT = Decimal("0.01")

KIND_TCG_MARKET = "TCGplayer market price = recent sales average"
KIND_TCG_LOW = "TCGplayer low = lowest asking price, not a sale"
KIND_CM_TREND = "Cardmarket trend = Cardmarket's trend price from recent sales"
KIND_CM_AVG7 = "Cardmarket avg7 = average sale price over 7 days"
KIND_CM_AVG30 = "Cardmarket avg30 = average sale price over 30 days"
KIND_CM_AVG = "Cardmarket avg = average sale price (period not stated in the file)"
KIND_CM_LOW = "Cardmarket low = lowest asking price, not a sale"

DISCLAIMER = (
    "Unofficial fan-made tool. Not financial advice: these are public price levels, "
    "cards and sealed product can fall below what you paid."
)
ARBITRAGE_NOTE = (
    "These are price levels, not executable arbitrage. Marketplace fees, shipping, "
    "customs, tax, FX cost and the condition of the copy are not included: "
    "use bounty-net for net numbers."
)


# --------------------------------------------------------------------------
# errors
# --------------------------------------------------------------------------
class ToolError(Exception):
    exit_code = 2


class SourceBlocked(ToolError):
    exit_code = 3


class CacheMiss(ToolError):
    exit_code = 4


class NoNetwork(ToolError):
    """A host could not be reached at all: no answer, as in a sandbox with no network."""
    exit_code = 5


class SourceError(ToolError):
    """The source answered, but not with usable data: HTTP 404 or 5xx, an HTML page, a damaged file.

    Exit code 2, as in japan.py and costs.py: 3 is kept for a refusal by the site itself."""
    exit_code = 2


# Exit codes, the same in prices.py, japan.py and costs.py:
#   0 done; 2 a refused input, no command, a source that served no usable data, or an unexpected
#   error (one line that starts with STOP:); 3 the site itself refused (HTTP 401, 403 or 429, a
#   challenge page); 4 --offline and the file is not in the cache; 5 the network or the sandbox
#   blocks a host (a refused proxy tunnel, a name that does not resolve, a timeout, a refused
#   connection).

SOURCE_HOSTS = ("tcgcsv.com", "downloads.s3.cardmarket.com", "www.ecb.europa.eu")


def blocked_sentence(host):
    """The one stop line for a blocked host, worded the same in the three network tools."""
    return "The sandbox or the network blocks {}. Allow {}, or run with --offline.".format(
        host, ", ".join(SOURCE_HOSTS)
    )


def timeout_seconds():
    """TIMEOUT, or BOUNTY_TIMEOUT when it holds a positive number of seconds. Anything else is ignored."""
    raw = os.environ.get("BOUNTY_TIMEOUT")
    if raw is None:
        return TIMEOUT
    try:
        value = float(raw.strip())
    except ValueError:
        return TIMEOUT
    if not math.isfinite(value) or value <= 0:
        return TIMEOUT
    return int(value) if value == int(value) else value


DNS_WORDS = (
    "getaddrinfo failed",
    "name or service not known",
    "nodename nor servname",
    "temporary failure in name resolution",
    "no address associated",
    "name resolution",
)
REFUSED_WORDS = ("connection refused", "actively refused", "errno 111", "errno 10061", "winerror 10061")
UNREACHABLE_WORDS = ("network is unreachable", "winerror 10051", "no route to host")


def blocked_kind(err):
    """'tunnel', 'dns', 'timeout', 'refused' or 'unreachable' when the network or a sandbox blocks the host.

    None for any other network error (a certificate that cannot be checked, a connection reset...).
    """
    reason = getattr(err, "reason", None) if isinstance(err, urllib.error.URLError) else None
    reason = err if reason is None else reason
    if isinstance(reason, socket.gaierror):
        return "dns"
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(reason, ConnectionRefusedError):
        return "refused"
    text = str(reason).lower()
    if "tunnel connection failed" in text:
        return "tunnel"
    if "timed out" in text:
        return "timeout"
    if any(w in text for w in DNS_WORDS):
        return "dns"
    if any(w in text for w in REFUSED_WORDS):
        return "refused"
    if any(w in text for w in UNREACHABLE_WORDS):
        return "unreachable"
    return None


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def dec(x):
    """Decimal from a JSON number, None when missing or not positive."""
    if x is None or isinstance(x, bool):
        return None
    try:
        d = x if isinstance(x, Decimal) else Decimal(str(x))
    except (InvalidOperation, ValueError):
        return None
    if not d.is_finite() or d <= 0:
        return None
    return d


def q2(d):
    return None if d is None else d.quantize(CENT, rounding=ROUND_HALF_UP)


def money(d):
    """1234.5 -> '1,234.50'. None -> '-'."""
    if d is None:
        return "-"
    return "{:,.2f}".format(q2(d))


def money_cur(d, cur):
    return "-" if d is None else "{} {}".format(money(d), cur)


def jnum(d):
    """Money for JSON output: a decimal string, never a float."""
    return None if d is None else str(q2(d))


def pct(d):
    return "-" if d is None else "{:+.1f}%".format(d)


AMOUNT_RE = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?$")
AMOUNT_SYMBOLS = {"$": "USD", "\u20ac": "EUR"}


def parse_amount(raw, flag="--price"):
    """'150', '1,250.50', '$1,250' -> (Decimal, currency named by the symbol or None).

    Refuses anything that is not a positive, finite amount: nan, inf, 0, -5, '1,25'.
    """
    s = str(raw if raw is not None else "").strip()
    symbol_cur = None
    for sym, cur in AMOUNT_SYMBOLS.items():
        if s.startswith(sym) or s.endswith(sym):
            symbol_cur = cur
            s = s.strip(sym).strip()
            break
    if not AMOUNT_RE.match(s):
        raise ToolError(
            "{} expects a positive amount such as 150 or 1,250.50 (decimal point, not a decimal comma; "
            "the currency goes in --currency USD or EUR). Got '{}'.".format(flag, raw)
        )
    d = Decimal(s.replace(",", ""))
    if not d.is_finite() or d <= 0:
        raise ToolError("{} expects an amount above zero. Got '{}'.".format(flag, raw))
    return d, symbol_cur


def parse_fx_override(raw):
    """--fx value -> Decimal USD per EUR, or None when the flag is absent. A bad value stops the run."""
    if raw is None:
        return None
    try:
        rate = Decimal(str(raw).strip())
    except InvalidOperation:
        raise ToolError("--fx expects a number: how many USD for 1 EUR, for example 1.07")
    if not rate.is_finite() or not (Decimal("0.5") < rate < Decimal("2.5")):
        raise ToolError("--fx {} does not look like a USD per EUR rate (expected between 0.5 and 2.5).".format(raw))
    return rate


def table(headers, rows, aligns=None, indent="  "):
    if not rows:
        return []
    aligns = aligns or "l" * len(headers)
    widths = [len(str(h)) for h in headers]
    for r in rows:
        for i, c in enumerate(r):
            widths[i] = max(widths[i], len(str(c)))
    out = []
    for r in [headers] + list(rows):
        cells = []
        for i, c in enumerate(r):
            s = str(c)
            cells.append(s.rjust(widths[i]) if aligns[i] == "r" else s.ljust(widths[i]))
        out.append((indent + "  ".join(cells)).rstrip())
    return out


def parse_http_date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def fmt_dt(d):
    return d.strftime("%Y-%m-%d %H:%M UTC") if d else None


# --------------------------------------------------------------------------
# network + cache
# --------------------------------------------------------------------------
def home_dir():
    """The home folder, or None where the system defines none (no HOME, no passwd entry, a bare service)."""
    try:
        return Path.home()
    except (RuntimeError, KeyError, OSError):
        return None


def owned_by_me(folder):
    """False when, on a system with user ids, another user owns this folder.

    The temp folder is shared by every user of the machine: a 'bounty-skill' folder made there
    by someone else could hold a planted price file. A folder that does not exist yet is fine:
    this run makes it. On Windows there is no user id to compare and the answer is True."""
    getuid = getattr(os, "getuid", None)
    if getuid is None:
        return True
    try:
        st = os.stat(str(folder))
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return st.st_uid == getuid()


def fallback_cache_root():
    """Second place for the cache: <temp folder>/bounty-skill/price.

    None when there is no temp folder, when the temp folder Python offers is the current folder
    (the user's project: nothing is written there), or when another user owns <temp>/bounty-skill."""
    try:
        temp = Path(tempfile.gettempdir())
    except (OSError, RuntimeError, KeyError):
        return None
    try:
        if temp.resolve() == Path.cwd().resolve():
            return None
    except (OSError, RuntimeError):
        return None
    base = temp / "bounty-skill"
    if not owned_by_me(base):
        return None
    return base / "price"


def cache_root():
    """The cache folder this tool prefers, or None when no folder is known at all (no BOUNTY_CACHE,
    no home folder, no temp folder): the tool then runs with no cache. Never creates a folder: a
    folder is made only when a file is saved."""
    base = os.environ.get("BOUNTY_CACHE")
    if base:
        return Path(base) / "price"
    home = home_dir()
    if home is not None:
        return home / ".cache" / "bounty-skill" / "price"
    return fallback_cache_root()


def cache_name(url):
    u = urlparse(url)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", u.netloc + u.path).strip("_")
    if not re.search(r"\.(json|xml|txt)$", name):
        name += ".json"
    return name


class Net(object):
    """One polite HTTP reader with a disk cache. Every request goes through get()."""

    def __init__(self, offline=False, root=None):
        self.offline = offline
        self.root = Path(root) if root else cache_root()  # None: no folder is known, no cache
        self.requests = []  # urls fetched over the network in this run
        self.notes = []
        self._last = {}
        self._stale_hosts = set()
        self._cache_warned = False
        self._write_root = None  # the folder this run could save files in
        self._no_cache = False  # True once no folder at all could be written
        # reads look in the temp folder too only when nobody named the folder (no root, no BOUNTY_CACHE)
        self._fallback_reads = root is None and not os.environ.get("BOUNTY_CACHE")

    # -- cache ------------------------------------------------------------
    def read_root(self):
        """The folder cache reads come from. Never creates a folder.

        The folder this run saved files in; else the preferred folder when it exists; else, when no
        folder was named, the fallback under the temp folder, where an earlier run may have saved them.
        """
        if self._write_root is not None:
            return self._write_root
        try:
            if self.root is not None and self.root.is_dir():
                return self.root
        except OSError:
            pass
        fb = fallback_cache_root() if self._fallback_reads else None
        try:
            if fb is not None and fb != self.root and fb.is_dir():
                return fb
        except OSError:
            pass
        return self.root

    def _save(self, writer):
        """Call writer(folder) in the first cache folder that can be written. Returns that folder or None."""
        if self._no_cache:
            return None
        tried = []
        last = None
        for folder in (self._write_root, self.root, fallback_cache_root()):
            if folder is None or folder in tried:
                continue
            tried.append(folder)
            try:
                folder.mkdir(parents=True, exist_ok=True)
                writer(folder)
            except OSError as e:
                last = e
                continue
            self._write_root = folder
            return folder
        self._no_cache = True
        if not self._cache_warned:
            self._cache_warned = True
            if self.root is None and not tried:
                self.notes.append(
                    "No cache folder is known (no BOUNTY_CACHE, no home folder, no temp folder): nothing was "
                    "saved, so the next run downloads the files again. Point BOUNTY_CACHE at a folder this agent "
                    "can write."
                )
            else:
                self.notes.append(
                    "The cache folder {} cannot be written ({}), nor the one under the temp folder: nothing was saved, "
                    "so the next run downloads the files again. Point BOUNTY_CACHE at a folder this agent can write.".format(
                        self.root, last.__class__.__name__ if last else "no folder"
                    )
                )
        return None

    def paths(self, url):
        """(file, sidecar) in the folder reads come from, or (None, None) when no folder is known."""
        base = self.read_root()
        if base is None:
            return None, None
        p = base / cache_name(url)
        return p, p.with_name(p.name + ".meta.json")

    def read_meta(self, url):
        p, mp = self.paths(url)
        if p is None:
            return None
        try:
            if not p.is_file():
                return None
        except OSError:
            return None
        meta = {}
        if mp.exists():
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                meta = {}
        if not isinstance(meta, dict):
            meta = {}
        meta.setdefault("url", url)
        if isinstance(meta.get("fetched_at"), bool) or not isinstance(meta.get("fetched_at"), (int, float)):
            meta["fetched_at"] = p.stat().st_mtime
        meta["path"] = str(p)
        meta["bytes"] = p.stat().st_size
        meta["age_hours"] = max(0.0, (time.time() - float(meta["fetched_at"])) / 3600.0)
        return meta

    def get(self, url, ttl=TTL_DAILY, expect="json"):
        """Return (bytes, meta). Uses the cache when it is fresh, or always when offline."""
        p, mp = self.paths(url)
        meta = self.read_meta(url)
        if meta is not None:
            fresh = meta["age_hours"] * 3600.0 < ttl
            if fresh or self.offline:
                meta["from_cache"] = True
                meta["stale"] = not fresh
                host = urlparse(url).netloc
                if not fresh and host not in self._stale_hosts:
                    self._stale_hosts.add(host)
                    self.notes.append(
                        "Offline: the cached copy of {} was downloaded {:.0f} h ago (fresh for {:.0f} h). "
                        "These can be old prices: read the data dates before using a number, or run without --offline.".format(
                            host, meta["age_hours"], ttl / 3600.0
                        )
                    )
                return p.read_bytes(), meta
        if self.offline:
            raise CacheMiss(
                "{} is not in the cache ({}). Run once without --offline.".format(
                    url, p if p is not None else "no cache folder is known")
            )
        try:
            body, headers = self._fetch(url, expect)
        except SourceBlocked:
            raise
        except ToolError as e:
            if meta is not None:
                self.notes.append(
                    "Could not refresh {} ({}). Using the cached copy, {:.0f} h old.".format(
                        urlparse(url).netloc, e, meta["age_hours"]
                    )
                )
                meta["from_cache"] = True
                meta["stale"] = True
                return p.read_bytes(), meta
            raise
        new_meta = {
            "url": url,
            "fetched_at": time.time(),
            "last_modified": headers.get("last-modified"),
            "etag": headers.get("etag"),
        }
        name = cache_name(url)

        def write(folder):
            target = folder / name
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(body)
            os.replace(str(tmp), str(target))
            target.with_name(target.name + ".meta.json").write_text(json.dumps(new_meta, indent=1), encoding="utf-8")

        # a folder that cannot be written (read-only sandbox): the temp folder, else no cache; the prices are still shown
        saved = self._save(write)
        new_meta.update(
            {
                "path": str(saved / name) if saved is not None else "not saved: no cache folder",
                "bytes": len(body),
                "age_hours": 0.0,
                "from_cache": False,
                "stale": False,
            }
        )
        return body, new_meta

    # -- network ----------------------------------------------------------
    def _throttle(self, host):
        base = self.read_root()
        seen = {}
        try:
            if base is not None:
                seen = json.loads((base / "_hosts.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            seen = {}
        if not isinstance(seen, dict):
            seen = {}
        try:
            before = float(seen.get(host, 0))
        except (TypeError, ValueError):
            before = 0.0
        last = max(before, self._last.get(host, 0.0))
        wait = MIN_GAP - (time.time() - last)
        if 0 < wait <= MIN_GAP:
            time.sleep(wait)
        self._last[host] = time.time()
        seen[host] = self._last[host]
        text = json.dumps(seen)
        self._save(lambda folder: (folder / "_hosts.json").write_text(text, encoding="utf-8"))

    def _fetch(self, url, expect):
        host = urlparse(url).netloc
        if len(self.requests) >= MAX_REQUESTS:
            raise ToolError(
                "Request budget of {} reached for one run. Stopping: this tool never loops over a source.".format(
                    MAX_REQUESTS
                )
            )
        last_err = None
        timeout = timeout_seconds()
        for attempt in (1, 2):  # at most one retry
            self._throttle(host)
            self.requests.append(url)
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    body = resp.read()
                    # header names are case-insensitive: a server may send 'last-modified'
                    headers = {str(k).lower(): v for k, v in resp.headers.items()}
            except urllib.error.HTTPError as e:
                if e.code in (401, 403, 429):
                    raise SourceBlocked(
                        "{} answered HTTP {}. Stopping here and not working around it. "
                        "Wait (tcgcsv throttles for about 10 minutes) and try again later, "
                        "or use --offline to read the cached copy.".format(host, e.code)
                    )
                if e.code == 404:
                    raise SourceError("{} answered HTTP 404 for {}".format(host, url))
                last_err = "HTTP {}".format(e.code)
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                if blocked_kind(e):
                    # a refused tunnel, a name that does not resolve, a timeout, a refused connection:
                    # a second try gives the same answer, so stop at once
                    raise NoNetwork(blocked_sentence(host))
                last_err = "network error: {}".format(getattr(e, "reason", e))
            else:
                check_body(body, expect, host)
                return body, headers
            if attempt == 1:
                time.sleep(2)
        if last_err and last_err.startswith("network error"):
            raise NoNetwork(
                "{} could not be reached ({}). Nothing was downloaded, so there is no price to show: "
                "do not replace it with a number from memory. If this agent runs in a sandbox with no "
                "network, allow these three hosts and run again: {}. cardid.py and links.py need no "
                "network and still work.".format(host, last_err, ", ".join(SOURCE_HOSTS))
            )
        raise SourceError("{} could not be read ({}).".format(host, last_err))


def check_body(body, expect, host):
    """Stop on challenge pages and on content that is not what the source normally serves."""
    head = body[:600].lstrip().lower()
    looks_html = head.startswith(b"<!doctype html") or head.startswith(b"<html")
    if looks_html:
        marks = (b"captcha", b"challenge", b"just a moment", b"cf-", b"access denied", b"attention required")
        if any(m in body[:20000].lower() for m in marks):
            raise SourceBlocked(
                "{} served a challenge or block page instead of data. Stopping here and not working around it.".format(host)
            )
        raise SourceError("{} served an HTML page instead of data.".format(host))
    if expect == "json" and not (head.startswith(b"{") or head.startswith(b"[")):
        raise SourceError("{} did not serve JSON.".format(host))
    if expect == "xml" and not head.startswith(b"<"):
        raise SourceError("{} did not serve XML.".format(host))


def load_json(net, url, ttl=TTL_DAILY):
    body, meta = net.get(url, ttl=ttl, expect="json")
    try:
        return json.loads(body.decode("utf-8"), parse_float=Decimal), meta
    except ValueError:
        raise SourceError("{} holds unreadable JSON ({}).".format(urlparse(url).netloc, meta.get("path")))


# --------------------------------------------------------------------------
# codes
# --------------------------------------------------------------------------
CODE_RE = re.compile(r"^([A-Z]{1,4})[-_ ]?(\d{2})[-_ ]?(\d{3})$")
PROMO_CODE_RE = re.compile(r"^(P)[-_ ]?(\d{3})$")
SET_RE = re.compile(r"^([A-Z]{2,4})[-_ ]?(\d{2})$")
SUFFIX_RE = re.compile(r"[_-]([PR]\d{1,2})$")
EMBEDDED_CODE_RE = re.compile(r"(?<![A-Z0-9])([A-Z]{2,4})-?(\d{2})-(\d{3})(?!\d)")


def normalize_code(raw):
    """'op05-119', 'OP-05-119', 'OP05-119_p1' -> ('OP05-119', suffix or None)."""
    s = (raw or "").strip().upper()
    suffix = None
    m = SUFFIX_RE.search(s)
    if m and len(s) > len(m.group(0)) + 4:
        suffix = m.group(1).lower()
        s = s[: m.start()]
    m = PROMO_CODE_RE.match(s)
    if m:
        return "P-" + m.group(2), suffix
    m = CODE_RE.match(s)
    if m:
        return "{}{}-{}".format(m.group(1), m.group(2), m.group(3)), suffix
    hint = ""
    found = []
    for a, b, c in EMBEDDED_CODE_RE.findall(s):
        code = "{}{}-{}".format(a, b, c)
        if code not in found:
            found.append(code)
    if found:
        hint = (
            " The text holds {}: run the command with that number alone. Other words in a listing title "
            "(PSA 10, Japanese, Parallel...) are not read here: name the printing yourself or run cardid.py parse on the title.".format(
                " and ".join(found[:3])
            )
        )
    raise ToolError(
        "'{}' is not a card number of the modern game. Expected a number as printed on the card, "
        "for example OP05-119, ST01-012, EB01-006 or P-001.{}{}".format(raw, hint, older_card_hint(raw))
    )


def older_card_hint(raw):
    """One sentence when the card list files the code under a collection from before 2022."""
    try:
        index, _ = load_index()
    except Exception:
        return ""
    want = re.sub(r"[^A-Z0-9]", "", (raw or "").upper())
    if not index or not want:
        return ""
    lines = index.get("lines", {})
    names = []
    listed = None  # the code as the card list writes it, for example C-A2 for a typed 'c a2'
    for c in index.get("cards", []):
        if re.sub(r"[^A-Z0-9]", "", str(c.get("c", "")).upper()) != want:
            continue
        info = lines.get(str(c.get("s", "")).split("/")[0]) or {}
        if info.get("era") == "vintage" and info.get("name") and info["name"] not in names:
            names.append(info["name"])
            if listed is None and str(c.get("c", "")).strip():
                listed = str(c.get("c")).strip()
    if not names:
        return ""
    shown_code = listed or (raw or "").strip()
    if re.search(r"\s", shown_code):
        shown_code = '"{}"'.format(shown_code)
    shown = ", ".join(names[:3]) + (" and others" if len(names) > 3 else "")
    return (
        " The card list has this code under {}: a collection from before 2022, which the price files do not "
        "cover. There is no price row for it. Next: links.py card {} --lang jp, then the last sales the user "
        "brings back (links.py comps)."
    ).format(shown, shown_code)


def normalize_set(raw):
    s = (raw or "").strip().upper()
    m = SET_RE.match(s)
    if not m:
        raise ToolError("'{}' is not a set code. Expected for example OP05, EB01, PRB01 or ST21.".format(raw))
    return m.group(1) + m.group(2)


def code_prefix(code):
    return code.split("-")[0]


# --------------------------------------------------------------------------
# Bountypedia card index (optional, read-only)
# --------------------------------------------------------------------------
def index_candidates():
    out = []
    env = os.environ.get("BOUNTY_DATA_DIR")
    if env:
        out.append(Path(env) / "cards-index.json")
    here = Path(__file__).resolve()
    if len(here.parents) >= 2:
        # <skills folder>/bounty/scripts/prices.py -> <skills folder>/bounty/data/
        mine = here.parents[1] / "data" / "cards-index.json"
        out.append(mine)
        try:
            if mine.is_file():
                return out  # the copy next to the script is there: the home folder is not needed
        except OSError:
            pass
    home = home_dir()
    if home is not None:  # no home folder in this environment: skip that place
        out.append(home / ".cache" / "bounty-skill" / "cards-index.json")
    return out


def load_index():
    """Return (index or None, one-line message or None)."""
    tried = index_candidates()
    for p in tried:
        if p.is_file():
            try:
                with open(str(p), "r", encoding="utf-8-sig") as f:
                    return json.load(f), None
            except (OSError, ValueError):
                return None, "Bountypedia card index at {} could not be read. Continuing without the version list.".format(p)
    return None, (
        "Bountypedia card index not found (looked for cards-index.json in {}). It ships in the data/ folder "
        "of this skill: point BOUNTY_DATA_DIR at that folder. Continuing without the version list."
    ).format(", ".join(str(p.parent) for p in tried))


def index_versions(index, code):
    if not index:
        return []
    lines = index.get("lines", {})
    sets = index.get("sets", {})
    out = []
    for c in index.get("cards", []):
        if c.get("c") != code:
            continue
        s = c.get("s", "")
        line = s.split("/")[0]
        era = (lines.get(line) or {}).get("era", "modern")
        out.append(
            {
                "slug": c.get("g"),
                "name": c.get("n"),
                "rarity": c.get("r"),
                "set": s,
                "set_name": (sets.get(s) or {}).get("name"),
                "distribution": c.get("d"),
                "url": "https://bountypedia.com/en/one-piece/{}/{}/{}/".format(era, s, c.get("g")),
            }
        )
    return out


def index_set_code(slug):
    """'optcg/op-05' -> 'OP05'; promo style sets -> None."""
    m = re.match(r"^optcg/([a-z]{2,3})-(\d{2})$", slug or "")
    return (m.group(1).upper() + m.group(2)) if m else None


# --------------------------------------------------------------------------
# TCGplayer (through tcgcsv)
# --------------------------------------------------------------------------
GROUP_CODE_RE = re.compile(r"(OP|ST|EB|PRB|LT|SD)-?(\d{2})")


def group_info(g):
    abbr = (g.get("abbreviation") or "").strip()
    name = g.get("name") or ""
    codes = [a + b for a, b in GROUP_CODE_RE.findall(abbr.upper())]
    if re.search(r"\b(PRE|RE|ANN)$", abbr) or "Release Event" in name or "Pre-Release" in name:
        kind = "release-event"
    elif abbr == "OP-PR" or not codes:
        kind = "promo"
    elif codes[0].startswith("ST"):
        kind = "starter"
    elif codes[0][:2] in ("OP", "EB", "PR"):
        kind = "booster"
    else:
        kind = "deck-set"
    return {
        "id": g.get("groupId"),
        "abbr": abbr,
        "name": name,
        "codes": codes,
        "kind": kind,
        "published": (g.get("publishedOn") or "")[:10],
    }


def load_groups(net):
    data, meta = load_json(net, URL_TCG_GROUPS)
    return [group_info(g) for g in data.get("results", [])], meta


def ext(product, key):
    for e in product.get("extendedData") or []:
        if e.get("name") == key:
            return e.get("value")
    return None


def load_group(net, gid):
    """Products and prices of one group: two requests when not cached."""
    pdata, pmeta = load_json(net, URL_TCG_GROUP.format(gid=gid, kind="products"))
    rdata, rmeta = load_json(net, URL_TCG_GROUP.format(gid=gid, kind="prices"))
    prices = {}
    for r in rdata.get("results", []):
        prices.setdefault(r.get("productId"), []).append(r)
    return pdata.get("results", []), prices, rmeta


# token -> (key, tier, label). Tier is the usual price order inside one set:
# base < Alternate Art / Parallel < SP / Wanted Poster / Treasure Rare < Manga.
VARIANT_TOKENS = [
    (r"manga", "manga", Decimal("3"), "Manga"),
    (r"red super alternate art", "saa", Decimal("2.75"), "Red Super Alternate Art"),
    (r"super alternate art", "saa", Decimal("2.5"), "Super Alternate Art"),
    (r"sp", "sp", Decimal("2"), "SP"),
    (r"wanted poster", "wanted", Decimal("2"), "Wanted Poster"),
    (r"tr|treasure rare|treasure", "treasure", Decimal("2"), "Treasure Rare"),
    (r"alternate art|alt art", "alt", Decimal("1"), "Alternate Art"),
    (r"parallel", "alt", Decimal("1"), "Parallel"),
    (r"full art", "fullart", Decimal("1"), "Full Art"),
    (r"jolly roger foil", "foil", Decimal("0.5"), "Jolly Roger Foil"),
    (r"textured foil", "foil", Decimal("0.5"), "Textured Foil"),
    (r"pirate foil", "foil", Decimal("0.5"), "Pirate Foil"),
    (r"reprint", "reprint", Decimal("0"), "Reprint"),
    (r"gold", "gold", None, "Gold"),
    (r"silver", "silver", None, "Silver"),
]
MAIN_ORDER = ["manga", "saa", "sp", "wanted", "treasure", "alt", "fullart", "foil", "reprint"]
MODIFIERS = {"gold": Decimal("0.5"), "silver": Decimal("0.25")}
EVENTISH_RE = re.compile(
    r"\d|pack|vol|regional|champion|anniversary|set|judge|winner|finalist|promo|edition|collection|event|cup|"
    r"tournament|version|release|fest|stamp|signature|sign|errata|topper|silhouette|kit|party|binder|gift|film|store",
    re.I,
)
NUM_TOKEN_RE = re.compile(r"^(\d{3}|[A-Z]{1,4}\d{0,2}-\d{3})$")


def name_tokens(name):
    """Tokens in round brackets, then tags in square brackets kept as '[Winner]'."""
    toks = [t.strip() for t in re.findall(r"\(([^)]*)\)", name or "") if not NUM_TOKEN_RE.match(t.strip())]
    toks += ["[{}]".format(t.strip()) for t in re.findall(r"\[([^\]]*)\]", name or "") if t.strip()]
    return toks


def join_stamps(stamps):
    plain = [x for x in stamps if not x.startswith("[")]
    tags = [x for x in stamps if x.startswith("[")]
    return " ".join([", ".join(plain)] * bool(plain) + tags)


def classify_token(tok):
    low = tok.lower()
    for pat, key, tier, label in VARIANT_TOKENS:
        if re.fullmatch(pat, low):
            return key, tier, label
    return None


def parse_variant(tokens, group_kind, alias=()):
    """Variant label and tier from the name tokens of one TCGplayer product.

    Returns {'label', 'tier' (Decimal or None when it cannot be ranked), 'stamps'}.
    """
    known = OrderedDict()
    stamps = []
    for t in tokens:
        if t in alias:
            continue
        c = classify_token(t)
        if c:
            known.setdefault(c[0], []).append(c)
        else:
            stamps.append(t)
    main = next((k for k in MAIN_ORDER if k in known), None)
    mods = [k for k in MODIFIERS if k in known]
    tier = None
    parts = []
    if main is None:
        tier = Decimal("0")
        if group_kind == "promo":
            parts.append("promo: " + join_stamps(stamps) if stamps else "promo or event printing")
            stamps_shown = True
        elif group_kind == "release-event":
            parts.append("release event stamp")
            stamps_shown = False
        else:
            stamps_shown = bool(stamps)
            parts.append(join_stamps(stamps) if stamps else "base")
    else:
        stamps_shown = False
        label = known[main][0][2]
        tier = known[main][0][1]
        if main == "sp" and mods:
            label = "SP " + known[mods[0]][0][2]
            tier += MODIFIERS[mods[0]]
        parts.append(label)
        subsumed = {main} | (set(mods) if main == "sp" else set())
        if main == "manga":
            subsumed |= {"alt"}
        for k, items in known.items():
            if k in subsumed or k in MODIFIERS:
                continue
            for it in items:
                parts.append(it[2])
                if it[1] is not None and it[1] > tier:
                    tier = it[1]
    if mods and main != "sp":
        parts.extend(known[m][0][2] for m in mods)
        tier = None  # an unusual gold or silver variant: do not rank it
    if stamps:
        if not stamps_shown:
            parts.append(join_stamps(stamps))
        tier = None  # event stamps and special editions have no usual price order
    return {"label": " + ".join(parts), "tier": tier, "stamps": stamps}


def tcg_rows_for(code, group, products, prices):
    """All price rows of one card number inside one TCGplayer group."""
    hits = [p for p in products if (ext(p, "Number") or "").strip().upper() == code]
    if not hits:
        return []
    token_lists = [name_tokens(p.get("name")) for p in hits]
    alias = set()
    if group["kind"] != "promo":
        common = set(token_lists[0])
        for tl in token_lists[1:]:
            common &= set(tl)
        alias = {t for t in common if not classify_token(t) and not t.startswith("[") and not EVENTISH_RE.search(t)}
    rows = []
    for p, toks in zip(hits, token_lists):
        v = parse_variant(toks, group["kind"], alias)
        plist = prices.get(p.get("productId")) or [None]
        for r in plist:
            r = r or {}
            rows.append(
                {
                    "market_name": "TCGplayer",
                    "currency": "USD",
                    "group_id": group["id"],
                    "group": group["abbr"],
                    "group_kind": group["kind"],
                    "group_codes": group["codes"],
                    "product_id": p.get("productId"),
                    "name": p.get("name"),
                    "rarity": ext(p, "Rarity"),
                    "variant": v["label"],
                    "tier": v["tier"],
                    "sub_type": r.get("subTypeName"),
                    "sub_count": len(plist),
                    "market": dec(r.get("marketPrice")),
                    "low": dec(r.get("lowPrice")),
                    "mid": dec(r.get("midPrice")),
                    "high": dec(r.get("highPrice")),
                    "has_price_row": bool(r),
                    "url": p.get("url"),
                }
            )
    for r in rows:
        r["flags"] = tcg_flags(r)
    return rows


def tcg_flags(r):
    f = []
    if not r["has_price_row"] or (r["market"] is None and r["low"] is None):
        f.append("no price row: nothing listed or sold recently")
    elif r["market"] is None:
        f.append("no recent sales: the low is an asking price, not a sale")
    else:
        if r["low"] is not None and r["low"] > r["market"] * Decimal("1.5"):
            f.append("lowest ask is {:.0f}% above market: few copies listed".format((r["low"] / r["market"] - 1) * 100))
        if r["low"] is not None and r["market"] >= 20 and r["low"] < r["market"] * Decimal("0.5"):
            f.append("lowest ask is far below market: check the condition or a wrong listing")
    return f


def tcg_sort_key(r):
    ref = r["market"] if r["market"] is not None else r["low"]
    return (r["market"] is None, ref is None, ref or Decimal(0), r["product_id"] or 0)


# --------------------------------------------------------------------------
# Cardmarket public files
# --------------------------------------------------------------------------
CM_NUM_RE = re.compile(r"\(\s*([A-Z]{1,4}\d{0,2}-\d{3})\s*\)\s*$")
JP_LABEL_RE = re.compile(r"\((?:Non-English|Japanese|Asia Region Lega[^)]*)\)", re.I)
EN_LABEL_RE = re.compile(r"\(English Version\)", re.I)
PAIRABLE_KINDS = ("booster", "starter", "release-event")


def cm_number(name):
    m = CM_NUM_RE.search(name or "")
    return m.group(1) if m else None


def load_cm(net, want_nonsingles=False, want_singles=True):
    out = {"singles": [], "nonsingles": [], "prices": {}, "meta": {}}
    pdata, pmeta = load_json(net, URL_CM_PRICES)
    out["prices"] = {r.get("idProduct"): r for r in pdata.get("priceGuides", [])}
    out["meta"]["prices"] = dict(pmeta, created=pdata.get("createdAt"))
    if want_singles:
        sdata, smeta = load_json(net, URL_CM_SINGLES)
        out["singles"] = sdata.get("products", [])
        out["meta"]["singles"] = dict(smeta, created=sdata.get("createdAt"))
    if want_nonsingles:
        ndata, nmeta = load_json(net, URL_CM_NONSINGLES)
        out["nonsingles"] = ndata.get("products", [])
        out["meta"]["nonsingles"] = dict(nmeta, created=ndata.get("createdAt"))
    return out


def expansions_path():
    return Path(__file__).resolve().parent.parent / "references" / "expansions.json"


def load_expansions():
    p = expansions_path()
    if not p.is_file():
        return {}, {"missing": True, "path": str(p)}
    with open(str(p), "r", encoding="utf-8") as f:
        data = json.load(f)
    exps = {int(k): v for k, v in (data.get("expansions") or {}).items()}
    return exps, {"missing": False, "path": str(p), "checked": data.get("checked")}


def cm_rows_for(code, cm, exps):
    hits = [p for p in cm["singles"] if cm_number(p.get("name")) == code]
    by_exp = {}
    for p in hits:
        by_exp.setdefault(p.get("idExpansion"), []).append(p)
    rows = []
    for eid, plist in by_exp.items():
        plist.sort(key=lambda p: p.get("idProduct") or 0)
        e = exps.get(eid)
        for i, p in enumerate(plist):
            pr = cm["prices"].get(p.get("idProduct")) or {}
            row = {
                "market_name": "Cardmarket",
                "currency": "EUR",
                "id_product": p.get("idProduct"),
                "name": p.get("name"),
                "id_expansion": eid,
                "set": (e or {}).get("set"),
                "lang": (e or {}).get("lang", "unknown"),
                "kind": (e or {}).get("kind"),
                "confidence": (e or {}).get("confidence"),
                "in_map": e is not None,
                "position": i + 1,
                "count": len(plist),
                "trend": dec(pr.get("trend")),
                "avg7": dec(pr.get("avg7")),
                "avg30": dec(pr.get("avg30")),
                "avg1": dec(pr.get("avg1")),
                "low": dec(pr.get("low")),
                "date_added": (p.get("dateAdded") or "")[:10],
                "pairs_with": None,
            }
            row["flags"] = cm_flags(row)
            rows.append(row)
    return rows


def cm_flags(r):
    f = []
    if r["trend"] is None:
        f.append("no trend price: no usable sales data")
        return f
    if r["avg7"] is None:
        f.append("no 7-day average: few or no sales this week")
    if r["avg7"] is not None and r["avg30"] is not None:
        diff = abs(r["avg7"] - r["avg30"]) / r["avg30"] * 100
        if diff > 40:
            f.append("avg7 and avg30 differ by {:.0f}%: moving or thin market".format(diff))
    if r["low"] is not None:
        if r["low"] > r["trend"] * Decimal("1.3"):
            f.append("lowest ask {} EUR is above trend: few copies listed".format(money(r["low"])))
        elif r["trend"] >= 20 and r["low"] < r["trend"] * Decimal("0.3"):
            f.append("lowest ask {} EUR is far below trend: check the condition or a wrong listing".format(money(r["low"])))
    return f


def cm_sort_key(r):
    return (r["trend"] is None, r["trend"] or Decimal(0), r["id_product"] or 0)


# --------------------------------------------------------------------------
# FX
# --------------------------------------------------------------------------
def load_fx(net, override=None):
    """EUR based rates. Returns {'USD': Decimal, 'JPY': Decimal or None, 'date', 'source'} or None."""
    if override is not None:
        rate = parse_fx_override(override)
        return {"USD": rate, "JPY": None, "date": utcnow().strftime("%Y-%m-%d"), "source": "user-supplied", "rates": {"USD": rate}}
    try:
        body, meta = net.get(URL_ECB, expect="xml")
    except CacheMiss:
        return None
    text = body.decode("utf-8", "replace")
    m = re.search(r"time=['\"](\d{4}-\d{2}-\d{2})['\"]", text)
    rates = dict(re.findall(r"currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([0-9.]+)['\"]", text))
    if "USD" not in rates:
        raise SourceError("The ECB file holds no USD rate.")
    all_rates = {}
    for k, v in rates.items():
        try:
            all_rates[k] = Decimal(v)
        except InvalidOperation:
            continue
    return {
        "USD": Decimal(rates["USD"]),
        "JPY": Decimal(rates["JPY"]) if "JPY" in rates else None,
        "date": m.group(1) if m else None,
        "source": "ECB euro reference rate",
        "rates": all_rates,  # every currency of the file, units per 1 EUR
    }


def fx_line(fx):
    if not fx:
        return "FX: no rate available (ECB file not in cache). Pass --fx USD_PER_EUR to convert."
    s = "FX: 1 EUR = {} USD ({}, {})".format(fx["USD"], fx["source"], fx["date"])
    if fx.get("JPY"):
        s += "; 1 EUR = {} JPY".format(fx["JPY"])
    return s


def eur_to_usd(x, fx):
    return None if (x is None or not fx) else x * fx["USD"]


def usd_to_eur(x, fx):
    return None if (x is None or not fx) else x / fx["USD"]


# --------------------------------------------------------------------------
# gathering one card
# --------------------------------------------------------------------------
def select_groups(groups, code, hints, extra, cap=MAX_GROUPS):
    """Pick the few TCGplayer groups worth reading for one card. Never all of them."""
    prefix = code_prefix(code)
    chosen = OrderedDict()
    passed = []
    home_events = any(h[0] == "HOME-EVENTS" for h in hints)

    def add(g, pri, why):
        cur = chosen.get(g["id"])
        if cur is None or pri < cur[0]:
            chosen[g["id"]] = (pri, g, why)

    for g in groups:
        if prefix != "P" and prefix in g["codes"]:
            if g["kind"] != "release-event":
                add(g, 0, "home set of the number")
            elif home_events:
                add(g, 2, "release event group of the home set")
            else:
                passed.append((g, "no release event printing of this number in the Cardmarket catalogue"))
        if g["abbr"].upper().replace(" ", "") in extra or str(g["id"]) in extra:
            add(g, 0, "asked with --groups")
    for set_code, kind, src in hints:
        for g in groups:
            if set_code == "HOME-EVENTS":
                continue
            if set_code == "PROMO":
                if g["abbr"] == "OP-PR":
                    add(g, 0 if prefix == "P" else 3, "promo printing listed by " + src)
            elif set_code in g["codes"]:
                if kind == "release-event" and g["kind"] == "release-event":
                    add(g, 2, "release event printing listed by " + src)
                elif kind != "release-event" and g["kind"] != "release-event":
                    add(g, 1, "printing listed by " + src)
    if prefix == "P":
        for g in groups:
            if g["abbr"] == "OP-PR":
                add(g, 0, "promo number")
    ordered = sorted(chosen.values(), key=lambda t: (t[0], t[1]["published"], t[1]["id"]))
    picked = [(g, why) for _, g, why in ordered[:cap]]
    skipped = [(g, "over the limit of {} groups per card".format(cap)) for _, g, why in ordered[cap:]]
    skipped += [(g, why) for g, why in passed if g["id"] not in chosen]
    return picked, skipped


def gather(net, code, extra_groups=(), want_tcg=True, want_cm=True):
    """Read both markets for one card number. Returns a dict of rows and metadata."""
    exps, exp_meta = load_expansions()
    index, index_msg = load_index()
    versions = index_versions(index, code)
    out = {
        "code": code,
        "name": versions[0]["name"] if versions else None,
        "versions": versions,
        "index_message": index_msg,
        "exp_meta": exp_meta,
        "tcg_rows": [],
        "cm_rows": [],
        "groups_read": [],
        "groups_skipped": [],
        "tcg_dates": [],
        "cm_meta": {},
        "notes": [],
    }
    cm = None
    if want_cm:
        cm = load_cm(net)
        out["cm_rows"] = cm_rows_for(code, cm, exps)
        out["cm_meta"] = cm["meta"]
        if not out["name"] and out["cm_rows"]:
            out["name"] = re.sub(r"\s*\([^)]*\)\s*$", "", out["cm_rows"][0]["name"])
        if exp_meta.get("missing"):
            out["notes"].append(
                "references/expansions.json is missing: the language of every Cardmarket expansion is unknown."
            )
    if want_tcg:
        hints = []
        if not out["cm_rows"]:
            hints.append(("HOME-EVENTS", "release-event", "no Cardmarket row to guide the choice"))
        for r in out["cm_rows"]:
            if not r["in_map"]:
                # an expansion missing from the map could be anything: read the event groups too
                hints.append(("HOME-EVENTS", "release-event", "an unmapped Cardmarket expansion"))
                hints.append(("PROMO", "promo", "an unmapped Cardmarket expansion"))
            elif r["set"] and r["set"] not in ("P", "MIXED") and r["kind"] in PAIRABLE_KINDS + ("deck-set",):
                hints.append((r["set"], r["kind"], "the Cardmarket catalogue"))
            else:
                hints.append(("PROMO", "promo", "the Cardmarket catalogue"))
        for v in versions:
            sc = index_set_code(v["set"])
            hints.append((sc, "booster", "the Bountypedia index") if sc else ("PROMO", "promo", "the Bountypedia index"))
        groups, gmeta = load_groups(net)
        extra = {x.strip().upper().replace(" ", "") for x in extra_groups if x.strip()}
        picked, skipped = select_groups(groups, code, hints, extra)
        for g, why in picked:
            try:
                products, prices, rmeta = load_group(net, g["id"])
            except CacheMiss:
                skipped.append((g, "not in the cache (offline)"))
                continue
            rows = tcg_rows_for(code, g, products, prices)
            stamp = group_file_date(rmeta, g["abbr"], out["notes"])
            for r in rows:
                r["file_date"] = stamp  # the date of the price file this row comes from
            out["tcg_rows"].extend(rows)
            out["tcg_dates"].append(stamp)
            out["groups_read"].append({"group": g["abbr"], "id": g["id"], "why": why, "printings": len(rows)})
            if rows and not out["name"]:
                out["name"] = re.sub(r"\s*(\(.*|- [A-Z]{1,4}\d{0,2}-\d{3}.*)$", "", rows[0]["name"]).strip()
        out["groups_skipped"] = [{"group": g["abbr"], "id": g["id"], "why": why} for g, why in skipped]
        out["groups_total"] = len(groups)
    out["tcg_rows"].sort(key=tcg_sort_key)
    return out


def group_file_date(rmeta, abbr, notes):
    """Date of one tcgcsv price file. Falls back to the download time and says so."""
    d = parse_http_date(rmeta.get("last_modified"))
    if d:
        return d
    notes.append(
        "tcgcsv gave no file date for group {}: the time of download is shown as its date, the prices can be older.".format(abbr)
    )
    return dt.datetime.fromtimestamp(float(rmeta["fetched_at"]), dt.timezone.utc)


def tcg_date_text(dates):
    if not dates:
        return "no TCGplayer file read"
    lo, hi = min(dates), max(dates)
    if lo.date() == hi.date():
        return "TCGplayer prices via tcgcsv.com, file dated {}".format(fmt_dt(hi))
    return "TCGplayer prices via tcgcsv.com, files dated {} to {}".format(fmt_dt(lo), fmt_dt(hi))


def price_guide_day(meta):
    """The day the Cardmarket price guide file was created, YYYY-MM-DD, or None."""
    created = (meta.get("prices") or {}).get("created")
    if created and re.match(r"^\d{4}-\d{2}-\d{2}", str(created)):
        return str(created)[:10]
    stamp = parse_http_date((meta.get("prices") or {}).get("last_modified"))
    return stamp.strftime("%Y-%m-%d") if stamp else None


def cm_date_text(meta):
    p = (meta.get("prices") or {}).get("created")
    s = (meta.get("singles") or meta.get("nonsingles") or {}).get("created")
    return "Cardmarket price guide file created {}; catalogue file created {}".format(p or "?", s or "?")


# --------------------------------------------------------------------------
# pairing TCGplayer with Cardmarket English printings
# --------------------------------------------------------------------------
def build_units(tcg_rows, cm_rows, fx):
    """Pair printings set by set. A unit is one set on both markets, for one card number.

    A unit is 'paired' only when every check passes. Otherwise it is 'uncertain'
    and nothing is compared.
    """
    units = []
    used_tcg = set()
    cm_en = [r for r in cm_rows if r["lang"] == "EN" and r["kind"] in PAIRABLE_KINDS and r["set"]]
    keys = OrderedDict()
    for r in cm_en:
        keys.setdefault((r["set"], r["kind"]), []).append(r)
    for (set_code, kind), crows in keys.items():
        trows = [
            t for t in tcg_rows if t["group_codes"] and t["group_codes"][0] == set_code and t["group_kind"] == kind
        ]
        if not trows:
            continue
        for t in trows:
            used_tcg.add(id(t))
        units.append(evaluate_unit(set_code, kind, trows, crows, fx))
    left_tcg = [t for t in tcg_rows if id(t) not in used_tcg]
    paired_cm = {id(r) for u in units for r in u["cm"]}
    left_cm_en = [r for r in cm_rows if r["lang"] == "EN" and id(r) not in paired_cm]
    return units, left_tcg, left_cm_en


def evaluate_unit(set_code, kind, trows, crows, fx):
    reasons = []
    evidence = []
    exp_ids = sorted({r["id_expansion"] for r in crows})
    groups = sorted({t["group"] for t in trows})
    unit = {
        "set": set_code,
        "kind": kind,
        "tcg_groups": groups,
        "cm_expansions": exp_ids,
        "cm_confidence": sorted({r["confidence"] or "?" for r in crows}),
        "tcg": sorted(trows, key=tcg_sort_key),
        "cm": sorted(crows, key=lambda r: r["id_product"] or 0),
        "pairs": [],
        "status": "uncertain",
        "reasons": reasons,
        "evidence": evidence,
    }
    if len(exp_ids) > 1:
        reasons.append("several Cardmarket expansions map to this set ({})".format(", ".join(map(str, exp_ids))))
    if len(groups) > 1:
        reasons.append("several TCGplayer groups map to this set ({})".format(", ".join(groups)))
    if any(t["sub_count"] > 1 for t in trows):
        reasons.append("a TCGplayer product has several price rows (Normal and Foil)")
    weak = sorted({r["id_expansion"] for r in crows if r["confidence"] not in ("high", "medium")})
    if weak:
        reasons.append(
            "the language of Cardmarket expansion {} is not established well enough (confidence below medium)".format(
                ", ".join(map(str, weak))
            )
        )
    n_t, n_c = len(trows), len(crows)
    if n_t != n_c:
        reasons.append("variant counts differ: TCGplayer {} vs Cardmarket {}".format(n_t, n_c))
    if not fx:
        reasons.append("no FX rate")
    if reasons:
        return unit
    evidence.append("variant counts {} = {}".format(n_t, n_c))

    # TCGplayer side: rank by market price, or by lowest ask when there is no market price.
    def t_ref(t):
        return t["market"] if t["market"] is not None else t["low"]

    if any(t_ref(t) is None for t in trows):
        reasons.append("a TCGplayer printing has no price at all, so it cannot be ranked")
        return unit
    t_sorted = sorted(trows, key=lambda t: (t_ref(t), t["product_id"] or 0))
    if n_t > 1:
        refs = [t_ref(t) for t in t_sorted]
        if len(set(refs)) != len(refs):
            reasons.append("two TCGplayer printings have the same price, the rank is not defined")
        tiers = [t["tier"] for t in t_sorted]
        ties = []
        if all(x is not None for x in tiers):
            ties = [i for i in range(len(tiers) - 1) if tiers[i] == tiers[i + 1]]
        close = [i for i in ties if refs[i + 1] < refs[i] * TIE_FACTOR]
        if any(x is None for x in tiers):
            reasons.append("a TCGplayer printing is an event or special edition with no usual price order")
        elif any(tiers[i] > tiers[i + 1] for i in range(len(tiers) - 1)):
            reasons.append(
                "TCGplayer price order ({}) does not match the usual variant order".format(
                    " < ".join(t["variant"] for t in t_sorted)
                )
            )
        elif close:
            i = close[0]
            reasons.append(
                "'{}' and '{}' have the same usual rank and close prices: either could match either Cardmarket printing".format(
                    t_sorted[i]["variant"], t_sorted[i + 1]["variant"]
                )
            )
        else:
            for i in ties:
                evidence.append(
                    "'{}' and '{}' share a usual rank but their prices are more than {}x apart, so the other pairing would break the sanity window".format(
                        t_sorted[i]["variant"], t_sorted[i + 1]["variant"], TIE_FACTOR
                    )
                )
            evidence.append(
                "TCGplayer price order matches the usual variant order ({})".format(
                    " < ".join(t["variant"] for t in t_sorted)
                )
            )
        if any(t["market"] is None for t in trows):
            evidence.append("one printing has no market price and was ranked by its lowest ask")

    # Cardmarket side: products are created base first; the price order must agree.
    c_created = unit["cm"]
    if any(c["trend"] is None for c in c_created):
        reasons.append("a Cardmarket printing has no trend price, so it cannot be ranked")
        return unit
    if n_c > 1:
        trends = [c["trend"] for c in c_created]
        if any(trends[i] >= trends[i + 1] for i in range(len(trends) - 1)):
            reasons.append("Cardmarket price order does not match its creation order (first created is not the cheapest)")
        else:
            evidence.append("Cardmarket price order matches its creation order (first created = cheapest)")
    if reasons:
        return unit

    c_sorted = sorted(c_created, key=lambda c: (c["trend"], c["id_product"] or 0))
    pairs = []
    for t, c in zip(t_sorted, c_sorted):
        cm_usd = eur_to_usd(c["trend"], fx)
        pair = {"tcg": t, "cm": c, "cm_usd": cm_usd, "ratio": None, "gap_usd": None, "gap_pct": None, "note": None}
        if t["market"] is None:
            pair["note"] = "no TCGplayer market price: no gap computed"
        else:
            ratio = cm_usd / t["market"]
            pair["ratio"] = ratio
            pair["gap_usd"] = cm_usd - t["market"]
            pair["gap_pct"] = (ratio - 1) * 100
            bulk = cm_usd < BULK_FLOOR_USD and t["market"] < BULK_FLOOR_USD
            if bulk:
                pair["note"] = "bulk level on both markets: ratio not tested"
            elif not (RATIO_MIN <= ratio <= RATIO_MAX):
                reasons.append(
                    "ratio {:.2f} for '{}' is outside the sanity window {} to {}".format(
                        ratio, t["variant"], RATIO_MIN, RATIO_MAX
                    )
                )
        pairs.append(pair)
    unit["pairs"] = pairs
    if reasons:
        return unit
    tested = sum(1 for p in pairs if p["ratio"] is not None and not p["note"])
    if tested == len(pairs):
        evidence.append("every tested ratio is inside {} to {}".format(RATIO_MIN, RATIO_MAX))
    elif tested:
        evidence.append("{} of {} ratios tested, all inside {} to {}".format(tested, len(pairs), RATIO_MIN, RATIO_MAX))
    else:
        evidence.append("no ratio could be tested: this pairing rests on the set and the count only")
    unit["status"] = "paired"
    for p in pairs:
        p["cm"]["pairs_with"] = p["tcg"]["variant"]
    return unit


# --------------------------------------------------------------------------
# command: card
# --------------------------------------------------------------------------
LANG_TITLES = OrderedDict(
    [
        ("EN", "English printings"),
        ("JP", "Japanese printings (Cardmarket Japanese / Non-English expansions). Never compare these with TCGplayer"),
        ("unknown", "Language not established (mixed or unmapped expansions). Compare by hand"),
    ]
)


def ladder_span(rows, key, label_fn, cur):
    priced = [r for r in rows if r[key] is not None]
    if not priced:
        return None
    lo = min(priced, key=lambda r: r[key])
    hi = max(priced, key=lambda r: r[key])
    mult = (hi[key] / lo[key]) if lo[key] else None
    return {
        "printings": len(rows),
        "priced": len(priced),
        "currency": cur,
        "low": lo[key],
        "low_label": label_fn(lo),
        "high": hi[key],
        "high_label": label_fn(hi),
        "multiple": mult,
    }


def tcg_ladder_label(r):
    return "{}, {}".format(r["variant"], r["group"])


def cm_ladder_label(r):
    return "expansion {} printing {} of {}".format(r["id_expansion"], r["position"], r["count"])


def ladder_groups(tcg_rows, cm_rows, langs=None):
    """The lines of THE LADDER in their order: OrderedDict name -> (rows, key, label function, currency).

    The TCGplayer line always comes first. A Cardmarket line per language of LANG_TITLES that has rows;
    langs keeps only those languages (for example ("EN", "unknown") for an English card). bounty.py
    builds its ladder lines from this, so the two tools cannot drift apart."""
    out = OrderedDict()
    out["TCGplayer"] = (list(tcg_rows), "market", tcg_ladder_label, "USD")
    for lang in LANG_TITLES:
        if langs is not None and lang not in langs:
            continue
        rows = [r for r in cm_rows if r["lang"] == lang]
        if rows:
            out["Cardmarket " + ("language unknown" if lang == "unknown" else lang)] = (rows, "trend", cm_ladder_label, "EUR")
    return out


def ladder(tcg_rows, cm_rows, langs=None):
    """THE LADDER: OrderedDict name -> ladder_span(...) (None when no row of that line has a price)."""
    return OrderedDict(
        (name, ladder_span(rows, key, fn, cur)) for name, (rows, key, fn, cur) in ladder_groups(tcg_rows, cm_rows, langs).items()
    )


def price_check(price, cur, g, fx):
    """Where a user-supplied price sits against every priced printing."""
    out = []
    for t in g["tcg_rows"]:
        if t["market"] is None:
            continue
        ref = t["market"] if cur == "USD" else usd_to_eur(t["market"], fx)
        if ref is None:
            continue
        out.append(
            {
                "market": "TCGplayer",
                "printing": "{} ({})".format(t["variant"], t["group"]),
                "kind": "market price",
                "native": money_cur(t["market"], "USD"),
                "native_currency": "USD",
                "ref": ref,
                "diff_pct": (price / ref - 1) * 100,
            }
        )
    for c in g["cm_rows"]:
        if c["trend"] is None:
            continue
        ref = c["trend"] if cur == "EUR" else eur_to_usd(c["trend"], fx)
        if ref is None:
            continue
        out.append(
            {
                "market": "Cardmarket {}".format(c["lang"] if c["lang"] != "unknown" else "lang?"),
                "printing": "expansion {} printing {} of {}".format(c["id_expansion"], c["position"], c["count"]),
                "kind": "trend",
                "native": money_cur(c["trend"], "EUR"),
                "native_currency": "EUR",
                "ref": ref,
                "diff_pct": (price / ref - 1) * 100,
            }
        )
    # Nearest = smallest multiple between the two prices. Sorting on the percent difference would be
    # lopsided: a printing 100 times dearer is at -99%, a printing 3 times cheaper at +200%.
    out.sort(key=lambda r: (max(price / r["ref"], r["ref"] / price), r["market"], r["printing"]))
    return out[:6]


def cmd_card(args, net):
    code, suffix = normalize_code(args.code)
    g = gather(net, code, extra_groups=(args.groups or "").split(","))
    fx = None
    try:
        fx = load_fx(net, args.fx)
    except SourceBlocked:
        raise
    except ToolError as e:
        g["notes"].append("FX not available ({}). Conversions and variant pairing are skipped.".format(e))
    units, _, _ = build_units(g["tcg_rows"], g["cm_rows"], fx)
    cur = (args.currency or "").upper() or None
    if cur and not fx:
        g["notes"].append("No FX rate: prices are shown in their own currency only.")
    tcg, cmr = g["tcg_rows"], g["cm_rows"]
    spans = ladder(tcg, cmr)
    check = None
    if args.price is not None:
        price, symbol_cur = parse_amount(args.price, "--price")
        if cur and symbol_cur and cur != symbol_cur:
            raise ToolError(
                "--price {} names {} but --currency says {}. Give the price in one currency.".format(args.price, symbol_cur, cur)
            )
        pcur = cur or symbol_cur or "USD"
        check = {
            "price": price,
            "currency": pcur,
            "assumed": not (cur or symbol_cur),
            "rows": price_check(price, pcur, g, fx),
        }

    if args.json:
        return {
            "command": "card",
            "code": code,
            "name": g["name"],
            "warning": "A bare card number is not enough: pick one printing before quoting a price.",
            "bountypedia_versions": g["versions"],
            "tcgplayer": {
                "market": "TCGplayer (US, English cards)",
                "currency": "USD",
                "kinds": {"market": KIND_TCG_MARKET, "low": KIND_TCG_LOW},
                "data_date": tcg_date_text(g["tcg_dates"]),
                "groups_read": g["groups_read"],
                "groups_skipped": g["groups_skipped"],
                "rows": [tcg_json(r, fx, cur) for r in tcg],
            },
            "cardmarket": {
                "market": "Cardmarket (EU)",
                "currency": "EUR",
                "kinds": {"trend": KIND_CM_TREND, "avg7": KIND_CM_AVG7, "avg30": KIND_CM_AVG30, "low": KIND_CM_LOW},
                "data_date": cm_date_text(g["cm_meta"]),
                "rows": [cm_json(r, fx, cur) for r in sorted(cmr, key=lambda r: (list(LANG_TITLES).index(r["lang"]), cm_sort_key(r)))],
            },
            "ladder": {
                k: (None if v is None else dict(v, low=jnum(v["low"]), high=jnum(v["high"]), multiple=(None if v["multiple"] is None else str(v["multiple"].quantize(Decimal("0.1"))))))
                for k, v in spans.items()
            },
            "price_check": None
            if not check
            else {
                "price": jnum(check["price"]),
                "currency": check["currency"],
                "currency_assumed": check["assumed"],
                "kind": "user-supplied",
                "order": "nearest first, by the multiple between the two prices",
                "nearest": [
                    dict(r, ref=jnum(r["ref"]), ref_currency=check["currency"], diff_pct=str(r["diff_pct"].quantize(Decimal("0.1"))))
                    for r in check["rows"]
                ],
            },
            "fx": fx_json(fx),
            "notes": g["notes"] + net.notes + ([g["index_message"]] if g["index_message"] else []),
            "disclaimer": DISCLAIMER,
        }

    L = []
    L.append("{}  {}".format(code, g["name"] or "(name not found)"))
    L.append(
        "One card number, {} printing rows found ({} on TCGplayer, {} on Cardmarket). "
        "A price belongs to one printing, never to the bare number.".format(len(tcg) + len(cmr), len(tcg), len(cmr))
    )
    if suffix:
        L.append("Note: the suffix _{} is an official image id. Markets do not use it, so every printing is listed.".format(suffix))
    L.append("")
    if g["versions"]:
        L.append("VERSIONS IN THE BOUNTYPEDIA INDEX ({}, Japanese-version catalogue)".format(len(g["versions"])))
        rows = [(v["slug"], v["rarity"] or "", v["set_name"] or v["set"], v["url"]) for v in g["versions"]]
        L.extend(table(("slug", "rarity", "set", "page"), rows))
        L.append("")
    elif g["index_message"]:
        L.append(g["index_message"])
        L.append("")

    # --- TCGplayer
    L.append("TCGPLAYER  US market, English cards, USD")
    L.append("  " + tcg_date_text(g["tcg_dates"]))
    L.append("  market = {}.".format(KIND_TCG_MARKET.split(" = ")[1]) + " low = lowest asking price, not a sale.")
    if tcg:
        conv = cur == "EUR" and fx
        rows = []
        for i, r in enumerate(tcg, 1):
            mk = money(r["market"]) if r["market"] is not None else "no recent sales"
            variant = r["variant"] + (" [{}]".format(r["sub_type"]) if r["sub_count"] > 1 else "")
            row = [i, variant, r["group"], mk, money(r["low"])]
            if conv:
                row.append(money(usd_to_eur(r["market"], fx)))
            row.append(r["name"])
            rows.append(row)
        headers = ["#", "variant", "group", "market USD", "low USD"] + (["~market EUR"] if conv else []) + ["TCGplayer product name"]
        L.extend(table(headers, rows, "lllrr" + ("r" if conv else "") + "l"))
        for i, r in enumerate(tcg, 1):
            for f in r["flags"]:
                L.append("  ! #{} {}: {}".format(i, r["variant"], f))
    else:
        L.append("  No printing of {} found in the groups read.".format(code))
    gr = ", ".join("{} ({})".format(x["group"], x["printings"]) for x in g["groups_read"]) or "none"
    L.append("  Groups read (printings found): {}.".format(gr))
    if g["groups_skipped"]:
        L.append("  Groups not read: {}.".format(", ".join("{} [{}]".format(x["group"], x["why"]) for x in g["groups_skipped"])))
    L.append(
        "  Only {} of {} TCGplayer groups were read (home set plus sets named by the Cardmarket catalogue and the "
        "Bountypedia index). Another printing can sit in a group not read: add it with --groups.".format(
            len(g["groups_read"]), g.get("groups_total", "?")
        )
    )
    L.append("")

    # --- Cardmarket
    L.append("CARDMARKET  EU market, EUR")
    L.append("  " + cm_date_text(g["cm_meta"]))
    L.append("  trend = Cardmarket trend price. avg7 / avg30 = average sale price over 7 / 30 days.")
    L.append("  The files carry no variant names: 'printing 2 of 3' is the creation order inside one expansion, usually base first.")
    conv = cur == "USD" and fx
    for lang, title in LANG_TITLES.items():
        rows_l = [r for r in cmr if r["lang"] == lang]
        if not rows_l:
            continue
        L.append("  {}".format(title))
        if lang == "JP":
            L.append("    These rows carry no art name: show every row of an expansion or none, never one row picked by its rank or its price.")
        by_exp = OrderedDict()
        for r in sorted(rows_l, key=cm_sort_key):
            by_exp.setdefault(r["id_expansion"], []).append(r)
        for eid, rows_e in by_exp.items():
            r0 = rows_e[0]
            if r0["in_map"]:
                head = "expansion {}: {} {} ({}, {} confidence)".format(
                    eid, r0["set"] or "?", r0["kind"] or "?", lang if lang != "unknown" else "language unknown", r0["confidence"] or "?"
                )
            else:
                head = "expansion {}: not in references/expansions.json, language unknown".format(eid)
            L.append("    " + head)
            trows = []
            for r in rows_e:
                row = ["{} of {}".format(r["position"], r["count"]), money(r["trend"]), money(r["avg7"]), money(r["avg30"])]
                if conv:
                    row.append(money(eur_to_usd(r["trend"], fx)))
                note = []
                if r["pairs_with"]:
                    note.append("= TCGplayer '{}' (paired by rank, see spread)".format(r["pairs_with"]))
                note.extend(r["flags"])
                row.append("; ".join(note))
                trows.append(row)
            headers = ["printing", "trend EUR", "avg7 EUR", "avg30 EUR"] + (["~trend USD"] if conv else []) + ["note"]
            L.extend(table(headers, trows, "lrrr" + ("r" if conv else "") + "l", indent="      "))
    if not cmr:
        L.append("  No product named ({}) in the Cardmarket catalogue.".format(code))
    L.append("")

    # --- ladder
    L.append("THE LADDER  cheapest to dearest printing, per market")
    for k, v in spans.items():
        if v is None:
            L.append("  {}: no priced printing".format(k))
            continue
        mult = " = x{:,.0f}".format(v["multiple"]) if v["multiple"] is not None and v["multiple"] >= 2 else ""
        L.append(
            "  {}: {} {} ({}) to {} {} ({}){}; {} printings, {} priced".format(
                k, money(v["low"]), v["currency"], v["low_label"], money(v["high"]), v["currency"], v["high_label"], mult, v["printings"], v["priced"]
            )
        )
    L.append("  Which printing is yours? Name the variant and the language before using any number above (cardid.py code lists the versions).")
    L.append("")
    if check:
        L.append("YOUR PRICE  {} (user-supplied)".format(money_cur(check["price"], check["currency"])))
        if check["assumed"]:
            L.append("  No --currency given: the price was read as USD. Pass --currency EUR for a price in euros.")
        if check["rows"]:
            rows = [
                (
                    r["market"],
                    r["printing"],
                    "{} {}".format(r["kind"], r["native"])
                    + ("" if r["native_currency"] == check["currency"] else " (~{} after FX)".format(money_cur(r["ref"], check["currency"]))),
                    "your price is {} vs this".format(pct(r["diff_pct"])),
                )
                for r in check["rows"]
            ]
            L.extend(table(("market", "printing", "reference", "difference"), rows))
            L.append("  The nearest printings by price are listed, cheaper and dearer alike. A price is fair or not only against the printing it belongs to.")
        else:
            L.append("  No comparable priced printing.")
        L.append("")
    if fx and (cur or check):
        L.append(fx_line(fx))
    for n in g["notes"] + net.notes:
        L.append("Note: " + n)
    L.append("Japanese cards: Cardmarket rows only, see bounty-japan for Japanese shop prices. Net numbers: bounty-net.")
    L.append(DISCLAIMER)
    return "\n".join(L)


def tcg_json(r, fx, cur):
    d = {
        "variant": r["variant"],
        "group": r["group"],
        "group_kind": r["group_kind"],
        "product_id": r["product_id"],
        "product_name": r["name"],
        "rarity": r["rarity"],
        "sub_type": r["sub_type"],
        "market_usd": jnum(r["market"]),
        "low_usd": jnum(r["low"]),
        "mid_usd": jnum(r["mid"]),
        "high_usd": jnum(r["high"]),
        "flags": r["flags"],
        "url": r["url"],
        "file_date": r["file_date"].strftime("%Y-%m-%d") if r.get("file_date") else None,
    }
    if cur == "EUR" and fx:
        d["market_eur_converted"] = jnum(usd_to_eur(r["market"], fx))
    return d


def cm_json(r, fx, cur):
    d = {
        "id_product": r["id_product"],
        "id_expansion": r["id_expansion"],
        "set": r["set"],
        "lang": r["lang"],
        "kind": r["kind"],
        "confidence": r["confidence"],
        "printing": "{} of {}".format(r["position"], r["count"]),
        "trend_eur": jnum(r["trend"]),
        "avg7_eur": jnum(r["avg7"]),
        "avg30_eur": jnum(r["avg30"]),
        "low_eur_note_only": jnum(r["low"]),
        "pairs_with_tcgplayer_variant": r["pairs_with"],
        "flags": r["flags"],
    }
    if cur == "USD" and fx:
        d["trend_usd_converted"] = jnum(eur_to_usd(r["trend"], fx))
    return d


def fx_json(fx):
    if not fx:
        return None
    return {
        "eur_usd": str(fx["USD"]),
        "eur_jpy": str(fx["JPY"]) if fx.get("JPY") else None,
        "date": fx["date"],
        "source": fx["source"],
    }


# --------------------------------------------------------------------------
# command: spread
# --------------------------------------------------------------------------
def cmd_spread(args, net):
    code, _ = normalize_code(args.code)
    g = gather(net, code, extra_groups=(args.groups or "").split(","))
    fx = load_fx(net, args.fx)
    if not fx:
        raise CacheMiss("No FX rate available (the ECB file is not in the cache). Pass --fx USD_PER_EUR, for example --fx 1.07.")
    units, left_tcg, left_cm = build_units(g["tcg_rows"], g["cm_rows"], fx)
    jp = [r for r in g["cm_rows"] if r["lang"] == "JP"]
    unk = [r for r in g["cm_rows"] if r["lang"] == "unknown"]

    if args.json:
        def unit_json(u):
            return {
                "set": u["set"],
                "kind": u["kind"],
                "status": u["status"],
                "tcgplayer_groups": u["tcg_groups"],
                "cardmarket_expansions": u["cm_expansions"],
                "evidence": u["evidence"],
                "reasons": u["reasons"],
                "pairs": [
                    {
                        "variant": p["tcg"]["variant"],
                        "tcgplayer_product_id": p["tcg"]["product_id"],
                        "cardmarket_id_product": p["cm"]["id_product"],
                        "tcgplayer_market_usd": jnum(p["tcg"]["market"]),
                        "cardmarket_trend_eur": jnum(p["cm"]["trend"]),
                        "cardmarket_trend_usd_converted": jnum(p["cm_usd"]),
                        "gap_usd": jnum_signed(p["gap_usd"]),
                        "gap_pct": None if p["gap_pct"] is None else str(p["gap_pct"].quantize(Decimal("0.1"))),
                        "ratio": None if p["ratio"] is None else str(p["ratio"].quantize(Decimal("0.01"))),
                        "note": p["note"],
                    }
                    for p in u["pairs"]
                ]
                if u["status"] == "paired"
                else [],
                "tcgplayer_rows": [tcg_json(t, fx, None) for t in u["tcg"]],
                "cardmarket_rows": [cm_json(c, fx, None) for c in u["cm"]],
            }

        return {
            "command": "spread",
            "code": code,
            "name": g["name"],
            "units": [unit_json(u) for u in units],
            "not_paired": {
                "tcgplayer_rows": [tcg_json(t, fx, None) for t in left_tcg],
                "cardmarket_english_rows": [cm_json(c, fx, None) for c in left_cm],
                "cardmarket_japanese_rows_left_out": len(jp),
                "cardmarket_unknown_language_rows_left_out": len(unk),
            },
            "kinds": {"tcgplayer": KIND_TCG_MARKET, "cardmarket": KIND_CM_TREND},
            "data_dates": {"tcgplayer": tcg_date_text(g["tcg_dates"]), "cardmarket": cm_date_text(g["cm_meta"])},
            "fx": fx_json(fx),
            "sanity_window": [str(RATIO_MIN), str(RATIO_MAX)],
            "note": ARBITRAGE_NOTE,
            "notes": g["notes"] + net.notes,
            "disclaimer": DISCLAIMER,
        }

    L = []
    L.append("{}  {}  TCGplayer vs Cardmarket, English printings only".format(code, g["name"] or ""))
    L.append("  TCGplayer number: market price (recent sales average), USD. " + tcg_date_text(g["tcg_dates"]) + ".")
    L.append("  Cardmarket number: trend price, EUR. " + cm_date_text(g["cm_meta"]) + ".")
    L.append("  " + fx_line(fx))
    L.append("")
    if not units:
        L.append("No set holds this number on both markets in a way that can be paired.")
        L.append("pairing uncertain, compare by hand")
        L.append("")
    for u in units:
        title = "{} {}  TCGplayer group {}  <->  Cardmarket expansion {} (EN, {} confidence)".format(
            u["set"], u["kind"], ", ".join(u["tcg_groups"]), ", ".join(map(str, u["cm_expansions"])), "/".join(u["cm_confidence"])
        )
        L.append(title)
        if u["status"] == "paired":
            rows = []
            for p in u["pairs"]:
                gap = "-" if p["gap_usd"] is None else "{}{}".format("+" if p["gap_usd"] >= 0 else "-", money(abs(p["gap_usd"])))
                rows.append(
                    (
                        p["tcg"]["variant"],
                        money(p["tcg"]["market"]) if p["tcg"]["market"] is not None else "no recent sales",
                        money(p["cm"]["trend"]),
                        money(p["cm_usd"]),
                        gap,
                        pct(p["gap_pct"]),
                        "-" if p["ratio"] is None else "{:.2f}".format(p["ratio"]),
                        p["note"] or "",
                    )
                )
            L.extend(
                table(
                    ("variant", "TCGplayer USD", "Cardmarket EUR", "Cardmarket in USD", "gap USD", "gap %", "ratio", "note"),
                    rows,
                    "lrrrrrrl",
                )
            )
            L.append("  gap = Cardmarket level minus TCGplayer level, after FX. Paired by price rank.")
            L.append("  Evidence: " + "; ".join(u["evidence"]) + ".")
        else:
            L.append("  pairing uncertain, compare by hand")
            for r in u["reasons"]:
                L.append("  why: " + r)
            L.append("  TCGplayer ({}):".format(", ".join(u["tcg_groups"])))
            L.extend(
                table(
                    ("variant", "market USD", "low USD", "product name"),
                    [(t["variant"], money(t["market"]) if t["market"] is not None else "no recent sales", money(t["low"]), t["name"]) for t in u["tcg"]],
                    "lrrl",
                    indent="    ",
                )
            )
            L.append("  Cardmarket (expansion {}):".format(", ".join(map(str, u["cm_expansions"]))))
            L.extend(
                table(
                    ("printing", "trend EUR", "avg7 EUR", "avg30 EUR", "trend in USD"),
                    [
                        ("{} of {}".format(c["position"], c["count"]), money(c["trend"]), money(c["avg7"]), money(c["avg30"]), money(eur_to_usd(c["trend"], fx)))
                        for c in u["cm"]
                    ],
                    "lrrrr",
                    indent="    ",
                )
            )
        L.append("")
    if left_tcg or left_cm:
        L.append("NOT PAIRED  promo, event or reprint printings with no safe counterpart: compare by hand")
        if left_tcg:
            L.extend(
                table(
                    ("TCGplayer variant", "group", "market USD", "product name"),
                    [(t["variant"], t["group"], money(t["market"]) if t["market"] is not None else "no recent sales", t["name"]) for t in left_tcg],
                    "llrl",
                )
            )
        if left_cm:
            L.extend(
                table(
                    ("Cardmarket EN expansion", "kind", "printing", "trend EUR", "trend in USD"),
                    [
                        (c["id_expansion"], "{} {}".format(c["set"] or "?", c["kind"] or "?"), "{} of {}".format(c["position"], c["count"]), money(c["trend"]), money(eur_to_usd(c["trend"], fx)))
                        for c in sorted(left_cm, key=cm_sort_key)
                    ],
                    "lllrr",
                )
            )
        L.append("")
    if jp:
        L.append(
            "{} Japanese-version Cardmarket rows are left out on purpose: a Japanese card is never compared with TCGplayer "
            "(English cards only). See bounty-japan.".format(len(jp))
        )
    if unk:
        L.append("{} Cardmarket rows sit in expansions whose language is not established: left out.".format(len(unk)))
    for n in g["notes"] + net.notes:
        L.append("Note: " + n)
    L.append(ARBITRAGE_NOTE)
    L.append(DISCLAIMER)
    return "\n".join(L)


def jnum_signed(d):
    return None if d is None else str(d.quantize(CENT, rounding=ROUND_HALF_UP))


# --------------------------------------------------------------------------
# command: sealed
# --------------------------------------------------------------------------
SEALED_TYPES = [
    (r"double pack.*display case", "double pack display case", 7),
    (r"double pack.*display", "double pack display", 6),
    (r"double pack", "double pack set", 5),
    (r"don!!", "DON!! card pack", 10),
    (r"sleeved booster pack case", "sleeved pack case", 4),
    (r"case", "case", 4),
    (r"sleeved booster", "sleeved pack", 2),
    (r"booster box", "booster box", 3),
    (r"pre-release pack|release event pack|tournament pack|promotion pack|bonus pack", "event or promo pack", 9),
    (r"booster pack|booster$|booster \(", "booster pack", 1),
    (r"deck", "deck", 8),
]


def sealed_type(name):
    low = (name or "").lower()
    for pat, label, order in SEALED_TYPES:
        if re.search(pat, low):
            return label, order
    return "other", 11


def sealed_currency(args):
    """--currency of the sealed command: None (EUR only, the default) or a three-letter code other than EUR."""
    raw = (getattr(args, "currency", None) or "").strip().upper()
    if not raw or raw == "EUR":
        return None
    if not re.match(r"^[A-Z]{3}$", raw):
        raise ToolError("--currency expects a three-letter currency code such as USD or JPY. Got '{}'.".format(getattr(args, "currency", "")))
    if getattr(args, "fx", None) is not None and raw != "USD":
        raise ToolError("--fx gives a USD per EUR rate only: use it with --currency USD, or drop --fx to use the ECB rate for {}.".format(raw))
    return raw


def fx_rate(fx, cur):
    """Units of cur for 1 EUR in this FX dict, or None."""
    if not fx or not cur:
        return None
    if cur == "USD":
        return fx.get("USD")
    return (fx.get("rates") or {}).get(cur) or (fx.get("JPY") if cur == "JPY" else None)


def cmd_sealed(args, net):
    set_code = normalize_set(args.set)
    conv_cur = sealed_currency(args)
    exps, exp_meta = load_expansions()
    groups, _ = load_groups(net)
    notes = []
    today = utcnow().strftime("%Y-%m-%d")
    tcg = []
    dates = []
    group_dates = OrderedDict()  # group -> the date of its price file
    read = []
    for g in [x for x in groups if set_code in x["codes"]][:4]:
        try:
            products, prices, rmeta = load_group(net, g["id"])
        except CacheMiss:
            notes.append("TCGplayer group {} is not in the cache (offline).".format(g["abbr"]))
            continue
        read.append(g["abbr"])
        dates.append(group_file_date(rmeta, g["abbr"], notes))
        group_dates[g["abbr"]] = dates[-1].strftime("%Y-%m-%d")
        if g["published"] and g["published"] > today:
            notes.append("TCGplayer group {} is not released yet (release date {}): pre-order levels.".format(g["abbr"], g["published"]))
        for p in products:
            if ext(p, "Number") or (p.get("name") or "").upper().startswith("DON!!"):
                continue
            typ, order = sealed_type(p.get("name"))
            for r in prices.get(p.get("productId")) or [{}]:
                tcg.append(
                    {
                        "name": p.get("name"),
                        "group": g["abbr"],
                        "type": typ,
                        "order": order,
                        "product_id": p.get("productId"),
                        "market": dec(r.get("marketPrice")),
                        "low": dec(r.get("lowPrice")),
                        "url": p.get("url"),
                    }
                )
    tcg.sort(key=lambda r: (r["order"], r["market"] is None, r["market"] or r["low"] or Decimal(0)))
    cm = load_cm(net, want_nonsingles=True, want_singles=False)
    cmr = []
    for p in cm["nonsingles"]:
        e = exps.get(p.get("idExpansion"))
        if not e or (e.get("set") != set_code and set_code not in (e.get("also") or [])):
            continue
        if p.get("categoryName") == "One Piece Lots":
            continue
        pr = cm["prices"].get(p.get("idProduct")) or {}
        typ, order = sealed_type(p.get("name"))
        pname = p.get("name") or ""
        label = "JP" if JP_LABEL_RE.search(pname) else ("EN" if EN_LABEL_RE.search(pname) else e.get("lang", "unknown"))
        cmr.append(
            {
                "name": p.get("name"),
                "id_product": p.get("idProduct"),
                "id_expansion": p.get("idExpansion"),
                "lang": label,
                "type": typ,
                "order": order,
                "trend": dec(pr.get("trend")),
                "avg": dec(pr.get("avg")),
                "low": dec(pr.get("low")),
            }
        )
    weak = sorted(
        {
            r["id_expansion"]
            for r in cmr
            if r["lang"] == "EN" and (exps.get(r["id_expansion"]) or {}).get("confidence") not in ("high", "medium")
        }
    )
    if weak:
        notes.append(
            "Cardmarket expansion {} is read as English with low confidence (no language label to check): "
            "do not compare its rows with TCGplayer.".format(", ".join(map(str, weak)))
        )
    lang_rank = {"EN": 0, "JP": 1, "unknown": 2}
    cmr.sort(key=lambda r: (lang_rank.get(r["lang"], 3), r["order"], r["trend"] is None, r["trend"] or Decimal(0)))
    fx = None
    try:
        fx = load_fx(net, args.fx)
    except SourceBlocked:
        raise
    except ToolError as e:
        notes.append("FX not available ({}).".format(e))
    conv_rate = fx_rate(fx, conv_cur)
    if conv_cur and fx and conv_rate is None:
        raise ToolError(
            "The ECB file of {} holds no rate for {}. It holds: {}.".format(
                fx.get("date") or "?", conv_cur, ", ".join(sorted((fx.get("rates") or {}).keys())) or "none"
            )
        )
    if conv_cur and not fx:
        notes.append("No FX rate: the Cardmarket table is in EUR only.")

    if args.json:
        doc = {
            "command": "sealed",
            "set": set_code,
            "tcgplayer": {
                "currency": "USD",
                "kinds": {"market": KIND_TCG_MARKET, "low": KIND_TCG_LOW},
                "data_date": tcg_date_text(dates),
                "file_dates": group_dates,
                "groups_read": read,
                "rows": [
                    {"name": r["name"], "group": r["group"], "type": r["type"], "product_id": r["product_id"], "market_usd": jnum(r["market"]), "low_usd": jnum(r["low"]), "url": r["url"], "file_date": group_dates.get(r["group"])}
                    for r in tcg
                ],
            },
            "cardmarket": {
                "currency": "EUR",
                "kinds": {"trend": KIND_CM_TREND, "avg": KIND_CM_AVG, "low": KIND_CM_LOW},
                "data_date": cm_date_text(cm["meta"]),
                "price_guide_date": price_guide_day(cm["meta"]),
                "rows": [
                    {"name": r["name"], "id_product": r["id_product"], "id_expansion": r["id_expansion"], "lang": r["lang"], "type": r["type"], "trend_eur": jnum(r["trend"]), "avg_eur": jnum(r["avg"]), "low_eur_note_only": jnum(r["low"]), "trend_usd_converted": jnum(eur_to_usd(r["trend"], fx))}
                    for r in cmr
                ],
            },
            "fx": fx_json(fx),
            "notes": notes + net.notes,
            "disclaimer": DISCLAIMER,
        }
        if conv_cur and conv_rate is not None and conv_cur != "USD":
            # new keys, only with --currency other than USD or EUR
            key = "trend_{}_converted".format(conv_cur.lower())
            doc["cardmarket"]["converted"] = {
                "currency": conv_cur,
                "per_eur": str(conv_rate),
                "source": fx["source"],
                "date": fx["date"],
            }
            for row, r in zip(doc["cardmarket"]["rows"], cmr):
                row[key] = jnum(None if r["trend"] is None else r["trend"] * conv_rate)
        return doc

    L = []
    L.append("{}  sealed products".format(set_code))
    L.append("")
    L.append("TCGPLAYER  US market, English product, USD")
    L.append("  " + tcg_date_text(dates))
    L.append("  market = recent sales average. low = lowest asking price, not a sale.")
    if tcg:
        L.extend(
            table(
                ("type", "market USD", "low USD", "group", "product"),
                [(r["type"], money(r["market"]) if r["market"] is not None else "no recent sales", money(r["low"]), r["group"], r["name"]) for r in tcg],
                "lrrll",
            )
        )
    else:
        L.append("  No sealed product found for {} (groups read: {}).".format(set_code, ", ".join(read) or "none"))
    L.append("")
    L.append("CARDMARKET  EU market, EUR")
    L.append("  " + cm_date_text(cm["meta"]))
    L.append("  trend = Cardmarket trend price. avg = average sale price. The file gives no 7 or 30 day average for sealed products.")
    # the converted column only on request: by default the table is in EUR, the currency of the market
    show_conv = conv_rate is not None
    if cmr:
        rows = []
        for r in cmr:
            row = [r["lang"] if r["lang"] != "unknown" else "lang?", r["type"], money(r["trend"]), money(r["avg"])]
            if show_conv:
                row.append(money(None if r["trend"] is None else r["trend"] * conv_rate))
            row.append(r["name"])
            rows.append(row)
        conv_header = "trend in {} at the {} rate below".format(
            conv_cur, "ECB" if fx and fx.get("source") != "user-supplied" else "user-supplied"
        )
        headers = ["lang", "type", "trend EUR", "avg EUR"] + ([conv_header] if show_conv else []) + ["product"]
        L.extend(table(headers, rows, "llrr" + ("r" if show_conv else "") + "l"))
        L.append("  lang: EN = English product. JP = Japanese / Non-English product: a different product, never compare it with TCGplayer.")
    else:
        L.append("  No sealed product mapped to {} in references/expansions.json.".format(set_code))
    L.append("")
    if show_conv:
        L.append("FX: 1 EUR = {} {} ({}, {})".format(conv_rate, conv_cur, fx["source"], fx["date"]))
        L.append(
            "The converted column is the Cardmarket trend in EUR times this rate: a conversion, not a {} market price.".format(
                conv_cur
            )
        )
    for n in notes + net.notes:
        L.append("Note: " + n)
    L.append("Sealed prices are for factory-sealed product. This tool says nothing about what a box contains.")
    L.append("Fees, shipping and tax are not included: see bounty-net.")
    L.append(DISCLAIMER)
    return "\n".join(L)


# --------------------------------------------------------------------------
# command: sources
# --------------------------------------------------------------------------
SOURCES = [
    {
        "name": "TCGplayer prices through tcgcsv.com",
        "what": "US market, English cards and sealed. marketPrice (recent sales average, can be empty), lowPrice (lowest ask), midPrice, highPrice. USD.",
        "urls": [URL_TCG_GROUPS, URL_TCG_GROUP.format(gid="{groupId}", kind="products"), URL_TCG_GROUP.format(gid="{groupId}", kind="prices"), URL_TCG_UPDATED],
        "cadence": "once a day, around 20:00 UTC",
        "etiquette": "identifiable User-Agent, at least 1 s between requests here (the site asks for 100 ms), only the groups needed for the card asked, 20 h cache, never a loop over all groups",
    },
    {
        "name": "Cardmarket public daily files",
        "what": "EU market, English and Japanese expansions in one file. trend, avg1, avg7, avg30, avg, low. EUR. No variant names, no language field.",
        "urls": [URL_CM_PRICES, URL_CM_SINGLES, URL_CM_NONSINGLES],
        "cadence": "once a day (price guide around 02:45 CET)",
        "etiquette": "three files a day at most, 20 h cache, website pages are never read",
    },
    {
        "name": "ECB euro reference rates",
        "what": "EUR to USD and JPY, one rate per working day.",
        "urls": [URL_ECB],
        "cadence": "working days, around 16:00 CET",
        "etiquette": "one small file, 20 h cache, --fx overrides it",
    },
]


def created_at(path):
    try:
        with open(path, "rb") as f:
            head = f.read(400).decode("utf-8", "replace")
        m = re.search(r'"createdAt"\s*:\s*"([^"]+)"', head)
        return m.group(1) if m else None
    except OSError:
        return None


def cmd_sources(args, net):
    cache_dir = net.read_root()
    info = {"command": "sources", "user_agent": USER_AGENT,
            "cache_dir": str(cache_dir) if cache_dir is not None else "none: no folder is known, no cache", "offline": net.offline, "sources": [], "cache_files": []}
    tcg_updated = None
    try:
        body, meta = net.get(URL_TCG_UPDATED, ttl=TTL_SHORT, expect="text")
        tcg_updated = body.decode("utf-8", "replace").strip()
    except CacheMiss:
        tcg_updated = None
    except SourceBlocked:
        raise
    except ToolError as e:
        net.notes.append(str(e))
    dates = {
        SOURCES[0]["name"]: "last build {}".format(tcg_updated) if tcg_updated else "last-updated.txt not in cache",
        SOURCES[1]["name"]: None,
        SOURCES[2]["name"]: None,
    }
    pm = net.read_meta(URL_CM_PRICES)
    sm = net.read_meta(URL_CM_SINGLES)
    parts = []
    if pm:
        parts.append("price guide created {}".format(created_at(pm["path"]) or "?"))
    if sm:
        parts.append("catalogue created {}".format(created_at(sm["path"]) or "?"))
    dates[SOURCES[1]["name"]] = "; ".join(parts) or "not in cache yet"
    em = net.read_meta(URL_ECB)
    if em:
        try:
            fx = load_fx(Net(offline=True, root=cache_dir))
            dates[SOURCES[2]["name"]] = "rates of {}: 1 EUR = {} USD".format(fx["date"], fx["USD"]) if fx else "not in cache yet"
        except ToolError:
            dates[SOURCES[2]["name"]] = "cached file unreadable"
    else:
        dates[SOURCES[2]["name"]] = "not in cache yet"
    for s in SOURCES:
        info["sources"].append(dict(s, data_date=dates[s["name"]]))
    files = []
    if cache_dir is not None and cache_dir.is_dir():
        for p in sorted(cache_dir.glob("*")):
            if p.name.endswith(".meta.json") or p.name.startswith("_") or p.name.endswith(".tmp"):
                continue
            age = (time.time() - p.stat().st_mtime) / 3600.0
            mp = p.with_name(p.name + ".meta.json")
            lm = None
            if mp.exists():
                try:
                    m = json.loads(mp.read_text(encoding="utf-8"))
                    age = (time.time() - float(m.get("fetched_at", p.stat().st_mtime))) / 3600.0
                    lm = m.get("last_modified")
                except (ValueError, OSError):
                    pass
            ttl = TTL_SHORT if p.name.endswith("last-updated.txt") else TTL_DAILY
            files.append({"file": p.name, "bytes": p.stat().st_size, "age_hours": round(age, 1), "state": "fresh" if age * 3600 < ttl else "stale", "last_modified": lm})
    info["cache_files"] = files
    exps, exp_meta = load_expansions()
    info["expansion_map"] = {"path": exp_meta.get("path"), "entries": len(exps), "checked": exp_meta.get("checked")}
    info["notes"] = net.notes
    if args.json:
        return info
    L = ["bounty sources", "  User-Agent: {}".format(USER_AGENT), "  Cache: {}{}".format(info["cache_dir"], " (offline mode)" if net.offline else ""), ""]
    for s in info["sources"]:
        L.append(s["name"])
        L.append("  what: " + s["what"])
        L.append("  data date: " + (s["data_date"] or "?"))
        L.append("  cadence: " + s["cadence"])
        L.append("  etiquette: " + s["etiquette"])
        for u in s["urls"]:
            L.append("  " + u)
        L.append("")
    L.append("Cardmarket expansion map: {} entries, checked {} ({})".format(len(exps), exp_meta.get("checked") or "?", exp_meta.get("path")))
    L.append("")
    L.append("Cache state ({} files, daily files are fresh for 20 h)".format(len(files)))
    L.extend(table(("file", "bytes", "age h", "state"), [(f["file"], f["bytes"], f["age_hours"], f["state"]) for f in files], "lrrl"))
    L.append("")
    L.append("Rules this tool follows: one User-Agent, one retry at most, a stop on HTTP 403 / 429 or a challenge page,")
    L.append("no call to eBay, TCGplayer.com, Cardmarket.com pages, PriceCharting, Mercari, SNKRDUNK or PSA.")
    for n in net.notes:
        L.append("Note: " + n)
    return "\n".join(L)


# --------------------------------------------------------------------------
# command: expansions (map of Cardmarket expansions, and how it is derived)
# --------------------------------------------------------------------------
EVENT_PACK_RE = re.compile(r"Pre-Release Pack|Release Event Pack|Anniversary Tournament Pack", re.I)
DECK_RE = re.compile(r"\b(Starter|Ultra|Ultimate) Deck", re.I)
SET_IN_NAME_RE = re.compile(r"\b(OP|EB|ST|PRB)-?(\d{2})\b")
NAME_OVERRIDES = [
    (re.compile(r"^The Best Vol\.2 "), "PRB02", "booster", "sealed products named 'The Best Vol.2' = PRB-02 (TCGplayer group PRB02: Premium Booster -The Best- Vol. 2)"),
    (re.compile(r"^The Best "), "PRB01", "booster", "sealed products named 'The Best' = PRB-01 (TCGplayer group PRB01: Premium Booster -The Best-)"),
    (re.compile(r"^Learn Together Deck Set"), "LT01", "deck-set", "sealed product 'Learn Together Deck Set 01' (TCGplayer group LT01)"),
    (re.compile(r"^Set Sail Deck Set"), "SD01", "deck-set", "sealed product 'Set Sail Deck Set' (TCGplayer group SD01)"),
    (re.compile(r"^Revision Pack"), "MIXED", "revision-pack", "sealed product 'Revision Pack' (TCGplayer group OP-RP)"),
    (re.compile(r"^Demo Deck"), "MIXED", "demo-deck", "sealed products named 'Demo Deck' (TCGplayer group OP-DD)"),
]


def derive_expansions(singles, nonsingles, cm_prices, groups):
    """Propose the expansion map from the public files. Output is reviewed by hand before it ships."""
    by = {}
    for p in singles:
        by.setdefault(p.get("idExpansion"), {"s": [], "n": []})["s"].append(p)
    for p in nonsingles:
        by.setdefault(p.get("idExpansion"), {"s": [], "n": []})["n"].append(p)
    release = {}
    for g in groups:
        if g["codes"]:
            k = (g["codes"][0], "release-event" if g["kind"] == "release-event" else "main")
            if k not in release or g["published"] < release[k][0]:
                release[k] = (g["published"], g["abbr"])
    out = {}
    for eid, d in by.items():
        sealed = sorted([p for p in d["n"] if p.get("categoryName") != "One Piece Lots"], key=lambda p: p.get("idProduct") or 0)
        names = [p.get("name") or "" for p in sealed]
        jp = [n for n in names if JP_LABEL_RE.search(n)]
        plain = [n for n in names if not JP_LABEL_RE.search(n)]
        pref = Counter()
        for p in d["s"]:
            num = cm_number(p.get("name"))
            if num:
                pref[code_prefix(num)] += 1
        numbered = sum(pref.values())
        ranked = [k for k, _ in pref.most_common() if k != "P"]
        top = ranked[0] if ranked else None
        ev = []
        set_code, kind = None, None
        for rx, sc, kd, why in NAME_OVERRIDES:
            if names and sum(1 for n in names if rx.search(n)) * 2 >= len(names):
                set_code, kind = sc, kd
                ev.append(why)
                break
        if kind is None:
            if any("(Pre-Errata)" in n for n in names):
                kind = "pre-errata"
            elif names and len(names) <= 2 and any(EVENT_PACK_RE.search(n) for n in names):
                kind = "release-event"
            elif any("Booster Box" in n for n in names):
                kind = "booster"
            elif names and len(names) <= 6 and any(DECK_RE.search(n) for n in names):
                kind = "starter"
            elif not names and top and pref[top] >= 0.9 * numbered and 70 <= pref[top] <= 80:
                kind = "release-event"
                ev.append("no sealed product yet; {} singles of one set is the release-event pack pattern".format(pref[top]))
            else:
                kind = "promo"
        if set_code is None:
            if kind == "starter":
                st = sorted([(c, k) for k, c in pref.items() if k.startswith("ST")], key=lambda t: (t[0], t[1]))
                set_code = st[-1][1] if st else top
            elif kind in ("booster", "release-event", "pre-errata") and top:
                set_code = top
            elif kind == "promo":
                set_code = "P" if numbered and pref.get("P", 0) >= 0.6 * numbered else "MIXED"
            if set_code is None:
                m = next((SET_IN_NAME_RE.search(n) for n in names if SET_IN_NAME_RE.search(n)), None)
                set_code = (m.group(1) + m.group(2)) if m else "MIXED"
                if m:
                    ev.append("set code read from the sealed product name '{}'".format(names[0]))
        also = []
        if kind == "booster" and set_code == top:
            also = sorted(k for k, c in pref.items() if k != top and k != "P" and c >= 30)
        # language
        if jp and len(jp) >= 0.6 * len(names) and kind not in ("promo",):
            lang = "JP"
            ev.append("sealed product '{}' sits in this expansion ({} of {} sealed products carry a Japanese / Non-English / Asia Region Legal label)".format(jp[0], len(jp), len(names)))
        elif jp and len(jp) == len(names):
            lang = "JP"
            ev.append("every sealed product here carries a Japanese / Non-English / Asia Region Legal label, for example '{}'".format(jp[0]))
        elif jp:
            lang = "unknown"
            ev.append("mixed: {} of {} sealed products carry a Non-English label, the others do not".format(len(jp), len(names)))
        elif plain and kind == "promo":
            lang = "unknown"
            ev.append(
                "sealed product '{}' carries no Non-English label, but a promo expansion mixes many products: language not established".format(plain[0])
            )
        elif plain:
            lang = "EN"
            ev.append("sealed product '{}' carries no Non-English label ({} sealed products, none labelled)".format(plain[0], len(plain)))
        else:
            lang = "unknown"
            ev.append("no sealed product in this expansion, so no language label to read")
        dates = sorted((p.get("dateAdded") or "")[:10] for p in d["s"]) or sorted((p.get("dateAdded") or "")[:10] for p in d["n"])
        out[eid] = {
            "set": set_code,
            "lang": lang,
            "kind": kind,
            "confidence": None,
            "twin": None,
            "singles": len(d["s"]),
            "first_added": dates[0] if dates else None,
            "evidence": ev,
        }
        if also:
            out[eid]["also"] = also
    # twins: same set and kind, other language
    for eid, e in out.items():
        if e["lang"] not in ("EN", "JP") or e["set"] in ("P", "MIXED"):
            continue
        other = "JP" if e["lang"] == "EN" else "EN"
        cands = [k for k, x in out.items() if x["set"] == e["set"] and x["kind"] == e["kind"] and x["lang"] == other]
        if cands:
            e["twin"] = min(cands, key=lambda k: abs(out[k]["singles"] - e["singles"]))
    for eid, e in out.items():
        if e["twin"]:
            tw = out[e["twin"]]
            if e["lang"] == "EN":
                e["evidence"].append("twin expansion {} holds the same set with Non-English labelled products".format(e["twin"]))
                ratio = twin_price_ratio(by[eid]["s"], by[e["twin"]]["s"], cm_prices)
            else:
                e["evidence"].append("twin expansion {} holds the same set with unlabelled (English) products".format(e["twin"]))
                ratio = twin_price_ratio(by[e["twin"]]["s"], by[eid]["s"], cm_prices)
            if ratio:
                e["evidence"].append("price level (context, not a rule): median trend ratio English / Japanese twin = {} over {} printings worth 5 EUR or more".format(ratio[0], ratio[1]))
        date_ok = None
        if e["lang"] == "EN":
            rel = release.get((e["set"], "release-event" if e["kind"] == "release-event" else "main"))
            if rel and e["first_added"] and rel[0]:
                days = abs((dt.date.fromisoformat(e["first_added"]) - dt.date.fromisoformat(rel[0])).days)
                date_ok = days <= 60
                e["evidence"].append(
                    "first product added {}; TCGplayer (English) group {} is dated {} ({} days apart)".format(e["first_added"], rel[1], rel[0], days)
                )
        elif e["lang"] == "JP" and e["first_added"]:
            e["evidence"].append("first product added {}".format(e["first_added"]))
        if e["lang"] == "JP":
            e["confidence"] = "high" if (e["twin"] or e["kind"] != "promo") else "medium"
        elif e["lang"] == "EN":
            if e["twin"]:
                e["confidence"] = "high"
            elif e["kind"] in PAIRABLE_KINDS + ("deck-set",) and date_ok is not False:
                e["confidence"] = "medium"
            else:
                e["confidence"] = "low"
        else:
            e["confidence"] = "none"
    return out


def twin_price_ratio(en_singles, jp_singles, cm_prices):
    def by_num(singles):
        d = {}
        for p in singles:
            n = cm_number(p.get("name"))
            if n:
                d.setdefault(n, []).append(p)
        for v in d.values():
            v.sort(key=lambda p: p.get("idProduct") or 0)
        return d

    a, b = by_num(en_singles), by_num(jp_singles)
    ratios = []
    for n, pa in a.items():
        pb = b.get(n)
        if not pb or len(pa) != len(pb):
            continue
        for x, y in zip(pa, pb):
            tx = dec((cm_prices.get(x.get("idProduct")) or {}).get("trend"))
            ty = dec((cm_prices.get(y.get("idProduct")) or {}).get("trend"))
            if tx and ty and tx >= 5:
                ratios.append(tx / ty)
    if len(ratios) < 5:
        return None
    ratios.sort()
    mid = ratios[len(ratios) // 2]
    return str(mid.quantize(Decimal("0.01"))), len(ratios)


def cmd_expansions(args, net):
    exps, exp_meta = load_expansions()
    if args.derive or args.check:
        cm = load_cm(net, want_nonsingles=True)
        groups, _ = load_groups(net)
        derived = derive_expansions(cm["singles"], cm["nonsingles"], cm["prices"], groups)
        if args.derive:
            doc = OrderedDict()
            doc["derived_from"] = cm_date_text(cm["meta"])
            doc["expansions"] = OrderedDict((str(k), derived[k]) for k in sorted(derived))
            return doc if args.json else json.dumps(doc, indent=1, ensure_ascii=False)
        live = set(derived)
        missing = sorted(live - set(exps))
        gone = sorted(set(exps) - live)
        changed = sorted(k for k in live & set(exps) if (derived[k]["lang"], derived[k]["set"]) != (exps[k].get("lang"), exps[k].get("set")) and not exps[k].get("manual"))
        res = {
            "command": "expansions --check",
            "map_entries": len(exps),
            "live_expansions": len(live),
            "missing_from_map": [{"id": k, "proposal": derived[k]} for k in missing],
            "in_map_but_not_live": gone,
            "differs_from_fresh_derivation": [{"id": k, "map": {"set": exps[k].get("set"), "lang": exps[k].get("lang")}, "derived": {"set": derived[k]["set"], "lang": derived[k]["lang"]}} for k in changed],
        }
        if args.json:
            return res
        L = ["Expansion map check against {}".format(cm_date_text(cm["meta"]))]
        L.append("  map entries: {}; expansions in today's files: {}".format(len(exps), len(live)))
        L.append("  missing from the map: {}".format(", ".join(map(str, missing)) or "none"))
        for k in missing:
            L.append("    {} proposal: {} {} {} | {}".format(k, derived[k]["set"], derived[k]["lang"], derived[k]["kind"], "; ".join(derived[k]["evidence"])))
        L.append("  in the map but not in today's files: {}".format(", ".join(map(str, gone)) or "none"))
        L.append("  differ from a fresh derivation: {}".format(", ".join(map(str, changed)) or "none"))
        L.append("  A missing expansion is treated as language unknown until the map is updated by hand.")
        return "\n".join(L)
    if args.json:
        return {"command": "expansions", "path": exp_meta.get("path"), "checked": exp_meta.get("checked"), "expansions": {str(k): v for k, v in sorted(exps.items())}}
    L = ["Cardmarket expansion map: {} entries, checked {}".format(len(exps), exp_meta.get("checked") or "?"), "  " + str(exp_meta.get("path"))]
    c = Counter(v.get("lang") for v in exps.values())
    L.append("  EN {}  JP {}  unknown {}".format(c.get("EN", 0), c.get("JP", 0), c.get("unknown", 0)))
    rows = [(k, v.get("set"), v.get("lang"), v.get("kind"), v.get("confidence"), v.get("twin") or "", v.get("singles"), v.get("first_added") or "") for k, v in sorted(exps.items())]
    L.extend(table(("id", "set", "lang", "kind", "confidence", "twin", "singles", "first added"), rows, "lllllrrl"))
    L.append("  JP = Cardmarket's Japanese / Non-English / Asia Region Legal expansion. unknown = never used in a comparison.")
    return "\n".join(L)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
class Parser(argparse.ArgumentParser):
    """argparse that stops with one STOP line (exit 2) instead of a usage block."""

    def error(self, message):
        raise ToolError("{}. Run {} --help for the options.".format(message[:1].upper() + message[1:], self.prog))


def build_parser():
    common = Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine output (money as decimal strings)")
    common.add_argument("--offline", action="store_true", help="read the disk cache only, no network")
    common.add_argument("--fx", metavar="USD_PER_EUR", help="override the ECB rate, for example 1.07 (shown as user-supplied)")
    p = Parser(
        prog="prices.py",
        description="Price ladder for ONE PIECE CARD GAME cards: TCGplayer (via tcgcsv.com) and Cardmarket public files. Unofficial.",
    )
    p.add_argument("--version", action="version", version="bounty " + VERSION)
    sub = p.add_subparsers(dest="command")
    c = sub.add_parser("card", parents=[common], help="the ladder: every printing of one card number on both markets")
    c.add_argument("code", help="card number, for example OP05-119")
    c.add_argument("--currency", choices=["USD", "EUR", "usd", "eur"], help="add a converted column in this currency (also the currency of --price)")
    c.add_argument("--price", metavar="AMOUNT", help="a price you were quoted (user-supplied): shows the nearest printings")
    c.add_argument("--groups", metavar="A,B", help="extra TCGplayer groups to read, by abbreviation without spaces or by id, for example OP13,OP05ANN,23496")
    s = sub.add_parser("spread", parents=[common], help="TCGplayer vs Cardmarket English printings, only when the pairing is safe")
    s.add_argument("code", help="card number, for example OP09-004")
    s.add_argument("--groups", metavar="A,B", help="extra TCGplayer groups to read")
    z = sub.add_parser("sealed", parents=[common], help="sealed products of a set on both markets")
    z.add_argument("set", help="set code, for example OP05")
    z.add_argument(
        "--currency",
        metavar="CUR",
        help="add a column with the Cardmarket trend converted at the ECB rate, for example USD or JPY (default: EUR only)",
    )
    sub.add_parser("sources", parents=[common], help="sources, data dates, cache state, etiquette")
    e = sub.add_parser("expansions", parents=[common], help="the Cardmarket expansion map")
    e.add_argument("--check", action="store_true", help="compare the map with today's Cardmarket files")
    e.add_argument("--derive", action="store_true", help="print a fresh proposal of the map as JSON, for review by hand")
    return p


COMMANDS = {"card": cmd_card, "spread": cmd_spread, "sealed": cmd_sealed, "sources": cmd_sources, "expansions": cmd_expansions}


def run(argv=None, net=None):
    """Run one command and return (exit_code, text). Used by main() and by the tests."""
    parser = build_parser()
    raw = list(sys.argv[1:] if argv is None else argv)
    try:
        args = parser.parse_args(raw)
    except ToolError as e:
        if "--json" in raw:
            return e.exit_code, json.dumps({"error": str(e), "kind": type(e).__name__}, indent=1, ensure_ascii=False)
        return e.exit_code, "STOP: {}".format(e)
    if not args.command:
        message = "No command given. Commands: card, spread, sealed, sources, expansions. Run prices.py --help for the options."
        if "--json" in raw:
            return ToolError.exit_code, json.dumps({"error": message, "kind": "ToolError"}, indent=1, ensure_ascii=False)
        return ToolError.exit_code, "STOP: " + message
    net = net or Net(offline=args.offline)
    try:
        parse_fx_override(getattr(args, "fx", None))
        res = COMMANDS[args.command](args, net)
    except ToolError as e:
        if getattr(args, "json", False):
            return e.exit_code, json.dumps({"error": str(e), "kind": type(e).__name__}, indent=1, ensure_ascii=False)
        return e.exit_code, "STOP: {}".format(e)
    if isinstance(res, (dict, list)):
        res = json.dumps(res, indent=1, ensure_ascii=False, default=str)
    return 0, res


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        code, text = run(argv)
    except Exception as e:  # never a traceback: one plain line, exit 2 as in japan.py and costs.py
        code, text = ToolError.exit_code, "STOP: prices.py met an unexpected error ({}: {}). No price is shown.".format(
            e.__class__.__name__, str(e).splitlines()[0] if str(e) else "no detail"
        )
    out = sys.stderr if code != 0 else sys.stdout
    print(text, file=out)
    return code


if __name__ == "__main__":
    sys.exit(main())
