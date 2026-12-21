# prices.py: the price ladder

Reference notes of the bounty skill, for deeper questions about prices: how the ladder of a card number is read, how two markets are compared, what each number means. The reply to the user is still the block of `bounty.py` (`SKILL.md`); this note is never a second way to build it.

`prices.py` shows the price of a ONE PIECE CARD GAME card, printing by printing, on TCGplayer (US, USD) and Cardmarket (Europe, EUR). One card number can cover ten printings: on 2026-12-20 the TCGplayer prices of OP05-119 went from 19.66 USD to 13,000.00 USD. The tool lists them all so the right one gets picked. Every number comes with its market, its kind, its currency and the date of its data. `bounty.py` uses it for part 2 and part 3 of the block.

Part of the Bounty skill by Bountypedia. Unofficial, fan-made.

## The tool

`<skill>/scripts/prices.py`, Python 3.8+, standard library only, nothing to install. `<skill>` is the folder that holds `SKILL.md`. Call the tool by its full path, in quotes, from the folder you are in. Use python3; if that command does not exist (usual on Windows), use python or py -3.

```
python3 "<skill>/scripts/prices.py" card OP05-119
python3 "<skill>/scripts/prices.py" card OP05-119 --currency EUR
python3 "<skill>/scripts/prices.py" card OP09-004 --price 150 --currency EUR
python3 "<skill>/scripts/prices.py" spread OP09-004
python3 "<skill>/scripts/prices.py" sealed OP05
python3 "<skill>/scripts/prices.py" sources
python3 "<skill>/scripts/prices.py" expansions --check
```

Flags on every command: `--json` (machine output, money as decimal strings), `--offline` (disk cache only), `--fx 1.07` (your own USD per EUR rate, shown as user-supplied).

Exit codes: 0 done; 2 a refused input or a source that served no usable data, in one line that starts with `STOP:`; 3 the site itself refused (HTTP 401, 403 or 429, a challenge page); 4 `--offline` and the file is not in the cache; 5 the network or the sandbox blocks a host.

### card: the ladder

`card <code>` lists the versions of the card list, then every printing of one card number on both markets, cheapest first.

Real output of 2026-12-21, cut (data of 2026-12-20 and 2026-12-21):

```
OP05-119  Monkey.D.Luffy
One card number, 31 printing rows found (10 on TCGplayer, 21 on Cardmarket). A price belongs to one printing, never to the bare number.

TCGPLAYER  US market, English cards, USD
  TCGplayer prices via tcgcsv.com, file dated 2026-12-20 20:01 UTC
  market = recent sales average. low = lowest asking price, not a sale.
  #   variant                                     group       market USD    low USD  TCGplayer product name
  1   Reprint                                     PRB01            19.66      18.49  Monkey.D.Luffy (OP05-119) (Reprint)
  2   base                                        OP05             21.09      17.99  Monkey.D.Luffy (119)
  4   Alternate Art                               OP05            140.54     123.94  Monkey.D.Luffy (119) (Alternate Art)
  5   Alternate Art                               PRB01           198.01     165.00  Monkey.D.Luffy (OP05-119) (Alternate Art)
  8   SP Gold                                     OP11         13,000.00  49,999.95  Monkey.D.Luffy (119) (SP) (Gold)
  10  Manga                                       OP05   no recent sales   8,500.00  Monkey.D.Luffy (119) (Alternate Art) (Manga)
  ! #8 SP Gold: lowest ask is 285% above market: few copies listed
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
      printing  trend EUR  avg7 EUR  avg30 EUR  note
      1 of 3         4.02      3.75       3.78
      2 of 3        87.41     88.83     132.08
      3 of 3     3,672.86  3,672.79   2,640.04  lowest ask 5,900.00 EUR is above trend: few copies listed

THE LADDER  cheapest to dearest printing, per market
  TCGplayer: 19.66 USD (Reprint, PRB01) to 13,000.00 USD (SP Gold, OP11) = x661; 10 printings, 8 priced
  Cardmarket EN: 13.25 EUR (expansion 5426 printing 1 of 3) to 12,008.32 EUR (expansion 5426 printing 3 of 3) = x906; 9 printings, 9 priced
  Cardmarket JP: 2.31 EUR (expansion 5804 printing 2 of 3) to 4,624.61 EUR (expansion 6034 printing 2 of 2) = x2,002; 10 printings, 9 priced
  Cardmarket language unknown: 62.66 EUR (expansion 5303 printing 1 of 1) to 111.14 EUR (expansion 5510 printing 1 of 1); 2 printings, 2 priced
```

- `--currency USD|EUR` adds a converted column with the ECB rate and its date.
- `--price 150 --currency EUR` takes a price the user was quoted (shown as user-supplied) and lists the six printings whose price is nearest, cheaper and dearer alike (nearest = smallest multiple between the two prices). It only helps to find which printing a price fits. Without `--currency` the price is read as USD and the output says so. `1,250.50` is read as 1250.50; `nan`, zero, a negative number or a decimal comma stop the tool.
- `--groups OP13,PRB02` reads extra TCGplayer groups (abbreviation without spaces, or group id). The tool reads only the home set of the number plus the sets named by the Cardmarket catalogue and the Bountypedia card list, never all 92 groups. It says which groups it read.

### spread: TCGplayer vs Cardmarket, English printings only

`spread <code>` pairs the printings of one set on both markets and shows the gap after FX. It pairs only when all of this holds:

1. the same number of printings on both sides;
2. the TCGplayer price order matches the usual variant order (base, then Alternate Art or Parallel, then SP, Wanted Poster or Treasure Rare, then Manga);
3. the Cardmarket price order matches its creation order (first created is the cheapest);
4. every ratio (Cardmarket in USD divided by TCGplayer) sits between 0.4 and 2.5 (not tested when both prices are under 1.00 USD; the tool then writes `ratio not tested`);
5. the language of the Cardmarket expansion is established with high or medium confidence in `<skill>/references/expansions.json`.

Otherwise it prints `pairing uncertain, compare by hand` with both lists and the reason. Japanese Cardmarket rows are never compared with TCGplayer. Promo and event printings are listed and not paired. The Cardmarket number of `spread` is the trend price.

```
OP09 booster  TCGplayer group OP09  <->  Cardmarket expansion 5755 (EN, high confidence)
  variant        TCGplayer USD  Cardmarket EUR  Cardmarket in USD  gap USD   gap %  ratio  note
  base                    1.89            0.87               0.93    -0.96  -50.7%   0.49
  Alternate Art          25.15           17.64              18.88    -6.27  -24.9%   0.75
  Wanted Poster         192.66          174.65             186.95    -5.71   -3.0%   0.97
  Manga               1,746.66        1,963.22           2,101.43  +354.77  +20.3%   1.20
```

The gap is a difference between two price levels. It is not a profit: fees, shipping, customs, tax and FX cost are missing.

### sealed

`sealed <set code>` lists booster packs, boxes, cases, double packs and decks of a set on both markets, with English and Japanese product shown apart on Cardmarket.

### sources and expansions

`sources` prints the three sources, the date of each dataset, the state of the cache and the etiquette. `expansions` prints the map that gives each Cardmarket expansion its language; `expansions --check` compares the map with today's files and names any new expansion. How the map was built: `<skill>/references/expansions-notes.md`.

## How the block reads the ladder

`bounty.py` applies these rules; they are written here so that a question about a line of the block has an answer.

- **A card that is not settled** gets the printings, never one price. Two or three candidates: one line per candidate and per market, named as the tool names them (variant and group). More: every line of THE LADDER, in its order, the `Cardmarket language unknown` line included.
- **A raw English card**: the TCGplayer market price (recent sales average, USD) and the Cardmarket trend with avg7 and avg30 beside it (EUR). When the user gave a country, their region comes first and the other one ends with `for reference`. The Cardmarket row is tied to a TCGplayer name by rank: the line says `paired by rank`.
- **One number for Europe.** The reference of a buyer in Europe is the Cardmarket trend of the printing, else its avg30. The avg7 is shown beside it, never used in its place. `--price` and `spread` measure against the same trend.
- **A Japanese card**: the Cardmarket rows of the Japanese expansion of the card's set, every row in the tool's order, each with `not matched to an art by the tool`. Japanese shop prices are asking prices, read by bounty-japan.
- **A graded card**: `no data: the price files hold raw cards only`. A raw price stands next to a slab only when the user asks, on a line that opens with `Raw copy, not the price of the slab:`.
- **Thin markets.** The tool flags them itself: an empty market price (`no recent sales`: only asking prices exist), a lowest ask far above the market price (`few copies listed`), avg7 and avg30 more than 40% apart (`moving or thin market`), no avg7 (no sale this week). A flagged row gets no percent in part 3, and its price is checked by the last sales. A four-figure price gets no range of anyone's own: the tool's flag when there is one, and the last sales.
- **Old data.** A number keeps the date of its data. Past 7 days the block adds `old data`.
- **A quoted price** ("is this price fair", "good deal?") is a deal check: `<skill>/references/deal-check.md`.

## The last sales and the exact pages

The price files hold no graded price and nothing for a card from before 2022 or for a language other than English and Japanese. The last sales are required for a graded card, a Japanese card, a promo, a card from before 2022 and a card in another language, and whenever the price output has no row for the printing, prints `no recent sales` on it or flags it. `bounty.py` prints their searches under LINKS; `links.py` builds them:

```
python3 "<skill>/scripts/links.py" card OP05-119 --version manga --grade "PSA 10" --lang jp
python3 "<skill>/scripts/links.py" comps --currency JPY --sale 2026-12-10:16200 --sale 2026-11-28:15800 --sale 2026-11-02:17000
```

- `links.py card` prints the search on each site where a card of that language and that era trades. For `links.py`, `--lang` is the language of the card: `jp` or `en`, or `chinese`, `korean`, `french`, `thai`, `other`. `--tcgplayer-url` (the `url` of the matching row in `prices.py card --json`) puts the product page in place of the TCGplayer search; `--cardmarket-id` (its `id_product`) adds the Cardmarket product page above the search. `--grader psa|cgc|bgs --cert <number>` adds the grader's own lookup page; for another grader, `<skill>/../bounty-check/scripts/fakecheck.py slab`.
- `links.py comps` takes the sales of one currency, named by `--currency`. It keeps the dated sales of the last 90 days, counts a repeated sale (same date, same price) once, and ends on one of four calls: `usable` (a median and a range), `thin market, no price` (fewer than 3 recent sales), `check first` (lowest and highest more than 60% of the median apart: probably not the same card), `dates missing, no price yet`. Only `usable` gives a number. `bounty.py --sale ... --currency ...` runs the same count.

## What each number is

| Number | Market | What it is | Currency |
|---|---|---|---|
| market | TCGplayer | TCGplayer market price = recent sales average. Empty when there are no recent sales | USD |
| low | TCGplayer | lowest asking price. Not a sale | USD |
| trend | Cardmarket | Cardmarket trend price, built from recent sales | EUR |
| avg7, avg30 | Cardmarket | average sale price over 7 and 30 days (singles only) | EUR |
| avg | Cardmarket | average sale price, period not stated in the file (the only average for sealed) | EUR |
| low | Cardmarket | lowest asking price. Often one odd listing: printed only inside a flag, never as the cheapest of part 3 | EUR |
| price given with `--price` | none | user-supplied | as given |

Prices are for raw cards. The files carry no condition, no graded price and no sales count: read them as prices of a clean copy, with no discount of your own for a played one. TCGplayer data covers English cards only. Cardmarket files hold English and Japanese printings in separate expansions with no label: `<skill>/references/expansions.json` maps each expansion to a language with its evidence. An expansion marked `unknown` is shown apart and never compared.

## Never

- Never price a bare card number. A card that is not settled gets the printings and the question, never one price.
- Never call an asking price a sale. "low" is an ask. An empty market price means no recent sale.
- Never compare a Japanese Cardmarket row with a TCGplayer price.
- Never present a gap between two markets as profit or as arbitrage that can be executed.
- Never pair printings by eye when `spread` says "pairing uncertain".
- Never buy, bid, make an offer, list or message a seller. Draft, then stop: the user acts.
- Never open, fetch, drive or read a marketplace, shop or grader page yourself (the list is in `SKILL.md`, Never). The user opens the link, then pastes or screenshots what they see.
- Never work around HTTP 403, HTTP 429 or a challenge page. The tool stops; tell the user and use `--offline` if a cached copy exists.
- Never encourage opening packs or boxes. Sealed prices are prices of sealed product, nothing more.
- Never promise a price will hold or rise.

## Sources and etiquette

| Source | What | Updated |
|---|---|---|
| tcgcsv.com/tcgplayer/68/... | public daily relay of TCGplayer data, One Piece = category 68 | once a day, about 20:00 UTC |
| downloads.s3.cardmarket.com/productCatalog/... | Cardmarket public price guide and product catalogue, game 18 | once a day |
| www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml | ECB euro reference rates | working days |

The tool sends one honest User-Agent, waits at least 1 second between requests to a host, retries once at most, and stops on a block. It caches the daily files for 20 hours in `~/.cache/bounty-skill/price/` (`BOUNTY_CACHE` replaces `~/.cache/bounty-skill`; with no home folder, the temp folder). The small `last-updated.txt` of tcgcsv is kept 1 hour only, so `sources --offline` can call it stale while the price files are still fresh. With `--offline` it reads whatever copy is on disk: when that copy is older than 20 hours it prints a note, and the date next to each market stays the date of the data. A cache folder that cannot be written is only a note: the prices are still shown. Run `card` for the cards asked about, not for a whole set in a loop. The card list is found through `BOUNTY_DATA_DIR`, then the `data/` folder of this skill, then `~/.cache/bounty-skill/cards-index.json`; the tool works without it and says so in one line.

In a sandbox with no network (the default of several coding agents) the tool stops with exit code 5 and names the three hosts to allow: tcgcsv.com, downloads.s3.cardmarket.com, www.ecb.europa.eu. `bounty.py` then prints `no data: no network in this sandbox` with the hosts, and still prints the card, its pages and the links.

Neither tcgcsv nor the Cardmarket files carry a written licence. Compute and show locally. Do not republish the raw files.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.

## Fine print

Unofficial fan-made tool, not affiliated with Bandai, Shueisha, Toei Animation, TCGplayer or Cardmarket. Not financial advice: this is software that reads public prices and does arithmetic. Cards and sealed product can fall below what you paid, and many do.
