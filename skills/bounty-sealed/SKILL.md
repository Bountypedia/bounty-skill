---
name: bounty-sealed
description: >-
  One Piece Card Game (OPTCG) sealed products checked as products at a price:
  a booster box, a case, a booster pack, a double pack set, a starter deck or
  a premium set. Puts the retail price next to the market price in the United
  States and in Europe, names the stage of the release cycle from dated facts,
  adds the costs of a box bought abroad and the reseal signs of a listing, and
  gives a verdict on the price, never on what may be inside. Use when the user
  asks "is this booster box worth it", "booster box price", "booster box
  MSRP", "should I pre-order OP-19", "will this set be reprinted", "is it out
  of print", "is this box resealed", "Japanese or English booster box", "is it
  worth opening", "what is the pull rate", or sends a listing, a screenshot or
  photos of a sealed box, case or pack, or the price a shop or a seller asks
  for one. Unofficial, by Bountypedia.
license: MIT
compatibility: >-
  Python 3.8+, standard library only. No script of its own: it needs the
  sibling skills bounty, bounty-net, bounty-japan and bounty-check installed
  next to it. bounty.py and prices.py read tcgcsv.com,
  downloads.s3.cardmarket.com and www.ecb.europa.eu at most once a day;
  japan.py landed reads www.ecb.europa.eu. With no network, allow these hosts
  or point BOUNTY_CACHE at a folder that holds their cache.
---

# bounty-sealed

A sealed product of the ONE PIECE CARD GAME checked as a product at a price: its retail price against its market price, its stage in the release cycle, the reprint facts, the costs and the reseal signs. It is never judged for what may be inside. Unofficial project by Bountypedia.

## The rules of the bounty skill

Read `<skill>/../bounty/SKILL.md` first: this skill adds a method to it and changes none of its rules. These rules apply here as written there:

- the three labels that `bounty.py` prints, and one round of questions at most;
- the phrases for a missing number, as the tools print them (`no data: <reason>`, `not checked yet`), and `not computed: <what is missing>` of the deal check;
- its reference price, its stops and its rules of the call (`<skill>/../bounty/references/deal-check.md`);
- its one ban on opening marketplace, shop and grader pages, and its whole `Never` list;
- every number with its site or region, its kind, its currency and the date of its data, with amounts written as the tools print them (`1,000.37 USD`);
- its answer: the block is the whole reply, with at most one sentence before it and nothing after it, free text in the language of the user's message.

## The tools

`<skill>` is the folder that holds this SKILL.md. This skill has no script of its own: it runs the tools of four sibling skills, whose folders sit next to this one. Call each tool by its full path, with the real folder in place of `<skill>` and the whole path in quotes. Stay in the user's folder and do not change directory: file arguments (`--input`, `--file`) are read from there. Use python3; if that command does not exist (usual on Windows), use python or py -3. Each tool takes `--help`.

```bash
python3 "<skill>/../bounty/scripts/bounty.py" sealed OP05 --product "booster box" --lang en --country US
python3 "<skill>/../bounty/scripts/prices.py" sealed OP05 --json
python3 "<skill>/../bounty/scripts/cardid.py" set optcg/op-05
python3 "<skill>/../bounty/scripts/links.py" comps --currency USD --sale 2026-12-10:980.00 --sale 2026-11-28:1010.00 --sale 2026-11-02:995.00
python3 "<skill>/../bounty-japan/scripts/japan.py" landed --price-jpy 5760 --to US --proxy buyee --source shop --shipping-ref ems-1kg --duty-pct 12.5
python3 "<skill>/../bounty-net/scripts/costs.py" net --venue ebay-us --price 1000.37 --shipping-cost 25
python3 "<skill>/../bounty-check/scripts/fakecheck.py" card-checks --sealed
python3 "<skill>/../bounty-check/scripts/fakecheck.py" listing --input listing.json --sealed --market-price 1000.37 --market-source "TCGplayer market price = recent sales average" --market-date 2026-12-20
```

- `bounty.py sealed` is the one source of the product and its prices. Pass `--product`, `--lang` and `--country` only when someone stated them. Its part 2 holds the market lines of each region, its part 3 the cheapest asking price.
- `prices.py sealed <set> --json` is read for one field only: the `url` of the TCGplayer row of the product, for LINKS. `bounty.py sealed` prints no link for a sealed product. Write no address by hand, and never run `links.py card` on a set code.
- `listing.json` holds what the user pasted from the listing: `title`, `description`, `price`, `currency`, `photos`, `returns`, `payment`, `seller_feedback`, `ships_from`, with only the fields the user gave. Write it in the user's folder or a temporary folder: user text never goes on the command line.
- The sales, the duty rate, the sale price and the shipping cost above are placeholders: the user gives them.
- `costs.py net` applies the fee rule of the `trading card singles category` and says so under `Assumptions`: repeat it for a sealed product.

Exit codes of the sibling tools: 0 done; 2 the tool refused the input in one line, which starts with `STOP:`, `Error:`, `error:` or `fakecheck:` depending on the tool: fix the input or ask the user, never guess around it; 3 the site refused; 4 `--offline` and the page is not in the cache; 5 the network or the sandbox blocks a host; 1 from `cardid.py`: no card with that code in the card list; 1 from another tool: an unexpected failure, so say so and take no number from it. For 3, 4 and 5, print that part as `no data: <reason>`, name the host to allow, and go on with what is left. `bounty.py` prints its own `no data` lines and exits 0. A sibling skill not installed: say so, leave its part out and name what was not computed.

## The steps

1. **Settle the product**: the set, the language (English or Japanese) and the type, as `bounty.py sealed` names it. Ask in one message for what is missing, with the user's country, the retail price if they know it and, for a listing, its pasted text or a screenshot (seller, price, shipping, photos, returns, payment). The Japanese and the English product of a set are two products: one block each. When line 1 of `bounty.py sealed` says `[not settled]`, its block is the reply, with its question.
2. **Retail price (MSRP).** No tool prints one. Ask the user for the price on the official product page of the set and the date they read it (`user-supplied`). Not given: `not checked yet`. Never carry the retail price of one set to another.
3. **Market price**: the lines of part 2 and part 3 of `bounty.py sealed`, copied as printed. A case is never a number of boxes times the price of a box: it has its own row. A row with `no recent sales`, or no row on the user's market, needs the last sales of this product in this language. The user brings them back and `links.py comps --currency <code>` reads them (its four calls are listed in `<skill>/../bounty/references/prices.md`).
4. **Premium over retail**: the gap between the market price and the retail price, in one currency, in percent, with no comment. No retail price: `not computed: no retail price`.
5. **Cycle stage**, named from dated facts, never from the price:
   - `pre-order premium`: not released yet.
   - `release dip`: from release day through the first weeks, as allocations arrive.
   - `in print`: restocks and reprint waves still arrive.
   - `out of print`: Bandai lists no further print run, shop stock is gone, the price is set by resale only. The print status is read on the official site: a high price is not proof.

   A stage describes today, not where the price goes next. `cardid.py set` gives the release month of the Japanese set. An English release date comes from the user, who reads it on the official product page. What nobody read is `not checked yet`.
6. **Reprint facts**: what Bandai has announced for this product, with the date and the page the user read. Read and none found: `no reprint announced as of <date>`. Not read: `not checked yet`. Never write "will not be reprinted".
7. **Costs** (`costs.py` of bounty-net; `japan.py landed` of bounty-japan for a product bought in Japan): the price, the shipping of a heavy parcel, the proxy fee, the duty, the VAT or sales tax, and the selling fees when the user plans to resell. A cost nobody gave is named as not included. When the verdict says AT MARKET, with the all-in cost A at or under the reference price R before that cost, write under `Changes if`: `a sales tax above <R minus A> puts the all-in above the reference, and the verdict becomes OFFER`, with that amount to the cent.
8. **Reseal check**, for any product not bought from an official retailer. Run `fakecheck.py listing --sealed` on `listing.json`, with what the user saw and nothing else (`--market-price` is the reference price, left out when there is none). No pasted listing (a price a shop states at the counter): write no `listing.json` and no title the user did not write, and do not run `fakecheck.py listing`, which needs the listing text. RISK then reads `not computed: no listing text`. Then walk the list `Sealed box or packs` of `fakecheck.py card-checks --sealed` with the user. A reseal sign: the listing says resealed, opened, weighed, repacked or loose packs; the flaps or the glue look reworked; the contents move; a difference found with that list. A clean wrap proves little. Say who sells: an official retailer, a shop with a return policy or a private seller. A seller nobody described counts as a private seller. Advise payment with buyer protection and a video of the unpacking of the parcel, the evidence for a claim. Print the risk signs found and what could not be checked, never "factory sealed" or "safe".
9. **Verdict**, on the product at its price, never on its contents.

## The verdict

P is the asking price, A the all-in cost, R the reference price: the one of the bounty skill, read on the row of the product. For a buyer in the United States R is the TCGplayer market price of the row. For a buyer in Europe R is the Cardmarket trend, because the file gives no 7 or 30 day average for a sealed product. A row with `no recent sales`, or a Japanese product for a buyer outside Europe: R is the median of the last sales, call `usable`, or there is none. The first line that applies decides:

1. The stops of the bounty skill on a product that is not settled, on the risk score and on the payment, as written there.
2. A reseal sign, or the sign `Price far under the market price` on a product from a private seller: `PASS`, with the photos and the answers that would lift it.
3. No listing and no price: `no call: no price to judge`.
4. P at or under the retail price, from an official retailer: `AT RETAIL`.
5. A product not released yet: `no call: pre-order`. Above the retail price it is a pre-order premium: say so, give the retail price and the dated facts of `references/cycle.md`, and stop there.
6. The stops of the bounty skill on the last sales and on a missing reference, as written there.
7. A at or under R: `ABOVE RETAIL BY <x>%, AT MARKET`, x being the gap between P and the retail price (`AT MARKET` alone when the retail price is missing or P is not above it). The user decides whether the product is worth that to them.
8. A above R: `OFFER <X>` or `PASS`, by the rules of the call of the bounty skill.

## The block

This block is the reply for a sealed product that is settled. Drop a line only when it does not apply.

```
SEALED CHECK                                                        <date>
PRODUCT     <set> <product as bounty.py sealed names it>, <language>, sealed   [ASSUMED: <why>]
RETAIL      <amount> per <unit>, <who read it and where>, <date> | not checked yet
MARKET      this product only, as bounty.py sealed prints it
  US        <amount>  TCGplayer market price = recent sales average, <product>, data <date>
            <amount> on TCGplayer, an asking price, <product>, data <date>
  EU        <amount>  Cardmarket trend, <product>, data <date>
  SALES     <median>, <n> sales from <first date> to <last date>, user-supplied | <a phrase of the bounty skill>
PREMIUM     <x>% above retail in the United States, <x>% in Europe | not computed: <reason>
CYCLE       <stage | not checked yet>: <release date and its source>; <reprint fact, its date, its page | no reprint announced as of <date> | not checked yet>
COSTS       <asking price, user-supplied> + <shipping> + <proxy> + <duty> + <VAT or sales tax> = ALL-IN <amount>   (resale: NET <amount> on <venue>)
RISK        <score>/100 <LOW | MEDIUM | HIGH>: <risk signs found, each with its weight>
            Not checked: <what cannot be checked from here>
VERDICT     <AT RETAIL | ABOVE RETAIL BY <x>%, AT MARKET | AT MARKET | OFFER <X> | PASS | no call: <why>>
  Why         <P against the retail price and against R only, never against an asking price>
  Assumes     <language, type, seller, country, costs not included>
  Changes if  <a reprint is announced; the seller is a third party; the photos show a reseal sign>
LINKS       TCGplayer, product page: <the url of the row in prices.py sealed <set> --json, English product only>
NEXT        <one step> | <the questions of the one round, in one line>
SOURCES     <source, kind of number, date> ; <the next source>
Estimate from public data, not financial advice. A sealed product is a product: this check says nothing about what is inside. Nothing was bought, bid on, offered or listed.
```

NEXT is one step in one sentence, or the questions of the one round: never a list of steps, and no comment.

## Reference notes

- Read `references/example.md` when you print the block for the first time: a worked example.
- Read `references/cycle.md` when the product is not released yet, when the user asks about a reprint or the right time to buy, or when a retail price is missing: the dated facts to quote.
- Read `references/japanese-box.md` when the product is a Japanese box or is bought in Japan, or when the user hesitates between the Japanese and the English box of a set.
- Read `references/pack-math.md` when the user asks whether to open a product, for a pull rate or which set to open: print its warning block in place of the block above.

## Never

The `Never` list of the bounty skill applies in full. This skill adds:

- Never recommend a product for what it may contain: no "chance to pull", no chase card as a reason to buy.
- Never rank products to open: no "best box", no list ordered by expected return.
- Never use pack math to support a verdict.
- Never price a product from a bare set code: the language and the type come first.
- Never call a sealed product a safe store of value.
- Never say a product is factory sealed or safe: print the risk signs.
- Never reserve or pre-order a product for the user, and never help list a pre-order for resale: the user does not hold it yet.

## Going further

- The singles the user wanted from a product: the bounty skill, card by card.
- A product the user holds and wants to sell: the deal check of the bounty skill, with the MARKET lines of this block.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
