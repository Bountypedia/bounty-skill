# Changelog

Dates are the dates of the data and of the checks. The newest entry is first.

## 2026-12-22, preview

- README: banner, a real reply as a picture (English and French), the results of the fresh-agent tests, translations in French, Spanish and Italian.
- `bounty.py --reply fr|es|it`: the Bountypedia page is now given in the language of the reply.
- Tests on every push, on Windows, macOS and Linux, from Python 3.8 (`.github/workflows/tests.yml`); a release builds the nine archives for the chat apps (`.github/workflows/release.yml`).
- CONTRIBUTING.md, SECURITY.md, issue forms for a wrong card, a wrong price or a dead link.

## 2026-12-21, version 2, local prototype (not published)

- **One command.** `skills/bounty/scripts/bounty.py` prints the whole reply block of the main skill: the card, the price, the cheapest listing, the links and the next question. The agent turns the user's words into flags (a flag only for a stated fact) and shows the block as it is printed. `bounty.py card`, `bounty.py name` and `bounty.py sealed` cover a code, a name and a sealed product. Sales the user brings back go in with `--sale` and `--currency`.
- **Update check.** `skills/bounty/scripts/updates.py`: once a day, one HTTPS GET to `https://bountypedia.com/skill/version.json`, 3 second timeout, no retry, no identifier, only the `version` field read. When a newer version exists, the block ends with one `UPDATE` line. Off with `BOUNTY_UPDATE_CHECK=0`, and never with `--offline`. See Updates in the README.
- **Nine skills.** `bounty-sealed`, `bounty-sell`, `bounty-promo` and `bounty-audit` moved from `upcoming/` into `skills/` and ship with the five others. They have no script of their own: they call the tools of the other skills by their full path.
- **Hardened for other agents.** The seven older tools (`cardid.py`, `prices.py`, `links.py`, `japan.py`, `costs.py`, `grade.py`, `fakecheck.py`) run by their full path from the user's folder, find their own data, work with no writable home folder (cache in `BOUNTY_CACHE`, else `~/.cache/bounty-skill`, else the temporary folder), print UTF-8, wait 10 seconds per host (`BOUNTY_TIMEOUT`), and end with an exit code from one list: 0 done, 2 input refused in one line (a `STOP:` line for `prices.py`, `japan.py` and `costs.py`), 3 the site refused, 4 offline and not in the cache, 5 the network or the sandbox blocks a host. `cardid.py` ends with 1 when no card carries the code, and `grade.py` and `fakecheck.py` with 1 on an unexpected failure.
- **Skill texts for any agent.** Each SKILL.md calls its scripts by full path from its own folder, says once which Python command to use, and names no slash command and no tool of one agent. Frontmatter keys: name, description, license, compatibility.
- **Archives for the chat apps.** `tools/build_zips.py` builds one archive per skill in `dist/`, each with one top folder named like the skill. The archives are reproducible: two builds of the same files give the same bytes.
- **README.** Install routes for Claude Code, Codex, Copilot, Gemini CLI, Antigravity, Cursor and the agents that read `~/.agents/skills`, and for the Claude, Gemini and ChatGPT apps; the update route of each.

## 2026-12-21, local prototype (not published)

- `bounty`: one skill for the three actions. Find the card (`cardid.py`), find the real price (`prices.py`, then the sold-listing searches of `links.py` and its `comps` calculator), find the cheapest listing (`links.py`).
- The links follow the language of the card: Japanese marketplaces for a Japanese card, TCGplayer for an English card.
- The card list ships inside the `bounty` skill (13,822 cards, generated 2026-12-21). The card tools say so when it is more than 30 days old.
- `bounty-japan`, `bounty-net`, `bounty-grade`, `bounty-check`: one tool each.
- Planned, one a week after launch: `bounty-sell`, `bounty-sealed`, `bounty-promo`, `bounty-audit`.
