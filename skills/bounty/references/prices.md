# prices.py: the price ladder

Reference notes of the bounty skill, for action 2 (find the real price). Read this file when the ladder of a card number has to be read, or when two markets are compared.

Shows the real price of a ONE PIECE CARD GAME card, printing by printing, on TCGplayer (US, USD) and Cardmarket (Europe, EUR).
One card number can cover ten printings with prices from 20 USD to 13,000 USD: the tool lists them all so the right one gets picked.
Every number comes with its market, its kind, its currency and the date of the data.

Part of the Bounty skill by Bountypedia. Unofficial, fan-made.

## The tool

`scripts/prices.py`, Python 3.8+, standard library only, nothing to install. Run it from this skill folder. Use `python3` where `python` does not exist.

```
python scripts/prices.py card OP05-119
python scripts/prices.py card OP05-119 --currency EUR
python scripts/prices.py card OP09-004 --price 150 --currency EUR
python scripts/prices.py spread OP09-004
python scripts/prices.py sealed OP05
python scripts/prices.py sources
python scripts/prices.py expansions --check
```

Flags on every command: `--json` (machine output, money as decimal strings), `--offline` (disk cache only), `--fx 1.07` (your own USD per EUR rate, shown as user-supplied).

### card: the ladder

`card <code>` lists every printing of one card number on both markets, cheapest first.

Real output, cut (data of 2026-12-20 and 2026-12-21):

```
OP05-119  Monkey.D.Luffy
One card number, 31 printing rows found (10 on TCGplayer, 21 on Cardmarket). A price belongs to one printing, never to the bare number.

TCGPLAYER  US market, English cards, USD
  TCGplayer prices via tcgcsv.com, file dated 2026-12-20 20:01 UTC
  market = recent sales average. low = lowest asking price, not a sale.
  #   variant        group       market USD    low USD  TCGplayer product name
  1   Reprint        PRB01            19.66      18.49  Monkey.D.Luffy (OP05-119) (Reprint)
  2   base           OP05             21.09      17.99  Monkey.D.Luffy (119)
  4   Alternate Art  OP05            140.54     123.94  Monkey.D.Luffy (119) (Alternate Art)
  6   Wanted Poster  OP09            562.69     425.00  Monkey.D.Luffy (Wanted Poster)
  8   SP Gold        OP11         13,000.00  49,999.95  Monkey.D.Luffy (119) (SP) (Gold)
  10  Manga          OP05   no recent sales   8,500.00  Monkey.D.Luffy (119) (Alternate Art) (Manga)
  ! #10 Manga: no recent sales: the low is an asking price, not a sale

CARDMARKET  EU market, EUR
  English printings
    expansion 5426: OP05 booster (EN, high confidence)
      printing  trend EUR   avg7 EUR  avg30 EUR  note
      1 of 3        13.25      13.10      13.56  = TCGplayer 'base' (paired by rank, see spread)
      2 of 3       155.89     168.61     159.34  = TCGplayer 'Alternate Art' (paired by rank, see spread)
      3 of 3    12,008.32  11,325.00   8,292.16  = TCGplayer 'Manga' (paired by rank, see spread)
  Japanese printings (Cardmarket Japanese / Non-English expansions). Never compare these with TCGplayer
    These rows carry no art name: show every row of an expansion or none, never one row picked by its rank or its price.
    expansion 5481: OP05 booster (JP, high confidence)
      1 of 3         4.02       3.75       3.78
      2 of 3        87.41      88.83     132.08
      3 of 3     3,672.86   3,672.79   2,640.04  lowest ask 5,900.00 EUR is above trend: few copies listed

THE LADDER  cheapest to dearest printing, per market
  TCGplayer: 19.66 USD (Reprint, PRB01) to 13,000.00 USD (SP Gold, OP11) = x661; 10 printings, 8 priced
```

- `--currency USD|EUR` adds a converted column with the ECB rate and its date.
- `--price 150 --currency EUR` takes a price the user was quoted (shown as user-supplied) and lists the six printings whose price is nearest, cheaper and dearer alike (nearest = smallest multiple between the two prices). It answers "is this price fair" only once the printing is known. Without `--currency` the price is read as USD and the output says so. `1,250.50` is read as 1250.50; `nan`, zero, a negative number or a decimal comma stop the tool.
- `--groups OP13,PRB02` reads extra TCGplayer groups (abbreviation without spaces, or group id). The tool reads only the home set of the number plus the sets named by the Cardmarket catalogue and the Bountypedia index, never all 92 groups. It says which groups it read.

### spread: TCGplayer vs Cardmarket, English printings only

`spread <code>` pairs the printings of one set on both markets and shows the gap after FX. It pairs only when all of this holds:

1. the same number of printings on both sides;
2. the TCGplayer price order matches the usual variant order (base, then Alternate Art or Parallel, then SP, Wanted Poster or Treasure Rare, then Manga);
3. the Cardmarket price order matches its creation order (first created is the cheapest);
4. every ratio (Cardmarket in USD divided by TCGplayer) sits between 0.4 and 2.5;
5. the language of the Cardmarket expansion is established with high or medium confidence in `references/expansions.json`.

Otherwise it prints `pairing uncertain, compare by hand` with both lists and the reason. Japanese Cardmarket rows are never compared with TCGplayer. Promo and event printings are listed and not paired.

```
OP09 booster  TCGplayer group OP09  <->  Cardmarket expansion 5755 (EN, high confidence)
  variant        TCGplayer USD  Cardmarket EUR  Cardmarket in USD  gap USD   gap %  ratio
  base                    1.89            0.87               0.93    -0.96  -50.7%   0.49
  Alternate Art          25.15           17.64              18.88    -6.27  -24.9%   0.75
  Wanted Poster         192.66          174.65             186.95    -5.71   -3.0%   0.97
  Manga               1,746.66        1,963.22           2,101.43  +354.77  +20.3%   1.20

OP13 booster  TCGplayer group OP13  <->  Cardmarket expansion 6187 (EN, high confidence)
  pairing uncertain, compare by hand
  why: Cardmarket price order does not match its creation order (first created is not the cheapest)
```

The gap is a difference between two price levels. It is not a profit: fees, shipping, customs, tax and FX cost are missing.

### sealed

`sealed <set code>` lists booster packs, boxes, cases, double packs and decks of a set on both markets, with English and Japanese product shown apart on Cardmarket.

### sources and expansions

`sources` prints the three sources, the date of each dataset, the state of the cache and the etiquette. `expansions` prints the map that gives each Cardmarket expansion its language; `expansions --check` compares the map with today's files and names any new expansion. How the map was built: `references/expansions-notes.md`.

## Method

1. **Settle the card first** (`SKILL.md`, "Settling the card"). Ask for the card number printed on the card (bottom right, like OP05-119), the language and what makes the art special (same art as the common card, full art, manga panels, wanted poster, SP, gold). `cardid.py` gives the versions and their pages; a photo or a listing title is enough for it.
2. **Run `card <code>`.** Read the whole ladder, not the first line.
3. **Card not settled: the printings, never one price.** Two or three candidates: one price line each, named as the tool names them (variant and group). More: the lines of THE LADDER, one per market. End with the question. A card labelled `[ASSUMED: <why>]` goes on with its printing.
4. **Then the numbers, each with source and date.** For the chosen printing give: TCGplayer market price (recent sales average, USD, date), Cardmarket trend with avg7 and avg30 (EUR, date). Give the low only as "lowest asking price".
5. **Warn on thin markets.** Say it when you see one of these risk signs:
   - TCGplayer market price is empty ("no recent sales"): only asking prices exist, and one seller sets them.
   - The lowest ask sits far above the market price: few copies are listed.
   - Cardmarket avg7 and avg30 differ by more than 40%: the price is moving or rests on very few sales.
   - Cardmarket has no avg7: no sale this week.
   - A price in four figures often rests on very few sales: give it as an estimate with a wide range.
6. **For "is this price fair"**, run `card <code> --price X --currency USD|EUR`, confirm the printing and the language, then compare the quoted price with the market price or trend of that printing only. Say the difference in percent and say what the comparison leaves out: condition, shipping, fees.
7. **For a cross-market question**, run `spread <code>`. Report paired rows with the evidence line. Where the tool says "pairing uncertain", say so and show both lists; do not pair by eye.
8. **Close with the block of `SKILL.md`**: the printing and how it was matched, the language, raw with the condition, the kind of each number, the dates, the FX rate when one was used. NEXT names one step: bounty-net for a net number, bounty-japan for a Japanese card.

## The last sales and the exact pages

The files hold no graded price, no sale of a promo outside the groups read, nothing for a card from before 2022 and nothing for a language other than English and Japanese. For these, and for a printing the tool flags, the price is the last sales:

```
python scripts/links.py card OP05-119 --version manga --grade "PSA 10" --lang jp
python scripts/links.py comps --currency JPY --sale 2026-12-10:16200 --sale 2026-11-28:15800 --sale 2026-11-02:17000
```

- `links.py card` prints the search on each site where a card of that language and that era trades. For an exact product page in place of a search, pass `--tcgplayer-url` (the `url` of the matching row in `prices.py card --json`) and `--cardmarket-id` (its `id_product`).
- `links.py comps` takes the sales of one currency, named by `--currency`. It keeps the dated sales of the last 90 days, counts a repeated sale (same date, same price) once, and ends on one of four calls: `usable` (a median and a range), `thin market, no price` (fewer than 3 recent sales), `check first` (lowest and highest more than 60% of the median apart: probably not the same card), `dates missing, no price yet`. Only `usable` gives a number.
- A Japanese card: the rows under "Japanese printings" carry no art name. Show every row of the expansion of the card's set, each with `not matched to an art by the tool`, or none.

## What each number is

| Number | Market | What it is | Currency |
|---|---|---|---|
| market | TCGplayer | TCGplayer market price = recent sales average. Empty when there are no recent sales | USD |
| low | TCGplayer | lowest asking price. Not a sale | USD |
| trend | Cardmarket | Cardmarket trend price, built from recent sales | EUR |
| avg7, avg30 | Cardmarket | average sale price over 7 and 30 days (singles only) | EUR |
| avg | Cardmarket | average sale price, period not stated in the file (the only average for sealed) | EUR |
| low | Cardmarket | lowest asking price. Often one odd listing, used only as a note | EUR |
| price given with `--price` | none | user-supplied | as given |

Prices are for raw cards. The files carry no condition, no graded price and no sales count. TCGplayer data covers English cards only. Cardmarket files hold English and Japanese printings in separate expansions with no label: `references/expansions.json` maps each expansion to a language with its evidence. An expansion marked `unknown` is shown apart and never compared.

## Never

- Never price a bare card number. A card that is not settled gets the printings and the question, never one price.
- Never call an asking price a sale. "low" is an ask. An empty market price means no recent sale.
- Never compare a Japanese Cardmarket row with a TCGplayer price.
- Never present a gap between two markets as profit or as arbitrage that can be executed.
- Never pair printings by eye when `spread` says "pairing uncertain".
- Never buy, bid, list or sell. The tool reads and computes; the user acts, after saying yes.
- Never open, fetch, drive or read a marketplace, shop or grader page yourself (the list is in `SKILL.md`, Never). The user opens the link, then pastes or screenshots what they see.
- Never work around HTTP 403, HTTP 429 or a challenge page. The tool stops; tell the user and use `--offline` if a cached copy exists.
- Never encourage opening packs or boxes. Sealed prices are prices of sealed product, nothing more.
- Never promise a price will hold or rise.

## Next

- **cardid.py** (this skill): the user does not know which printing or language they hold. Go there first.
- **links.py** (this skill): a graded card (PSA, BGS, CGC) and any price that only a sold listing can give. It prepares the searches, then `links.py comps` computes the median of the sales the user brings back.
- **bounty-japan**: the card is Japanese. Cardmarket Japanese rows give a European level; Japanese shop prices are in bounty-japan.
- **bounty-net**: the user wants a net number after fees, shipping, customs and tax, or wants to know if a gap survives costs.
- **bounty-grade**: the question is whether grading a raw card pays.
- **bounty-check**: the price is far under the ladder for that printing. A price that low is a risk sign.

## Sources and etiquette

| Source | What | Updated |
|---|---|---|
| tcgcsv.com/tcgplayer/68/... | public daily relay of TCGplayer data, One Piece = category 68 | once a day, about 20:00 UTC |
| downloads.s3.cardmarket.com/productCatalog/... | Cardmarket public price guide and product catalogue, game 18 | once a day |
| www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml | ECB euro reference rates | working days |

The tool sends one honest User-Agent, waits at least 1 second between requests to a host, caches daily files for 20 hours in `~/.cache/bounty-skill/` (`BOUNTY_CACHE` overrides; the small `last-updated.txt` of tcgcsv is kept 1 hour only, so `sources --offline` can call it stale while the price files are still fresh), retries once at most, and stops on a block. With `--offline` it reads whatever copy is on disk: when that copy is older than 20 hours it prints a note, and the date next to each market stays the date of the data. Repeat that note to the user. Run `card` for the cards asked about, not for a whole set in a loop. The card index is found through `BOUNTY_DATA_DIR`, then the `data/` folder of this skill, then `~/.cache/bounty-skill/cards-index.json`; the tool works without it and says so in one line.

In a sandbox with no network (the default of several coding agents) the tool stops with exit code 5 and names the three hosts to allow: tcgcsv.com, downloads.s3.cardmarket.com, www.ecb.europa.eu. Print the price lines as `no data: no network in this sandbox`, give the hosts, and go on with `cardid.py` and `links.py`, which need no network. A cache folder that cannot be written is only a note: the prices are still shown.

Neither tcgcsv nor the Cardmarket files carry a written licence. Compute and show locally. Do not republish the raw files.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.

## Fine print

Unofficial fan-made tool, not affiliated with Bandai, Shueisha, Toei Animation, TCGplayer or Cardmarket. Not financial advice: this is software that reads public prices and does arithmetic. Cards and sealed product can fall below what you paid, and many do.
