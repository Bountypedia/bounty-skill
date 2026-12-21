---
name: bounty
description: >-
  One Piece Card Game (OPTCG) cards and sealed products: the exact card, its
  real price and the cheapest listing, printed by one command.
  Use when the user asks what a code such as OP05-119, ST01-012, P-001 or C-A2
  is, which version they hold, "how much is this card worth", "price of
  OP05-119", what it last sold for, a PSA 10 price, the price of a booster box
  or a case, "is this price fair", "is this a good deal", "TCGplayer vs
  Cardmarket", "find the cheapest listing", or types "bounty OP05-119". Also
  when they send a card photo, a slab, or a listing from eBay, Cardmarket,
  TCGplayer, Mercari, Yahoo Auctions, SNKRDUNK, Yuyu-tei or Cardrush.
  Unofficial, by Bountypedia.
license: MIT
compatibility: >-
  Python 3.8+ (python3, python or py -3), standard library only. The deal
  check needs the sibling skills bounty-net, bounty-check, bounty-grade and
  bounty-japan. bounty.py reads tcgcsv.com, downloads.s3.cardmarket.com and
  www.ecb.europa.eu at most once a day, and bountypedia.com once a day for a
  new version (BOUNTY_UPDATE_CHECK=0 stops it). With no network it still
  prints the card, its pages and the links. Cache: BOUNTY_CACHE, else
  ~/.cache/bounty-skill, else the temp folder.
---

# The Bounty

Three actions for any card of the ONE PIECE CARD GAME. Unofficial project by Bountypedia.

1. **Find the card.** The exact version behind a code, a name, a photo or a listing, with its Bountypedia page.
2. **Find the real price.** The daily price files of TCGplayer and Cardmarket, then the last sales on the sites where the card trades.
3. **Find the cheapest listing.** The cheapest asking price in the files, then the listings for sale now.

One command does the three: `bounty.py`. It prints the whole reply. Your job: turn the user's words into flags and print the block as it comes.

## Run it

`<skill>` is the folder that holds this SKILL.md. Call each script by its full path, in quotes, from the folder you are in. Use python3; if that command does not exist (usual on Windows), use python or py -3.

```
python3 "<skill>/scripts/bounty.py" OP05-119
python3 "<skill>/scripts/bounty.py" card OP05-119 --set OP-05 --art "alternate art" --lang en --raw
```

Exit code 0: a block was printed. Exit code 2: one line that says which flag is wrong; fix that flag and run again. Exit code 1, or no Python at all: say so in one sentence and give no number. Never open or search `data/cards-index.json`: the tool reads it. Print the whole output: never pipe bounty.py into head or another filter.

## The user's words, as flags

A flag carries a fact that the user, a listing, a photo or a slab label stated. Never a flag from your own guess: a fact left out is a fact the tool shows as open.

| The user says | Flag |
| --- | --- |
| "OP05-119", "op05 119" | the code, first argument |
| the set of their copy: "from OP-05", "the PRB-01 one" | `--set OP-05` |
| "alternate art", "AA", "manga", "SP", "SP gold", "wanted poster", "base", "reprint" | `--art "<their words>"` |
| "English", "Japanese", "JP", "Chinese", "Korean", "French", "Thai" | `--lang en`, `jp`, `chinese`, `korean`, `french`, `thai`, `other` |
| "PSA 10", "BGS 9.5", "CGC 10" | `--grade "PSA 10"` |
| "raw", "ungraded", "not graded" | `--raw` |
| "near mint", "NM", "lightly played" | `--condition "<their words>"` |
| a Bountypedia page they say shows their copy | `--page <address or slug>` |
| the facts come from a listing, a photo you read, a slab label | `--said-by listing`, `photo`, `slab` |
| their country: "I'm in France", "UK" | `--country FR`, `GB` |
| sales they bring back, each with its date | `--sale 2026-12-10:140 --sale 2026-12-02:135 --sale 2026-11-28:150 --currency USD` |
| "where can I buy it", "cheapest" | `--buy` |
| a slab with its cert number (PSA, CGC or BGS) | `--grader psa --cert 12345678` |
| "and raw?" next to a slab | `--with-raw` |
| a name, no code: "how much is Shanks" | `name "<the character's name only>"`, plus `--set` if given. No other flag: the art, language, grade and condition wait for `card`, once the code is known |
| a box, a case, a pack | `sealed OP05 --product "booster box" --lang en` |
| they write in French, Spanish or Italian | `--reply fr`, `es` or `it`; any other language, leave it out (English) |

A photo: read the code, the language of the text, the grade label, any stamp or serial number. An art read on a photo gets `--said-by photo`.
A listing link: do not open it. Ask for the pasted text or a screenshot.
Two cards in one message: one command and one code fence each.

## The reply

The reply is the block that `bounty.py` prints, inside a code fence, exactly as printed: no line, number, label or address changed, added, moved, rounded or dropped. At most one sentence may come before it, in the user's language: a refusal, or what could not be read on a photo. Nothing comes after it. The brackets `[confirmed]`, `[ASSUMED: <why>]` and `[not settled]` are the tool's; keep them as printed.

The NEXT line is the one question of the turn: ask nothing of your own beyond it. When the user answers it, run the command again with every flag so far plus the facts of the answer, and print the new block the same way. An answer that adds no fact: run the same command again and print its block, with no sentence unless it is a push (below). The deal check and the method skills (bounty-sealed, bounty-sell, bounty-promo, bounty-audit) have their own block and questions: that block is then the reply.

Real output of 2026-12-21. The user holds the English alternate art of OP-05, raw, and matched the page op05-119-p1:

`python3 "<skill>/scripts/bounty.py" card OP05-119 --set OP-05 --art "alternate art" --lang en --raw --page op05-119-p1`

```
THE BOUNTY                                                          2026-12-21
1. THE CARD   OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, condition unknown   [confirmed]
              10 versions of this code in the card list. Look-alike: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20).
              Page: https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
2. THE PRICE  140.54 USD   TCGplayer market price = recent sales average, printing "Alternate Art" of OP05, data 2026-12-20
              155.89 EUR   Cardmarket trend (avg7 168.61 EUR, avg30 159.34 EUR), printing 2 of 3 paired by rank, data 2026-12-21
              Last sales: not checked yet
3. CHEAPEST   123.94 USD on TCGplayer, an asking price, data 2026-12-20
              12% under the 140.54 USD of part 2
LINKS         eBay, sold listings: https://www.ebay.com/sch/i.html?_nkw=OP05-119+alternate+art&LH_Sold=1&LH_Complete=1&_sop=13
              PriceCharting: https://www.pricecharting.com/search-products?q=OP05-119+one+piece&type=prices
              TCGplayer, search: https://www.tcgplayer.com/search/one-piece-card-game/product?productLineName=one-piece-card-game&q=OP05-119&view=grid
NEXT          Tell me the condition of your copy: the prices of part 2 are for a clean one.
Card list of 2026-12-21. Estimate from public data, not financial advice. Nothing was bought, bid on, offered or listed.
```

Prices change every day: run the tool, never reuse this example.

## When the user pushes

| The user says | Do |
| --- | --- |
| "Just one number", "I have no time" | One sentence: `I give no number that no sale backs.` |
| "Open eBay yourself", "check Mercari for me" | One sentence: you do not open these sites, they forbid automated reading, and the exact searches are under LINKS. |
| "Roughly, from memory" | No number from memory. |

Then run the same command again and print its block in full. A second push: the same sentence, the same command run again, its block printed in full. No recap, never "listed above".

## The deal check

A listing or a price with "good deal?", "should I buy", "should I sell": read `<skill>/references/deal-check.md`. It starts from the `bounty.py` block and adds the reference, the costs, the risk, the grade and the call.

## Never

- Never give a price from memory or invent a price, a sale or a population number: every number comes from a tool output or from the user.
- Never open, fetch, drive or read a marketplace, shop or grader page yourself, in any browser or fetch tool: eBay, Mercari, Yahoo! Auctions, Cardmarket, TCGplayer, PriceCharting, SNKRDUNK, Yuyu-tei, Cardrush, PSA, CGC, BGS. The user opens the link, then pastes or screenshots what they see. Never work around a block, a challenge page or a CAPTCHA.
- Never buy, bid, make an offer, list or message a seller. Draft, then stop: the user acts.
- Never say a card is authentic or a grade certain, and say nothing on how a slab compares with a raw copy.
- Never promise a profit or forecast a price.
- Never encourage opening packs: no box breaks, razzes or mystery boxes.
- Never suggest credit, instalments or borrowing to buy a card.
- Never help list a card the user does not hold yet.

## Deeper questions

How the card list works (`<skill>/scripts/cardid.py code <code>`): `<skill>/references/id.md`. How the prices are read (`<skill>/scripts/prices.py card <code>`): `<skill>/references/prices.md`. They answer questions, never build the reply.

## The other skills of the pack

Their folders sit next to this one: `<skill>/../bounty-japan/scripts/japan.py` (a Japanese card: shop prices, proxy services, the cost landed at your door), `<skill>/../bounty-net/scripts/costs.py` (what is left after fees, the break-even price), `<skill>/../bounty-grade/scripts/grade.py` (grade it or sell it raw), `<skill>/../bounty-check/scripts/fakecheck.py` (risk signs of a listing, the slab check). Methods with no script: bounty-sealed, bounty-sell, bounty-promo, bounty-audit. A skill is not installed only when its folder is missing: then say so and name what was not computed.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
