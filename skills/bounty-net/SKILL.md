---
name: bounty-net
description: Cost engine for One Piece Card Game (OPTCG) buying and selling. Computes what the seller keeps after marketplace fees (eBay US, eBay UK, TCGplayer, Cardmarket, Whatnot, Mercari Japan, SNKRDUNK, local cash sale), compares venues side by side, gives the break-even sale price, and adds shipping, proxy fees, import duty and VAT to a buy from Japan or any other country. Every fee line shows its rule, source and checked date. Use when the user asks "what do I keep", "after fees", "net profit", "where should I sell", "is this flip worth it", "break-even", "what should I list it for", "import duty", "customs", "VAT", "landed cost", or before saying that any deal, flip or arbitrage makes money. Unofficial, not affiliated with the publisher.
license: MIT
compatibility: Python 3.8+, standard library only. No network needed. Optional network access to www.ecb.europa.eu for exchange rates.
---

# bounty-net

Tells what a One Piece Card Game sale leaves in your pocket and what a cross-border buy really costs.
It does arithmetic on dated fee tables: each line is printed with its rule, its source and the date it was checked.
It never guesses a fee. When a number has no source, it stops and asks.

The ONE PIECE CARD GAME is a product of its publisher. This skill is unofficial.

## Commands

Run from this skill folder with `python scripts/costs.py` (`python3` on macOS and Linux). Add `--json` to any command for machine output.

### net: what you keep on one venue

```
python scripts/costs.py net --price 1250 --venue ebay-us --shipping-cost 6 --buy-price 760
```

```
Fees
  Final value fee                                    -165.63 USD
      rule: 13.25% of the total sale amount (item + shipping + buyer sales tax) up to 7,500 USD per item, 2.35% on the part above 7,500 USD.
      source: https://export.ebay.com/... | checked 2026-12-21 | third-party, verify
  Per-order fee                                        -0.40 USD
Total fees (13.28% of the sale price)                -166.03 USD
YOU KEEP (net proceeds)                             1,077.97 USD
Profit (estimate)                                     317.97 USD
Return on cost (profit / buy price)                        41.8%
Break-even sale price on this venue                   883.46 USD
```

Flags: `--shipping-charged` (what the buyer pays you for shipping), `--shipping-cost` (what shipping costs you), `--other` (sleeve, mailer, grading fee), `--buy-price` (your full cost of the card), `--buyer-tax-rate` (sales tax or VAT added at checkout: it raises the fee base on eBay, TCGplayer and Whatnot), `--fee-rate` (your real commission rate, replaces the table), `--fee-fixed`, `--include-payout`.

Venues: `ebay-us`, `ebay-uk`, `tcgplayer`, `cardmarket`, `whatnot`, `mercari-jp`, `snkrdunk`, `local`, and `custom` (your own rate: `--venue custom --currency GBP --fee-rate 0.1`).

`local` has no currency of its own: pass `--currency`, or the tool uses USD and says so. On `local`, `--fee-rate` is charged as a fee at your rate (a payment app, for example). Amounts are plain numbers such as `1250.50`. A card code or a listing title in place of a price is refused.

### compare: the same card on several venues

```
python scripts/costs.py compare --price 1250 --venues ebay-us,tcgplayer,cardmarket,local --currency USD --buy-price 760
```

```
#   Venue                    Sale price          Fees   Fee %       You keep         In USD   Profit USD  Return
1   Local cash sale        1,250.00 USD      0.00 USD      0%   1,250.00 USD   1,250.00 USD   490.00 USD   64.5%
2   Cardmarket             1,167.79 EUR     58.39 EUR      5%   1,109.40 EUR   1,187.50 USD   427.50 USD   56.3%
3   TCGplayer Marketplace  1,250.00 USD    106.55 USD    8.5%   1,143.45 USD   1,143.45 USD   383.45 USD   50.5%
4   eBay US                1,250.00 USD    166.03 USD   13.3%   1,083.97 USD   1,083.97 USD   323.97 USD   42.6%
```

By default the same price is assumed on every venue, converted at the ECB reference rate. That is rarely true. When you have the real price of a venue, pass it in that venue's currency: `--price-at cardmarket=980`. Pass your own rate for a venue with `--fee-rate-at whatnot=0.05`. Venues whose fee is unknown are listed under "Not computed" with the flag to give.

One card is one version in one language. TCGplayer lists English One Piece cards only, and the output says so: do not compare a Japanese card there, and do not carry the price of one language to another.

### breakeven: the price you need

```
python scripts/costs.py breakeven --buy-price 760 --venue ebay-us --target-margin 0.2
```

```
BREAK-EVEN SALE PRICE                                 876.54 USD
The card must sell 15.3% above your buy price before you earn anything.
PRICE FOR THE TARGET (20%)                          1,051.76 USD
  target: profit of at least 20% of the buy price
```

`--target-margin 0.2` means a profit of 20% of the buy price. Use `--margin-basis sale` for 20% of the sale price.

### landed: what a cross-border buy really costs

```
python scripts/costs.py landed --price 20000 --currency JPY --from JP --to FR --shipping 3000 --proxy buyee --out-currency EUR
```

```
Goods price                                           20,000 JPY
Shipping                                               3,000 JPY
Buyee service fee                                        500 JPY
Customs duty                                             519 JPY
      rule: Consignments worth 150 EUR or less: flat customs duty of 3 EUR per item type ... from 2026-07-01 until 2028-07-01.
VAT / GST                                              4,704 JPY
      rule: France standard VAT rate 20%. ...
LANDED COST (estimate)                                28,723 JPY
  in EUR                                              166.15 EUR
  added on top of the goods price              8,723 JPY (43.6%)
```

Rates come from the flags `--duty-rate` and `--vat-rate`, or from the sourced table (27 EU countries, United Kingdom, United States, Australia, Canada). When the table has no sourced duty rate, the tool prints what is known, says `Give --duty-rate`, and exits with code 2:

```
python scripts/costs.py landed --price 180 --currency EUR --from DE --to US --shipping 15
MISSING: the landed cost cannot be given yet.
- Customs duty for United States: unknown, ask the user. ... Give --duty-rate, a fraction such as 0.05 for 5%, or 0 if no duty applies.
Each 1 point of duty adds about 1.95 EUR.
```

For Japan to the United States, two third-party guides quote 12.5% and 15%. The tool shows both as unverified scenarios and still asks.

When only the duty rate is missing and the VAT rate is known, the output also gives the VAT at a duty of 0 and the landed cost it leads to, as a floor. Relay it as "at least", not as the landed cost.

Countries are two-letter ISO codes (`JP`, `US`, `GB`, `FR`, `MY`). The country names of the table are understood (`France`, `Japan`, `United Kingdom`). Any other name stops with exit code 1, and so does a three-letter code other than `USA` and `JPN`. A country that is not in the table (`MY`, `SG`) is accepted: the tool then asks for `--duty-rate` and `--vat-rate`.

Other flags: `--proxy buyee|zenmarket|neokyo`, `--bought-on marketplace|shop`, `--items N`, `--item-types N`, `--handling N` (carrier clearance fee), `--other N`, `--duty-base goods|goods-plus-shipping`, `--ignore-thresholds`, `--out-currency CUR`.

### tables and fx

```
python scripts/costs.py tables            # every table, with source, checked date, status
python scripts/costs.py tables --venue tcgplayer
python scripts/costs.py fx --from JPY --to USD --amount 42000
```

`tables` warns when a line is older than 30 days. All commands accept `--today YYYY-MM-DD` and `--fees PATH`.

### Exchange rates and network

No network is used unless a conversion is needed and no `--fx` is given. Then one file is read: the ECB daily reference rates (www.ecb.europa.eu), cached for 20 hours in `~/.cache/bounty-skill/` (env `BOUNTY_CACHE`). `--fx EUR/USD=1.07` supplies your own rate (1 EUR = 1.07 USD). `--offline` uses the cache only. ECB rates are reference rates: a bank, a card or a payment app converts at a worse rate.

### Exit codes

- `0`: computed.
- `2`: a number is missing. The message says which flag to give. Ask the user, then run again. A flag that is absent or badly written also exits with 2: the message then starts with `usage:`.
- `1`: stopped (wrong input, or the network answered 403, 429 or a challenge page). Do not work around it.

## Method

1. Start from the exact card. A price belongs to one version of one card: code, variant, language, condition or grade. If the user gives only a card code, hand over to bounty first. This tool takes prices, not card codes.
2. Ask for the missing inputs. Do not assume them.
   - Selling: the sale price and where it comes from (a sold price, or an asking price), the venue, the shipping the buyer pays, the shipping you pay, what the card cost you all in, the buyer's country if tax applies, and the seller's status on the venue (store, tier, private or business).
   - Buying across a border: price and currency, the country it leaves and the country it arrives in, shipping, the proxy service if any, the number of items.
3. Run the command. If it exits with code 2, relay the question to the user. Never fill an unknown fee with a number from memory.
4. Show every line: each fee with its rule, source, checked date and status. Say which lines are "third-party, verify". If the tool prints a stale-table warning, repeat it.
5. Always give the break-even price next to any profit figure.
6. For a flip or an arbitrage, chain the commands: `landed` gives the full cost of the buy, then `net --buy-price <landed cost>` on the venue where the card will be sold. Use `--out-currency` so that both are in the same currency.
7. Present the answer in this order: the card version, then the numbers with market, kind of number, currency and date, then the verdict with its assumptions and what is not included.
8. Word the verdict as an estimate. "At 1,250 USD on eBay US you keep about 1,078 USD, an estimated profit of 318 USD. Break-even is 883 USD. This assumes no buyer sales tax and a fee table checked on 2026-12-21 from a third-party source."

## What the numbers mean

- Prices, shipping and buy prices are user-supplied. The tool labels them that way.
- A fee is computed from a rule in `references/fees.json`. Status "primary" means the official page was read on the checked date. Status "third-party, verify" means a search summary or a guide: check the official page before a large sale.
- "unknown, ask the user" means no sourced number was found: eBay UK final value fee for cards, SNKRDUNK seller fee, the Whatnot commission of your tier, and customs duty rates for trading cards. For Whatnot the tool uses the top of the published range and says so.
- The buyer's sales tax is not your money, but eBay, TCGplayer and Whatnot charge fees on it. With no `--buyer-tax-rate` the fee is understated when tax applies.
- Each fee line is rounded to the smallest unit of the currency. Totals are the sum of the printed lines.
- Not included unless you pass them: promoted listings, store subscriptions, international fees, payout and conversion costs, carrier handling fees, your own income tax or VAT.

## Never

- Never say a deal, flip or arbitrage is profitable without running the costs and showing the break-even.
- Never price a bare card code. The version comes first (bounty).
- Never call an asking price a sale. If the price is an ask, say that the card may sell for less.
- Never invent a fee, a duty rate or a VAT rate. If the table says unknown, ask the user or point to the source page.
- Never act without the user's yes. This tool reads, computes and drafts. It does not buy, bid, list or sell.
- Never drive eBay pages, and never fetch marketplace pages to check a fee. Give the user the source URL to open.
- Never encourage opening packs, and never add break, razz or mystery features. Whatnot is in the table for its seller fee only.
- Never promise profit. Use "estimate" and "break-even".
- Never give tax or legal advice. Customs decides the real duty when the parcel arrives.

## Keeping the tables current

Fees change several times a year. `references/fees.json` is plain JSON: for each line change the number, the rule text, the source URL and the `checked` date. A line older than 30 days triggers a warning in every command that uses it. A user with a special rate (store, Pro, tier) can pass `--fee-rate`, or keep a personal copy and point to it with `--fees PATH` or the env variable `BOUNTY_FEES`.

## Handing over to the other bounty skills

- bounty: before any number, when the exact version is not known. It gives the real price per market: feed it into `--price` and `--price-at`. It also calls this skill for the cost part of a deal check.
- bounty-japan: gives yen prices and proxy choices. Feed them into `landed --from JP`.
- bounty-grade: a grading fee goes into `--other`; the expected value by grade is computed there.
- bounty-check: check the risk signs before a buy, whatever the margin says.
- Boxes and event cards: `net` and `landed` work in the same way.

Data: Bountypedia card index (bountypedia.com) and the public sources named above. Every source URL is in `references/fees.json` and is printed by `costs.py tables`.

Not financial advice. This is software that does arithmetic on public fee rules. Cards can sell for less than you paid.
