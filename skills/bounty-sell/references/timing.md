# Liquidity and timing facts

Reference notes of the bounty-sell skill. Read this file when the user asks whether it is time to sell, or when a reprint, a rotation, a release or a graded population bears on the card. `SKILL.md` comes first.

A fact goes on the LIQUIDITY or the TIMING line only when it bears on the card of the user, with the date and the source it has here. It is never turned into a forecast: the user applies their own rule.

## What the tools print

Real output of 2026-12-21 for OP05-119 (TCGplayer file of 2026-12-20, Cardmarket file of 2026-12-21, card list of 2026-12-21). For the card of the user, run `bounty.py card` with its flags and `cardid.py code` on its code. `<skill>` is the folder of `SKILL.md`. The last command prints the whole ladder that `bounty.py` reads: it is the source of the dated facts below, never of the price of the user's card.

```bash
python3 "<skill>/../bounty/scripts/bounty.py" card OP05-119 --lang en --art "manga" --set OP-05
python3 "<skill>/../bounty/scripts/bounty.py" card OP05-119 --lang en --art "SP gold"
python3 "<skill>/../bounty/scripts/cardid.py" code OP05-119
python3 "<skill>/../bounty/scripts/cardid.py" set optcg/prb-01
python3 "<skill>/../bounty/scripts/cardid.py" set optcg/prb-02
python3 "<skill>/../bounty/scripts/prices.py" card OP05-119
```

- A market price can be empty. The printing "Manga" of OP05 shows `no recent sales` and a lowest listing of 8,500.00 USD, which is an asking price.
- A lowest listing can sit far from the sales. The printing "SP Gold" of OP11 has a market price of 13,000.00 USD and a lowest listing of 49,999.95 USD: the tool prints `lowest ask is 285% above market: few copies listed`.
- Two averages can disagree. Printing 3 of 3 of the English PRB01 expansion on Cardmarket has an avg7 of 6,121.43 EUR and an avg30 of 2,923.85 EUR: the tool prints `avg7 and avg30 differ by 109%: moving or thin market`.
- A code comes back in later sets. The card list holds versions of OP05-119 in OP-05 (released 2023-08), PRB-01 (2024-07), OP-09 (2024-08), OP-11 (2025-03) and the Anniversary Sets (2025-09). The card list is the Japanese catalogue: these are its release dates.
- A copy from a later set is another printing, with its own price. The "Alternate Art" of OP05 is at 140.54 USD and the "Alternate Art" of PRB01 at 198.01 USD (TCGplayer market prices).
- Some sets hold mostly versions of other cards. PRB-01, released 2024-07: 319 cards, of which 318 are versions of other cards. PRB-02, released 2025-07: 316 cards, of which 298 are versions of other cards.

## Facts with a source and a date

- TCGplayer's own trend posts rank only Near Mint copies with 10 or more sales in the 30-day window (TCGplayer seller blog, 2026-09-22).
- In the 30 days to 2026-09-17, Dodgers Luffy, a collector card, moved by +3.0%, and Buckin, a playable card, went from 1.83 USD to 17.36 USD. The reason TCGplayer gave was "meta + speculation" (TCGplayer seller blog).
- The PSA 10 of the Dodgers Luffy promo sold for 3,500 USD on 2025-07-21 and for 990 USD on 2025-10-03, with 10,340 PSA 10 copies out of 40,000 cards printed (Sports Illustrated, secondary read).
- The median single lost 19.9% between 2026-01-02 and 2026-12-05, and 35% of 1,521 tracked cards rose (nerdsnack.com, 2026-12-05).

## Dated notes with no named source

These notes carry a date and no source that can be named. They say what to check and are not quoted to the user as facts.

- A Standard rotation by block was introduced in April 2026 (secondary source, no per-card numbers found). The user checks the official rotation list for the block of the card.
- Release calendar read on 2026-12-21: EB-06 English on 2027-01-29, OP-19 Japanese on 2027-02-27 and English on 2027-03-05. The user checks the official product page before a date is quoted.
- One PSA 10 promo traded on SNKRDUNK at 289,000 JPY on 2026-06-01, 536,142 JPY on 2026-06-09 and 375,000 JPY on 2026-06-15. The card is not named. For a graded promo, count the last sales before any list price.
