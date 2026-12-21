# cardid.py: which exact card

Reference notes of the bounty skill, for deeper questions about the card list: how a code, a name or a listing title is matched to its versions. The reply to the user is still the block of `bounty.py` (`SKILL.md`); this note is never a second way to build it.

One card code can cover ten versions (base, parallels, reprints, event promos), and a price for the wrong one is wrong by a large factor. `cardid.py` reads the Bountypedia card list on disk, lists every version, and never picks one silently. It gives no price and opens no network connection. `bounty.py` uses it for part 1 of the block.

Unofficial fan project for the ONE PIECE CARD GAME. Not affiliated with Bandai, Shueisha or Toei Animation.

## The tool

`<skill>/scripts/cardid.py`, Python 3.8+, standard library only. `<skill>` is the folder that holds `SKILL.md`. Call the tool by its full path, in quotes, from the folder you are in. Use python3; if that command does not exist (usual on Windows), use python or py -3. Every command takes `--json` (machine output) and `--lang en|fr|es|it`: for this tool `--lang` is the language of the Bountypedia page links, never the language of the card.

```
python3 "<skill>/scripts/cardid.py" code OP05-119
python3 "<skill>/scripts/cardid.py" code "c a2"
python3 "<skill>/scripts/cardid.py" code OP05-119 --set op-05
python3 "<skill>/scripts/cardid.py" code OP05-119_p2
python3 "<skill>/scripts/cardid.py" code 11 --line carddass-masters
python3 "<skill>/scripts/cardid.py" search shanks --era modern
python3 "<skill>/scripts/cardid.py" search "ゾロ" --line hyper-battle --limit 5
python3 "<skill>/scripts/cardid.py" parse "One Piece OP05-119 Luffy SEC Manga Alt Art PSA 10 Japanese"
python3 "<skill>/scripts/cardid.py" parse --file listing.txt
python3 "<skill>/scripts/cardid.py" set optcg/op-05
python3 "<skill>/scripts/cardid.py" set hyper-battle
python3 "<skill>/scripts/cardid.py" stats --lines
```

A listing text written by the user goes into a file first (`listing.txt` above), then `parse --file`: never through a pipe or a redirect.

| Command | What it does |
| --- | --- |
| `code <code>` | Tolerant lookup. Case, spaces, dashes, dots and underscores do not count: `OP05-119`, `op05119`, `OP-05-119`, `C-A2`, `CA2`, `c a2`. Lists every version grouped by set, marks the BASE, shows rarity, date, distribution text for promos, the card it reprints and the page address. With more than one version it prints a `Pick a version` line, then the rule on pages. `<code>_pN` selects one version. Options: `--era`, `--line`, `--set`. |
| `search <text>` | Name, Japanese name or title. Every word must match, case and accents ignored. Exact names first, modern listed before vintage. One row per card with its number of versions. Options: `--era`, `--line`, `--limit`, `--all-versions`. |
| `parse "<text>"` or `parse --file <path>` | Reads a messy listing title in English or Japanese: card codes, language words, grade words, version words, set and collection names. Returns ranked candidates, a confidence note and the list of what is still unknown. |
| `set <line>/<set>` | Lists a set with its count by rarity. With a line only (`hyper-battle`), lists its sets. |
| `stats` | What the card list holds and its date. |

Exit code 0 = found, 1 = nothing found, 2 = wrong usage or missing card list.

Real output, 21 December 2026 (the middle of the second command is cut):

```
$ python3 "<skill>/scripts/cardid.py" code "c a2"
C-A2 | Zoro (ゾロ)
1 version in 1 set.

[vintage] Carddass Hyper Battle (Bandai) > Promotional Cards (hyper-battle/promos, promo)
  [1] c-a2 | Promo | BASE
      Distribution: Included inside the Piece 2 DVD & Video Release
      https://bountypedia.com/en/one-piece/vintage/hyper-battle/promos/c-a2/

One card carries this code in the index. Confirm name, art and language with the user before any price.
Data: Bountypedia card index (https://bountypedia.com), generated 2026-12-21, 13822 cards. Modern cards are the Japanese release.

$ python3 "<skill>/scripts/cardid.py" code OP05-119
OP05-119 | Monkey.D.Luffy (モンキー・D・ルフィ) | Character | Purple
10 versions in 5 sets.

[modern] One Piece Card Game > OP-05 Awakening of the New Era (optcg/op-05, booster, released 2023-08)
  [1] op05-119 | Secret Rare | BASE (9 other versions in all sets)
      https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119/
  [2] op05-119-p1 | Secret Rare (Parallel) | version of op05-119 | JP id OP05-119_p1
      https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
  ...
Pick a version: 10 versions of OP05-119. Ask the user which one (1-10 or slug): no single price before the version is picked.
The index names versions as Parallel N / Reprint N. It does not say which one is the manga or the
alt art. Give the pages to the user, who compares the pictures with the card in hand. Never pick a
page by its rank: for one set, give every page of that set.
Data: Bountypedia card index (https://bountypedia.com), generated 2026-12-21, 13822 cards. Modern cards are the Japanese release.
```

## Where the data is

The card list is one file, `cards-index.json`. Never open or search it yourself: the tools read it. When the environment variable `BOUNTY_DATA_DIR` is set, the tool looks in only that folder. Otherwise it looks in the `data/` folder of this skill, then in `~/.cache/bounty-skill/`. `--index FILE` names the file directly. If the file is missing or damaged the tool says so in one line and stops.

What the card list holds (run `stats` for the current figures): modern cards are the Japanese release of the ONE PIECE CARD GAME from 2022 on, with every parallel, reprint and promo as its own entry. Vintage is 41 collections from 1999 to 2023: Carddass Hyper Battle, Carddass Masters, Visual Adventure, the 2002-2005 card game, One Py Berry Match and others.

## How a card is matched

1. **What the user has.** A code, a name, a listing title, or a photo. If nothing usable, the user gives the code printed on the card or a photo of the front and the back.
2. **From a photo**, read, in this order:
   - the code. On modern cards it is printed at the bottom right of the front (OP05-119, ST01-012, EB01-006, PRB01-001, P-001). On vintage cards the number can be on the front or the back, and it can be a bare number;
   - the rarity mark next to the code (for example C, UC, R, SR, SEC, L). A star next to the mark usually means a parallel;
   - the language of the card text (Japanese, English, other);
   - the art and the foil pattern: same art as the base or a different art, full-art, manga panels in the background, wanted poster, gold or textured foil;
   - stamps and extra marks: winner or finalist text, event logo, pre-release stamp, serial number such as 012/500;
   - a slab: grading company, grade and cert number, read from the label.
   What could not be read is said, never filled from memory. What was read becomes the flags of `bounty.py`, with `--said-by photo` (`SKILL.md`, the table of flags).
3. **The tool.** A code: `code`. A name only: `search`. A listing title: `parse --file`. For vintage, give the collection when known (`--line`): bare numbers such as 11 repeat across many collections.
4. **Part 1 of the block.** `bounty.py` prints the code, the name, what the user said, the count of versions, the look-alike and the pages. The pages follow one rule: the page the user says shows their copy, or every page of the set of each candidate under `Pages to compare (<set>)`. Never one page of a set without the others, never a page picked by its rank: the user compares the pictures with the card in hand.
5. **The label.** `bounty.py` prints `[confirmed]`, `[ASSUMED: <why>]` or `[not settled]`. It counts printings, the price rows, where `cardid.py` counts versions, the rows of the card list. So a `parse` that says `version OPEN` (several pages to compare) can sit next to an `[ASSUMED: ...]` label in the block: the label of the block is the one the user sees.

Reading `parse`:

- `card HIGH`: code and name agree. `MEDIUM`: code only, or read loosely. `LOW`: the code is shared by several cards, the name disagrees with the code, or there is no code at all.
- `version SINGLE`: one version in the card list. `STATED`: the text gives a suffix. `NARROWED`: the words point to one version, to confirm with the art. `OPEN`: several versions fit, with their pages to compare.
- A grade in a title is the seller's statement. "PSA10相当" and "PSA 10 candidate" describe an ungraded card.
- A title with no version word is often the base card. It is not proof: sellers leave words out.
- A fraction such as 12/25 is read as a date unless the title says serial (012/500 is still a serial). A number next to a count word (2枚, 第1弾, 100円) is not read as a card number.
- A code written twice in one title is one card. Two different codes are handled apart, as a possible lot.

## Limits to say out loud

- The card list names versions "Parallel", "Parallel 2", "Reprint". It does not say which one is the manga art, the alt art or the wanted poster. The number N has no fixed meaning across cards, so a rank never stands for an art: the user compares the art on the pages.
- Modern entries are the Japanese release. English cards share the code, but their list of parallels and promos can differ, and the `_pN` numbering is not the same. For an English card, the version list is the Japanese one.
- A code that is not in the card list can be a newer set, a card with no Japanese version, or a misread code. The tool reports it and does not replace it with a guess by name. An absent code is unknown, not proof of a fake.
- No images, no prices, no population counts, no serial ranges in the card list.

## Never

- Never price a bare code. A card that is not settled gets its candidates and the question, never one price.
- Never pick a version silently, and never a page by its rank.
- Never call an asking price a sale. This tool prints no price at all.
- Never state that a card is authentic from a title or a photo. This tool identifies, it does not authenticate.
- Never treat a grade written in a title as checked.
- Never buy, bid, make an offer, list or message a seller. Draft, then stop: the user acts.
- Never open, fetch, drive or read a marketplace, shop or grader page yourself (the list is in `SKILL.md`, Never). The user opens the link, then pastes or screenshots what they see.
- Never encourage opening packs to find a version.

## Next

- The reply: the block of `"<skill>/scripts/bounty.py"`, with the facts found here as its flags.
- `<skill>/../bounty-check/scripts/fakecheck.py`: a cert number or a slab to check, and the risk signs found here, such as a code that is not in the card list, a name that does not match the code, or a rarity word that contradicts the card list.

## Fine print

Card names and codes belong to their owners. ONE PIECE and the ONE PIECE CARD GAME are the property of Eiichiro Oda / Shueisha, Toei Animation and Bandai. This project is unofficial and is not produced, endorsed or supported by them.

Data: Bountypedia card index (bountypedia.com).
