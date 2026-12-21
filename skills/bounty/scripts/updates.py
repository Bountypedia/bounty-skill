#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""updates.py: tells the user, at most once a day, that a newer version of the pack exists.

What it does:
  - at most one request a day, to one fixed address on bountypedia.com
  - one HTTPS GET, timeout 3 seconds, no retry, no redirect to another host,
    at most 2,048 bytes read
  - sends nothing but the User-Agent header: no query string, no identifier,
    no card, no cookie
  - reads only the "version" field of the answer, and only when it is a version
    written as digits and dots; every other byte is thrown away
  - the line it prints is made of fixed words of this file plus that version
  - turned off by the environment variable BOUNTY_UPDATE_CHECK=0 (or off, no, false)

cardid.py and links.py never call this file: they open no connection.

Commands:
  python updates.py            shows the version of this copy, the last check and what the check sends
  python updates.py --check    checks now and prints the result

Standard library only. Python 3.8+. Unofficial fan-made tool.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

PACK_VERSION = "2026.12.21"
URL = "https://bountypedia.com/skill/version.json"
USER_AGENT = "bounty-skill/{} (+https://bountypedia.com)".format(PACK_VERSION)
TIMEOUT = 3  # seconds
MAX_BYTES = 2048
STATE_FILE = "update-check.json"
ENV_SWITCH = "BOUNTY_UPDATE_CHECK"
OFF_VALUES = ("0", "off", "no", "false")

# \Z and not $: "$" would also accept a version followed by a newline.
VERSION_RE = re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}(\.\d{1,3})?\Z", re.ASCII)
DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}\Z", re.ASCII)

TEXT = (
    "version {latest} of the Bounty skills is out (this copy: {current}). "
    "Prices are read fresh every day in any version; an update brings the newer card list, "
    "fee tables and methods. To update: see Updates in the README of the pack. "
    "To stop this check: set BOUNTY_UPDATE_CHECK=0."
)

SENDS = (
    "One HTTPS GET to {url}, at most once a day (UTC), timeout {timeout} s, no retry, "
    "no redirect to another host, at most {max_bytes} bytes read. "
    "Header sent: User-Agent: {ua}. No query string, no identifier, no card, no cookie. "
    "Only the version field of the answer is read."
)


# --------------------------------------------------------------------------
# small checks
# --------------------------------------------------------------------------
def valid_version(value):
    """The version as a string when it has the expected form, else None."""
    if isinstance(value, str) and VERSION_RE.match(value):
        return value
    return None


def version_tuple(value):
    return tuple(int(part) for part in value.split("."))


def is_newer(latest, current=PACK_VERSION):
    return version_tuple(latest) > version_tuple(current)


def turned_off(environ=None):
    env = os.environ if environ is None else environ
    value = env.get(ENV_SWITCH)
    if value is None:
        return False
    return str(value).strip().lower() in OFF_VALUES


def day_string(today=None):
    """A UTC day as YYYY-MM-DD. today may be a date, a datetime or that string."""
    if today is None:
        return dt.datetime.now(dt.timezone.utc).date().isoformat()
    if isinstance(today, dt.datetime):
        if today.tzinfo is not None:
            today = today.astimezone(dt.timezone.utc)
        return today.date().isoformat()
    if isinstance(today, dt.date):
        return today.isoformat()
    text = str(today).strip()
    if not DAY_RE.match(text):
        raise ValueError("not a day: {}".format(text))
    dt.date(*[int(part) for part in text.split("-")])  # raises on a day that does not exist
    return text


def message(latest):
    """The line shown to the user. latest must already be a valid version."""
    return TEXT.format(latest=latest, current=PACK_VERSION)


# --------------------------------------------------------------------------
# state
# --------------------------------------------------------------------------
def state_path(state_dir):
    return Path(state_dir) / STATE_FILE


def read_state(state_dir):
    """The saved state, with every field checked again. A missing or broken file gives an empty state."""
    state = {"last_check": None, "latest_version": None, "last_told": None}
    try:
        with open(str(state_path(state_dir)), "r", encoding="utf-8") as f:
            raw = json.loads(f.read(MAX_BYTES * 4))
    except Exception:
        return state
    if not isinstance(raw, dict):
        return state
    for key in ("last_check", "last_told"):
        value = raw.get(key)
        if isinstance(value, str) and DAY_RE.match(value):
            state[key] = value
    state["latest_version"] = valid_version(raw.get("latest_version"))
    return state


def write_state(state_dir, state):
    """Writes the state. True when it is on disk, False otherwise. Never raises."""
    try:
        folder = Path(state_dir)
        folder.mkdir(parents=True, exist_ok=True)
        path = state_path(state_dir)
        tmp = path.with_name(path.name + ".tmp")
        data = {
            "last_check": state.get("last_check"),
            "latest_version": state.get("latest_version"),
            "last_told": state.get("last_told"),
        }
        with open(str(tmp), "w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=1, sort_keys=True))
            f.write("\n")
        os.replace(str(tmp), str(path))
        return True
    except Exception:
        return False


# --------------------------------------------------------------------------
# the request
# --------------------------------------------------------------------------
class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to HTTPS on the same host, at most twice."""

    max_redirections = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = urlparse(req.full_url)
        new = urlparse(newurl)
        if new.scheme != "https" or (new.hostname or "").lower() != (old.hostname or "").lower():
            return None  # urllib then raises an HTTPError, which the caller treats as a failed check
        return urllib.request.HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def default_fetch(url, headers, timeout, max_bytes):
    """One GET, no retry. Returns at most max_bytes bytes. Raises on any failure."""
    if urlparse(url).scheme != "https":
        raise ValueError("the update address must be HTTPS")
    req = urllib.request.Request(url, headers=dict(headers), method="GET")
    opener = urllib.request.build_opener(SameHostRedirect())
    with opener.open(req, timeout=timeout) as resp:
        return resp.read(max_bytes)


def parse_answer(body):
    """The valid version held by the answer, or None. Every other byte is thrown away."""
    if not isinstance(body, (bytes, bytearray)):
        return None
    try:
        obj = json.loads(bytes(body[:MAX_BYTES]).decode("utf-8"))
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    return valid_version(obj.get("version"))


def request_latest(fetch=None):
    """Makes the one request. The valid version read, or None on any failure."""
    fetch = default_fetch if fetch is None else fetch
    try:
        body = fetch(URL, {"User-Agent": USER_AGENT}, TIMEOUT, MAX_BYTES)
    except Exception:
        return None
    return parse_answer(body)


# --------------------------------------------------------------------------
# the check
# --------------------------------------------------------------------------
def run_check(state_dir, today=None, environ=None, fetch=None, force=False):
    """The whole check. Returns a dict: status, latest, text.

    status is one of: off, no-state, checked, failed, skipped.
    force=True makes the request even when a check was made today (the --check command).
    """
    result = {"status": "off", "latest": None, "text": None}
    if turned_off(environ):
        return result
    day = day_string(today)
    state = read_state(state_dir)
    if force or state["last_check"] != day:
        state["last_check"] = day
        if not write_state(state_dir, state):
            result["status"] = "no-state"
            return result
        latest = request_latest(fetch)
        if latest is None:
            result["status"] = "failed"
        else:
            result["status"] = "checked"
            state["latest_version"] = latest
            write_state(state_dir, state)
    else:
        result["status"] = "skipped"
    latest = state["latest_version"]
    result["latest"] = latest
    if latest and is_newer(latest) and (force or state["last_told"] != day):
        state["last_told"] = day
        if write_state(state_dir, state):
            result["text"] = message(latest)
    return result


def notice(state_dir, today=None, environ=None, fetch=None):
    """The line to print when a newer version exists, else None. Never raises."""
    try:
        if state_dir is None:
            return None
        return run_check(state_dir, today=today, environ=environ, fetch=fetch)["text"]
    except Exception:
        return None


# --------------------------------------------------------------------------
# command line
# --------------------------------------------------------------------------
def _temp_price_dir():
    """<temp folder>/bounty-skill/price, as prices.py builds it: None when there is no temp
    folder, when the temp folder Python offers is the current folder (the user's project), or
    when, on a system with user ids, another user owns <temp>/bounty-skill."""
    try:
        temp = Path(tempfile.gettempdir())
        if temp.resolve() == Path.cwd().resolve():
            return None
    except Exception:
        return None
    base = temp / "bounty-skill"
    getuid = getattr(os, "getuid", None)
    if getuid is not None:
        try:
            if os.stat(str(base)).st_uid != getuid():
                return None
        except FileNotFoundError:
            pass
        except OSError:
            return None
    return base / "price"


def _can_write(folder):
    """True when the folder could be written: it is a folder this user may write, or the
    nearest folder above it that exists is one. Nothing is created."""
    path = Path(folder)
    try:
        while not path.exists():
            if path.parent == path:
                return False
            path = path.parent
        return path.is_dir() and os.access(str(path), os.W_OK)
    except Exception:
        return False


def default_state_dir(environ=None):
    """The folder of the price cache that prices.py reads, found the way prices.py finds it.

    BOUNTY_CACHE/price (the one under the temp folder when BOUNTY_CACHE cannot be written); else
    ~/.cache/bounty-skill/price, or the copy under the temp folder when only that one exists; with
    no home folder, the one under the temp folder. bounty.py passes the
    same folder to notice(), so this command shows the state that bounty.py wrote. None when no
    folder is known."""
    env = os.environ if environ is None else environ
    base = env.get("BOUNTY_CACHE")
    if base:
        named = Path(base) / "price"
        if _can_write(named):
            return named
        return _temp_price_dir() or named  # prices.py saves in the temp folder in its place
    try:
        home = Path.home()
    except Exception:
        home = None
    fallback = _temp_price_dir()
    if home is None:
        return fallback
    preferred = home / ".cache" / "bounty-skill" / "price"
    try:
        if not preferred.is_dir() and fallback is not None and fallback.is_dir():
            return fallback
    except OSError:
        pass
    return preferred


def describe(state_dir, environ=None):
    lines = ["Bounty skills update check", "  this copy: {}".format(PACK_VERSION)]
    if state_dir is None:
        lines.append("  state: no folder found (set BOUNTY_CACHE to a folder this agent can write)")
        state = {"last_check": None, "latest_version": None, "last_told": None}
    else:
        lines.append("  state file: {}".format(state_path(state_dir)))
        state = read_state(state_dir)
    lines.append("  last check: {}".format(state["last_check"] + " (UTC day)" if state["last_check"] else "never"))
    lines.append("  latest version known: {}".format(state["latest_version"] or "none yet"))
    if turned_off(environ):
        lines.append("  check: off ({} is set to turn it off)".format(ENV_SWITCH))
    else:
        lines.append("  check: on (to stop it: set {}=0)".format(ENV_SWITCH))
    lines.append("  what the check sends: " + SENDS.format(url=URL, timeout=TIMEOUT, max_bytes=MAX_BYTES, ua=USER_AGENT))
    return "\n".join(lines)


def check_now(state_dir, environ=None, fetch=None):
    if turned_off(environ):
        return "The check is turned off by {}. Nothing was sent.".format(ENV_SWITCH)
    if state_dir is None:
        return "No folder to keep the day of the check. Nothing was sent. Set BOUNTY_CACHE to a folder this agent can write."
    res = run_check(state_dir, environ=environ, fetch=fetch, force=True)
    if res["status"] == "no-state":
        return "The state file could not be written in {}. Nothing was sent.".format(state_dir)
    if res["text"]:
        return res["text"]
    if res["status"] == "failed":
        head = "No usable answer from {} today.".format(URL)
    else:
        head = "Checked {}.".format(URL)
    if res["latest"]:
        return "{} Latest version known: {}. This copy: {}. Nothing to update.".format(head, res["latest"], PACK_VERSION)
    return "{} No version known yet. This copy: {}.".format(head, PACK_VERSION)


def run(argv=None, environ=None, fetch=None):
    parser = argparse.ArgumentParser(prog="updates.py", description="Update check of the Bounty skills.")
    parser.add_argument("--check", action="store_true", help="check now and print the result")
    parser.add_argument("--state-dir", default=None, help="folder of the state file (default: the price cache folder)")
    args = parser.parse_args(argv)
    state_dir = Path(args.state_dir) if args.state_dir else default_state_dir(environ)
    if args.check:
        return check_now(state_dir, environ=environ, fetch=fetch)
    return describe(state_dir, environ=environ)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        text = run(argv)
    except SystemExit as e:  # argparse: usage error or --help
        return e.code if isinstance(e.code, int) else 2
    except Exception as e:
        print("STOP: the update check failed ({}).".format(type(e).__name__), file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
