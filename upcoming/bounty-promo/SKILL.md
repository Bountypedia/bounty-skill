---
name: bounty-promo
description: >-
  Promo, tournament and event cards of the One Piece Card Game (OPTCG), and
  vintage One Piece promos back to 1999: Flagship Battle, Championship, Treasure
  Cup and store event prizes, magazine and movie promos, serial-numbered prize
  cards. Says how and when the card was distributed (Bountypedia index), the
  print run or serial count when a source gives it, a thin-market price as a
  range with the number of sales and their dates, never one number, and the
  facts for sell now or hold, re-issues included. Use when the user says "what
  is this promo worth", "One Piece promo card value", "I won this at a
  Flagship", "winner card", "top 8 prize card", "Treasure Cup", "magazine
  promo", "serial numbered Luffy", "Dodgers Luffy", "is this promo rare",
  "Carddass promo". Unofficial. Estimates only; nothing is bought or sold
  without your yes.
license: MIT
compatibility: >-
  Works as a method with no tools. The specialist tools it calls need Python 3.8+
  (standard library only) and network access to tcgcsv.com,
  downloads.s3.cardmarket.com, yuyu-tei.jp and www.ecb.europa.eu.
---

# bounty-promo

Promo, tournament and event cards of the ONE PIECE CARD GAME (unofficial project), and One Piece promos from 1999 on.
It answers three questions: how this exact card reached people and when, how many exist when a source says so, and what it has sold for, as a range with a count and dates.
These cards trade rarely. One number would be a guess, so the skill never prints one.

## Commands

No script of its own. It runs the specialists' tools from the pack root. Every tool takes `--json`. `prices.py` and `japan.py` read the network politely (daily cache, a pause between requests, stop on a block) and take `--offline` to read the cache only; `costs.py` does the same for exchange rates. `cardid.py`, `fakecheck.py` and `grade.py` never open a connection. Where the interpreter is named `python3`, use that name. Installed side by side in a skills folder, the same scripts sit at `../bounty/scripts/cardid.py` and so on, relative to this skill's folder. If a specialist is not installed, say so and do its part of the method by hand.

```bash
# every version of a code, with the distribution text of each promo
python skills/bounty/scripts/cardid.py code P-001
python skills/bounty/scripts/cardid.py code OP06-069

# a prize family, a vintage promo, a Japanese listing title
python skills/bounty/scripts/cardid.py set optcg/flagship-battle
python skills/bounty/scripts/cardid.py code C-A2
python skills/bounty/scripts/cardid.py parse "ワンピースカード フラッグシップ 優勝 レイジュ OP06-069 PSA10"

# English printings that TCGplayer and Cardmarket list, promo group added by hand
python skills/bounty/scripts/prices.py card OP06-069 --groups OP-PR

# Japanese shop asking price and buy-list price, promo pages included; the words of a listing
python skills/bounty-japan/scripts/japan.py card OP06-069 --all-sets
python skills/bounty-japan/scripts/japan.py terms --find 優勝

# a population row the user read in their own browser (the counts here are placeholders)
python skills/bounty-grade/scripts/grade.py pop --g10 850 --g9 120 --total 1000 --grader psa --as-of 2026-12-21 --source "PSA pop report, my browser"

# the slab check before buying a graded prize card
python skills/bounty-check/scripts/fakecheck.py slab --grader psa --cert 12345678 --code OP06-069 --grade 10
```

Real output of the `parse` line on 2026-12-21: first candidate `op06-069-p2`, Vinsmoke Reiju, Super Rare (Parallel 2), with the reasons "fits 優勝; distribution fits フラッグシップ" and the text "Winner prize of the April 2024 Flagship Battles."

With no Python: open the card's page on bountypedia.com for the distribution text, and collect sold prices by hand as described in step 4.

## What the index knows

The Bountypedia index carries a distribution text on 899 cards (file generated 2026-12-21). Modern families, Japanese printings:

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

Limits to say out loud: the modern part of the index lists Japanese printings. English-region and other regional promos (stadium nights, Treasure Cup, regional championships, the Chinese and Korean prize cards) may be missing. When a card is not in the index, say "not in the Bountypedia index" and identify it from the card itself and from the TCGplayer product name: TCGplayer carries 24 English promo and event groups (2026-12-21).

## The steps

1. **Exact card.** The code is the weakest clue on a promo: P-001 exists as the 2022 promotion pack card, as a Championship Set card, as a 7-Eleven card and as a prize drawn for 30 television viewers, each with its own price. OP06-069 has five versions in the index, one of them the winner prize of the April 2024 Flagship Battles. Settle: code, name, the stamp or the text of the prize tier (winner, finalist, top 8, top 16, participation), the event or product, the year, the language and region, the serial number if printed, raw or graded.
   Ask for a photo of the front, the back and a close-up of the stamp and the serial. If two versions still fit, show both with their pages and do not price.
2. **How it was distributed and when** (bounty). Quote the index text and the date as they are. Add the tier logic: a card given to every player of a season is not a card given to one winner per store. Flagship Battle prizes come in three tiers: participation, best 8, winner (official Asia events page, secondary read).
3. **How many exist.** Print a number only with its source and date. Known figures from the sources read:
   - A serial number printed on the card is the count for that card: the ST01 Luffy top prize is numbered out of 700, a Korean top prize ST01-001 out of 77.
   - Dodgers Luffy stadium promo: 40,000 printed, 12,293 graded by PSA, 10,340 of them PSA 10 (Sports Illustrated, secondary read).
   - A prize drawn for 30 viewers (P-001, Parallel 5) has a stated count of 30 in its distribution text.
   - Bountypedia's Flagship pages give counts for some prize cards. Link the page instead of quoting from memory.
   Otherwise write "print run: not published". Never write "rare" without a count or a distribution fact.
4. **Price, the thin-market way.**
   - Sources in order: sold prices on the same version, language and grade; then bounty for English promos that TCGplayer lists (market price = recent sales average, which can be empty); then bounty-japan for a Japanese shop asking price and buy-list price; then asks, labelled as asks.
   - Sold prices for most promos are not in any open file. The user brings them: results they read in their own browser on a marketplace or an auction house, pasted with the date, the price, the currency, the grade and the venue. Label them `user-supplied`.
   - Print: the lowest and highest sale, the number of sales, the first and last date, the median when there are at least 3. Fewer than 3 sales: write `thin` and give no median. No sale in 90 days: write `stale`.
   - Never mix languages or grades in one range. A PSA 10 range and a raw range are two lines.
   - Convert only with a dated rate and print it.
5. **Re-issue history, as facts** (bounty lists the later printings of a card with their dates). Promo art has come back in Premium Card Collection boxes and in the PRB "The Best" boosters. A re-issue is a different version with its own price; say which one the user holds.
6. **Sell now or hold: the facts, then the user's rule.** The skill gives no forecast. It lists what is known and applies the rule the user states.
7. **Print the block.** Hand over to bounty-sell for the venue and the listing, to bounty-grade for a raw card above about US$ 50, to bounty-check before any purchase.

## What thin looks like

- One PSA 10 promo on SNKRDUNK, the Dortmund Luffy ST13-003: 289,000 yen on June 1, 536,142 yen on June 9, 375,000 yen on June 15, 2026. Three sales in two weeks, the highest about 86% above the lowest.
- PSA 10 Vinsmoke Reiju OP06-069, the 2024 Flagship winner card: 81,274 yen on 2026-10-07 and 115,362 yen at another date (secondary read).
- Japanese Flagship winner cards have been quoted at 700,000 yen and up near mint, with a shop buy-list at 600,000 yen; the ST21-014 Luffy winner card at about 386,000 to 390,000 yen on 2026-10-07 (secondary reads). Quotes of this kind are asks or shop prices until a sale is shown.
- A promo can have no price at all. On 2026-12-20 TCGplayer listed an English "Vinsmoke Reiju (Treasure Cup 2024)" with no price row: nothing listed and nothing sold recently. The base card of the same code stood at US$ 0.47 and its alternate art at US$ 14.67 (bounty output, 2026-12-21). That Treasure Cup card is an English-region prize and is not in the index.
- A magazine promo can trade often enough for an average: the Mihawk promo from PSA Magazine, average sale US$ 106.82 on TCGplayer in August 2026 (secondary read).
- Top prizes sell at auction houses: US$ 713,700 for the 2024 Chinese Year One World Championship first place Luffy (Goldin, closed 2026-08-10, buyer premium included), US$ 440,420 for the Korean serial 001/077 top prize (Goldin, 2026-05-17), US$ 59,100 for an ST01 Luffy top prize out of 700 in PSA 10 (2026-02-05).

## Facts that bear on sell now or hold

| Fact to look up | Why it matters | Dated example |
| --- | --- | --- |
| Is the card still being given out | Supply is still arriving while the event season runs. | Read the event dates in the distribution text. |
| Has the art been re-issued | A later printing gives buyers a cheaper way to own the art. The original remains a separate item. | Later printings are listed by bounty with their dates. |
| Print run and graded population | A large run with a high share of top grades leaves no scarcity in the grade. | Dodgers Luffy PSA 10: US$ 3,500 on 2025-07-21, US$ 990 on 2025-10-03 (secondary read). |
| Number of sales in the last 30 and 90 days | Decides whether a quoted price can be reached this month. | The ranges above. |
| Tie-in news | Crossover and media dates bring buyers for a time. | BVB Luffy promo US$ 802.98, Dodgers Luffy 010 US$ 1,427.42, TCGplayer market prices on 2026-09-17. |
| Card still legal for play | A prize version of a playable card loses its players at rotation. | Rotation by block introduced in April 2026 (secondary source). |

Then the rule. Examples of rules a user can state: "sell when the net covers my trip", "keep one, sell the second", "sell if a re-issue is announced". The output says "under your rule".

## Vintage promos, 1999 to 2023

- The index covers the vintage lines with their promo sets and distribution texts. Numbering is confusing across parallel series, and reprint packs exist (Carddass Hyper Battle Treasure Pack Vol. 1 and Vol. 2, 2001 and 2002): settle the series and the printing before any price.
- Public price data is poor. Points found: Luffy 1, Carddass Hyper Battle First Stage (1999), raw from US$ 815.14 to US$ 995.24 and a PSA or BGS 9 at about US$ 9,802.92 (TCGTalk, May 2026, secondary read).
- Asks seen on eBay are not sales: a 1999 holo Luffy at US$ 3,200, and a 2001 lot at US$ 5,117.85 that ended unsold.
- Condition scarcity is real on these cards: one 2002 Luffy holo had a PSA 10 population of 3 and a 37.5% gem rate, against 85% to 90% on modern manga rares. Hand over to bounty-grade with that in mind.

## Output

```
PROMO CHECK                                                 <date>
CARD        <code> <name>
VERSION     <rarity and parallel>, <prize tier or product>, <language and region>, <raw + condition | grader + grade>   [confirmed | ASSUMED]
HOW         <distribution text from the index, quoted>   <year, month>
COUNT       <serial x/y | print run n (source, date) | not published>
PRICES      exact version, language and grade
  SOLD      <low> to <high>, <n> sales, <first date> to <last date>, median <amount | thin: no median>   (<source or user-supplied>)
  SHOP      <amount> retail asking price | buy-list <amount>   (an ask, not a sale)   read <date>
  LISTED    <amount> lowest listing (an ask)                    data <date>
RE-ISSUES   <later printings with dates | none in the index as of <date>>
FACTS       <still distributed or ended; graded population; sales in 30 and 90 days; play status>
VERDICT     <SELL HERE AT <Y> on <venue>, net <N> | HOLD under your rule: <rule> | NO RELIABLE PRICE: bring <what>>
  Assumes     <version, grade, venue, rule>
  Changes if  <a sale outside the range; a re-issue announced; the stamp turns out to be another tier>
CONFIDENCE  <high | medium | low>: <number of sales and their age>
SOURCES     <source, kind of number, date> ; ...
PAGE        https://bountypedia.com/<en|fr|es|it>/one-piece/<era>/<line>/<set>/<slug>/
Estimate, not financial advice. Nothing was bought, bid on or listed.
```

## Never

- Never price a bare code. On promos the code is shared by cards with very different prices.
- Never print one number for a thin market. Range, count, dates.
- Never call an ask a sale. Shop prices, buy-lists and lowest listings are labelled.
- Never write "rare", "limited" or a print run without a source and a date.
- Never mix languages, regions or grades in one range.
- Never forecast. Sell now or hold is the user's rule applied to dated facts.
- Never act: no bid, no offer, no listing, no message to a seller. The user acts after their own yes.
- Never open, fetch or drive eBay pages. Never scrape a marketplace, an auction house or a population report behind a login.
- Never encourage opening packs or boxes to find a promo. Buy the card that is known, at a known price, in a known condition.
- Never say a prize card or a slab is authentic. Run bounty-check and print the risk signs; for a slab, compare the cert record with the item.

## Hand-over

- Version, distribution text, later printings: bounty.
- English promos on TCGplayer and Cardmarket: bounty. Japanese shop prices and buy-list: bounty-japan.
- Net after fees and the venue: bounty-net, then bounty-sell. Top prizes: auction-house consignment, see bounty-sell.
- Grade or sell raw: bounty-grade.
- Before buying any prize card or slab: bounty-check.
- One-screen verdict on a listing: bounty.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
