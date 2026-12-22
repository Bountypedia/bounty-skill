# Contributing

Thank you for helping. The most useful contribution is a report of a wrong card, a wrong price or a dead link: open an issue with what you asked, what the skill printed and where you saw the right answer.

## Run the tests

From the root of the pack, with Python 3.8 or newer:

```
python3 -B -m unittest discover -s tests
```

The tests run offline, on small samples cut from real responses (`tests/fixtures/`, each folder says where its files come from). They pass on Windows, macOS and Linux.

## Rules for code

- Standard library only. No package to install, no API key.
- Python 3.8 syntax: no `match`, no `X | Y` types, no f-strings (the pack uses `.format`).
- A tool finds its data from its own path, never from the current folder, and never writes inside the skill folder.
- A tool never ends in a traceback: one plain line and an exit code. The three network tools share one contract: 0 done, 2 refused input, 3 the site refused, 4 offline and not in the cache, 5 the network or the sandbox blocks a host.
- No test opens a connection.
- Every new rule comes with the test that fails without it.

## Rules for numbers

- Every number carries its market, its kind (a sale average, a trend, an asking price), its currency and the date of its data.
- A bare card number never gets one price: a price belongs to one printing, in one language, raw or at one grade.
- An asking price is never shown as a sale. Nothing is invented, rounded or taken from memory.
- No tool opens, fetches or drives a marketplace, shop or grader page. Nothing is bought, bid on, offered or listed.

## Rules for the skill texts

- Plain English, short sentences, no em dash.
- Commands on one line, each script called by its full path from the folder of its SKILL.md.
- A change to a SKILL.md is tested the way the skill is used: fresh agents receive real requests and graders compare their replies with the tool output. A change with no such test is not merged.

## Data

Card facts come from the Bountypedia card index; prices from the public files of tcgcsv.com (TCGplayer data) and Cardmarket, and from the European Central Bank. Respect each source: one request a day at most, an identifiable user agent, a stop when a site says no.
