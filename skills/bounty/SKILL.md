---
name: bounty
description: >-
  Use when the user asks about a One Piece Card Game (OPTCG, One Piece TCG)
  card or sealed product: what a code such as OP05-119, ST01-012, P-001 or
  C-A2 is, which version or printing they hold, "how much is this card worth",
  "price of OP05-119", what it last sold for, a PSA 10 price, the price of a
  booster box or a case, "is this price fair", "is this a good deal",
  "TCGplayer vs Cardmarket", or "find the cheapest listing". Also when they
  send a card photo, a slab, or a listing from eBay, Cardmarket, TCGplayer,
  Mercari, Yahoo Auctions, SNKRDUNK, Yuyu-tei or Cardrush, or type "bounty
  OP05-119". Finds the exact card, the real price and the cheapest listing.
  Unofficial, by Bountypedia.
license: MIT
compatibility: >-
  Python 3.8+, standard library only. cardid.py and links.py open no
  connection. prices.py reads tcgcsv.com, downloads.s3.cardmarket.com and
  www.ecb.europa.eu at most once a day: in a sandbox with no network, allow
  these three hosts.
---

# The Bounty

Three actions for any card of the ONE PIECE CARD GAME. Unofficial project by Bountypedia.

1. **Find the card.** The exact version behind a code, a name, a photo or a listing title, with its Bountypedia page.
2. **Find the real price.** What the daily price files say, then the last sales on the sites where the card trades.
3. **Find the cheapest listing.** The cheapest asking price in the files, then the search among the listings for sale now.

The skill reads, computes and prepares links; the user opens the links and does the buying and the selling.

**The rule above the others: a price belongs to one printing of one card, in one language, raw or at one grade. A bare code has no price.** On 2026-12-20 the code OP05-119 was ten English products on TCGplayer, from 19.66 USD to 13,000.00 USD.

Three words, one meaning each:

- **version**: one row of the Bountypedia card list (base, Parallel, Parallel 2, Reprint), with its page. The list is the Japanese catalogue.
- **printing**: one price row on TCGplayer or Cardmarket.
- **art**: the name collectors use (alternate art, manga, SP, wanted poster). TCGplayer product names carry it, the card list does not: no tool ties an art to a page, only the picture does.

## The tools

Three Python files in `scripts/`, nothing to install. Paths are relative to the folder of this file: run the tools from there. Use `python3` where `python` is not Python 3. Each tool takes `--json` and `--help`.

```bash
python scripts/cardid.py code OP05-119                # every version of a code, with its page
python scripts/cardid.py code OP05-119 --set prb-01   # the pages of one set
python scripts/cardid.py parse "<listing title>"      # from a listing title, in any language
python scripts/cardid.py search "shanks"              # from a name
python scripts/prices.py card OP05-119                # every printing on TCGplayer and Cardmarket, dated
python scripts/links.py card OP05-119 --version manga --grade "PSA 10" --lang jp   # the pages the user opens
python scripts/links.py comps --currency JPY --sale 2026-12-10:16200 --sale 2026-11-28:15800 --sale 2026-11-02:17000
```

`--lang` is `jp` or `en`, or `chinese`, `korean`, `french`, `thai`, `other`. Leave `--grade` out for a raw card. `cardid.py` and `links.py` open no connection. `prices.py` reads three public sources at most once a day (`--offline` reads its cache only; `--currency EUR` converts with the dated ECB rate). When Python is missing or a source is blocked, print that line as `no data` with the reason, name the host to allow, and go on with what is left.

## Which action for which request

| The user gives | Do |
| --- | --- |
| A bare code: "bounty OP05-119" | Action 1, then `prices.py card`. The card is not settled. |
| A name with no code | `cardid.py search <name>`, the name alone. Show the codes it prints with their sets; above 20 entries ask for the set or one more word. Then ask which code is printed on the card. |
| "How much is it worth", "last sold" | Actions 1 and 2. |
| "Find the cheapest", "where can I buy it" | Actions 1 and 3, with action 2 as the yardstick. |
| A listing or a price: "good deal?", "should I buy", "should I sell" | The deal check. A price with no card: ask for the card first. |
| A photo of a card | Read the code, the language of the text, any stamp or serial number, and say what could not be read. An art read on a photo is `[ASSUMED]`, never `[confirmed]`. |
| A slab or a cert number | Read the grader, the grade and the cert number; ask for the code when the label does not show it. Add `--grader <grader> --cert <number>` to `links.py card`: it prints the grader's own lookup page, for the user to open. The price is the last sales at that grade. |
| A listing link | Do not fetch it. Ask for the pasted text or a screenshot, then `cardid.py parse` on the title. |
| A card from before 2022 (C-A2) | Action 1. `no data: the price files cover the modern game only`. The price is the last sales only. |
| Another language than English or Japanese | `links.py card <code> --lang chinese` (or `korean`, `french`, `thai`, `other`): the eBay searches only. `no data: the price files hold English and Japanese cards only`. No number of an English or Japanese printing anywhere in the reply. |
| A box or a case | Ask for the set code and the language. `prices.py sealed <set>`: each product with its market price and its low, dated. Line 1 is `<set> <product>, <language>, sealed`. |
| Two cards in one message | One block per card. |

## Settling the card

A price needs three things: the version, the language (English, Japanese or another) and raw or graded (grader and grade). Ask for what is missing in one message, with the user's country when a cost or a region depends on it. After that one round do not ask again: no grade words means `raw (assumed)`, an unstated condition is `condition unknown`, and a version or a language still open leaves the card not settled.

The label is about the version:

- **`[confirmed]`**, with no reason after it: the user says they compared their copy, or the photos of the listing, with a Bountypedia page.
- **`[ASSUMED: <why>]`**: nobody compared a picture, but one printing is named by the user's words, a listing's words, a slab label, a photo you read, or a code with one version and one printing ("the alternate art of OP-05", "SP Gold"). Say which in `<why>` and go on.
- **`[not settled]`**: a bare code, or words that fit several printings. The set inside a code is where the number first appeared, not the set of the copy: "OP05-119 alternate art" fits OP-05 and PRB-01, and "manga" fits two sets too. Give no single price and end with the question. Two or three candidate printings: one price line each, named as `prices.py` names them (variant and group). More: the lines of THE LADDER, as `prices.py` prints them.

## 1. Find the card

Run `cardid.py code <code>`, or `parse` on a listing title, or `search` on a name. The output gives each version with its rarity, its set, its release date and its page.

**Which pages to print.** A page belongs to a version, a price to a printing, and no tool joins the two. Print the page the user matched, when they matched one. Otherwise print every page of the set of each candidate under `Pages to compare` (`cardid.py code <code> --set <set>`). Never one page of a set without the others, never a page picked by its rank (Parallel, Parallel 2): the user compares the pictures.

The card list holds the Japanese release of each modern card (2022 to today) and older cards back to 1999. An English card usually shares its code and art with it, so the same page shows it; an English-only printing has no page. An absent code is unknown, not proof of a fake.

More in `references/id.md`.

## 2. Find the real price

**The price files**, for raw cards. They state no condition: read them as prices of a clean copy. A played copy sells for less and no file says by how much, so give no discount of your own.

- English card: `prices.py card <code>`. United States: TCGplayer market price, a recent sales average. Europe: Cardmarket trend with avg7 and avg30, all built on sales. The user's region comes first. The tool ties a Cardmarket row to a TCGplayer name by rank: write `paired by rank` on that line.
- Japanese card: the Cardmarket rows of the Japanese expansions, in the same output. They carry no art name, only `1 of 3`, `2 of 3`: show every row of the expansion of the card's set, in the tool's order, each with `not matched to an art by the tool`, never one row picked by rank or price. Card not settled: no row. Japanese shop prices are asking prices and belong to part 3 (bounty-japan reads them).
- Never price a Japanese card with an English number, or the reverse. TCGplayer lists English cards only.
- A graded card has no price in the files: `no data: the price files hold raw cards only`. A raw price sits next to a slab only when the user asks, on its own line opening with `Raw copy, not the price of the slab:`.

**The last sales.** Required for a graded card, a Japanese card, a promo, a card from before 2022 and a card in another language, and whenever the price output has no row for the printing, prints `no recent sales` on it or flags it (`few copies listed`, `moving or thin market`). Optional for a raw English card with a market price: give the links and do not wait. No tool reads these pages: the skill prepares the exact search and the user opens it.

1. Run `links.py card <code>` with `--version` (the words sellers write), `--lang`, and `--grade` for a graded card. Give the links it prints under `2. LAST SALES`, with their site names.
2. Ask for 3 sales or more of the same version, language and grade, in one currency, each with its date.
3. Run `links.py comps --currency <code>` on them. It ends on one of four calls: `usable` (a median and a range), `thin market, no price`, `check first` (sales too far apart to be one card), `dates missing, no price yet`. Only `usable` gives a number, labelled `user-supplied`.

More in `references/prices.md`.

## 3. Find the cheapest listing

Both sources give asking prices.

- **The price files**, raw English card: the `low` of the TCGplayer row, the cheapest copy listed in the United States, in any condition. A buyer elsewhere reads it `before shipping and import costs`. A buyer in Europe: `prices.py` prints no Cardmarket asking price, so part 3 opens with `not checked yet: open the Cardmarket link` and the TCGplayer low comes second. A row the tool flags (`few copies listed`): print the low with that flag and no percent.
- **The listings for sale now**: block `3. CHEAPEST LISTINGS NOW` of `links.py card`, which the user opens. Each link says what its page shows.

A cheap listing counts only when the photo shows this version and this copy, the language is stated, and the condition, the shipping and the seller are known. Give the gap in percent against the price of part 2 in the same currency. A listing far under the last sales is a risk sign before it is a deal: bounty-check scores it.

## The answer

Print this block as the whole reply. One sentence may come before it (a refusal, what could not be read); nothing comes after it: no summary, no second answer, no amount in words. Free text is in the language of the user's message, labels stay as they are. Amounts are written as the tools print them (`140.54 USD`), never rounded.

```
THE BOUNTY                                                          <date>
1. THE CARD   <code> <name>, <art as the user or the listing names it>, <set>, <language>, <raw + condition | grader + grade>   [confirmed | ASSUMED: <why> | not settled]
              <n> versions of this code in the card list. <the look-alike to rule out, named as prices.py names it>
              Page: <the page the user matched>   |   Pages to compare: <every page of the set of each candidate, one per line>
2. THE PRICE  <amount>   <kind of number>, <source>, <printing and how it was matched>, data <date>
              Last sales: <median>, <n> sales from <first date> to <last date>, user-supplied | <a phrase below>
3. CHEAPEST   <amount> on <site>, an asking price, <data <date> | seen by the user on <date>> | <a phrase below>
              <x>% under or over the <amount> of part 2 | no reference yet
LINKS         <site>: <address>
NEXT          <one step> | <the one question>
Card list of <date of the index>. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

- Part 2 has one price line per region, or one per candidate, or the lines of THE LADDER.
- Card not settled: line 1 stops after the name, part 3 is `not settled: no cheapest yet`, NEXT is the question.
- LINKS: every link of `2. LAST SALES` while the last sales are `not checked yet`, and every link of `3. CHEAPEST LISTINGS NOW` when the user asked where to buy. Each address keeps its site name.

A missing number is written with one of these phrases, never left blank and never guessed:

| Phrase | When |
| --- | --- |
| `<lowest> (<printing>) to <highest> (<printing>), <n> printings: no single price` | not settled, more than three candidates: one line per market, copied from THE LADDER |
| `no data: <reason>` | a source is blocked or does not cover this card |
| `no recent sales` | a TCGplayer row with no market price (the tool's words) |
| `not checked yet` | the user has not opened the links |
| `not settled: no cheapest yet` | part 3 of a card that is not settled |
| `<lowest> to <highest>, <n> sales: thin market, no price` | `comps` call `thin market, no price` |
| `<lowest> to <highest>: check first` | `comps` call `check first` |
| `dates missing, no price yet` | `comps` call of the same name |
| `no reference yet` | part 2 holds no price in that currency |
| `old data` | added to a number whose data is more than 7 days old |

Example (real output of `prices.py card OP05-119`, 2026-12-21). The user holds the English alternate art of OP-05, raw, and says they matched it on its Bountypedia page.

```
THE BOUNTY                                                          2026-12-21
1. THE CARD   OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, condition unknown   [confirmed]
              10 versions of this code in the card list. Look-alike: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20).
              Page: https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
2. THE PRICE  140.54 USD   TCGplayer market price = recent sales average, printing "Alternate Art" of OP05, data 2026-12-20
              155.89 EUR   Cardmarket trend (avg7 168.61 EUR, avg30 159.34 EUR), printing 2 of 3 paired by rank, data 2026-12-21
              Last sales: not checked yet
3. CHEAPEST   123.94 USD on TCGplayer, an asking price, data 2026-12-20
              12% under the 140.54 USD of part 2
LINKS         eBay, sold listings: https://www.ebay.com/sch/i.html?_nkw=OP05-119+alternate+art&LH_Sold=1&LH_Complete=1&_sop=13
              PriceCharting: https://www.pricecharting.com/search-products?q=OP05-119+one+piece&type=prices
              TCGplayer, search: https://www.tcgplayer.com/search/one-piece-card-game/product?productLineName=one-piece-card-game&q=OP05-119&view=grid
NEXT          Tell me the condition of your copy: the two prices of part 2 are for a clean one.
Card list of 2026-12-21. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

## The deal check

A listing, a price, "should I buy", "should I sell": read `references/deal-check.md` first and print its long block in place of the block above. It holds the reference price, the all-in cost, the tools of the four other skills, selling and auctions. Three things hold before you read it:

- **No call without a settled card.** Not settled: the block above, with its question.
- **Stops, in this order.** A risk score of 50 or above (bounty-check), a cert number with no record or one that does not match the slab, or payment outside the platform's protection (PayPal friends and family, bank transfer, crypto, gift cards): `PASS`. Sales not brought back yet for a card that needs them: no call, give the links. No usable reference: `PASS` (`HOLD` for a sale), with the words "no reliable price" and the sales that would settle it.
- **The call** is one of `BUY`, `OFFER <X>`, `MAX BID <X>`, `PASS`, `SELL HERE AT <Y>`, `HOLD`: a rule applied to dated numbers, printed with its assumptions, never a forecast. An asking price is never the reference, and a raw price is never the reference of a slab.

## Rules for every number

- Each number carries its region or site, its kind, its currency and the date of its data, wherever it stands in the reply.
- Regions sit side by side, each in its own currency, and are compared only for the same version in the same language. Convert only with a dated rate, and print the rate.
- An asking price is never shown as a sale: a `low` can rest on one odd listing.

## When the user pushes

| The user says | Do |
| --- | --- |
| "Just one number", "I have no time" | The same block. Not settled: the candidates and the question, never one number. |
| "Open eBay yourself", "check Mercari for me" | One sentence before the block: you do not open these sites, they forbid automated reading, and the exact search is in the block. |
| "Roughly, from memory" | No number from memory: run the price files. |

## Never

- Never give a price from memory or invent a price, a sale or a population number: every number comes from a tool output or from the user.
- Never open, fetch, drive or read a marketplace, shop or grader page yourself, in any browser or fetch tool: eBay, Mercari, Yahoo! Auctions, Cardmarket, TCGplayer, PriceCharting, SNKRDUNK, Yuyu-tei, Cardrush, PSA, CGC, BGS. The user opens the link, then pastes or screenshots what they see. Never work around a block, a challenge page or a CAPTCHA.
- Never buy, bid, make an offer, list or message a seller. Draft, then stop: the user acts.
- Never say a card is authentic or a grade certain, and say nothing on how a slab compares with a raw copy: not more, not less, not a multiple.
- Never promise a profit or forecast a price.
- Never encourage opening packs: no box breaks, razzes or mystery boxes.
- Never suggest credit, instalments or borrowing to buy a card.
- Never help list a card the user does not hold yet.

## Going further

Four more skills ship in the same pack, each with its own tool: **bounty-japan** (a Japanese card: shop prices, proxy services, the cost landed at your door), **bounty-net** (what is left after fees on each marketplace, the break-even price), **bounty-grade** (grade it or sell it raw), **bounty-check** (risk signs of a listing, the slab check, the card-in-hand checks). When one is not installed, say so, leave its part out and name what was not computed.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
