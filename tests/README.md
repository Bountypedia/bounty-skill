# Tests

The tests are offline. They never touch the network: each tool is run against small fixtures cut from real responses, stored in `tests/fixtures/<tool>/`. Every fixture folder has an `ABOUT.txt` that says where the files came from and when.

## Run everything

From the root of the pack (the folder that contains `skills/` and `tests/`):

```bash
python -m unittest discover -s tests -v
```

On systems where the interpreter is named `python3`:

```bash
python3 -m unittest discover -s tests -v
```

Nothing to install. The tools and the tests use the Python standard library only, Python 3.8 or later.

## Run the tests of one tool

```bash
python -m unittest discover -s tests -p "test_<tool>.py" -v
```

Replace `<tool>` with the name of the test file without its prefix, as listed in the `tests/` folder.

## What the tests expect

- The card index at `skills/bounty/data/cards-index.json`. To use another copy, set `BOUNTY_DATA_DIR` to the folder that holds it.
- No network. The tools are called in offline mode or with fixture files, and a test that tried to open a connection would be a bug.
- No writes outside a temporary folder. Tests that need a cache point `BOUNTY_CACHE` at a temporary directory.

## Layout

```
tests/
  README.md
  test_<tool>.py            one file per tool
  fixtures/<tool>/          small real responses, under 40 KB each
  fixtures/<tool>/ABOUT.txt source and date of each fixture
```

`test_pack.py` checks the pack itself: the five skill folders, their frontmatter, the commands quoted in the skill files, the plugin manifests. The four skills in `upcoming/` are methods with no script: they have no test file and they do not ship yet.

## When a test fails

Read the first failing assertion. A fixture is a frozen copy of a source on the day named in its `ABOUT.txt`: if a tool was changed to follow a new layout of a source, refresh the fixture from a new real response and update the date. Do not edit a fixture by hand to make a test pass.
