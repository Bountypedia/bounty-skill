# cardid.py: which exact card

Reference notes of the bounty skill, for action 1 (find the card). Read this file when a code, a name or a listing title has to be matched to one version.

Settles WHICH EXACT CARD before anyone talks about money. One card code can cover ten prints
(base, parallels, reprints, event promos), and a price for the wrong one is wrong by a large
factor. The tool reads the Bountypedia card index on disk, lists every version, and never
picks one silently. It gives no price and opens no network connection.

Unofficial fan project for the ONE PIECE CARD GAME. Not affiliated with Bandai, Shueisha or
Toei Animation.

## The tool

`scripts/cardid.py`, Python 3.8+, standard library only. Paths below are relative to this
skill folder: run the tool from there. Use `python3` where `python` is not Python 3. Every command takes `--json` (machine output) and `--lang en|fr|es|it` (language of
the Bountypedia links).

```bash
python scripts/cardid.py code OP05-119
python scripts/cardid.py code "c a2"
python scripts/cardid.py code OP05-119_p2          # selects one version
python scripts/cardid.py code 11 --line carddass-masters
python scripts/cardid.py search shanks --era modern
python scripts/cardid.py search "ゾロ" --line hyper-battle --limit 5
python scripts/cardid.py parse "One Piece OP05-119 Luffy SEC Manga Alt Art PSA 10 Japanese"
python scripts/cardid.py parse "【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ"
python scripts/cardid.py parse - < listing.txt     # text from standard input
python scripts/cardid.py set optcg/op-05
python scripts/cardid.py set hyper-battle          # the sets of a line
python scripts/cardid.py stats --lines
```

| Command | What it does |
| --- | --- |
| `code <code>` | Tolerant lookup. Case, spaces, dashes, dots and underscores do not count: `OP05-119`, `op05119`, `OP-05-119`, `C-A2`, `CA2`, `c a2`. Lists every version grouped by set, marks the BASE, shows rarity, date, distribution text for promos, the card it reprints and the page URL. Ends with a "Pick a version" line when there is more than one. Options: `--era`, `--line`, `--set`. |
| `search <text>` | Name, Japanese name or title. Every word must match, case and accents ignored. Exact names first, modern listed before vintage. One row per card with its number of versions. Options: `--era`, `--line`, `--limit`, `--all-versions`. |
| `parse "<text>"` | Reads a messy listing title in English or Japanese: card codes, language words, grade words, version words, set and collection names. Returns ranked candidates, a confidence note and the list of what is still unknown. |
| `set <line>/<set>` | Lists a set with its count by rarity. With a line only (`hyper-battle`), lists its sets. |
| `stats` | What the index holds and its date. |

Exit code 0 = found, 1 = nothing found, 2 = wrong usage or missing index.

Real output, 21 December 2026 (shortened):

```
$ python scripts/cardid.py code "c a2"
C-A2 | Zoro (ゾロ)
1 version in 1 set.

[vintage] Carddass Hyper Battle (Bandai) > Promotional Cards (hyper-battle/promos, promo)
  [1] c-a2 | Promo | BASE
      Distribution: Included inside the Piece 2 DVD & Video Release
      https://bountypedia.com/en/one-piece/vintage/hyper-battle/promos/c-a2/

$ python scripts/cardid.py code OP05-119
OP05-119 | Monkey.D.Luffy (モンキー・D・ルフィ) | Character | Purple
10 versions in 5 sets.

[modern] One Piece Card Game > OP-05 Awakening of the New Era (optcg/op-05, booster, released 2023-08)
  [1] op05-119 | Secret Rare | BASE (9 other versions)
      https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119/
  [2] op05-119-p1 | Secret Rare (Parallel) | version of op05-119 | JP id OP05-119_p1
      https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
  ...
[modern] One Piece Card Game > Anniversary Sets (optcg/anniversary-sets, promo)
  [10] op05-119-p8 | Secret Rare (Parallel 8) | 2025-09 | version of op05-119 | JP id OP05-119_p8
       Distribution: Came with the Japanese release of the English 2nd Anniversary Set, shipped in
                     September 2025.
       https://bountypedia.com/en/one-piece/modern/optcg/anniversary-sets/op05-119-p8/

Pick a version: 10 versions of OP05-119. Ask the user which one (1-10 or slug) before any price.
```

## Where the data is

The card index is one file, `cards-index.json`. When the environment variable
`BOUNTY_DATA_DIR` is set, the tool looks in only that folder. Otherwise it looks in the `data/`
folder of this skill, then in `~/.cache/bounty-skill/`. `--index FILE` names the file
directly. If the file is missing or damaged the tool says so in one line and stops.

What the index holds (run `stats` for the current figures): modern cards are the Japanese
release of the ONE PIECE CARD GAME from 2022 on, with every parallel, reprint and promo as its
own entry. Vintage is 41 collections from 1999 to 2023: Carddass Hyper Battle, Carddass
Masters, Visual Adventure, the 2002-2005 card game, One Py Berry Match and others.

## Method

1. Find out what the user has. A code, a name, a listing title, or a photo. If nothing
   usable, ask for the code printed on the card or a photo of the front and the back.
2. From a photo, read and write down, in this order:
   - the code. On modern cards it is printed at the bottom right of the front (OP05-119,
     ST01-012, EB01-006, PRB01-001, P-001). On vintage cards the number can be on the front
     or the back, and it can be a bare number;
   - the rarity mark next to the code (for example C, UC, R, SR, SEC, L). A star next to the
     mark usually means a parallel;
   - the language of the card text (Japanese, English, other);
   - the art and the foil pattern: same art as the base or a different art, full-art, manga
     panels in the background, wanted poster, gold or textured foil;
   - stamps and extra marks: winner or finalist text, event logo, pre-release stamp, serial
     number such as 012/500;
   - a slab: grading company, grade and cert number, read from the label.
   Say what could not be read. Do not fill a gap from memory.
3. Run the tool. A code: `code`. A name only: `search`. A listing title: `parse` with the
   title word for word. For vintage, give the collection when known (`--line`): bare numbers
   such as 11 repeat across many collections.
4. Present the answer in this order:
   - the versions first, with set, rarity and date, and which one is the BASE;
   - then what is still unknown (version, language, grade, serial), taken from the tool;
   - then one question: which version is it.
   The pages follow the rule of `SKILL.md`: the page the user matched, or every page of the
   set of each candidate under `Pages to compare` (`code <code> --set <set>`). Never one page
   of a set without the others, never a page picked by its rank: the user compares the
   pictures with the card in hand.
5. Label the card as `SKILL.md` says. `[confirmed]`: the user says they compared their copy
   with a page; lock it with `code <slug>` or `code <code>_pN`. `[ASSUMED: <why>]`: words name
   one printing and nobody compared a picture. `[not settled]`: everything else. Pass on:
   code, slug when one page was matched, set, rarity, the JP id when there is one, the
   language, raw or graded.

Reading `parse`:

- `card HIGH`: code and name agree. `MEDIUM`: code only, or read loosely. `LOW`: the code is
  shared by several cards, the name disagrees with the code, or there is no code at all.
- `version SINGLE`: one print in the index. `STATED`: the text gives a suffix. `NARROWED`: the
  words point to one print, to confirm with the art. `OPEN`: several prints fit, ask.
- A grade in a title is the seller's statement. "PSA10相当" and "PSA 10 candidate" describe an
  ungraded card.
- A title with no version word is often the base card. It is not proof: sellers leave words
  out. Ask.
- A fraction such as 12/25 is read as a date unless the title says serial (012/500 is still a
  serial). A number next to a count word (2枚, 第1弾, 100円) is not read as a card number.
- A code written twice in one title is one card. Two different codes are handled apart, as a
  possible lot.

## Limits to say out loud

- The index names versions "Parallel", "Parallel 2", "Reprint". It does not say which one is
  the manga art, the alt art or the wanted poster. The number N has no fixed meaning across
  cards, so a rank never stands for an art: the user compares the art on the pages.
- Modern entries are the Japanese release. English cards share the code, but their list of
  parallels and promos can differ, and the `_pN` numbering is not the same. For an English
  card, say that the version list is the Japanese one.
- A code that is not in the index can be a newer set, a card with no Japanese print, or a
  misread code. The tool reports it and does not replace it with a guess by name.
- No images, no prices, no population counts, no serial ranges in the index.

## Never

- Never price a bare code. A card that is not settled gets its candidates and the question,
  never one price (`SKILL.md`, "Settling the card").
- Never pick a version silently, and never a page by its rank. If several fit, list them and ask.
- Never call an asking price a sale. This skill prints no price at all.
- Never state that a card is authentic from a title or a photo. This skill identifies, it
  does not authenticate.
- Never treat a grade written in a title as checked.
- Never act without the user's yes. Nothing is bought, bid, listed or sold here.
- Never drive eBay pages. The user pastes the title or sends a screenshot.
- Never encourage opening packs to find a version.

## Next

- `prices.py` (this skill): once the version is confirmed. Give code, slug, JP id, language, raw
  or graded. Prices differ per version and per language.
- `links.py` (this skill): the last sales and the cheapest listings, as links the user opens.
- `bounty-japan`: Japanese listings and buying from Japan, once the card is settled.
- `bounty-grade`: grade-or-not questions, once the card and its prices are settled.
- `bounty-check`: a cert number or a slab to verify, and the risk signs found here, such as a code that is not in the index, a name that
  does not match the code, or a rarity word that contradicts the index.

## Fine print

Card names and codes belong to their owners. ONE PIECE and the ONE PIECE CARD GAME are the
property of Eiichiro Oda / Shueisha, Toei Animation and Bandai. This project is unofficial and
is not produced, endorsed or supported by them.

Data: Bountypedia card index (bountypedia.com).
