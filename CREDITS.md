# Credits

## Inspiration

The structure of this pack (one folder per skill, standard-library Python tools next to each skill, dated reference tables, a "never" list in every skill, offline tests) is inspired by **The Card skill** by Jake Schincariol, repository `Jakeschincariol/card-skill`, MIT License. The Bounty skill is a separate work for a different game, with its own data and its own rules.

## Card data

**Bountypedia card index** (https://bountypedia.com): codes, names, sets, rarities, versions and distribution texts for 13,822 One Piece cards, from the 1999 Carddass sets to the newest boosters. Facts only. The index holds no artwork. Each card links to its page on bountypedia.com.

## Public sources read at run time

The tools fetch these on the user's own machine, cache the result and print the source and the date next to every number. No price file is stored in this repository, apart from the small excerpts the offline tests run on (`tests/fixtures`).

| Source | What it gives | Etiquette the tools follow |
| --- | --- | --- |
| tcgcsv.com | A daily relay of TCGplayer catalogue and price data for the English market, United States dollars | The files change once a day: one sync a day at most, cached for 20 hours, an identifiable user agent, a pause between requests. A thank-you link is what the maintainer asks for. This product uses TCGplayer data but is not endorsed or certified by TCGplayer. |
| Cardmarket public price guide files (downloads.s3.cardmarket.com) | Daily price guide and product list for Europe, euros: trend, avg1, avg7, avg30 | One download a day, cached for 20 hours. Numbers are computed and shown locally; the raw files are not republished. The cardmarket.com website itself is never fetched. |
| Yuyu-tei (yuyu-tei.jp) | Retail asking prices and buy-list prices of a Japanese card shop, yen | Set pages only, at most one request every 2 seconds, cached, robots.txt respected. Prices are shown as asking prices, never as sales. |
| European Central Bank reference rates (www.ecb.europa.eu) | Daily euro foreign exchange reference rates | One small file a day, cached. The rates are published for information; every conversion prints the rate and its date. |

Every tool stops on a 403, a 429 or a challenge page and says so. None of them calls eBay, TCGplayer.com, Cardmarket.com pages, PriceCharting, Mercari, Yahoo! Auctions, the SNKRDUNK API or PSA pages.

One more request leaves the pack, and it is not a source: once a day, `bounty.py` reads the latest version number at https://bountypedia.com/skill/version.json (see Updates in the README; `BOUNTY_UPDATE_CHECK=0` turns it off).

## Trademarks

ONE PIECE and the ONE PIECE CARD GAME belong to their owners. See DISCLAIMER.md. This project is unofficial.
