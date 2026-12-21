---
name: bounty-grade
description: One Piece Card Game (OPTCG) grading decision. Decides whether a card is worth grading or better sold raw. Computes the expected value of a PSA, CGC, BGS, TAG or ARS submission against selling raw now, with the grading fee by tier, the declared-value cap, the selling fee, shipping, the lock-up time, the break-even gem rate and the minimum PSA 10 price, then gives a verdict (grade, sell raw or too close to call). Also checks centering against each grader's published limits and lists grading tiers with sources and dates. Use when the user asks "should I grade this", "is it worth grading", "grade or sell raw", "PSA or BGS or CGC", "what gem rate do I need", "how much does PSA cost", "is my centering good enough for a 10", or wants to send a card to a grading company. Unofficial. Estimates only, never a promised grade.
license: MIT
compatibility: Python 3.8+, standard library only. No network and no cache. Needs the bounty skill in the same skills folder for the card list (the version check); without it the run goes on and says the version list was skipped.
---

# bounty-grade: grade it or sell it raw

Answers one question with arithmetic: does sending this card to a grader leave more money than selling it raw today?
It weighs each possible grade by its chance, takes off every cost, and prints a verdict with the break-even gem rate.
It can answer "do not grade". Most cards do not clear the grading fee.

The tool is `<skill>/scripts/grade.py`. It makes no network request and writes no file. Prices and gem rates come from the user. Fees and centering limits come from two dated tables in `references/`.

## Commands

`<skill>` stands for the folder that holds this SKILL.md. Call the script by its full path, `<skill>/scripts/grade.py`, with the real folder in place of `<skill>` and the whole path in quotes. Stay in the user's folder and do not change directory: the script finds its own data, and file arguments (`--refs DIR`) are read from the user's folder. Use python3; if that command does not exist (usual on Windows), use python or py -3.
Write each command on one line. Add `--json` to any command for machine output.

**1. Expected value and verdict**

```
python3 "<skill>/scripts/grade.py" ev --card "OP05-119 Luffy manga, English" --raw 800 --p10 0.55 --v10 16200 --p9 0.35 --v9 2500 --p8 0.10 --v8 900 --grader psa --tier value --n-raw 12 --n10 7 --n9 4 --as-of 2026-12-20
```

Real output, shortened:

```
DECLARED-VALUE CHECK
  PSA Value covers a card declared up to 500.00 USD. Declared value used: 800.00 USD.
  NOT ENOUGH: this tier is not open to a card worth 800.00 USD. Cheapest tier on file that covers it: Standard (59.99 USD, cap 1,000.00 USD).
  If it comes back PSA 10 (16,200.00 USD): above the highest cap on file (Premier, 10,000.00 USD). The 599.00 USD used is a floor; the real fee is higher.
OUTCOMES (what you keep after selling fee, grading fee and shipping)
  grade   chance  sells for  selling fee  grading fee       shipping   you keep  vs raw now
  PSA 10   55.0%  16,200.00     2,146.50  599.00 (floor)       25.00  13,429.50  +12,735.50
  PSA 9    35.0%   2,500.00       331.25  199.00 (Express)     25.00   1,944.75   +1,250.75
  PSA 8    10.0%     900.00       119.25  59.99 (Standard)     25.00     695.76       +1.76
  Expected value of grading    8,136.46 USD
  Selling raw now, after fee     694.00 USD
VERDICT: grade
WARNINGS
  - Check the comps: the 10 at 20.2 times the raw price and the 9 at 3.1 times the raw price is a wide gap. ...
```

Options that matter: `--sell-fee 0.1325` (default: eBay US rate), `--sell-fee-over 7500 0.0235` (lower rate above a threshold), `--raw-fee 0` (cash sale, or a purchase cost), `--ship 25` (per card, both ways), `--months 4` (your own lock-up figure), `--declared 1000`, `--fee 22` (your own grading fee, for a group submission or another country), `--vlow 500` (price under the lowest grade given), `--margin 0.10`.

One currency per run, the grader's: USD for PSA, CGC, BGS and TAG, JPY for ARS. The tool converts nothing and refuses a mix. For prices in another currency, pass `--currency EUR` with your own `--fee` and `--ship` in that currency; the declared-value check is then skipped. Write decimals with a dot (`1250.50`). `12,50` is refused as ambiguous.

**2. Gem rate needed**

```
python3 "<skill>/scripts/grade.py" breakeven --raw 60 --v10 140 --v9 55 --grader psa --tier value --ship 8
```

Prints the chance of a 10 at which grading equals selling raw (71.0% in this example), and a ladder of the difference at each chance from 10% to 100%.

**3. Centering**

```
python3 "<skill>/scripts/grade.py" centering --front 2.1 1.8 2.6 2.4 --back 2.9 1.6 2.3 2.2 --precision 0.1
```

Four border widths per side: left, right, top, bottom, in any unit (mm or pixels). Prints the ratios and the highest grade the published limits of PSA, CGC, BGS and TAG allow, with "on the line" notes and the range given your measuring error.

**4. Grading tiers**

```
python3 "<skill>/scripts/grade.py" tiers --grader psa --value 1500
python3 "<skill>/scripts/grade.py" tiers
```

Price per card, declared-value cap, turnaround, availability, source, check date and status (primary or third-party) for PSA, CGC, BGS, TAG and ARS (Japan). `--value` names the tier a declared value needs. Rows older than 30 days print a STALE warning.

**5. Population row to gem rate**

```
python3 "<skill>/scripts/grade.py" pop --g10 4421 --g9 650 --g8 80 --total 5177 --prev-g10 3600 --days 120 --as-of 2026-07-18
```

Gem rate, grade split, growth per month, and starting values for `--p10 --p9 --p8`.

**Exit codes**

- 0: done.
- 2: a refused input or a missing reference table, in one line that starts with `error:` (for example `error: give --grader (psa, cgc, bgs, tag, ars) or your own --fee`). A flag that is missing or badly written prints the usage, then `grade.py ev: error: ...`. Ask the user for what the line names, then run again.
- 1: an unexpected failure, in one line, with no traceback. Nothing was computed: say so.

## Method

Follow the steps in order. Do not skip to the verdict.

1. **Identify the exact version.** Use bounty. A code such as OP05-119 covers many versions (base, parallels, reprints, promos) and several languages, with very different prices. Pass the result in `--card`. The tool lists the versions on file for the code and warns on a bare code. A version slug from bounty (`op05-119-p1`) names one version, and the tool lists the others it could be confused with. The code is also found inside a pasted listing title.
2. **Get four prices, with their sample sizes.** Raw, 10, 9 and if possible 8, all for the same version, the same language and the same recent period. Sold prices only. An asking price is not a sale. Two ways to get them, and no other:
   - the user pastes sold listings or a table they already have;
   - the user opens the page in their own browser (PSA, GemRate, PriceCharting, a sold-items search they run themselves) and you read the visible numbers together, one page at a time.
   The tool never fetches these sites and you must not script them. Take the median of the recent sales and count them: pass `--n-raw`, `--n10`, `--n9`. Under 3 sales a price is an anecdote and the tool says so. Pass the date in `--as-of` and the origin in `--raw-source` and `--graded-source`. The tool warns when the date is missing or more than 30 days old, and when a source reads like asking prices.
3. **Get the gem rate of that card.** Same way: the population row for that exact version (number of 10s, 9s, 8s and the total). Run `pop`. If the user has an older reading, add `--prev-g10` and `--days` to see how fast the population grows.
4. **Correct it for the user's copy.** The population rate describes copies that people chose to send. Ask for sharp, straight-on photos of the front and the back, out of the sleeve, plus one under angled light. Then check:
   - **Centering.** Measure the four borders on each side and run `centering`. If you read the borders from a photo yourself, say it is an estimate, pass `--precision`, and ask the user to confirm with a ruler or a centering tool when the result is on the line. If centering caps the card under 10 for the chosen grader, the chance of a 10 is zero.
   - **Corners.** All four, front and back: whitening, soft tips, dings.
   - **Edges.** Whitening and chipping, most visible on dark borders and on the back.
   - **Surface.** Print lines, scratches on the foil, dents, roller marks, stains, fingerprints. Angled light shows them.
   Turn what you see into chances, and say it is a judgement:
   - a flaw visible to the naked eye: chance of a 10 between 0 and 5%, the weight goes to 9 and 8;
   - a flaw visible only under magnification or angled light: about half the population gem rate;
   - nothing found: at most the population gem rate, never more.
   The chances must add up to 100% or less. What is left is treated as a lower grade.
5. **Run `breakeven`, then `ev`.** The break-even gem rate is the number to reason with: if grading needs 71% and this copy has a visible flaw, the answer is clear without arguing about the exact chance.
6. **Present the answer in this order.**
   - the version, and the versions it could be confused with;
   - the inputs, each with its source, sample size and date, and which ones are defaults;
   - the declared-value check: the tier the card really needs;
   - the outcome table, the expected value, the difference with selling raw;
   - the verdict, with the break-even gem rate, the margin of safety, the lock-up time and the stress test;
   - the warnings the tool printed, and "verify the fee on the grader's own page before submitting".

## What to say plainly

- **Most cards do not clear the fee.** PSA's cheapest tier on file is 31.99 USD with a 15-card minimum and a membership, 39.99 USD without. Add shipping both ways and a selling fee of about 13%. A card must gain far more than the fee, and only when it comes back a 10. A third-party guide written by a grading pre-screen vendor puts the floor near 80 to 100 USD raw. Run the numbers instead of using a floor.
- **A 9 is often the losing outcome.** Where a 9 sells at or under the raw price, every miss loses the fee, the shipping and months of waiting.
- **A 10 is common on modern cards.** Gem rates of 85% to 90% were reported for modern English manga rares in July 2026 (GemRate figures quoted by a vendor guide). When most copies reach a 10, the 10 is not scarce.
- **A population that grows fast compresses the premium.** Reported example: the Dodgers Luffy promo, PSA 10 at 3,500 USD in July 2025 and 990 USD in October 2025, with 10,340 copies graded PSA 10 and an 84% gem rate (Sports Illustrated collectibles, read as a search snippet). The graded prices you enter are today's. You sell in four months.
- **The lock-up is a cost.** No interest is charged here, but the money and the card are away while a reprint or a new set can move the price.
- **What the user paid does not matter** for this decision. Compare what grading leaves with what selling raw leaves today.
- **Only the grader grades.** Never promise a grade. Say "the centering allows a 10", never "this is a 10".

Print-quality notes for this game, from a vendor guide dated 2026-08-15 (third-party): OP-01 centering is often poor; OP-01 to OP-05 show more centering variation; 2022 and 2023 sets show more print lines; foil micro-scratches are common on manga rares and alt arts; black-border alt arts show edge whitening.

## How the verdict is reached

- band = 10% of what the raw sale leaves (change with `--margin`);
- **grade**: the difference is at least the band, and the chance of a 10 is at least 10 points above break-even;
- **sell raw**: the difference is negative by at least the band, or even a certain 10 leaves less than selling raw;
- **too close to call**: anything else. A tie goes to selling raw, which is certain and immediate.

Grading fee model: each outcome is billed at the cheapest tier whose cap covers that outcome's value, never below the tier needed for the declared value (default: the raw price). `--no-upcharge` turns this off. Above the highest cap on file the fee shown is a floor.

Buying a raw card in order to grade it: pass the full landed cost from bounty-net as `--raw` with `--raw-fee 0`. The verdict then reads "grade" (the purchase clears) or "sell raw" (do not buy for grading).

## Reference tables

- `<skill>/references/graders.json`: tiers of PSA, CGC, BGS, TAG and ARS, checked 2026-12-21. Each row has a source URL, a check date and a status. CGC rows and four TAG rows were read on the grader's own page. PSA and BGS rows are third-party because their sites refuse scripted reads, and the ARS row is third-party too. Known conflicts are kept as notes (PSA Express price, PSA Value turnaround, BGS availability and caps).
- `<skill>/references/centering.json`: published centering limits per grade, checked 2026-12-21. CGC read on its own page. PSA, BGS and TAG from third-party pages that report the grader's page. PSA and CGC rows adapted from Jakeschincariol/card-skill, MIT.

Both files are meant to be edited. After reading a grader's page, change the price, set `checked` to that day and `status` to `primary`.

## Never

- Never promise a grade, a price or a profit. Say "estimate", "break-even", "chance".
- Never run the numbers on a bare card code. Name the version and the language first.
- Never call an asking price a sale, and never mix versions or languages between the raw price and the graded prices.
- Never fetch or script PSA, GemRate, PriceCharting, eBay, TCGplayer, Cardmarket or Mercari pages. The user opens the page, or pastes the numbers.
- Never drive eBay pages.
- Never submit, pay, list or sell anything. The tool computes. The user acts, after saying yes.
- Never suggest opening packs to find a copy worth grading, and never suggest credit to pay for a submission.
- Never say a card is authentic. A card that is not genuine does not get a grade: run bounty-check first on anything bought online.
- Never hide a stale or third-party figure. Repeat the tool's warnings.

## Handing over to the other skills

Each skill named here sits next to this one, in the same skills folder. Its tools are at `<skill>/../<skill name>/scripts/`. If that folder is missing, say that the skill is not installed.

- **bounty**: settle the exact version before anything else, then the raw price per market, with its kind and date. It also calls this skill for the "grade or sell raw" line of a deal check.
- **bounty-japan**: Japanese-version cards, prices in Japan, and ARS as a grader for residents of Japan.
- **bounty-net**: the exact net of a sale (venue fee, payment fee, shipping, duty) and the landed cost of a raw card bought to grade.
- **bounty-check**: risk signs on a card or a slab before paying for grading or for a graded copy.

Data: Bountypedia card index (bountypedia.com) and the public sources named above.

Unofficial fan project. ONE PIECE CARD GAME is the property of its owners. This skill is not affiliated with Bandai, PSA, CGC, Beckett, TAG, ARS, eBay or any service named here. Not financial advice. Cards can lose value, and many do.
