#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""bounty-japan: Japanese-market prices and landed cost for Japanese-version
ONE PIECE CARD GAME cards. Unofficial. Part of the Bounty skill by Bountypedia.

Commands
  card <code>    Yuyu-tei rows for one card number: retail asking price and
                 shop buy price per version, in yen, EUR and USD.
  set <set>      The dearest cards of a set on Yuyu-tei, sell and buy.
  sets           The set pages the shop has, with their slugs.
  landed         Landed cost of a card bought in Japan: price, proxy fee,
                 shipping, import duty and VAT, each line shown.
  terms          Glossary for reading Japanese listings.

The tool reads and computes. It never buys, bids or lists anything.
Standard library only. Python 3.8+.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import http.client
import json
import os
import re
import socket
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html.parser import HTMLParser
from pathlib import Path

TOOL = "bounty-japan"
VERSION = "0.1"
USER_AGENT = "bounty-skill/0.1 (+https://bountypedia.com)"
TIMEOUT_S = 10             # seconds per request; BOUNTY_TIMEOUT changes it
LOCK_STALE_S = 120         # a host lock older than this was left by a run that died
LOCK_WAIT_S = 10           # a live run holds the lock for about 2 s at most
TTL_DAILY_S = 20 * 3600
HOST_DELAY_S = {"yuyu-tei.jp": 2.0}
DEFAULT_DELAY_S = 1.0
BLOCK_COOLDOWN_S = 3600
MAX_SETS_PER_CARD = 6

YUYU_HOST = "yuyu-tei.jp"
YUYU_SELL = "https://yuyu-tei.jp/sell/opc/s/{slug}"
YUYU_BUY = "https://yuyu-tei.jp/buy/opc/s/{slug}"
YUYU_TOP = "https://yuyu-tei.jp/top/opc"
YUYU_MARKS = ('name="vers[]"', "card-product")
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
# Every host this tool reads, for the line that tells a sandbox what to allow.
HOSTS_READ = ("yuyu-tei.jp", "www.ecb.europa.eu")

LABEL_SELL = "retail asking price"
LABEL_BUY = "shop buy price"
MARKET = "Japan, Yuyu-tei (card shop), Japanese-version cards"

# Exit codes, the same in the three network tools of the pack (prices.py,
# japan.py, costs.py):
#   0 done
#   2 a refused input: one line that starts with "STOP:" (and `landed` when an
#     input is missing: it prints the question to ask); also no command, a page
#     that is not usable (HTTP 5xx, a new layout) and an unexpected error
#   3 the site itself refused (HTTP 403 or 429, a challenge page)
#   4 --offline and the page is not in the cache
#   5 the network or the sandbox blocks a host
EXIT_OK = 0
EXIT_STOP = 2
EXIT_ERROR = EXIT_STOP     # the name stays for code that imports it; there is no code 1
EXIT_MISSING = 2
EXIT_BLOCKED = 3
EXIT_OFFLINE = 4
EXIT_NETWORK = 5

CODE_RE = re.compile(r"^(?:(?:OP|ST|EB|PRB)\d{2}-\d{3}|P-\d{3})$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,23}$")
SET_SLUG_RULE = re.compile(r"^(?:op|st|eb|prb)\d{2}$")

# Opener kept in a module attribute so that the offline tests can replace it.
OPENER = urllib.request.urlopen


class ToolError(Exception):
    """A problem the user can read and act on."""

    exit_code = EXIT_STOP


class NotFound(ToolError):
    pass


class Blocked(ToolError):
    """The site itself refused: HTTP 403 or 429, or a challenge page."""

    exit_code = EXIT_BLOCKED


class CacheMiss(ToolError):
    """--offline and the page is not in the cache."""

    exit_code = EXIT_OFFLINE


class NoNetwork(ToolError):
    """The network or the sandbox blocks a host: nothing came back from it."""

    exit_code = EXIT_NETWORK


class CacheUnavailable(OSError):
    """No cache folder could be written."""


class Context:
    """Notes collected during a run and the network switches."""

    def __init__(self, offline=False, refresh=False):
        self.offline = offline
        self.refresh = refresh
        self.notes = []
        self.unreachable = {}       # host -> the stop message, once the network failed for it

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)


# --------------------------------------------------------------------------
# time helpers (kept in functions so tests can replace them)
# --------------------------------------------------------------------------

def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def today():
    return dt.date.today()


def iso_utc(moment):
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def show_time(iso):
    """2026-12-21T05:02:11Z -> 2026-12-21 05:02 UTC"""
    if not iso:
        return "unknown time"
    return iso.replace("T", " ")[:16] + " UTC"


# --------------------------------------------------------------------------
# cache and network
# --------------------------------------------------------------------------

def home_dir():
    """The user's home folder, or None where there is none (a service, a container
    with no HOME, a user id with no passwd entry)."""
    try:
        home = Path.home()
    except (RuntimeError, KeyError, OSError):
        return None
    if not str(home) or not home.is_absolute():
        return None             # a relative answer ("~", "") is no home folder
    return home


def owned_by_me(folder):
    """False when, on a system with user ids, another user owns this folder. The temp
    folder is shared by every user of the machine: a 'bounty-skill' folder made there
    by someone else could hold a planted page. A folder not made yet is fine."""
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


def can_write(folder):
    """True when this folder could be written: it is a folder this user may write, or
    the nearest folder above it that exists is one. Nothing is created."""
    path = Path(folder)
    try:
        while not path.exists():
            if path.parent == path:
                return False
            path = path.parent
        return path.is_dir() and os.access(str(path), os.W_OK)
    except OSError:
        return False


def fallback_cache_dir():
    """The folder used when the main cache folder cannot be written: bounty-skill in
    the temporary folder. None when there is no temporary folder, when the one Python
    offers is the current folder (the user's project), or when another user owns it."""
    try:
        temp = Path(tempfile.gettempdir())
        if temp.resolve() == Path.cwd().resolve():
            return None
    except (OSError, RuntimeError, KeyError):
        return None
    folder = temp / "bounty-skill"
    return folder if owned_by_me(folder) else None


def cache_candidates(for_read=False):
    """Cache folders in the order they are tried. BOUNTY_CACHE comes first when it
    is set, else ~/.cache/bounty-skill; the temporary folder comes last.

    for_read: a folder named by BOUNTY_CACHE is read alone, as in prices.py and
    costs.py, unless it cannot be written (then this tool writes in the temporary
    folder, and reads it too)."""
    out = []
    override = os.environ.get("BOUNTY_CACHE")
    if override:
        out.append(Path(override))
        if for_read and can_write(out[0]):
            return out
    else:
        home = home_dir()
        if home is not None:
            out.append(home / ".cache" / "bounty-skill")
    fallback = fallback_cache_dir()
    if fallback is not None and fallback not in out:
        out.append(fallback)
    return out


def _is_file(path):
    try:
        return path.is_file()
    except OSError:
        return False


def _find_cache_file(name):
    """The first cache folder that holds this file. Reads never create a folder."""
    for folder in cache_candidates(for_read=True):
        if _is_file(folder / name):
            return folder / name
    return None


def cache_dir():
    """The folder the cache is written to, created if needed, or None when no
    folder can be made. Call it only before a write: a read never creates one."""
    for folder in cache_candidates():
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if folder.is_dir():
                return folder
        except OSError:
            continue
    return None


def _write_cache_files(files):
    """Write {name: text} whole, all in the same cache folder: the first folder that
    takes them. Raises CacheUnavailable when no folder does."""
    tried = []
    for folder in cache_candidates():
        written = []
        try:
            folder.mkdir(parents=True, exist_ok=True)
            for name, text in files.items():
                # one temporary file per process: several agents can share the folder
                tmp = folder / ("%s.%d.tmp" % (name, os.getpid()))
                written.append(tmp)
                with open(str(tmp), "w", encoding="utf-8") as handle:
                    handle.write(text)
                os.replace(str(tmp), str(folder / name))
            return folder
        except OSError as error:
            tried.append("%s (%s)" % (folder, error.strerror or error))
            for tmp in written:
                try:
                    tmp.unlink()
                except OSError:
                    pass
    raise CacheUnavailable("no cache folder could be written: %s" % "; ".join(tried or ["none found"]))


def _cache_names(url):
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", url.split("://", 1)[-1]).strip("-")[:60]
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    base = "japan-%s-%s" % (slug, digest)
    return base + ".body", base + ".meta.json"


def _cache_paths(url):
    """Body and meta paths of a page: in the folder that holds it, else in the
    first cache folder (not created here)."""
    body_name, meta_name = _cache_names(url)
    found = _find_cache_file(body_name)
    if found is not None:
        return found, found.parent / meta_name
    candidates = cache_candidates()
    if not candidates:
        return None, None
    return candidates[0] / body_name, candidates[0] / meta_name


def cache_put(url, text, fetched_at=None):
    body_name, meta_name = _cache_names(url)
    stamp = fetched_at or iso_utc(now_utc())
    meta = json.dumps({"url": url, "fetched_at": stamp})
    _write_cache_files({body_name: text, meta_name: meta})
    return stamp


def cache_get(url):
    body_name, meta_name = _cache_names(url)
    for folder in cache_candidates(for_read=True):
        body, meta = folder / body_name, folder / meta_name
        if not _is_file(body) or not _is_file(meta):
            continue
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
            stamp = info["fetched_at"]
            moment = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
            text = body.read_text(encoding="utf-8")
        except (ValueError, KeyError, TypeError, OSError):
            continue
        age = (now_utc() - moment).total_seconds()
        return {"text": text, "fetched_at": stamp, "age_s": age}
    return None


HOST_STATE = "japan-hosts.json"
# Time of the last request per host in this process: keeps the gap between
# requests when no cache folder can hold the host state file.
_LAST_REQUEST = {}


def _host_state_path():
    """Where the host state file is: the copy found, else where it is written."""
    found = _find_cache_file(HOST_STATE)
    if found is not None:
        return found
    folder = cache_dir()
    return folder / HOST_STATE if folder is not None else None


def _load_host_state():
    path = _find_cache_file(HOST_STATE)
    if path is None:
        return {}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(state, dict):
        return {}
    return {host: entry for host, entry in state.items() if isinstance(entry, dict)}


def _save_host_state(state):
    try:
        _write_cache_files({HOST_STATE: json.dumps(state)})
    except OSError:
        pass


@contextlib.contextmanager
def host_slot(host):
    """One process at a time decides when the next request to a host may leave.

    Several agents can run this tool at once and share the cache folder. The
    lock file keeps their requests to one host apart as well. A live run holds
    it for about two seconds; a lock older than two minutes was left by a run
    that was killed, and it is replaced. With no cache folder there is no lock.
    """
    folder = cache_dir()
    lock = folder / ("japan-%s.lock" % re.sub(r"[^a-z0-9.-]", "_", host)) if folder else None
    handle = None
    deadline = time.time() + LOCK_WAIT_S
    while lock is not None:
        try:
            handle = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > LOCK_STALE_S:
                    lock.unlink()       # left behind by a run that died
                    continue
            except OSError:
                pass
            if time.time() > deadline:
                break                   # go on without the lock rather than hang
            time.sleep(0.25)
        except OSError:
            break
    try:
        yield
    finally:
        if handle is not None:
            os.close(handle)
            try:
                lock.unlink()
            except OSError:
                pass


def _host_of(url):
    host = url.split("://", 1)[-1].split("/", 1)[0].lower()
    return host[4:] if host.startswith("www.") else host


def _netloc_of(url):
    return url.split("://", 1)[-1].split("/", 1)[0].lower()


def timeout_s():
    """Seconds to wait for a host: BOUNTY_TIMEOUT when it is a number above 0, else 10."""
    raw = os.environ.get("BOUNTY_TIMEOUT", "").strip()
    if raw:
        try:
            value = float(raw)
        except ValueError:
            return TIMEOUT_S
        if 0 < value < float("inf"):
            return value
    return TIMEOUT_S


def blocked_host_sentence(host):
    """The stop line when the sandbox or the network keeps a host out."""
    return ("The sandbox or the network blocks %s. Allow %s, or run with --offline."
            % (host, ", ".join(HOSTS_READ)))


UNREACHABLE_WORDS = ("network is unreachable", "no route to host", "10051", "10065")
DNS_WORDS = ("getaddrinfo failed", "name or service not known", "nodename nor servname",
             "temporary failure in name resolution", "no address associated with hostname",
             "name resolution")


def network_failure_kind(error):
    """'tunnel', 'dns', 'timeout', 'refused', 'unreachable' or 'other' for an error raised by the opener.

    All but 'other' come from the sandbox or the network, not from the site: the
    request is not tried again and the site is not put on its one-hour pause.
    """
    reason = getattr(error, "reason", None)
    for item in (reason, error):
        if isinstance(item, socket.gaierror):
            return "dns"
        if isinstance(item, (socket.timeout, TimeoutError)):
            return "timeout"
    text = ("%s %s" % (reason, error)).lower()
    if "tunnel connection failed" in text:
        return "tunnel"
    if any(word in text for word in DNS_WORDS):
        return "dns"
    if "timed out" in text:
        return "timeout"
    for item in (reason, error):
        if isinstance(item, ConnectionRefusedError):
            return "refused"
    if "refused" in text or "10061" in text:
        return "refused"
    if any(word in text for word in UNREACHABLE_WORDS):
        return "unreachable"
    return "other"


# The kinds that come from the sandbox or the network, never from the site: no retry,
# no one-hour pause, and the same stop sentence as prices.py and costs.py.
BLOCKED_KINDS = ("tunnel", "dns", "timeout", "refused", "unreachable")


def looks_like_challenge(text):
    """True for anti-bot interstitial pages. The tool stops on them."""
    if len(text) > 120000:
        return False
    head = text[:6000].lower()
    marks = ("just a moment", "cf-chl", "attention required", "captcha",
             "access denied", "are you a robot", "verify you are human")
    return any(mark in head for mark in marks)


def _error_body_is_challenge(error):
    """True when an HTTP error (a 503, say) carries an anti-bot page as its body."""
    try:
        head = error.read(6000)
    except Exception:           # no body, closed stream: not a challenge we can see
        return False
    if not isinstance(head, bytes):
        return False
    return looks_like_challenge(head.decode("utf-8", errors="replace"))


def _mark_blocked(host, reason):
    state = _load_host_state()
    entry = state.get(host, {})
    entry["blocked_until"] = time.time() + BLOCK_COOLDOWN_S
    entry["blocked_reason"] = reason
    state[host] = entry
    _save_host_state(state)


def _blocked_message(host, reason):
    path = _host_state_path()
    where = (" Cool-down file: %s" % path) if path is not None else ""
    return ("%s refused the request (%s). The tool stops here and does not work "
            "around it. Wait at least one hour, or use --offline to read the "
            "cached pages.%s" % (host, reason, where))


def _cache_note(error):
    return ("Pages were read but could not be saved in the cache (%s). The tool runs "
            "without a cache, so the next run reads them again. Set BOUNTY_CACHE to a "
            "folder this agent can write." % error)


def _use_cached(cached):
    return {"text": cached["text"], "fetched_at": cached["fetched_at"],
            "from_cache": True, "stale": True}


def http_get(url, ttl_s, ctx, expect=()):
    """Polite GET with a disk cache.

    Returns {text, fetched_at, from_cache, stale}. One request at a time per
    host with a delay (2 s for yuyu-tei.jp), at most one retry, and a full stop
    on HTTP 403, 429 or a challenge page. `expect` lists markers of the real
    page: a body that holds one of them is never taken for a challenge page,
    and a body that holds none of them is never cached. A host the network or
    the sandbox keeps out is not tried again in the same run.
    """
    cached = cache_get(url)
    if cached and not ctx.refresh and cached["age_s"] < ttl_s:
        return {"text": cached["text"], "fetched_at": cached["fetched_at"],
                "from_cache": True, "stale": False}
    if ctx.offline:
        if cached:
            stale = cached["age_s"] >= ttl_s
            if stale:
                ctx.note("Offline: the cached copy of %s was read on %s and is older "
                         "than its %d h limit." % (url, show_time(cached["fetched_at"]),
                                                   ttl_s // 3600))
            return {"text": cached["text"], "fetched_at": cached["fetched_at"],
                    "from_cache": True, "stale": stale}
        raise CacheMiss("Offline: no cached copy of %s. Run once without --offline." % url)

    host = _host_of(url)
    netloc = _netloc_of(url)
    if netloc in ctx.unreachable:
        if cached:
            ctx.note("Could not reach %s earlier in this run. Using the cached copy of %s read on %s."
                     % (netloc, url, show_time(cached["fetched_at"])))
            return _use_cached(cached)
        raise NoNetwork(ctx.unreachable[netloc])
    state = _load_host_state()
    entry = state.get(host, {})
    if entry.get("blocked_until", 0) > time.time():
        if cached:
            ctx.note("%s refused a request earlier (%s). Using the cached copy read on %s."
                     % (host, entry.get("blocked_reason", "blocked"),
                        show_time(cached["fetched_at"])))
            return _use_cached(cached)
        raise Blocked(_blocked_message(host, entry.get("blocked_reason", "blocked")))

    delay = HOST_DELAY_S.get(host, DEFAULT_DELAY_S)
    last_error = None
    network_kind = None             # set when the failure came before any HTTP answer
    for attempt in (1, 2):
        with host_slot(host):
            state = _load_host_state()
            entry = state.get(host, {})
            last = max(entry.get("last", 0), _LAST_REQUEST.get(host, 0))
            wait = last + delay - time.time()
            if wait > 0:
                time.sleep(min(wait, delay))
            entry["last"] = _LAST_REQUEST[host] = time.time()
            state[host] = entry
            _save_host_state(state)
        try:
            request = urllib.request.Request(url, headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.5",
                "Accept-Language": "ja,en;q=0.8",
            })
            with OPENER(request, timeout=timeout_s()) as response:
                raw = response.read()
            text = raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as error:
            if error.code == 407:
                # a proxy between the agent and the site wants credentials: the
                # sandbox refused, not the shop, so no one-hour pause
                last_error, network_kind = "HTTP 407 from a proxy", "tunnel"
                break
            if error.code in (403, 429):
                _mark_blocked(host, "HTTP %d" % error.code)
                raise Blocked(_blocked_message(host, "HTTP %d" % error.code))
            if error.code in (404, 410):
                raise NotFound("%s answered HTTP %d: no such page." % (url, error.code))
            last_error, network_kind = "HTTP %d" % error.code, None
            if error.code < 500:
                break
            if _error_body_is_challenge(error):
                reason = "HTTP %d with a challenge page" % error.code
                _mark_blocked(host, reason)
                raise Blocked(_blocked_message(host, reason))
            continue
        except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
            last_error = str(getattr(error, "reason", None) or error) or type(error).__name__
            network_kind = network_failure_kind(error)
            if network_kind in BLOCKED_KINDS:
                break               # trying again cannot help, and each try costs a timeout
            continue
        if not any(mark in text for mark in expect) and looks_like_challenge(text):
            _mark_blocked(host, "challenge page")
            raise Blocked(_blocked_message(host, "challenge page"))
        if expect and not any(mark in text for mark in expect):
            # Maintenance page, new layout, error page served with HTTP 200: it is
            # never stored, so it cannot hide a good copy for the next 20 hours.
            if cached:
                ctx.note("%s did not return the expected page. Using the cached copy read on %s."
                         % (url, show_time(cached["fetched_at"])))
                return _use_cached(cached)
            raise ToolError("%s did not return the expected page (maintenance, or the layout "
                            "changed). Nothing was read and nothing was cached." % url)
        try:
            stamp = cache_put(url, text)
        except OSError as error:
            stamp = iso_utc(now_utc())
            ctx.note(_cache_note(error))
        return {"text": text, "fetched_at": stamp, "from_cache": False, "stale": False}

    if network_kind in BLOCKED_KINDS:
        message = blocked_host_sentence(netloc)
    elif network_kind is not None:
        message = ("Could not read %s (%s) and there is no cached copy. Nothing was read, so there "
                   "is no price to show: do not replace it with a number from memory. If this agent "
                   "runs in a sandbox, allow these hosts and run again: %s."
                   % (url, last_error, ", ".join(HOSTS_READ)))
    else:
        message = None
    if network_kind is not None:
        ctx.unreachable[netloc] = message
    if cached:
        ctx.note("Could not reach %s (%s). Using the cached copy read on %s."
                 % (netloc, last_error, show_time(cached["fetched_at"])))
        return _use_cached(cached)
    if message is not None:
        raise NoNetwork(message)
    raise ToolError("Could not read %s (%s) and there is no cached copy. Nothing was read, so there "
                    "is no price to show: do not replace it with a number from memory."
                    % (url, last_error))




# --------------------------------------------------------------------------
# money
# --------------------------------------------------------------------------

CENT = Decimal("0.01")


def q2(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def q0(value):
    return Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def to_decimal(text, what):
    try:
        value = Decimal(str(text))
    except (InvalidOperation, ValueError):
        raise ToolError("%s: %r is not a number." % (what, text))
    if not value.is_finite():
        raise ToolError("%s: %r is not a number." % (what, text))
    return value


def fmt_money(amount, currency):
    if amount is None:
        return "n/a"
    if currency == "JPY":
        return "{:,} JPY".format(int(q0(amount)))
    return "{:,.2f} {}".format(q2(amount), currency)


def parse_ecb(xml_text):
    """Return (date, {currency: units per 1 EUR}) from the ECB daily file."""
    day = re.search(r"<Cube\s+time=['\"](\d{4}-\d{2}-\d{2})['\"]", xml_text)
    pairs = re.findall(r"<Cube\s+currency=['\"]([A-Z]{3})['\"]\s+rate=['\"]([0-9.]+)['\"]", xml_text)
    if not day or not pairs:
        raise ToolError("The ECB rate file could not be read (layout not recognised).")
    rates = {"EUR": Decimal(1)}
    for currency, rate in pairs:
        rates[currency] = Decimal(rate)
    if "JPY" not in rates:
        raise ToolError("The ECB rate file has no JPY rate.")
    return day.group(1), rates


class Fx:
    """Yen per one unit of each currency, with the source of every rate."""

    def __init__(self):
        self.jpy_per = {"JPY": Decimal(1)}
        self.source = {"JPY": "identity"}
        self.ecb_date = None
        self.failure = None         # the error that kept the ECB rates out, if any

    def has(self, currency):
        return currency in self.jpy_per

    def from_jpy(self, jpy, currency):
        rate = self.jpy_per.get(currency)
        if rate is None or jpy is None:
            return None
        return Decimal(jpy) / rate

    def describe(self, currencies):
        parts = []
        for currency in currencies:
            if currency == "JPY" or currency not in self.jpy_per:
                continue
            parts.append("1 %s = %s JPY (%s)" % (currency, self.jpy_per[currency].quantize(CENT),
                                                 self.source[currency]))
        return "; ".join(parts) if parts else "no rate available"

    def as_json(self, currencies):
        out = {}
        for currency in currencies:
            if currency in self.jpy_per and currency != "JPY":
                out[currency] = {"jpy_per_unit": str(self.jpy_per[currency].quantize(Decimal("0.0001"))),
                                 "source": self.source[currency]}
        return out


def parse_fx_arg(text):
    if text is None or text.strip().lower() == "auto":
        return {}
    pairs = {}
    for part in text.split(","):
        if "=" not in part:
            raise ToolError('--fx takes "auto" (ECB reference rates) or pairs such as '
                            'EUR=172.87,USD=161.50: the yen for one unit of each currency.')
        key, value = part.split("=", 1)
        key = key.strip().upper()
        rate = to_decimal(value.strip(), "--fx " + key)
        if not re.match(r"^[A-Z]{3}$", key) or rate <= 0:
            raise ToolError("--fx: %r is not a valid pair." % part)
        pairs[key] = rate
    return pairs


def build_fx(fx_arg, needed, ctx):
    fx = Fx()
    user = parse_fx_arg(fx_arg)
    for currency, rate in user.items():
        fx.jpy_per[currency] = rate
        fx.source[currency] = "user-supplied rate"
    missing = [c for c in needed if c not in fx.jpy_per]
    if not missing:
        return fx
    try:
        page = http_get(ECB_URL, TTL_DAILY_S, ctx, expect=("<Cube",))
        day, rates = parse_ecb(page["text"])
    except ToolError as error:
        fx.failure = error
        ctx.note("No exchange rate for %s: %s Pass --fx %s." % (
            ", ".join(missing), error, ",".join("%s=<yen>" % c for c in missing)))
        return fx
    fx.ecb_date = day
    for currency in missing:
        if currency in rates:
            fx.jpy_per[currency] = rates["JPY"] / rates[currency]
            fx.source[currency] = "ECB reference rate of %s" % day
        else:
            ctx.note("The ECB file has no rate for %s. Pass --fx %s=<yen>." % (currency, currency))
    return fx


# --------------------------------------------------------------------------
# reference files and the card index
# --------------------------------------------------------------------------

def references_dir():
    return Path(__file__).resolve().parent.parent / "references"


def load_reference(name):
    path = references_dir() / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError:
        raise ToolError("Reference file missing: %s" % path)
    except ValueError as error:
        raise ToolError("Reference file %s is not valid JSON: %s" % (path, error))


def index_candidates():
    paths = []
    env = os.environ.get("BOUNTY_DATA_DIR")
    if env:
        paths.append(Path(env) / "cards-index.json")
    here = Path(__file__).resolve()
    if len(here.parents) > 2:
        # <skills folder>/bounty-japan/scripts/japan.py -> <skills folder>/bounty/data/
        paths.append(here.parents[2] / "bounty" / "data" / "cards-index.json")
    if any(_is_file(path) for path in paths):
        return paths    # the home folder is asked for only when no copy was found
    home = home_dir()
    if home is not None:
        paths.append(home / ".cache" / "bounty-skill" / "cards-index.json")
    return paths


def load_index(ctx):
    for path in index_candidates():
        if _is_file(path):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
            if not isinstance(data, dict) or not isinstance(data.get("cards", []), list):
                ctx.note("The card index at %s could not be read." % path)
                return None
            return data
    home = home_dir()
    copy_to = (" copy the file to %s," % (home / ".cache" / "bounty-skill")) if home else ""
    ctx.note("Bountypedia card index not found. It ships with the bounty skill (bounty/data/"
             "cards-index.json): install that skill next to this one,%s or set "
             "BOUNTY_DATA_DIR. Prices still work; the list of known versions is skipped."
             % copy_to)
    return None


def index_versions(index, code):
    """Versions of a code in the Bountypedia index, Japanese-version modern cards."""
    if not index:
        return []
    out = []
    lines = index.get("lines", {})
    sets = index.get("sets", {})
    for card in index.get("cards", []):
        if card.get("c") != code:
            continue
        set_key = card.get("s", "")
        line = set_key.split("/", 1)[0]
        era = lines.get(line, {}).get("era", "modern")
        out.append({
            "slug": card.get("g"),
            "name_en": card.get("n"),
            "name_ja": card.get("ja"),
            "rarity": card.get("r"),
            "set": set_key,
            "set_name": sets.get(set_key, {}).get("name"),
            "distribution": card.get("d"),
            "url": "https://bountypedia.com/en/one-piece/%s/%s/%s/" % (era, set_key, card.get("g")),
        })
    return out


# --------------------------------------------------------------------------
# Yuyu-tei: sets
# --------------------------------------------------------------------------

SETS_CACHE = "japan-yuyutei-sets.json"


def sets_cache_path():
    """Where the cached set list is: the copy found, else where it is written."""
    found = _find_cache_file(SETS_CACHE)
    if found is not None:
        return found
    folder = cache_dir()
    return folder / SETS_CACHE if folder is not None else None


def known_sets():
    """Set list: the cache copy taken from the last page read, else the snapshot."""
    path = _find_cache_file(SETS_CACHE)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path is not None else None
        if isinstance(data, dict) and isinstance(data.get("sets"), list) and data["sets"] \
                and all(isinstance(entry, dict) and entry.get("slug") for entry in data["sets"]):
            return data
    except (OSError, ValueError):
        pass
    try:
        return load_reference("yuyutei-sets.json")
    except ToolError:
        return {"sets": [], "checked": None}


def remember_sets(sets, fetched_at):
    if len(sets) < 20:
        return
    payload = {"checked": (fetched_at or "")[:10], "sets": sets,
               "sources": [{"url": YUYU_TOP, "what": "set list in the shop's search form"}]}
    try:
        _write_cache_files({SETS_CACHE: json.dumps(payload, ensure_ascii=False)})
    except OSError:
        pass


def normalize_set(text):
    """OP-05, op05, OP05 -> op05. promo-100 and don stay as they are."""
    slug = text.strip().lower().replace("_", "-").replace(" ", "")
    match = re.match(r"^(op|st|eb|prb)-?(\d{1,2})$", slug)
    if match:
        slug = "%s%02d" % (match.group(1), int(match.group(2)))
    if not SLUG_RE.match(slug):
        raise ToolError("%r is not a set slug. Run: japan.py sets" % text)
    return slug


def check_set(slug):
    listed = {entry["slug"] for entry in known_sets().get("sets", [])}
    if slug in listed or SET_SLUG_RULE.match(slug):
        return slug
    raise ToolError("Unknown set %r. Run: japan.py sets" % slug)


def normalize_code(text):
    code = unicodedata.normalize("NFKC", text).strip().upper().replace(" ", "").replace("_", "-")
    match = re.match(r"^(OP|ST|EB|PRB)-?(\d{2})-?(\d{3})$", code)
    if match:
        return "%s%s-%s" % match.groups()
    match = re.match(r"^P-?(\d{3})$", code)
    if match:
        return "P-%s" % match.group(1)
    raise ToolError(code_refusal(text))


EXPECTED_FORMS = "Expected forms: OP05-119, ST13-003, EB01-006, PRB01-001, P-045."
EMBEDDED_CODE_RE = re.compile(r"(?<![A-Z0-9])(?:(OP|ST|EB|PRB)-?(\d{2})-(\d{3})|P-(\d{3}))(?!\d)")
GRADE_RE = re.compile(r"(?<![A-Z])(PSA|BGS|CGC|SGC|TAG|ACE|ARS|BECKETT)\s*-?\s*(\d{1,2}(?:\.5)?)(?!\d)")


def older_collections(text):
    """Names of the collections from before 2022 that file this code in the card list."""
    want = re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFKC", text or "").upper())
    if not want:
        return []
    try:
        index = load_index(Context())
    except Exception:           # the hint is a courtesy: never let it hide the refusal
        return []
    if not index:
        return []
    lines = index.get("lines", {})
    names = []
    for card in index.get("cards", []):
        if re.sub(r"[^A-Z0-9]", "", str(card.get("c", "")).upper()) != want:
            continue
        info = lines.get(str(card.get("s", "")).split("/", 1)[0]) or {}
        if info.get("era") == "vintage" and info.get("name") and info["name"] not in names:
            names.append(info["name"])
    return names


def code_refusal(text):
    """The one line that refuses a text that is not a modern card number."""
    shown = (text or "").strip()
    if not shown:
        return "No card number given. %s" % EXPECTED_FORMS
    names = older_collections(shown)
    if names:
        listed = ", ".join(names[:3]) + (" and others" if len(names) > 3 else "")
        return ("%r is not a card number of the modern game. The card list has this code under "
                "%s: a collection from before 2022, which has no shop price here. Next: run "
                "links.py card %s --lang jp of the bounty skill and work from the last sales."
                % (shown, listed, shown))
    flat = unicodedata.normalize("NFKC", shown).upper()
    found = []
    for match in EMBEDDED_CODE_RE.finditer(flat):
        if match.group(4):
            code = "P-%s" % match.group(4)
        else:
            code = "%s%s-%s" % (match.group(1), match.group(2), match.group(3))
        if code not in found:
            found.append(code)
    if found:
        holds = " and ".join(found[:3])
        message = ("%r is not a card number. The text holds %s: run the command with %s alone."
                   % (shown, holds, found[0]))
        grade = GRADE_RE.search(flat)
        if grade:
            message += (" The grade (%s %s) is not part of a code, and the shop prices read "
                        "here are for raw cards." % (grade.group(1), grade.group(2)))
        else:
            message += " The other words are not part of a code."
        return message
    return "%r is not a card number of the modern game. %s" % (shown, EXPECTED_FORMS)


RANGE_LABEL = re.compile(r"^\[([A-Z]+)-?(\d+)\]\s*[〜～~-]\s*\[([A-Z]+)-?(\d+)\]$")


def promo_slug_for(code, sets):
    """The promo page whose label range covers this code, from the shop's own labels."""
    match = re.match(r"^(OP|ST|EB|PRB)(\d{2})-\d{3}$", code)
    if match:
        family, number = match.group(1), int(match.group(2))
    else:
        match = re.match(r"^P-(\d{3})$", code)
        if not match:
            return None
        family, number = "P", int(match.group(1))
    for entry in sets:
        if not entry["slug"].startswith("promo"):
            continue
        label = RANGE_LABEL.match(entry.get("label", "").strip())
        if label and label.group(1) == family and int(label.group(2)) <= number <= int(label.group(4)):
            return entry["slug"]
    return None


def home_slug_for(code, sets):
    match = re.match(r"^(OP|ST|EB|PRB)(\d{2})-\d{3}$", code)
    if match:
        return "%s%s" % (match.group(1).lower(), match.group(2))
    return promo_slug_for(code, sets)


def index_set_to_slug(set_key, code, sets):
    match = re.match(r"^optcg/(op|st|eb|prb)-(\d{2})$", set_key or "")
    if match:
        return "%s%s" % match.groups()
    return promo_slug_for(code, sets)


# --------------------------------------------------------------------------
# Yuyu-tei: page parser
# --------------------------------------------------------------------------

VERSION_WORDS = ("パラレル", "コミパラ", "刻印", "箔押し", "描き下ろし", "イラスト", "再録",
                 "プロモ", "仕様", "シリアル", "サイン", "スペシャル", "版", "ver", "Ver", "VER")
TRAILING_GROUP = re.compile(r"[(（]([^()（）]*)[)）]\s*$")

BUILTIN_GLOSS = {
    "スーパーパラレル": "Super Parallel",
    "描き下ろしパラレル": "newly drawn Parallel",
    "描き下ろし": "newly drawn art",
    "コミパラ": "Manga Parallel",
    "パラレル": "Parallel",
    "箔押し": "foil stamped",
    "刻印なし": "no stamp",
    "刻印あり": "with stamp",
    "刻印": "stamp",
    "プロモ": "promo",
    "再録": "reprint",
    "別イラスト": "different art",
    "イラスト違い": "different art",
    "シリアル": "serial numbered",
    "サイン": "signature",
}
GLOSS_PATTERNS = (
    (re.compile(r"(\d{4})年(\d{1,2})月"), r" \1-\2 "),
    (re.compile(r"(\d{1,2})月特大号"), r" month \1 special issue "),
    (re.compile(r"(\d{1,2})月号"), r" month \1 issue "),
)
_GLOSS = None


def gloss_table():
    global _GLOSS
    if _GLOSS is None:
        table = dict(BUILTIN_GLOSS)
        try:
            for term in load_reference("japan-terms.json").get("terms", []):
                if term.get("gloss") and term.get("ja"):
                    table[term["ja"]] = term["gloss"]
        except ToolError:
            pass
        _GLOSS = table
    return _GLOSS


def split_versions(full_name, all_groups=False):
    """'シャンクス(パラレル)(スーパーパラレル)' -> ('シャンクス', ['パラレル', 'スーパーパラレル']).

    The shop writes versions and promo origins as bracket groups at the end of
    the name. Labels start at the first group that holds a version word, so a
    character alias, as in 'Mr.1(ダズ・ボーネス)', stays in the name. With
    all_groups (promo rows) every trailing group is a label.
    """
    original = (full_name or "").strip()
    base = original
    trailing = []  # (label, start position in the name)
    while True:
        match = TRAILING_GROUP.search(base)
        if not match or not match.group(1).strip():
            break
        trailing.insert(0, (match.group(1).strip(), match.start()))
        base = base[:match.start()].rstrip()
    if not all_groups:
        first = next((i for i, (inner, _) in enumerate(trailing)
                      if any(word in inner for word in VERSION_WORDS)), len(trailing))
        # groups before the first version word belong to the name
        trailing = trailing[first:]
        base = original[:trailing[0][1]].rstrip() if trailing else original
    return base, [inner for inner, _ in trailing]


def gloss_versions(groups):
    """English reading of the shop's version labels. Unknown parts stay in Japanese."""
    if not groups:
        return "no version marker on the shop page"
    table = gloss_table()
    out = []
    for group in groups:
        if group in table:
            out.append(table[group])
            continue
        text = group
        for pattern, replacement in GLOSS_PATTERNS:
            text = pattern.sub(replacement, text)
        for word in sorted(table, key=len, reverse=True):
            if word in text:
                # "プロモ" must not cut "プロモーション" in two
                text = re.sub(re.escape(word) + "(?!ー)",
                              lambda _m, word=word: " %s " % table[word], text)
        text = re.sub(r"\s*/\s*", " / ", text)
        out.append(re.sub(r"\s+", " ", text).strip())
    return " / ".join(out)


RARITY_EN = {"L": "Leader", "C": "Common", "UC": "Uncommon", "R": "Rare", "SR": "Super Rare",
             "SEC": "Secret Rare", "SP": "Special card", "TR": "Treasure Rare", "P": "promo"}


def rarity_reading(rarity):
    """'P-SEC' -> 'parallel of Secret Rare', 'SP' -> 'Special card'. Unknown code -> None.

    Two rows of one number can carry the same name and the same label, as
    'シャンクス(パラレル)' does for the P-SR and the SP of OP09-004: the rarity
    code is then the only thing that tells them apart, so it is spelled out.
    """
    if not rarity:
        return None
    if rarity.startswith("P-") and rarity[2:] in RARITY_EN:
        return "parallel of %s" % RARITY_EN[rarity[2:]]
    return RARITY_EN.get(rarity)


def rarity_text(rarity):
    if not rarity:
        return "not shown"
    reading = rarity_reading(rarity)
    return "%s (%s)" % (rarity, reading) if reading else rarity


def parse_yen(text):
    match = re.search(r"([0-9][0-9,]*)\s*円", text or "")
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def parse_stock(text, sold_out_class):
    """Return (count or None, status). Status: in_stock, sold_out or unknown."""
    cleaned = re.sub(r"\s+", "", text or "")
    cleaned = cleaned.replace("在庫", "").lstrip(":：")
    count = re.match(r"^(\d+)点?$", cleaned)
    if count:
        number = int(count.group(1))
        return number, ("in_stock" if number > 0 else "sold_out")
    if cleaned[:1] in ("×", "✕", "✖", "x", "X") or sold_out_class:
        return 0, "sold_out"
    if cleaned[:1] in ("◯", "○", "〇", "◎", "O"):
        return None, "in_stock"
    return None, "unknown"


class YuyuteiParser(HTMLParser):
    """Reads one Yuyu-tei set page (sell or buy) into rows.

    A card sits in <div class="card-product ...">. The parser tracks the depth
    of that div so that nothing after the card (pickup carousel, footer) can
    leak into the last row.
    """

    CARD_URL = re.compile(r"/(sell|buy)/opc/card/([^/\"]+)/(\d+)")

    def __init__(self, kind=None):
        super().__init__(convert_charrefs=True)
        self.kind = kind
        self.rows = []
        self.skipped = 0
        self.sets = []
        self.title = None
        self.set_title = None
        self._section = None
        self._row = None
        self._depth = 0
        self._capture = None
        self._buffer = []
        self._pending_set = None

    # -- helpers
    def _start_capture(self, name, tag):
        self._capture = (name, tag)
        self._buffer = []

    def _finish_row(self):
        row = self._row
        self._row = None
        self._depth = 0
        if row is None:
            return
        built = self._build(row)
        if built is None:
            self.skipped += 1
        else:
            self.rows.append(built)

    def _build(self, raw):
        price = parse_yen(raw.get("price"))
        full = re.sub(r"\s+", " ", raw.get("name") or "").strip()
        alt = re.sub(r"\s+", " ", raw.get("alt") or "").strip()
        code_text = re.sub(r"\s+", "", raw.get("code") or "")
        if not full and alt:
            parts = alt.split(" ", 2)
            full = parts[2] if len(parts) == 3 else alt
        if price is None or not full:
            return None
        code = unicodedata.normalize("NFKC", code_text).upper()
        if code in ("", "-"):
            code = None
        rarity = None
        parts = alt.split(" ", 2)
        if len(parts) == 3 and parts[1] not in ("", "-"):
            rarity = parts[1]
        elif self._section_of(raw) not in (None, "-"):
            rarity = self._section_of(raw)
        kind = raw.get("url_kind") or self.kind or "sell"
        if self.kind:
            kind = self.kind
        base, groups = split_versions(full, all_groups=(rarity == "P"))
        row = {
            "code": code,
            "name_ja": base,
            "name_full_ja": full,
            "version_label": " / ".join(groups),
            "version_groups": groups,
            "version_en": gloss_versions(groups),
            "rarity": rarity,
            "price_jpy": price,
            "list_price_jpy": parse_yen(raw.get("old")),
            "stock": None,
            "stock_status": None,
            "kind": kind,
            "set_slug": raw.get("set_slug") or raw.get("cart_ver"),
            "yuyutei_id": raw.get("card_id") or raw.get("cart_cid"),
            "url": raw.get("url"),
            "flags": raw.get("flags", []),
        }
        if kind == "sell":
            row["stock"], row["stock_status"] = parse_stock(raw.get("stock"),
                                                           "sold-out" in row["flags"])
        return row

    @staticmethod
    def _section_of(raw):
        return raw.get("section")

    # -- HTMLParser hooks
    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        if tag == "title" and self.title is None:
            self._start_capture("title", tag)
            return
        if tag in ("section", "footer") and self._row is not None:
            self._finish_row()
        if tag == "input" and "versPC" in classes and attr.get("value"):
            self._pending_set = attr["value"]
            return
        if tag == "label" and self._pending_set and self._row is None:
            self._start_capture("setlabel", tag)
            return
        if tag == "div":
            if "card-product" in classes:
                self._finish_row()
                flags = [flag for flag in ("sale", "sold-out", "priceup", "pricedown")
                         if flag in classes]
                self._row = {"flags": flags, "section": self._section}
                self._depth = 1
                return
            if self._row is not None:
                self._depth += 1
            return
        if self._row is None:
            if tag == "h3":
                self._start_capture("h3", tag)
            return
        row = self._row
        if tag == "img" and "card" in classes and attr.get("alt") and "alt" not in row:
            row["alt"] = attr["alt"]
        elif tag == "a" and "url" not in row:
            match = self.CARD_URL.search(attr.get("href") or "")
            if match:
                row["url"] = attr["href"]
                row["url_kind"], row["set_slug"], row["card_id"] = match.groups()
        elif tag == "span" and "border" in classes and "code" not in row:
            self._start_capture("code", tag)
        elif tag == "h4" and "name" not in row:
            self._start_capture("name", tag)
        elif tag == "strong" and "price" not in row:
            self._start_capture("price", tag)
        elif tag == "label" and any("zaiko" in name for name in classes) and "stock" not in row:
            self._start_capture("stock", tag)
        elif tag == "del" and "old" not in row:
            self._start_capture("old", tag)
        elif tag == "input":
            for name in ("cart_ver", "cart_cid"):
                if name in classes and attr.get("value") and name not in row:
                    row[name] = attr["value"]

    def handle_endtag(self, tag):
        if self._capture and self._capture[1] == tag:
            name = self._capture[0]
            text = "".join(self._buffer)
            self._capture = None
            self._buffer = []
            clean = re.sub(r"\s+", " ", text).strip()
            if name == "title":
                self.title = clean
            elif name == "setlabel":
                self.sets.append({"slug": self._pending_set, "label": clean})
                self._pending_set = None
            elif name == "h3":
                section = re.match(r"^(\S+)\s+Card List$", clean)
                if section:
                    self._section = section.group(1)
                elif self.set_title is None and re.match(r"^\[[^\]]+\]", clean):
                    self.set_title = clean
            elif self._row is not None:
                self._row[name] = text
        if tag == "div" and self._row is not None:
            self._depth -= 1
            if self._depth <= 0:
                self._finish_row()

    def handle_data(self, data):
        if self._capture:
            self._buffer.append(data)

    def close(self):
        super().close()
        self._finish_row()


def parse_yuyutei(html, kind=None):
    """Parse a set page. Returns {rows, sets, set_title, title, skipped}.

    Row: {code, name_ja, name_full_ja, version_label, version_en, rarity,
    price_jpy, list_price_jpy, stock, stock_status, kind, set_slug,
    yuyutei_id, url, flags}.
    """
    parser = YuyuteiParser(kind=kind)
    parser.feed(html)
    parser.close()
    set_title = parser.set_title
    if not set_title and parser.title:
        set_title = parser.title.split("|", 1)[0].strip()
    return {"rows": parser.rows, "sets": parser.sets, "set_title": set_title,
            "title": parser.title, "skipped": parser.skipped}


def read_set_page(slug, kind, ctx):
    """Fetch and parse one set page. Returns the parsed page plus fetch facts."""
    url = (YUYU_SELL if kind == "sell" else YUYU_BUY).format(slug=slug)
    page = http_get(url, TTL_DAILY_S, ctx, expect=YUYU_MARKS)
    parsed = parse_yuyutei(page["text"], kind=kind)
    if not parsed["rows"] and "card-product" not in page["text"] and not parsed["sets"]:
        raise ToolError("The page %s does not look like a Yuyu-tei set page any more. The "
                        "parser needs an update; no price was read." % url)
    if parsed["skipped"]:
        ctx.note("%d entries on %s could not be read and were left out." % (parsed["skipped"], url))
    if not page["from_cache"]:      # a page from the cache was remembered when it was read
        remember_sets(parsed["sets"], page["fetched_at"])
    parsed.update({"url": url, "slug": slug, "kind": kind, "fetched_at": page["fetched_at"],
                   "from_cache": page["from_cache"], "stale": page["stale"]})
    return parsed


def read_set(slug, ctx, kinds=("sell", "buy")):
    pages = []
    for kind in kinds:
        try:
            pages.append(read_set_page(slug, kind, ctx))
        except NotFound:
            ctx.note("Yuyu-tei has no %s page for set %s." % (
                "buy-list" if kind == "buy" else "sell", slug))
    return pages


def merge_versions(pages):
    """Join sell and buy rows of the same shop item into one version entry."""
    versions = {}
    order = []
    for page in pages:
        for row in page["rows"]:
            if row.get("set_slug") and row.get("yuyutei_id"):
                key = ("id", row["set_slug"], row["yuyutei_id"])
            else:
                key = ("name", page["slug"], row["code"], row["name_full_ja"])
            if key not in versions:
                versions[key] = {
                    "code": row["code"],
                    "name_ja": row["name_ja"],
                    "name_full_ja": row["name_full_ja"],
                    "version_label": row["version_label"],
                    "version_en": row["version_en"],
                    "rarity": row["rarity"],
                    "rarity_en": rarity_reading(row["rarity"]),
                    "page": page["slug"],
                    "yuyutei_id": row.get("yuyutei_id"),
                    "sell": None,
                    "buy": None,
                }
                order.append(key)
            entry = versions[key]
            side = {
                "kind": row["kind"],
                "label": LABEL_SELL if row["kind"] == "sell" else LABEL_BUY,
                "price_jpy": row["price_jpy"],
                "list_price_jpy": row["list_price_jpy"],
                "currency": "JPY",
                "market": MARKET,
                "page_read": page["fetched_at"],
                "url": row.get("url") or page["url"],
                "flags": row["flags"],
            }
            if row["kind"] == "sell":
                side["stock"] = row["stock"]
                side["stock_status"] = row["stock_status"]
            entry[row["kind"]] = side
    return [versions[key] for key in order]


def add_conversions(versions, fx, currencies):
    for version in versions:
        for side in ("sell", "buy"):
            data = version.get(side)
            if not data:
                continue
            data["converted"] = {}
            for currency in currencies:
                amount = fx.from_jpy(data["price_jpy"], currency)
                if amount is not None:
                    data["converted"][currency] = str(q2(amount))
        sell, buy = version.get("sell"), version.get("buy")
        version["buy_to_sell_pct"] = None
        if sell and buy and sell["price_jpy"]:
            ratio = Decimal(buy["price_jpy"]) * 100 / Decimal(sell["price_jpy"])
            version["buy_to_sell_pct"] = str(ratio.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


# --------------------------------------------------------------------------
# text layout
# --------------------------------------------------------------------------

def display_width(text):
    width = 0
    for char in text:
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def pad(text, width):
    text = str(text)
    return text + " " * max(0, width - display_width(text))


def clip(text, width):
    text = str(text)
    if display_width(text) <= width:
        return text
    out = ""
    for char in text:
        if display_width(out + char) > width - 1:
            break
        out += char
    return out + "…"


def stock_text(side):
    status = side.get("stock_status")
    if status == "sold_out":
        return "sold out at the shop"
    if status == "in_stock":
        if side.get("stock"):
            return "in stock: %d" % side["stock"]
        return "in stock (count not shown)"
    return "stock not shown"


def converted_text(side):
    converted = side.get("converted") or {}
    if not converted:
        return ""
    return "  (about " + ", ".join("%s %s" % ("{:,.2f}".format(Decimal(v)), c)
                                    for c, v in converted.items()) + ")"


def pages_text(pages):
    parts = []
    for page in pages:
        origin = "cache" if page["from_cache"] else "live"
        if page["stale"]:
            origin = "old cache"
        parts.append("%s %s page read %s (%s)" % (page["slug"], page["kind"],
                                                  show_time(page["fetched_at"]), origin))
    return parts


def emit(payload, as_json, text):
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(text)


# --------------------------------------------------------------------------
# command: card
# --------------------------------------------------------------------------

def cmd_card(args):
    ctx = Context(offline=args.offline, refresh=args.refresh)
    code = normalize_code(args.code)
    sets = known_sets().get("sets", [])
    index = load_index(ctx)
    known = index_versions(index, code)

    suggested = []
    home = home_slug_for(code, sets)
    for version in known:
        slug = index_set_to_slug(version["set"], code, sets)
        if slug and slug not in suggested:
            suggested.append(slug)

    if args.set:
        slugs = [check_set(normalize_set(part)) for part in args.set.split(",") if part.strip()]
    else:
        slugs = [home] if home else []
        if args.all_sets:
            for slug in suggested:
                if slug not in slugs:
                    slugs.append(slug)
    if not slugs:
        raise ToolError("No Yuyu-tei page could be worked out for %s. Pass --set <slug> "
                        "(see: japan.py sets)." % code)
    if len(slugs) > MAX_SETS_PER_CARD:
        ctx.note("Only the first %d set pages were read to stay polite: %s. Left out: %s."
                 % (MAX_SETS_PER_CARD, ", ".join(slugs[:MAX_SETS_PER_CARD]),
                    ", ".join(slugs[MAX_SETS_PER_CARD:])))
        slugs = slugs[:MAX_SETS_PER_CARD]

    pages = []
    for slug in slugs:
        pages.extend(read_set(slug, ctx))
    for page in pages:
        page["rows"] = [row for row in page["rows"] if row["code"] == code]
    versions = merge_versions(pages)
    currencies = ["EUR", "USD"]
    fx = build_fx(args.fx, currencies, ctx)
    add_conversions(versions, fx, currencies)

    not_read = [slug for slug in suggested if slug not in slugs]
    rows = [row for page in pages for row in page["rows"]]
    payload = {
        "tool": TOOL, "command": "card", "code": code,
        "market": MARKET,
        "labels": {"sell": LABEL_SELL + ": what the shop asks today, not a sale",
                   "buy": LABEL_BUY + ": what the shop pays for a clean copy, a floor"},
        "pages": [{"set": p["slug"], "kind": p["kind"], "url": p["url"],
                   "page_read": p["fetched_at"], "from_cache": p["from_cache"],
                   "stale": p["stale"]} for p in pages],
        "fx": fx.as_json(currencies),
        "versions": versions,
        "rows": [{k: row[k] for k in ("code", "name_ja", "version_label", "rarity", "price_jpy",
                                      "stock", "kind", "name_full_ja", "version_en",
                                      "stock_status", "list_price_jpy", "set_slug")}
                 for row in rows],
        "bountypedia_versions": known,
        "other_pages_not_read": not_read,
        "notes": ctx.notes,
    }

    lines = []
    lines.append("%s in Japan: Yuyu-tei, Japanese-version cards" % code)
    if known:
        first = known[0]
        lines.append("Bountypedia index: %s%s, %d version%s known for this number"
                     % (first["name_en"], " (%s)" % first["name_ja"] if first.get("name_ja") else "",
                        len(known), "" if len(known) == 1 else "s"))
    for part in pages_text(pages):
        lines.append("Source: " + part)
    lines.append("FX: " + fx.describe(currencies))
    lines.append("")
    if not versions:
        lines.append("No row for %s on the page%s read (%s)." % (
            code, "" if len(slugs) == 1 else "s", ", ".join(slugs)))
        lines.append("The shop lists a card only on the page of the set it was released in, "
                     "and the buy-list holds only cards the shop wants.")
    else:
        lines.append("Versions on the shop pages. A card number alone is not a card: pick one.")
        for number, version in enumerate(versions, 1):
            lines.append("%2d. %s  |  %s  |  rarity %s  |  page %s" % (
                number, version["name_full_ja"], version["version_en"],
                rarity_text(version["rarity"]), version["page"]))
            sell, buy = version["sell"], version["buy"]
            if sell:
                was = ""
                if sell.get("list_price_jpy"):
                    was = "  (marked down from %s)" % fmt_money(sell["list_price_jpy"], "JPY")
                lines.append("      %-20s %s%s  |  %s%s" % (
                    LABEL_SELL, fmt_money(sell["price_jpy"], "JPY"), converted_text(sell),
                    stock_text(sell), was))
            else:
                lines.append("      %-20s not listed on the sell page read" % LABEL_SELL)
            if buy:
                was = ""
                if buy.get("list_price_jpy"):
                    was = "  (was %s)" % fmt_money(buy["list_price_jpy"], "JPY")
                ratio = ""
                if version.get("buy_to_sell_pct"):
                    ratio = "  |  %s%% of the asking price" % version["buy_to_sell_pct"]
                lines.append("      %-20s %s%s%s%s" % (
                    LABEL_BUY, fmt_money(buy["price_jpy"], "JPY"), converted_text(buy), ratio, was))
            else:
                lines.append("      %-20s not on the buy-list on this date" % LABEL_BUY)
        lines.append("")
        lines.append("How to read: \"%s\" is what the shop asks today, in stock or not. It is "
                     "not a sold price." % LABEL_SELL)
        lines.append("\"%s\" is what the shop pays for a clean copy: a floor, not a market "
                     "price." % LABEL_BUY)
    if not_read:
        lines.append("Not read: other pages that can hold versions of this number "
                     "(from the Bountypedia index): %s. Add --set %s or --all-sets."
                     % (", ".join(not_read), ",".join(not_read)))
    if known:
        lines.append("")
        lines.append("Versions in the Bountypedia index (match by picture, the shop uses its "
                     "own labels):")
        for version in known:
            extra = " | %s" % version["distribution"] if version.get("distribution") else ""
            lines.append("  - %s | %s | %s%s" % (version["slug"], version["rarity"] or "?",
                                               version["set_name"] or version["set"], extra))
    for note in ctx.notes:
        lines.append("Note: " + note)
    lines.append("")
    lines.append("These are prices of Japanese-version cards. Do not compare them with "
                 "English-version prices as the same card.")
    emit(payload, args.json, "\n".join(lines))
    return EXIT_OK              # no row is an answer too: the text and "versions" say so


# --------------------------------------------------------------------------
# command: set
# --------------------------------------------------------------------------

def cmd_set(args):
    ctx = Context(offline=args.offline, refresh=args.refresh)
    slug = check_set(normalize_set(args.set))
    kinds = ("sell", "buy") if args.kind == "both" else (args.kind,)
    pages = read_set(slug, ctx, kinds=kinds)
    if not pages:
        raise ToolError("No page could be read for set %s." % slug)
    versions = merge_versions(pages)
    currencies = ["EUR", "USD"]
    fx = build_fx(args.fx, currencies, ctx)
    add_conversions(versions, fx, currencies)

    def price(version, side):
        data = version.get(side)
        return data["price_jpy"] if data else None

    primary = "buy" if args.kind == "buy" or args.sort == "buy" else "sell"
    minimum = args.min_price or 0
    kept = []
    for version in versions:
        best = price(version, primary)
        if best is None:
            best = price(version, "buy" if primary == "sell" else "sell")
        if best is None or best < minimum:
            continue
        kept.append(version)
    total = len(kept)
    if args.sort == "code":
        kept.sort(key=lambda v: (v["code"] or "~", v["name_full_ja"]))
    elif args.sort == "buy":
        kept.sort(key=lambda v: -(price(v, "buy") or -1))
    else:
        other = "buy" if primary == "sell" else "sell"
        # entries with the main price first, dearest first; the rest after, by the other price
        kept.sort(key=lambda v: (0, -price(v, primary)) if price(v, primary) is not None
                  else (1, -(price(v, other) or 0)))
    if args.limit and args.limit > 0:
        kept = kept[:args.limit]

    title = next((p["set_title"] for p in pages if p.get("set_title")), slug)
    payload = {
        "tool": TOOL, "command": "set", "set": slug, "set_title": title, "market": MARKET,
        "labels": {"sell": LABEL_SELL + ": what the shop asks today, not a sale",
                   "buy": LABEL_BUY + ": what the shop pays for a clean copy, a floor"},
        "pages": [{"set": p["slug"], "kind": p["kind"], "url": p["url"],
                   "page_read": p["fetched_at"], "from_cache": p["from_cache"],
                   "stale": p["stale"], "rows": len(p["rows"])} for p in pages],
        "fx": fx.as_json(currencies),
        "filters": {"min_price_jpy": minimum, "sort": args.sort, "limit": args.limit,
                    "kind": args.kind},
        "matching": total,
        "versions": kept,
        "notes": ctx.notes,
    }

    lines = []
    lines.append("%s on Yuyu-tei, Japanese-version cards (page slug %s)" % (title, slug))
    for part in pages_text(pages):
        lines.append("Source: " + part)
    lines.append("FX: " + fx.describe(currencies))
    filt = "sorted by %s" % ("card number" if args.sort == "code" else
                              LABEL_BUY if primary == "buy" else LABEL_SELL)
    if minimum:
        filt += ", %s JPY or more" % "{:,}".format(minimum)
    lines.append("%d of %d entries shown, %s." % (len(kept), total, filt))
    lines.append("")
    eur = fx.has("EUR")
    header = "%s %s %s %s %s %s %s" % (pad("#", 3), pad("number", 10), pad("rarity", 6),
                                       pad("name on the shop page", 44),
                                       pad("ask JPY", 10), pad("stock", 9), pad("buy JPY", 10))
    if eur:
        header += " " + pad("ask EUR", 10)
    lines.append(header)
    for number, version in enumerate(kept, 1):
        sell, buy = version["sell"], version["buy"]
        if sell:
            if sell["stock_status"] == "sold_out":
                stock = "sold out"
            elif sell["stock"]:
                stock = str(sell["stock"])
            elif sell["stock_status"] == "in_stock":
                stock = "yes"
            else:
                stock = "?"
        else:
            stock = "-"
        line = "%s %s %s %s %s %s %s" % (
            pad(number, 3), pad(version["code"] or "-", 10), pad(version["rarity"] or "-", 6),
            pad(clip(version["name_full_ja"], 44), 44),
            pad("{:,}".format(sell["price_jpy"]) if sell else "-", 10),
            pad(stock, 9),
            pad("{:,}".format(buy["price_jpy"]) if buy else "-", 10))
        if eur:
            eur_value = (sell or {}).get("converted", {}).get("EUR")
            line += " " + pad("{:,.2f}".format(Decimal(eur_value)) if eur_value else "-", 10)
        lines.append(line)
    lines.append("")
    lines.append("\"ask\" = %s (what the shop asks today, not a sale). \"buy\" = %s (what the "
                 "shop pays, a floor)." % (LABEL_SELL, LABEL_BUY))
    lines.append("A dash under buy means the card is not on the buy-list on this date.")
    for note in ctx.notes:
        lines.append("Note: " + note)
    emit(payload, args.json, "\n".join(lines))
    return EXIT_OK


# --------------------------------------------------------------------------
# command: sets
# --------------------------------------------------------------------------

def cmd_sets(args):
    ctx = Context(offline=args.offline, refresh=args.refresh)
    if args.refresh:
        page = http_get(YUYU_TOP, TTL_DAILY_S, ctx, expect=YUYU_MARKS)
        parsed = parse_yuyutei(page["text"])
        if len(parsed["sets"]) < 20:
            raise ToolError("The set list could not be read from %s." % YUYU_TOP)
        remember_sets(parsed["sets"], page["fetched_at"])
    data = known_sets()
    sets = data.get("sets", [])
    payload = {"tool": TOOL, "command": "sets", "checked": data.get("checked"),
               "source": YUYU_TOP, "sell_url": YUYU_SELL, "buy_url": YUYU_BUY,
               "sets": sets, "notes": ctx.notes}
    lines = ["Yuyu-tei set pages for the ONE PIECE card game (list read %s from %s)"
             % (data.get("checked") or "unknown date", YUYU_TOP),
             "Sell page: %s   Buy-list page: %s" % (YUYU_SELL.format(slug="<slug>"),
                                                    YUYU_BUY.format(slug="<slug>")), ""]
    for entry in sets:
        lines.append("  %s %s" % (pad(entry["slug"], 12), entry.get("label", "")))
    lines.append("")
    lines.append("Promo cards sit on the promo-* pages, grouped by the number printed on the card.")
    for note in ctx.notes:
        lines.append("Note: " + note)
    emit(payload, args.json, "\n".join(lines))
    return EXIT_OK


# --------------------------------------------------------------------------
# command: landed
# --------------------------------------------------------------------------

COUNTRY_ALIASES = {"UK": "GB", "USA": "US", "EN": "GB"}


def resolve_duty(tables, destination):
    duty = destination.get("duty") or {}
    if "use" in duty:
        shared = tables.get("shared_duty", {}).get(duty["use"])
        if shared is None:
            raise ToolError("proxies.json: shared duty table %r is missing." % duty["use"])
        return shared
    return duty


def source_status(block):
    if not block:
        return "no source"
    return block.get("status") or "see sources"


def compute_landed(tables, options, fx):
    """Pure arithmetic of the landed cost.

    options: dict with price_jpy, items, to, proxy, source, domestic_jpy,
    shipping_jpy, shipping_ref, insurance_jpy, proxy_fee_jpy, packing_jpy,
    payment_fee_pct, duty_pct, duty_flat, duty_lines, duty_base, vat_pct,
    vat_base, declared_jpy, clearance_fee. Missing rates are never guessed:
    they come back in result["missing"] and no total is given.
    """
    for key in ("price_jpy", "domestic_jpy", "shipping_jpy", "insurance_jpy", "proxy_fee_jpy",
                "packing_jpy", "payment_fee_pct", "duty_pct", "duty_flat", "vat_pct",
                "declared_jpy", "clearance_fee"):
        value = options.get(key)
        if value is not None and Decimal(value) < 0:
            raise ToolError("--%s cannot be negative." % key.replace("_", "-"))
    if options["items"] < 1 or (options.get("duty_lines") is not None
                                and options["duty_lines"] < 1):
        raise ToolError("--items and --duty-lines must be 1 or more.")
    code = options["to"]
    destinations = tables.get("destinations", {})
    if code not in destinations:
        raise ToolError("No table for destination %r. Tables exist for: %s. For another "
                        "country pass --duty-pct and --vat-pct yourself with a listed "
                        "destination of the same currency, or add the country to proxies.json."
                        % (code, ", ".join(sorted(destinations))))
    dest = destinations[code]
    currency = dest["currency"]
    if not fx.has(currency):
        raise ToolError("No exchange rate for %s. Pass --fx %s=<yen for one %s>."
                        % (currency, currency, currency))
    rate = fx.jpy_per[currency]

    def to_dest(jpy):
        return Decimal(jpy) / rate

    lines = []
    missing = []
    warnings = []
    notes = []

    def add(key, label, amount, cur, basis, status):
        lines.append({"key": key, "label": label, "amount": amount, "currency": cur,
                      "basis": basis, "status": status})

    items = options["items"]
    price = Decimal(options["price_jpy"])
    goods = price * items
    add("goods", "Card price", goods, "JPY",
        "%d x %s" % (items, fmt_money(price, "JPY")), "user-supplied")

    # proxy service fee
    proxies = tables.get("proxies", {})
    proxy_key = options["proxy"]
    if proxy_key not in proxies:
        raise ToolError("Unknown proxy %r. Known: %s." % (proxy_key, ", ".join(sorted(proxies))))
    proxy = proxies[proxy_key]
    if options.get("proxy_fee_jpy") is not None:
        proxy_fee = Decimal(options["proxy_fee_jpy"])
        add("proxy_fee", "Proxy service fee", proxy_fee, "JPY", "--proxy-fee-jpy", "user-supplied")
    else:
        fee = proxy["service_fee_jpy"]
        unit = Decimal(fee[options["source"]])
        count = items if fee["per"] == "item" else 1
        proxy_fee = unit * count
        if proxy_key == "none":
            basis = "no proxy chosen"
            status = "assumption"
            warnings.append("No proxy fee is counted. Mercari Japan and Yahoo Auctions sellers "
                            "ship inside Japan only: pass --proxy buyee, zenmarket or neokyo "
                            "if you buy there.")
        else:
            basis = "%s, %s yen per %s, bought from a %s" % (
                proxy["name"], "{:,}".format(int(unit)), fee["per"], options["source"])
            status = proxy.get("status", "table")
        add("proxy_fee", "Proxy service fee", proxy_fee, "JPY", basis, status)

    # packing
    if options.get("packing_jpy") is not None:
        packing = Decimal(options["packing_jpy"])
        add("packing", "Packing fee", packing, "JPY", "--packing-jpy", "user-supplied")
    else:
        table_packing = proxy.get("packing_fee_jpy_per_parcel")
        if table_packing is None:
            packing = Decimal(0)
            add("packing", "Packing and optional plans", packing, "JPY",
                "not in the table for %s: read its fee page, then --packing-jpy" % proxy["name"],
                "not in table, counted as 0")
        else:
            packing = Decimal(table_packing)
            add("packing", "Packing fee", packing, "JPY",
                "%s, per parcel" % proxy["name"],
                proxy.get("status", "table") if packing else "no fee")

    # shipping inside Japan
    domestic = Decimal(options.get("domestic_jpy") or 0)
    if options.get("domestic_jpy") is None:
        add("domestic", "Shipping inside Japan", domestic, "JPY",
            "assumed included in the listing price (送料込み); change with --domestic-jpy",
            "assumption")
    else:
        add("domestic", "Shipping inside Japan", domestic, "JPY", "--domestic-jpy", "user-supplied")

    # international shipping
    shipping = None
    if options.get("shipping_jpy") is not None:
        shipping = Decimal(options["shipping_jpy"])
        add("shipping", "International shipping", shipping, "JPY", "--shipping-jpy", "user-supplied")
    else:
        ems = tables.get("shipping_reference", {}).get("ems", {})
        zone = dest.get("ems_zone")
        reference = options.get("shipping_ref")
        if reference:
            table = ems.get("rates_jpy", {}).get(reference)
            if not table or zone not in table:
                raise ToolError("No %s rate for %s in proxies.json." % (reference, code))
            shipping = Decimal(table[zone])
            add("shipping", "International shipping", shipping, "JPY",
                "Japan Post EMS reference, %s, zone %s; your proxy's own rate can differ"
                % (reference, zone), "reference table, primary source")
        else:
            hint_rate = ems.get("rates_jpy", {}).get("ems-500g", {}).get(zone)
            hint = ("Reference: Japan Post EMS up to 500 g to zone %s is %s yen "
                    "(--shipping-ref ems-500g). Proxies sell cheaper methods too."
                    % (zone, "{:,}".format(hint_rate)) if hint_rate else "")
            missing.append({"key": "shipping",
                            "ask": "What does international shipping cost for this parcel, "
                                   "in yen? Pass --shipping-jpy.",
                            "hint": hint})
    insurance = Decimal(options.get("insurance_jpy") or 0)
    if insurance:
        add("insurance", "Shipping insurance", insurance, "JPY", "--insurance-jpy", "user-supplied")

    # payment or deposit fee, on everything paid in yen
    yen_before_fee = goods + proxy_fee + packing + domestic + (shipping or 0) + insurance
    if options.get("payment_fee_pct") is not None:
        pay_pct = Decimal(options["payment_fee_pct"])
        pay_basis, pay_status = "--payment-fee-pct %s on the yen total" % pay_pct, "user-supplied"
    elif proxy.get("payment_fee_pct") is not None:
        pay_pct = Decimal(proxy["payment_fee_pct"])
        pay_basis = "%s, %s%% on the yen total" % (proxy["name"], pay_pct)
        pay_status = proxy.get("status", "table")
    else:
        pay_pct = Decimal(0)
        pay_basis = ("not in the table; your card issuer's currency fee is not counted either: "
                     "--payment-fee-pct")
        pay_status = "not in table, counted as 0"
        if proxy.get("payment_fee_hint"):
            warnings.append(proxy["payment_fee_hint"])
    payment_fee = q0(yen_before_fee * pay_pct / 100)
    add("payment_fee", "Payment or deposit fee", payment_fee, "JPY", pay_basis, pay_status)

    # customs value
    declared = Decimal(options["declared_jpy"]) if options.get("declared_jpy") is not None else goods
    declared_basis = ("--declared-jpy" if options.get("declared_jpy") is not None
                      else "the card price; proxy fees are left out (assumption)")
    goods_dest = to_dest(declared)
    cif_dest = to_dest(declared + shipping + insurance) if shipping is not None else None
    values = {"goods": goods_dest, "cif": cif_dest}
    names = {"goods": "goods", "cif": "goods + international shipping"}

    def check_threshold(low, what):
        """Return True, False or None (cannot tell yet) for 'at or below the threshold'."""
        if low.get("currency") and low["currency"] != currency:
            raise ToolError("proxies.json: threshold currency for %s is not %s." % (code, currency))
        value = values[low["basis"]]
        limit = Decimal(low["at_or_below"])
        if value is None:
            # Shipping is not known yet. The goods alone can already be over the
            # limit: then the answer is known, and the rate is asked for now.
            if low["basis"] == "cif" and goods_dest > limit:
                return False
            return None
        if limit > 0 and abs(value - limit) / limit <= Decimal("0.05"):
            warnings.append("The %s value (%s) is within 5%% of the %s threshold of %s. Customs "
                            "uses its own exchange rate and valuation: the %s could fall on "
                            "either side." % (names[low["basis"]], fmt_money(value, currency),
                                              what, fmt_money(limit, currency), what))
        return value <= limit

    # duty
    duty_conf = resolve_duty(tables, dest)
    duty_lines = options.get("duty_lines") or 1
    duty = None
    duty_base_key = options.get("duty_base") or duty_conf.get("base", "cif")
    if options.get("duty_pct") is not None or options.get("duty_flat") is not None:
        pct = Decimal(options.get("duty_pct") or 0)
        flat = Decimal(options.get("duty_flat") or 0) * duty_lines
        base = values[duty_base_key]
        if base is not None:
            duty = q2(base * pct / 100) + q2(flat)
            add("duty", "Import duty", duty, currency,
                "%s%% on %s (%s)%s" % (pct, names[duty_base_key], fmt_money(base, currency),
                                       " + %s flat" % fmt_money(flat, currency) if flat else ""),
                "user-supplied")
    else:
        low = duty_conf.get("low_value")
        below = check_threshold(low, "duty") if low else False
        if below is True:
            pct = Decimal(low.get("pct") or 0)
            flat = Decimal(low.get("flat_per_line") or 0) * duty_lines
            base = values[duty_base_key] if pct else Decimal(0)
            if base is not None:
                duty = q2(base * pct / 100) + q2(flat)
                basis = "%s value %s is at or below %s" % (
                    names[low["basis"]], fmt_money(values[low["basis"]], currency),
                    fmt_money(Decimal(low["at_or_below"]), currency))
                if flat:
                    basis += ": %s x %d declaration line%s" % (
                        fmt_money(Decimal(low["flat_per_line"]), currency), duty_lines,
                        "" if duty_lines == 1 else "s")
                else:
                    basis += ": no duty"
                add("duty", "Import duty", duty, currency, basis, source_status(duty_conf))
                if low.get("note"):
                    notes.append(low["note"])
        elif below is False:
            if duty_conf.get("pct") is None:
                missing.append({"key": "duty", "ask": duty_conf.get("ask") or
                                "Which import duty rate applies? Pass --duty-pct.",
                                "hint": duty_conf.get("hint", "")})
            else:
                pct = Decimal(duty_conf["pct"])
                base = values[duty_base_key]
                if base is not None:
                    duty = q2(base * pct / 100)
                    add("duty", "Import duty", duty, currency,
                        "%s%% on %s (%s), heading 9504.40" % (
                            pct, names[duty_base_key], fmt_money(base, currency)),
                        source_status(duty_conf))
                    if duty_conf.get("note"):
                        notes.append(duty_conf["note"])

    # VAT / GST / sales tax
    vat_conf = dest.get("vat") or {}
    vat_label = vat_conf.get("label", "VAT")
    vat_base_key = options.get("vat_base") or vat_conf.get("base", "cif")
    vat = None
    vat_pct_used = None
    if options.get("vat_pct") is not None:
        vat_pct_used = Decimal(options["vat_pct"])
        vat_status = "user-supplied"
        vat_reason = ""
    else:
        low = vat_conf.get("low_value")
        below = check_threshold(low, vat_label) if low else False
        if below is True:
            vat_pct_used = Decimal(low.get("pct") or 0)
            vat_status = source_status(vat_conf)
            vat_reason = "%s value %s is at or below %s: " % (
                names[low["basis"]], fmt_money(values[low["basis"]], currency),
                fmt_money(Decimal(low["at_or_below"]), currency))
            if low.get("note"):
                notes.append(low["note"])
        elif below is False:
            if vat_conf.get("pct") is None:
                missing.append({"key": "vat", "ask": vat_conf.get("ask") or
                                "Which %s rate applies? Pass --vat-pct." % vat_label,
                                "hint": vat_conf.get("hint", "")})
            else:
                vat_pct_used = Decimal(vat_conf["pct"])
                vat_status = source_status(vat_conf)
                vat_reason = ""
    if vat_pct_used is not None:
        base = values[vat_base_key]
        if vat_pct_used == 0:
            vat = Decimal("0.00")
            add("vat", vat_label, vat, currency, (vat_reason + "0%").strip(), vat_status)
        elif base is not None and duty is not None:
            # the tax is charged on the duty too: no figure while the duty is unknown
            duty_part = duty
            vat = q2((base + duty_part) * vat_pct_used / 100)
            add("vat", vat_label, vat, currency,
                "%s%s%% on %s + duty (%s)" % (vat_reason, vat_pct_used, names[vat_base_key],
                                             fmt_money(base + duty_part, currency)),
                vat_status)

    if options.get("vat_pct") is None and vat_conf.get("note"):
        notes.append(vat_conf["note"])
    if options.get("duty_pct") is None and options.get("duty_flat") is None \
            and duty is None and duty_conf.get("note"):
        notes.append(duty_conf["note"])

    # carrier clearance fee
    clearance = Decimal(options.get("clearance_fee") or 0)
    if options.get("clearance_fee") is not None:
        add("clearance", "Carrier clearance fee", q2(clearance), currency,
            "--clearance-fee", "user-supplied")
    else:
        add("clearance", "Carrier clearance fee", Decimal("0.00"), currency,
            dest.get("clearance_fee_hint") or "not included; add with --clearance-fee",
            "not included")

    # the line amounts in the destination currency
    for line in lines:
        if line["currency"] == "JPY":
            line["amount_dest"] = q2(to_dest(line["amount"]))
        else:
            line["amount_dest"] = q2(line["amount"])

    result = {
        "destination": {"code": code, "name": dest["name"], "currency": currency},
        "proxy": proxy_key,
        "items": items,
        "lines": lines,
        "missing": missing,
        "warnings": warnings,
        "notes": list(dict.fromkeys(notes)),
        "customs_value": {"declared_jpy": int(q0(declared)), "basis": declared_basis,
                          "goods": str(q2(goods_dest)),
                          "cif": str(q2(cif_dest)) if cif_dest is not None else None,
                          "currency": currency},
        "complete": not missing and duty is not None and vat is not None and shipping is not None,
        "totals": None,
    }
    if result["complete"]:
        yen_total = yen_before_fee + payment_fee
        import_charges = duty + vat + q2(clearance)
        total_dest = q2(to_dest(yen_total)) + import_charges
        per_card = q2(total_dest / items)
        goods_at_rate = to_dest(goods)
        uplift = None
        if goods_at_rate > 0:
            uplift = ((total_dest / goods_at_rate - 1) * 100).quantize(Decimal("0.1"),
                                                                      rounding=ROUND_HALF_UP)
        totals = {
            "paid_in_japan_jpy": int(q0(yen_total)),
            "paid_in_japan": str(q2(to_dest(yen_total))),
            "import_charges": str(q2(import_charges)),
            "landed": str(total_dest),
            "landed_per_card": str(per_card),
            "currency": currency,
            "landed_jpy": int(q0(total_dest * rate)),
            "over_card_price_pct": str(uplift) if uplift is not None else None,
            "other_currencies": {},
        }
        for other in ("EUR", "USD"):
            if other != currency and fx.has(other):
                totals["other_currencies"][other] = str(q2(total_dest * rate / fx.jpy_per[other]))
        result["totals"] = totals
    return result


def stale_warning(tables):
    checked = tables.get("checked")
    limit = tables.get("stale_after_days", 30)
    try:
        day = dt.datetime.strptime(checked, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return "The fee tables carry no check date: verify every figure."
    age = (today() - day).days
    if age > limit:
        return ("The fee and tax tables were checked on %s, %d days ago. Proxy fees and "
                "customs rules change: verify the lines before you rely on the total."
                % (checked, age))
    return None


def referral_for(tables, proxy):
    """The disclosed referral entry of a proxy, or None. A referral never changes a fee or a rank:
    it is one labelled line under the estimate."""
    entry = (tables.get("proxies", {}).get(proxy) or {}).get("referral")
    if not isinstance(entry, dict) or not entry.get("url") or not entry.get("disclosure"):
        return None
    return entry


def referral_lines(entry):
    lines = ["Referral link (disclosed): %s" % entry["url"]]
    for key in ("for_you", "for_us", "disclosure", "conditions"):
        if entry.get(key):
            lines.append("  " + entry[key])
    return lines


def cmd_landed(args):
    ctx = Context(offline=args.offline, refresh=args.refresh)
    tables = load_reference("proxies.json")
    code = args.to.strip().upper()
    code = COUNTRY_ALIASES.get(code, code)
    destinations = tables.get("destinations", {})
    if code not in destinations:
        raise ToolError("No table for destination %r. Tables exist for: %s."
                        % (args.to, ", ".join(sorted(destinations))))
    currency = destinations[code]["currency"]
    needed = [currency] + [c for c in ("EUR", "USD") if c != currency]
    fx = build_fx(args.fx, needed, ctx)
    if not fx.has(currency) and fx.failure is not None:
        # the rate is missing because the ECB file could not be read: the stop
        # carries that cause and its exit code (4 offline, 5 blocked, 3 refused)
        raise type(fx.failure)("%s No rate for %s: pass --fx %s=<yen for one %s> to go on "
                               "without the ECB file." % (fx.failure, currency, currency, currency))
    if args.price_jpy < 0 or args.items < 1:
        raise ToolError("--price-jpy must be 0 or more and --items 1 or more.")

    def dec(value, flag):
        return None if value is None else to_decimal(value, flag)

    options = {
        "price_jpy": args.price_jpy, "items": args.items, "to": code, "proxy": args.proxy,
        "source": args.source, "domestic_jpy": args.domestic_jpy,
        "shipping_jpy": args.shipping_jpy, "shipping_ref": args.shipping_ref,
        "insurance_jpy": args.insurance_jpy, "proxy_fee_jpy": args.proxy_fee_jpy,
        "packing_jpy": args.packing_jpy,
        "payment_fee_pct": dec(args.payment_fee_pct, "--payment-fee-pct"),
        "duty_pct": dec(args.duty_pct, "--duty-pct"),
        "duty_flat": dec(args.duty_flat, "--duty-flat"),
        "duty_lines": args.duty_lines, "duty_base": args.duty_base,
        "vat_pct": dec(args.vat_pct, "--vat-pct"), "vat_base": args.vat_base,
        "declared_jpy": args.declared_jpy,
        "clearance_fee": dec(args.clearance_fee, "--clearance-fee"),
    }
    result = compute_landed(tables, options, fx)
    stale = stale_warning(tables)
    if stale:
        result["warnings"].insert(0, stale)

    payload = {
        "tool": TOOL, "command": "landed",
        "kind_of_number": "estimate of the landed cost; the card price is user-supplied",
        "tables_checked": tables.get("checked"),
        "fx": fx.as_json(needed),
        "inputs": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in options.items()},
        "destination": result["destination"],
        "customs_value": result["customs_value"],
        "lines": [{"key": l["key"], "label": l["label"], "amount": str(l["amount"]),
                   "currency": l["currency"], "amount_in_destination_currency": str(l["amount_dest"]),
                   "basis": l["basis"], "status": l["status"]} for l in result["lines"]],
        "complete": result["complete"],
        "missing": result["missing"],
        "totals": result["totals"],
        "warnings": result["warnings"],
        "notes": result["notes"] + ctx.notes,
        "not_included": ["selling fees and outbound shipping (bounty-net)",
                         "loss, damage or a fake card", "tax on your resale profit"],
    }
    referral = None if args.no_referral else referral_for(tables, args.proxy)
    if referral:
        payload["referral"] = referral

    dest = result["destination"]
    lines = []
    lines.append("Landed cost estimate: %d card%s at %s each, Japan to %s (%s)" % (
        args.items, "" if args.items == 1 else "s", fmt_money(args.price_jpy, "JPY"),
        dest["name"], dest["code"]))
    lines.append("FX: " + fx.describe(needed))
    lines.append("Tables checked on %s. Card price: user-supplied." % tables.get("checked"))
    lines.append("")
    for line in result["lines"]:
        if line["currency"] == "JPY":
            amount = "%s = %s" % (pad(fmt_money(line["amount"], "JPY"), 12),
                                  fmt_money(line["amount_dest"], dest["currency"]))
        else:
            amount = "%s   %s" % (pad("", 12), fmt_money(line["amount"], dest["currency"]))
        lines.append("  %s %s" % (pad(line["label"], 27), amount))
        lines.append("  %s   [%s] %s" % (pad("", 27), line["status"], line["basis"]))
    lines.append("")
    value = result["customs_value"]
    lines.append("Customs value used: goods %s%s. Basis: %s." % (
        fmt_money(Decimal(value["goods"]), dest["currency"]),
        ", with shipping %s" % fmt_money(Decimal(value["cif"]), dest["currency"])
        if value["cif"] else "", value["basis"]))
    if result["complete"]:
        totals = result["totals"]
        lines.append("")
        lines.append("LANDED COST (estimate): %s  = about %s" % (
            fmt_money(Decimal(totals["landed"]), dest["currency"]),
            fmt_money(totals["landed_jpy"], "JPY")))
        if totals["other_currencies"]:
            lines.append("  also about " + ", ".join(
                fmt_money(Decimal(v), c) for c, v in totals["other_currencies"].items()))
        lines.append("  per card: %s" % fmt_money(Decimal(totals["landed_per_card"]),
                                                dest["currency"]))
        lines.append("  paid in Japan: %s, import charges: %s" % (
            fmt_money(totals["paid_in_japan_jpy"], "JPY"),
            fmt_money(Decimal(totals["import_charges"]), dest["currency"])))
        if totals["over_card_price_pct"] is not None:
            lines.append("  that is %s%% above the card price" % totals["over_card_price_pct"])
    else:
        lines.append("")
        lines.append("NO TOTAL: %d input%s missing. The tool does not guess them."
                     % (len(result["missing"]), " is" if len(result["missing"]) == 1 else "s are"))
        for entry in result["missing"]:
            lines.append("  ? " + entry["ask"])
            if entry.get("hint"):
                lines.append("    " + entry["hint"])
    for warning in result["warnings"]:
        lines.append("Warning: " + warning)
    for note in result["notes"] + ctx.notes:
        lines.append("Note: " + note)
    lines.append("")
    lines.append("Not included: selling fees and outbound shipping (bounty-net), loss or "
                 "damage, a fake card, tax on your resale profit.")
    lines.append("Customs decides the classification, the value and the exchange rate. This is "
                 "an estimate, not tax advice.")
    if referral:
        lines.append("")
        lines.extend(referral_lines(referral))
    emit(payload, args.json, "\n".join(lines))
    return EXIT_OK if result["complete"] else EXIT_MISSING


# --------------------------------------------------------------------------
# command: terms
# --------------------------------------------------------------------------

def term_in_text(term_ja, text):
    """True when a glossary word appears in a pasted listing title (text is NFKC, lower case).

    Latin codes (C, R, SR, SEC) count only as whole tokens: the C of "SEC" or
    of "PSA10 PRICE" is not the rarity Common.
    """
    word = unicodedata.normalize("NFKC", term_ja or "").lower()
    if not word:
        return False
    if re.match(r"^[a-z0-9!.-]+$", word):
        after = "" if word.endswith("-") else "(?![a-z0-9])"
        return re.search("(?<![a-z0-9])" + re.escape(word) + after, text) is not None
    return word in text


def cmd_terms(args):
    data = load_reference("japan-terms.json")
    groups = data.get("groups", {})
    terms = data.get("terms", [])
    if args.group:
        if args.group not in groups:
            raise ToolError("Unknown group %r. Groups: %s." % (args.group, ", ".join(groups)))
        terms = [term for term in terms if term.get("group") == args.group]
    if args.find:
        needle = unicodedata.normalize("NFKC", args.find).lower()
        terms = [term for term in terms
                 if needle in unicodedata.normalize("NFKC", term.get("ja", "")).lower()
                 or needle in term.get("reading", "").lower()
                 or needle in term.get("meaning", "").lower()
                 or term_in_text(term.get("ja", ""), needle)]
    payload = {"tool": TOOL, "command": "terms", "checked": data.get("checked"),
               "note": data.get("note"), "groups": groups, "terms": terms}
    lines = ["Glossary for Japanese listings (checked %s). A seller's word about condition "
             "is a claim, not a grade." % data.get("checked"), ""]
    for key, title in groups.items():
        members = [term for term in terms if term.get("group") == key]
        if not members:
            continue
        lines.append(title)
        for term in members:
            lines.append("  %s  (%s)  %s" % (term["ja"], term.get("reading", ""), term["meaning"]))
        lines.append("")
    if not terms:
        lines.append("No term matches.")
    emit(payload, args.json, "\n".join(lines).rstrip())
    return EXIT_OK


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

class ArgParser(argparse.ArgumentParser):
    """argparse that refuses a bad command line with one STOP line, not a usage block."""

    def error(self, message):
        raise ToolError("%s. Run: %s --help" % (message, self.prog))


def build_parser():
    parser = ArgParser(
        prog="japan.py",
        description="Japanese-market prices (Yuyu-tei) and landed cost for Japanese-version "
                    "ONE PIECE CARD GAME cards. Unofficial. Reads and computes only.",
        epilog="Exit codes: 0 done; 2 a refused input (one STOP line), or landed needs an "
               "input; 3 the site refused (HTTP 403 or 429, a challenge page); 4 --offline and "
               "the page is not in the cache; 5 the network or the sandbox blocks a host. "
               "Hosts read, HTTPS only: %s. Environment: BOUNTY_CACHE (cache folder, else "
               "~/.cache/bounty-skill, else the temporary folder), BOUNTY_DATA_DIR (card list), "
               "BOUNTY_TIMEOUT (seconds per request, default %d)." % (", ".join(HOSTS_READ), TIMEOUT_S))
    parser.add_argument("--version", action="version", version="%s %s" % (TOOL, VERSION))
    sub = parser.add_subparsers(dest="command")

    def common(p, network=True):
        p.add_argument("--json", action="store_true", help="machine-readable output")
        if network:
            p.add_argument("--offline", action="store_true", help="use cached pages only")
            p.add_argument("--refresh", action="store_true",
                           help="read the pages again even if the cache is fresh")

    def fx_flag(p):
        p.add_argument("--fx", default="auto",
                       help='"auto" = ECB reference rates of the day, or pairs such as '
                            "EUR=172.87,USD=161.50 (yen for one unit)")

    card = sub.add_parser("card", help="retail asking price and shop buy price of one card number")
    card.add_argument("code", help="card number, for example OP05-119")
    card.add_argument("--set", help="set page(s) to read, comma separated (op05,prb01,promo-op10)")
    card.add_argument("--all-sets", action="store_true",
                      help="also read the other set pages the Bountypedia index names for this number")
    fx_flag(card)
    common(card)
    card.set_defaults(func=cmd_card)

    one_set = sub.add_parser("set", help="the dearest cards of a set in Japan")
    one_set.add_argument("set", help="set slug, for example op05 (see: sets)")
    one_set.add_argument("--min-price", type=int, default=0, help="keep entries at or above N yen")
    one_set.add_argument("--sort", choices=("price", "buy", "code"), default="price")
    one_set.add_argument("--kind", choices=("both", "sell", "buy"), default="both")
    one_set.add_argument("--limit", type=int, default=30, help="rows to show (0 = all)")
    fx_flag(one_set)
    common(one_set)
    one_set.set_defaults(func=cmd_set)

    sets = sub.add_parser("sets", help="set pages of the shop and their slugs")
    common(sets)
    sets.set_defaults(func=cmd_sets)

    landed = sub.add_parser("landed", help="landed cost of a card bought in Japan")
    landed.add_argument("--price-jpy", type=int, required=True, help="price of one card in yen")
    landed.add_argument("--to", required=True,
                        help="destination country code: US GB FR DE ES IT MY SG AU CA")
    landed.add_argument("--items", type=int, default=1, help="cards in the parcel at that price")
    landed.add_argument("--proxy", choices=("buyee", "zenmarket", "neokyo", "none"), default="none")
    landed.add_argument("--no-referral", action="store_true",
                        help="do not print the proxy's referral link (it is always labelled)")
    landed.add_argument("--source", choices=("marketplace", "shop"), default="marketplace",
                        help="where the card is bought: Mercari or Yahoo Auctions, or a shop")
    landed.add_argument("--domestic-jpy", type=int, help="shipping inside Japan, yen")
    landed.add_argument("--shipping-jpy", type=int, help="international shipping, yen")
    landed.add_argument("--shipping-ref", choices=("ems-500g", "ems-1kg"),
                        help="use the Japan Post EMS reference rate for the destination")
    landed.add_argument("--insurance-jpy", type=int, help="shipping insurance, yen")
    landed.add_argument("--proxy-fee-jpy", type=int, help="replace the proxy service fee, yen")
    landed.add_argument("--packing-jpy", type=int, help="packing and plan fees, yen")
    landed.add_argument("--payment-fee-pct", help="payment, deposit or currency fee on the yen total")
    landed.add_argument("--declared-jpy", type=int, help="customs value of the goods, yen")
    landed.add_argument("--duty-pct", help="import duty rate, replaces the table")
    landed.add_argument("--duty-flat", help="flat duty per declaration line, destination currency")
    landed.add_argument("--duty-lines", type=int, default=1,
                        help="declaration lines for a flat duty (default 1)")
    landed.add_argument("--duty-base", choices=("goods", "cif"), help="value the duty rate applies to")
    landed.add_argument("--vat-pct", help="VAT, GST or sales tax rate, replaces the table")
    landed.add_argument("--vat-base", choices=("goods", "cif"),
                        help="value the tax applies to, before adding duty")
    landed.add_argument("--clearance-fee", help="carrier or broker fee, destination currency")
    fx_flag(landed)
    common(landed)
    landed.set_defaults(func=cmd_landed)

    terms = sub.add_parser("terms", help="glossary for reading Japanese listings")
    terms.add_argument("--find", help="a Japanese word, a reading or an English word")
    terms.add_argument("--group", help="one group of terms")
    common(terms, network=False)
    terms.set_defaults(func=cmd_terms)
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = None
    try:
        args = parser.parse_args(argv)
        if not getattr(args, "func", None):
            parser.print_help()
            raise ToolError("No command given. Commands: card, set, sets, landed, terms.")
        return args.func(args)
    except ToolError as error:
        if getattr(args, "json", False):
            print(json.dumps({"tool": TOOL, "command": args.command, "error": str(error),
                              "blocked": isinstance(error, Blocked),   # refused by the shop (exit 3)
                              "network_blocked": isinstance(error, NoNetwork),  # the sandbox or the network (exit 5)
                              "kind": type(error).__name__, "exit_code": error.exit_code},
                             ensure_ascii=False, indent=2))
        else:
            print("STOP: %s" % error, file=sys.stderr)
        return error.exit_code
    except Exception as error:      # a bug: still one plain line, never a traceback
        print("STOP: internal error in japan.py (%s: %s). No price was produced."
              % (type(error).__name__, error), file=sys.stderr)
        return EXIT_STOP


if __name__ == "__main__":
    sys.exit(main())
