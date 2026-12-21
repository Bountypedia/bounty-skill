# The deal check

Reference notes of the bounty skill. Read this file when the user gives a listing or a price, or asks whether to buy, to offer, to bid or to sell. `SKILL.md` comes first: its three words (version, printing, art), its labels, its phrases for a missing number and its `Never` list apply here unchanged. This file adds the reference price, the costs, the risk signs and the call.

## Why four things

Money is lost on four points: the version, the price per market, the costs, the risk. Each has a dated example.

- Version. On 2026-12-20 the code OP05-119 was ten separate English products on TCGplayer, from 19.66 USD to 13,000.00 USD by market price (recent sales average). In the OP-05 set alone: the base card at 21.09 USD, the alternate art at 140.54 USD, and the manga art with no market price and a lowest listing of 8,500.00 USD, which is an asking price (tcgcsv.com daily file, read with prices.py). The Bountypedia card list holds 10 versions of that code.
- Price per market. A review of a collection app dated 2026-10-31 reports a One Piece card shown at 1,765 USD while TCGplayer showed 250 USD (App Store, US storefront).
- Costs. The 800 USD duty-free allowance on parcels into the United States is gone, and sources give 12.5% or 15% for the duty on cards from Japan (retailer guides read on 2026-12-21; bounty-japan prints the rule it uses with its source). A gap of 30% before costs can be a loss after them.
- Risk. A slab sold for 18,500 USD on eBay on July 24 was later confirmed counterfeit by PSA; its cert number returned no record (resellcalendar.com, 2026-09-14).

Context for 2026: the median One Piece single lost 19.9% between 2026-01-02 and 2026-12-05, and 35% of 1,521 tracked cards rose (nerdsnack.com, published 2026-12-05, TCGplayer market prices).

## The steps

One round of questions at most, then the block. Steps 3 to 6 use different tools and can run side by side.

1. **The card** (cardid.py). The rules of `SKILL.md`, "Settling the card": version, language, raw or graded. Note also the condition as the seller states it and any stamp or serial number. A card that is not settled gets no call: print the short block of `SKILL.md` with its candidates and its question.
2. **Mode and country.** A price or a listing is given: BUY CHECK. The user holds the card: SELL CHECK. Neither: WORTH (the prices and the best net sale, no call). The user's country decides the taxes and the venues: ask for it in the same message as the card.
3. **The reference price**, by the table below.
4. **The costs** (bounty-net; bounty-japan `landed` for anything bought in Japan). Buying: item, shipping, buyer fees, proxy fees, import duty, VAT or sales tax, currency conversion. Result: the all-in cost. Selling: venue fee, payment fee, shipping and packing. Result: the net. A cost nobody gave (the sales tax of a state, a duty rate) is named as not included, under COSTS and under `Assumes`. It is never guessed.
5. **The risk signs** (bounty-check), below.
6. **Grade or not** (bounty-grade), only for a raw card whose reference price is above about 50 USD. One line: the break-even and the grade it needs. `grade.py tiers --grader psa` prints the fees with their date. On 2026-12-21 one card sent to PSA is the Value tier: 39.99 USD for a declared value up to 500 USD, 75 to 85 business days (Bulk, at 31.99 USD, needs a membership and 15 cards). Modern English manga rares come back PSA 10 about 85% to 90% of the time (GemRate figures quoted by pregradecards.com, updated 2026-07-18), so a 10 is not scarce.
7. **The call**, by the stops and the rules below.
8. **Print the long block.** NEXT offers one step: the message to the seller, the grading check, the photos to ask for.

If a source is blocked, stale or silent, print that line as `no data` with the reason and go on. Do not fill a hole with a guess.

## The reference price

**R** is a number built on sales of the exact printing, in the language and at the grade of the copy.

| The copy | R |
| --- | --- |
| Raw English card, buyer in the United States | the TCGplayer market price of the printing |
| Raw English card, buyer in Europe | the Cardmarket avg7 of the printing, else its trend, else its avg30 |
| Raw English card, buyer elsewhere | the one of the two above that is in the currency of the listing; a listing in a third currency is converted first, with the dated ECB rate that bounty-net prints |
| The price above is missing (`no recent sales`) or flagged (`few copies listed`, `moving or thin market`) | the median of the last sales: `links.py comps`, call `usable` |
| Graded card, Japanese card, promo, card from before 2022, card in another language | only the median of the last sales: `links.py comps`, call `usable` |

Never a reference: an asking price (a `low`, a shop price, another listing), a raw price for a slab, a number of another printing or of another language.

## The risk signs

`fakecheck.py listing` adds the signs found into a score from 0 to 100: 0 to 19 low, 20 to 49 medium, 50 and above high. Give it what the user saw, and nothing they did not see:

- `--photos stock`, `own` or `none`; `--returns yes` or `no`
- `--payment protected`, `friends-and-family`, `bank-transfer`, `wire`, `crypto`, `gift-card` or `cash-in-person`
- `--seller-feedback`, `--seller-age-days`, `--ships-from`, `--lang`
- `--observed cert-no-record` or `cert-mismatch`, after the user opened the grader's page
- `--market-price` takes R, with `--market-source` and `--market-date`. No R yet (a slab whose sales are not known): leave it out.

A language the listing does not state is a note in the tool, not a scored sign: put the question to the seller. For a slab, `links.py card <code> --grader <grader> --cert <number>` prints the grader's own lookup page; the user opens it and compares the number, the card and the grade with the slab. Print the score, the signs found and what was not checked. Never print "authentic".

## The stops

They come before any rule, and they are the stops of `SKILL.md`. Read them in this order: the first one that applies decides.

1. The card is not settled: no call. Print the short block of `SKILL.md`, with its question.
2. A risk score of 50 or above, a cert number with no record or a record that does not match the slab, or payment outside the platform's protection (PayPal friends and family, bank transfer, crypto, gift cards): `PASS`, with what would lift it. No price is needed for this stop.
3. The last sales are needed and were not brought back yet: no call. VERDICT is `no call yet: last sales not checked`, LINKS carries the searches, NEXT asks for the sales.
4. No usable reference (the sales came back `thin market`, `check first` or `dates missing`): `PASS`, or `HOLD` for a sale, with the words "no reliable price" and the sales that would settle it.

## The rules of the call

**P** = price of the listing, an asking price. **R** = reference price. **A** = all-in cost. **N** = net after selling fees and shipping.

BUY CHECK, the user keeps the card:

- A at or under R: **BUY**. It means: at this price, all costs in, the user pays no more than the reference for this exact printing and no stop was found. It is not a forecast.
- A above R: **OFFER X**. X is the item price that brings A down to R: R minus every cost that sits on top of the item price, written to the cent and not rounded.
- X more than 25% under P: **PASS**, and print X as the price at which it becomes a buy.
- An auction: **MAX BID X**, the same X. The user bids.

BUY CHECK, the user wants to resell: compute N for a sale at R on a named venue. **BUY** only if N minus A meets the user's margin rule. If the user gave none, use "at least 15% of A after every fee", print it under `Assumes`, and let the user change it. Otherwise OFFER X or PASS as above.

SELL CHECK: compare the venues net of fees (bounty-net `compare`), drop the venues the user cannot use from their country and those with no recent sales of this printing. **SELL HERE AT Y** names the venue, the list price Y (the reference on that venue) and the net N. **HOLD** is never a price forecast. Print it only when the user's own rule says so (a floor price, a cost to recover), when there is no reliable price yet, or when the card is not in the user's hands. Timing facts (a reprint announced, a rotation date, a growing graded population) are printed as facts with dates.

The 25% and 15% thresholds are defaults of this skill. They are rules to apply, not market facts.

## Reading a listing

The user opens the listing in their own browser and pastes the text or sends a screenshot. You do not open, fetch, drive or read the page yourself, on any site (`SKILL.md`, Never).

Fields to extract. Write `not stated` when a field is missing.

- Title as written, card code, name, set
- Language of the card
- Version words: parallel, alternate art, manga, SP, treasure rare, reprint, winner, top 8, serial number
- Raw or graded; condition as the seller states it; grader, grade, cert number
- Price and currency; fixed price or auction (current bid, end time); shipping; seller's country
- Seller feedback and number of sales; return policy; payment method
- Photos: this exact copy or a stock picture; front and back or front only

The listing price is `user-supplied` and it is an asking price.

## The tools of the deal check

The costs, the risk signs and the grading line come from the four other skills of the pack, whose folders sit next to this one. Paths are relative to this skill's folder. When a skill is not installed, say so, leave its part out and name what was not computed.

```bash
# Costs. A buy from Japan, a sale net of fees, the venues side by side
python ../bounty-japan/scripts/japan.py landed --price-jpy 3980 --to US --proxy buyee --shipping-ref ems-500g --duty-pct 12.5
python ../bounty-net/scripts/costs.py net --venue ebay-us --price 140.54 --shipping-charged 5 --shipping-cost 5
python ../bounty-net/scripts/costs.py compare --price 140.54 --currency USD --venues ebay-us,tcgplayer,whatnot,local

# Risk signs of a listing, and the slab check
python ../bounty-check/scripts/fakecheck.py listing --title "Monkey.D.Luffy OP05-119 Alternate Art Awakening of the New Era OP05 English NM" --price 165 --currency USD --market-price 140.54 --market-source "TCGplayer market price via tcgcsv" --market-date 2026-12-20 --photos stock --returns yes
python ../bounty-check/scripts/fakecheck.py slab --grader psa --cert 12345678 --code OP05-119 --grade 10

# Grade or not: the chance of a 10 that grading needs
python ../bounty-grade/scripts/grade.py breakeven --card "OP05-119 Luffy alternate art, English" --raw 140 --v10 400 --v9 150 --grader psa
```

The duty rate and the graded prices in these commands are placeholders: the tools ask for them and do not guess.

## The long block

Print this block for a deal check, in this order, as the whole reply. Keep every label. Drop a line only when it does not apply. The rules of `SKILL.md` for the answer hold: one sentence may come before the block, nothing after it, and no amount is rounded or put in words.

```
THE BOUNTY  <BUY CHECK | SELL CHECK | WORTH>                          <date>
CARD        <code> <name>, <art as the user or the listing names it>, <set>, <language>, <raw + condition | grader + grade>   [confirmed | ASSUMED: <why>]
            <n> versions of this code in the card list. <the look-alikes to rule out, each named as prices.py names it, with its price, its kind and its date>
            Page: <the page the user matched>   |   Pages to compare (<set>): <every page of that set, one per line>
INPUT       <listing pasted by the user: site, price, shipping, seller's country | card held by the user>   (user-supplied<, an asking price>)

PRICES      this printing only
  US        <amount>  TCGplayer market price = recent sales average, <printing>      data <date>
  EU        <amount>  Cardmarket trend | avg7 <amount> | avg30 <amount>, <printing and how it was matched>   data <date>
  JP        <amount>  Yuyu-tei shop price (an asking price, not a sale)              read <date>
  SALES     <median>, <n> sales from <first date> to <last date>, user-supplied | <a phrase of SKILL.md>
  FX        <rate>  ECB reference rate of <date>
REFERENCE   <amount>  <which line above it is, and why that one>

COSTS       <user's country>, <goal: keep | resell on <venue> | sell on <venue>>
  <item> + <shipping> + <buyer fee> + <proxy> + <duty> + <VAT or sales tax>
  ALL-IN    <amount>          (SELL CHECK: NET <amount> on <venue>)       fee table checked <date>

RISK        <score>/100 <LOW | MEDIUM | HIGH>: <risk signs found, each with its weight>
            Not checked: <what cannot be checked from here>
GRADE       <break-even and the grade it needs | not computed: reason>

VERDICT     <BUY | OFFER <X> | MAX BID <X> | PASS | SELL HERE AT <Y> on <venue>, net <N> | HOLD | no call yet: <what is missing>>
  Why         <one sentence: all-in or net against the reference>
  Assumes     <version, condition, country, goal, costs not included, rule used>
  Changes if  <two or three concrete things>
CONFIDENCE  <high | medium | low>: <version confirmed or not, kind and age of the price, who stated the condition>

LINKS       <site>: <address>
NEXT        <one step> | <the one question>
SOURCES     <source, kind of number, date> ; <source, kind of number, date>
Card list of <date of the index>. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

LINKS follows the rule of `SKILL.md`: every link of `2. LAST SALES` while the last sales are `not checked yet`.

Worked example. The listing is made up. The prices, the pages, the links and the risk score are the real output of `prices.py card OP05-119`, `cardid.py code OP05-119 --set op-05`, `links.py card OP05-119 --version "alternate art" --lang en` and the `fakecheck.py listing` command above, run on 2026-12-21. The listing names the set, so one printing fits its words; without the set, "alternate art" would fit OP-05 and PRB-01 and the card would not be settled.

```
THE BOUNTY  BUY CHECK                                                 2026-12-21
CARD        OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, Near Mint as the seller states   [ASSUMED: the listing says "Alternate Art" and names the set, Awakening of the New Era]
            10 versions of this code in the card list. Look-alikes: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20); the Manga of OP05 (no recent sales, lowest listing 8,500.00 USD, an asking price, data 2026-12-20).
            Pages to compare (OP-05):
            https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119/
            https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
            https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p2/
INPUT       eBay listing pasted by the user: 165.00 USD + 5.00 USD shipping, seller in the United States   (user-supplied, an asking price)

PRICES      this printing only
  US        140.54 USD  TCGplayer market price = recent sales average, printing "Alternate Art" of OP05   data 2026-12-20
            123.94 USD  TCGplayer lowest listing (an asking price, not a sale)                            data 2026-12-20
  EU        155.89 EUR  Cardmarket trend | avg7 168.61 EUR | avg30 159.34 EUR, printing 2 of 3 paired by rank   data 2026-12-21
  SALES     not checked yet
REFERENCE   140.54 USD  the TCGplayer market price: raw English card, buyer in the United States

COSTS       United States, keep
  165.00 USD item + 5.00 USD shipping. Sales tax not included: it depends on the buyer's state.
  ALL-IN    170.00 USD before sales tax

RISK        20/100 MEDIUM: stock or borrowed photos (+20). The photos do not show the copy for sale.
            Not checked: seller feedback, age of the seller account, payment method, country of shipping, the card itself.
GRADE       not computed: no sold prices for PSA 10 and PSA 9 of this printing were supplied.

VERDICT     OFFER 135.54 USD
  Why         All-in is 170.00 USD against a reference of 140.54 USD. At 135.54 USD plus 5.00 USD shipping the all-in is 140.54 USD.
  Assumes     English alternate art of OP-05, Near Mint as the seller states, goal = keep, sales tax not included, reference = TCGplayer market price.
  Changes if  the copy is the PRB01 alternate art or the manga; the copy is below Near Mint; the photos of the copy show a defect.
CONFIDENCE  medium: version taken from the words of the listing and a stock picture, price built on sales and 1 day old, condition taken from the seller.

LINKS       eBay, sold listings: https://www.ebay.com/sch/i.html?_nkw=OP05-119+alternate+art&LH_Sold=1&LH_Complete=1&_sop=13
            PriceCharting: https://www.pricecharting.com/search-products?q=OP05-119+one+piece&type=prices
            TCGplayer, search: https://www.tcgplayer.com/search/one-piece-card-game/product?productLineName=one-piece-card-game&q=OP05-119&view=grid
NEXT        Ask the seller for front and back photos of this copy, then compare them with the three pages above.
SOURCES     tcgcsv.com (TCGplayer data), file of 2026-12-20 ; Cardmarket price guide file of 2026-12-21 ; fakecheck.py, red flags checked 2026-12-21
Card list of 2026-12-21. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
