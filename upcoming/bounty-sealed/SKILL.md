---
name: bounty-sealed
description: >-
  Sealed One Piece Card Game (OPTCG) product checked as a product, never as a
  lottery ticket. For a named booster box, case or set: the retail price (MSRP)
  against the market price in the United States and in Europe, where the product
  sits in its cycle (pre-order premium, release dip, in print, out of print),
  reprint risk stated as facts from Bandai announcements, the landed cost of a
  Japanese box, and a reseal checklist. Pack math appears only as a warning that
  compares the average return of opening with buying the singles. Use when the
  user says "is this booster box worth it", "One Piece booster box price",
  "booster box MSRP", "should I pre-order OP-19", "will this set be reprinted",
  "is this box resealed", "Japanese or English booster box", "which box should I
  buy". Unofficial. No box breaks, no mystery products, no "best box to open".
  Nothing is bought without your yes.
license: MIT
compatibility: >-
  Works as a method with no tools. The specialist tools it calls need Python 3.8+
  (standard library only) and network access to tcgcsv.com,
  downloads.s3.cardmarket.com, yuyu-tei.jp and www.ecb.europa.eu.
---

# bounty-sealed

Sealed product of the ONE PIECE CARD GAME (unofficial project): booster boxes, cases, starter decks, premium and anniversary sets.
For a named product it gives the retail price against the market on both sides of the Atlantic, the place in the release cycle, the reprint facts and the reseal checks.
A box is treated as a known product at a known price. It is never recommended for what might be inside.

## Commands

No script of its own. It runs the specialists' tools from the pack root. Every tool takes `--json`. `prices.py` and `japan.py` read the network politely (daily cache, a pause between requests, stop on a block) and take `--offline` to read the cache only; `costs.py` does the same for exchange rates. `cardid.py`, `fakecheck.py` and `grade.py` never open a connection. Where the interpreter is named `python3`, use that name. Installed side by side in a skills folder, the same scripts sit at `../bounty/scripts/cardid.py` and so on, relative to this skill's folder. If a specialist is not installed, say so and do its part of the method by hand.

```bash
# packs, boxes and cases of a set on both markets, English and Japanese product on separate lines
python skills/bounty/scripts/prices.py sealed OP05

# the set in the index: release month of the Japanese set, number of cards
python skills/bounty/scripts/cardid.py set optcg/op-05

# a Japanese box bought in Japan and shipped: every cost line
python skills/bounty-japan/scripts/japan.py landed --price-jpy 5760 --to US --proxy buyee --source shop --shipping-ref ems-1kg --duty-pct 12.5

# a box the user holds: what a sale pays after fees
python skills/bounty-net/scripts/costs.py net --venue ebay-us --price 1000.37 --shipping-cost 25

# reseal checks, and the risk score of a sealed listing
python skills/bounty-check/scripts/fakecheck.py card-checks --sealed
python skills/bounty-check/scripts/fakecheck.py listing --title "OP-05 Awakening of the New Era Booster Box English sealed" --price 600 --currency USD --market-price 1000.37 --market-source "TCGplayer market price via tcgcsv" --market-date 2026-12-20 --sealed --photos own --returns no
```

The duty rate in the `landed` line is a placeholder: the tool prints what it knows about the rate and asks for it. With no Python: read the box and case price on the two markets yourself, note the kind of number and the date, and follow the steps.

## The steps

1. **Name the exact product.** Set code and name, language (English, Japanese, other), format (pack, sleeved pack, booster box, case, double pack, starter deck, premium set), and for a listing: the seller, the price, shipping, the photos. A Japanese box and an English box of the same set are two products.
2. **Retail price (MSRP).** Read it on the official product page of the set and quote it with the date read. Reference points: English boosters at US$ 4.99 a pack, US$ 119.76 for a 24-pack display; Japanese OP-17 at 240 yen a pack, 5,760 yen a box (shonentcg.com, snapshot of 2026-08-24). An older retailer guide gives 5,280 yen a box: retail prices differ between sets, so never carry one set's MSRP to another.
3. **Market price** (bounty `sealed`). United States: TCGplayer market price of the box and of the case. Europe: Cardmarket trend and average sale price of the box; the Cardmarket file gives no 7 or 30 day average for sealed product. Kind of number and date on every line. A case is not a number of boxes times the box price: read its own row.
4. **Premium over retail.** Market divided by MSRP, as a multiple. State it without comment.
5. **Cycle stage** from dates and facts, using the table below.
6. **Reprint facts.** What Bandai has announced for this product, with the date and the page. If nothing is announced, write "no reprint announced as of <date>". Never write "will not be reprinted".
7. **Costs** (bounty-net; bounty-japan `landed` for a box bought in Japan): shipping of a heavy parcel, proxy fee, duty, VAT, and the selling fees if the user plans to resell.
8. **Reseal check** (bounty-check) for any box not bought from an official retailer.
9. **Verdict** as a product: the price against retail and against the market, and nothing about its contents.

## Verdict rules

- At or under MSRP from an official retailer: **AT RETAIL**. A product at its printed price.
- Above MSRP, at or under the market reference: **ABOVE RETAIL BY x%, AT MARKET**. Print both multiples. The user decides whether the product is worth that to them.
- Above the market reference: **OFFER X**, the price that brings the all-in cost down to the reference, or **PASS** when X is more than 25% under the asking price.
- Far under the market from a private seller, or any reseal sign: **PASS** until the checks are done.
- Not released yet and priced above retail: say that it is a pre-order premium, give the retail price and the dated facts of the last releases, and stop there.

## Cycle stages

| Stage | How to recognise it | Dated facts |
| --- | --- | --- |
| Pre-order premium | Not released yet. Only pre-order listings. | OP-18 English box: first price US$ 399.95 on 2026-08-28, US$ 306.83 on 2026-11-05, release on 2026-11-20, against a retail price of US$ 119.76. The same source says the three boxes before it were cheaper one month after release (tcgindex.io, secondary read). |
| Release dip | From release day through the first weeks, as allocations arrive. | OP-17 English box: US$ 391.42 on 2026-08-24, four days before the English release of 2026-08-28, then about US$ 350 on 2026-09-08 (shonentcg.com). |
| In print | Restocks and reprint waves still arrive. | The five 2026 boxes tracked by one source all sat within 8% of their release-week price, from -7% to +8% (nerdsnack.com, secondary read). Black Friday does not reliably cut box prices: across 2024 and 2025 one box dipped 5% that week (shonentcg.com, secondary read). |
| Out of print | Bandai lists no further print run, shop stock is gone, the price is set by resale only. | A high price is not proof of this stage: read the print status on the official site. Example of an older box priced by resale: OP-05 English box, TCGplayer market price US$ 1,000.37, case US$ 12,924.35, file of 2026-12-20. The lowest and highest box listings that day were US$ 899 and US$ 10,000: both are asks. |

A stage is a description of today. It does not say where the price goes next.

## Reprint facts

- Bandai reprints to demand, and a reprint brings a product that has spiked back toward retail (secondary sources).
- "The Best" premium boosters reissue earlier chase cards in a new print run: PRB-01 (English release 2024-11-08) and PRB-02 (2025-10-03). A reprint copy and an original copy are separate items with separate prices.
- What held a premium in the sources read was sold in a closed window or at events. Example: Premium Card Collection ONE PIECE DAY'25, retail 990 yen, lowest sealed ask about 20,300 yen on SNKRDUNK on 2026-09-30. That figure is an ask, not a sale.
- Vintage product cannot be reprinted. Modern product can.

## Japanese box or English box

They are not substitutes: different language, different buyers, different pack size (Japanese 6-card packs, English 12-card packs, per a retailer guide).

- Two products, two prices. Cardmarket trend on 2026-12-21 for OP-05: English booster box EUR 650.81, Japanese booster box EUR 161.02. TCGplayer market price of the English box on 2026-12-20: US$ 1,000.37. Each number belongs to its own market and its own product.

- Both traded at two to three times retail on the secondary market at the OP-17 release (2026-08-24): Japanese box 13,000 to 21,000 yen on Yahoo Auctions, English box US$ 391.42.
- Landed cost example for one Japanese box bought at about 6,000 yen and sent to the United States: about US$ 40 + US$ 25 shipping + about US$ 6 duty and customs fee = about US$ 71 (retailer guide, updated August 2026). Shipping per box falls to about US$ 7 at 4 boxes.
- The US$ 800 duty-free allowance on parcels into the United States is gone. The rate for cards from Japan is quoted at 12.5% or 15% depending on the source: bounty-japan prints the rule it uses with its source and asks for the rate.
- Real output of the `landed` command above on 2026-12-21, one box at 5,760 yen to the United States: US$ 35.67 box + US$ 3.10 proxy fee + US$ 32.82 EMS up to 1 kg + US$ 4.46 duty = US$ 76.04, at the ECB rate of 2026-12-18. The proxy fee is marked unverified by the tool and the 12.5% duty was typed in by hand. Shipping costs almost as much as the box.
- Buying at retail is the whole difference. A Japanese box bought on the secondary market and shipped was estimated at US$ 110 to 260 landed in the OP-17 snapshot of 2026-08-24 (shonentcg.com).

## Reseal checklist

Run bounty-check for the full list. The short version:

- Who sells it. Official retailer or a shop with a return policy, against a private seller with no returns.
- The price. Far under the market for a box in demand is a risk sign, not a deal.
- The wrap. Ask for photos of all six sides, the seams and the corners. Compare with a box from an official retailer. Loose, cloudy or re-glued film is a risk sign.
- A re-wrapped box with weight-matched filler is described as near impossible to tell from outside (documented for another card game). A clean wrap is not proof.
- A buyer review on a large retailer's marketplace reports a Japanese OP-09 box that had been opened and resealed. Marketplace sellers on a retailer's site are third parties.
- Loose packs. "Heavy pack" listings at 19,000 to 22,000 yen were seen on Yahoo Auctions on 2026-08-24: packs get weighed, so loose packs from an opened box are what was left after the weighing. Treat loose packs as opened product.
- Pay where there is buyer protection. Film the unpacking of the parcel: it is the evidence for a claim.

Print the risk signs found and what could not be checked. Never print "factory sealed, safe".

## Pack math, as a warning only

When the user asks "is it worth opening", "what is the pull rate", "which set should I rip": answer with the warning, then offer what this skill does.

```
WARNING, PACK MATH    <product>, <date>
Box price             <amount> <kind of number>, data <date>
Average return        about <N>% of the box price in singles at today's prices, before selling fees and before the cost of selling <n> cards one by one
Method                <pull-rate table used, who published it, its date> x <price source, date>
The singles you named <cards and their prices today>: <amount> in total, against <amount> for the box
Opening is paying for a chance. The average result is a loss, and most single boxes land below the average because a few cards carry most of the value.
```

Rules for this block:

- Use a pull-rate table only with its publisher and date named. Community rates are estimates. If no sourced table is at hand, print "pack math not computed: no sourced pull rates" and still show the price of the singles the user wants against the price of the box.
- Never rank sets by return. Never print "best box", "best value to open" or a list ordered by expected value.
- Never use pack math to support a buy verdict. The verdict on a box ignores its contents.

## Output

```
SEALED CHECK                                                <date>
PRODUCT     <set code and name>, <format>, <language>   [confirmed | ASSUMED]
RETAIL      <MSRP> per <pack | box>, official product page read <date>
MARKET
  US        <amount>  TCGplayer market price = recent sales average, box      data <date>
            <amount>  same, case                                                data <date>
  EU        <amount>  Cardmarket trend, box | average sale price <amount>       data <date>
PREMIUM     <x.x> times retail in the US, <x.x> in Europe
CYCLE       <stage>: <release date>, <restock or reprint fact with date, or "no reprint announced as of <date>">
COSTS       <listing price + shipping + duty + VAT> = ALL-IN <amount>
RISK        <n> risk signs: <list>. Not checked: the wrap in hand.
VERDICT     <AT RETAIL | ABOVE RETAIL BY x%, AT MARKET | OFFER <X> | PASS>
  Why         <price against retail and against the market>
  Assumes     <language, format, seller type, country>
  Changes if  <a reprint is announced; the listing is a marketplace seller; the photos show the wrap>
SOURCES     <source, kind of number, date> ; ...
Estimate from public data, not financial advice. A box is a product: this check says nothing about what is inside. Nothing was bought.
```

## Never

- Never recommend a box for what it may contain. No "chance to pull", no chase card as a reason to buy.
- Never rank boxes to open. No "best box to rip", no box breaks, no razzes, no mystery boxes or repacks.
- Never price a box from a bare set code: language and format first.
- Never call an ask a sale. Lowest listings and shop prices are asks.
- Never forecast a price or call sealed product a safe store of value. The five 2026 boxes tracked by one source stayed within 8% of their release-week price.
- Never help list a pre-order for resale. Sell only what you hold.
- Never buy, bid or reserve. The user acts after their own yes.
- Never open, fetch or drive eBay pages. Never scrape a marketplace or a shop that blocks automated reading.
- Never say a box is factory sealed. Print risk signs.

## Hand-over

- Box and case prices: bounty `sealed`.
- A Japanese box, proxy and duty: bounty-japan `landed`.
- Fees, VAT and net on a resale: bounty-net.
- The wrap, the seller, the listing: bounty-check.
- The singles the user wanted from the box: bounty, then bounty or bounty-japan, card by card.
- Selling a box the user holds: bounty-sell.
- One-screen verdict on a single listing: bounty.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
