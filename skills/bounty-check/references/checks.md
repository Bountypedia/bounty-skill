# In-hand checks for ONE PIECE CARD GAME cards, slabs and sealed product

Checked: 2026-12-21. Unofficial. These checks find risk signs. They do not prove that an item is real: only the grading company or the publisher can say that. Each point names who reported it. Where no source was read, the point says so.

File format, for the tool: one section per `## [key] Title` heading, one check per numbered or dashed line. `fakecheck.py card-checks` prints the sections `start`, `card`, `foil` and `never` by default, `slab` with `--slab`, `sealed` with `--sealed`.

## [start] Before you start

- Identify the exact version first (bounty): language, base or parallel, reprint or not. A check against the wrong version gives a wrong answer.
- Get a reference card: a common from the same set and the same language that you pulled yourself or bought from a shop. Most checks below are comparisons with that card. PSA's buyer advice, as read by Samurai Sword Tokyo (2026-09-30), is to compare against verified examples.
- Use daylight or a neutral lamp, a phone with a macro mode or a 10x to 30x loupe, and a phone light.
- No single check decides. Count the differences. Two or more clear differences from a genuine card of the same set is a high risk level.
- Do the checks inside the return window, and photograph every difference before you open a claim.

## [card] Single card in hand

1. Print quality. Lines are crisp, with no blur and no visible pixels. Colours are balanced, not neon and not washed out. Reported by: Cherry Collectables (2025-11-19). PSA's 2025 report, as read by Samurai Sword Tokyo: counterfeits "often appear blurry under magnification because they originate from scans, not original print files".
2. Rosette pattern under magnification. Offset printing builds colour areas from small dots in a regular pattern, and prints black text and line work as solid ink with clean edges. A copy made from a scan tends to show text broken into colour dots, fuzzy edges, or a dot pattern unlike your reference card. Compare the same spot on both cards. Basis: how offset printing and scans work. No ONE PIECE CARD GAME source was read for this point.
3. Font and spacing of the code and the copyright line. Look at the bottom of the card: card code, rarity mark, copyright line. Compare letter shapes, weight, spacing and position with the reference card. Reported by: CGC (2024-08-08), on copies of OP05-119: text larger and bolder, copyright text in the bottom right corner less sharp. Cherry Collectables: fonts too thin or too bold, misaligned icons, borders thicker on one side.
4. The small stamp. Reported by: CGC (2024-08-08), for the OP05-119 alternate art: the genuine card has a small, nearly transparent "One Piece Card Game" stamp in the bottom left corner near the colour symbol; on the copy it was printed harshly and was not transparent. CGC describes it for that card. Look for the same mark on your reference card and compare.
5. Card stock and thickness. Stack the card with reference cards and compare thickness, stiffness and the look of the edge. Reported by: Cherry Collectables: genuine cards feel firm and spring back, copies can feel thin, plasticky, too glossy or soft. A SNKRDUNK guide (2025-08-08, search summary, address not recorded) reports copies that are thicker. The direction varies, so look for a difference, not for "thicker" or "thinner". PSA's 2025 report, as read by Samurai Sword Tokyo: "Fiber structure and lamination layers differ."
6. Back of the card. Compare the backs side by side in daylight. Reported by: CGC (2024-08-08): the back of the copy was duller and more purple, the genuine back a strong blue. Print runs differ slightly, so look for a clear difference, not a shade.
7. Light test. Hold a phone light behind the card and behind the reference card. Compare how much light passes and its colour. This is only a comparison: language and print run can change the result. Basis: common collector method. No ONE PIECE CARD GAME source was read. A SNKRDUNK guide (search summary) reports an infrared check where a real card shows white and a copy shows black; it needs an infrared camera and was not verified.
8. Size and cut. Same height and width as the reference card, same corner radius, clean edges. Basis: comparison logic. PSA's notes on altered (trimmed) genuine cards, as read by Samurai Sword Tokyo: "Even fractions of a millimeter matter."
9. Comparison with a known genuine common from the same set. Put both cards side by side, front, back and edge, and repeat checks 1 to 8 as comparisons. This is the check that carries the most weight.

## [foil] Parallel, alternate art and other foil cards

1. Foil pattern. Tilt the card under one light. The pattern and the way it reflects must match a genuine copy of the same version: the scans on a grader's cert page, or the picture on the card's page. Reported by: PSA's 2025 report, as read by Samurai Sword Tokyo: "Authentic foil uses specific layering and reflectivity patterns."
2. Texture. Many high-rarity parallels have a raised texture that you can see at an angle and feel. Reported by: CGC (2024-08-08), on OP05-119: the texture on the art of the copy was more uniform. A flat, glossy surface where the genuine version is textured is a strong risk sign. The index does not record which versions are textured: check against a genuine copy or a grader's scan.
3. Art detail. Reported by: CGC (2024-08-08), on OP05-119: details were less defined on the copy, most visibly in the portrait and the background sketches.
4. Above the amount you can afford to lose, do not rely on photos. Ask a card shop to look at the card, or buy a graded copy and verify the cert with `fakecheck.py slab`.

## [slab] Graded slab in hand

1. Cert check first. Run `fakecheck.py slab --grader <grader> --cert <number>`, open the address in your own browser and compare the record with the slab. A record that exists is not enough: fake labels are reported to reuse the cert number of a real graded card (Dexerto, search summary).
2. Label. Font, spacing, hologram and layout match the grader's label for that period; the label sits level. Reported by: PreGradeCards guide (2026-10-21).
3. Card seating. The card sits centred and flush in the holder. Reported by: PreGradeCards guide (2026-10-21), for SGC holders.
4. Case edges. Look for cracks, glue, uneven seams or white stress marks along the weld. Basis: common collector advice. No source was read.
5. The card inside. Do the card and foil checks on what is visible through the case: print, font, stamp, foil pattern.
6. Scans. If the grader's record shows scans, the centering, print marks and foil pattern must be those of the card in your slab.

## [sealed] Sealed box or packs

1. Know the product. English boxes are sold shrink-wrapped. Japanese ONE PIECE CARD GAME boxes are reported to be distributed without shrink wrap (SNKRDUNK help page, search summary on 2026-12-21, page not opened). Judge a Japanese box on the box and its flaps.
2. Flaps and glue. Flaps sit flush and the glue follows its original line. Reported for Pokemon boxes by a retailer guide (Delightful TCG, search summary); not confirmed for ONE PIECE CARD GAME boxes.
3. Wrap on English boxes. Compare seams and wrap with a box bought from a shop. Re-shrink-wrapped boxes are documented in Japan for Pokemon (Automaton, search result) and are described as hard to tell from outside, so a clean wrap proves little.
4. Contents. Contents that move more than in a full box can mean packs were removed. Reported for Pokemon boxes (search summary); not confirmed for ONE PIECE CARD GAME boxes.
5. Loose packs cannot be checked. They come from an opened box, and packs can be weighed: "heavy pack" listings are reported on Yahoo Auctions Japan (Shonen TCG, 2026-08-24). Pay the price of a pack with no hit, or do not buy.
6. If you suspect a reseal, do not open the box. An opened box is hard to return and proves nothing to the platform. Photograph all six sides and the flaps, then open a claim.
7. One buyer review reports a Japanese OP-09 box that was opened and resealed (Best Buy marketplace, search summary). Buy sealed product from a seller whose supply you can trace: a shop, a distributor, or a receipt.

## [never] What not to do

- Do not tear, cut, bend hard, wet or burn a card to test it. The test destroys a card that may be genuine.
- Do not open a sealed product to check it when you suspect a reseal.
- Do not verify a slab through a link or a QR code that the seller sent. Type the grader's address yourself. Reported by: PreGradeCards guide (2026-10-21).
- Do not read a passed check as proof. A clean result means no risk signs were found.
- Do not resell a card you believe is a copy. Open a claim with the photos of the differences. Bandai's rules of 2026-07-10 forbid selling cards copied from its designs. PSA does not keep counterfeits that are submitted, so the seller or the marketplace is where to turn (PSA's 2025 report, as read by Samurai Sword Tokyo).

## [sources] Sources

- CGC, "Counterfeit Card Alert: Monkey D. Luffy Alternate Art Manga Rare", 2024-08-08. https://www.cgcgrading.com/news/articles/counterfeit-card-alert-monkey-d-luffy-alternate-art-manga-rare-2qakR3R3XEyNTo6PynNXRm/ (read 2026-12-21)
- Cherry Collectables, "How To Spot Fake One Piece Cards", 2025-11-19. https://www.cherrycollectables.com.au/blogs/cherry/how-to-spot-fake-one-piece-cards (read 2026-12-21)
- Samurai Sword Tokyo, "Fake Pokemon Cards 2026: What PSA's 2025 Fraud Report Confirms", 2026-09-30. https://samuraiswordtokyo.com/blogs/news/psa-2025-fraud-report-fake-pokemon-cards (read 2026-12-21; a retailer's reading of PSA's report, the report itself was not read)
- PreGradeCards, "Verify a graded card: cert lookup for all companies (2026)", 2026-10-21. https://pregradecards.com/blog/verify-graded-card-cert-lookup-all-companies-2026 (read 2026-12-21; the author sells grading pre-screens)
- Bandai, "[Important] Beware of Fraudulent ONE PIECE CARD GAME-related Products", 2024-07-19. https://en.onepiece-cardgame.com/topics/009.php (read 2026-12-21). Bandai advises checking a product against the official site before buying and gives no method to tell a copy from a genuine card.
- Bandai, "Regulations Regarding the Protection of Intellectual Property Associated with ONE PIECE Card Game", 2026-07-10. https://en.onepiece-cardgame.com/news/02_382.html (read 2026-12-21)
- Shonen TCG, "OP-17 JP vs EN price gap check", 2026-08-24. https://www.shonentcg.com/blog/op-17-jp-vs-en-price-gap-check (read 2026-12-21)
- Dexerto, on custom PSA labels and cases sold online. https://www.dexerto.com/pokemon/pokemon-collectors-fear-fake-psa-slabs-after-aliexpress-sells-custom-labels-and-cases-for-any-card-3427092/ (search summary only)
- Best Buy marketplace, buyer review of a Japanese OP-09 box. https://www.bestbuy.com/product/bandai-japanese-op-09-booster-box-one-piece-tcg-four-emperors/CXFK3CWQXW/sku/12209163/reviews (search summary only)
- Automaton, "Re-shrink-wrapped Pokemon TCG boxes are now a thing in Japan". https://automaton-media.com/en/?p=53629 (search result only, about Pokemon)
- Delightful TCG, "How to tell if a Pokemon booster box has been resealed". https://delightfultcg.com/blogs/articles/how-to-tell-if-a-pokemon-booster-box-has-been-resealed (search summary only, about Pokemon)
- SNKRDUNK Help Center, Trading Cards Quality Guideline. https://docs.channel.io/snkrdunk-faqs/en/articles/Trading-Cards-Quality-Guideline-34b79539 (search summary only; the page returned 404 when opened on 2026-12-21)
- SNKRDUNK guide on fake One Piece cards, 2025-08-08 (search summary only; address not recorded).
