# A filled block

Reference notes of the bounty-sell skill. Read this file when a line of the block of `SKILL.md` is unclear.

The user and their answers are made up: they live in the United States, hold the English alternate art of OP05-119 from OP-05, raw, say they matched it on its Bountypedia page, call it Near Mint with no defect seen, ask for an eBay listing, and give no rule of their own and no postage quote. The prices, the page, the fees and the links are the real output of these commands, run on 2026-12-21 from the user's folder. `<skill>` is the folder of `SKILL.md`.

```bash
python3 "<skill>/../bounty/scripts/bounty.py" card OP05-119 --set OP-05 --art "alternate art" --lang en --raw --condition "Near Mint" --country US --page op05-119-p1
python3 "<skill>/../bounty/scripts/cardid.py" code OP05-119
python3 "<skill>/../bounty-net/scripts/costs.py" compare --price 140.54 --currency USD --venues tcgplayer,ebay-us,whatnot,local
python3 "<skill>/../bounty-net/scripts/costs.py" tables
```

```
SELL PLAN                                                           2026-12-21
CARD        OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, Near Mint   [confirmed]
            10 versions of this code in the card list. Look-alike: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20).
            Page: https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
IN HAND     yes
PRICES      140.54 USD   TCGplayer market price = recent sales average, printing "Alternate Art" of OP05, data 2026-12-20
            155.89 EUR   Cardmarket trend (avg7 168.61 EUR, avg30 159.34 EUR), printing 2 of 3 paired by rank, data 2026-12-21, for reference
            Last sales: not checked yet
VENUES      Local cash sale: sale 140.54 USD -> net 140.54 USD   fees 0.00 USD, no fee line
            Whatnot: sale 140.54 USD -> net 124.92 USD   fees 15.62 USD (top of rate range), third-party, verify, checked 2026-12-21
            TCGplayer Marketplace: sale 140.54 USD -> net 121.62 USD   fees 18.92 USD, third-party, verify, checked 2026-12-21
            eBay US: sale 140.54 USD -> net 121.52 USD   fees 19.02 USD, third-party, verify, checked 2026-12-21
LIQUIDITY   Local cash sale: no data: no price file covers this venue
            Whatnot: no data: no price file covers this venue
            TCGplayer Marketplace: market price 140.54 USD = recent sales average, data 2026-12-20, no flag printed
            eBay US: not checked yet
TIMING      Later sets hold a version of this code: PRB-01 (released 2024-07), OP-09 (2024-08), OP-11 (2025-03), Anniversary Sets (2025-09). Card list of 2026-12-21, the Japanese catalogue.
            The median single lost 19.9% between 2026-01-02 and 2026-12-05, and 35% of 1,521 tracked cards rose (nerdsnack.com, 2026-12-05).
PLAN        SELL HERE AT 140.54 USD on eBay US, net 121.52 USD. Floor none: no rule given
  Assumes     United States, venue chosen by the user, Near Mint as the user states, shipping not counted (no postage quote), no buyer sales tax, payout in USD, fee lines not read on the official page. The ranking is on what the user keeps: it does not rank how fast the card sells or how safe the sale is.
  Changes if  the copy is below Near Mint; the last sales on eBay come back and their median is not 140.54 USD; the eBay fee of the user is not the one of the table.
DRAFT       OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 English Near Mint One Piece Card Game
            Card: OP05-119 Monkey.D.Luffy
            Version: Secret Rare, alternate art. Set: OP-05 Awakening of the New Era. Language of the card: English.
            Condition: Near Mint.
            Defects: No defect seen under direct light, front and back.
            Photos: this exact copy, front and back, no filter.
            Shipping: sleeve, toploader, rigid mailer, tracked with signature, from the United States. Sent within <n> days of payment.
            Returns: <policy>.
            Photo list: the front and the back of this exact copy, under direct light, with no filter.
SHIPPING    100 to 500 USD: sleeve, toploader closed with removable tape, sealed bag, two stiff boards, rigid mailer; tracked with signature, insured for the sale price
LINKS       eBay, sold listings: https://www.ebay.com/sch/i.html?_nkw=OP05-119+alternate+art&LH_Sold=1&LH_Complete=1&_sop=13
            PriceCharting: https://www.pricecharting.com/search-products?q=OP05-119+one+piece&type=prices
            TCGplayer, search: https://www.tcgplayer.com/search/one-piece-card-game/product?productLineName=one-piece-card-game&q=OP05-119&view=grid
NEXT        Fill the two placeholders of the draft, then post it yourself on eBay.
Card list of 2026-12-21. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

How each line was filled:

- CARD, PRICES and LINKS. Parts 1 and 2 and the LINKS of `bounty.py card`, copied as printed. The user matched the page, so `--page` was passed and the label is `[confirmed]`. The Cardmarket line keeps `for reference`, because the user is in the United States.
- The reference. 140.54 USD is the reference price for a venue in the United States, by the table of the bounty skill. On Cardmarket the reference would be the trend, 155.89 EUR: the avg7 is shown beside it, never used in its place.
- VENUES. The four venues of the United States, in the order `compare` prints them, at the same reference because they share a region. The status and the date of the fee lines come from `tables`.
- LIQUIDITY. Only TCGplayer shows sales of this printing. The user chose eBay, so the plan names eBay; with no choice it would name TCGplayer, the only venue whose entry shows sales.
- TIMING. The later sets are in the output of `cardid.py code`. The second line is a fact of `references/timing.md`.
- PLAN. The last sales are optional for a raw English card with a market price: the links are given and the plan does not wait.
- SHIPPING. 140.54 USD falls in the band of 100 to 500 USD of `references/shipping.md`.
