---
name: bounty-check
description: "One Piece Card Game (OPTCG) fake and scam check before paying for cards, graded slabs or sealed boxes. Checks that a card code and version can exist, scores a listing 0-100 from weighted red flags (proxy, orica, replica, price far under market, stock photos, new seller, no returns, unprotected payment, resealed box, heavy packs, slab with no cert number), prepares the grader cert check and walks the in-hand checks. Gives a risk level, the signs found and questions for the seller. Never says a card is authentic. Use when the user says \"is this fake\", \"is this card real\", \"is this legit\", \"is this a scam\", \"resealed box\", \"fake slab\", \"check this listing\", \"verify this PSA cert\", or pastes a listing, a seller profile or photos of a card before buying."
license: MIT
compatibility: >-
  Python 3.8+, standard library only. No network, no cache, writes no file.
  Needs the bounty skill in the same skills folder: it holds the card list.
  Without it, exists stops and listing skips the code check; say so.
  BOUNTY_DATA_DIR can point to another folder that holds the card list.
---

# bounty-check

Part of The Bounty skill by Bountypedia. Unofficial, for the ONE PIECE CARD GAME.

It checks, before the user pays, whether a card code and version can exist, which risk signs a listing shows, and how to verify a graded slab and a card in hand.
It gives a risk level (low, medium, high), each sign with its weight, reason and source, and the questions to send to the seller.
It never says that an item is authentic. A low score reads "no risk signs found in what you gave me".

## The tool

`<skill>/scripts/fakecheck.py`: Python 3.8+, standard library only, no network, writes no file. Every command takes `--json`.

`<skill>` stands for the folder that holds this SKILL.md. Call the script by its full path, `<skill>/scripts/fakecheck.py`, with the real folder in place of `<skill>` and the whole path in quotes. Stay in the user's folder and do not change directory: the script finds its own data, and file arguments (`--input listing.json`) are read from the user's folder. Use python3; if that command does not exist (usual on Windows), use python or py -3.
Write each command on one line. Put a long listing, or one in Japanese, in a file and pass `--input FILE`. Never send it through a pipe.

The card index is read from `$BOUNTY_DATA_DIR/cards-index.json`, else the copy that ships with the bounty skill (`<skill>/../bounty/data/cards-index.json`), else `~/.cache/bounty-skill/cards-index.json`. Never open or search that file yourself (1.9 MB): the tool reads it. Without it, `exists` stops with "Card index not found" and `listing` skips the code check: say so. The index holds Japanese-version modern cards (2022-2026) and vintage cards (1999-2023). A card that is absent is unknown, not proof of a fake.

### 1. Can this card exist? (`fakecheck.py exists`)

```
python3 "<skill>/scripts/fakecheck.py" exists OP05-119 --rarity SEC --set OP09 --lang EN
```

Lists every version of the code with its rarity label, set and page, then checks the rarity and the set the listing claims. Real output, shortened:

```
Result: OP05-119 exists in the index (10 versions), but what you gave does not fit: rarity and set
together.
   1. Secret Rare                OP-05 Awakening of the New Era (2023-08)  [base]
   7. Special (Parallel 5)       OP-09 Emperors in the New World (2024-08)  [parallel]
  Rarity and set together 'SEC + OP09': MISMATCH. The rarity fits some versions and the set fits
  others, but no single version of OP05-119 in the index has both. Ask the seller which product the
  card came from.
```

`--rarity` takes C, UC, R, SR, SEC, L, SP, TR, P, and also parallel, manga, reprint. `--set` takes a set code (OP05), a set name or a vintage line. A number outside the range the index knows for a set (for example OP05-150) is reported as a risk sign, never as a verdict.

### 2. Score a listing (`fakecheck.py listing`)

```
python3 "<skill>/scripts/fakecheck.py" listing --title "OP05-119 Luffy Manga Rare PROXY custom card read description" --price 120 --currency USD --market-price 800 --seller-feedback 12 --seller-age-days 20 --photos stock --returns no --ships-from CN --payment friends-and-family
```

```
Risk score: 100 / 100  ->  HIGH
Strong risk signs in what you gave me. Do not pay unless the seller clears them with proof.
Stop sign: Payment without buyer protection (unprotected_payment). The bounty skill stops on this
sign whatever the band.

Risk signs found (each counts once):
  +45  Price far under the market price  (price_under_market)
       Found: Price is 15% of the market price you gave: 120.00 USD (asking price, user-supplied)
       against 800.00 USD (user-supplied market price, source not given, date not given)
  +40  Words that name a copy  (fake_words)
       Found: Text says "proxy"
  ...
  Sum of weights 221, capped at 100.
```

The same listing from a file: write a JSON object with the fields `title`, `description`, `price`, `currency`, `market_price`, `market_currency`, `market_source`, `market_date`, `seller_feedback`, `seller_age_days`, `seller_positive_pct`, `photos`, `returns`, `ships_from`, `payment`, `sealed`, `lang`, `cert` and `observed` to a file in the user's folder, then run:

```
python3 "<skill>/scripts/fakecheck.py" listing --input listing.json --brief
```

The file is read as UTF-8, so Japanese text stays intact. A flag given on the command line replaces the same field of the file (`--observed` adds to it).

A listing with no sign, real output (shortened):

```
Risk score: 0 / 100  ->  LOW
No risk signs found in what you gave me.

Checked, no sign: the words of the title and description, price against the market (93% of it),
seller feedback (900 ratings), seller account age (2000 days), high-value check against the seller's
history, photos (the seller's own), returns (accepted), payment (protected), ships from (JP), card
code OP05-119 against the index.
...
Next:
  - Pay through the platform's checkout or another method with buyer protection, and keep the
    conversation on the platform.
```

"Checked, no sign" lists the facts that were given, checked, and raised no sign. Relay it as "checked, no sign", never as proof. Facts that were not given are listed under "Not checked".

Options: `--description "..."` (paste it in full), `--market-source` and `--market-date` (what the market number is and its date), `--seller-positive-pct`, `--sealed`, `--lang JP|EN`, `--cert`, `--observed` (what you saw: cert-hidden, cert-no-record, cert-mismatch, label-off, photo-mismatch, box-flaps-off, box-contents-loose), `--input listing.json`, `--brief` (signs and weights only, no reasons or sources).

The score is the sum of the weights of the signs found, capped at 100. Bands: 0-19 low, 20-49 medium, 50+ high. Each sign counts once. A flag word right after "not", "no" or "never" is reported as a note and not scored. Word lists hold the main words in English, Japanese, French, Spanish, Italian and German. Missing inputs are listed as "not checked", never guessed. A raw card is never compared with a graded price: when the text says raw or ungraded and `--market-source` names a grade (or the other way round), the price check is listed as not checked. A listing that says raw and also names a grade ("raw NM, PSA 10 sells for...") is read as a raw card. A typed amount such as 1.250 or 230.000 is read as 1,250 and 230,000, and the output says so. The table of signs is in `<skill>/references/red-flags.json`; `python3 "<skill>/scripts/fakecheck.py" flags` prints it.

A payment without buyer protection (friends and family, bank transfer, wire, crypto, gift card) is a stop sign. The output prints "Stop sign: Payment without buyer protection (unprotected_payment). The bounty skill stops on this sign whatever the band." Repeat it whatever the score.

### 3. Verify a slab (`fakecheck.py slab`)

```
python3 "<skill>/scripts/fakecheck.py" slab --grader psa --cert 12345678 --code OP05-119 --grade 10
```

Prints the address to open in the user's own browser (`https://www.psacard.com/cert/12345678`) and what must match: cert number, card and version, grade, label style, the grader's scans, and the population count if the page shows it. For Beckett, CGC, SGC, TAG and ACE it prints the lookup page and the number to type. The tool does not open grader pages.

### 4. Check the card in hand (`fakecheck.py card-checks`)

```
python3 "<skill>/scripts/fakecheck.py" card-checks --code OP05-119
python3 "<skill>/scripts/fakecheck.py" card-checks --slab
python3 "<skill>/scripts/fakecheck.py" card-checks --sealed
```

Prints the checklist from `<skill>/references/checks.md`: print quality, rosette pattern under magnification, font and spacing of the code and the copyright line, the small stamp, card stock and thickness, back colour, light test, size and cut, comparison with a known genuine common from the same set, then foil pattern and texture for parallels. With `--code` it adds the notes that have a source, written as "reported by", for example the CGC alert of 2024-08-08 on copies of the OP05-119 alternate art.

### Exit codes

- 0: the command ran, whatever the risk level.
- 2: bad input or missing data, in one line that starts with `fakecheck:` (for example `fakecheck: Cannot read the listing file listing.json: ...`). Fix the input or ask the user, then run again.
- 1: an unexpected failure, in one line, with no traceback. Nothing was scored: say so.

## Method

1. Ask for what is missing, in one message: the listing text in full (title and description), the price and currency, the seller's rating count and account age, the payment method, where it ships from, and the photos. For a slab: the grader and the cert number. Do not open the listing page yourself on eBay or any site that forbids automated access: the user pastes or screenshots it.
2. Identify the version first. A bare code is never enough. Run `exists` with the code, and with the rarity and set the listing claims. Show the versions and ask which one is for sale, or say which one you assumed. Use bounty if there is no code.
3. Get the market price of that exact version, language and condition from bounty. Pass it with `--market-source` and `--market-date`. Never pass an asking price as if it were a sold price. If there is no market price, run without it: the tool lists the price check as not checked.
4. Look at the photos yourself before you set `--photos` and `--observed`. Stock or borrowed photos: `--photos stock`. Photos that show another version than the title: `--observed photo-mismatch`. Cert number hidden: `--observed cert-hidden`.
5. Run `listing`. Write a long or Japanese listing to a file in the user's folder and pass `--input`. Read every sign, every note, the "Checked, no sign" line and the "Not checked" list.
6. For a graded card, run `slab`, give the address to the user and ask what the record shows. Compare it together: number, card and version, grade, label, scans. Then run `listing` again with `--cert` and, if needed, `--observed cert-no-record` or `--observed cert-mismatch`.
7. If the user holds the card or has close photos, run `card-checks` and walk the checks one by one from the photos. Ask for a photo of a common from the same set next to the card. Say what you see and what you cannot see. Two or more clear differences from a genuine card is a high risk level.
8. Answer in this order:
   - the version it is, or the versions it could be;
   - the numbers, each with what it is, its source and its date (asking price, user-supplied market price);
   - the risk level and the score, then each sign with its weight and reason;
   - what was not checked;
   - the questions for the seller, ready to copy;
   - what to do next.
9. Always give the payment sentence the tool prints: "Pay through the platform's checkout or another method with buyer protection, and keep the conversation on the platform." Examples of buyer protection: the platform's checkout, a card, PayPal Goods and Services. The user decides and pays. The skill buys nothing.

How to word the result:

- Low: "No risk signs found in what you gave me." When a sign of low weight was found, the tool says "Few risk signs found in what you gave me." Add what was not checked, and that the card still has to be checked in hand inside the return window.
- Medium: "Risk signs found in what you gave me. Get answers from the seller before you pay."
- High: "Strong risk signs in what you gave me. Do not pay unless the seller clears them with proof."
- Say "risk signs", "estimate", "reported by". A high score is a reason to walk away. A low score is not a guarantee.

## Never

- Never say a card, slab or box is authentic, genuine, real or safe. Only the grading company or the publisher can say that.
- Never read a missing index entry as proof of a fake. The index holds Japanese-version modern cards and vintage cards.
- Never help make, print, word or sell proxies, custom cards, replicas or fake slabs, and never help a listing hide that an item is a copy. If asked, decline and point to Bandai's intellectual property rules of 2026-07-10.
- Never price or judge a bare code. Name the version first.
- Never call an asking price a sale, and never pass one as the market price.
- Never open, drive or scrape eBay pages, grader pages or any page behind a bot check. The user opens them in their own browser.
- Never act without the user's yes. Nothing is bought, bid on, listed or sold by this skill.
- Never advise opening a sealed box or packs to check them, and never present loose or "heavy" packs as a way to pull a card.
- Never advise tearing, cutting, bending or wetting a card to test it.
- Never state a weight or a report as a certainty. Weights are judgment and the sources are named.

## Hand-over

Each skill named here sits next to this one, in the same skills folder. Its tools are at `<skill>/../<skill name>/scripts/`. If that folder is missing, say that the skill is not installed.

- bounty: the exact version when the code is missing or the versions are many, then the market price of that version, per market, with source and date, for `--market-price`. It also calls this skill for the risk part of a deal check.
- bounty-net: duty, tax, shipping and return postage when the item ships from another country.
- bounty-grade: whether grading a raw copy pays, once the checks are done. The value of a slab comes from bounty (sold-listing links, then the sold-price calculator).
- bounty-japan: buying from Japan through a proxy service.
- If the user turns out to hold a copy that fails these checks, it must not be sold as genuine.

## Files

- `<skill>/scripts/fakecheck.py`: the tool.
- `<skill>/references/red-flags.json`: weights, word lists, card notes, documented cases and sources, checked 2026-12-21.
- `<skill>/references/graders.json`: grader verification pages and what must match, checked 2026-12-21.
- `<skill>/references/checks.md`: the in-hand checklist with who reported each point.

Scoring design (additive weights, bands, negation handling) adapted from card-skill by Jakeschincariol, MIT licence. Weights are judgment: nobody has tested them against a set of known fakes.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.

Fake checks are estimates. A clean check is not proof that a card is real. Buy where there is buyer protection. This project is unofficial and is not affiliated with Bandai, Shueisha, Toei Animation, PSA, CGC, Beckett or any marketplace named here.
