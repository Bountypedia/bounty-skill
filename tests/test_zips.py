# -*- coding: utf-8 -*-
"""Offline checks of tools/build_zips.py, the packer for the chat applications.

Every build goes to a temporary folder. The skills are first copied to a
temporary folder too, so the tests never write inside skills/.

Run from the repo root:
    python -B -m unittest tests.test_zips -v
"""
import contextlib
import hashlib
import importlib.util
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True  # keep the skill folders clean

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "build_zips.py"
SKILLS = ROOT / "skills"

_spec = importlib.util.spec_from_file_location("bounty_build_zips", str(TOOL))
Z = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Z)

GOOD_SKILL = (
    "---\n"
    "name: {name}\n"
    "description: >-\n"
    "  A test skill for One Piece Card Game cards. It does nothing and\n"
    "  only checks the packer.\n"
    "---\n"
    "\n"
    "# Test\n"
)


def quiet_build(*args, **kwargs):
    lines = []
    kwargs.setdefault("echo", lines.append)
    return Z.build(*args, **kwargs), lines


def raw_member(path, info):
    """The compressed bytes of one entry, read from its local header."""
    with open(str(path), "rb") as handle:
        handle.seek(info.header_offset)
        header = handle.read(30)
        name_len = int.from_bytes(header[26:28], "little")
        extra_len = int.from_bytes(header[28:30], "little")
        handle.seek(info.header_offset + 30 + name_len + extra_len)
        return handle.read(info.compress_size)


def zip_names(path):
    with zipfile.ZipFile(str(path)) as archive:
        return archive.namelist()


class ZipCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bounty-zips-"))
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.skills = self.tmp / "skills"
        self.out = self.tmp / "out"

    def copy_real_skills(self):
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
        shutil.copytree(str(SKILLS), str(self.skills), ignore=ignore)

    def make_skill(self, name, skill_md=None):
        folder = self.skills / name
        (folder / "scripts").mkdir(parents=True)
        text = GOOD_SKILL.format(name=name) if skill_md is None else skill_md
        (folder / "SKILL.md").write_text(text, encoding="utf-8")
        (folder / "scripts" / "tool.py").write_text("print('ok')\n", encoding="utf-8")
        return folder


class RealSkills(ZipCase):
    """The five skills of the pack, built from a copy."""

    def setUp(self):
        super(RealSkills, self).setUp()
        self.copy_real_skills()
        self.results, self.lines = quiet_build(self.skills, self.out)
        self.names = Z.find_skills(self.skills)

    def test_one_archive_per_skill(self):
        self.assertTrue(self.names)
        written = sorted(p.name for p in self.out.iterdir())
        self.assertEqual(written, sorted(name + ".zip" for name in self.names))
        self.assertEqual([r["name"] for r in self.results], self.names)

    def test_one_top_folder_named_like_the_skill(self):
        for name in self.names:
            names = zip_names(self.out / (name + ".zip"))
            self.assertIn(name + "/SKILL.md", names, name)
            for entry in names:
                self.assertTrue(entry.startswith(name + "/"), entry)
                self.assertNotIn("\\", entry)
                self.assertFalse(entry.endswith("/"), entry)

    def test_every_file_of_the_skill_is_inside_with_its_bytes(self):
        for name in self.names:
            folder = self.skills / name
            on_disk = sorted(
                name + "/" + p.relative_to(folder).as_posix()
                for p in folder.rglob("*") if p.is_file())
            with zipfile.ZipFile(str(self.out / (name + ".zip"))) as archive:
                self.assertEqual(sorted(archive.namelist()), on_disk, name)
                self.assertIsNone(archive.testzip())
                for entry in archive.namelist():
                    real = folder / entry.split("/", 1)[1]
                    self.assertEqual(archive.read(entry), real.read_bytes(), entry)

    def test_entries_are_fixed_and_sorted(self):
        for name in self.names:
            with zipfile.ZipFile(str(self.out / (name + ".zip"))) as archive:
                infos = archive.infolist()
                self.assertEqual([i.filename for i in infos], sorted(i.filename for i in infos))
                for info in infos:
                    self.assertEqual(info.date_time, (1980, 1, 1, 0, 0, 0), info.filename)
                    self.assertEqual(info.external_attr >> 16, 0o100644, info.filename)
                    self.assertEqual(info.create_system, 3, info.filename)
                    self.assertEqual(info.compress_type, zipfile.ZIP_DEFLATED, info.filename)

    def test_every_entry_is_deflated_at_level_9(self):
        for name in self.names:
            path = self.out / (name + ".zip")
            with zipfile.ZipFile(str(path)) as archive:
                for info in archive.infolist():
                    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
                    expected = packer.compress(archive.read(info.filename)) + packer.flush()
                    self.assertEqual(raw_member(path, info), expected, info.filename)

    def test_bounty_holds_its_card_list_and_its_scripts(self):
        names = zip_names(self.out / "bounty.zip")
        for entry in ("bounty/SKILL.md", "bounty/data/cards-index.json",
                      "bounty/scripts/cardid.py", "bounty/scripts/prices.py",
                      "bounty/scripts/links.py"):
            self.assertIn(entry, names)
        self.assertTrue(any(n.startswith("bounty/references/") for n in names))

    def test_one_line_per_archive_and_the_folder_last(self):
        self.assertEqual(len(self.lines), len(self.names) + 1)
        for line, result in zip(self.lines, self.results):
            data = (self.out / (result["name"] + ".zip")).read_bytes()
            self.assertTrue(line.startswith(result["name"] + ".zip "), line)
            self.assertIn("{0} files".format(result["files"]), line)
            self.assertIn("{0:,} bytes".format(len(data)), line)
            self.assertIn(hashlib.sha256(data).hexdigest(), line)
        self.assertEqual(self.lines[-1], "Written to {0}".format(self.out))

    def test_two_builds_give_the_same_bytes(self):
        second = self.tmp / "second"
        # A new modification time must not change the archive.
        os.utime(str(self.skills / "bounty" / "SKILL.md"), (1700000000, 1700000000))
        quiet_build(self.skills, second)
        for name in self.names:
            first_bytes = (self.out / (name + ".zip")).read_bytes()
            second_bytes = (second / (name + ".zip")).read_bytes()
            self.assertEqual(first_bytes, second_bytes, name)

    def test_one_skill_only(self):
        other = self.tmp / "one"
        results, _ = quiet_build(self.skills, other, names=["bounty-net", "bounty-net"])
        self.assertEqual([r["name"] for r in results], ["bounty-net"])
        self.assertEqual([p.name for p in other.iterdir()], ["bounty-net.zip"])


class Exclusions(ZipCase):
    def test_caches_and_system_files_stay_out(self):
        folder = self.make_skill("demo")
        (folder / "scripts" / "__pycache__").mkdir()
        (folder / "scripts" / "__pycache__" / "tool.cpython-38.pyc").write_bytes(b"\x00")
        (folder / "scripts" / "old.pyc").write_bytes(b"\x00")
        (folder / ".DS_Store").write_bytes(b"\x00")
        (folder / "scripts" / "Thumbs.db").write_bytes(b"\x00")
        (folder / "references").mkdir()
        (folder / "references" / "notes.md").write_text("notes\n", encoding="utf-8")
        quiet_build(self.skills, self.out)
        self.assertEqual(zip_names(self.out / "demo.zip"),
                         ["demo/SKILL.md", "demo/references/notes.md", "demo/scripts/tool.py"])

    def test_anything_inside_a_cache_folder_stays_out(self):
        folder = self.make_skill("demo")
        (folder / "__pycache__").mkdir()
        (folder / "__pycache__" / "notes.txt").write_text("not a .pyc\n", encoding="utf-8")
        quiet_build(self.skills, self.out)
        self.assertEqual(zip_names(self.out / "demo.zip"), ["demo/SKILL.md", "demo/scripts/tool.py"])

    def test_entries_are_sorted_whatever_the_order_on_disk(self):
        # Python sorts by code point: "C.txt" before "SKILL.md" before "a/x.txt" before "b.txt". A file
        # system lists them otherwise (case-insensitive, or files before folders), so this needs the sort.
        folder = self.make_skill("demo")
        (folder / "b.txt").write_text("b\n", encoding="utf-8")
        (folder / "C.txt").write_text("c\n", encoding="utf-8")
        (folder / "a").mkdir()
        (folder / "a" / "x.txt").write_text("x\n", encoding="utf-8")
        quiet_build(self.skills, self.out)
        self.assertEqual(zip_names(self.out / "demo.zip"),
                         ["demo/C.txt", "demo/SKILL.md", "demo/a/x.txt", "demo/b.txt", "demo/scripts/tool.py"])

    def test_a_failed_write_keeps_the_archive_already_there(self):
        self.make_skill("demo")
        self.out.mkdir()
        old = self.out / "demo.zip"
        old.write_bytes(b"the archive of yesterday")
        with mock.patch.object(Z.os, "replace", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(OSError):
                quiet_build(self.skills, self.out)
        self.assertEqual(old.read_bytes(), b"the archive of yesterday")
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["demo.zip"])

    def test_a_folder_without_skill_md_is_not_a_skill(self):
        self.make_skill("demo")
        (self.skills / "notes").mkdir()
        (self.skills / "notes" / "readme.txt").write_text("x\n", encoding="utf-8")
        results, _ = quiet_build(self.skills, self.out)
        self.assertEqual([r["name"] for r in results], ["demo"])


class Checks(ZipCase):
    def assert_stops(self, fragment):
        with self.assertRaises(Z.BuildError) as caught:
            quiet_build(self.skills, self.out)
        self.assertIn(fragment, str(caught.exception))
        self.assertNotIn("\n", str(caught.exception))
        self.assertFalse(self.out.exists(), "nothing is written when a check fails")

    def test_name_must_equal_the_folder(self):
        self.make_skill("demo", GOOD_SKILL.format(name="other"))
        self.assert_stops('the frontmatter name is "other"')

    def test_missing_frontmatter_stops(self):
        self.make_skill("demo", "# No frontmatter\n")
        self.assert_stops("frontmatter")

    def test_unclosed_frontmatter_stops(self):
        self.make_skill("demo", "---\nname: demo\ndescription: x\n")
        self.assert_stops("no closing ---")

    def test_missing_description_stops(self):
        self.make_skill("demo", "---\nname: demo\n---\n")
        self.assert_stops("no description")

    def test_long_description_stops(self):
        self.make_skill("demo", "---\nname: demo\ndescription: " + "a" * 1025 + "\n---\n")
        self.assert_stops("1025 characters")

    def test_description_of_1024_characters_passes(self):
        self.make_skill("demo", "---\nname: demo\ndescription: " + "a" * 1024 + "\n---\n")
        results, _ = quiet_build(self.skills, self.out)
        self.assertEqual(len(results), 1)

    def test_quoted_values_are_read_as_yaml(self):
        text = '---\nname: "demo"\ndescription: "Say \\"is this fake\\" here."\n---\n'
        self.make_skill("demo", text)
        keys = Z.read_frontmatter(self.skills / "demo" / "SKILL.md")
        self.assertEqual(keys["name"], "demo")
        self.assertEqual(keys["description"], 'Say "is this fake" here.')

    def test_big_file_stops(self):
        folder = self.make_skill("demo")
        with open(str(folder / "big.bin"), "wb") as handle:
            handle.truncate(8 * 1024 * 1024 + 1)
        self.assert_stops("demo/big.bin")

    def test_file_of_8_mb_passes(self):
        folder = self.make_skill("demo")
        with open(str(folder / "big.bin"), "wb") as handle:
            handle.truncate(8 * 1024 * 1024)
        self.assertEqual(len(Z.check_skill(folder)), 3)

    def test_non_ascii_path_stops(self):
        folder = self.make_skill("demo")
        (folder / "references").mkdir()
        (folder / "references" / u"r\u00e9sum\u00e9.md").write_text("x\n", encoding="utf-8")
        self.assert_stops("outside ASCII")

    def test_a_broken_skill_stops_the_others_too(self):
        self.make_skill("alpha")
        self.make_skill("beta", GOOD_SKILL.format(name="gamma"))
        self.assert_stops("beta/SKILL.md")

    def test_unknown_skill_stops(self):
        self.make_skill("demo")
        with self.assertRaises(Z.BuildError) as caught:
            quiet_build(self.skills, self.out, names=["nope"])
        self.assertIn('No skill "nope"', str(caught.exception))

    def test_check_only_writes_nothing(self):
        self.make_skill("demo")
        results, lines = quiet_build(self.skills, self.out, check_only=True)
        self.assertEqual(results, [])
        self.assertFalse(self.out.exists())
        self.assertEqual(lines[0], "demo: checks passed, 2 files")
        self.assertIn("Nothing written", lines[-1])


class CommandLine(ZipCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = Z.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_check_on_the_real_pack_passes_and_writes_nothing(self):
        code, out, err = self.run_main(["--check", "--out", str(self.out)])
        self.assertEqual(code, 0, err)
        self.assertIn("Nothing written", out)
        self.assertFalse(self.out.exists())

    def test_out_and_skill_options(self):
        code, out, err = self.run_main(["--out", str(self.out), "--skill", "bounty-grade",
                                        "--skill", "bounty-net"])
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()),
                         ["bounty-grade.zip", "bounty-net.zip"])
        self.assertEqual(out.strip().splitlines()[-1], "Written to {0}".format(self.out.resolve()))

    def test_unknown_skill_is_one_line_and_exit_1(self):
        code, out, err = self.run_main(["--out", str(self.out), "--skill", "nope"])
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertTrue(err.startswith("build_zips: "), err)
        self.assertNotIn("Traceback", err)
        self.assertFalse(self.out.exists())


class Gitignore(unittest.TestCase):
    def test_dist_is_ignored(self):
        lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn("dist/", [line.strip() for line in lines])


if __name__ == "__main__":
    unittest.main()
