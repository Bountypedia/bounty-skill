# -*- coding: utf-8 -*-
"""Offline tests for skills/bounty-japan/scripts/japan.py.

Run from the repo root:
    python -m unittest discover -s tests -p "test_japan.py" -v

No test touches the network: the opener is replaced by fakes and the cache
lives in a temporary folder. Fixtures are cut from real pages read on
2026-12-21 (see tests/fixtures/japan/ABOUT.txt).
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "bounty-japan"
SCRIPT = SKILL / "scripts" / "japan.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "japan"

sys.dont_write_bytecode = True      # keep the skill folder free of __pycache__
_spec = importlib.util.spec_from_file_location("bounty_japan_tool", str(SCRIPT))
japan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(japan)


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Sandbox(unittest.TestCase):
    """Temporary cache and data folders, no network, no real sleeping."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bounty-japan-test-")
        self._env = {key: os.environ.get(key) for key in ("BOUNTY_CACHE", "BOUNTY_DATA_DIR")}
        os.environ["BOUNTY_CACHE"] = os.path.join(self.tmp, "cache")
        data = Path(self.tmp) / "data"
        data.mkdir()
        os.environ["BOUNTY_DATA_DIR"] = str(data)
        (data / "cards-index.json").write_text(json.dumps({
            "lines": {"optcg": {"name": "One Piece Card Game", "era": "modern"}},
            "sets": {"optcg/op-18": {"name": "OP-18 The Dominance of God"},
                     "optcg/flagship-battle": {"name": "Flagship Battle"}},
            "cards": [
                {"c": "OP18-119", "n": "Saint Shamrock", "s": "optcg/op-18", "g": "op18-119",
                 "ja": "シャムロック聖", "r": "Secret Rare"},
                {"c": "OP18-119", "n": "Saint Shamrock", "s": "optcg/op-18", "g": "op18-119-p1",
                 "ja": "シャムロック聖", "r": "Secret Rare (Parallel)"},
                {"c": "OP18-119", "n": "Saint Shamrock", "s": "optcg/flagship-battle",
                 "g": "op18-119-p3", "ja": "シャムロック聖", "r": "Secret Rare (Parallel 3)"},
            ]}, ensure_ascii=False), encoding="utf-8")
        self._opener = japan.OPENER
        self._sleep = japan.time.sleep
        self.calls = []
        self.sleeps = []

        def no_network(request, timeout=None):
            self.calls.append(request.full_url)
            raise AssertionError("network call in an offline test: %s" % request.full_url)

        japan.OPENER = no_network
        japan.time.sleep = lambda seconds: self.sleeps.append(seconds)
        japan._GLOSS = None

    def tearDown(self):
        japan.OPENER = self._opener
        japan.time.sleep = self._sleep
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def seed(self):
        stamp = "2026-12-21T05:16:56Z"
        japan.cache_put(japan.YUYU_SELL.format(slug="op18"), fixture("yuyutei_sell_op18_cut.html"), stamp)
        japan.cache_put(japan.YUYU_BUY.format(slug="op18"), fixture("yuyutei_buy_op18_cut.html"), stamp)
        japan.cache_put(japan.YUYU_SELL.format(slug="op01"), fixture("yuyutei_sell_op01_cut.html"), stamp)
        japan.cache_put(japan.ECB_URL, fixture("ecb_eurofxref_daily.xml"), stamp)

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = japan.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class ParseSellPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = japan.parse_yuyutei(fixture("yuyutei_sell_op01_cut.html"), kind="sell")
        cls.rows = cls.page["rows"]

    def row(self, full_name):
        found = [row for row in self.rows if row["name_full_ja"] == full_name]
        self.assertEqual(len(found), 1, full_name)
        return found[0]

    def test_every_entry_is_read_and_nothing_else(self):
        self.assertEqual(len(self.rows), 10)
        self.assertEqual(self.page["skipped"], 0)
        self.assertEqual(self.page["set_title"], "[OP01]ROMANCE DAWN")
        self.assertTrue(all(row["kind"] == "sell" for row in self.rows))

    def test_parallel_row(self):
        row = self.row("シャンクス(パラレル)")
        self.assertEqual(row["code"], "OP01-120")
        self.assertEqual(row["name_ja"], "シャンクス")
        self.assertEqual(row["version_label"], "パラレル")
        self.assertEqual(row["version_en"], "Parallel")
        self.assertEqual(row["rarity"], "P-SEC")
        self.assertEqual(row["price_jpy"], 3980)
        self.assertEqual(row["stock"], 1)
        self.assertEqual(row["stock_status"], "in_stock")
        self.assertEqual(row["set_slug"], "op01")
        self.assertEqual(row["yuyutei_id"], "10151")

    def test_three_versions_of_one_number_stay_apart(self):
        rows = [row for row in self.rows if row["code"] == "OP01-120"]
        self.assertEqual(sorted(row["price_jpy"] for row in rows), [320, 3980, 99800])
        self.assertEqual(len({row["version_label"] for row in rows}), 3)

    def test_sold_out_row_keeps_its_asking_price(self):
        row = self.row("シャンクス(パラレル)(スーパーパラレル)(刻印なし)")
        self.assertEqual(row["price_jpy"], 99800)
        self.assertEqual(row["stock"], 0)
        self.assertEqual(row["stock_status"], "sold_out")
        self.assertEqual(row["version_groups"], ["パラレル", "スーパーパラレル", "刻印なし"])
        self.assertEqual(row["version_en"], "Parallel / Super Parallel / no stamp")

    def test_marked_down_row(self):
        row = self.row("クロコダイル")
        self.assertEqual((row["price_jpy"], row["list_price_jpy"]), (80, 120))
        self.assertIn("sale", row["flags"])
        self.assertIsNone(row["stock"])  # the shop shows a circle, not a count
        self.assertEqual(row["stock_status"], "in_stock")

    def test_alias_in_brackets_is_part_of_the_name(self):
        row = self.row("Mr.1(ダズ・ボーネス)")
        self.assertEqual(row["name_ja"], "Mr.1(ダズ・ボーネス)")
        self.assertEqual(row["version_label"], "")
        self.assertEqual(row["rarity"], "UC")

    def test_don_cards_have_no_number_and_no_rarity(self):
        dons = [row for row in self.rows if row["code"] is None]
        self.assertEqual(len(dons), 2)
        self.assertTrue(all(row["rarity"] is None for row in dons))

    def test_nothing_after_the_card_list_leaks_into_the_last_row(self):
        last = self.rows[-1]
        self.assertEqual(last["name_full_ja"], "ドン!!カード(海賊王におれはなる!!!!)")
        self.assertEqual(last["price_jpy"], 780)       # the carousel below shows 220 and 500
        self.assertIsNone(last["list_price_jpy"])
        self.assertNotIn("OP17-005", json.dumps(self.rows, ensure_ascii=False))

    def test_set_list_comes_from_the_search_form(self):
        slugs = [entry["slug"] for entry in self.page["sets"]]
        for slug in ("op18", "op01", "st01", "eb01", "prb01", "promo-100", "promo-op10", "don"):
            self.assertIn(slug, slugs)
        labels = {entry["slug"]: entry["label"] for entry in self.page["sets"]}
        self.assertEqual(labels["op01"], "[OP01]ROMANCE DAWN")


class ParseBuyPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = japan.parse_yuyutei(fixture("yuyutei_buy_op18_cut.html"), kind="buy")
        cls.rows = cls.page["rows"]

    def test_rows(self):
        self.assertEqual(len(self.rows), 10)
        self.assertTrue(all(row["kind"] == "buy" for row in self.rows))
        self.assertTrue(all(row["stock"] is None and row["stock_status"] is None
                            for row in self.rows))

    def test_raised_buy_price_keeps_the_former_price(self):
        row = [r for r in self.rows if r["name_full_ja"] == "シャムロック聖(パラレル)"][0]
        self.assertEqual((row["code"], row["price_jpy"], row["list_price_jpy"]),
                         ("OP18-119", 2500, 1700))
        self.assertIn("priceup", row["flags"])
        self.assertEqual(row["rarity"], "P-SEC")

    def test_card_of_another_set_on_this_page(self):
        row = [r for r in self.rows if r["code"] == "OP17-119"][0]
        self.assertEqual(row["set_slug"], "op18")
        self.assertEqual(row["version_groups"], ["パラレル", "描き下ろしパラレル"])

    def test_full_width_bracket(self):
        row = [r for r in self.rows if r["code"] == "OP18-031"][0]
        self.assertEqual(row["name_ja"], "ニコ・ロビン")
        self.assertEqual(row["version_groups"], ["パラレル", "スーパーパラレル"])
        self.assertEqual(row["price_jpy"], 50000)

    def test_unknown_words_stay_in_japanese(self):
        row = [r for r in self.rows if r["code"] == "OP18-065"][0]
        self.assertEqual(row["version_en"], "Parallel / 神の騎士団 Super Parallel")


class NamesAndCodes(unittest.TestCase):
    def test_split_versions(self):
        split = japan.split_versions
        self.assertEqual(split("モンキー・D・ルフィ"), ("モンキー・D・ルフィ", []))
        self.assertEqual(split("Mr.1(ダズ・ボーネス)(パラレル)"), ("Mr.1(ダズ・ボーネス)", ["パラレル"]))
        self.assertEqual(split("ドン!!カード(「生きたい」と言えェ!!!!)(パラレル)(スーパーパラレル)"),
                         ("ドン!!カード(「生きたい」と言えェ!!!!)", ["パラレル", "スーパーパラレル"]))
        self.assertEqual(split("ルフィ(パラレル)(チャンピオンシップ)"),
                         ("ルフィ", ["パラレル", "チャンピオンシップ"]))
        self.assertEqual(split("ルフィ(Vジャンプ7月特大号付録)", all_groups=True),
                         ("ルフィ", ["Vジャンプ7月特大号付録"]))

    def test_glosses(self):
        self.assertEqual(japan.gloss_versions(["パラレル", "金パラレル"]), "Parallel / Gold Parallel")
        self.assertEqual(japan.gloss_versions(["Vジャンプ7月特大号付録"]),
                         "V Jump month 7 special issue insert")
        self.assertEqual(japan.gloss_versions([]), "no version marker on the shop page")

    def test_gloss_does_not_cut_a_longer_word_in_two(self):
        # "プロモ" (promo) is the start of "プロモーション" (promotion): it used to read "promo ーション..."
        text = japan.gloss_versions(["プロモーションカードセット2026"])
        self.assertNotIn("promo ー", text)
        self.assertIn("プロモーション", text)
        self.assertEqual(japan.gloss_versions(["プロモ"]), "promo")
        self.assertEqual(japan.gloss_versions(["プロモ版"]), "promo 版")

    def test_rarity_codes_are_spelled_out(self):
        self.assertEqual(japan.rarity_reading("P-SEC"), "parallel of Secret Rare")
        self.assertEqual(japan.rarity_reading("P-SR"), "parallel of Super Rare")
        self.assertEqual(japan.rarity_reading("SP"), "Special card")
        self.assertEqual(japan.rarity_reading("P-P"), "parallel of promo")
        self.assertIsNone(japan.rarity_reading(None))
        self.assertIsNone(japan.rarity_reading("XYZ"))
        self.assertEqual(japan.rarity_text("SP"), "SP (Special card)")
        self.assertEqual(japan.rarity_text("XYZ"), "XYZ")
        self.assertEqual(japan.rarity_text(None), "not shown")

    def test_codes(self):
        self.assertEqual(japan.normalize_code("op05-119"), "OP05-119")
        self.assertEqual(japan.normalize_code("OP05119"), "OP05-119")
        self.assertEqual(japan.normalize_code(" p-033 "), "P-033")
        self.assertEqual(japan.normalize_code("ＯＰ０５－１１９".replace("－", "-")), "OP05-119")
        with self.assertRaises(japan.ToolError):
            japan.normalize_code("Luffy")

    def test_sets(self):
        self.assertEqual(japan.normalize_set("OP-05"), "op05")
        self.assertEqual(japan.normalize_set("st1"), "st01")
        self.assertEqual(japan.normalize_set("promo-100"), "promo-100")
        with self.assertRaises(japan.ToolError):
            japan.normalize_set("../etc")

    def test_promo_page_is_found_from_the_shop_labels(self):
        sets = json.loads((SKILL / "references" / "yuyutei-sets.json").read_text(encoding="utf-8"))["sets"]
        self.assertEqual(len(sets), 72)
        self.assertEqual(japan.home_slug_for("OP05-119", sets), "op05")
        self.assertEqual(japan.home_slug_for("P-033", sets), "promo-100")
        self.assertEqual(japan.home_slug_for("P-150", sets), "promo-200")
        self.assertEqual(japan.promo_slug_for("OP05-119", sets), "promo-op10")
        self.assertEqual(japan.promo_slug_for("OP13-012", sets), "promo-op20")
        self.assertEqual(japan.promo_slug_for("ST13-003", sets), "promo-st10")
        self.assertEqual(japan.index_set_to_slug("optcg/prb-01", "OP05-119", sets), "prb01")
        self.assertEqual(japan.index_set_to_slug("optcg/flagship-battle", "OP05-119", sets), "promo-op10")

    def test_price_and_stock_readers(self):
        self.assertEqual(japan.parse_yen("\n99,800 円\n"), 99800)
        self.assertIsNone(japan.parse_yen("ASK"))
        self.assertEqual(japan.parse_stock("在庫 :\n1 点", False), (1, "in_stock"))
        self.assertEqual(japan.parse_stock("在庫 :\n◯", False), (None, "in_stock"))
        self.assertEqual(japan.parse_stock("在庫 :\n×", False), (0, "sold_out"))


class Rates(Sandbox):
    def test_ecb_file(self):
        day, rates = japan.parse_ecb(fixture("ecb_eurofxref_daily.xml"))
        self.assertEqual(day, "2026-12-18")
        self.assertEqual(rates["JPY"], Decimal("172.87"))
        self.assertEqual(rates["USD"], Decimal("1.0704"))
        with self.assertRaises(japan.ToolError):
            japan.parse_ecb("<html>not the file</html>")

    def test_auto_fx_uses_the_cached_ecb_file_and_names_its_date(self):
        self.seed()
        ctx = japan.Context(offline=True)
        fx = japan.build_fx("auto", ["EUR", "USD", "GBP"], ctx)
        self.assertEqual(fx.jpy_per["EUR"], Decimal("172.87"))
        self.assertEqual(fx.jpy_per["USD"].quantize(Decimal("0.01")), Decimal("161.50"))
        self.assertEqual(fx.source["GBP"], "ECB reference rate of 2026-12-18")
        self.assertEqual(japan.q2(fx.from_jpy(3980, "EUR")), Decimal("23.02"))

    def test_user_rates_win_and_are_labelled(self):
        ctx = japan.Context(offline=True)
        fx = japan.build_fx("EUR=160,USD=150", ["EUR", "USD"], ctx)
        self.assertEqual(fx.source["EUR"], "user-supplied rate")
        self.assertEqual(japan.q2(fx.from_jpy(16000, "EUR")), Decimal("100.00"))
        self.assertEqual(self.calls, [])
        with self.assertRaises(japan.ToolError):
            japan.parse_fx_arg("172.87")

    def test_no_rate_offline_is_said_not_guessed(self):
        ctx = japan.Context(offline=True)
        fx = japan.build_fx("auto", ["EUR"], ctx)
        self.assertFalse(fx.has("EUR"))
        self.assertTrue(any("No exchange rate" in note for note in ctx.notes))


class Network(Sandbox):
    URL = "https://yuyu-tei.jp/sell/opc/s/op01"

    def test_403_stops_at_once_and_keeps_stopping(self):
        def refuse(request, timeout=None):
            self.calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, None)

        japan.OPENER = refuse
        ctx = japan.Context()
        with self.assertRaises(japan.Blocked):
            japan.http_get(self.URL, japan.TTL_DAILY_S, ctx)
        self.assertEqual(len(self.calls), 1)            # no retry on 403
        with self.assertRaises(japan.Blocked):
            japan.http_get("https://yuyu-tei.jp/buy/opc/s/op01", japan.TTL_DAILY_S, ctx)
        self.assertEqual(len(self.calls), 1)            # cool-down: the host is not called again

    def test_429_stops(self):
        def refuse(request, timeout=None):
            self.calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {}, None)

        japan.OPENER = refuse
        with self.assertRaises(japan.Blocked):
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context())
        self.assertEqual(len(self.calls), 1)

    def test_challenge_page_stops(self):
        def challenge(request, timeout=None):
            self.calls.append(request.full_url)
            return FakeResponse(b"<html><head><title>Just a moment...</title></head></html>")

        japan.OPENER = challenge
        with self.assertRaises(japan.Blocked):
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context())
        self.assertIsNone(japan.cache_get(self.URL))

    def test_404_is_not_found(self):
        def missing(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)

        japan.OPENER = missing
        with self.assertRaises(japan.NotFound):
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context())

    def test_server_error_gets_one_retry_only(self):
        def broken(request, timeout=None):
            self.calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 503, "Unavailable", {}, None)

        japan.OPENER = broken
        with self.assertRaises(japan.ToolError):
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context())
        self.assertEqual(len(self.calls), 2)

    def test_user_agent_cache_and_delay(self):
        seen = []

        def serve(request, timeout=None):
            seen.append((request.full_url, request.get_header("User-agent"), timeout))
            return FakeResponse(fixture("yuyutei_sell_op01_cut.html").encode("utf-8"))

        japan.OPENER = serve
        ctx = japan.Context()
        first = japan.http_get(self.URL, japan.TTL_DAILY_S, ctx)
        self.assertFalse(first["from_cache"])
        self.assertEqual(seen[0][1], "bounty-skill/0.1 (+https://bountypedia.com)")
        self.assertEqual(seen[0][2], 30)
        again = japan.http_get(self.URL, japan.TTL_DAILY_S, ctx)
        self.assertTrue(again["from_cache"])
        self.assertEqual(len(seen), 1)                  # the 20 h cache answered
        japan.http_get("https://yuyu-tei.jp/buy/opc/s/op01", japan.TTL_DAILY_S, ctx)
        self.assertEqual(len(seen), 2)
        self.assertTrue(self.sleeps and 1.5 < self.sleeps[-1] <= 2.0)   # 2 s between requests

    def test_host_lock_is_taken_released_and_recovers_from_a_dead_process(self):
        lock = japan.cache_dir() / "japan-yuyu-tei.jp.lock"
        with japan.host_slot("yuyu-tei.jp"):
            self.assertTrue(lock.exists())
        self.assertFalse(lock.exists())
        lock.write_text("left behind", encoding="utf-8")
        old = japan.time.time() - 600
        os.utime(str(lock), (old, old))
        with japan.host_slot("yuyu-tei.jp"):
            self.assertTrue(lock.exists())
        self.assertFalse(lock.exists())

    def test_offline_never_calls_the_network(self):
        with self.assertRaises(japan.ToolError):
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context(offline=True))
        self.assertEqual(self.calls, [])

    def test_page_without_the_expected_marks_is_never_cached(self):
        def maintenance(request, timeout=None):
            self.calls.append(request.full_url)
            return FakeResponse("<html><body>メンテナンス中です</body></html>".encode("utf-8"))

        japan.OPENER = maintenance
        with self.assertRaises(japan.ToolError) as raised:
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context(), expect=japan.YUYU_MARKS)
        self.assertNotIsInstance(raised.exception, japan.Blocked)
        self.assertIn("nothing was cached", str(raised.exception))
        self.assertIsNone(japan.cache_get(self.URL))            # no 20 h of a wrong page
        self.assertNotIn("blocked_until", japan._load_host_state().get("yuyu-tei.jp", {}))

    def test_unexpected_page_does_not_replace_an_older_good_copy(self):
        good = fixture("yuyutei_sell_op01_cut.html")
        japan.cache_put(self.URL, good, "2026-12-01T00:00:00Z")     # older than the 20 h limit

        def maintenance(request, timeout=None):
            self.calls.append(request.full_url)
            return FakeResponse(b"<html><body>back soon</body></html>")

        japan.OPENER = maintenance
        ctx = japan.Context()
        page = japan.http_get(self.URL, japan.TTL_DAILY_S, ctx, expect=japan.YUYU_MARKS)
        self.assertEqual(len(self.calls), 1)
        self.assertTrue(page["from_cache"] and page["stale"])
        self.assertEqual(page["fetched_at"], "2026-12-01T00:00:00Z")
        self.assertEqual(japan.cache_get(self.URL)["text"], good)
        self.assertTrue(any("did not return the expected page" in note for note in ctx.notes))

    def test_server_error_with_a_challenge_body_stops_the_host(self):
        def challenge(request, timeout=None):
            self.calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 503, "Unavailable", {},
                                         io.BytesIO(b"<html><title>Just a moment...</title></html>"))

        japan.OPENER = challenge
        with self.assertRaises(japan.Blocked):
            japan.http_get(self.URL, japan.TTL_DAILY_S, japan.Context())
        self.assertEqual(len(self.calls), 1)                    # no retry against a challenge
        with self.assertRaises(japan.Blocked):
            japan.http_get("https://yuyu-tei.jp/buy/opc/s/op01", japan.TTL_DAILY_S, japan.Context())
        self.assertEqual(len(self.calls), 1)                    # cool-down holds

    def test_cache_write_failure_keeps_the_page_that_was_read(self):
        def serve(request, timeout=None):
            self.calls.append(request.full_url)
            return FakeResponse(fixture("yuyutei_sell_op01_cut.html").encode("utf-8"))

        def full_disk(url, text, fetched_at=None):
            raise OSError("disk full")

        japan.OPENER = serve
        real_put = japan.cache_put
        japan.cache_put = full_disk
        try:
            ctx = japan.Context()
            page = japan.http_get(self.URL, japan.TTL_DAILY_S, ctx, expect=japan.YUYU_MARKS)
        finally:
            japan.cache_put = real_put
        self.assertIn("card-product", page["text"])
        self.assertFalse(page["from_cache"])
        self.assertTrue(any("could not be saved" in note for note in ctx.notes))

    def test_cache_files_are_written_whole_and_leave_no_temporary_file(self):
        japan.cache_put(self.URL, "<html>card-product</html>", "2026-12-21T05:00:00Z")
        self.assertEqual(japan.cache_get(self.URL)["fetched_at"], "2026-12-21T05:00:00Z")
        self.assertEqual([p.name for p in japan.cache_dir().iterdir() if p.name.endswith(".tmp")], [])

    def test_damaged_state_files_do_not_crash(self):
        japan._host_state_path().write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(japan._load_host_state(), {})
        japan._host_state_path().write_text('{"yuyu-tei.jp": 5}', encoding="utf-8")
        self.assertEqual(japan._load_host_state(), {})
        japan.sets_cache_path().write_text('["op01"]', encoding="utf-8")
        self.assertGreaterEqual(len(japan.known_sets()["sets"]), 60)    # falls back to the snapshot
        japan.sets_cache_path().write_text('{"sets": ["op01"]}', encoding="utf-8")
        self.assertGreaterEqual(len(japan.known_sets()["sets"]), 60)
        japan.cache_put(self.URL, "x", "2026-12-21T05:00:00Z")
        _body, meta = japan._cache_paths(self.URL)
        meta.write_text('{"fetched_at": 12}', encoding="utf-8")
        self.assertIsNone(japan.cache_get(self.URL))
        index = Path(os.environ["BOUNTY_DATA_DIR"]) / "cards-index.json"
        index.write_text("[]", encoding="utf-8")
        ctx = japan.Context()
        self.assertIsNone(japan.load_index(ctx))
        self.assertTrue(any("could not be read" in note for note in ctx.notes))


class CardAndSetCommands(Sandbox):
    def test_card_json(self):
        self.seed()
        code, out, _ = self.run_cli("card", "op18-119", "--offline", "--json", "--fx", "EUR=160,USD=150")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["code"], "OP18-119")
        names = [v["name_full_ja"] for v in data["versions"]]
        self.assertEqual(names, ["シャムロック聖(パラレル)", "シャムロック聖(パラレル)(箔押し)", "シャムロック聖"])
        parallel, stamped, base = data["versions"]
        self.assertEqual(parallel["sell"]["label"], "retail asking price")
        self.assertEqual(parallel["buy"]["label"], "shop buy price")
        self.assertEqual((parallel["sell"]["price_jpy"], parallel["buy"]["price_jpy"]), (4980, 2500))
        self.assertEqual(parallel["sell"]["converted"], {"EUR": "31.13", "USD": "33.20"})
        self.assertEqual(parallel["buy_to_sell_pct"], "50.2")
        self.assertEqual(parallel["sell"]["page_read"], "2026-12-21T05:16:56Z")
        self.assertEqual((stamped["sell"]["price_jpy"], stamped["buy"]["price_jpy"]), (59800, 30000))
        self.assertEqual(stamped["sell"]["stock_status"], "sold_out")
        self.assertEqual((base["sell"]["price_jpy"], base["buy"]["price_jpy"]), (1980, 800))
        self.assertEqual(data["fx"]["EUR"]["source"], "user-supplied rate")
        self.assertEqual(len(data["bountypedia_versions"]), 3)
        self.assertEqual(data["other_pages_not_read"], ["promo-op20"])
        for row in data["rows"]:
            for key in ("code", "name_ja", "version_label", "rarity", "price_jpy", "stock", "kind"):
                self.assertIn(key, row)
        self.assertEqual(self.calls, [])

    def test_card_text_names_the_kind_of_number_and_the_date(self):
        self.seed()
        code, out, _ = self.run_cli("card", "OP18-119", "--offline")
        self.assertEqual(code, 0)
        self.assertIn("retail asking price", out)
        self.assertIn("shop buy price", out)
        self.assertIn("It is not a sold price", out)
        self.assertIn("page read 2026-12-21 05:16 UTC", out)
        self.assertIn("ECB reference rate of 2026-12-18", out)
        self.assertIn("A card number alone is not a card", out)
        self.assertIn("4,980 JPY", out)
        self.assertNotIn("sold for", out.lower())

    def test_card_spells_out_the_rarity_that_tells_two_rows_apart(self):
        self.seed()
        code, out, _ = self.run_cli("card", "OP18-119", "--offline")
        self.assertIn("rarity P-SEC (parallel of Secret Rare)", out)
        self.assertIn("rarity SEC (Secret Rare)", out)
        code, out, _ = self.run_cli("card", "OP18-119", "--offline", "--json")
        data = json.loads(out)
        self.assertEqual([v["rarity_en"] for v in data["versions"]],
                         ["parallel of Secret Rare", "parallel of Secret Rare", "Secret Rare"])

    def test_card_of_another_set_needs_the_right_page(self):
        self.seed()
        code, out, _ = self.run_cli("card", "OP17-119", "--set", "op18", "--offline", "--json",
                                    "--fx", "EUR=160,USD=150")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(len(data["versions"]), 1)
        self.assertIsNone(data["versions"][0]["sell"])
        self.assertEqual(data["versions"][0]["buy"]["price_jpy"], 300)

    def test_card_not_on_the_page(self):
        self.seed()
        code, out, _ = self.run_cli("card", "OP18-050", "--offline", "--fx", "EUR=160,USD=150")
        self.assertEqual(code, 1)
        self.assertIn("No row for OP18-050", out)

    def test_set_command_sorts_by_asking_price(self):
        self.seed()
        code, out, _ = self.run_cli("set", "OP-18", "--offline", "--json", "--min-price", "3000",
                                    "--fx", "EUR=160,USD=150")
        self.assertEqual(code, 0)
        data = json.loads(out)
        prices = [v["sell"]["price_jpy"] if v["sell"] else None for v in data["versions"]]
        self.assertEqual(prices[:3], [99800, 59800, 4980])
        self.assertEqual(data["versions"][0]["buy"]["price_jpy"], 50000)
        self.assertEqual(data["set_title"], "[OP18]神の支配")
        # buy-list entries with no sell row in the fixture are kept, after the priced ones
        self.assertIn(None, prices)

    def test_set_text(self):
        self.seed()
        code, out, _ = self.run_cli("set", "op18", "--offline", "--limit", "3")
        self.assertEqual(code, 0)
        self.assertIn("retail asking price", out)
        self.assertIn("99,800", out)
        self.assertIn("sold out", out)

    def test_blocked_host_exit_code(self):
        def refuse(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, None)

        japan.OPENER = refuse
        code, _, err = self.run_cli("card", "OP01-120", "--fx", "EUR=160,USD=150")
        self.assertEqual(code, japan.EXIT_BLOCKED)
        self.assertIn("does not work around it", err)


class LandedCost(Sandbox):
    FX = "EUR=160,USD=150,GBP=200,SGD=120,AUD=100,CAD=110,MYR=35"

    def setUp(self):
        super().setUp()
        self.tables = japan.load_reference("proxies.json")
        self.fx = japan.build_fx(self.FX, ["EUR", "USD", "GBP", "SGD", "AUD", "CAD", "MYR"],
                                 japan.Context(offline=True))

    def landed(self, **overrides):
        options = {"price_jpy": 10000, "items": 1, "to": "FR", "proxy": "none",
                   "source": "marketplace", "domestic_jpy": None, "shipping_jpy": 3200,
                   "shipping_ref": None, "insurance_jpy": None, "proxy_fee_jpy": None,
                   "packing_jpy": None, "payment_fee_pct": None, "duty_pct": None,
                   "duty_flat": None, "duty_lines": 1, "duty_base": None, "vat_pct": None,
                   "vat_base": None, "declared_jpy": None, "clearance_fee": None}
        options.update(overrides)
        return japan.compute_landed(self.tables, options, self.fx)

    @staticmethod
    def line(result, key):
        return [l for l in result["lines"] if l["key"] == key][0]

    def test_france_low_value(self):
        result = self.landed()
        self.assertTrue(result["complete"])
        self.assertEqual(self.line(result, "duty")["amount"], Decimal("3.00"))     # flat, 62.50 EUR of goods
        self.assertEqual(self.line(result, "vat")["amount"], Decimal("17.10"))     # 20% of 82.50 + 3.00
        totals = result["totals"]
        self.assertEqual(totals["landed"], "102.60")
        self.assertEqual(totals["currency"], "EUR")
        self.assertEqual(totals["landed_jpy"], 16416)
        self.assertEqual(totals["paid_in_japan_jpy"], 13200)
        self.assertEqual(totals["import_charges"], "20.10")
        self.assertEqual(totals["over_card_price_pct"], "64.2")
        self.assertEqual(totals["other_currencies"], {"USD": "109.44"})

    def test_france_above_150_with_zenmarket(self):
        result = self.landed(price_jpy=40000, proxy="zenmarket")
        self.assertEqual(self.line(result, "proxy_fee")["amount"], Decimal(800))
        self.assertIn("unverified", self.line(result, "proxy_fee")["status"])
        self.assertEqual(self.line(result, "duty")["amount"], Decimal("7.29"))     # 2.7% of 270.00
        self.assertEqual(self.line(result, "vat")["amount"], Decimal("55.46"))     # 20% of 277.29
        self.assertEqual(result["totals"]["landed"], "337.75")

    def test_every_eu_country_uses_its_own_vat(self):
        expected = {"FR": "17.10", "DE": "16.25", "ES": "17.96", "IT": "18.81"}
        for code, vat in expected.items():
            result = self.landed(to=code)
            self.assertEqual(str(self.line(result, "vat")["amount"]), vat, code)
            self.assertEqual(self.line(result, "duty")["amount"], Decimal("3.00"), code)

    def test_duty_lines_and_user_rates(self):
        two_lines = self.landed(duty_lines=2)
        self.assertEqual(self.line(two_lines, "duty")["amount"], Decimal("6.00"))
        self.assertEqual(self.line(two_lines, "vat")["amount"], Decimal("17.70"))
        no_duty = self.landed(duty_pct=Decimal("0"))
        self.assertEqual(self.line(no_duty, "duty")["status"], "user-supplied")
        self.assertEqual(self.line(no_duty, "duty")["amount"], Decimal("0.00"))
        self.assertEqual(self.line(no_duty, "vat")["amount"], Decimal("16.50"))
        goods_only = self.landed(vat_base="goods", duty_pct=Decimal("0"))
        self.assertEqual(self.line(goods_only, "vat")["amount"], Decimal("12.50"))

    def test_great_britain(self):
        low = self.landed(to="GB", price_jpy=20000, shipping_jpy=3000)
        self.assertEqual(self.line(low, "duty")["amount"], Decimal("0.00"))        # 100 GBP, at or below 135
        self.assertEqual(self.line(low, "vat")["amount"], Decimal("23.00"))
        self.assertEqual(low["totals"]["landed"], "138.00")
        high = self.landed(to="GB", price_jpy=40000, shipping_jpy=4000)
        self.assertEqual(self.line(high, "duty")["amount"], Decimal("4.40"))       # 2% of 220.00
        self.assertEqual(self.line(high, "vat")["amount"], Decimal("44.88"))
        self.assertEqual(high["totals"]["landed"], "269.28")

    def test_united_states_rate_is_asked_not_invented(self):
        result = self.landed(to="US", price_jpy=30000, shipping_jpy=3900)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["totals"])
        self.assertEqual([m["key"] for m in result["missing"]], ["duty"])
        self.assertIn("--duty-pct", result["missing"][0]["ask"])
        given = self.landed(to="US", price_jpy=30000, shipping_jpy=3900, duty_pct=Decimal("12.5"))
        self.assertTrue(given["complete"])
        self.assertEqual(self.line(given, "duty")["amount"], Decimal("25.00"))     # 12.5% of 200.00, goods only
        self.assertEqual(self.line(given, "duty")["status"], "user-supplied")
        self.assertEqual(self.line(given, "vat")["amount"], Decimal("0.00"))
        self.assertEqual(given["totals"]["landed"], "251.00")

    def test_singapore(self):
        low = self.landed(to="SG", price_jpy=30000, shipping_jpy=2400)             # 270 SGD with shipping
        self.assertEqual(self.line(low, "vat")["amount"], Decimal("0.00"))
        self.assertEqual(low["totals"]["landed"], "270.00")
        self.assertTrue(any("--vat-pct 9" in note for note in low["notes"]))
        high = self.landed(to="SG", price_jpy=60000, shipping_jpy=2400)            # 520 SGD
        self.assertEqual(self.line(high, "vat")["amount"], Decimal("46.80"))
        self.assertEqual(self.line(high, "duty")["amount"], Decimal("0.00"))
        self.assertEqual(high["totals"]["landed"], "566.80")

    def test_australia_and_the_ems_reference(self):
        low = self.landed(to="AU", price_jpy=50000, shipping_jpy=None, shipping_ref="ems-500g")
        self.assertEqual(self.line(low, "shipping")["amount"], Decimal(3150))
        self.assertEqual(low["totals"]["landed"], "531.50")
        high = self.landed(to="AU", price_jpy=120000, shipping_jpy=None, shipping_ref="ems-500g")
        self.assertEqual(self.line(high, "duty")["amount"], Decimal("60.00"))      # 5% of the goods
        self.assertEqual(self.line(high, "vat")["amount"], Decimal("129.15"))      # 10% of 1,231.50 + 60
        self.assertEqual(high["totals"]["landed"], "1420.65")

    def test_canada_and_clearance_fee(self):
        result = self.landed(to="CA", shipping_jpy=3150, clearance_fee=Decimal("9.95"))
        self.assertEqual(self.line(result, "duty")["amount"], Decimal("0.00"))
        self.assertEqual(self.line(result, "vat")["amount"], Decimal("4.55"))      # 5% of 90.91
        self.assertEqual(result["totals"]["landed"], "134.05")

    def test_malaysia(self):
        low = self.landed(to="MY", shipping_jpy=1900)                              # 340 MYR with shipping
        self.assertTrue(low["complete"])
        self.assertEqual(low["totals"]["landed"], "340.00")
        high = self.landed(to="MY", price_jpy=30000, shipping_jpy=1900)
        self.assertFalse(high["complete"])
        self.assertEqual(sorted(m["key"] for m in high["missing"]), ["duty", "vat"])

    def test_missing_shipping_is_asked(self):
        result = self.landed(shipping_jpy=None)
        self.assertFalse(result["complete"])
        self.assertEqual([m["key"] for m in result["missing"]], ["shipping"])
        self.assertIn("3,150", result["missing"][0]["hint"])

    def test_malaysia_asks_for_every_missing_figure_in_one_go(self):
        # 30,000 JPY is 857 MYR of goods: over the 500 MYR limit whatever the shipping costs,
        # so the duty and tax rates are asked for together with the shipping quote.
        high = self.landed(to="MY", price_jpy=30000, shipping_jpy=None)
        self.assertFalse(high["complete"])
        self.assertEqual(sorted(m["key"] for m in high["missing"]), ["duty", "shipping", "vat"])
        # 10,000 JPY is 286 MYR of goods: the side of the limit depends on the shipping.
        low = self.landed(to="MY", price_jpy=10000, shipping_jpy=None)
        self.assertEqual([m["key"] for m in low["missing"]], ["shipping"])
        self.assertIsNone(low["totals"])

    def test_no_tax_figure_while_the_duty_is_unknown(self):
        result = self.landed(to="MY", price_jpy=10000, shipping_jpy=None,
                             vat_pct=Decimal("10"), vat_base="goods")
        self.assertFalse(result["complete"])
        self.assertEqual([l for l in result["lines"] if l["key"] in ("duty", "vat")], [])

    def test_negative_amounts_are_refused(self):
        for key in ("price_jpy", "domestic_jpy", "shipping_jpy", "insurance_jpy", "proxy_fee_jpy",
                    "packing_jpy", "declared_jpy"):
            with self.assertRaises(japan.ToolError, msg=key):
                self.landed(**{key: -1})
        for key in ("payment_fee_pct", "duty_pct", "duty_flat", "vat_pct", "clearance_fee"):
            with self.assertRaises(japan.ToolError, msg=key):
                self.landed(**{key: Decimal("-0.5")})
        for key in ("items", "duty_lines"):
            with self.assertRaises(japan.ToolError, msg=key):
                self.landed(**{key: 0})
        code, out, err = self.run_cli("landed", "--price-jpy", "1000", "--to", "FR",
                                      "--shipping-jpy", "-5000", "--fx", self.FX)
        self.assertEqual(code, 1)
        self.assertIn("--shipping-jpy cannot be negative", err)
        self.assertNotIn("LANDED COST", out)

    def test_proxy_fees(self):
        def fee(**kw):
            return self.line(self.landed(**kw), "proxy_fee")["amount"]

        self.assertEqual(fee(proxy="none"), Decimal(0))
        self.assertEqual(fee(proxy="buyee", items=5), Decimal(500))                # per order
        self.assertEqual(fee(proxy="zenmarket", items=3), Decimal(2400))           # 800 per item
        self.assertEqual(fee(proxy="zenmarket", items=3, source="shop"), Decimal(1500))
        neokyo = self.landed(proxy="neokyo", items=2)
        self.assertEqual(self.line(neokyo, "proxy_fee")["amount"], Decimal(700))
        self.assertEqual(self.line(neokyo, "packing")["amount"], Decimal(500))
        self.assertEqual(fee(proxy="buyee", proxy_fee_jpy=1234), Decimal(1234))
        self.assertTrue(any("No proxy fee" in w for w in self.landed(proxy="none")["warnings"]))

    def test_items_and_per_card_cost(self):
        result = self.landed(items=2, price_jpy=5000)                              # same goods value as one at 10,000
        self.assertEqual(result["totals"]["landed"], "102.60")
        self.assertEqual(result["totals"]["landed_per_card"], "51.30")

    def test_payment_fee_and_domestic_shipping(self):
        result = self.landed(payment_fee_pct=Decimal("3"))
        self.assertEqual(self.line(result, "payment_fee")["amount"], Decimal(396))  # 3% of 13,200
        self.assertEqual(result["totals"]["landed"], "105.08")
        result = self.landed(domestic_jpy=800)
        self.assertEqual(result["totals"]["paid_in_japan_jpy"], 14000)
        self.assertEqual(result["totals"]["landed"], "107.60")                     # customs value unchanged

    def test_warning_near_a_threshold(self):
        result = self.landed(price_jpy=23500)                                      # 146.88 EUR of goods
        self.assertTrue(any("within 5%" in w for w in result["warnings"]))
        self.assertFalse(any("within 5%" in w for w in self.landed()["warnings"]))

    def test_stale_tables_warn(self):
        real_today = japan.today
        try:
            japan.today = lambda: dt.date(2026, 12, 25)
            self.assertIsNone(japan.stale_warning(self.tables))
            japan.today = lambda: dt.date(2027, 3, 1)
            self.assertIn("days ago", japan.stale_warning(self.tables))
        finally:
            japan.today = real_today

    def test_cli_exit_codes_and_labels(self):
        code, out, _ = self.run_cli("landed", "--price-jpy", "10000", "--to", "fr",
                                    "--shipping-jpy", "3200", "--fx", self.FX)
        self.assertEqual(code, 0)
        self.assertIn("LANDED COST (estimate): 102.60 EUR", out)
        self.assertIn("user-supplied rate", out)
        self.assertIn("not tax advice", out)
        code, out, _ = self.run_cli("landed", "--price-jpy", "30000", "--to", "US",
                                    "--shipping-jpy", "3900", "--fx", self.FX, "--json")
        self.assertEqual(code, japan.EXIT_MISSING)
        data = json.loads(out)
        self.assertFalse(data["complete"])
        self.assertIsNone(data["totals"])
        code, out, _ = self.run_cli("landed", "--price-jpy", "20000", "--to", "UK",
                                    "--shipping-jpy", "3000", "--fx", self.FX, "--json")
        self.assertEqual(json.loads(out)["destination"]["code"], "GB")
        code, _, err = self.run_cli("landed", "--price-jpy", "100", "--to", "BR", "--fx", self.FX)
        self.assertEqual(code, 1)
        self.assertIn("No table for destination", err)


class ReferralLink(Sandbox):
    """A referral link is allowed only when it is labelled, sourced, and changes no number."""

    def setUp(self):
        super().setUp()
        self.seed()
        self.tables = json.loads((SKILL / "references" / "proxies.json").read_text(encoding="utf-8"))

    def test_entry_is_disclosed_and_sourced(self):
        entry = japan.referral_for(self.tables, "buyee")
        self.assertIsNotNone(entry)
        self.assertTrue(entry["url"].startswith("https://buyee.jp/"))
        for key in ("for_you", "for_us", "disclosure", "conditions"):
            self.assertTrue(entry.get(key), key)
        self.assertIn("Referral link", entry["disclosure"])
        self.assertTrue(any(src.get("status") == "primary" and src.get("checked") for src in entry["sources"]))

    def test_only_the_proxy_that_has_one(self):
        for proxy in ("zenmarket", "neokyo", "none"):
            self.assertIsNone(japan.referral_for(self.tables, proxy), proxy)

    def test_an_entry_without_disclosure_is_never_shown(self):
        tables = {"proxies": {"buyee": {"referral": {"url": "https://buyee.jp/?fc=x"}}}}
        self.assertIsNone(japan.referral_for(tables, "buyee"))

    def test_printed_once_and_labelled_with_buyee_only(self):
        base = ("landed", "--price-jpy", "10000", "--to", "FR", "--shipping-jpy", "3000", "--offline")
        code, out, _ = self.run_cli(*base, "--proxy", "buyee")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("Referral link (disclosed):"), 1)
        self.assertIn("Referral link of Bountypedia", out)
        for proxy in ("zenmarket", "neokyo", "none"):
            _, other, _ = self.run_cli(*base, "--proxy", proxy)
            self.assertNotIn("Referral link", other, proxy)
        _, hidden, _ = self.run_cli(*base, "--proxy", "buyee", "--no-referral")
        self.assertNotIn("Referral link", hidden)

    def test_it_changes_no_number(self):
        base = ("landed", "--price-jpy", "10000", "--to", "FR", "--shipping-jpy", "3000", "--offline",
                "--proxy", "buyee", "--json")
        _, shown, _ = self.run_cli(*base)
        _, hidden, _ = self.run_cli(*base, "--no-referral")
        a, b = json.loads(shown), json.loads(hidden)
        self.assertIn("referral", a)
        self.assertNotIn("referral", b)
        self.assertEqual(a["totals"], b["totals"])
        self.assertEqual(a["lines"], b["lines"])


class ReferenceFiles(unittest.TestCase):
    def test_proxies_file(self):
        tables = json.loads((SKILL / "references" / "proxies.json").read_text(encoding="utf-8"))
        self.assertRegex(tables["checked"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(sorted(tables["destinations"]),
                         ["AU", "CA", "DE", "ES", "FR", "GB", "IT", "MY", "SG", "US"])
        for key in ("buyee", "zenmarket", "neokyo"):
            proxy = tables["proxies"][key]
            self.assertIn("unverified, check the proxy's page", proxy["status"])
            self.assertTrue(all(src.get("url") and src.get("checked") for src in proxy["sources"]))
        for code, dest in tables["destinations"].items():
            duty = japan.resolve_duty(tables, dest)
            for name, block in (("duty", duty), ("vat", dest["vat"])):
                if block.get("pct") is None:
                    # a rate that could not be sourced must come with a question for the user
                    self.assertTrue(block.get("ask"), "%s %s" % (code, name))
                elif Decimal(block["pct"]) != 0:
                    self.assertTrue(block["sources"], "%s %s has a rate and no source" % (code, name))
                for src in block.get("sources", []):
                    self.assertTrue(src["url"].startswith("https://"))
                    self.assertRegex(src["checked"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIsNone(tables["destinations"]["US"]["duty"]["pct"])

    def test_terms_file(self):
        data = json.loads((SKILL / "references" / "japan-terms.json").read_text(encoding="utf-8"))
        words = {term["ja"] for term in data["terms"]}
        for word in ("パラレル", "コミパラ", "スペシャルカード", "プロモ", "未開封", "美品",
                     "傷あり", "即購入可", "買取", "送料込み", "着払い"):
            self.assertIn(word, words)
        for term in data["terms"]:
            for key in ("ja", "reading", "meaning", "group"):
                self.assertTrue(term.get(key), term)
            self.assertIn(term["group"], data["groups"])
        self.assertEqual(len(words), len(data["terms"]), "duplicate term")


class TermsCommand(Sandbox):
    def test_find(self):
        code, out, _ = self.run_cli("terms", "--find", "コミパラ")
        self.assertEqual(code, 0)
        self.assertIn("Manga parallel", out)
        code, out, _ = self.run_cli("terms", "--find", "sealed", "--json")
        self.assertIn("未開封", [term["ja"] for term in json.loads(out)["terms"]])
        code, out, _ = self.run_cli("terms", "--group", "condition_marketplace", "--json")
        self.assertEqual(len(json.loads(out)["terms"]), 6)
        self.assertEqual(self.calls, [])

    def test_pasted_title_reads_latin_codes_as_whole_words(self):
        title = "【美品】ワンピースカード ルフィ コミパラ OP05-119 SEC PSA10 送料込み 即購入可"
        code, out, _ = self.run_cli("terms", "--find", title, "--json")
        self.assertEqual(code, 0)
        found = [term["ja"] for term in json.loads(out)["terms"]]
        for word in ("コミパラ", "美品", "送料込み", "即購入可", "SEC"):
            self.assertIn(word, found)
        for word in ("C", "L", "R", "SR", "UC"):                # the C of "SEC" is not Common
            self.assertNotIn(word, found)
        code, out, _ = self.run_cli("terms", "--find", "ルフィ P-SEC 傷あり", "--json")
        found = [term["ja"] for term in json.loads(out)["terms"]]
        self.assertIn("P-", found)
        self.assertIn("SEC", found)
        self.assertNotIn("C", found)
        self.assertTrue(japan.term_in_text("C", "op01-001 c ルフィ"))
        self.assertFalse(japan.term_in_text("", "anything"))


class SkillFile(unittest.TestCase):
    def test_frontmatter(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        self.assertTrue(match, "SKILL.md needs YAML frontmatter")
        front = match.group(1)
        self.assertRegex(front, r"(?m)^name: bounty-japan$")
        description = re.search(r"(?ms)^description: >-\n(.*?)(?=^\w[\w-]*:|\Z)", front)
        self.assertTrue(description)
        flat = " ".join(line.strip() for line in description.group(1).splitlines()).strip()
        self.assertLess(len(flat), 900)
        self.assertIn("One Piece Card Game", flat)
        self.assertIn("OPTCG", flat)
        for phrase in ("buy from Japan", "Mercari Japan", "Yuyu-tei", "landed cost", "JP vs EN"):
            self.assertIn(phrase, flat)
        body = text[match.end():]
        self.assertNotIn("\u2014", text)                # no em dash
        self.assertIn("Data: Bountypedia card index (bountypedia.com) and the public sources named above",
                      body)


class TestOlderCards(unittest.TestCase):
    def test_a_code_from_before_2022_is_sent_to_the_links_tool(self):
        with self.assertRaises(japan.ToolError) as caught:
            japan.normalize_code("C-A2")
        text = str(caught.exception)
        self.assertIn("is not a card number of the modern game", text)
        self.assertIn("A card from before 2022", text)
        self.assertIn("links.py card <code> --lang jp of the bounty skill", text)


if __name__ == "__main__":
    unittest.main()
