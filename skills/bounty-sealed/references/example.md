# A worked example

Reference notes of the bounty-sealed skill. Read this file when you print the block for the first time. `SKILL.md` comes first.

The listing is made up: an English OP-05 booster box at 600.00 USD from a private seller, with the seller's own photos, no returns and no shipping price, read by a user in the United States. The user gave no retail price and nobody read the official site. Every other number is the real output of these commands, run on 2026-12-21 from the user's folder (`<skill>` is the folder of `SKILL.md`):

```bash
python3 "<skill>/../bounty/scripts/bounty.py" sealed OP05 --product "booster box" --lang en --country US
python3 "<skill>/../bounty/scripts/prices.py" sealed OP05 --json
python3 "<skill>/../bounty/scripts/cardid.py" set optcg/op-05
python3 "<skill>/../bounty-check/scripts/fakecheck.py" listing --input listing.json --sealed --market-price 1000.37 --market-source "TCGplayer market price = recent sales average" --market-date 2026-12-20
```

`listing.json` holds what the user pasted, and nothing else:

```json
{"title": "OP-05 Awakening of the New Era Booster Box English sealed", "price": 600, "currency": "USD", "photos": "own", "returns": "no"}
```

```
SEALED CHECK                                                        2026-12-21
PRODUCT     OP-05 booster box, English, sealed   [ASSUMED: set, product and language named by the user]
RETAIL      not checked yet
MARKET      this product only, as bounty.py sealed prints it
  US        1,000.37 USD  TCGplayer market price = recent sales average, Awakening of the New Era - Booster Box, data 2026-12-20
            899.00 USD on TCGplayer, an asking price, Awakening of the New Era - Booster Box, data 2026-12-20
  EU        650.81 EUR  Cardmarket trend, Awakening of the New Era Booster Box, data 2026-12-21, for reference
  SALES     no data: the link builder covers single cards
PREMIUM     not computed: no retail price
CYCLE       not checked yet: Japanese set released 2023-08 (card list of 2026-12-21), English release date and print status not read; reprint facts not checked yet
COSTS       600.00 USD (asking price, user-supplied) + shipping not stated = ALL-IN 600.00 USD before shipping and sales tax
RISK        30/100 MEDIUM: price far under the market price (+20), no returns (+10)
            Not checked: seller feedback, age of the seller account, payment method, country of shipping, the flaps, the glue and the wrap.
VERDICT     PASS
  Why         600.00 USD is 59% of the reference price of 1,000.37 USD: a price far under the market from a private seller, and the reseal checks are not done.
  Assumes     English booster box, buyer in the United States, private seller, shipping and sales tax not included.
  Changes if  the photos of the six sides and of the wrap seams show no reseal sign; the seller takes returns; the payment goes through the platform's checkout.
LINKS       TCGplayer, product page: https://www.tcgplayer.com/product/498734/one-piece-card-game-op05-awakening-of-the-new-era-awakening-of-the-new-era-booster-box
NEXT        Ask the seller for photos of all six sides of the box and close photos of the flaps or of the wrap seams.
SOURCES     tcgcsv.com (TCGplayer data), file of 2026-12-20 ; Cardmarket price guide file of 2026-12-21 ; Bountypedia card list of 2026-12-21 ; fakecheck.py, red flags checked 2026-12-21
Estimate from public data, not financial advice. A sealed product is a product: this check says nothing about what is inside. Nothing was bought, bid on, offered or listed.
```

How the block was filled:

- PRODUCT and MARKET: line 1, part 2 and part 3 of `bounty.py sealed`, copied as printed. The EU line keeps the words `for reference`, because the user is in the United States.
- LINKS: the `url` of the row `Awakening of the New Era - Booster Box` in `prices.py sealed OP05 --json`.
- CYCLE: the release month of `cardid.py set optcg/op-05`.
- VERDICT: line 1 of the verdict list does not apply, because a risk score of 30 is under the stop of the bounty skill and the payment was not stated. Line 2 applies: `fakecheck.py listing` found the sign `Price far under the market price`, and a seller nobody described counts as a private seller. The 59% is the figure the tool prints.
