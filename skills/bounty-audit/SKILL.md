---
name: bounty-audit
description: >-
  One Piece Card Game (OPTCG) collection audit from the user's own file: a
  CSV, a spreadsheet, an app export (Collectr, TCGplayer, Cardmarket), a typed
  list or photos of binder pages. Settles every line to one exact version
  through the bounty skill and lists the lines it cannot settle instead of
  guessing, values the collection per market with the kind of number and its
  date, then shows concentration, sell and grade candidates and the risks as
  facts. The report is printed in the reply; a file is written only when the
  user asks for one. Use when the user says "what is my collection worth",
  "value my One Piece collection", "audit my binder", "here is my Collectr
  export", "check my spreadsheet", "what should I sell", "which of my cards
  should I grade", "is my collection too concentrated", "re-value my cards".
  Unofficial, by Bountypedia.
license: MIT
compatibility: >-
  Python 3.8+, standard library only. No script of its own: it needs the
  sibling skill bounty, and uses bounty-japan, bounty-net, bounty-grade and
  bounty-check when they are installed next to it. bounty.py reads
  tcgcsv.com, downloads.s3.cardmarket.com and www.ecb.europa.eu at most once
  a day; japan.py reads yuyu-tei.jp. With no network, allow these hosts or
  point BOUNTY_CACHE at a folder that holds their cache.
---

# bounty-audit

A collection audit for the ONE PIECE CARD GAME, run on the user's own file or photos. Unofficial project by Bountypedia.

Every line is settled to one exact version or reported as not settled. The value is shown per market with the kind of number and its date, followed by concentration, sell and grade candidates, and the risks stated as facts. The report is the reply. The data stays in the user's files.

## The rules of the bounty skill

Read `<skill>/../bounty/SKILL.md` first: this skill runs its method once per line and changes none of its rules. These rules apply to every line as written there: a bare code has no price, the three labels that `bounty.py` prints, the phrases for a missing number as the tools print them (`no data: <reason>`, `not checked yet`) and `not computed: <what is missing>` of the deal check (`<skill>/../bounty/references/deal-check.md`), every number with its site or region, its kind, its currency and the date of its data, with amounts written as the tools print them, its one ban on opening marketplace, shop and grader pages, and its whole `Never` list.

## Why re-value an export

- App values can be wrong by a version. A review of a collection app dated 2026-10-31 reports a One Piece card shown at 1,765 USD that TCGplayer showed at 250 USD. A review of a price guide app dated 2026-10-10 says "more than half of the prices ... were of sales from a different parallel" (App Store, US storefront).
- Sold prices can be old: "Last Sold listings are months old" (App Store review of a collection app, 2026-11-18).
- Most trackers price from TCGplayer, which has no Japanese One Piece category (tcgcsv.com mirror, 2026-12-21). Japanese cards in an export are the first lines to check.
- The median single lost 19.9% between 2026-01-02 and 2026-12-05, and 35% of 1,521 tracked cards rose (nerdsnack.com, 2026-12-05). A total that has not been re-read this year is out of date.

## The tools

`<skill>` is the folder that holds this SKILL.md. This skill has no script of its own: it runs the tools of the sibling skills, whose folders sit next to this one, one line of the file at a time. Call each tool by its full path, with the real folder in place of `<skill>` and the whole path in quotes. Stay in the user's folder and do not change directory: file arguments (`--input`, `--file`) are read from there. Use python3; if that command does not exist (usual on Windows), use python or py -3. Each tool takes `--help`.

```bash
python3 "<skill>/../bounty/scripts/bounty.py" card OP06-118 --set OP-06 --art "alternate art" --lang en --raw --condition "near mint" --country US
python3 "<skill>/../bounty/scripts/bounty.py" card OP06-119 --art base --lang en --raw --condition "near mint" --country US --json
python3 "<skill>/../bounty/scripts/cardid.py" parse --file line.txt
python3 "<skill>/../bounty/scripts/cardid.py" code OP06-119
python3 "<skill>/../bounty/scripts/bounty.py" sealed OP05 --product "booster box" --lang en --country US
python3 "<skill>/../bounty-japan/scripts/japan.py" card OP09-004
python3 "<skill>/../bounty-check/scripts/fakecheck.py" exists OP06-118 --rarity SEC --lang EN
python3 "<skill>/../bounty-net/scripts/costs.py" compare --price 59.73 --currency USD --venues tcgplayer,ebay-us,whatnot,local
python3 "<skill>/../bounty-net/scripts/costs.py" net --venue tcgplayer --price 3.88
python3 "<skill>/../bounty-grade/scripts/grade.py" tiers --grader psa
```

- `bounty.py card` is the one source of each line: its label, its pages and its price lines. Each column of the file becomes a flag only when the line states it: the code, `--set`, `--art` (the version words), `--lang`, `--grade` or `--raw`, `--condition`, and the user's `--country` for every line. `--json` gives the label, `settled`, the candidates and the pages; the amounts are read from the price lines of its block.
- `cardid.py parse --file` reads a line written as free text (an export row, a listing title). Write that line to `line.txt` in the user's folder or a temporary folder: user text never goes on the command line.
- Never pass a cert number, a price paid or a purchase date to any tool: card codes and version words are all the price tools need.
- 59.73 USD and 3.88 USD are the TCGplayer market prices of the alternate art of OP06-118 and the base card of OP06-119 (data 2026-12-20), in place of the price of a line. `costs.py net` takes `--shipping-cost` only when the user gave one.

Pace: run the lines one after the other, never in parallel. `bounty.py` reads each price file at most once a day and keeps it in its cache, so the later lines of a set are read from the cache. Run a line that repeats the same code and the same flags once, and reuse its result. A large file can take several runs: say how many lines are done.

Exit codes of the sibling tools: 0 done; 2 the tool refused the input in one line, which starts with `STOP:`, `Error:`, `error:` or `fakecheck:` depending on the tool: put the line in the not settled list with that reason, never guess around it; 3 the site refused; 4 `--offline` and the page is not in the cache; 5 the network or the sandbox blocks a host; 1 from `cardid.py`: no card with that code in the card list, so the line goes in the not settled list; 1 from another tool: an unexpected failure, so say so and take no number from it. For 3, 4 and 5, write `no data: <reason>` on the lines it touches, name the host to allow, and go on with the other lines. `bounty.py` prints its own `no data` lines and exits 0. A sibling skill not installed: say so, leave its part out and name what was not computed.

## What the user brings

| Input | What to do |
| --- | --- |
| CSV or spreadsheet | Read it where it is. Ask which column is which if the header is unclear. |
| Export from Collectr, the TCGplayer app or Cardmarket | Keep the app's own value as `app value (user-supplied)`. It is compared, never trusted. |
| Photos of binder pages or a pile | Read each card: code, language, art, stamp. One line per card. Say which cards could not be read. |
| A typed list | Same as a CSV. |

Columns wanted, in this order of importance: code, name, version words (parallel, alternate art, manga, SP, reprint, winner, serial), set, language, quantity, raw or graded (grader, grade, cert number), condition, price paid, date bought. Run every line with the facts the file states first. Then ask once, in one message, for what is missing among the country, raw or graded when no column says, and the pages of the lines that are not settled.

Privacy: never change the user's file. Never send the file, the totals or the cert numbers to any outside service.

## The steps

1. **Read.** One row per card and version. Keep the original line number so every result can be traced back to the file.
2. **Settle each line** with `bounty.py card`. Three bins, from its label:
   - `settled`: `[confirmed]`.
   - `assumed`: `[ASSUMED: <why>]`. Print the reason as `bounty.py` gives it.
   - `not settled`: `[not settled]`, a code the card list does not hold, or a `STOP:` line. These lines are listed with the pages `bounty.py` prints. They are not valued and not counted in any total.

   The bin follows the label alone: a line `[ASSUMED: <why>]` with no price stays assumed, and goes under NOT PRICED, not under NOT SETTLED. Ask about the lines not settled in the one message of the round, the ones with the widest price range first. The gap between versions is large: on 2026-12-20 the code OP05-119 ran from 19.66 USD to 13,000.00 USD across ten English printings on TCGplayer.
3. **Value per market, with dates.** Each line takes the price lines of part 2 of its block, as printed: copy each line whole, its avg7, avg30 and `paired by rank` included.
   - English card: the TCGplayer market price (recent sales average) and the Cardmarket trend.
   - Japanese card: the Cardmarket rows of its Japanese expansion, once its set and art are known. `japan.py card` adds the Japanese shop asking price and buy price.
   - Graded card, promo, prize card, card from before 2022, card in another language: `bounty.py` prints `no data` for the price files. Mark the line `needs sold prices`. Promos and prize cards go to bounty-promo. Never value a slab at the raw price.
   - Sealed product: `bounty.py sealed`, one line per product.
   - A line with `no recent sales` or with no row on a market stays empty on that market.

   The value of a line is its price times its quantity.
4. **Totals.** One total per market, in that market's currency, each with the date of its data and the number of lines it covers. Never add two markets together. Never add asking prices to numbers built on sales: a Japanese shop asking price total is printed on its own line and named as such. If the user wants one currency, convert with the dated ECB rate that `costs.py fx` prints, and print the rate. A total is the exact sum of the amounts copied from the blocks, never rounded: when you can run code, add them with decimal arithmetic (Python's `decimal` module), never by head. Every amount added appears in the per-line table, so the user can check the sum.
5. **Concentration.** Share of the valued total held by the top 1, top 5 and top 10 lines; by character; by set; by language; by kind (raw, graded, sealed). Shares are in whole percent, computed from the exact amounts. State them as numbers, with no comment.
6. **What to sell: candidates, by facts.**
   - Lines whose code has versions in later sets (`bounty.py` and `cardid.py code` list them with their dates).
   - Duplicates above the quantity the user wants to keep.
   - Low-value lines where fees and postage take most of a single sale: `costs.py net` at the line's price and the user's shipping cost shows what a single sale leaves. No shipping cost from the user: run `costs.py net` without `--shipping-cost` and write `shipping not counted`. Group them as a lot or keep them.
   - Lines the user's own rule points to (a floor, a target, "sell what I do not play").

   For each candidate: the net on the venues of the user's country (`costs.py compare`), then bounty-sell for the listing. The list is a set of candidates. The user decides.
7. **What to grade: candidates.** Raw cards with a price above about 50 USD and a condition good enough by the user's own check. For each: bounty-grade for the break-even. Print the PSA tier that `grade.py tiers --grader psa` gives, with its fee, its cap, its turnaround and its date: money sent to grading is locked for that time.
8. **Risks, as facts.**
   - Value resting on assumed lines: amount and share.
   - Value resting on a flagged price line (`few copies listed`, `moving or thin market`) or on fewer than 3 sales: amount and share.
   - High-value lines never checked for authenticity, and slabs whose cert has not been looked up and compared with the item: list them for bounty-check.
   - Codes with a re-issue, graded cards with a large PSA 10 population the user read: listed with the fact and its date.
   - Lines whose price data is older than 7 days (`old data` in the block).
9. **Print the report** below as the reply.
10. **Files, only when the user asks for one.** Write it in the user's folder, next to their file, never over it, and say the full path of each file written:
    - `bounty-audit-<date>.csv`: one row per line with the original line number, the version, the Bountypedia page, the bin (settled, assumed, not settled), each price with its kind, source and date, and the candidate flags.
    - `bounty-audit-<date>.md`: the report below.
    - `bounty-audit-<date>-summary.md`: the one-page summary below. No cert numbers, no purchase prices, and no totals unless the user asks for them.

    A file of that name already there: add `-2`, `-3` to the new name. Never upload or share a file: the user shares it if they want.

Read `references/example.md` when you print the report for the first time: a worked example on four lines.

## The report

```
COLLECTION AUDIT                                                    <date>
FILE        <file name>, <n> lines read
SETTLED     <n> settled, <n> assumed (listed), <n> not settled (listed, not valued)

LINES       line <n>: <code> <name>, <version>, <language>, x<quantity> [<label>] | <amount, kind, market, data <date>> | <the next market> | <phrase of the bounty skill>
VALUE       exact versions only, one line per market, never added together
  US        <amount>  TCGplayer market price = recent sales average, <n> lines   data <date>
  EU        <amount>  Cardmarket trend, <n> lines                                data <date>
  JP        <amount>  Yuyu-tei retail asking prices (asks, not sales), <n> lines   read <date>
  NOT PRICED  <n> lines: graded, promo, vintage, other language, no recent sales
  APP SAID  <amount>  app value (user-supplied), same <n> lines, for comparison

CONCENTRATION
  Top 1 <x>% | top 5 <x>% | top 10 <x>% of the valued total on <market>
  By character: <name> <x>%, <name> <x>% | by language: <x>% English, <x>% Japanese | raw <x>%, graded <x>%, sealed <x>%

SELL CANDIDATES    line <n>: <card, version> | <reason, fact, date> | best net <amount> on <venue>
GRADE CANDIDATES   line <n>: <card, version> | price <amount> | break-even: bounty-grade
RISKS              <fact>: <amount>, <share>
NOT SETTLED        line <n>: <text as written> | pages to compare: <the pages bounty.py prints> | <the question>
NEXT               <one step> | <the questions of the one round, in one line>
SOURCES            <source, kind of number, date> ; <the next source>
Card list of <date of the index>. Estimate from public data, not financial advice. A total is the sum of reference prices, not what a sale of everything would pay: fees, postage and time are not deducted. Nothing was bought, sold or listed.
```

One-page summary, for a file the user asked for:

```
COLLECTION SUMMARY                                                  <date>
<n> cards, <n> exact versions, <n> still to identify
Value on <market>: <amount | not shown>, <kind of number>, data <date>
Biggest lines: <card, version> ; <card, version> ; <card, version>
Concentration: top 5 lines = <x>% of the value
To do: identify <n> lines | check <n> high-value cards | <n> grade candidates | <n> sell candidates
Made with The Bounty skills (unofficial). Card pages: bountypedia.com
Estimate from public data, not financial advice.
```

## Never

The `Never` list of the bounty skill applies in full. This skill adds:

- Never price a line that is not settled. It stays out of the totals.
- Never guess a version to make a total look complete.
- Never call an ask a sale, and never add asks to numbers built on sales.
- Never add markets together, and never price a Japanese card with an English number or the reverse.
- Never value a slab at the raw price or a raw card at a graded price.
- Never change, upload, publish or share the user's file. A file of this skill is written only on request, in the user's folder.
- Never list, sell, send to grading or message a buyer. Candidates only: the user acts, one card at a time.
- Never log in to an app or a marketplace on the user's behalf.
- Never encourage opening sealed product in the collection to "unlock value". Pack math is a warning (bounty-sealed).
- Never forecast, and never suggest borrowing against a collection.

## Hand-over

- Every line: bounty first.
- Japanese shop prices: bounty-japan. Promos, prize cards, vintage: bounty-promo. Boxes: bounty-sealed.
- Net on a sale and the venues: bounty-net. The listing: bounty-sell.
- Grade candidates: bounty-grade. Authenticity and slabs: bounty-check.
- One card in depth: bounty.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
