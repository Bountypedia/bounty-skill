---
name: bounty-sell
description: >-
  Where, when and how to sell a One Piece Card Game (OPTCG) card you hold.
  Compares venues net of fees for your country (TCGplayer, eBay, Cardmarket,
  Whatnot, Mercari, SNKRDUNK, shop buy-list, local sale), adds liquidity notes
  per venue and timing facts with dates (release cycle, rotation, reprint
  announcements), then drafts the listing: a title formula and a description in
  English, French, Spanish, Italian or Japanese that states code, name, version,
  language, condition and defects first, plus a shipping checklist by value.
  Use when the user says "where should I sell this", "where to sell One Piece
  cards", "what will I net", "eBay or TCGplayer", "Cardmarket or eBay", "write
  my listing", "listing title", "is it time to sell", "how do I ship this card".
  Unofficial. It drafts and computes; nothing is posted without your yes, and
  only cards you hold are listed.
license: MIT
compatibility: >-
  Works as a method with no tools. The specialist tools it calls need Python 3.8+
  (standard library only) and network access to tcgcsv.com,
  downloads.s3.cardmarket.com, yuyu-tei.jp and www.ecb.europa.eu.
---

# bounty-sell

Where, when and how to sell a ONE PIECE CARD GAME card (unofficial project).
It compares the venues open to the seller's country net of every fee, states what is known about liquidity and timing as dated facts, and drafts the listing.
It never posts. The seller reads the draft, says yes, and posts it themselves. Sell only what you hold.

## Commands

No script of its own. It runs the specialists' tools from the pack root. Every tool takes `--json`. `prices.py` and `japan.py` read the network politely (daily cache, a pause between requests, stop on a block) and take `--offline` to read the cache only; `costs.py` does the same for exchange rates. `cardid.py`, `fakecheck.py` and `grade.py` never open a connection. Where the interpreter is named `python3`, use that name. Installed side by side in a skills folder, the same scripts sit at `../bounty/scripts/cardid.py` and so on, relative to this skill's folder. If a specialist is not installed, say so and do its part of the method by hand.

```bash
# the card and its versions
python skills/bounty/scripts/cardid.py code OP05-119

# reference price of the exact version: English card, then Japanese card (shop asking price and buy-list price)
python skills/bounty/scripts/prices.py card OP05-119
python skills/bounty-japan/scripts/japan.py card OP01-120

# venues net of fees: the same price everywhere, then each venue at its own price
python skills/bounty-net/scripts/costs.py compare --price 140.54 --currency USD --venues ebay-us,tcgplayer,whatnot,local --shipping-charged 5 --shipping-cost 5
python skills/bounty-net/scripts/costs.py compare --price 140.54 --currency USD --venues tcgplayer,cardmarket --price-at cardmarket=155.89

# one venue line by line, and the price needed to recover a cost or reach a target
python skills/bounty-net/scripts/costs.py net --venue ebay-us --price 140.54 --shipping-charged 5 --shipping-cost 5
python skills/bounty-net/scripts/costs.py breakeven --venue tcgplayer --buy-price 140 --target-margin 0.15

# every fee table with its source, its date and its status
python skills/bounty-net/scripts/costs.py tables
```

Real output of the second `compare` line on 2026-12-21: Cardmarket, sale EUR 155.89, fees EUR 7.79, keep EUR 148.10 (US$ 158.53 at the ECB rate of 2026-12-18); TCGplayer, sale US$ 140.54, fees US$ 18.92, keep US$ 121.62. Both fee lines are marked "third-party, verify" by the tool.

With no Python, use the fee snapshot below and the same arithmetic by hand.

## The steps

1. **Hold check.** Ask: "Is the card in your hands now?" If it is at the grader, in the post, pre-ordered or not yet won, the skill may prepare a draft but says in the first line that it must not be posted yet. No pre-sale listings.
2. **Card, version, condition** (bounty). Code, name, version, language, raw or graded. Then the defects, one by one, with their place: "whitening, back, top right corner", "print line across the art", "light surface scratch on the foil". Ask for photos of the front and the back under direct light. When the seller hesitates between two condition grades, use the lower one.
3. **Reference price per market** (bounty, bounty-japan, or sold prices the seller pastes). Exact version, kind of number, date. An ask is not a sale.
4. **Venues net of fees** (bounty-net `compare`). Ask the seller's country and where the buyers are. Compare at the same sale price, then at each venue's own reference price.
5. **Liquidity and timing facts** from the notes below, with their dates. No forecast.
6. **List price.** The reference on the chosen venue, and a floor: the lowest price at which the net still meets the seller's own rule (cost to recover, or a minimum net). Print both.
7. **Draft the listing** in the language of the venue: title, description, photo list.
8. **Shipping plan** by value band.
9. **The yes.** Show the full draft with venue, price, shipping, fees and net. Ask: "Post this listing as written? yes or no." The skill does not fill marketplace forms. The seller pastes the text and presses the button.

## Venues by country

| Seller is in | Compare | Notes |
| --- | --- | --- |
| United States | TCGplayer, eBay, Whatnot, local sale | TCGplayer is a US marketplace with an English catalogue only: no Japanese One Piece group among its 92 on 2026-12-21. |
| European Union | Cardmarket, eBay, local sale | Cardmarket lists Japanese cards under separate Japanese expansions since 2023-09-18. |
| United Kingdom | eBay UK, Cardmarket, local sale | Check that Cardmarket accepts sellers from your country before counting on it: not verified here. |
| Japan | Mercari, Yahoo Auctions, SNKRDUNK, shop buy-list | A shop buy-list price is an instant sale. bounty-japan reads the Yuyu-tei buy-list page of a set. |
| Singapore, Malaysia, Philippines, Australia, elsewhere | eBay, local shops and groups | TCGplayer and Cardmarket do not serve these as home markets. No verified fee table for regional platforms in this pack: enter the fee yourself in bounty-net as `user-supplied`. |
| Any country, trophy or serial-numbered card at the top end | Auction-house consignment | The public records were set there: US$ 713,700 at Goldin (closed 2026-08-10), US$ 440,420 at Goldin (2026-05-17), US$ 315,600 on Alt (December 2025). Ask the house for its seller commission in writing. |

## Fee snapshot (checked 2026-12-21)

bounty-net holds the full dated table with a source link on each row. This copy is for working by hand. Rows marked `unverified` come from third-party pages or search digests: read the official fee page before relying on them.

| Venue | Seller fee | Status |
| --- | --- | --- |
| eBay US, trading card singles | 13.25% of the total up to US$ 7,500 per item, 2.35% above, on the total including shipping and tax; per-order fee US$ 0.30 or 0.40 | Rate from eBay's seller update of January 2025. Per-order fee unverified for the US. |
| eBay UK | Per-order fee GBP 0.40 above GBP 10 from 2026-02-12 | eBay UK seller centre. Rate by category: read the page. |
| TCGplayer Marketplace | 10.75% commission, capped at US$ 75 per item, plus 2.5% + US$ 0.30 per order | Unverified: search digest of the TCGplayer fees page. |
| Cardmarket | About 5% commission; payout and payment fees on top | Unverified this session. |
| Whatnot | Commission from 8% down to 3% by sales tier and category since 2026-09-21, plus 2.9% + US$ 0.30 processing on the order total | whatnot.com/seller/fees. |
| Mercari (Japan) | 10% selling fee, 200 yen withdrawal fee | Unverified: third-party page. |
| SNKRDUNK | Buyer fee 3.5%; seller fee for cards not confirmed; the international site cannot list cards | Unverified. |
| Shop buy-list, local sale | No venue fee. The buy-list price already includes the shop's margin. | Compare the buy-list price with the net of the other venues. |

Net = sale price + shipping charged to the buyer, minus venue fee, payment fee, real postage, packing, and currency conversion when the payout is in another currency. For a sale abroad add the buyer's import tax to the picture: it is the buyer who pays it, and it lowers what a buyer will bid.

## Liquidity notes

- Count the sales, not the listings. TCGplayer's own trend posts only rank Near Mint copies with 10 or more sales in the 30-day window (seller blog, 2026-09-22).
- A TCGplayer market price can be empty when nothing sold recently. On 2026-12-20 the manga art of OP05-119 had no market price and a lowest listing of US$ 8,500. A card in that state can wait a long time for a buyer on that venue.
- On Cardmarket compare avg1, avg7 and avg30. When avg7 is empty or far from avg30, few copies sold that week. `low` can be a single odd listing: one row showed a low of 25,000 against a trend of 899.99 on 2026-12-21.
- Graded promos trade thinly in Japan. One PSA 10 promo on SNKRDUNK went 289,000 yen on June 1, 536,142 yen on June 9 and 375,000 yen on June 15, 2026.
- Japanese cards have fewer buyers in the West than English ones: players there buy the English printing. Price a Japanese card on Japanese-card numbers only.
- Expensive collector cards moved by a few percent in a month while cheap playable cards moved in multiples: Dodgers Luffy +3.0% against Buckin from US$ 1.83 to US$ 17.36 in the 30 days to 2026-09-17 (TCGplayer seller blog).

## Timing facts

State the facts that apply to the card, each with its date and source. Do not turn them into a forecast. The seller applies their own rule.

- **Set reveals and tournament results** move playable cards within days. Example above, reason given by TCGplayer: "meta + speculation". A card that just moved for that reason is a card whose buyers are present now.
- **Rotation.** A Standard rotation by block was introduced in April 2026 (secondary source, no per-card numbers found). A card that leaves the legal pool keeps its collectors and loses its players. Check the official rotation list for the card's block.
- **Reprints and re-issues.** PRB-01 (English release 2024-11-08) and PRB-02 (2025-10-03) reissued earlier chase cards; reprint copies and original copies are separate items with separate prices. Promo art has come back in Premium Card Collection sets. bounty lists every later printing of a card with its date. A reprint announcement is a fact to state with its date and its source on the official site.
- **Graded population.** The PSA 10 of the Dodgers Luffy promo sold for US$ 3,500 on 2025-07-21 and US$ 990 on 2025-10-03, with 10,340 PSA 10 copies out of 40,000 cards printed (Sports Illustrated, secondary read).
- **Release calendar** read on 2026-12-21: EB-06 English on 2027-01-29, OP-19 Japanese on 2027-02-27 and English on 2027-03-05. Check the official product pages before quoting a date.
- **The year.** The median single lost 19.9% between 2026-01-02 and 2026-12-05 and 35% of 1,521 tracked cards rose (nerdsnack.com, 2026-12-05).

## Title formula

Order: what a buyer types first, then what protects the seller.

`<CODE> <Name> <Version words> <Rarity> <Set> <Language> <Condition or Grader + Grade> One Piece Card Game`

- The code exactly as printed. The name as the venue's catalogue writes it. For a Japanese listing take the Japanese name from the index (bounty), do not translate it yourself.
- Version words buyers search: Alternate Art, Parallel, Manga, SP, Treasure Rare, Reprint, Winner, Top 8, Serial 012/700, Promo. Use only the words that are true for this copy.
- Never put another version's words in the title to catch searches. No "rare", "investment", "hot", "PSA 10?" or "possible 10".
- Cut from the right when the venue's title limit is short. Code, name, version and language stay.

| Language | Example |
| --- | --- |
| English | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 English Near Mint One Piece Card Game` |
| French | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 Anglais Near Mint One Piece Card Game` |
| Spanish | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 Inglés Near Mint One Piece Card Game` |
| Italian | `OP05-119 Monkey.D.Luffy Alternate Art SEC OP-05 Inglese Near Mint One Piece Card Game` |
| Japanese | `OP05-119 モンキー・D・ルフィ SEC パラレル OP-05 日本語版 美品 ワンピースカードゲーム` |

The language word is the language of the card, written in the language of the listing.

## Description templates

Defects come first, before any selling point. Use the venue's own condition scale and its own words.

English:

```
Card: <CODE> <Name>
Version: <rarity, art, stamp or serial number>. Set: <set>. Language of the card: <language>.
Condition: <grade on this venue's scale>.
Defects: <each defect and where it is>. / No defect seen under direct light, front and back.
Graded: <grader> <grade>, certificate <number>. You can check it on the grader's site.
Photos: this exact copy, front and back, no filter.
Shipping: <sleeve, toploader, method>, tracked, from <country>. Sent within <n> days of payment.
Returns: <policy>.
```

French:

```
Carte : <CODE> <Nom>
Version : <rareté, illustration, tampon ou numéro de série>. Série : <série>. Langue de la carte : <langue>.
État : <grade selon l'échelle du site>.
Défauts : <chaque défaut et son emplacement>. / Aucun défaut visible sous lumière directe, recto et verso.
Gradée : <société> <note>, certificat <numéro>, vérifiable sur le site de la société.
Photos : l'exemplaire vendu, recto et verso, sans filtre.
Envoi : <sleeve, toploader, mode d'envoi>, suivi, depuis <pays>. Expédiée sous <n> jours après paiement.
Retours : <conditions>.
```

Spanish:

```
Carta: <CODE> <Nombre>
Versión: <rareza, ilustración, sello o número de serie>. Colección: <colección>. Idioma de la carta: <idioma>.
Estado: <grado según la escala del sitio>.
Defectos: <cada defecto y dónde está>. / Ningún defecto visible con luz directa, anverso y reverso.
Gradeada: <empresa> <nota>, certificado <número>, se puede comprobar en la web de la empresa.
Fotos: el ejemplar en venta, anverso y reverso, sin filtros.
Envío: <funda, toploader, método>, con seguimiento, desde <país>. Se envía en <n> días tras el pago.
Devoluciones: <condiciones>.
```

Italian:

```
Carta: <CODE> <Nome>
Versione: <rarità, illustrazione, timbro o numero di serie>. Set: <set>. Lingua della carta: <lingua>.
Condizioni: <grado secondo la scala del sito>.
Difetti: <ogni difetto e dove si trova>. / Nessun difetto visibile sotto luce diretta, fronte e retro.
Gradata: <società> <voto>, certificato <numero>, verificabile sul sito della società.
Foto: l'esemplare in vendita, fronte e retro, senza filtri.
Spedizione: <bustina, toploader, metodo>, tracciata, da <paese>. Spedita entro <n> giorni dal pagamento.
Resi: <condizioni>.
```

Japanese:

```
カード：<CODE> <カード名>
バージョン：<レアリティ、パラレル・スタンプ・シリアル番号>　収録：<弾>　言語：<日本語版／英語版>
状態：<サイトの基準での状態>
傷・難点：<傷の内容と場所をすべて記載>／強い光の下で表裏を確認し、目立つ傷はありません。
鑑定品：<鑑定会社> <グレード>、証明番号 <番号>（鑑定会社のサイトで確認できます）
写真：出品する現物の表と裏です。加工はしていません。
発送：<スリーブ、トップローダー、発送方法>、追跡あり、<国>から発送。お支払い後 <n> 日以内に発送します。
返品：<条件>
```

Have a native speaker or the venue's own help pages check a Japanese listing before it goes up.

## Shipping checklist by value

The bands are defaults: move them to match the venue's rules. Several venues require tracking above a set value: read the rule of the venue before choosing the method.

| Value of the card | Packing | Sending |
| --- | --- | --- |
| Under about US$ 20 | Sleeve, toploader or semi-rigid holder closed with removable tape, cardboard on both sides, plain envelope | Letter post where the venue allows it. The seller carries the loss if it does not arrive. |
| US$ 20 to 100 | Same, in a sealed bag, in a padded mailer | Tracked. |
| US$ 100 to 500 | Same, between two stiff boards, in a rigid mailer or a small box | Tracked with signature, insured for the sale price. |
| Above US$ 500, and every slab | Slab or holder in a sleeve and bubble wrap, box inside a box, nothing loose | Tracked with signature, insured for the full value. Photo or video of the card and of the packing. Use the venue's authentication or escrow service when it has one. |

For every parcel: ship only after the payment has cleared on the venue, only to the address on the order, and keep the proof of posting. Never write a lower value on a customs form. The seller buys the postage themselves.

## Output

```
SELL PLAN                                                   <date>
CARD        <code> <name>, <version>, <language>, <condition or grade>   [in hand: yes | NOT YET, do not post]
PRICES      <market>: <amount> <kind of number>, data <date>
VENUES      <venue>: sale <price> -> net <amount>   (fee <rate>, table checked <date>)
            <venue>: sale <price> -> net <amount>
LIQUIDITY   <facts for this card on each venue: sales seen, empty market price, thin>
TIMING      <dated facts that apply: reprint, rotation, release, population>
PLAN        List on <venue> at <Y>. Floor <amount>. Net at Y: <N>.
  Assumes     <country, condition, shipping method, payout currency>
  Changes if  <two or three concrete things>
DRAFT       <title>
            <description>
SHIPPING    <band, packing, method>
Estimate from public data, not financial advice. Nothing was posted. Post this listing as written? yes or no.
```

## Never

- Never price a bare code. Version first, then the numbers.
- Never call an ask a sale. A list price is set against sales.
- Never post, relist, reprice, answer a buyer or buy postage. The seller acts after their own yes, one listing at a time.
- Never open, fetch or drive eBay pages. Never scrape a marketplace.
- Never draft a listing that hides a defect, uses a stock picture for a single card, or borrows the words of another version.
- Never help list a card the seller does not hold: no pre-order flips, no cards still at the grader, no drop-shipping.
- Never advise holding or selling on a price forecast. Facts with dates, then the seller's rule.
- Never suggest shill bids, fake scarcity or buying up copies to move a price.
- Never encourage opening packs to "sell the hits". Selling box breaks, razzes or mystery lots is out of scope.

## Hand-over

- Version unclear: bounty.
- Prices: bounty (English, United States and Europe), bounty-japan (Japanese cards, Japan).
- Fees, postage, net and the venue table: bounty-net.
- Raw card above about US$ 50 and the seller asks about grading first: bounty-grade.
- Promo, prize or serial-numbered card: bounty-promo for the price range before any list price.
- A buyer or a payment request looks wrong: bounty-check.
- A whole collection to sell: bounty-audit, then this skill card by card.
- One-screen verdict: bounty.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.
