<p align="center">
  <img src="assets/banner.png" alt="The Bounty skills: a terminal answers bounty OP05-119 with the exact card, its TCGplayer and Cardmarket prices with their dates, and the cheapest listing." width="100%">
</p>

<p align="center">
  <b>Know what a One Piece card is worth before you pay for it.</b><br>
  Nine Agent Skills that find the exact card, what it really sells for and the cheapest listing, in the AI you already use.
</p>

<p align="center">
  <img alt="Python 3.8 or newer" src="https://img.shields.io/badge/python-3.8%2B-43E6B5?labelColor=16191F">
  <img alt="Standard library only" src="https://img.shields.io/badge/dependencies-none-43E6B5?labelColor=16191F">
  <img alt="No API key" src="https://img.shields.io/badge/API%20key-none-43E6B5?labelColor=16191F">
  <img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-43E6B5?labelColor=16191F">
</p>

<p align="center">
  English · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.it.md">Italiano</a>
</p>

# The Bounty skills

One card number can carry many different cards. In the price files of 20 and 21 December 2026, OP05-119 had 31 rows: 10 printings on TCGplayer, with market prices from 19.66 USD to 13,000.00 USD, and 21 on Cardmarket, with trend prices from 2.31 EUR to 12,008.32 EUR. Most tools print one price for the number. This one first asks which card you are holding, then gives every number with its market, its kind and its date.

It works in Claude Code, Codex, GitHub Copilot, Gemini CLI, Antigravity, Cursor, OpenCode, Goose, Amp and the other agents that read skills, and in the Claude, Gemini and ChatGPT apps. Free, MIT, no signup, no API key. Built on the [Bountypedia](https://bountypedia.com) card index: 13,822 cards, from the 1999 Carddass sets to the newest boosters. Unofficial, for the ONE PIECE CARD GAME.

The main skill, `bounty`, does three things: it finds the exact card, what that card really sells for, and the cheapest listing. The eight others count what comes before you pay or sell: the cost from Japan, the fees, the grade, the risk, a sealed product, where and how to sell, a promo card and a whole collection. Nothing is bought or sold without your yes.

There are no box breaks, no razzes, no mystery boxes and no "best pack to open" lists in this pack.

> **Status: preview of 22 December 2026.** Nine skills. The one command of the main skill (`bounty.py`) and its update check (`updates.py`) run on top of seven tools, with 971 offline tests. The install commands below follow each vendor's documentation of December 2026: if one has changed, open an issue.

## Three things, one request

Ask your AI:

```
bounty OP05-119 alternate art, English, raw
```

<p align="center"><img src="assets/demo-en.png" alt="The reply of the skill: the card OP05-119 confirmed on its Bountypedia page, 140.54 USD on TCGplayer and 155.89 EUR on Cardmarket with their dates, the cheapest listing at 123.94 USD, the links to the last sales, and the next step." width="100%"></p>

Ask in French, Spanish or Italian and the sentences of the reply come in your language, with the Bountypedia page in that language too: [the same card, asked in French](assets/demo-fr.png).

With a bare code, `bounty OP05-119`, it first shows the versions and asks which one is yours. Where the agent offers slash commands for skills (Claude Code, Copilot, Antigravity, Cursor), `/bounty OP05-119` works too. Installed as a Claude Code plugin, the name carries the plugin: `/bounty-skill:bounty OP05-119`.

The skill turns your words into the flags of one command, `bounty.py`, and shows its answer as it is printed. A flag is set only for a fact you, a listing, a photo or a slab label stated. Everything else stays open and is said to be open.

1. **Find the card.** A code, a name, a photo or a messy listing title, in English or Japanese. It lists every version of the number and gives the Bountypedia page of each, back to the 1999 Carddass cards.
2. **Find the real price.** First what the daily price files say: TCGplayer for the United States, Cardmarket for Europe, each number with its kind and its date. Then the last sales: the skill writes the search for your card on the sites that show sold prices. That is eBay sold listings and PriceCharting for every card, TCGplayer for an English card, and SNKRDUNK, Mercari and Yahoo! Auctions for a Japanese card. On eBay, Mercari and Yahoo! the search carries your version and your grade; on the other sites it carries the card number and you pick the printing on the page. You open the links yourself, you bring back three sales with their dates, and it gives the median with the number of sales and their dates.
3. **Find the cheapest listing.** The cheapest asking price in the daily files, labelled as an asking price, and the gap with the market price. Then the same search among the listings for sale now: Cardmarket and eBay for every card, plus Mercari, Yahoo! Auctions, Yuyu-tei and Cardrush for a Japanese card.

## The nine

| skill | job | what it does |
| --- | --- | --- |
| `bounty` | The Bounty | The three things above: the exact card, the real price, the cheapest listing. Also the price of a sealed product. Give it a listing and it also says buy, pass, or offer this much. |
| `bounty-japan` | Japan Desk | Retail and buy-list prices in Japan, the cost landed at your door, and the words you need to read a Japanese listing. |
| `bounty-net` | Fee Counter | What you keep after fees on each marketplace, side by side, and the price you need to break even. |
| `bounty-grade` | Grading Desk | Grade it or sell it raw: the full expected value, the share of top grades you need for grading to pay, and how long your money is locked. |
| `bounty-check` | Fake Spotter | Can this card exist? A risk score for a listing with every red flag explained, the checks of a graded case (a slab), the card-in-hand checks, and the questions to ask the seller. |
| `bounty-sealed` | Sealed Desk | A booster box, a case, a pack or a starter deck as a product at a price: the retail price next to the market price in the United States and in Europe, the stage of its release cycle from dated facts, the costs of a box bought abroad, the reseal signs of a listing. The verdict is on the price, never on what may be inside. |
| `bounty-sell` | Seller | Where to sell a card you hold: the venues open to your country net of fees, the list price and the floor, then a draft listing that states the code, the version, the language, the condition and the defects first, and a shipping plan. You post it yourself. |
| `bounty-promo` | Promo Desk | Promo, tournament and event cards back to 1999: how the card was given out, the print run when a source gives it, and a thin-market price as a range with the number of sales and their dates. |
| `bounty-audit` | Collection Audit | A whole collection from your own file (a CSV, a spreadsheet, an app export): every line settled to one version or listed as not settled, valued per market with the kind and date of each number, then what to sell and what to grade. The report is in the reply; a file is written only when you ask. |

```
bounty            the card  ->  the real price  ->  the cheapest listing
before you pay    bounty-japan   cost landed at your door      bounty-check   risk signs
                  bounty-sealed  a box or a case at its price
before you sell   bounty-net     what is left after fees       bounty-grade   grade it or not
                  bounty-sell    where to sell, the listing
other questions   bounty-promo   a promo card                  bounty-audit   a whole collection
```

Install the nine together. The card list and `bounty.py` ship inside `bounty`, and the eight others read them from there.

## An example, with real data from 21 December 2026

1. **Find the card.** A listing title pasted from a Japanese marketplace, `【激レア】ワンピース カードダス ハイパーバトル C-A2 ゾロ`: the skill reads the code C-A2 and the collection name in Japanese, and answers Zoro, Carddass Hyper Battle, Promotional Cards, "Included inside the Piece 2 DVD & Video Release", with the card page on Bountypedia. It also lists what it cannot know from a title: the language of the card, raw or graded, the condition, and whether the photo matches.
2. **The price and the cheapest listing.** `bounty OP05-119 alternate art, OP-05, English, raw` prints this block (price files of 20 and 21 December 2026):

   ```
   THE BOUNTY                                                          2026-12-21
   1. THE CARD   OP05-119 Monkey.D.Luffy, alternate art, OP-05, English, raw, condition unknown   [ASSUMED: the printing is named by the user's words, no picture was compared]
                 10 versions of this code in the card list. Look-alike: the Alternate Art of PRB01 (198.01 USD, TCGplayer market price, data 2026-12-20).
                 Pages to compare (OP-05):
                 https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119/
                 https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p1/
                 https://bountypedia.com/en/one-piece/modern/optcg/op-05/op05-119-p2/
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

   The 123.94 USD is an asking price for one copy: the condition decides. The two Manga printings of OP05-119 have no recent sales on TCGplayer, only asking prices of 5,000.00 USD and 8,500.00 USD, and the tool says so. The Cardmarket files carry no art names: the tool pairs the English rows with TCGplayer by rank and says so, and it never picks one Japanese row by its rank. With fewer than three recent sales it answers "thin market, no price".
3. **Before you pay.** `bounty-japan` on a card listed at 230,000 yen, shipped to France by EMS through a proxy (a Japanese company that buys for you and ships abroad): card 1,330.48 EUR, proxy fee 2.89 EUR, shipping 18.22 EUR, duty 36.41 EUR, VAT 277.02 EUR. Total at your door: 1,665.02 EUR, 25.1% above the card price. Asked for Malaysia, it gives no total: the import duty rate and the sales tax rate for trading cards were not found in a source it trusts, so it asks for both.
4. **Before you sell.** `bounty-net` on a card bought at $760 and sold at $1,250 on eBay US: fees $166.03, shipping $6, you keep $1,077.97, profit $317.97. Break-even at $883.46.

## What we measured

A skill is only as good as what an agent does with it. So we test it the way it is used: fresh agents, which have never seen the pack, each receive one real request, read the skill, run the tools and answer in two turns. Then two graders run every command again and compare each reply with the tool output, line by line.

| Test | Date | Requests | Passed every rule | What changed after |
| --- | --- | --- | --- | --- |
| Round 3 | 2026-12-21 | 14 | 1 | Every amount, page and address was right, but the shape of the reply changed from one agent to the next in nine places. The reply moved into one command, `bounty.py`, which prints it whole. |
| Round 4 | 2026-12-21 | 16 | 11 | Five failures: a name with no code (the agent dropped the art and the language), a second push answered without running the command again, a deal check rebuilt by hand in the second turn. The skill texts were fixed; round 5 checks them. |
| Round 4, the four methods | 2026-12-21 | 4 | 0 | Three replies right but shaped their own way, one wrong block for a promo card. The four texts were rewritten. |

The requests include a bare code, a slab bought off platform with PayPal friends and family, a Japanese listing from before 2022, a card in Chinese, a sandbox with no network, and a user who asks for "just one number". The rule the skill never bends: no number that no source and no sale backs.

## Install

The pack is nine folders under `skills/`. Install them together: the card list ships inside `bounty`, and the other skills read it from there.

### Claude Code

```
/plugin marketplace add bountypedia/bounty-skill
/plugin install bounty-skill@bountypedia
```

Then ask your question, or call `/bounty-skill:bounty OP05-119`.

### Codex CLI

Codex reads skills from `~/.agents/skills`. Copy the nine folders there (see "By hand" below), or use the skills installer published by Vercel (`npx skills`, Node.js 22.20 or newer; it is not a command of OpenAI):

```
npx skills add bountypedia/bounty-skill --skill "*" -g -a codex
```

Restart Codex, then type `/skills`, or `$` to mention a skill. Codex runs commands with the network off by default: approve the command when Codex asks, or set `network_access = true` under `[sandbox_workspace_write]` in `~/.codex/config.toml`. With no network the skill still finds the card and builds the links; the prices wait.

### GitHub Copilot CLI

```
gh skill install bountypedia/bounty-skill --all --scope user
```

Then `/skills reload`. `gh skill` is in public preview and needs GitHub CLI 2.90.0 or newer.

### Gemini CLI

Since 18 June 2026, Gemini CLI is for Gemini Code Assist Standard and Enterprise licences and older paid API and Vertex keys; unpaid and Google One users have Antigravity in its place. Gemini CLI's own command takes one skill folder at a time:

```
gemini skills install https://github.com/bountypedia/bounty-skill.git --path skills/bounty --consent
```

Run it again with `--path skills/bounty-japan`, then each of the other seven folders. Or copy the nine folders into `~/.gemini/skills/` or `~/.agents/skills/`.

### Antigravity, Cursor, OpenCode, Goose, Amp and others

Each of these reads `~/.agents/skills/`: copy the nine folders there (see "By hand"). Or use the skills installer published by Vercel (Node.js 22.20 or newer; it is not a command of these vendors):

```
npx skills add bountypedia/bounty-skill --skill "*" -g
```

Add `-a <agent>` for each agent you use, for example `-a cursor`. It sends usage data (the skill name, the skill files and a time) unless `DISABLE_TELEMETRY=1` is set. Antigravity and Cursor run commands in a sandbox with no network by default: allow the hosts listed under "What the tools need".

### Claude, Gemini and ChatGPT apps

The apps take one archive per skill, uploaded by hand. `python3 tools/build_zips.py` builds them in `dist/` (`dist/bounty.zip` and eight more), and they will be attached to each release. Upload `bounty.zip` first: the other eight need it.

- Claude: Plugins, Add, Upload plugin. Code execution must be on.
- Gemini (web app and Mac app): Customize, Skills, Create, Upload.
- ChatGPT desktop app (Business, Enterprise, Healthcare and Edu plans): Skills, Add, Upload from your computer. OpenAI does not state the upload format, nor whether ChatGPT runs a skill's scripts.

In the apps the scripts cannot reach the price files: Claude allows only package hosts by default, and Gemini allows no internet for scripts. The card, its pages and the links work; the prices do not. The apps do not document whether one uploaded skill can read the files of another: try `bounty` first, then the others.

### By hand

```
git clone https://github.com/bountypedia/bounty-skill.git
```

Copy the nine folders of `skills/` into the skills folder of your agent: `~/.claude/skills/` for Claude Code; `~/.agents/skills/` for Codex, Gemini CLI, Antigravity, Cursor, Copilot, OpenCode, Goose, Amp and most others.

No agent at all? Open `skills/bounty/SKILL.md` and paste it at the top of a chat. You lose the Python tools and keep the method.

### What the tools need

Python 3.8 or newer, nothing to pip install. Use `python3`; if that command does not exist (usual on Windows), use `python` or `py -3`.

For prices, the network to four hosts, HTTPS only, each file read at most once a day and cached: tcgcsv.com, downloads.s3.cardmarket.com and www.ecb.europa.eu for the main skill, yuyu-tei.jp for the Japan desk. The cache is in `BOUNTY_CACHE` when it is set, else `~/.cache/bounty-skill`, else the temporary folder. A host gets 10 seconds (`BOUNTY_TIMEOUT` changes it). Once a day, bountypedia.com for the update check (see Updates; `BOUNTY_UPDATE_CHECK=0` turns it off).

With no network, the card, its pages, the links, the fee counter with a rate you give (`--fx`), the grading desk and the fake spotter still work. The tools that read the network (`prices.py`, `japan.py`, `costs.py`) end with one exit code: 0 done, 2 input refused (with a `STOP:` line), 3 the site refused, 4 offline and not in the cache, 5 the network or the sandbox blocks a host. The others end with 0 done or 2 input refused, in one line; `cardid.py` ends with 1 when no card carries the code, and `bounty.py`, `grade.py` and `fakecheck.py` with 1 on an unexpected failure.

## Updates

Prices are read fresh from the sources every day, whatever version of the pack you run. Three things ship inside the pack and age: the card list (new sets), the fee tables and the methods. Each tool prints the date of its data. When the card list is more than 30 days old, the card tools say so.

**The update check.** `bounty.py` asks once a day whether a newer version of the pack exists. Exactly:

- One HTTPS GET to `https://bountypedia.com/skill/version.json`, at most once per day (UTC day). Timeout 3 seconds, no retry, a redirect followed only to HTTPS on the same host, at most 2,048 bytes read.
- The only header the tool sets is `User-Agent: bounty-skill/2026.12.22 (+https://bountypedia.com)`. No query string, no identifier, no card, no cookie.
- It reads only the `version` field of the answer, and only when it is digits and dots. Every other byte is thrown away.
- The day of the last check is kept in `update-check.json`, in the `price` folder of the cache. When that file cannot be written, nothing is sent.
- When a newer version exists, the block of `bounty.py` ends with one `UPDATE` line in fixed words, at most once a day.
- It does not run with `--offline`, and no other tool runs it. The card finder and the link builder open no connection at all.
- To turn it off: set `BOUNTY_UPDATE_CHECK=0` (`off`, `no` and `false` work too). `python3 skills/bounty/scripts/updates.py` shows the version of your copy, the last check and what the check sends; add `--check` to check now.

Nothing installs by itself. How you update depends on how you installed:

- **Claude Code plugin**: `claude plugin update bounty-skill@bountypedia`, or Update marketplace in `/plugin`; then `/reload-plugins` or a new session. Auto-update is off by default for third-party marketplaces such as this one; you can turn it on for `bountypedia` in `/plugin`, tab Marketplaces. The manifest pins no version, so each commit of the repository is an update.
- **npx skills**: `npx skills update`.
- **gh skill**: `gh skill update --all`. A pinned skill is skipped.
- **gemini skills install**: no update command; run the nine installs again.
- **git clone**: `git pull`, then copy the nine folders again.
- **Apps, or pasted by hand**: download the archives again and upload each one again.

[CHANGELOG.md](CHANGELOG.md) lists what changed, by date.

## How we know the price

Every number the tools print carries four things: the market, the kind of number, the currency and the date.

- **Cards and versions**: the Bountypedia card index, shipped inside the `bounty` skill. Facts only: code, name, set, rarity, version, and how a promo was distributed. No card artwork.
- **United States, English cards and sealed product**: [tcgcsv.com](https://tcgcsv.com), a public site that republishes TCGplayer's price data every day. "Market price" is TCGplayer's average of recent sales. It can be empty on thin cards, and the tool says so.
- **Europe, English and Japanese cards**: Cardmarket's public daily price guide files. The tools use the trend and the 7 and 30 day averages. A "low" is one asking price, and it is labelled as one.
- **Japan**: Yuyu-tei shop pages. These are retail asking prices and shop buy prices, labelled as such. They are not sold prices.
- **Currency**: the European Central Bank reference rate of the day.
- **Graded cards, sold listings, Japanese marketplaces**: no free source lets a tool read them, and eBay, Mercari and Yahoo! Auctions forbid automated reading. So the skill never opens these pages. It builds the exact search, you open it in your own browser and bring back three sales or more with their dates. The skill gives the median, and tells you which numbers came from you.

The tools fetch once a day, cache on your disk, identify themselves, and stop when a site says no. The link builder and the card finder open no connection at all, so they also work where an agent has no network.

## What it will not do

- **Buy, bid, list or sell.** It prepares the decision. You act. On eBay the skill gives you the search and your maximum price; it does not open or drive the pages.
- **Run bots.** No CAPTCHA tricks, no queue tricks, one account, the store's limits.
- **Sell luck.** No breaks, no razzes, no mystery products, no pull-chasing.
- **Lend.** No credit, no instalments, no loans against a collection.
- **Certify a card.** A clean check means no risk signs were found in what you gave it. Only a grading company grades.
- **Promise a profit.** It shows the arithmetic and the assumptions. Cards fall as well as rise. Between 2 January and 5 December 2026 the median One Piece card lost 19.9% of its TCGplayer market price (measured by nerdsnack.com on 1,521 cards), and 35% of those cards rose.

**One referral link, labelled.** When you ask the Japan skill for a landed cost through Buyee, it prints Bountypedia's Buyee referral link under the estimate: a new member gets a 1,000 JPY coupon off international shipping, and Bountypedia gets a Buyee coupon after that member's first purchase. It changes no fee and no ranking, and `--no-referral` hides it. This is the only referral link in the pack.

Read [PRINCIPLES.md](PRINCIPLES.md) and [DISCLAIMER.md](DISCLAIMER.md).

## Tests

From the root of the pack:

```
python3 -B -m unittest discover -s tests -v
```

The tests run offline, on small samples cut from real responses. Every new rule comes with the test that would fail without it.

## Contributing

A wrong card, a wrong price or a dead link is the most useful report: open an issue with the command, what it printed and what you expected. Code changes keep the rules of [CONTRIBUTING.md](CONTRIBUTING.md): standard library only, Python 3.8, no network in the tests, and every number with its market, its kind and its date.

## Credits

The layout of this pack (one SKILL.md and standard-library Python tools per skill, a human yes before any transaction) follows [The Card skill](https://github.com/Jakeschincariol/card-skill) by Jake Schincariol, MIT. See [CREDITS.md](CREDITS.md) for the data sources.

ONE PIECE and the ONE PIECE CARD GAME are the property of Eiichiro Oda / Shueisha, Toei Animation and Bandai. This project is fan-made and is not affiliated with or endorsed by them, nor by TCGplayer, Cardmarket, Yuyu-tei, PSA or any service named here.

MIT. Made by [Bountypedia](https://bountypedia.com).
