# A worked example

Reference notes of the bounty-audit skill. Read this file when you print the report for the first time. `SKILL.md` comes first.

The file is made up: `binder.csv` in the user's folder, four lines. The user sent it with "I'm in the US", and gave no shipping cost, no app value and no rule of their own. Nothing in a report is taken from this example: every line comes from the tools, run on the user's own file.

```
code,version,language,graded,condition,quantity
OP06-118,alternate art of OP-06,English,raw,near mint,1
OP06-119,base,English,raw,near mint,3
OP09-004,,Japanese,raw,near mint,1
OP09-118,alternate art of OP-09,English,PSA 10,,1
```

Every price, page and fee below is the real output of these commands, run on 2026-12-21 from the user's folder (`<skill>` is the folder of `SKILL.md`). The column `version` of lines 1 and 4 names a set, so it gives `--set` and `--art "alternate art"`. Line 3 names no version and no set: no flag is made up for it. The column `graded` gives `--raw` or `--grade "PSA 10"`. Every line was run before any question.

```bash
python3 "<skill>/../bounty/scripts/bounty.py" card OP06-118 --set OP-06 --art "alternate art" --lang en --raw --condition "near mint" --country US
python3 "<skill>/../bounty/scripts/bounty.py" card OP06-119 --art base --lang en --raw --condition "near mint" --country US
python3 "<skill>/../bounty/scripts/bounty.py" card OP09-004 --lang jp --raw --condition "near mint" --country US
python3 "<skill>/../bounty/scripts/bounty.py" card OP09-118 --set OP-09 --art "alternate art" --lang en --grade "PSA 10" --country US
python3 "<skill>/../bounty-net/scripts/costs.py" net --venue tcgplayer --price 3.88
python3 "<skill>/../bounty-grade/scripts/grade.py" tiers --grader psa
```

```
COLLECTION AUDIT                                                    2026-12-21
FILE        binder.csv, 4 lines read
SETTLED     0 settled, 3 assumed (listed), 1 not settled (listed, not valued)

LINES       line 1: OP06-118 Roronoa Zoro, alternate art, OP-06, English, raw, near mint, x1 [ASSUMED: the printing is named by the user's words, no picture was compared] | 59.73 USD   TCGplayer market price = recent sales average, printing "Alternate Art" of OP06, data 2026-12-20 | 67.54 EUR   Cardmarket trend (avg7 69.98 EUR, avg30 76.60 EUR), printing 2 of 3 paired by rank, data 2026-12-21, for reference
            line 2: OP06-119 Sanji, base, OP-06, English, raw, near mint, x3 [ASSUMED: the printing is named by the user's words, no picture was compared] | 3.88 USD   TCGplayer market price = recent sales average, printing "base" of OP06, data 2026-12-20, x3 = 11.64 USD | 2.60 EUR   Cardmarket trend (avg7 2.46 EUR, avg30 2.85 EUR), printing 1 of 2 paired by rank, data 2026-12-21, for reference, x3 = 7.80 EUR
            line 3: OP09-004 Shanks, Japanese, raw, near mint, x1 [not settled] | not settled: the rows of a Japanese card are shown once its set is known
            line 4: OP09-118 Gol.D.Roger, alternate art, OP-09, English, PSA 10, x1 [ASSUMED: the printing is named by the user's words, no picture was compared] | no data: the price files hold raw cards only
VALUE       exact versions only, one line per market, never added together
  US        71.37 USD  TCGplayer market price = recent sales average, 2 lines   data 2026-12-20
  EU        75.34 EUR  Cardmarket trend, 2 lines, for reference                data 2026-12-21
  NOT PRICED  2 lines: line 3 not settled, line 4 needs sold prices (graded card)

CONCENTRATION
  Top 1 84% | top 5 100% | top 10 100% of the valued total on TCGplayer
  By character: Roronoa Zoro 84%, Sanji 16% | by language: 100% English | raw 100%

SELL CANDIDATES    line 2: OP06-119 Sanji, base, x3 | a single sale at 3.88 USD on TCGplayer keeps 3.06 USD after 0.82 USD of fees, shipping not counted: a lot or keep
GRADE CANDIDATES   line 1: OP06-118 Roronoa Zoro, alternate art | price 59.73 USD | break-even: bounty-grade. PSA value tier 39.99 USD, declared value up to 500.00 USD, 75 to 85 business days, third-party, checked 2026-12-21
RISKS              value resting on assumed lines: 71.37 USD, 100% of the US total
                   line 4 never priced: open the sold-listing links of bounty.py for OP09-118 PSA 10
                   line 4 is a slab whose cert was not looked up and compared with the item: bounty-check
NOT SETTLED        line 3: "OP09-004,,Japanese,raw,near mint,1" | pages to compare: https://bountypedia.com/en/one-piece/modern/optcg/op-09/op09-004/ ; https://bountypedia.com/en/one-piece/modern/optcg/op-09/op09-004-p1/ ; https://bountypedia.com/en/one-piece/modern/optcg/op-09/op09-004-p2/ ; https://bountypedia.com/en/one-piece/modern/optcg/op-09/op09-004-p3/ ; https://bountypedia.com/en/one-piece/modern/optcg/prb-02/op09-004-r1/ ; https://bountypedia.com/en/one-piece/modern/optcg/op-13/op09-004-p5/ ; https://bountypedia.com/en/one-piece/modern/optcg/op-13/op09-004-p6/ ; https://bountypedia.com/en/one-piece/modern/optcg/championship/op09-004-p4/ ; https://bountypedia.com/en/one-piece/modern/optcg/anniversary-sets/op09-004-p7/ | Which page shows your copy?
NEXT               Tell me which page shows your OP09-004, and compare your OP06-118 with its three OP-06 pages.
SOURCES            tcgcsv.com (TCGplayer data), file of 2026-12-20 ; Cardmarket price guide file of 2026-12-21 ; bounty-net fee table checked 2026-12-21 ; bounty-grade tiers checked 2026-12-21
Card list of 2026-12-21. Estimate from public data, not financial advice. A total is the sum of reference prices, not what a sale of everything would pay: fees, postage and time are not deducted. Nothing was bought, sold or listed.
```

How the report was filled:

- LINES: the label and the price lines of part 2 of each block of `bounty.py card`, each copied whole, with its avg7, avg30 and `paired by rank`; for a quantity above 1 the amount of the line (price times quantity) follows. The EU amounts keep `for reference`, because the user is in the United States.
- SETTLED: the bin follows the label alone. Lines 1, 2 and 4 carry `[ASSUMED: ...]`. Line 4 has no price, because a slab is not in the price files: it stays in the assumed bin and goes under NOT PRICED. Line 3 is `[not settled]`.
- VALUE: 59.73 + 3 x 3.88 = 71.37 USD, and 67.54 + 3 x 2.60 = 75.34 EUR, added with Python's `decimal` module.
- CONCENTRATION: 59.73 / 71.37 is 83.7%, printed in whole percent. The names come from line 1 of each block.
- SELL CANDIDATES: `costs.py net` at the TCGplayer market price, without `--shipping-cost`, because the user gave no shipping cost: the line says `shipping not counted`.
- GRADE CANDIDATES: line 1 is above about 50 USD. The tier line is copied from `grade.py tiers --grader psa`.
- NOT SETTLED: line 3 names a Japanese card with no set and no art; `bounty.py` prints no price for it and lists the pages to compare.
- NEXT: the one message of the round. The country came with the file and the column `graded` says raw or graded, so the pages are all that is asked.
- No file was written: the user did not ask for one. Asked, the files go next to `binder.csv`, and the reply names their full paths.
