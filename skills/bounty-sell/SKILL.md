---
name: bounty-sell
description: >-
  One Piece Card Game (OPTCG) cards the user holds, raw or graded, and wants
  to sell: compares the venues open to the user's country net of fees, states
  liquidity and timing as dated facts, sets the list price and the floor, then
  drafts the listing and the shipping plan for the user to post. Use when the
  user says "where should I sell this", "where to sell One Piece cards", "what
  will I net", "eBay or TCGplayer", "Cardmarket or eBay", "is it time to
  sell", "write my listing", "listing title", "how do I ship this card", or
  sends a photo of a card or a slab they hold and asks to list it, or asks for
  a listing in English, French, Spanish, Italian or Japanese. Unofficial, by
  Bountypedia.
license: MIT
compatibility: >-
  Python 3.8+, standard library only. No script of its own: it needs the
  sibling skills bounty, bounty-net and bounty-japan installed next to it.
  bounty.py reads tcgcsv.com, downloads.s3.cardmarket.com and
  www.ecb.europa.eu at most once a day; costs.py reads www.ecb.europa.eu;
  japan.py reads yuyu-tei.jp. With no network, allow these hosts or point
  BOUNTY_CACHE at a folder that holds their cache.
---

# bounty-sell

Where, when and how to sell a card of the ONE PIECE CARD GAME that the user holds. Unofficial project by Bountypedia.

The skill compares the venues open to the user's country net of fees, states liquidity and timing as dated facts, then drafts the listing and the shipping plan. The user posts the listing and ships the card.

## The rules of the bounty skill

Read `<skill>/../bounty/SKILL.md` first: this skill adds a method to it and holds no second version of its rules. Each rule below is the one of the bounty skill and applies here unchanged:

- a bare code has no price: the card is settled first, and `bounty.py` prints its label `[confirmed]`, `[ASSUMED: <why>]` or `[not settled]`;
- one round of questions at most (`<skill>/../bounty/references/deal-check.md`, the steps);
- which pages are printed, under `Page` or under `Pages to compare`, as `bounty.py` prints them;
- the last sales and the four calls of `links.py comps` (`<skill>/../bounty/references/prices.md`);
- the phrases for a missing number, as the tools print them (`no data: <reason>`, `not checked yet`), and `not computed: <what is missing>` of the deal check;
- the reference price and the stops of a deal check (`<skill>/../bounty/references/deal-check.md`);
- every number with its site or region, its kind, its currency and the date of its data, and amounts written as the tools print them (`140.54 USD`);
- the one ban on opening marketplace, shop and grader pages, and the rest of the `Never` list;
- the reply is the block, with at most one sentence before it and nothing after it, and free text is in the language of the user's message.

A card that is not settled gets the block of `bounty.py`, with its question. A plain "should I sell", with no question about a venue, a listing or shipping, is the deal check of the bounty skill.

## The tools

`<skill>` is the folder that holds this SKILL.md. This skill has no script of its own: it runs the tools of the bounty, bounty-net and bounty-japan skills, whose folders sit next to this one. Call each tool by its full path, with the real folder in place of `<skill>` and the whole path in quotes. Stay in the user's folder and do not change directory: file arguments (`--input`, `--file`) are read from there. Use python3; if that command does not exist (usual on Windows), use python or py -3. Each tool takes `--help`.

```bash
python3 "<skill>/../bounty/scripts/bounty.py" card OP05-119 --set OP-05 --art "alternate art" --lang en --raw --condition "Near Mint" --country US --page op05-119-p1
python3 "<skill>/../bounty/scripts/bounty.py" card OP05-119 --set OP-05 --art "alternate art" --lang en --raw --country US --sale 2026-12-01:142.00 --sale 2026-11-20:138.50 --sale 2026-11-02:145.00 --currency USD
python3 "<skill>/../bounty/scripts/cardid.py" code OP05-119
python3 "<skill>/../bounty-japan/scripts/japan.py" card OP01-120
python3 "<skill>/../bounty-net/scripts/costs.py" compare --price 140.54 --currency USD --venues tcgplayer,ebay-us,whatnot,local --shipping-charged 5 --shipping-cost 5
python3 "<skill>/../bounty-net/scripts/costs.py" compare --price 140.54 --currency USD --venues tcgplayer,cardmarket --price-at cardmarket=155.89
python3 "<skill>/../bounty-net/scripts/costs.py" net --venue custom --currency EUR --fee-rate 0.1 --price 155.89
python3 "<skill>/../bounty-net/scripts/costs.py" breakeven --venue tcgplayer --buy-price 140
python3 "<skill>/../bounty-net/scripts/costs.py" tables
```

- `bounty.py card` is the one source of the card, its pages, its prices and its links. Pass each flag only when someone stated the fact: the user, a listing, a photo or a slab label. `--sale` repeats once per sale the user brought back, with `--currency`.
- 140.54 USD is the TCGplayer market price of the printing "Alternate Art" of OP05 (data 2026-12-20) and 155.89 EUR its Cardmarket trend (printing 2 of 3 paired by rank, data 2026-12-21), both printed by `bounty.py card`. The Cardmarket reference is the trend, else the avg30, never the avg7 (`<skill>/../bounty/references/deal-check.md`, the reference price). The sales, the shipping amounts, the buy price and the fee rate are placeholders: the user gives them.
- `bounty.py`, `japan.py` and `costs.py compare` take `--offline` to read their cache only. `costs.py net` and `breakeven` open no connection.

Exit codes of the sibling tools: 0 done; 2 the tool refused the input in one line, which starts with `STOP:`, `Error:`, `error:` or `fakecheck:` depending on the tool: fix the input or ask the user, never guess around it; 3 the site refused; 4 `--offline` and the page is not in the cache; 5 the network or the sandbox blocks a host; 1 from `cardid.py`: no card with that code in the card list; 1 from another tool: an unexpected failure, so say so and take no number from it. For 3, 4 and 5, print that part as `no data: <reason>`, name the host to allow, and go on with what is left. `bounty.py` prints its own `no data` lines and exits 0. A sibling skill not installed: say so, leave its part out and name what was not computed.

## The steps

One round of questions at most, then the block.

1. **The card.** Settle it as the bounty skill does, with `bounty.py card`. In the same message ask four things: whether the card is in the user's hands now; their country; the defects of the copy, with photos of the front and the back under direct light; their own rule if they have one (a cost to recover, a minimum net).
2. **In hand or not.** A card at the grader, in the post, pre-ordered or not yet won is not held: IN HAND is `NOT YET`, PLAN is `HOLD`, and DRAFT and SHIPPING are left out. The bounty skill never helps list a card the user does not hold yet. No answer after the one round: `yes (assumed)`. In the reply that asks, before the answer: IN HAND reads `not computed: waiting for your answer` and PLAN `no call yet: waiting for the answers of the one round`.
3. **The condition.** Each defect with its place: "whitening, back, top right corner", "print line across the art", "light surface scratch on the foil". Between two condition grades, use the lower one. The price files are prices of a clean copy: give no discount of your own, as the bounty skill says.
4. **The reference price** of the printing, by the table of the bounty skill (`<skill>/../bounty/references/deal-check.md`, the reference price), read with the region of the venue in place of the buyer's: part 2 of `bounty.py card`, run with `--country`, then the last sales when the table asks for them (`--sale` and `--currency` on the same command). For a Japanese card sold in Japan, `japan.py card` adds the shop buy price: what one shop pays today for a clean copy. Its retail asking price is never a reference.
5. **The venues net of fees.** Take the venues of the user's country in the table below, drop those that cannot list the card, and run `costs.py compare`. `--price` is the reference price in `--currency`, `--price-at <venue>=<amount>` gives a venue its own reference in its currency, and the shipping amounts go in when the user gave them. No country: VENUES is `no data: country not given` and NEXT asks for it. No reference: `no reference yet`. A venue under "Not computed" needs its fee from the user (`--fee-rate-at <venue>=<rate>`). A venue with no fee table (`custom` below) goes through `net --venue custom`, with the rate the user reads on its fee page. Copy the status of each fee line (`third-party, verify`) and the date it was checked, which `tables` prints.
6. **Liquidity.** One entry per venue: the number built on sales of this printing there, with its date; or the flag `bounty.py` prints (`no recent sales`, `few copies listed`, `moving or thin market`); or the count of the last sales brought back; or `not checked yet`; or `no data: <reason>` for a venue no price file covers. Count the sales, not the listings.
7. **Timing.** The dated facts that bear on this card, each with its date and its source, never a forecast: every later set that `cardid.py code` lists for this code, with its release date; a reprint announcement, a rotation date or a population count the user read on the official page, labelled `user-supplied`; a fact of the timing notes. Read `references/timing.md` when the user asks whether it is time to sell, or when a reprint, a rotation, a release or a graded population bears on the card.
8. **The plan.** The venue is the one the user chose, otherwise the one with the highest net among the venues whose liquidity entry shows sales. Y is the reference price on that venue. The floor is the list price at which the net equals the user's own rule: the BREAK-EVEN SALE PRICE of `costs.py breakeven --venue <venue> --buy-price <the cost to recover or the minimum net>`. PLAN follows the deal check of the bounty skill: `SELL HERE AT <Y> on <venue>, net <N>`; `HOLD` when Y is under the floor, when there is "no reliable price" or when the card is not in hand, never on a forecast; `no call yet: last sales not checked` while the sales the reference needs are missing, or while no venue was chosen and none shows sales; `no call yet: waiting for the answers of the one round` before the answer.
9. **The draft**, for a card in hand: a title, a description and a photo list, in the language of the venue, not of the user's message. It states the code, the name, the version words, the language and the condition, and the defects come before any selling point. Read `references/listing.md` when you write it: it holds the title formula and the description template in English, French, Spanish, Italian and Japanese.
10. **The shipping plan**, for a card in hand. Read `references/shipping.md` when you write it: it holds the packing and the sending by value band, and the rules for every parcel.

Read `references/example.md` when a line of the block is unclear: it is the block filled with the tool output of 2026-12-21.

## Venues by country

| The user is in | Venues to compare | Notes |
| --- | --- | --- |
| United States | `tcgplayer`, `ebay-us`, `whatnot`, `local` | TCGplayer lists English cards only. |
| European Union | `cardmarket`, `local`, the user's eBay site as `custom` | |
| United Kingdom | `ebay-uk`, `cardmarket`, `local` | Whether Cardmarket accepts sellers from the user's country is not verified here: the user checks first. |
| Japan | `mercari-jp`, `snkrdunk`, Yahoo! Auctions as `custom`, the shop buy price of `japan.py card` | A shop buy price is an instant sale with no venue fee: compare it with the net of the other venues. |
| Singapore, Malaysia, Philippines, Australia, elsewhere | eBay and local shops or groups, as `custom` and `local` | No fee table for regional platforms in this pack: the user gives the fee and the tool labels it `user-supplied`. |
| Any country, a trophy or serial-numbered card at the top end | Auction-house consignment, as `custom` | The public records were set there: 713,700 USD at Goldin (closed 2026-08-10), 440,420 USD at Goldin (2026-05-17), 315,600 USD on Alt (December 2025). The user asks the house for its seller commission in writing. |

`compare` prints what each venue is good for. Its ranking is on what the user keeps: it does not rank how fast the card sells or how safe the sale is. Say so under `Assumes`.

## The block

```
SELL PLAN                                                           <date>
CARD        <code> <name>, <art as the user names it>, <set>, <language>, <raw + condition | grader + grade>   [confirmed | ASSUMED: <why>]
            Page: <the page the user matched>   |   Pages to compare: <every page of the set of each candidate, one per line>
IN HAND     yes | yes (assumed) | NOT YET: <where the card is> | not computed: waiting for your answer
PRICES      <amount>   <kind of number>, <site or region>, <printing and how it was matched>, data <date>
            Last sales: <median>, <n> sales from <first date> to <last date>, user-supplied | <a phrase of the bounty skill>
VENUES      <venue>: sale <amount> -> net <amount>   fees <amount>, <status of the fee lines>, checked <date>
            Not computed: <venue>, <the fee the tool asks for>
LIQUIDITY   <venue>: <the entry of step 6>
TIMING      <fact>, <date>, <source>   |   no dated fact for this card
PLAN        SELL HERE AT <Y> on <venue>, net <N>. Floor <amount | none: no rule given>   |   HOLD: <reason>   |   no call yet: <what is missing>
  Assumes     <country, condition, shipping, payout currency, fee lines not read on the official page>
  Changes if  <two or three concrete things>
DRAFT       <title>
            <description>
            Photo list: <the photos to take>
SHIPPING    <band>: <packing>, <sending>
LINKS       <site>: <address>
NEXT        <one step> | <the questions of the one round, in one line>
Card list of <date of the index>. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

CARD, PRICES and LINKS are copied from parts 1 and 2 and from LINKS of `bounty.py card`, one price line per region as it prints them. NEXT is one step: the user reads the draft, corrects it and posts it.

## Never

The `Never` list of the bounty skill applies whole. This skill adds:

- Never write a draft that hides a defect, uses a stock picture for a single card, or borrows the version words of another printing.
- Never relist, reprice, answer a buyer or buy postage: the user does it.
- Never count a pre-ordered card, a card at the grader or a drop-shipped card as held.
- Never suggest shill bids, fake scarcity or buying up copies to move a price.
- Never draft a listing for a box break, a razz or a mystery lot.
- Never write a lower value on a customs form.

## Going further

Two more skills of the pack answer a question that comes before a sale: **bounty-grade** (grade it or sell it raw, for a raw card whose reference price is above about 50 USD) and **bounty-check** (the card-in-hand checks, the slab check). When a skill of the pack is not installed, say so, leave its part out and name what was not computed. A whole collection is sold card by card: one block per card, and **bounty-audit** lists the candidates first.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
