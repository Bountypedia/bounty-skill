---
name: bounty-japan
description: >-
  One Piece Card Game (OPTCG) cards in Japanese: prices in Japan and the
  landed cost of a card bought there. Reads Yuyu-tei, a large Japanese card
  shop: the retail asking price and the shop buy price of each version of a
  card, in yen, EUR and USD at the ECB rate of the day. Computes the landed
  cost of a card bought in Japan line by line: price, proxy fee (Buyee,
  ZenMarket, Neokyo), shipping, import duty and VAT for US, GB, FR, DE, ES,
  IT, MY, SG, AU and CA. Holds a glossary for reading Japanese listings. Use
  when the user says "Japanese One Piece cards", "buy from Japan", "Mercari
  Japan", "Yahoo Auctions Japan", "Yuyu-tei", "is it cheaper in Japan",
  "landed cost", "proxy", "Buyee", "JP vs EN", "import a card from Japan", or
  pastes a Japanese listing.
license: MIT
compatibility: >-
  Python 3.8+, standard library only. Needs the bounty skill in the same
  skills folder: it holds the card list (prices work without it, the list of
  versions is skipped). Reads yuyu-tei.jp and www.ecb.europa.eu over HTTPS,
  cached 20 hours: in a sandbox, allow these two hosts or use --offline. Set
  BOUNTY_CACHE to a writable folder inside the workspace when the home folder
  is read-only. BOUNTY_TIMEOUT sets the wait per request (default 10 s).
---

# bounty-japan

Japan prices for Japanese-version ONE PIECE CARD GAME cards, read from one shop
(Yuyu-tei): what the shop asks and what the shop pays, per version.
The landed cost of a card bought in Japan, with every line and every assumption
shown, so the user can see whether a Japanese price is still a good price at home.
A glossary to read Mercari Japan and Yahoo Auctions listings. Unofficial project.

## Running the tool

`<skill>` stands for the folder that holds this SKILL.md. Call the script by its
full path, `<skill>/scripts/japan.py`, with the real folder in place of `<skill>`
and the whole path in quotes. Stay in the user's folder and do not change
directory: the script finds its own data, and file arguments are read from the
user's folder. Use python3; if that command does not exist (usual on Windows), use python or py -3.
Write each command on one line.

Add `--json` for machine output, `--offline` to use cached pages only. Standard
library only.

### card: one card number, every version the shop lists

```
python3 "<skill>/scripts/japan.py" card OP05-119
```

Real output, 2026-12-21 (shortened):

```
OP05-119 in Japan: Yuyu-tei, Japanese-version cards
Bountypedia index: Monkey.D.Luffy (モンキー・D・ルフィ), 10 versions known for this number
Source: op05 sell page read 2026-12-21 05:17 UTC (live)
Source: op05 buy page read 2026-12-21 05:17 UTC (live)
FX: 1 EUR = 172.87 JPY (ECB reference rate of 2026-12-18); 1 USD = 161.50 JPY (ECB reference rate of 2026-12-18)

Versions on the shop pages. A card number alone is not a card: pick one.
 1. モンキー・D・ルフィ(パラレル)  |  Parallel  |  rarity P-SEC (parallel of Secret Rare)  |  page op05
      retail asking price  19,800 JPY  (about 114.54 EUR, 122.60 USD)  |  sold out at the shop
      shop buy price       11,000 JPY  (about 63.63 EUR, 68.11 USD)  |  55.6% of the asking price  (was 8,000 JPY)
 2. モンキー・D・ルフィ(パラレル)(スーパーパラレル)  |  Parallel / Super Parallel  |  rarity P-SEC (parallel of Secret Rare)  |  page op05
      retail asking price  598,000 JPY  (about 3,459.25 EUR, 3,702.78 USD)  |  sold out at the shop
      shop buy price       400,000 JPY  (about 2,313.88 EUR, 2,476.77 USD)  |  66.9% of the asking price  (was 150,000 JPY)
Not read: other pages that can hold versions of this number (from the Bountypedia index): prb01, op09, op11, promo-op10. Add --set prb01,op09,op11,promo-op10 or --all-sets.
```

- The shop lists a card on the page of the set it was released in. A special
  reprint (SP) of OP05-119 sits on the page of the later set, a promo on a
  `promo-*` page. `--set op09,promo-op10` reads the pages you name, `--all-sets`
  reads every page the Bountypedia index names for the number (at most 6 sets,
  2 seconds between requests).
- `--fx EUR=172.87,USD=161.50` replaces the ECB rate (yen for one unit). The
  output then says "user-supplied rate".
- Two rows of one number can carry the same name and the same label: the P-SR
  and the SP of OP09-004 are both `シャンクス(パラレル)`. The rarity code is then
  what tells them apart, so the output spells it out: `SP (Special card)`,
  `P-SR (parallel of Super Rare)`. Read it out with the name.
- A code from before 2022 (C-A2) stops with exit code 2 and names the next
  step: the links tool of the bounty skill, then the last sales.
  `python3 "<skill>/../bounty/scripts/links.py" card C-A2 --lang jp`

### set: the dearest cards of a set in Japan

```
python3 "<skill>/scripts/japan.py" set op18 --min-price 3000
python3 "<skill>/scripts/japan.py" set promo-100 --sort buy --limit 10
```

Columns: number, rarity, name on the shop page, ask (retail asking price),
stock, buy (shop buy price), ask in EUR. `--sort price|buy|code`,
`--kind sell|buy|both`, `--limit 0` for every entry.

### sets: the set pages the shop has

```
python3 "<skill>/scripts/japan.py" sets
```

72 pages on 2026-12-21: `op01` to `op18`, `st01` to `st38`, `eb01` to `eb05`,
`prb01`, `prb02`, eight `promo-*` pages grouped by the number printed on the
card, and `don`.

### landed: the cost of the card once it is in your hands

```
python3 "<skill>/scripts/japan.py" landed --price-jpy 19800 --to FR --proxy zenmarket --shipping-ref ems-500g
```

Real output, 2026-12-21 (shortened):

```
  Card price                  19,800 JPY   = 114.54 EUR
                                [user-supplied] 1 x 19,800 JPY
  Proxy service fee           800 JPY      = 4.63 EUR
                                [unverified, check the proxy's page] ZenMarket, 800 yen per item, bought from a marketplace
  International shipping      3,150 JPY    = 18.22 EUR
                                [reference table, primary source] Japan Post EMS reference, ems-500g, zone 3; your proxy's own rate can differ
  Import duty                                3.00 EUR
                                [sourced] goods value 114.54 EUR is at or below 150.00 EUR: 3.00 EUR x 1 declaration line
  VAT (TVA)                                  27.15 EUR
                                [sourced] 20% on goods + international shipping + duty (135.76 EUR)

LANDED COST (estimate): 167.54 EUR  = about 28,963 JPY
  that is 46.3% above the card price
```

Every line can be replaced:

| Flag | Meaning |
|---|---|
| `--price-jpy N` | price of one card in yen (required) |
| `--to CC` | destination: US GB FR DE ES IT MY SG AU CA (required) |
| `--items N` | cards in the parcel at that price |
| `--proxy buyee\|zenmarket\|neokyo\|none` | proxy service; `--source shop` when the card comes from a shop and not from Mercari or Yahoo Auctions |
| `--domestic-jpy N` | shipping inside Japan (default 0: included in the listing price) |
| `--shipping-jpy N` or `--shipping-ref ems-500g\|ems-1kg` | international shipping; no default |
| `--proxy-fee-jpy`, `--packing-jpy`, `--payment-fee-pct`, `--insurance-jpy` | fees of the proxy and of the payment |
| `--duty-pct`, `--duty-flat`, `--duty-lines`, `--duty-base goods\|cif` | import duty |
| `--vat-pct`, `--vat-base goods\|cif` | VAT, GST or sales tax |
| `--declared-jpy`, `--clearance-fee` | customs value, carrier or broker fee |

`landed` reads the ECB rate for the conversion. With `--fx` it needs no network.

When a rate could not be sourced, the table holds no figure and the tool prints
`NO TOTAL` with the question to ask (exit code 2). On 2026-12-21 this is the
case for the US duty rate and for Malaysia above 500 MYR. Ask the user, or look
the rate up with them, then pass `--duty-pct` or `--vat-pct`. Do not fill it in
yourself.

Tables: `references/proxies.json`, checked 2026-12-21, each figure with its
source and status. Proxy fees come from a third-party page and are marked
"unverified, check the proxy's page". The tool warns when the tables are more
than 30 days old.

### terms: read a Japanese listing

```
python3 "<skill>/scripts/japan.py" terms --find コミパラ
python3 "<skill>/scripts/japan.py" terms --group risk
```

141 terms in `references/japan-terms.json`: versions (パラレル parallel, コミパラ
manga parallel, スペシャルカード SP, プロモ promo), conditions used by shops and
marketplaces (美品, 傷あり, 目立った傷や汚れなし), sealed product (未開封), listing
phrases (即購入可, 送料込み, 着払い, 専用), price words (買取, 万, 落札) and risk
signs (オリカ, サーチ済み, 素人検品). A Japanese word passed with `--find` arrives
intact on every system.

## Method

1. **Find the exact Japanese version.** Ask for the card number and what the
   card looks like: base art, parallel, manga-background parallel, stamp, promo
   origin, raw or graded. Hand over to bounty when the version is unclear.
   Never continue with a bare number.
2. **Read Japan.** Run `card <number>`. If the version the user holds is not in
   the list, read the other pages named under "Not read". Match by picture: the
   shop uses its own labels (Super Parallel, 箔押し, 刻印なし).
3. **Read the listing the user is looking at.** A Mercari Japan or Yahoo
   Auctions listing is read by the user, or pasted or sent as a screenshot.
   Use `terms` for the condition and the risk words. Note the price, whether
   shipping inside Japan is included (送料込み), and the seller's condition
   claim. The tool never opens these sites.
4. **Compare like with like.** Compare only with Japanese-version prices in the
   West: Cardmarket Japanese expansions through bounty, and eBay sold
   listings only if the user pastes them. A Japanese card and its English
   version are two products with two prices.
5. **Compute the landed cost.** Ask for the destination country, the proxy and
   the shipping quote. Run `landed`. Read out the lines marked "assumption",
   "unverified" or "not included".
6. **Margin.** Pass the landed cost per card to bounty-net for the selling
   fees and the outbound shipping, and get the break-even resale price, in the
   currency of the landed cost:
   `python3 "<skill>/../bounty-net/scripts/costs.py" breakeven --buy-price 167.54 --venue cardmarket`

How to present the answer:

- Versions first, with the Japanese name as the shop writes it and the English
  reading next to it. Say which version was assumed.
- Then the numbers, each with its market, its kind, its currency and its date:
  "Yuyu-tei retail asking price, 19,800 JPY, page read 2026-12-21, sold out",
  "Yuyu-tei shop buy price, 11,000 JPY". The buy price is a floor for a clean
  copy. The asking price is not a sale.
- Then the landed cost with its assumptions, then the verdict as an estimate:
  the break-even resale price, what is unverified, the risk signs (thin market,
  condition claim, proxy inspection, customs threshold nearby).
- Say what the tool cannot see: sold prices in Japan (Mercari, Yahoo Auctions,
  SNKRDUNK), graded prices, damaged-copy prices.

## Referral link

The `landed` command prints one referral link, for Buyee, under the estimate when
`--proxy buyee` is used. It is always labelled "Referral link (disclosed)" and says what the
user gets (a 1,000 JPY coupon off international shipping for a new member) and what
Bountypedia gets (a Buyee coupon after the first purchase). `--no-referral` hides it.

- Mention it at most once in an answer, only when the user is choosing a proxy or asks how
  to buy from Japan, and always with the words "referral link of Bountypedia".
- It never changes a fee, a total or the order in which proxies are compared. Compare
  proxies on their fees and on what the user needs. If another proxy is cheaper for this
  parcel, say so.
- Never present it as a discount on the card or as a reason to buy.

## Never

- Never price a bare card number. List the versions and make the user pick.
- Never compare a Japanese version with an English version as the same card.
- Never call an asking price a sale. Yuyu-tei rows are "retail asking price"
  and "shop buy price", nothing else.
- Never scrape Mercari, Yahoo Auctions, eBay, SNKRDUNK or any site behind a
  login or an anti-bot page. The user reads or pastes those listings.
- Never drive eBay pages. Never work around HTTP 403, 429 or a challenge page:
  the tool stops (exit code 3) and waits one hour before it calls the host again.
- Never invent a duty, VAT or proxy figure. A missing figure is a question for
  the user.
- Never buy, bid, message a seller or place a proxy order. The tool reads,
  computes and drafts. Nothing is done without the user's yes, and the user
  does it.
- Never promise a profit. Say "estimate", "break-even" and "risk signs".
- Never encourage opening packs or buying sealed product to open it.
- No tax or legal advice: customs decides the classification, the value and
  the exchange rate.

## Hand over

Each skill named here sits next to this one, in the same skills folder. Its
tools are at `<skill>/../<skill name>/scripts/`. If that folder is missing, say
that the skill is not installed.

- bounty: which version is this card (parallel, manga parallel, promo origin),
  then Japanese-version prices in the West (Cardmarket Japanese expansions),
  the last sales and the cheapest listings as links, and English-version
  prices when the user wants both, kept apart. It also calls this skill when
  a listing is in Japan.
- bounty-net: selling fees, outbound shipping, break-even from the landed cost.
- bounty-grade: grade it or not, once the card is in hand.
- bounty-check: checks before paying for a high-value card or a sealed box.
- A Japanese booster box: use `landed` with the box price and a heavier
  shipping quote.

## Sources and manners

- Yuyu-tei set pages, static HTML, no key: `https://yuyu-tei.jp/sell/opc/s/<slug>`
  and `https://yuyu-tei.jp/buy/opc/s/<slug>`. The site's robots.txt has no
  Disallow for general agents (read 2026-12-21). One page per set, 2 seconds
  between requests, 20 hour cache, one retry at most, User-Agent
  `bounty-skill/0.1 (+https://bountypedia.com)`.
- ECB euro reference rates: `https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml`.
- Hosts read, HTTPS only: `yuyu-tei.jp` and `www.ecb.europa.eu`. Each request
  waits 10 seconds at most; `BOUNTY_TIMEOUT` changes it (seconds).
- Cache folder: `BOUNTY_CACHE` if set, else `~/.cache/bounty-skill/`, else
  `bounty-skill` in the system temporary folder. When none can be written the
  tool runs without a cache and prints one note. Set `BOUNTY_CACHE` to a folder
  inside the workspace when the home folder is read-only.
- Card list: `BOUNTY_DATA_DIR`, else the copy that ships with the bounty skill
  (`<skill>/../bounty/data/cards-index.json`), else the cache folder. Without
  it the tool prints "Bountypedia card index not found" and still gives the
  prices: say that the list of versions was skipped. Never open or search that
  file yourself (1.9 MB): the tool reads it.
- Exit codes:
  - 0: done.
  - 2: a refused input, in one line that starts with `STOP:` (a bad card
    number, a bad flag, no command, a page that is not usable). Also `landed`
    with `NO TOTAL`: ask the user the question it prints.
  - 3: the shop refused the request (HTTP 403 or 429, a challenge page). The
    tool stops, does not call the host again for one hour, and says "Wait at
    least one hour, or use --offline to read the cached pages."
  - 4: `--offline` and the page is not in the cache:
    `STOP: Offline: no cached copy of <page>. Run once without --offline.`
  - 5: the network or the sandbox blocks a host:
    `STOP: The sandbox or the network blocks yuyu-tei.jp. Allow yuyu-tei.jp, www.ecb.europa.eu, or run with --offline.`
    Give the user that line as `no data` with its reason, name the hosts to
    allow, and go on with what is left. `landed` with `--fx` still works.
- Limits: one shop is not the Japanese market. Prices are for undamaged raw
  cards. The page carries no price date, so the date shown is the time the page
  was read.

Data: Bountypedia card index (bountypedia.com) and the public sources named above
