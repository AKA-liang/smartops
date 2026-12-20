import base64
import importlib.util
import json
import os
import tempfile
import time
import types
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).parent))

if importlib.util.find_spec("apscheduler") is None:
    apscheduler_module = types.ModuleType("apscheduler")
    schedulers_module = types.ModuleType("apscheduler.schedulers")
    background_module = types.ModuleType("apscheduler.schedulers.background")
    triggers_module = types.ModuleType("apscheduler.triggers")
    cron_module = types.ModuleType("apscheduler.triggers.cron")

    class _DummyBackgroundScheduler:
        def __init__(self, *args, **kwargs):
            self.running = False
            self._jobs = []

        def add_job(self, *args, **kwargs):
            self._jobs.append(types.SimpleNamespace(id=kwargs.get("id", ""), next_run_time=None))

        def start(self):
            self.running = True

        def shutdown(self, wait=False):
            self.running = False

        def get_jobs(self):
            return self._jobs

    class _DummyCronTrigger:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    background_module.BackgroundScheduler = _DummyBackgroundScheduler
    cron_module.CronTrigger = _DummyCronTrigger
    sys.modules["apscheduler"] = apscheduler_module
    sys.modules["apscheduler.schedulers"] = schedulers_module
    sys.modules["apscheduler.schedulers.background"] = background_module
    sys.modules["apscheduler.triggers"] = triggers_module
    sys.modules["apscheduler.triggers.cron"] = cron_module

import chanmama_client as chanmama_client_module
from chanmama_client import APIError, ChanmamaClient, RateLimitError
from service.categories import (
    product_category_keywords,
    product_category_names,
    extract_product_top_categories,
    extract_star_top_categories,
)
try:
    from service import sync as sync_module
    from service.sync import ChanmamaSyncService
except ModuleNotFoundError as exc:
    sync_module = None
    ChanmamaSyncService = None
    SYNC_IMPORT_ERROR = exc
else:
    SYNC_IMPORT_ERROR = None


CAPTURE_DIR = Path(__file__).parent / "capture"


def _har_json(path: Path, needle: str) -> list[dict]:
    har = json.loads(path.read_text(encoding="utf-8"))
    for entry in har["log"]["entries"]:
        if needle not in entry["request"]["url"]:
            continue
        content = entry["response"]["content"]
        text = content.get("text", "")
        if content.get("encoding") == "base64":
            text = base64.b64decode(text).decode("utf-8")
        return json.loads(text)["data"]
    raise AssertionError(f"{needle} not found in {path}")


class OfficialCategoryTests(unittest.TestCase):
    def test_product_category_har_matches_official_26(self):
        if not (CAPTURE_DIR / "full_1.har").exists():
            self.skipTest("full_1.har is not included in this runtime")
        data = _har_json(CAPTURE_DIR / "full_1.har", "/v1/product/categoryV7")
        top = extract_product_top_categories(data)
        self.assertEqual(26, len(top))
        self.assertEqual(product_category_names(), [item["name"] for item in top])

    def test_star_category_har_matches_expected_content_tree(self):
        if not (CAPTURE_DIR / "full_1.har").exists():
            self.skipTest("full_1.har is not included in this runtime")
        data = _har_json(CAPTURE_DIR / "full_1.har", "/v1/common/starCategory")
        top = extract_star_top_categories(data)
        self.assertEqual(29, len(top))
        self.assertIn("时尚", top)
        self.assertIn("萌宠", top)

    def test_runtime_keywords_are_limited_per_category(self):
        groups = product_category_keywords(max_keywords=2)
        self.assertEqual(26, len(groups))
        self.assertEqual(["服饰内衣", "女装"], groups["服饰内衣"])
        self.assertTrue(all(1 <= len(keywords) <= 2 for keywords in groups.values()))


class _RateLimitedClient:
    def product_hot_rank(self, *args, **kwargs):
        raise RateLimitError("限流/权限: 您访问太频繁了，请先休息一下。 (errCode=80000)")


def _minimal_sync_service(tmp: str):
    session_file = Path(tmp) / "session.json"
    session_file.write_text("{}", encoding="utf-8")
    svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
    svc.session_file = session_file
    svc.cooldown_file = Path(tmp) / "cooldown.json"
    svc._task_locks = {
        "collector": __import__("threading").Lock(),
        "product_rank": __import__("threading").Lock(),
        "daren": __import__("threading").Lock(),
        "aweme": __import__("threading").Lock(),
        "shop": __import__("threading").Lock(),
        "live": __import__("threading").Lock(),
        "pipeline": __import__("threading").Lock(),
    }
    return svc


class _FakeWriteSession:
    def __init__(self):
        self.commits = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def commit(self):
        self.commits += 1


class ProductHotRankTests(unittest.TestCase):
    @unittest.skipIf(sync_module is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_beijing_iso_treats_naive_db_time_as_utc(self):
        value = datetime(2026, 6, 23, 5, 21, 51)

        self.assertEqual("2026-06-23T13:21:51+08:00", sync_module.beijing_iso(value))

    def test_client_product_hot_rank_uses_candidate_endpoint_with_metadata(self):
        client = ChanmamaClient.__new__(ChanmamaClient)
        calls = []

        def _get(path, params=None):
            calls.append(("GET", path, params or {}))
            raise APIError("404 Client Error")

        def _post(path, json_data=None):
            calls.append(("POST", path, json_data or {}))
            return {"data": {"list": [{"promotion_id": "p1", "title": "hot product"}]}}

        client.get = _get
        client.post = _post

        result = client.product_hot_rank("22", page=1, size=100)

        self.assertEqual([
            ("GET", "/v6/board/home/rank/yesterdaySaleRank"),
            ("GET", "/v6/board/home/rank/yesterdayHotRank"),
            ("GET", "/v7/board/choose/product/dayRank"),
            ("GET", "/v1/product/category/rank"),
            ("POST", "/v1/product/category/rank"),
        ], [(method, path) for method, path, _params in calls])
        self.assertEqual("/v1/product/category/rank", result["_rank_source"]["endpoint"])
        self.assertEqual("22", result["_rank_source"]["category_id"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_product_hot_rank_items_normalize_official_rank_response(self):
        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)

        ranked = svc._rank_product_hot_items({
            "data": {
                "list": [
                    {
                        "promotion_id": "p1",
                        "title": "hot product",
                        "price": "19.9",
                        "amount_text_cmm_ind": "1234.5",
                        "order_count": "88",
                        "day_order_count": "12",
                        "shop": {"shop_id": "s1", "shop_name": "shop one"},
                    }
                ]
            }
        }, "category", top_n=100)

        self.assertEqual(1, len(ranked))
        self.assertEqual("p1", ranked[0]["promotion_id"])
        self.assertEqual("hot product", ranked[0]["title"])
        self.assertEqual(1234.5, ranked[0]["day30_amount"])
        self.assertEqual(88, ranked[0]["day30_volume"])
        self.assertEqual(12, ranked[0]["day_volume"])
        self.assertEqual(sync_module.PRODUCT_RANK_SOURCE, ranked[0]["source"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_sync_product_rank_uses_official_rank_not_video_search(self):
        class _OfficialProductClient:
            def __init__(self):
                self.calls = []

            def product_hot_rank(self, **kwargs):
                self.calls.append(kwargs)
                return {
                    "data": {
                        "list": [
                            {
                                "promotion_id": "p1",
                                "title": "official hot product",
                                "price": "9.9",
                                "day30_amount": "100",
                                "day30_volume": "12",
                            }
                        ]
                    },
                    "_rank_source": {"endpoint": "/v1/product/category/rank"},
                }

            def aweme_search(self, *args, **kwargs):
                raise AssertionError("product rank must not use video search")

            def product_detail(self, *args, **kwargs):
                raise AssertionError("product rank must not fetch product detail one by one")

        with patch.dict(os.environ, {
            "CHANMAMA_PRODUCT_RANK_CATEGORY_BATCH_LIMIT": "1",
            "CHANMAMA_PRODUCT_RANK_TOP_N": "100",
            "CHANMAMA_CATEGORY_DELAY_MIN_SECONDS": "0",
            "CHANMAMA_CATEGORY_DELAY_MAX_SECONDS": "0",
        }):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)
                client = _OfficialProductClient()
                writes = {"snapshots": [], "products": []}
                fake_session = _FakeWriteSession()
                svc._get_client = lambda: client
                svc.product_rank_category_counts = lambda target_date: {}
                svc._session = lambda: fake_session
                svc._replace_rank_snapshot = lambda s, rank_date, category, ranked: writes["snapshots"].append((rank_date, category, ranked))
                svc._upsert_product_row = lambda s, product, rank_date: writes["products"].append((rank_date, product))
                svc._log_start = lambda *args, **kwargs: 1
                svc._log_end = lambda *args, **kwargs: None

                result = svc.sync_product_rank(target_date=date(2026, 6, 22), only_missing=True, use_collector_lock=False)

        self.assertEqual("ok", result["status"])
        self.assertEqual(1, result["categories"])
        self.assertEqual(1, result["products"])
        self.assertEqual(1, len(client.calls))
        self.assertEqual("22", client.calls[0]["category_id"])
        self.assertEqual(1, len(writes["snapshots"]))
        self.assertEqual(1, len(writes["products"]))
        self.assertEqual(1, fake_session.commits)

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_sync_product_rank_reports_unsupported_when_hot_rank_missing(self):
        class _UnsupportedClient:
            def product_hot_rank(self, **kwargs):
                raise APIError("product hot rank endpoint unavailable: all candidates returned 404")

            def aweme_search(self, *args, **kwargs):
                raise AssertionError("product rank must not fall back to video search")

        with patch.dict(os.environ, {
            "CHANMAMA_PRODUCT_RANK_CATEGORY_BATCH_LIMIT": "1",
            "CHANMAMA_CATEGORY_DELAY_MIN_SECONDS": "0",
            "CHANMAMA_CATEGORY_DELAY_MAX_SECONDS": "0",
        }):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)
                svc._get_client = lambda: _UnsupportedClient()
                svc.product_rank_category_counts = lambda target_date: {}
                svc._log_start = lambda *args, **kwargs: 1
                svc._log_end = lambda *args, **kwargs: None

                result = svc.sync_product_rank(target_date=date(2026, 6, 22), only_missing=True, use_collector_lock=False)

        self.assertEqual("unsupported_or_endpoint_not_found", result["status"])
        self.assertEqual(0, result["products"])
        self.assertIn("product hot rank endpoint unavailable", result["last_error"])


class RateLimitStopTests(unittest.TestCase):
    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_global_collector_lock_blocks_module_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _minimal_sync_service(tmp)
            svc._task_locks["collector"].acquire()

            result = svc.sync_product_rank(target_date=date(2026, 6, 21), only_missing=True)

            self.assertEqual("running", result["status"])
            self.assertEqual("product_rank", result["task"])
            self.assertEqual("collector task already running", result["reason"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_product_rank_rate_limit_stops_and_sets_cooldown(self):
        with patch.dict(os.environ, {"CHANMAMA_RATE_LIMIT_BACKOFF_SECONDS": "1800,3600,7200"}):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)
                svc._get_client = lambda: _RateLimitedClient()
                svc.product_rank_category_counts = lambda target_date: {}
                svc._log_start = lambda *args, **kwargs: 1
                svc._log_end = lambda *args, **kwargs: None

                result = svc.sync_product_rank(target_date=date(2026, 6, 21), only_missing=True)

                self.assertEqual("rate_limited", result["status"])
                self.assertEqual("product_rank", result["limited_at"]["module"])
                cooldown = svc.get_cooldown_status()
                self.assertTrue(cooldown["active"])
                self.assertIn("80000", cooldown["reason"])
                self.assertEqual(1, cooldown["consecutive_rate_limits"])
                self.assertEqual(1, cooldown["backoff_level"])
                self.assertEqual(1800, cooldown["cooldown_seconds"])

    @unittest.skipIf(sync_module is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_watchdog_targets_yesterday_after_daily_cron(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = _minimal_sync_service(tmp)
            svc.has_successful_pipeline = lambda target_date: False
            called = {}

            def _run_daily_pipeline(*args, **kwargs):
                called.update(kwargs)
                return {"status": "ok"}

            svc.run_daily_pipeline = _run_daily_pipeline

            with patch.object(sync_module, "_cst_today", return_value=date(2026, 6, 23)):
                result = svc.ensure_daily_pipeline(force=True)

            self.assertEqual("ok", result["status"])
            self.assertEqual(date(2026, 6, 22), called["target_date"])
            self.assertEqual("watchdog", called["trigger_type"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_pipeline_safe_mode_defaults_to_full_serial_group_scope(self):
        with patch.dict(os.environ, {
            "CHANMAMA_PIPELINE_AWEME_KEYWORD_LIMIT": "",
            "CHANMAMA_AWEME_KEYWORD_LIMIT": "",
            "CHANMAMA_PIPELINE_DAREN_KEYWORD_LIMIT": "",
            "CHANMAMA_PIPELINE_SHOP_GROUP_LIMIT": "",
            "CHANMAMA_PIPELINE_LIVE_GROUP_LIMIT": "",
        }):
            svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
            limits = svc._pipeline_mode_limits("safe")

        self.assertEqual(26, limits["aweme"]["keyword_limit"])
        self.assertEqual(29, limits["daren"]["keyword_limit"])
        self.assertEqual(26, limits["shop"]["group_limit"])
        self.assertEqual(len(sync_module.LIVE_RANK_DEFAULT_PRODUCT_CATEGORIES), limits["live"]["group_limit"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_aweme_title_is_clipped_to_mysql_safe_length(self):
        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
        title = "很长的标题" * 200

        candidate = svc._aweme_rank_candidate(
            {"aweme_id": "a1", "title": title},
            category_group="食品饮料",
            category_source="keyword",
            category_confidence=sync_module.Decimal("0.70"),
        )

        self.assertIsNotNone(candidate)
        self.assertLessEqual(len(candidate["title"]), 500)

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_daren_count_treats_dash_as_zero(self):
        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)

        self.assertEqual(0, svc._daren_count("-"))
        self.assertEqual(0, svc._daren_count("-2147483648"))
        self.assertEqual(1234, svc._daren_count("1234"))

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_latest_task_error_ignores_stale_errors_after_success(self):
        class FakeQuery:
            def __init__(self, row):
                self.row = row

            def filter(self, *args, **kwargs):
                return self

            def order_by(self, *args, **kwargs):
                return self

            def first(self):
                return self.row

        class FakeSession:
            def __init__(self, row):
                self.row = row

            def query(self, *args, **kwargs):
                return FakeQuery(self.row)

        class FakeContext:
            def __init__(self, row):
                self.row = row

            def __enter__(self):
                return FakeSession(self.row)

            def __exit__(self, *args):
                return False

        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
        svc._session = lambda: FakeContext(types.SimpleNamespace(status="success", error_msg="old error"))
        self.assertIsNone(svc._latest_task_error(["aweme_keyword"]))

        svc._session = lambda: FakeContext(types.SimpleNamespace(status="error", error_msg="current error"))
        self.assertEqual("current error", svc._latest_task_error(["aweme_keyword"]))

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_daily_collection_satisfied_treats_daren_as_filtered_snapshot(self):
        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
        svc.coverage_report = lambda rank_date: {
            "modules": {
                "product_rank": {"complete_groups": 26, "expected_groups": 26},
                "aweme": {"complete_groups": 26, "expected_groups": 26},
                "shop": {"complete_groups": 26, "expected_groups": 26},
                "live": {"complete_groups": 16, "expected_groups": 16},
                "daren": {"complete_groups": 0, "expected_groups": 29, "saved": 208},
            }
        }

        self.assertTrue(svc._daily_collection_satisfied(date(2026, 6, 22)))

    @unittest.skipIf(sync_module is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_delay_ranges_are_layered(self):
        with patch.object(sync_module.random, "uniform", return_value=700) as uniform_mock, \
             patch.object(sync_module.time, "sleep") as sleep_mock:
            svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
            svc._pipeline_delay({"step_delay_min": 600, "step_delay_max": 1200})
            uniform_mock.assert_called_with(600, 1200)
            sleep_mock.assert_called_with(700)

        with patch.object(sync_module.random, "uniform", return_value=75) as uniform_mock, \
             patch.object(sync_module.time, "sleep") as sleep_mock:
            sync_module._sleep_between(60, 90)
            uniform_mock.assert_called_with(60.0, 90.0)
            sleep_mock.assert_called_with(75)

        with patch.object(sync_module.random, "uniform", return_value=35) as uniform_mock, \
             patch.object(sync_module.time, "sleep") as sleep_mock:
            sync_module._sleep_between(20, 60)
            uniform_mock.assert_called_with(20.0, 60.0)
            sleep_mock.assert_called_with(35)

    def test_client_request_rate_limit_uses_base_and_jitter_range(self):
        client = ChanmamaClient.__new__(ChanmamaClient)
        client.rate_limit = 10
        client._last_request = 100
        chanmama_client_module._GLOBAL_LAST_REQUEST = 100
        with patch.dict(os.environ, {
            "CHANMAMA_REQUEST_JITTER_MIN_SECONDS": "5",
            "CHANMAMA_REQUEST_JITTER_MAX_SECONDS": "10",
        }), patch.object(chanmama_client_module.time, "time", side_effect=[105, 105]), \
             patch.object(chanmama_client_module.random, "uniform", return_value=7) as uniform_mock, \
             patch.object(chanmama_client_module.time, "sleep") as sleep_mock:
            client._rate_limit()

        self.assertEqual([call.args[0] for call in sleep_mock.call_args_list], [5, 7])
        uniform_mock.assert_called_with(5.0, 10.0)

    def test_client_live_rank_uses_captured_official_endpoint(self):
        client = ChanmamaClient.__new__(ChanmamaClient)
        calls = []

        def _get(path, params=None):
            calls.append((path, params or {}))
            return {"data": []}

        client.get = _get
        client.live_rank_hours("2026-06-22")
        client.live_rank_official(product_category="总榜", timestamp=1782140400, page=2, size=50)

        self.assertEqual("/v5/douyin/live/rank/official/hours", calls[0][0])
        self.assertEqual({"date": "2026-06-22"}, calls[0][1])
        self.assertEqual("/v5/douyin/live/rank/official", calls[1][0])
        self.assertEqual("总榜", calls[1][1]["product_category"])
        self.assertEqual("1782140400", calls[1][1]["timestamp"])
        self.assertEqual("2", calls[1][1]["page"])
        self.assertEqual("50", calls[1][1]["size"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_live_rank_categories_use_api_taxonomy_without_business_mapping(self):
        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)

        categories = svc._extract_live_rank_categories({
            "product_category": ["总榜", "女装", "女装", {"name": "珠光宝气"}],
        })
        self.assertEqual(["总榜", "女装", "珠光宝气"], categories)

        groups = svc._live_rank_coverage_groups({"新直播类目": 12, "女装": 100})
        self.assertIn("总榜", groups)
        self.assertIn("女装", groups)
        self.assertIn("新直播类目", groups)

        svc._expected_top_n = lambda module: 100
        svc._rank_group_counts = lambda model, group_attr, rank_date: {"总榜": 100, "女装": 12}
        pending = svc._pending_live_category_items(date(2026, 6, 22), ["总榜", "女装", "珠光宝气"], limit=0)
        self.assertEqual(["女装", "珠光宝气"], pending)

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_live_rank_candidate_parses_official_rank_fields(self):
        svc = ChanmamaSyncService.__new__(ChanmamaSyncService)

        candidate = svc._live_rank_candidate({
            "room_id": "room-1",
            "room_title": "live title",
            "author_id": "author-1",
            "nickname": "主播",
            "amount_text_cmm_ind": "1000万+",
            "volume_text": "2.5w~5w",
            "live_room_status": 2,
            "category_source": "live_rank_official",
            "category_confidence": "0.85",
        }, "零食特产")

        self.assertIsNotNone(candidate)
        self.assertEqual("room-1", candidate["room_id"])
        self.assertEqual("live title", candidate["title"])
        self.assertEqual(Decimal("10000000"), candidate["sales_amount"])
        self.assertEqual(50000, candidate["sales_volume"])
        self.assertEqual("live_rank_official", candidate["category_source"])
        self.assertEqual("live_rank_official_v1", candidate["category_version"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_live_rank_endpoint_404_is_reported_not_faked(self):
        class _LiveClient404:
            def live_rank_hours(self, rank_date):
                return {"data": [1782140400]}

            def live_rank_official(self, **kwargs):
                raise Exception("404 Client Error: Not Found for url: https://api-service.chanmama.com/v5/douyin/live/rank/official")

        with tempfile.TemporaryDirectory() as tmp:
            svc = _minimal_sync_service(tmp)
            svc._get_client = lambda: _LiveClient404()
            svc._cooldown_guard = lambda: None
            svc._log_start = lambda *args, **kwargs: 1
            svc._log_end = lambda *args, **kwargs: None

            result = svc.sync_live(
                target_date=date(2026, 6, 22),
                group_limit=1,
                pages=1,
                page_size=50,
                use_collector_lock=False,
            )

        self.assertEqual("unsupported_or_endpoint_not_found", result["status"])
        self.assertEqual("douyin_live_rank_official", result["source"])
        self.assertIn("live_rank_categories", result["errors"])
        self.assertEqual(0, result["ranked"])

    @unittest.skipIf(sync_module is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_aweme_text_is_clipped_to_storage_limit(self):
        self.assertEqual(1000, len(sync_module._clip_text("x" * 1200, 1000)))
        self.assertEqual("短标题", sync_module._clip_text("短标题", 1000))

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_daren_basic_filter_rules(self):
        with patch.dict(os.environ, {
            "CHANMAMA_DAREN_BASIC_FILTER_ENABLED": "true",
            "CHANMAMA_DAREN_MAX_FOLLOWERS_EXCLUSIVE": "5000000",
            "CHANMAMA_DAREN_REQUIRE_LIVE": "true",
            "CHANMAMA_DAREN_REQUIRE_GOODS": "true",
        }):
            svc = ChanmamaSyncService.__new__(ChanmamaSyncService)
            self.assertFalse(svc._daren_passes_basic_filter({
                "follower_count": 6_000_000,
                "live_count_30": 1,
                "product_count": 1,
            }))
            self.assertFalse(svc._daren_passes_basic_filter({
                "follower_count": 5_000_000,
                "live_count_30": 1,
                "product_count": 1,
            }))
            self.assertFalse(svc._daren_passes_basic_filter({
                "follower_count": 1_000_000,
                "live_count_30": 0,
                "product_count": 1,
            }))
            self.assertFalse(svc._daren_passes_basic_filter({
                "follower_count": 1_000_000,
                "live_count_30": 1,
                "product_count": 0,
            }))
            self.assertTrue(svc._daren_passes_basic_filter({
                "follower_count": 1_000_000,
                "live_count_30": 1,
                "bring_total_amount_30_text_cmm_ind": "1000",
            }))

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_daren_search_filter_params_are_forwarded(self):
        class _DarenClient:
            def __init__(self):
                self.calls = []

            def daren_search(self, keyword, page, size, sort_field, sort_order, author_type, category_id):
                self.calls.append({
                    "keyword": keyword,
                    "page": page,
                    "size": size,
                    "sort_field": sort_field,
                    "sort_order": sort_order,
                    "author_type": author_type,
                    "category_id": category_id,
                })
                return {"data": {"list": [], "page_info": {"totalPage": 1}}}

        with tempfile.TemporaryDirectory() as tmp:
            svc = _minimal_sync_service(tmp)
            client = _DarenClient()
            svc._get_client = lambda: client
            svc._log_start = lambda *args, **kwargs: 1
            svc._log_end = lambda *args, **kwargs: None
            with patch.object(sync_module, "_sleep_between", lambda *args, **kwargs: None):
                result = svc.sync_daren(
                    target_date=date(2026, 6, 21),
                    keyword_limit=1,
                    max_pages=1,
                    page_size=10,
                    author_type="2",
                    category_id="123",
                    sort_field="gmv_30_num",
                    sort_order="asc",
                )

        self.assertEqual("ok", result["status"])
        self.assertIn("filtered", result)
        self.assertEqual("2", client.calls[0]["author_type"])
        self.assertEqual("123", client.calls[0]["category_id"])
        self.assertEqual("gmv_30_num", client.calls[0]["sort_field"])
        self.assertEqual("asc", client.calls[0]["sort_order"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_rate_limit_backoff_escalates_and_caps(self):
        with patch.dict(os.environ, {"CHANMAMA_RATE_LIMIT_BACKOFF_SECONDS": "1800,3600,7200"}):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)

                for expected_count, expected_level, expected_seconds in [
                    (1, 1, 1800),
                    (2, 2, 3600),
                    (3, 3, 7200),
                    (4, 3, 7200),
                ]:
                    svc._set_cooldown("限流/权限: 您访问太频繁了，请先休息一下。 (errCode=80000)")
                    cooldown = svc.get_cooldown_status()
                    self.assertTrue(cooldown["active"])
                    self.assertEqual(expected_count, cooldown["consecutive_rate_limits"])
                    self.assertEqual(expected_level, cooldown["backoff_level"])
                    self.assertEqual(expected_seconds, cooldown["cooldown_seconds"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_rate_limit_backoff_resets_after_success(self):
        with patch.dict(os.environ, {"CHANMAMA_RATE_LIMIT_BACKOFF_SECONDS": "1800,3600,7200"}):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)
                svc._set_cooldown("限流/权限: 您访问太频繁了，请先休息一下。 (errCode=80000)")
                self.assertTrue(svc.get_cooldown_status()["active"])

                svc._reset_rate_limit_backoff("test_success")

                cooldown = svc.get_cooldown_status()
                self.assertFalse(cooldown["active"])
                self.assertEqual(0, cooldown["consecutive_rate_limits"])
                self.assertFalse(svc.cooldown_file.exists())

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_watchdog_skips_pipeline_while_cooldown_is_active(self):
        with patch.dict(os.environ, {"CHANMAMA_RATE_LIMIT_BACKOFF_SECONDS": "1800,3600,7200"}):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)
                svc._set_cooldown("限流/权限: 您访问太频繁了，请先休息一下。 (errCode=80000)")
                svc.has_successful_pipeline = lambda target_date: False

                called = {"run": False}

                def _run_daily_pipeline(*args, **kwargs):
                    called["run"] = True
                    return {"status": "unexpected"}

                svc.run_daily_pipeline = _run_daily_pipeline

                result = svc.ensure_daily_pipeline(force=True)

                self.assertEqual("skipped", result["status"])
                self.assertEqual("rate_limit_cooldown", result["reason"])
                self.assertFalse(called["run"])

    @unittest.skipIf(ChanmamaSyncService is None, f"sync service dependencies unavailable: {SYNC_IMPORT_ERROR}")
    def test_legacy_six_hour_cooldown_is_migrated_to_first_backoff_window(self):
        with patch.dict(os.environ, {"CHANMAMA_RATE_LIMIT_BACKOFF_SECONDS": "1800,3600,7200"}):
            with tempfile.TemporaryDirectory() as tmp:
                svc = _minimal_sync_service(tmp)
                cst = timezone(timedelta(hours=8))
                old_set_at = datetime.now(cst) - timedelta(hours=1)
                svc.cooldown_file.write_text(
                    json.dumps(
                        {
                            "reason": "限流/权限: 您访问太频繁了，请先休息一下。 (errCode=80000)",
                            "set_at": old_set_at.isoformat(),
                            "until_ts": time.time() + 5 * 3600,
                        },
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )

                cooldown = svc.get_cooldown_status()
                self.assertFalse(cooldown["active"])
                self.assertEqual(1, cooldown["consecutive_rate_limits"])
                self.assertEqual(1, cooldown["backoff_level"])
                self.assertEqual(1800, cooldown["cooldown_seconds"])


if __name__ == "__main__":
    unittest.main()
