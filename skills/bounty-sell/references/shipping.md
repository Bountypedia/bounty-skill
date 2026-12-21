# The shipping plan

Reference notes of the bounty-sell skill. Read this file when the card is in the user's hands and the SHIPPING line of the block has to be written. `SKILL.md` comes first.

## Bands by value

The value is the list price of the plan. With no list price yet, SHIPPING is `no reference yet`, except for a slab, which takes the last band whatever its price.

The bands are defaults of this skill, not market facts: move them to match the rules of the venue. The user reads those rules on the venue before the method is chosen. `costs.py tables` (lines checked 2026-12-21) names tracking required above some order values among what its TCGplayer and Cardmarket fees leave out.

| Value of the card | Packing | Sending |
| --- | --- | --- |
| Under about 20 USD | Sleeve, toploader or semi-rigid holder closed with removable tape, cardboard on both sides, plain envelope | Letter post where the venue allows it. The user carries the loss if it does not arrive. |
| 20 to 100 USD | Sleeve and holder as above, in a sealed bag, in a padded mailer | Tracked. |
| 100 to 500 USD | Sleeve and holder as above, in a sealed bag, between two stiff boards, in a rigid mailer or a small box | Tracked with signature, insured for the sale price. |
| Above 500 USD, and every slab | Slab or holder in a sleeve and bubble wrap, box inside a box, nothing loose | Tracked with signature, insured for the full value. Photo or video of the card and of the packing. The authentication or escrow service of the venue when it has one. |

A list price in another currency is converted first, with the dated ECB rate that bounty-net prints. `<skill>` is the folder of `SKILL.md`:

```bash
python3 "<skill>/../bounty-net/scripts/costs.py" fx --from GBP --to USD --amount 85
```

Run `costs.py fx` for every conversion, on the list price of the plan, and copy its line; never copy the example below. Real output on 2026-12-21, for a list price of 85.00 GBP: `85.00 GBP = 108.77 USD`, at the ECB euro reference rate of 2026-12-18 (`1 GBP = 1.27964805 USD`). That amount falls in the band of 100 to 500 USD.

## For every parcel

- Ship only after the payment has cleared on the venue, and only to the address on the order.
- Keep the proof of posting.
- Never write a lower value on a customs form.
- The user buys the postage.
