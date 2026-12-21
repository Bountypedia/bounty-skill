"""Offline tests for skills/bounty-net/scripts/costs.py.

Run from the repository root:
    python -m unittest discover -s tests -p "test_cost.py" -v

No network: the only network door of the tool (http_get) is replaced by a
function that serves tests/fixtures/cost/eurofxref-daily.xml, a real ECB file
fetched on 2026-12-21 (rates dated 2026-12-18).
"""

import contextlib
import datetime
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
from decimal import Decimal as D
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "bounty-net" / "scripts" / "costs.py"
FEES = ROOT / "skills" / "bounty-net" / "references" / "fees.json"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "cost"
TODAY = "2026-12-21"

sys.dont_write_bytecode = True  # keep the skill folder free of __pycache__
spec = importlib.util.spec_from_file_location("bounty_costs", str(SCRIPT))
costs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(costs)


def fixture_http_get(url, cache_name, ttl_hours, offline=False, min_interval=1.0, validate=None):
    assert url == costs.ECB_URL, "unexpected URL in tests: %s" % url
    return (FIXTURES / "eurofxref-daily.xml").read_bytes(), {"from_cache": True, "age_hours": 0.0}


def no_network(*args, **kwargs):
    raise AssertionError("this command must not use the network")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bounty-net-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"BOUNTY_CACHE": self.tmp})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("BOUNTY_FEES", "BOUNTY_TODAY"):
            os.environ.pop(name, None)
        self.fees = costs.load_fees(str(FEES))

    def run_cli(self, *argv, **kw):
        """Run the CLI. Returns (exit code, stdout, stderr)."""
        http = kw.get("http", no_network)
        args = list(argv)
        if "--today" not in args:
            args += ["--today", kw.get("today", TODAY)]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(costs, "http_get", http):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = costs.main(args)
        return code, out.getvalue(), err.getvalue()

    def run_json(self, *argv, **kw):
        code, out, err = self.run_cli(*(list(argv) + ["--json"]), **kw)
        return code, json.loads(out)

    def sale(self, venue_id, price, **kw):
        _vid, venue = costs.resolve_venue(self.fees, venue_id, kw.pop("currency", None), kw.get("fee_rate"))
        return venue, costs.compute_sale(venue, D(str(price)), **kw)

    def fee(self, sale, line_id):
        return [l for l in sale["fee_lines"] if l["id"] == line_id][0]["amount"]


class FeeTablesFile(Base):
    def test_every_entry_has_source_date_and_status(self):
        entries = list(costs.walk_checked({k: self.fees[k] for k in ("venues", "proxies", "import", "fx")}))
        self.assertGreaterEqual(len(entries), 30)
        for trail, entry in entries:
            self.assertTrue(str(entry["source"]).startswith("https://"), trail)
            datetime.date.fromisoformat(entry["checked"])
            self.assertIn(entry["status"], ("primary", "third-party, verify"), trail)
            self.assertTrue(entry.get("rule"), trail)

    def test_every_fee_line_is_a_sourced_entry(self):
        for group in ("venues", "proxies"):
            for key, item in self.fees[group].items():
                for line in item["fees"]:
                    for field in ("source", "checked", "status", "rule", "label", "kind"):
                        self.assertIn(field, line, "%s/%s" % (key, line.get("id")))

    def test_unknown_numbers_are_null_and_flagged(self):
        flagged = []
        for trail, entry in costs.walk_checked(self.fees["venues"]):
            has_number = any(entry.get(k) is not None for k in ("rate", "amount", "tiers", "bands"))
            if not has_number:
                self.assertEqual(entry.get("ask"), "unknown, ask the user", trail)
                flagged.append(trail)
        joined = " ".join(flagged)
        self.assertIn("ebay-uk", joined)
        self.assertIn("snkrdunk", joined)
        self.assertIn("whatnot", joined)

    def test_all_venues_of_the_brief_are_present(self):
        self.assertEqual(
            set(self.fees["venues"]),
            {"ebay-us", "ebay-uk", "tcgplayer", "cardmarket", "whatnot", "mercari-jp", "snkrdunk", "local"})
        self.assertEqual(self.fees["venues"]["local"]["fees"], [])

    def test_file_is_ascii_and_dated(self):
        FEES.read_bytes().decode("ascii")
        self.assertEqual(self.fees["compiled"], "2026-12-21")
        self.assertEqual(self.fees["stale_after_days"], 30)


class FeeArithmetic(Base):
    """Each expected number below was computed by hand from the rule text."""

    def test_ebay_us_1250(self):
        # 1250 * 13.25% = 165.625 -> 165.63 ; + 0.40 per order = 166.03 ; keep 1083.97
        _v, s = self.sale("ebay-us", 1250)
        self.assertEqual(self.fee(s, "final_value_fee"), D("165.63"))
        self.assertEqual(self.fee(s, "per_order_fee"), D("0.40"))
        self.assertEqual(s["total_fees"], D("166.03"))
        self.assertEqual(costs.net_of(s), D("1083.97"))

    def test_ebay_us_matches_reference_pack_example(self):
        # card-skill example: 1077.81 sold on eBay -> fees 143.21, net 934.60
        _v, s = self.sale("ebay-us", "1077.81")
        self.assertEqual(s["total_fees"], D("143.21"))
        self.assertEqual(costs.net_of(s), D("934.60"))

    def test_ebay_us_second_tier_above_7500(self):
        # 7500 * 13.25% = 993.75 ; 1500 * 2.35% = 35.25 ; total 1029.00 ; + 0.40
        _v, s = self.sale("ebay-us", 9000)
        self.assertEqual(self.fee(s, "final_value_fee"), D("1029.00"))
        self.assertEqual(s["total_fees"], D("1029.40"))

    def test_ebay_us_small_order_and_shipping_in_the_base(self):
        # 8 + 1 shipping = 9 <= 10 -> 0.30 ; 9 * 13.25% = 1.1925 -> 1.19 ; keep 9 - 1.49 = 7.51
        _v, s = self.sale("ebay-us", 8, shipping_charged=D("1"))
        self.assertEqual(self.fee(s, "per_order_fee"), D("0.30"))
        self.assertEqual(self.fee(s, "final_value_fee"), D("1.19"))
        self.assertEqual(costs.net_of(s), D("7.51"))

    def test_ebay_us_buyer_tax_raises_the_fee(self):
        # base 1250 * 1.08 = 1350 ; 13.25% = 178.875 -> 178.88 ; + 0.40 = 179.28
        _v, s = self.sale("ebay-us", 1250, buyer_tax_rate=D("0.08"))
        self.assertEqual(s["total_fees"], D("179.28"))
        self.assertEqual(costs.net_of(s), D("1070.72"))

    def test_ebay_alias(self):
        vid, _venue = costs.resolve_venue(self.fees, "eBay")
        self.assertEqual(vid, "ebay-us")

    def test_tcgplayer_cap_applies(self):
        # 1250 * 10.75% = 134.375 -> capped 75 ; 1250 * 2.5% + 0.30 = 31.55 ; total 106.55
        _v, s = self.sale("tcgplayer", 1250)
        self.assertEqual(self.fee(s, "marketplace_commission"), D("75.00"))
        self.assertEqual(self.fee(s, "payment_processing"), D("31.55"))
        self.assertEqual(costs.net_of(s), D("1143.45"))

    def test_tcgplayer_below_cap_with_shipping(self):
        # 100 * 10.75% = 10.75 ; (100 + 5) * 2.5% + 0.30 = 2.925 -> 2.93 ; keep 105 - 13.68 = 91.32
        _v, s = self.sale("tcgplayer", 100, shipping_charged=D("5"))
        self.assertEqual(self.fee(s, "marketplace_commission"), D("10.75"))
        self.assertEqual(self.fee(s, "payment_processing"), D("2.93"))
        self.assertEqual(costs.net_of(s), D("91.32"))

    def test_tcgplayer_matches_reference_pack_example(self):
        # card-skill example: 1077.81 on TCGplayer -> fees 102.25
        _v, s = self.sale("tcgplayer", "1077.81")
        self.assertEqual(s["total_fees"], D("102.25"))

    def test_cardmarket(self):
        # 200 EUR * 5% = 10.00 ; keep 190.00
        venue, s = self.sale("cardmarket", 200)
        self.assertEqual(venue["currency"], "EUR")
        self.assertEqual(s["total_fees"], D("10.00"))
        self.assertEqual(costs.net_of(s), D("190.00"))

    def test_whatnot_uses_top_of_range_and_says_so(self):
        # commission unknown: top of range 8% -> 24.00 ; 300 * 2.9% + 0.30 = 9.00 ; keep 267.00
        _v, s = self.sale("whatnot", 300)
        self.assertEqual(self.fee(s, "commission"), D("24.00"))
        self.assertEqual(self.fee(s, "payment_processing"), D("9.00"))
        self.assertEqual(costs.net_of(s), D("267.00"))
        line = [l for l in s["fee_lines"] if l["id"] == "commission"][0]
        self.assertIn("top end of the published range", line["rule"])
        code, data = self.run_json("net", "--price", "300", "--venue", "whatnot")
        self.assertEqual(code, 0)
        self.assertEqual(data["net"], "267.00")
        self.assertEqual(data["net_if_lowest_rate"], "282.00")  # 3% -> 9.00 + 9.00
        self.assertTrue(any("real rate is not known" in a for a in data["assumptions"]))

    def test_whatnot_with_user_rate(self):
        # 5% -> 15.00 + 9.00 = 24.00
        _v, s = self.sale("whatnot", 300, fee_rate=D("0.05"))
        self.assertEqual(s["total_fees"], D("24.00"))
        self.assertEqual([l for l in s["fee_lines"] if l["id"] == "commission"][0]["status"], "user-supplied")

    def test_mercari_jp_rounds_down_in_yen(self):
        # 12345 * 10% = 1234.5 -> 1234 (rounded down) ; keep 11111
        venue, s = self.sale("mercari-jp", 12345)
        self.assertEqual(venue["currency"], "JPY")
        self.assertEqual(s["total_fees"], D("1234"))
        self.assertEqual(costs.net_of(s), D("11111"))
        # withdrawal fee only on request: 200 JPY
        _v, s2 = self.sale("mercari-jp", 12345, include_payout=True)
        self.assertEqual(s2["total_fees"], D("1434"))

    def test_snkrdunk_fee_is_unknown_and_asked(self):
        with self.assertRaises(costs.MissingInput) as ctx:
            self.sale("snkrdunk", 30000)
        self.assertIn("unknown, ask the user", str(ctx.exception))
        code, out, err = self.run_cli("net", "--price", "30000", "--venue", "snkrdunk")
        self.assertEqual(code, 2)
        self.assertIn("--fee-rate", err)
        # with the user's rate: 30000 * 9.5% = 2850 ; keep 27150
        _v, s = self.sale("snkrdunk", 30000, fee_rate=D("0.095"))
        self.assertEqual(costs.net_of(s), D("27150"))

    def test_ebay_uk_rate_is_unknown_and_asked(self):
        code, data = self.run_json("net", "--price", "100", "--venue", "ebay-uk")
        self.assertEqual(code, 2)
        self.assertEqual(data["error"], "missing_input")
        # with the user's rate: 100 * 12.9% = 12.90 ; + 0.40 = 13.30
        _v, s = self.sale("ebay-uk", 100, fee_rate=D("0.129"))
        self.assertEqual(s["total_fees"], D("13.30"))
        self.assertEqual(s["currency"], "GBP")

    def test_local_cash_has_no_fee(self):
        venue, s = self.sale("local", 50, currency="MYR")
        self.assertEqual(venue["currency"], "MYR")
        self.assertEqual(s["fee_lines"], [])
        self.assertEqual(costs.net_of(s), D("50"))

    def test_custom_venue_needs_a_rate(self):
        code, _out, err = self.run_cli("net", "--price", "100", "--venue", "custom", "--currency", "GBP")
        self.assertEqual(code, 2)
        self.assertIn("--fee-rate", err)
        code, data = self.run_json("net", "--price", "100", "--venue", "custom", "--currency", "GBP",
                                   "--fee-rate", "0.1", "--fee-fixed", "0.5")
        self.assertEqual(code, 0)
        self.assertEqual(data["net"], "89.50")

    def test_net_with_costs_and_buy_price(self):
        # keep 1250 - 166.03 - 6 = 1077.97 ; profit 317.97 ; break-even (760 + 6 + 0.40) / 0.8675 = 883.46
        code, data = self.run_json("net", "--price", "1250", "--venue", "ebay-us", "--shipping-cost", "6",
                                   "--buy-price", "760")
        self.assertEqual(code, 0)
        self.assertEqual(data["net"], "1077.97")
        self.assertEqual(data["profit"], "317.97")
        self.assertEqual(data["breakeven_price"], "883.46")
        self.assertAlmostEqual(float(data["return_on_cost"]), 317.97 / 760, places=6)
        self.assertAlmostEqual(float(data["margin_on_sale"]), 317.97 / 1250, places=6)

    def test_wrong_currency_is_refused(self):
        code, _out, err = self.run_cli("net", "--price", "100", "--venue", "ebay-us", "--currency", "EUR")
        self.assertEqual(code, 1)
        self.assertIn("USD", err)


class Output(Base):
    def test_text_shows_every_line_with_rule_source_date_status(self):
        code, out, _err = self.run_cli("net", "--price", "1250", "--venue", "ebay-us", "--buy-price", "760")
        self.assertEqual(code, 0)
        for needle in ("Final value fee", "Per-order fee", "rule: 13.25%", "source: https://", "checked 2026-12-21",
                       "third-party, verify", "user-supplied", "USD", "Assumptions", "Not included",
                       "Break-even sale price", "Estimate, not financial or tax advice"):
            self.assertIn(needle, out)
        out.encode("ascii")

    def test_no_buy_price_means_no_profit_claim(self):
        code, out, _err = self.run_cli("net", "--price", "1250", "--venue", "ebay-us")
        self.assertEqual(code, 0)
        self.assertNotIn("Profit", out)
        self.assertIn("not a profit", out)

    def test_json_fee_lines_carry_their_source(self):
        code, data = self.run_json("net", "--price", "1250", "--venue", "tcgplayer")
        self.assertEqual(code, 0)
        self.assertEqual(data["currency"], "USD")
        for line in data["fee_lines"]:
            self.assertTrue(line["source"].startswith("https://"))
            self.assertEqual(line["checked"], "2026-12-21")
            self.assertIn(line["status"], ("primary", "third-party, verify"))

    def test_rates_must_be_fractions(self):
        self.assertEqual(costs.rate_arg("20%"), D("0.2"))
        self.assertEqual(costs.rate_arg("0.2"), D("0.2"))
        with self.assertRaises(Exception):
            costs.rate_arg("20")


class BreakEven(Base):
    CASES = [
        ("ebay-us", "760", {}),
        ("ebay-us", "4.20", {}),
        ("ebay-us", "9000", {}),
        ("ebay-us", "760", {"shipping_cost": D("6"), "other": D("1.25"), "buyer_tax_rate": D("0.08")}),
        ("tcgplayer", "760", {}),
        ("tcgplayer", "35.10", {"shipping_charged": D("1.31"), "shipping_cost": D("1.31")}),
        ("cardmarket", "333.33", {}),
        ("whatnot", "120", {}),
        ("mercari-jp", "23456", {}),
        ("snkrdunk", "30000", {"fee_rate": D("0.095")}),
        ("ebay-uk", "88.80", {"fee_rate": D("0.129")}),
        ("local", "50", {}),
    ]

    def net_at(self, venue, price, extra):
        s = costs.compute_sale(venue, price, extra.get("shipping_charged", D(0)), extra.get("buyer_tax_rate", D(0)),
                               extra.get("fee_rate"))
        return costs.net_of(s, extra.get("shipping_cost", D(0)), extra.get("other", D(0)))

    def test_net_of_breakeven_equals_buy_price_within_one_cent(self):
        for venue_id, buy, extra in self.CASES:
            with self.subTest(venue=venue_id, buy=buy):
                _vid, venue = costs.resolve_venue(self.fees, venue_id, "USD", extra.get("fee_rate"))
                buy_price = D(buy)
                price = costs.price_for_target(venue, buy_price, **extra)
                unit = costs.unit_of(venue["currency"])
                gap = self.net_at(venue, price, extra) - buy_price
                self.assertGreaterEqual(gap, 0)
                self.assertLessEqual(gap, unit)
                # one unit lower and the seller loses money
                self.assertLess(self.net_at(venue, price - unit, extra), buy_price)

    def test_ebay_us_hand_computed(self):
        # keep = P * (1 - 0.1325) - 0.40 = 760  ->  P = 760.40 / 0.8675 = 876.54
        # target 20% of cost: keep 912 -> P = 912.40 / 0.8675 = 1051.76
        code, data = self.run_json("breakeven", "--buy-price", "760", "--venue", "ebay-us", "--target-margin", "0.2")
        self.assertEqual(code, 0)
        self.assertEqual(data["breakeven"]["price"], "876.54")
        self.assertEqual(data["breakeven"]["net"], "760.00")
        self.assertEqual(data["target"]["price"], "1051.76")
        self.assertEqual(data["target"]["profit"], "152.00")
        self.assertAlmostEqual(float(data["markup_needed"]), 876.54 / 760 - 1, places=6)

    def test_target_on_sale_price(self):
        # profit >= 20% of the sale price: P * (0.8675 - 0.2) - 0.40 >= 760 -> P = 760.40 / 0.6675 = 1139.18
        code, data = self.run_json("breakeven", "--buy-price", "760", "--venue", "ebay-us",
                                   "--target-margin", "0.2", "--margin-basis", "sale")
        self.assertEqual(code, 0)
        self.assertEqual(data["target"]["price"], "1139.18")
        self.assertGreaterEqual(D(data["target"]["profit"]), D("0.2") * D(data["target"]["price"]) - D("0.01"))

    def test_impossible_target_is_refused(self):
        # Cardmarket takes 5%: a profit of 96% of the sale price can never be reached
        code, _out, err = self.run_cli("breakeven", "--buy-price", "760", "--venue", "cardmarket",
                                       "--target-margin", "0.96", "--margin-basis", "sale")
        self.assertEqual(code, 1)
        self.assertIn("100%", err)

    def test_unknown_fee_stops_breakeven(self):
        code, _out, err = self.run_cli("breakeven", "--buy-price", "30000", "--venue", "snkrdunk")
        self.assertEqual(code, 2)
        self.assertIn("unknown, ask the user", err)


class StaleTables(Base):
    def test_no_warning_on_the_checked_day(self):
        code, data = self.run_json("tables", today="2026-12-21")
        self.assertEqual(code, 0)
        self.assertEqual(data["warnings"], [])

    def test_no_warning_at_exactly_30_days(self):
        _code, data = self.run_json("tables", today="2027-01-20")
        self.assertEqual(data["warnings"], [])

    def test_warning_after_30_days(self):
        code, data = self.run_json("tables", today="2027-01-21")
        self.assertEqual(code, 0)
        self.assertEqual(len(data["warnings"]), data["entries_total"])
        self.assertIn("31 days ago", data["warnings"][0])
        code, out, _err = self.run_cli("tables", today="2027-02-01")
        self.assertIn("STALE TABLES", out)
        self.assertIn("** STALE: 42 days old **", out)

    def test_net_warns_when_its_lines_are_stale(self):
        code, out, _err = self.run_cli("net", "--price", "100", "--venue", "ebay-us", today="2027-03-01")
        self.assertEqual(code, 0)
        self.assertIn("days ago (limit 30)", out)
        code, out, _err = self.run_cli("net", "--price", "100", "--venue", "ebay-us", today="2026-12-25")
        self.assertNotIn("days ago", out)

    def test_only_the_old_line_is_flagged(self):
        fees = json.loads(FEES.read_text(encoding="utf-8"))
        fees["venues"]["cardmarket"]["fees"][0]["checked"] = "2026-10-01"
        path = Path(self.tmp) / "fees-old-line.json"
        path.write_text(json.dumps(fees), encoding="utf-8")
        _code, data = self.run_json("tables", "--fees", str(path), today="2026-12-21")
        self.assertEqual(len(data["warnings"]), 1)
        self.assertIn("cardmarket", data["warnings"][0])
        self.assertIn("81 days ago", data["warnings"][0])

    def test_tables_text_lists_sources_and_unknowns(self):
        code, out, _err = self.run_cli("tables")
        self.assertEqual(code, 0)
        for needle in ("eBay US", "TCGplayer", "Cardmarket", "Whatnot", "Mercari Japan", "SNKRDUNK",
                       "Local cash sale", "unknown, ask the user", "primary", "third-party, verify",
                       "No line is older than 30 days", "https://www.ecb.europa.eu"):
            self.assertIn(needle, out)


class Compare(Base):
    def test_usd_only_compare_needs_no_network(self):
        code, data = self.run_json("compare", "--price", "1250", "--venues", "ebay-us,tcgplayer,local",
                                   "--buy-price", "760")
        self.assertEqual(code, 0)
        self.assertEqual([r["venue"] for r in data["rows"]], ["local", "tcgplayer", "ebay-us"])
        self.assertEqual([r["net"] for r in data["rows"]], ["1250.00", "1143.45", "1083.97"])
        self.assertEqual(data["rows"][2]["profit_in_display_currency"], "323.97")

    def test_cross_currency_compare_with_ecb_fixture(self):
        # 1250 USD / 1.0704 = 1167.79 EUR ; 5% = 58.39 ; keep 1109.40 EUR = 1187.50 USD
        code, data = self.run_json("compare", "--price", "1250", "--venues", "ebay-us,tcgplayer,cardmarket,local",
                                   "--currency", "USD", http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual([r["venue"] for r in data["rows"]], ["local", "cardmarket", "tcgplayer", "ebay-us"])
        cm = data["rows"][1]
        self.assertEqual((cm["price"], cm["total_fees"], cm["net"]), ("1167.79", "58.39", "1109.40"))
        self.assertEqual(cm["net_in_display_currency"], "1187.50")
        self.assertTrue(any("2026-12-18" in a and "ECB" in a for a in data["assumptions"]))

    def test_fx_flag_replaces_the_ecb_file(self):
        # 1 EUR = 1.25 USD -> 1000 EUR ; 5% = 50 ; keep 950 EUR = 1187.50 USD
        code, data = self.run_json("compare", "--price", "1250", "--venues", "cardmarket", "--fx", "EUR/USD=1.25")
        self.assertEqual(code, 0)
        self.assertEqual(data["rows"][0]["net"], "950.00")
        self.assertEqual(data["rows"][0]["net_in_display_currency"], "1187.50")
        self.assertEqual(data["fx"][0]["kind"][:13], "user-supplied")

    def test_unknown_fees_are_listed_not_guessed(self):
        code, data = self.run_json("compare", "--price", "1250", http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual(sorted(x["venue"] for x in data["not_computed"]), ["ebay-uk", "snkrdunk"])
        self.assertEqual(len(data["rows"]), 6)
        self.assertIn("--fee-rate-at snkrdunk=RATE", [x for x in data["not_computed"] if x["venue"] == "snkrdunk"][0]["reason"])

    def test_price_at_and_fee_rate_at(self):
        code, data = self.run_json("compare", "--price", "1250", "--venues", "cardmarket,snkrdunk", "--currency", "EUR",
                                   "--price-at", "cardmarket=1100", "--fee-rate-at", "snkrdunk=0.095",
                                   http=fixture_http_get)
        self.assertEqual(code, 0)
        rows = {r["venue"]: r for r in data["rows"]}
        self.assertEqual(rows["cardmarket"]["net"], "1045.00")
        self.assertEqual(rows["cardmarket"]["price_kind"], "user-supplied price for this venue")
        # 1250 EUR * 172.87 = 216087.5 -> 216088 JPY ; 9.5% = 20528.36 -> 20528 ; keep 195560
        self.assertEqual(rows["snkrdunk"]["net"], "195560")

    def test_offline_without_cache_asks_for_fx(self):
        code, out, _err = self.run_cli("compare", "--price", "1250", "--venues", "cardmarket,ebay-us", "--offline",
                                       http=costs.http_get)
        self.assertEqual(code, 0)
        self.assertIn("Not computed", out)
        self.assertIn("--fx USD/EUR=RATE", out)

    def test_text_output(self):
        code, out, _err = self.run_cli("compare", "--price", "1250", "--venues", "ebay-us,tcgplayer,cardmarket,local",
                                       http=fixture_http_get)
        self.assertEqual(code, 0)
        for needle in ("WHERE TO SELL", "What each venue is good for", "user-supplied", "Assumptions",
                       "ECB euro reference rate", "third-party, verify"):
            self.assertIn(needle, out)


class Landed(Base):
    def test_duty_rate_is_asked_not_guessed(self):
        code, data = self.run_json("landed", "--price", "180", "--currency", "EUR", "--from", "DE", "--to", "US",
                                   "--shipping", "15")
        self.assertEqual(code, 2)
        self.assertFalse(data["complete"])
        self.assertEqual([a["flag"] for a in data["asks"]], ["--duty-rate"])
        self.assertEqual(data["known_subtotal"], "195.00")
        self.assertEqual(data["each_duty_point_adds"], "1.95")
        self.assertNotIn("landed", data)
        code, out, _err = self.run_cli("landed", "--price", "180", "--currency", "EUR", "--from", "DE", "--to", "US")
        self.assertEqual(code, 2)
        self.assertIn("Give --duty-rate", out)

    def test_duty_rate_from_flag(self):
        # duty 15% * (180 + 15) = 29.25 ; no VAT in the US table ; landed 224.25 EUR = 240.04 USD at 1.0704
        code, data = self.run_json("landed", "--price", "180", "--currency", "EUR", "--from", "DE", "--to", "US",
                                   "--shipping", "15", "--duty-rate", "0.15", "--out-currency", "USD",
                                   http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual(data["landed"], "224.25")
        self.assertEqual(data["landed_out"], "240.04")
        self.assertEqual(data["fx"][0]["date"], "2026-12-18")

    def test_duty_base_goods_only(self):
        # duty 15% * 180 = 27.00 ; landed 222.00
        code, data = self.run_json("landed", "--price", "180", "--currency", "EUR", "--from", "DE", "--to", "US",
                                   "--shipping", "15", "--duty-rate", "0.15", "--duty-base", "goods")
        self.assertEqual(data["landed"], "222.00")

    def test_japan_to_us_shows_both_quoted_rates_as_scenarios(self):
        # known: 42000 + 3500 + 3 * 350 + 500 = 47050 ; 12.5% * 45500 = 5687.5 -> 5688 ; 15% -> 6825
        code, data = self.run_json("landed", "--price", "42000", "--currency", "JPY", "--from", "JP", "--to", "US",
                                   "--shipping", "3500", "--proxy", "neokyo", "--items", "3")
        self.assertEqual(code, 2)
        self.assertEqual(data["known_subtotal"], "47050")
        self.assertEqual([(s["duty_rate"], s["landed"]) for s in data["scenarios"]],
                         [("0.125", "52738"), ("0.15", "53875")])
        self.assertTrue(all(s["status"] == "third-party, verify" for s in data["scenarios"]))

    def test_eu_low_value_flat_duty_and_member_vat(self):
        # 20000 JPY = 115.69 EUR <= 150 -> flat 3 EUR = 518.61 -> 519 JPY
        # VAT France 20% * (20000 + 3000 + 518.61) = 4703.72 -> 4704 ; Buyee 500 ; landed 28723 JPY = 166.15 EUR
        code, data = self.run_json("landed", "--price", "20000", "--currency", "JPY", "--from", "JP", "--to", "FR",
                                   "--shipping", "3000", "--proxy", "buyee", "--out-currency", "EUR",
                                   http=fixture_http_get)
        self.assertEqual(code, 0)
        amounts = {l["label"]: l["amount"] for l in data["lines"]}
        self.assertEqual(amounts["Customs duty"], "519")
        self.assertEqual(amounts["VAT / GST"], "4704")
        self.assertEqual(amounts["Buyee service fee"], "500")
        self.assertEqual(data["landed"], "28723")
        self.assertEqual(data["landed_out"], "166.15")
        duty = [l for l in data["lines"] if l["label"] == "Customs duty"][0]
        self.assertEqual(duty["status"], "primary")

    def test_eu_above_150_asks_for_the_duty_rate(self):
        code, data = self.run_json("landed", "--price", "400", "--currency", "EUR", "--from", "JP", "--to", "DE")
        self.assertEqual(code, 2)
        self.assertEqual([a["flag"] for a in data["asks"]], ["--duty-rate"])
        # with a rate: duty 2.7% * 400 = 10.80 ; VAT Germany 19% * 410.80 = 78.052 -> 78.05 ; landed 488.85
        code, data = self.run_json("landed", "--price", "400", "--currency", "EUR", "--from", "JP", "--to", "DE",
                                   "--duty-rate", "0.027")
        self.assertEqual(code, 0)
        self.assertEqual(data["landed"], "488.85")

    def test_uk_low_value_no_duty_vat_20(self):
        # 120 USD = 93.78 GBP <= 135 -> no duty ; VAT 20% * 132 = 26.40 ; landed 158.40
        code, data = self.run_json("landed", "--price", "120", "--currency", "USD", "--from", "US", "--to", "UK",
                                   "--shipping", "12", http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual(data["to"], "GB")
        self.assertEqual(data["landed"], "158.40")

    def test_uk_above_135_asks_for_the_duty_rate(self):
        code, data = self.run_json("landed", "--price", "500", "--currency", "GBP", "--from", "JP", "--to", "GB")
        self.assertEqual(code, 2)
        self.assertEqual([a["flag"] for a in data["asks"]], ["--duty-rate"])

    def test_inside_the_eu_no_duty_no_import_vat(self):
        code, data = self.run_json("landed", "--price", "50", "--currency", "EUR", "--from", "DE", "--to", "FR",
                                   "--shipping", "5")
        self.assertEqual(code, 0)
        self.assertEqual(data["landed"], "55.00")

    def test_unknown_destination_asks_for_both_rates(self):
        code, data = self.run_json("landed", "--price", "100", "--currency", "GBP", "--from", "GB", "--to", "MY")
        self.assertEqual(code, 2)
        self.assertEqual([a["flag"] for a in data["asks"]], ["--duty-rate", "--vat-rate"])
        # both given: duty 5% * 110 = 5.50 ; VAT 10% * 115.50 = 11.55 ; handling 4 ; landed 131.05
        code, data = self.run_json("landed", "--price", "100", "--currency", "GBP", "--from", "GB", "--to", "MY",
                                   "--shipping", "10", "--duty-rate", "0.05", "--vat-rate", "10%", "--handling", "4")
        self.assertEqual(code, 0)
        self.assertEqual(data["landed"], "131.05")

    def test_threshold_in_another_currency_needs_a_rate(self):
        code, _out, err = self.run_cli("landed", "--price", "120", "--currency", "USD", "--from", "US", "--to", "GB",
                                       "--offline", http=costs.http_get)
        self.assertEqual(code, 2)
        self.assertIn("--fx USD/GBP=RATE", err)


class Network(Base):
    def test_one_network_door_and_honest_user_agent(self):
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertEqual(source.count("urlopen("), 1)
        self.assertEqual(costs.UA, "bounty-skill/0.1 (+https://bountypedia.com)")
        self.assertEqual(costs.TIMEOUT, 30)
        self.assertEqual(costs.ECB_TTL_HOURS, 20)
        for host in ("ebay.com/sch", "api.ebay", "pricecharting", "tcgplayer.com/product", "cardmarket.com/en/OnePiece/Products"):
            self.assertNotIn(host, source)

    def test_ecb_fixture_parses(self):
        date, rates = costs.parse_ecb((FIXTURES / "eurofxref-daily.xml").read_bytes())
        self.assertEqual(date, "2026-12-18")
        self.assertEqual(rates["USD"], D("1.0704"))
        self.assertEqual(rates["JPY"], D("172.87"))
        self.assertEqual(rates["EUR"], D(1))

    def test_cross_rate_goes_through_the_euro(self):
        with mock.patch.object(costs, "http_get", fixture_http_get):
            fx = costs.Fx()
            rate = fx.rate("JPY", "USD")
        self.assertEqual(rate, D("1.0704") / D("172.87"))
        self.assertIn("2026-12-18", fx.notes()[0])

    def test_user_rate_and_its_inverse(self):
        with mock.patch.object(costs, "http_get", no_network):
            fx = costs.Fx(["EUR/USD=1.25"])
            self.assertEqual(fx.rate("EUR", "USD"), D("1.25"))
            self.assertEqual(fx.rate("USD", "EUR"), D("0.8"))
        with self.assertRaises(costs.CostError):
            costs.Fx(["EURUSD"])

    def test_fresh_cache_is_used_without_a_request(self):
        shutil.copy(str(FIXTURES / "eurofxref-daily.xml"), str(Path(self.tmp) / costs.ECB_CACHE_NAME))
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("no request expected")):
            body, info = costs.http_get(costs.ECB_URL, costs.ECB_CACHE_NAME, 20)
        self.assertTrue(info["from_cache"])
        self.assertEqual(costs.parse_ecb(body)[0], "2026-12-18")

    def test_offline_uses_an_old_cache_and_fails_cleanly_without_one(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("no request expected")):
            with self.assertRaises(costs.CostError):
                costs.http_get(costs.ECB_URL, costs.ECB_CACHE_NAME, 20, offline=True)
            target = Path(self.tmp) / costs.ECB_CACHE_NAME
            shutil.copy(str(FIXTURES / "eurofxref-daily.xml"), str(target))
            old = 1_700_000_000
            os.utime(str(target), (old, old))
            body, info = costs.http_get(costs.ECB_URL, costs.ECB_CACHE_NAME, 20, offline=True)
        self.assertTrue(info["from_cache"])

    def test_403_and_429_stop_without_retry(self):
        for status in (403, 429):
            error = urllib.error.HTTPError(costs.ECB_URL, status, "blocked", None, None)
            with mock.patch("urllib.request.urlopen", side_effect=error) as door, mock.patch("time.sleep"):
                with self.assertRaises(costs.NetStop):
                    costs.http_get(costs.ECB_URL, "x-%d.xml" % status, 20)
            self.assertEqual(door.call_count, 1)

    def test_at_most_one_retry(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")) as door, \
                mock.patch("time.sleep"):
            with self.assertRaises(costs.CostError):
                costs.http_get(costs.ECB_URL, "y.xml", 20)
        self.assertEqual(door.call_count, 2)

    def test_challenge_page_stops(self):
        class Page(object):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"<html><title>Just a moment...</title></html>"

        with mock.patch("urllib.request.urlopen", return_value=Page()), mock.patch("time.sleep"):
            with self.assertRaises(costs.NetStop):
                costs.http_get(costs.ECB_URL, "z.xml", 20)
        self.assertFalse((Path(self.tmp) / "z.xml").exists())

    def test_request_carries_the_user_agent_and_fills_the_cache(self):
        payload = (FIXTURES / "eurofxref-daily.xml").read_bytes()
        seen = {}

        class Page(object):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return payload

        def door(request, timeout=None):
            seen["ua"] = request.get_header("User-agent")
            seen["timeout"] = timeout
            return Page()

        with mock.patch("urllib.request.urlopen", side_effect=door), mock.patch("time.sleep"):
            body, info = costs.http_get(costs.ECB_URL, costs.ECB_CACHE_NAME, 20)
        self.assertEqual(seen, {"ua": costs.UA, "timeout": 30})
        self.assertFalse(info["from_cache"])
        self.assertEqual((Path(self.tmp) / costs.ECB_CACHE_NAME).read_bytes(), payload)

    def test_fx_command_offline_from_fixture(self):
        code, data = self.run_json("fx", "--from", "JPY", "--to", "USD", "--amount", "42000", http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual(data["converted"], "260.06")
        self.assertEqual(data["date"], "2026-12-18")


class ReviewFixes(Base):
    """One test per bug found in review."""

    def test_user_rate_on_a_venue_without_fee_line_is_charged(self):
        # local has no fee line: --fee-rate used to be dropped in silence. 500 * 5% = 25 ; keep 475
        code, data = self.run_json("net", "--price", "500", "--venue", "local", "--currency", "USD",
                                   "--fee-rate", "0.05", "--buy-price", "300")
        self.assertEqual(code, 0)
        self.assertEqual(data["total_fees"], "25.00")
        self.assertEqual(data["net"], "475.00")
        self.assertEqual(data["fee_lines"][0]["status"], "user-supplied")
        self.assertEqual(data["breakeven_price"], "315.79")  # 300 / 0.95
        code, data = self.run_json("compare", "--price", "1250", "--venues", "local,ebay-us",
                                   "--fee-rate-at", "local=0.03")
        row = [r for r in data["rows"] if r["venue"] == "local"][0]
        self.assertEqual(row["net"], "1212.50")
        # no rate given: still no fee line
        _venue, s = self.sale("local", 50, currency="USD")
        self.assertEqual(s["fee_lines"], [])

    def test_country_names_are_understood_and_typos_refused(self):
        # 50 EUR to France: flat duty 3 ; VAT 20% * 53 = 10.60 ; landed 63.60
        code, data = self.run_json("landed", "--price", "50", "--currency", "EUR", "--from", "Japan", "--to", "France")
        self.assertEqual(code, 0)
        self.assertEqual((data["from"], data["to"]), ("JP", "FR"))
        self.assertEqual(data["landed"], "63.60")
        code, data = self.run_json("landed", "--price", "50", "--currency", "GBP", "--from", "jp",
                                   "--to", "United Kingdom")
        self.assertEqual(data["to"], "GB")
        self.assertEqual(data["landed"], "60.00")
        for wrong in ("FRA", "Frnace", "Malaysia", "1"):
            code, _out, err = self.run_cli("landed", "--price", "50", "--currency", "EUR", "--from", "JP", "--to", wrong)
            self.assertEqual(code, 1, wrong)
            self.assertIn("two-letter ISO code", err)
            self.assertNotIn("not in the tables", err)

    def test_nan_and_inf_are_refused_not_crashed(self):
        for flag in ("--fee-rate", "--buyer-tax-rate"):
            for bad in ("nan", "inf"):
                with contextlib.redirect_stderr(io.StringIO()) as err:
                    with self.assertRaises(SystemExit):
                        costs.main(["net", "--price", "100", "--venue", "ebay-us", flag, bad])
                self.assertIn("rate '%s'" % bad, err.getvalue())
        for bad in ("nan", "inf", "-inf"):
            code, _out, err = self.run_cli("fx", "--from", "EUR", "--to", "USD", "--fx", "EUR/USD=" + bad)
            self.assertEqual(code, 1, bad)
            self.assertIn("--fx", err)

    def test_broken_fee_file_stops_cleanly(self):
        bad = Path(self.tmp) / "bad.json"
        for text, expect in (('{"venues": ', "cannot be read as JSON"), ("{}", "no 'venues'"),
                             ('{"venues": {}, "import": {}}', "'import' section")):
            bad.write_text(text, encoding="utf-8")
            code, _out, err = self.run_cli("net", "--price", "5", "--venue", "ebay-us", "--fees", str(bad))
            self.assertEqual(code, 1, text)
            self.assertIn(expect, err)

    def test_card_code_or_title_as_price_points_to_bounty_id(self):
        for text in ("OP05-119", "OP01-120", "C-A2", "230000yen", "\u30eb\u30d5\u30a3 SEC PSA10"):
            with self.assertRaises(costs.CostError) as caught:
                costs.dec(text)
            self.assertIn("bounty", str(caught.exception), text)
            self.assertIn("is not a number", str(caught.exception))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit):
                costs.main(["net", "--price", "OP05-119", "--venue", "ebay-us"])
        self.assertIn("this tool takes prices, not cards", err.getvalue())

    def test_landed_says_the_vat_when_only_the_duty_is_missing(self):
        # 230,000 JPY + 3,000 shipping to France: VAT 20% of 233,000 = 46,600 even at 0 duty
        code, data = self.run_json("landed", "--price", "230000", "--currency", "JPY", "--from", "JP", "--to", "FR",
                                   "--shipping", "3000", http=fixture_http_get)
        self.assertEqual(code, 2)
        self.assertEqual(data["known_subtotal"], "233000")
        self.assertEqual(data["vat_not_in_subtotal"]["vat_if_duty_is_zero"], "46600")
        self.assertEqual(data["vat_not_in_subtotal"]["landed_if_duty_is_zero"], "279600")
        self.assertTrue(data["duty_point_includes_vat"])
        code, out, _err = self.run_cli("landed", "--price", "230000", "--currency", "JPY", "--from", "JP", "--to", "FR",
                                       "--shipping", "3000", http=fixture_http_get)
        self.assertIn("VAT / GST at 20% is not in the subtotal above", out)
        self.assertIn("at least 279,600 JPY", out)
        # same answer as the full run with a duty of 0
        code, full = self.run_json("landed", "--price", "230000", "--currency", "JPY", "--from", "JP", "--to", "FR",
                                   "--shipping", "3000", "--duty-rate", "0", http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual(full["landed"], "279600")
        # VAT unknown too: no floor is invented, and the duty point says it is before tax
        code, out, _err = self.run_cli("landed", "--price", "100", "--currency", "GBP", "--from", "GB", "--to", "MY")
        self.assertNotIn("is not in the subtotal", out)
        self.assertIn("before any VAT or GST on the duty", out)

    def test_local_without_currency_says_it_is_a_default(self):
        code, out, _err = self.run_cli("net", "--price", "500", "--venue", "local")
        self.assertEqual(code, 0)
        self.assertIn("Currency: USD by default", out)
        self.assertNotIn("taken from --currency", out)
        code, out, _err = self.run_cli("net", "--price", "500", "--venue", "local", "--currency", "myr")
        self.assertIn("Currency: MYR, taken from --currency.", out)

    def test_compare_says_which_venue_cannot_list_every_language(self):
        code, data = self.run_json("compare", "--price", "1250", "--venues", "tcgplayer,ebay-us")
        self.assertEqual(code, 0)
        joined = " ".join(data["assumptions"])
        self.assertIn("English One Piece cards only", joined)
        self.assertIn("never carry the price of one language to another", joined)
        code, data = self.run_json("compare", "--price", "1250", "--venues", "ebay-us,local")
        self.assertNotIn("English One Piece cards only", " ".join(data["assumptions"]))

    def test_currency_names_and_bad_codes(self):
        code, data = self.run_json("fx", "--from", "yen", "--to", "usd", "--amount", "42000", http=fixture_http_get)
        self.assertEqual(code, 0)
        self.assertEqual((data["from"], data["to"]), ("JPY", "USD"))
        self.assertEqual(data["amount"], "42000")      # yen have no cents
        self.assertEqual(data["converted"], "260.06")
        for wrong in ("RM", "dollars", "\u5186"):
            code, _out, err = self.run_cli("net", "--price", "500", "--venue", "local", "--currency", wrong)
            self.assertEqual(code, 1, wrong)
            self.assertIn("three-letter code", err)

    def test_a_page_that_is_not_the_ecb_file_is_not_cached(self):
        class Page(object):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"<html><body>Site under maintenance</body></html>"

        target = Path(self.tmp) / costs.ECB_CACHE_NAME
        with mock.patch("urllib.request.urlopen", return_value=Page()) as door, mock.patch("time.sleep"):
            with self.assertRaises(costs.CostError):
                costs.http_get(costs.ECB_URL, costs.ECB_CACHE_NAME, 20, validate=costs.parse_ecb)
            self.assertEqual(door.call_count, 1)
            self.assertFalse(target.exists())
            # an older good copy is kept and used, with a warning
            shutil.copy(str(FIXTURES / "eurofxref-daily.xml"), str(target))
            old = 1_700_000_000
            os.utime(str(target), (old, old))
            fx = costs.Fx(today=datetime.date(2026, 12, 21))
            self.assertEqual(fx.rate("EUR", "USD"), D("1.0704"))
            self.assertTrue(any("could not be refreshed" in w for w in fx.warnings))
            self.assertEqual(costs.parse_ecb(target.read_bytes())[0], "2026-12-18")
        with self.assertRaises(costs.CostError):
            costs.parse_ecb(b"<Cube><Cube time='2026-12-18'><Cube currency='USD' rate='abc'/></Cube></Cube>")


if __name__ == "__main__":
    unittest.main()
