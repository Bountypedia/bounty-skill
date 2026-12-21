# A Japanese box or an English box

Reference notes of the bounty-sealed skill. Read this file when the product is a Japanese box or is bought in Japan, or when the user hesitates between the Japanese and the English box of a set. `SKILL.md` comes first.

## Two products, two prices

The Japanese box and the English box of a set are two products: one block each, and no number of one in the block of the other. Run `bounty.py sealed` once with `--lang jp` and once with `--lang en`. TCGplayer lists English products only, so a Japanese product has no TCGplayer line and no asking price in the files. On Cardmarket the Japanese product carries `(Non-English)` in its name: it is a price level in Europe, in EUR, never compared with a TCGplayer number.

Real output of `bounty.py sealed OP05 --product "booster box"` on 2026-12-21: with `--lang en`, TCGplayer market price 1,000.37 USD (file of 2026-12-20) and Cardmarket trend 650.81 EUR (file of 2026-12-21); with `--lang jp`, Cardmarket trend 161.02 EUR for `Awakening of the New Era Booster Box (Non-English)` (file of 2026-12-21) and `no data: the price files hold no asking price for a Japanese product`.

## Dated facts

- At the OP-17 release (2026-08-24) both boxes traded above retail on the secondary market: the Japanese box at 13,000 to 21,000 JPY on Yahoo! Auctions, the English box at 391.42 USD.
- A Japanese box bought on the secondary market and shipped was estimated at 110 to 260 USD landed in the OP-17 snapshot of 2026-08-24 (shonentcg.com).
- "Heavy pack" listings at 19,000 to 22,000 JPY were seen on Yahoo! Auctions on 2026-08-24: packs get weighed, so loose packs are what was left after the weighing.

Quote a fact with its date and its source or its site, as written here.

## The landed cost of a box bought in Japan

The `landed` command of `SKILL.md` words its lines for a card: `--price-jpy` takes the price of one box and `--items` the number of boxes.

- Without `--duty-pct` it prints `NO TOTAL` for the United States, with what it knows about the rate and its source. Put its question to the user and never fill the rate in.
- `--shipping-ref` stops at `ems-1kg`. For a heavier parcel, ask the user for the shipping quote and pass it with `--shipping-jpy`.
- With `--proxy buyee` the output ends on a referral link of Bountypedia. The bounty-japan skill says when to show it, and `--no-referral` hides it.

Real output of that command on 2026-12-21, one box at 5,760 JPY sent to the United States: 35.67 USD box + 3.10 USD proxy fee + 32.82 USD EMS up to 1 kg + 4.46 USD duty = 76.04 USD, at the ECB rate of 2026-12-18. The tool marks the proxy fee `unverified`, and the 12.5% duty was typed in by hand. The total leaves out the packing fee, the payment fee and the carrier clearance fee: the tool lists them as not in its table or not included. In this output the shipping costs almost as much as the box.

Buying at the retail price is the whole difference between this output and the second dated fact above.

## The wrap of a Japanese box

Before you ask for photos of a wrap, read point 1 of the list `Sealed box or packs` that `card-checks --sealed` prints: it says what is reported on the wrap of Japanese boxes, with its source, and what to judge in its place.
