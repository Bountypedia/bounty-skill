#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_zips.py - one ZIP archive per skill, for the chat applications.

Part of "The Bounty skills" by Bountypedia (https://bountypedia.com), an
unofficial open-source pack for the ONE PIECE CARD GAME.

The Claude apps and the Gemini app take one archive per skill, uploaded by
hand. Each archive holds one top folder named like the skill, with SKILL.md
directly inside it:

    bounty.zip
      bounty/SKILL.md
      bounty/scripts/...

Every folder of skills/ that holds a SKILL.md gets dist/<name>.zip. The
archives are reproducible: entries sorted by path, a fixed timestamp
(1980-01-01 00:00:00), fixed permissions (0644), deflate at level 9 and
forward slashes. Two builds of the same files give the same bytes.

Before anything is written, every skill is checked: the frontmatter name
equals the folder name, the description is 1,024 characters or fewer, no
file is over 8 MB and no path holds a character outside ASCII. The first
failed check stops the build with one line, and nothing is written.

Usage (from anywhere):
    python tools/build_zips.py                  build every skill into dist/
    python tools/build_zips.py --skill bounty   build one skill (repeatable)
    python tools/build_zips.py --out <folder>   write somewhere else
    python tools/build_zips.py --check          run the checks, write nothing

Python 3.8+, standard library only. Opens no connection.
"""
from __future__ import print_function

import argparse
import hashlib
import io
import os
import re
import sys
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
DEFAULT_OUT = ROOT / "dist"

FIXED_DATE = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644            # regular file, rw-r--r--
MAX_DESCRIPTION = 1024           # characters
MAX_FILE_BYTES = 8 * 1024 * 1024  # 8 MB
SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {".DS_Store", "Thumbs.db"}
SKIP_SUFFIXES = (".pyc",)

EXIT_OK = 0
EXIT_CHECK = 1   # a check failed or the request names an unknown skill
EXIT_ERROR = 2   # the archive could not be written


class BuildError(Exception):
    """A problem that stops the build. The message is one plain line."""


# --------------------------------------------------------------------------
# Frontmatter
# --------------------------------------------------------------------------

_KEY = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):[ \t]*(.*)$")


def _unquote(value):
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return re.sub(r"\\(.)", r"\1", value[1:-1])
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def read_frontmatter(skill_md):
    """Top-level keys of the YAML frontmatter of a SKILL.md, as text.

    Handles plain, quoted, folded (>) and literal (|) values, which is all a
    SKILL.md uses. Raises BuildError when the frontmatter is missing.
    """
    try:
        text = skill_md.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise BuildError("{0} is not UTF-8 text.".format(skill_md.parent.name + "/SKILL.md"))
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        raise BuildError("{0}/SKILL.md does not start with a --- frontmatter block.".format(
            skill_md.parent.name))
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        raise BuildError("{0}/SKILL.md has no closing --- after its frontmatter.".format(
            skill_md.parent.name))
    keys = {}
    current, style, parts = None, None, []

    def close():
        if current is None:
            return
        if style == "|":
            keys[current] = "\n".join(parts).strip("\n")
        elif style == ">":
            keys[current] = " ".join(p for p in parts if p).strip()
        else:
            keys[current] = _unquote(" ".join(p for p in parts if p).strip())

    for line in lines[1:end]:
        match = _KEY.match(line)
        if match and not line[0].isspace():
            close()
            current = match.group(1)
            value = match.group(2).strip()
            if value[:1] in (">", "|"):
                style, parts = value[0], []
            else:
                style, parts = None, [value]
        elif current is not None and (line.startswith(" ") or line.startswith("\t") or not line.strip()):
            parts.append(line.strip())
    close()
    return keys


# --------------------------------------------------------------------------
# Files of a skill
# --------------------------------------------------------------------------

def find_skills(skills_dir):
    """Names of the folders of skills_dir that hold a SKILL.md, sorted."""
    skills_dir = Path(skills_dir)
    if not skills_dir.is_dir():
        raise BuildError("No skills folder at {0}.".format(skills_dir))
    return sorted(p.name for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())


def skill_files(skill_dir):
    """(archive path, file path) for every file the archive takes, sorted by archive path."""
    skill_dir = Path(skill_dir)
    name = skill_dir.name
    found = []
    for folder, dirs, files in os.walk(str(skill_dir)):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        rel_folder = os.path.relpath(folder, str(skill_dir))
        for filename in files:
            if filename in SKIP_FILES or filename.endswith(SKIP_SUFFIXES):
                continue
            path = Path(folder) / filename
            if not path.is_file():
                continue
            parts = [name] if rel_folder == "." else [name] + rel_folder.replace("\\", "/").split("/")
            found.append(("/".join(parts + [filename]), path))
    found.sort(key=lambda item: item[0])
    return found


def check_skill(skill_dir):
    """Run every check on one skill. Returns its file list. Raises BuildError."""
    skill_dir = Path(skill_dir)
    name = skill_dir.name
    if not (skill_dir / "SKILL.md").is_file():
        raise BuildError("{0} has no SKILL.md.".format(name))
    keys = read_frontmatter(skill_dir / "SKILL.md")
    if keys.get("name", "") != name:
        raise BuildError('{0}/SKILL.md: the frontmatter name is "{1}", it must be "{0}".'.format(
            name, keys.get("name", "")))
    description = keys.get("description", "")
    if not description:
        raise BuildError("{0}/SKILL.md has no description.".format(name))
    if len(description) > MAX_DESCRIPTION:
        raise BuildError("{0}/SKILL.md: the description has {1} characters, the limit is {2}.".format(
            name, len(description), MAX_DESCRIPTION))
    files = skill_files(skill_dir)
    for arcname, path in files:
        try:
            arcname.encode("ascii")
        except UnicodeEncodeError:
            raise BuildError("{0}: this path holds a character outside ASCII.".format(
                arcname.encode("ascii", "replace").decode("ascii")))
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise BuildError("{0}: {1:,} bytes, the limit is {2:,} bytes (8 MB).".format(
                arcname, size, MAX_FILE_BYTES))
    return files


# --------------------------------------------------------------------------
# Archive
# --------------------------------------------------------------------------

def archive_bytes(files):
    """The bytes of a reproducible ZIP archive of (archive path, file path) pairs."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for arcname, path in files:
            info = zipfile.ZipInfo(arcname, date_time=FIXED_DATE)
            info.create_system = 3          # Unix, the same on every machine
            info.external_attr = FILE_MODE << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(str(path), "rb") as handle:
                data = handle.read()
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buffer.getvalue()


def write_file(target, data):
    """Write through a temporary file, so a half-written archive never stays."""
    temporary = target.with_name(target.name + ".tmp")
    try:
        with open(str(temporary), "wb") as handle:
            handle.write(data)
        os.replace(str(temporary), str(target))
    except OSError as exc:
        try:
            os.remove(str(temporary))
        except OSError:
            pass
        raise OSError("Cannot write {0}: {1}".format(target, exc.strerror or exc))


def build(skills_dir=None, out_dir=None, names=None, check_only=False, echo=print):
    """Check the skills, then write one archive per skill.

    Returns a list of dicts (name, files, bytes, sha256, path). Every skill
    is checked before the first archive is written. Raises BuildError when a
    check fails and OSError when an archive cannot be written.
    """
    skills_dir = Path(skills_dir) if skills_dir else SKILLS_DIR
    out_dir = Path(out_dir) if out_dir else DEFAULT_OUT
    available = find_skills(skills_dir)
    if names:
        wanted = []
        for name in names:
            if name not in available:
                raise BuildError('No skill "{0}" in {1}. Skills: {2}.'.format(
                    name, skills_dir, ", ".join(available) or "none"))
            if name not in wanted:
                wanted.append(name)
        wanted.sort()
    else:
        wanted = available
    if not wanted:
        raise BuildError("No folder of {0} holds a SKILL.md.".format(skills_dir))

    checked = [(name, check_skill(skills_dir / name)) for name in wanted]
    results = []
    if check_only:
        for name, files in checked:
            echo("{0}: checks passed, {1} files".format(name, len(files)))
        echo("Checks passed for {0} skills. Nothing written.".format(len(checked)))
        return results

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise OSError("Cannot create {0}: {1}".format(out_dir, exc.strerror or exc))
    for name, files in checked:
        data = archive_bytes(files)
        target = out_dir / (name + ".zip")
        write_file(target, data)
        digest = hashlib.sha256(data).hexdigest()
        results.append({"name": name, "files": len(files), "bytes": len(data),
                        "sha256": digest, "path": str(target)})
        echo("{0}.zip  {1} files  {2:,} bytes  sha256 {3}".format(name, len(files), len(data), digest))
    echo("Written to {0}".format(out_dir))
    return results


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(
        prog="build_zips.py",
        description="Write one ZIP archive per skill for the Claude apps and the Gemini app.")
    parser.add_argument("--out", metavar="FOLDER",
                        help="where to write the archives (default: dist under the pack root)")
    parser.add_argument("--skill", action="append", metavar="NAME",
                        help="build only this skill (repeatable)")
    parser.add_argument("--check", action="store_true",
                        help="run the checks and write nothing")
    return parser


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    out_dir = Path(args.out).resolve() if args.out else DEFAULT_OUT
    try:
        build(SKILLS_DIR, out_dir, args.skill, args.check)
    except BuildError as exc:
        print("build_zips: {0}".format(exc), file=sys.stderr)
        return EXIT_CHECK
    except OSError as exc:
        print("build_zips: {0}".format(exc), file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        print("build_zips: stopped.", file=sys.stderr)
        return EXIT_ERROR
    except Exception as exc:  # never end in a traceback
        print("build_zips: unexpected error: {0}: {1}".format(type(exc).__name__, exc), file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
