---
name: bounty-promo
description: >-
  One Piece Card Game (OPTCG) promo, tournament and event cards, and vintage
  One Piece promos back to 1999: Flagship Battle, Championship, Treasure Cup
  and store event prizes, magazine and movie promos, serial-numbered prize
  cards. Says how and when the exact version was given out (Bountypedia card
  list), the print run or serial count when a source gives it, a thin-market
  price as a range with the number of sales and their dates, never one number,
  and the dated facts for sell now or hold, re-issues included. Use when the
  user says "what is this promo worth", "One Piece promo card value", "I won
  this at a Flagship", "winner card", "top 8 prize card", "Treasure Cup",
  "magazine promo", "serial numbered Luffy", "Dodgers Luffy", "is this promo
  rare", "Carddass promo", or sends a photo or a listing of a promo card.
  Unofficial, by Bountypedia.
license: MIT
compatibility: >-
  Python 3.8+, standard library only. No script of its own: it needs the
  sibling skill bounty, and uses bounty-japan, bounty-grade, bounty-check and
  bounty-net when they are installed next to it. bounty.py reads tcgcsv.com,
  downloads.s3.cardmarket.com and www.ecb.europa.eu at most once a day;
  japan.py reads yuyu-tei.jp. With no network, allow these hosts or point
  BOUNTY_CACHE at a folder that holds their cache.
---

# bounty-promo

Promo, tournament and event cards of the ONE PIECE CARD GAME, and One Piece promos from 1999 on. Unofficial project by Bountypedia.

It answers three questions: how this exact version reached people and when, how many exist when a source says so, and what it has sold for, as a range with a count and dates. These cards trade rarely. One number would be a guess, so the skill never prints one for a thin market.

## The rules of the bounty skill

Read `<skill>/../bounty/SKILL.md` first: this skill adds a method to it and changes none of its rules. These rules apply here as written there: the three labels that `bounty.py` prints, one round of questions at most, the phrases for a missing number as the tools print them (`no data: <reason>`, `not checked yet`) and `not computed: <what is missing>`, the reference price, stops and calls of the deal check (`<skill>/../bounty/references/deal-check.md`), the four calls of the last sales (`<skill>/../bounty/references/prices.md`), every number with its site or region, its kind, its currency and the date of its data, its one ban on opening marketplace, shop and grader pages, its whole `Never` list, and its answer: the block (here the PROMO CHECK block below) is the whole reply, with at most one sentence before it and nothing after it, free text in the language of the user's message.

## The tools

`<skill>` is the folder that holds this SKILL.md. This skill has no script of its own: it runs the tools of the sibling skills, whose folders sit next to this one. Call each tool by its full path, with the real folder in place of `<skill>` and the whole path in quotes. Stay in the user's folder and do not change directory: file arguments (`--input`, `--file`) are read from there. Use python3; if that command does not exist (usual on Windows), use python or py -3. Each tool takes `--help`.

```bash
python3 "<skill>/../bounty/scripts/cardid.py" code OP06-069
python3 "<skill>/../bounty/scripts/cardid.py" set optcg/flagship-battle
python3 "<skill>/../bounty/scripts/cardid.py" parse --file listing.txt
python3 "<skill>/../bounty/scripts/bounty.py" card P-001 --lang jp --page p-001-p5 --raw
python3 "<skill>/../bounty/scripts/bounty.py" card OP06-069 --lang jp --page op06-069-p2 --grade "PSA 10" --sale 2026-10-07:81274 --sale 2026-11-01:115362 --sale 2026-11-20:98000 --currency JPY
python3 "<skill>/../bounty/scripts/links.py" comps --currency JPY --sale 2026-10-07:81274 --sale 2026-11-01:115362 --sale 2026-11-20:98000
python3 "<skill>/../bounty-japan/scripts/japan.py" card OP06-069 --all-sets
python3 "<skill>/../bounty-japan/scripts/japan.py" terms --find 優勝
python3 "<skill>/../bounty-grade/scripts/grade.py" pop --g10 850 --g9 120 --total 1000 --grader psa --as-of 2026-12-21 --source "PSA pop report, read by the user"
python3 "<skill>/../bounty-check/scripts/fakecheck.py" slab --grader psa --cert 12345678 --code OP06-069 --grade 10
python3 "<skill>/../bounty-net/scripts/costs.py" fx --from JPY --to USD --amount 98000
```

- `cardid.py code` lists every version of a code with its distribution text, its date and its page. It is the source of the HOW line.
- `bounty.py card` is the one source of the price lines and the links. Pass each flag only when someone stated the fact, and `--page` when the user matched a page. `--sale` repeats once per sale the user brought back, with `--currency`.
- `links.py comps` on the same sales prints the lowest and the highest sale, which the SOLD line needs: `bounty.py` prints the median line only.
- `listing.txt` holds the listing title the user pasted, in the user's folder or a temporary folder: user text never goes on the command line.
- The sales, the population counts and the cert number above are placeholders: the user gives them.

Real output of `cardid.py parse` on the Japanese title `ワンピースカード フラッグシップ 優勝 レイジュ OP06-069 PSA10`, 2026-12-21: first candidate `op06-069-p2`, Vinsmoke Reiju, Super Rare (Parallel 2), Flagship Battle, with the reasons `part of the name ("レイジュ") is in the text; fits "優勝"; distribution fits "フラッグシップ"`.

Exit codes of the sibling tools: 0 done; 2 the tool refused the input in one line, which starts with `STOP:`, `Error:`, `error:` or `fakecheck:` depending on the tool: fix the input or ask the user, never guess around it; 3 the site refused; 4 `--offline` and the page is not in the cache; 5 the network or the sandbox blocks a host; 1 from `cardid.py`: no card with that code in the card list; 1 from another tool: an unexpected failure, so say so and take no number from it. For 3, 4 and 5, print that part as `no data: <reason>`, name the host to allow, and go on with what is left. `bounty.py` prints its own `no data` lines and exits 0. A sibling skill not installed: say so, leave its part out and name what was not computed.

## What the card list knows

The Bountypedia card list carries a distribution text on 899 cards (file generated 2026-12-21). Modern families, Japanese printings:

| Family | Cards | Example of a distribution text |
| --- | --- | --- |
| Flagship Battle | 32 | ST01-001, Leader (Parallel 3): "Winner prize of the 2022 Flagship Battles." |
| Championship | 22 | ST01-013, Super Rare (Parallel 5): "Best 16 prize of the Championship 2022 qualifiers." |
| Store Tournaments | 27 | OP01-021, Uncommon (Parallel 2): "Winner prize of the September 2022 Standard Battles." |
| Flame-Flame Fruit Coliseum | 6 | OP15-002, Leader (Parallel 2): "Best 16 prize of the Flame-Flame Fruit Coliseum, held in Japan in October 2026." |
| Promotion Packs & Sets | 217 | P-001: "Came in Promotion Pack 2022, given to every player of the Flagship Battles from August 2022 to January 2023, in stores across Japan." |
| Standard Battle Packs | 74 | P-017, Promo (Parallel): "Came in Standard Battle Pack Vol.7, given to every player of the Standard Battles from March to May 2024, in stores across Japan." |
| Meet-ups | 38 | P-024: "Given to the players of the September 2022 Meet-up events." |
| Magazines & Books | 101 | P-006: "Came with the September 2022 issue of V Jump, on sale July 21, 2022." |
| Movies, Events & Campaigns | 58 | P-001, Promo (Parallel 4): "Given at 7-Eleven stores in Japan from August 18 to 31, 2023, for the purchase of two fried snacks or franks." |
| Anniversary Sets | 69 | OP05-119, Secret Rare (Parallel 8): "Came with the Japanese release of the English 2nd Anniversary Set, shipped in September 2025." |
| Premium Card Collection | 182 | OP01-001, Leader (Parallel): "Card of the Premium Card Collection 25th Edition box, sold from January 2023." |

Vintage promo sets include the Carddass Hyper Battle promotional cards (29 cards; C-A2 Zoro: "Included inside the Piece 2 DVD & Video Release"), the Jump Festa cards of 2000 and the promos of the 2002-2005 card game (74 cards).

Limits to say out loud: the modern part of the card list holds Japanese printings. English-region and other regional promos (stadium nights, Treasure Cup, regional championships, the Chinese and Korean prize cards) may be missing. When a card is not in the list, say "not in the Bountypedia card list" and identify it from the card itself and from the TCGplayer product name that `bounty.py card --lang en` prints: TCGplayer carries 24 English promo and event groups (2026-12-21).

## The steps

1. **The exact version.** The code is the weakest clue on a promo: P-001 exists as the 2022 promotion pack card, as a Championship Set card, as a 7-Eleven card and as a prize drawn for 30 television viewers, each with its own price. OP06-069 has five versions in the card list, one of them the winner prize of the April 2024 Flagship Battles. Settle: code, name, the stamp or the text of the prize tier (winner, finalist, top 8, top 16, participation), the event or product, the year, the language and region, the serial number if printed, raw or graded. Ask for a photo of the front, the back and a close-up of the stamp and the serial. Run `cardid.py code` and give the pages of every version that fits; the user compares the pictures. Two versions still fit: show both with their pages and price neither.
2. **How it was given out and when.** Quote the distribution text of `cardid.py code` and its date as they are. Add the tier logic: a card given to every player of a season is not a card given to one winner per store. Flagship Battle prizes come in three tiers: participation, best 8, winner (official Asia events page, secondary read).
3. **How many exist.** Print a number only with its source and date. Known figures from the sources read:
   - A serial number printed on the card is the count for that card: the ST01 Luffy top prize is numbered out of 700, a Korean top prize ST01-001 out of 77.
   - Dodgers Luffy stadium promo: 40,000 printed, 12,293 graded by PSA, 10,340 of them PSA 10 (Sports Illustrated, secondary read).
   - A prize drawn for 30 viewers (P-001, Parallel 5) has a stated count of 30 in its distribution text.
   - A population row the user read on the grader's site goes through `grade.py pop`, with the date and the source the user gives.

   Otherwise write "print run: not published". Never write "rare" without a count or a distribution fact.
4. **Price, the thin-market way.**
   - Sources in order: sold prices of the same version, language and grade; then the lines of `bounty.py card` for an English promo that TCGplayer lists (market price = recent sales average, which can be empty); then `japan.py card --all-sets` for a Japanese shop asking price and buy price; then asking prices, labelled as asks.
   - Sold prices for most promos are in no open file. The user opens the sold-listing links of `bounty.py card` in their own browser and brings back each sale with its date, price, currency, grade and venue. Run `bounty.py card` again with `--sale` and `--currency`, and `links.py comps` on the same sales. Label them `user-supplied`.
   - SOLD prints the lowest and the highest sale, the number of sales, the first and last date, and the median only under the call `usable`. Under any other call, the phrase of the bounty skill for that call, and no median.
   - A Cardmarket line of `bounty.py` on a Japanese promo names an expansion and a rank (`printing 1 of 1 of MIXED`), never a version. On a prize version (winner, top 8, serial number, a count in the distribution text) leave it out: `no data: the price files do not separate prize versions`.
   - Never mix languages or grades in one range. A PSA 10 range and a raw range are two lines. Convert only with a dated rate (`costs.py fx`) and print it.
5. **Re-issues, as facts.** `cardid.py code` lists the later printings of a code with their sets and dates. Promo art has come back in Premium Card Collection boxes and in the PRB "The Best" boosters. A re-issue is a different version with its own price; say which one the user holds.
6. **Sell now or hold: the facts, then the user's rule.** No forecast. List what is known (the table below) and apply the rule the user states. The call is one of the deal check: `SELL HERE AT <Y> on <venue>, net <N>` (net from `costs.py compare` of bounty-net), `HOLD: <reason>`, with the words "no reliable price" when there is no usable reference, or `no call yet: <what is missing>`. Print VERDICT only when the user asks whether to sell or hold.
7. **Print the block.** Hand over to bounty-sell for the venue and the listing, to bounty-grade for a raw card above about 50 USD, and to bounty-check before any purchase.

## What thin looks like

Dated facts to quote as written, with their source. Each is the price of one version at one grade, never of the user's card.

- One PSA 10 promo on SNKRDUNK, the Dortmund Luffy ST13-003: 289,000 JPY on 2026-06-01, 536,142 JPY on 2026-06-09, 375,000 JPY on 2026-06-15. Three sales in two weeks, the highest about 86% above the lowest.
- PSA 10 Vinsmoke Reiju OP06-069, the 2024 Flagship winner card: 81,274 JPY on 2026-10-07 and 115,362 JPY at another date (secondary read).
- Japanese Flagship winner cards have been quoted at 700,000 JPY and up near mint, with a shop buy price at 600,000 JPY; the ST21-014 Luffy winner card at about 386,000 to 390,000 JPY on 2026-10-07 (secondary reads). Quotes of this kind are asks or shop prices until a sale is shown.
- A promo can have no price at all. On 2026-12-20 TCGplayer listed an English "Vinsmoke Reiju (Treasure Cup 2024)" with no price row: nothing listed and nothing sold recently. The base card of the same code stood at 0.47 USD and its alternate art at 14.67 USD (TCGplayer market prices). That Treasure Cup card is an English-region prize and is not in the card list.
- A magazine promo can trade often enough for an average: the Mihawk promo from PSA Magazine, average sale 106.82 USD on TCGplayer in August 2026 (secondary read).
- Top prizes sell at auction houses: 713,700 USD for the 2024 Chinese Year One World Championship first place Luffy (Goldin, closed 2026-08-10, buyer premium included), 440,420 USD for the Korean serial 001/077 top prize (Goldin, 2026-05-17), 59,100 USD for an ST01 Luffy top prize out of 700 in PSA 10 (2026-02-05).

## Facts that bear on sell now or hold

| Fact to look up | Why it matters | Dated example |
| --- | --- | --- |
| Is the card still being given out | Supply still arrives while the event season runs. | Read the event dates in the distribution text. |
| Has the art been re-issued | A later printing gives buyers a cheaper way to own the art. The original stays a separate version. | `cardid.py code` lists the later printings with their dates. |
| Print run and graded population | A large run with a high share of top grades leaves no scarcity in the grade. | Dodgers Luffy PSA 10: 3,500 USD on 2025-07-21, 990 USD on 2025-10-03 (secondary read). |
| Number of sales in the last 30 and 90 days | Decides whether a quoted price can be reached this month. | `links.py comps` counts the sales of the last 90 days. |
| Tie-in news | Crossover and media dates bring buyers for a time. | BVB Luffy promo 802.98 USD, Dodgers Luffy 010 1,427.42 USD, TCGplayer market prices on 2026-09-17. |
| Card still legal for play | A prize version of a playable card loses its players at rotation. | Rotation by block introduced in April 2026 (secondary source). |

Then the rule. Examples of rules a user can state: "sell when the net covers my trip", "keep one, sell the second", "sell if a re-issue is announced". The output says "under your rule".

## Vintage promos, 1999 to 2023

- The card list covers the vintage lines with their promo sets and distribution texts. Numbering is confusing across parallel series, and reprint packs exist (Carddass Hyper Battle Treasure Pack Vol. 1 and Vol. 2, 2001 and 2002): settle the series and the printing before any price. `bounty.py card` prints `no data: the price files cover the modern game only` and the sold-listing links.
- Public price data is poor. Points found: Luffy 1, Carddass Hyper Battle First Stage (1999), raw from 815.14 USD to 995.24 USD and a PSA or BGS 9 at about 9,802.92 USD (TCGTalk, May 2026, secondary read).
- Asks seen on eBay are not sales: a 1999 holo Luffy at 3,200 USD, and a 2001 lot at 5,117.85 USD that ended unsold.
- Condition scarcity is real on these cards: one 2002 Luffy holo had a PSA 10 population of 3 and a 37.5% gem rate, against 85% to 90% on modern manga rares. Hand over to bounty-grade with that in mind.

## The block

```
PROMO CHECK                                                         <date>
CARD        <code> <name>
VERSION     <rarity and parallel>, <prize tier or product>, <language and region>, <raw + condition | grader + grade>   [confirmed | ASSUMED: <why> | not settled]
HOW         <distribution text of cardid.py code, quoted>   <year, month>
COUNT       <serial x/y | print run n (source, date) | not published>
PRICES      exact version, language and grade
  SOLD      <lowest> to <highest>, <n> sales, <first date> to <last date>, median <amount> (user-supplied) | <a phrase of the bounty skill>
  FILES     <a price line of bounty.py card, as printed> | no data: <reason>
  SHOP      <amount> retail asking price | shop buy price <amount>   (an ask, not a sale), japan.py, read <date>
  LISTED    <amount> lowest listing (an ask), data <date>
RE-ISSUES   <later printings with their sets and dates | none in the card list as of <date>>
FACTS       <still given out or ended; graded population; sales in 30 and 90 days; play status>
VERDICT     <SELL HERE AT <Y> on <venue>, net <N> | HOLD: <reason> | no call yet: <what is missing>>
  Assumes     <version, grade, venue, rule>
  Changes if  <a sale outside the range; a re-issue announced; the stamp turns out to be another tier>
CONFIDENCE  <high | medium | low>: <number of sales and their age>
LINKS       <site>: <address, as bounty.py card prints it>
PAGE        <the page of the version in cardid.py code>
NEXT        <one step> | <the questions of the one round, in one line>
SOURCES     <source, kind of number, date> ; <the next source>
Card list of <date of the index>. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

The reply is always this PROMO CHECK block, never the block of `bounty.py` that starts with THE BOUNTY: its price lines go under FILES, its links under LINKS. Drop a line only when it does not apply.

A version that is not settled: VERSION carries `[not settled]`; one HOW line per version that fits, each starting with its slug, quoted from `cardid.py code`; COUNT and PRICES read `not computed: version not settled`, with no line under PRICES; PAGE lists the page of every version that fits; NEXT asks in one message for what is missing among the language, photos of the front, the back and the stamp, and the page that matches. For an English copy, the sentence before the block says that the card list holds Japanese printings, so an English promo may not be in it.

## Never

The `Never` list of the bounty skill applies in full. This skill adds:

- Never price a bare code. On promos the code is shared by cards with very different prices.
- Never print one number for a thin market: range, count, dates.
- Never call an ask a sale. Shop prices, shop buy prices and lowest listings are labelled.
- Never write "rare", "limited" or a print run without a source and a date.
- Never mix languages, regions or grades in one range.
- Never forecast. Sell now or hold is the user's rule applied to dated facts.
- Never read a population report behind a login: the user reads it and gives the counts.
- Never encourage opening packs or boxes to find a promo. The user buys the card that is known, at a known price, in a known condition.
- Never say a prize card or a slab is authentic. Run bounty-check and print the risk signs; for a slab, the user compares the cert record with the item.

## Hand-over

- Version, distribution text, later printings, price lines and links: bounty.
- Japanese shop prices and buy prices: bounty-japan.
- Net after fees and the venue: bounty-net, then bounty-sell. Top prizes: auction-house consignment, see bounty-sell.
- Grade or sell raw: bounty-grade.
- Before buying any prize card or slab: bounty-check.
- A promo inside a whole collection: bounty-audit sends it here.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
