# The Bounty skill

5 Claude skills for One Piece cards. The first one does three things: it finds the exact card you are looking at, it finds what that card really sells for, and it finds the cheapest listing. The four others count what comes before you pay or sell: the cost from Japan, the fees, the grade and the risk. Nothing is bought or sold without your yes.

Free, MIT, no signup, no API key. Built on the [Bountypedia](https://bountypedia.com) card index: 13,822 cards, from the 1999 Carddass sets to the newest boosters. Unofficial, for the ONE PIECE CARD GAME.

One card number can carry many different cards. In the price files of 20 and 21 December 2026, OP05-119 had 31 rows: 10 printings on TCGplayer, from $19.66 to $13,000, and 21 on Cardmarket, from €2.31 to €12,008. Most tools print one price for the number. This one first asks which card you are holding.

There are no box breaks, no razzes, no mystery boxes and no "best pack to open" lists in this pack.

> **Status: local prototype, 21 December 2026. Not published.** Seven tools run, with 570 offline tests: the card finder (`cardid.py`), the price reader (`prices.py`), the link builder with its sold-price calculator (`links.py`), the Japan desk, the fee counter, the grading desk and the fake spotter. The repository name below is a placeholder, so the install commands work only once the repository is public. Every figure and every command in this file must be checked again on the day of publication.

## Three things, one command

```
/bounty OP05-119 alternate art, English, raw
```

With a bare code such as `/bounty OP05-119`, it first shows the versions and asks which one is yours.

1. **Find the card.** A code, a name, a photo or a messy listing title, in English or Japanese. It lists every version of the number and gives the Bountypedia page of each, back to the 1999 Carddass cards.
2. **Find the real price.** First what the daily price files say: TCGplayer for the United States, Cardmarket for Europe, every printing, each number with its kind and its date. Then the last sales: the skill writes the search for your card on the sites that show sold prices. That is eBay sold listings and PriceCharting for every card, TCGplayer for an English card, and SNKRDUNK, Mercari and Yahoo! Auctions for a Japanese card. On eBay, Mercari and Yahoo! the search carries your version and your grade; on the other sites it carries the card number and you pick the printing on the page. You open the links, you bring back three sales with their dates, it gives the median and the range.
3. **Find the cheapest listing.** The cheapest asking price in the daily files, then the same search among the listings for sale now: Cardmarket and eBay for every card, plus Mercari, Yahoo! Auctions, Yuyu-tei and Cardrush for a Japanese card. The eBay, Mercari and Yahoo! links open sorted by price, lowest first. It gives the gap with the last sales.

## Install

Paste this into Claude:

```
https://github.com/bountypedia/bounty-skill

install skill
```

Or as a plugin, in Claude Code:

```
/plugin marketplace add bountypedia/bounty-skill
/plugin install bounty-skill@bountypedia
```

Installed as a plugin, the commands carry the name of the plugin: `/bounty-skill:bounty`. You can also just ask your question: the skills load by themselves when you talk about a One Piece card.

Or with any agent that reads skills (Codex, Cursor, Gemini CLI, OpenClaw and others):

```bash
npx skills add bountypedia/bounty-skill
```

Or by hand:

```bash
git clone https://github.com/bountypedia/bounty-skill.git
cp -r bounty-skill/skills/* ~/.claude/skills/
```

No agent at all? Open `skills/bounty/SKILL.md` and paste it at the top of a chat. You lose the Python tools and keep the method.

The tools need Python 3.8 or newer on your computer (python.org) and nothing else: there is nothing to pip install. Keep the five folders together: the card list ships inside `bounty`, and three of the other skills read it from there.

## The five

| command | job | what it does |
| --- | --- | --- |
| `/bounty` | The Bounty | The three things above: the exact card, the real price, the cheapest listing. Give it a listing and it also says buy, pass, or offer this much. |
| `/bounty-japan` | Japan Desk | Retail and buy-list prices in Japan, the cost landed at your door, and the vocabulary you need to read a Japanese listing. |
| `/bounty-net` | Fee Counter | What you keep after fees on each marketplace, side by side, and the price you need to break even. |
| `/bounty-grade` | Grading Desk | Grade it or sell it raw: the full expected value, the share of top grades you need for grading to pay, and how long your money is locked. |
| `/bounty-check` | Fake Spotter | Can this card exist? A risk score for a listing with every red flag explained, the checks of a graded case (a slab), the card-in-hand checks, and the questions to ask the seller. |

```
/bounty           the card  ->  the real price  ->  the cheapest listing
before you pay    /bounty-japan   cost landed at your door      /bounty-check   risk signs
before you sell   /bounty-net     what is left after fees       /bounty-grade   grade it or not
```

**Coming next.** Four more skills are written and not yet tested enough to ship: a seller (`/bounty-sell`), a sealed desk (`/bounty-sealed`), a promo desk (`/bounty-promo`) and a collection auditor (`/bounty-audit`). They are planned one a week after launch.

## An example, with real data from 21 December 2026

1. **Find the card.** A listing title pasted from a Japanese marketplace, `【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ`: the skill reads the code C-A2 and the collection name in Japanese, and answers Zoro, Carddass Hyper Battle, Promotional Cards, "Included inside the Piece 2 DVD & Video Release", with the card page on Bountypedia. It also lists what it cannot know from a title: raw or graded, the condition, and whether the photo matches.
2. **Find the real price.** OP05-119 on TCGplayer: the base card is at $21.09, the Alternate Art at $140.54, the SP at $6,999.98 and the SP Gold at $13,000. The two Manga printings have no recent sales, only asking prices of $5,000 and $8,500, and the tool says so. On Cardmarket, the third printing of the English OP05 expansion trends at 12,008 EUR and the third printing of the Japanese OP05 expansion at 3,673 EUR. The Cardmarket files carry no art names, so the tool cannot say that these two rows are the same art. For the Manga art and for any graded copy, the skill hands you the sold-listing searches and waits for the sales you bring back. With fewer than three recent sales it answers "thin market, no price".
3. **Find the cheapest listing.** The cheapest Alternate Art on TCGplayer is listed at $123.94, 12 % under the market price of $140.54. That is an asking price for one copy: the condition decides. The skill adds the links to the listings for sale now on Cardmarket and eBay.
4. **Before you pay.** `/bounty-japan` on a card listed at 230,000 yen, shipped to France by EMS through a proxy (a Japanese company that buys for you and ships abroad): card 1,330.48 EUR, proxy fee 2.89 EUR, shipping 18.22 EUR, duty 36.41 EUR, VAT 277.02 EUR. Total at your door: 1,665.02 EUR, 25.1 % above the card price. Asked for Malaysia, it gives no total: the import duty rate and the sales tax rate for trading cards were not found in a source it trusts, so it asks for both.
5. **Before you sell.** `/bounty-net` on a card bought at $760 and sold at $1,250 on eBay US: fees $166.03, shipping $6, you keep $1,077.97, profit $317.97. Break-even at $883.46.

## How we know the price

Every number the tools print carries four things: the market, the kind of number, the currency and the date.

- **Cards and versions**: the Bountypedia card index, shipped inside the `bounty` skill. Facts only: code, name, set, rarity, version, and how a promo was distributed. No card artwork.
- **United States, English cards and sealed product**: [tcgcsv.com](https://tcgcsv.com), a public site that republishes TCGplayer's price data every day. "Market price" is TCGplayer's average of recent sales. It can be empty on thin cards, and the tool says so.
- **Europe, English and Japanese cards**: Cardmarket's public daily price guide files. The tools use the trend and the 7 and 30 day averages. A "low" is one asking price, and it is labelled as one.
- **Japan**: Yuyu-tei shop pages. These are retail asking prices and shop buy prices, labelled as such. They are not sold prices.
- **Currency**: the European Central Bank reference rate of the day.
- **Graded cards, sold listings, Japanese marketplaces**: no free source lets a tool read them, and eBay, Mercari and Yahoo! Auctions forbid automated reading. So the skill never opens these pages. It builds the exact search, you open it in your own browser and bring back three sales or more with their dates. The skill gives the median and the range, and tells you which numbers came from you.

The tools fetch once a day, cache on your disk, identify themselves, and stop when a site says no. The link builder and the identifier open no connection at all, so they also work where an agent has no network.

## Updates

Prices are read fresh from the sources every day, whatever version of the pack you run. Three things ship inside the pack and age: the card list (new sets), the fee tables and the methods. Each tool prints the date of its data. When the card list is more than 30 days old, the identifier and the link builder say so.

Nobody is notified of a new version. How you get it depends on how you installed:

- **Claude Code plugin**: `claude plugin update bounty-skill@bountypedia`, then `/reload-plugins` or a new session. To get updates without asking, turn on auto-update once for this marketplace: `/plugin`, tab Marketplaces, `bountypedia`. It is off by default for marketplaces that are not Anthropic's.
- **npx skills**: `npx skills check`, then `npx skills update`.
- **git clone**: `git pull`, then copy the folders again.
- **Uploaded or pasted by hand**: download the pack and add it again.

[CHANGELOG.md](CHANGELOG.md) lists what changed, by date.

## What it will not do

- **Buy, bid, list or sell.** It prepares the decision. You act. On eBay the skill gives you the search and your maximum price; it does not drive the pages.
- **Run bots.** No CAPTCHA tricks, no queue tricks, one account, the store's limits.
- **Sell luck.** No breaks, no razzes, no mystery products, no pull-chasing.
- **Certify a card.** A clean check means no risk signs were found in what you gave it. Only a grading company grades.
- **Promise a profit.** It shows the arithmetic and the assumptions. Cards fall as well as rise. Between 2 January and 5 December 2026 the median One Piece card lost 19.9 % of its TCGplayer market price (measured by nerdsnack.com on 1,521 cards), and 35 % of those cards rose.

**One referral link, labelled.** When you ask the Japan skill for a landed cost through Buyee, it prints Bountypedia's Buyee referral link under the estimate: a new member gets a 1,000 JPY coupon off international shipping, and Bountypedia gets a Buyee coupon after that member's first purchase. It changes no fee and no ranking, and `--no-referral` hides it. This is the only referral link in the pack.

Read [PRINCIPLES.md](PRINCIPLES.md) and [DISCLAIMER.md](DISCLAIMER.md).

## Tests

```bash
python -m unittest discover -s tests -v
```

The tests run offline, on small samples cut from real responses.

## Credits

The layout of this pack (one SKILL.md and standard-library Python tools per skill, a human yes before any transaction) follows [The Card skill](https://github.com/Jakeschincariol/card-skill) by Jake Schincariol, MIT. See [CREDITS.md](CREDITS.md) for the data sources.

ONE PIECE and the ONE PIECE CARD GAME are the property of Eiichiro Oda / Shueisha, Toei Animation and Bandai. This project is fan-made and is not affiliated with or endorsed by them, nor by TCGplayer, Cardmarket, Yuyu-tei, PSA or any service named here.

MIT. Made by [Bountypedia](https://bountypedia.com).
