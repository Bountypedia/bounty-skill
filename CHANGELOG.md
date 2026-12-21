# Changelog

Dates are the dates of the data and of the checks. The newest entry is first.

## 2026-12-21, local prototype (not published)

- `bounty`: one skill for the three actions. Find the card (`cardid.py`), find the real price (`prices.py`, then the sold-listing searches of `links.py` and its `comps` calculator), find the cheapest listing (`links.py`).
- The links follow the language of the card: Japanese marketplaces for a Japanese card, TCGplayer for an English card.
- The card list ships inside the `bounty` skill (13,822 cards, generated 2026-12-21). The card tools say so when it is more than 30 days old.
- `bounty-japan`, `bounty-net`, `bounty-grade`, `bounty-check`: one tool each.
- Planned, one a week after launch: `bounty-sell`, `bounty-sealed`, `bounty-promo`, `bounty-audit`.
