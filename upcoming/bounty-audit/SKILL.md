---
name: bounty-audit
description: >-
  Collection audit for the One Piece Card Game (OPTCG) from your own file: a
  CSV, a spreadsheet, an app export (Collectr, TCGplayer, Cardmarket) or photos
  of binder pages. Resolves every line to an exact card version and lists the
  lines it cannot resolve instead of guessing, values the collection per market
  with the kind of number and its date, shows concentration, what to sell, what
  to grade and the risks as facts, then writes a dated report and a one-page
  summary you can share. Use when the user says "what is my collection worth",
  "value my One Piece collection", "audit my binder", "here is my Collectr
  export", "check my spreadsheet", "what should I sell", "which of my cards
  should I grade", "is my collection too concentrated", "re-value my cards".
  Unofficial. The data stays in your files; nothing is uploaded, bought or sold.
license: MIT
compatibility: >-
  Works as a method with no tools. The specialist tools it calls need Python 3.8+
  (standard library only) and network access to tcgcsv.com,
  downloads.s3.cardmarket.com, yuyu-tei.jp and www.ecb.europa.eu.
---

# bounty-audit

A collection audit for the ONE PIECE CARD GAME (unofficial project), run on the user's own file or photos.
Every line is resolved to an exact version or reported as unresolved. The value is shown per market with the kind of number and its date, followed by concentration, sell and grade candidates, and the risks stated as facts.
The output is a dated report and a one-page summary. The data stays in the user's files.

## Why re-value an export

- App values can be wrong by a version. A review of a collection app dated 2026-10-31 reports a One Piece card shown at US$ 1,765 that TCGplayer showed at US$ 250. A review of a price guide app dated 2026-10-10 says "more than half of the prices ... were of sales from a different parallel" (App Store, US storefront).
- Sold prices can be old: "Last Sold listings are months old" (App Store review of a collection app, 2026-11-18).
- Most trackers price from TCGplayer, which has no Japanese One Piece catalogue (0 of 92 groups on 2026-12-21). Japanese cards in an export are the first lines to check.
- The median single lost 19.9% between 2026-01-02 and 2026-12-05 and 35% of 1,521 tracked cards rose (nerdsnack.com, 2026-12-05). A total that has not been re-read this year is out of date.

## Commands

No script of its own. It runs the specialists' tools from the pack root, line by line. Every tool takes `--json`. `prices.py` and `japan.py` read the network politely (daily cache, a pause between requests, stop on a block) and take `--offline` to read the cache only; `costs.py` does the same for exchange rates. `cardid.py`, `fakecheck.py` and `grade.py` never open a connection. Where the interpreter is named `python3`, use that name. Installed side by side in a skills folder, the same scripts sit at `../bounty/scripts/cardid.py` and so on, relative to this skill's folder. If a specialist is not installed, say so and do its part of the method by hand.

```bash
# one line of the file at a time: read the text as written, then list the versions of the code
python skills/bounty/scripts/cardid.py parse "OP05-119 Monkey.D.Luffy (Alternate Art) Near Mint English x2" --json
python skills/bounty/scripts/cardid.py code OP05-119 --json

# a code the index does not know, or a rarity that does not fit
python skills/bounty-check/scripts/fakecheck.py exists OP05-119 --rarity SEC --lang EN

# value: English lines, then Japanese lines
python skills/bounty/scripts/prices.py card OP05-119 --json
python skills/bounty-japan/scripts/japan.py card OP01-120 --json

# sell candidates: what each venue pays. Grade candidates: the tiers and their caps
python skills/bounty-net/scripts/costs.py compare --price 140.54 --currency USD --json
python skills/bounty-grade/scripts/grade.py tiers --grader psa
```

Pace: run the price lookups one after the other, never in parallel. The price tools read daily files, keep them on disk for 20 hours and stop after a fixed number of requests in one run, so a large file is valued over several runs from the cache. Look up each code once and reuse the result for every line that shares it.

With no Python: the same steps in a spreadsheet, one row per card, with a column for the source and a column for the date of every price.

## What the user brings

| Input | What to do |
| --- | --- |
| CSV or spreadsheet | Read it where it is. Ask which column is which if the header is unclear. |
| Export from Collectr, the TCGplayer app or Cardmarket | Keep the app's own value in a column named `app value (user-supplied)`. It is compared, never trusted. |
| Photos of binder pages or a pile | Read each card: code, language, art, stamp. One line per card. Say which cards could not be read. |
| A typed list | Same as a CSV. |

Columns wanted, in this order of importance: code, name, version words (parallel, alternate art, manga, SP, reprint, winner, serial), language, quantity, raw or graded (grader, grade, cert number), condition, price paid, date bought. Missing columns are asked for once, for the lines where they change the price.

Privacy: work on a copy. Do not send the file, the totals or the cert numbers to any outside service. Card codes are the only thing the price tools need.

## The steps

1. **Read and normalise.** One row per card and version. Keep the original line number so every result can be traced back to the file.
2. **Resolve each line to an exact version** (bounty). Three bins:
   - `resolved`: code, version and language are stated or read from a photo.
   - `assumed`: one detail was missing and the evidence points to one version (for example an export line named "Alternate Art"). Print what was assumed.
   - `unresolved`: a bare code with several versions, an unknown code, a language not stated on a card whose price depends on it. These lines are listed with the versions that fit. They are not valued and not counted in any total.
   Ask the user about the unresolved lines in one batch, highest possible value first. The gap between versions is large: OP05-119 went from US$ 21.09 for the base card to US$ 140.54 for the alternate art on TCGplayer on 2026-12-20, with the manga art listed at US$ 8,500.
3. **Value per market, with dates.**
   - English cards: bounty, TCGplayer market price (recent sales average) and Cardmarket trend, avg7, avg30.
   - Japanese cards: bounty-japan, Japan retail asking price and buy-list price, and Cardmarket rows of the Japanese expansion when they are mapped.
   - Graded cards, promos, prize cards, vintage: no open price. Mark the line `needs sold prices` and hand the promos to bounty-promo. Do not value a slab at the raw price.
   - Sealed product: bounty-sealed.
   - A line with no price on a market stays empty on that market. An empty market price means no recent sales.
4. **Totals.** One total per market, in that market's currency, each with the date of the data and the share of lines it covers. Never add two markets together. Never add asks and sales-based numbers into one total: a Japanese shop asking price total is printed on its own line and named as such. If the user wants one currency, convert with a dated reference rate and print the rate.
5. **Concentration.** Share of the valued total held by the top 1, top 5 and top 10 lines; by character; by set; by language; by kind (raw, graded, sealed). State it as numbers. One fact to place next to them: in 2026 a handful of Luffy cards set records while the median card fell.
6. **What to sell: candidates, by facts.**
   - Lines where a later printing of the same card exists (bounty shows it with its date).
   - Duplicates above the quantity the user wants to keep.
   - Low-value lines where fees and postage take most of a single sale: group them as a lot or keep them. bounty-net gives the price under which a single sale nets nothing.
   - Lines the user's own rule points to (a floor, a target, "sell what I do not play").
   For each candidate: the net on the best venue for the user's country (bounty-net `compare`), then bounty-sell for the listing. The list is a set of candidates. The user decides.
7. **What to grade: candidates.** Raw cards with a reference price above about US$ 50, condition good enough by the user's own check. For each: bounty-grade for the break-even. Reminder to print: PSA Bulk has cost US$ 31.99 a card since 2026-12-01, with a 15-card minimum and a 90 to 110 business day estimate (third-party pages, check psacard.com), and money sent to grading is locked for that time.
8. **Risks, as facts.**
   - Value resting on unresolved or assumed lines: amount and share.
   - Value resting on asks or on fewer than 3 sales: amount and share.
   - High-value lines never checked for authenticity, and slabs whose cert has not been looked up and compared with the item: list them for bounty-check.
   - Cards with a re-issue, cards that left the legal pool at rotation, graded cards with a large PSA 10 population: listed with the fact and its date.
   - Lines whose price data is older than 7 days.
9. **Write the two outputs** next to the user's file, and say where they are.

## Outputs

Files, written in the folder of the user's file:

- `bounty-audit-<date>.csv`: one row per line with the original line number, the resolved version, the Bountypedia page, the status (resolved, assumed, unresolved), each price with its kind, source and date, and the candidate flags.
- `bounty-audit-<date>.md`: the full report below.
- `bounty-audit-<date>-summary.md`: the one-page summary. No cert numbers, no purchase prices, and no totals unless the user asks for them.

Full report:

```
COLLECTION AUDIT                                            <date>
FILE        <file name>, <n> lines read
RESOLVED    <n> lines resolved, <n> assumed (listed), <n> unresolved (listed, not valued)

VALUE       exact versions only, one line per market, never added together
  US        <amount>  TCGplayer market price = recent sales average, <n> lines   data <date>
  EU        <amount>  Cardmarket trend, <n> lines | avg30 <amount>               data <date>
  JP        <amount>  Yuyu-tei retail asking prices (asks, not sales), <n> lines read <date>
  NOT PRICED  <n> lines: graded, promo, vintage, sealed, no recent sales
  APP SAID  <amount>  app value (user-supplied), same <n> lines, for comparison

CONCENTRATION
  Top 1 <x>% | top 5 <x>% | top 10 <x>% of the valued total
  By character: <name> <x>%, <name> <x>% | by language: <x>% English, <x>% Japanese | raw <x>%, graded <x>%, sealed <x>%

SELL CANDIDATES    <line>: <card, version> | reason (fact, date) | best venue net <amount>
GRADE CANDIDATES   <line>: <card, version> | reference <amount> | break-even: see bounty-grade
RISKS              <fact>: <amount>, <share>
UNRESOLVED         line <n>: <text as written> -> fits <versions>. Tell me which one.
SOURCES            <source, kind of number, date> ; ...
Estimate from public data, not financial advice. A total is the sum of reference prices, not what a sale of everything would pay: fees, postage and time are not deducted. Nothing was sold or listed.
```

One-page summary:

```
COLLECTION SUMMARY                                          <date>
<n> cards, <n> exact versions, <n> still to identify
Value on <market>: <amount or "not shown">, <kind of number>, data <date>
Biggest lines: <card, version> ; <card, version> ; <card, version>
Concentration: top 5 lines = <x>% of the value
To do: identify <n> lines | check <n> high-value cards | <n> grade candidates | <n> sell candidates
Made with The Bounty skill (unofficial). Card pages: bountypedia.com
Estimate from public data, not financial advice.
```

## Never

- Never price a bare code. An unresolved line stays unresolved and out of the totals.
- Never guess a version to make a total look complete.
- Never call an ask a sale, and never add asks to sales-based numbers.
- Never add markets together or compare an English price with a Japanese card.
- Never value a slab at the raw price or a raw card at a graded price.
- Never upload, publish or share the user's file. The summary is written to a local file; the user shares it if they want.
- Never list, sell, send to grading or message a buyer. Candidates only. The user acts after their own yes, one card at a time.
- Never open, fetch or drive eBay pages. Never log in to an app or a marketplace on the user's behalf.
- Never encourage opening sealed product in the collection to "unlock value". Pack math is a warning (bounty-sealed).
- Never forecast, and never suggest borrowing against a collection.

## Hand-over

- Every line: bounty first.
- English prices: bounty. Japanese cards: bounty-japan. Promos, prize cards, vintage: bounty-promo. Boxes: bounty-sealed.
- Net on a sale and the venue table: bounty-net. The listing: bounty-sell.
- Grade candidates: bounty-grade. Authenticity and slabs: bounty-check.
- One card in depth: bounty.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
