# How references/expansions.json was built

Checked on 2026-12-21 against the Cardmarket files of that day (price guide created 2026-12-21T02:47:01+0100, catalogue created 2026-12-20T09:48:14+0100).

## The problem

The Cardmarket public files for the ONE PIECE CARD GAME (game id 18) put English and Japanese printings of a set in two different `idExpansion` values. The files give no expansion name and no language. A Japanese OP05-119 and an English OP05-119 have the same product name, `Monkey.D.Luffy (OP05-119)`. Reading the wrong one gives a price that is often off by a factor of 1.2 to 4.

Cardmarket announced the split on 2023-09-18: each expansion has a standard version and a Japanese version, and Japanese cards are listed under the Japanese one.
Source: https://news.cardmarket.com/en/OnePiece/japanese-cards-and-expansions-on-cardmarket (read on 2026-12-21 for the research of this pack; the tool never fetches it).

## What the files do give

The sealed products file (`products_nonsingles_18.json`) is the one place where a language label shows. Sealed products sit in the same `idExpansion` as the singles of their set, and their names carry a label when the product is not English:

- `Awakening of the New Era Booster Box` is in expansion 5426.
- `Awakening of the New Era Booster Box (Non-English)` is in expansion 5481.

Three labels exist: `(Non-English)`, `(Japanese)` and `(Asia Region Legal)`. They name the same family: expansions 5551, 5804, 6233 and 6277 carry two of them on their own sealed products.

## Rules

1. Language. Most sealed products of the expansion carry one of the three labels: `JP`. No sealed product carries one: `EN`. A promo expansion with both kinds of name, a promo expansion with unlabelled products only, or an expansion with no sealed product: `unknown`.
2. Set. The card-number prefix held by most singles. Starter decks take their ST prefix. PRB-01 and PRB-02 are named from their sealed products because they reprint many sets.
3. Kind. Read from the sealed product names: booster, starter, release-event, deck-set, promo, pre-errata, revision-pack, demo-deck.
4. Twin. Same set and kind, other language.
5. Confidence. `high`: a label on this expansion or on its twin. `medium`: unlabelled products, no twin, and the first product was added within 60 days of the TCGplayer (English) release date of the set. `low`: unlabelled and nothing else to check. `none`: unknown.

Each entry keeps its evidence as text: the sealed product name that was read, the twin, the dates, and the price ratio between twins.

## What the checks showed

- 157 expansions: 84 EN, 58 JP, 15 unknown.
- All 18 main sets OP01 to OP18 have one EN and one JP booster expansion, each found from a label.
- In all 24 booster pairs the English expansion is dearer than its Japanese twin (median trend ratio between 1.21 and 3.99, and 32.00 for OP02).
- Three starter decks go the other way (ST13, ST21, ST29): the Japanese twin is dearer. So price level is written down as context and is never used to decide a language.
- English booster expansions receive their first singles within 11 days of the TCGplayer release date of the set, except OP01 and OP02 (26 and 28 days).

## Limits

- `JP` means Cardmarket's Japanese expansion. Sellers can file other Asian-language copies there; the files do not say how many.
- `EN` with `medium` or `low` confidence rests on the absence of a label. The 16 release-event expansions are in that case.
- Promo expansions (5244, 5262, 5267, 5303, 5510, 5511 and others) mix products of several languages and stay `unknown`. The tool shows their rows apart and never compares them.
- Expansion 6976 (75 singles of OP18, no sealed product yet) is `unknown`. Expansion 6773 (OP19, sealed products only, 168 days before the English release) is `EN` with `low` confidence only.
- Cardmarket adds expansions with every release. An id missing from the map is treated as `unknown` until the map is updated.

## How to update

`<skill>` is the folder that holds `SKILL.md`. Call the tool by its full path, in quotes, from the folder you are in. Use python3; if that command does not exist (usual on Windows), use python or py -3. The first command names the new or changed expansions; the second prints a fresh proposal as JSON.

```
python3 "<skill>/scripts/prices.py" expansions --check
python3 "<skill>/scripts/prices.py" expansions --derive
```

Read the proposal by hand before it replaces the file, and set `checked` to the day of the review. Do not fill a language from memory.
