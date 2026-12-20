"""
蝉妈妈 API 客户端 — 纯 HTTP，不依赖浏览器。
支持：认证管理、限速、分页、错误重试、Token 过期自动刷新。
"""
import json
import time
import os
import sys
import logging
import base64
import gzip
import random
import signal
import threading
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin
from datetime import datetime, timezone, timedelta

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

BASE_URL = "https://api-service.chanmama.com"
SESSSION_FILE = Path(__file__).parent / "capture" / "session.json"
CST = timezone(timedelta(hours=8))
_GLOBAL_REQUEST_LOCK = threading.Lock()
_GLOBAL_LAST_REQUEST = 0.0


class ChanmamaClient:
    def __init__(self, session_file: Path = SESSSION_FILE, rate_limit: float = 10.0,
                 auto_relogin: bool = True, phone: str = "", password: str = ""):
        self.base_url = BASE_URL
        self.rate_limit = rate_limit
        self._last_request = 0.0
        self._cookies: dict = {}
        self._client_headers: dict = {}
        self._session_file = session_file
        self._auto_relogin = auto_relogin
        self._phone = phone or os.getenv("CHANMAMA_PHONE", "")
        self._password = password or os.getenv("CHANMAMA_PASSWORD", "")
        self._relogin_attempted = False  # 防止无限重试
        self._load_session(session_file)
        self._setup_http()

    def _load_session(self, path: Path):
        if path.exists():
            try:
                data = json.loads(path.read_text("utf-8"))
            except json.JSONDecodeError:
                logger.error("session.json 格式错误: %s", path)
                data = {}
            self._cookies = data.get("cookies", {})
            self._client_headers = data.get("client_headers", {})
            logger.info("已加载 session: %d cookies, %d client-headers",
                        len(self._cookies), len(self._client_headers))
        else:
            self._cookies = {}
            self._client_headers = {}
            logger.warning("session.json 不存在，请先运行 extract_token.py 登录")

    def _setup_http(self):
        self.session = requests.Session()
        retry = Retry(total=2, backoff_factor=1, status_forcelist=[502, 503])
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Origin": "https://www.chanmama.com",
        })
        for k, v in self._client_headers.items():
            self.session.headers[k] = v

    def _rate_limit(self):
        global _GLOBAL_LAST_REQUEST
        last_request = max(self._last_request, _GLOBAL_LAST_REQUEST)
        elapsed = time.time() - last_request
        if elapsed < self.rate_limit:
            time.sleep(self.rate_limit - elapsed)
        jitter_min = float(os.getenv("CHANMAMA_REQUEST_JITTER_MIN_SECONDS", "0"))
        jitter_max = float(os.getenv(
            "CHANMAMA_REQUEST_JITTER_MAX_SECONDS",
            os.getenv("CHANMAMA_REQUEST_JITTER_SECONDS", "0.3"),
        ))
        jitter_max = max(jitter_min, jitter_max)
        if jitter_max > 0:
            time.sleep(random.uniform(jitter_min, jitter_max))
        self._last_request = time.time()
        _GLOBAL_LAST_REQUEST = self._last_request

    def _request(self, method: str, path: str, **kwargs) -> dict:
        url = urljoin(self.base_url, path)
        kwargs.setdefault("timeout", 30)
        with _GLOBAL_REQUEST_LOCK:
            self._ensure_session()
            self._rate_limit()
            resp = self.session.request(method, url, cookies=self._cookies, **kwargs)
        resp.raise_for_status()
        data = resp.json()
        err = data.get("errCode", 0)
        if err:
            msg = data.get("errMsg", "未知错误")
            if err in (40004, 40005):
                if self._auto_relogin and not self._relogin_attempted:
                    logger.warning("Token 已过期，尝试自动重新登录...")
                    self._relogin_attempted = True
                    if self._try_relogin():
                        return self._request(method, path, **kwargs)
                raise AuthError(f"认证过期: {msg}")
            if err in (40001, 40002, 40003, 80000, 80002):
                raise RateLimitError(f"限流/权限: {msg} (errCode={err})")
            raise APIError(f"API 错误: {msg} (errCode={err}, path={path})")
        self._relogin_attempted = False  # 重置标记
        return data

    def _try_relogin(self) -> bool:
        """尝试调用 auto_login 重新登录，成功则重载 session"""
        try:
            script = Path(__file__).parent / "auto_login.py"
            if not script.exists():
                logger.error("auto_login.py 不存在，无法自动重登录")
                return False
            import subprocess
            timeout = int(os.getenv("CHANMAMA_AUTO_LOGIN_TIMEOUT_SECONDS", "120"))
            popen_kwargs = {}
            if os.name == "nt":
                popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            else:
                popen_kwargs["preexec_fn"] = os.setsid
            proc = subprocess.Popen(
                [sys.executable, str(script)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env={
                    **os.environ,
                    "CHANMAMA_PHONE": self._phone,
                    "CHANMAMA_PASSWORD": self._password,
                    "CHANMAMA_SESSION_FILE": str(self._session_file),
                },
                **popen_kwargs,
            )
            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                logger.error("auto_login timed out after %s seconds", timeout)
                if os.name == "nt":
                    proc.kill()
                else:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                try:
                    stdout, stderr = proc.communicate(timeout=5)
                except Exception:
                    stdout, stderr = "", ""
                if stdout:
                    logger.info("auto_login partial output: %s", stdout[-500:])
                if stderr:
                    logger.error("auto_login partial error: %s", stderr[-500:])
                return False
            logger.info("auto_login output: %s", stdout[-500:] if stdout else "")
            if proc.returncode != 0:
                logger.error("auto_login failed: %s", stderr[-500:] if stderr else "")
                return False
            self._load_session(self._session_file)
            return bool(self._cookies.get("LOGIN-TOKEN-FORSNS"))
            result = subprocess.run(
                [sys.executable, str(script)],
                capture_output=True, text=True,
                timeout=180,
                env={
                    **os.environ,
                    "CHANMAMA_PHONE": self._phone,
                    "CHANMAMA_PASSWORD": self._password,
                    "CHANMAMA_SESSION_FILE": str(self._session_file),
                },
            )
            logger.info("auto_login 输出: %s", result.stdout[-500:] if result.stdout else "")
            if result.returncode != 0:
                logger.error("auto_login 失败: %s", result.stderr[-500:] if result.stderr else "")
                return False
            # 重新加载
            self._load_session(self._session_file)
            return bool(self._cookies.get("LOGIN-TOKEN-FORSNS"))
        except Exception as e:
            logger.error("自动重登录异常: %s", e)
            return False

    def session_status(self) -> dict:
        """Return local session freshness without making an external request."""
        expires_at = self._token_expires_at()
        seconds_remaining = int(expires_at - time.time()) if expires_at else 0
        margin = int(os.getenv("CHANMAMA_TOKEN_REFRESH_MARGIN_SECONDS", "86400"))
        return {
            "session_file": str(self._session_file),
            "exists": self._session_file.exists(),
            "has_token": bool(self._cookies.get("LOGIN-TOKEN-FORSNS")),
            "has_credentials": bool(self._phone and self._password),
            "expires_at": datetime.fromtimestamp(expires_at, CST).isoformat() if expires_at else None,
            "seconds_remaining": max(0, seconds_remaining),
            "expiring": bool(expires_at and seconds_remaining < margin),
            "client_headers": sorted(self._client_headers.keys()),
        }

    def ensure_session_ready(self) -> dict:
        """Refresh session if it is missing/expiring and credentials are configured."""
        self._ensure_session()
        return self.session_status()

    def _ensure_session(self):
        if not self._auto_relogin:
            return

        margin = int(os.getenv("CHANMAMA_TOKEN_REFRESH_MARGIN_SECONDS", "86400"))
        expires_at = self._token_expires_at()
        missing = not self._cookies.get("LOGIN-TOKEN-FORSNS")
        expiring = bool(expires_at and expires_at - time.time() < margin)

        if (missing or expiring) and not self._relogin_attempted:
            if not self._phone or not self._password:
                logger.warning("蝉妈妈 session 缺失或即将过期，但未配置 CHANMAMA_PHONE/CHANMAMA_PASSWORD")
                return
            reason = "缺失" if missing else "即将过期"
            logger.warning("Token %s，尝试自动登录刷新 session", reason)
            self._relogin_attempted = True
            self._try_relogin()

    def _token_expires_at(self) -> float:
        token = self._cookies.get("LOGIN-TOKEN-FORSNS", "")
        parts = token.split(".")
        if len(parts) < 2:
            return 0
        try:
            payload = parts[1] + "=" * ((4 - len(parts[1]) % 4) % 4)
            data = json.loads(base64.urlsafe_b64decode(payload))
            return float(data.get("expire_time") or data.get("exp") or 0)
        except Exception:
            return 0

    def get(self, path: str, params: dict = None) -> dict:
        return self._request("GET", path, params=params)

    def post(self, path: str, json_data: dict = None) -> dict:
        return self._request("POST", path, json=json_data)

    # === 达人 ===

    def daren_search(self, keyword: str, page: int = 1, size: int = 20,
                     sort_field: str = "follower_count", sort_order: str = "desc",
                     author_type: str = "0", category_id: str = "-1") -> dict:
        return self.get("/v5/home/author/search", params={
            "keyword": keyword, "author_type": author_type,
            "category_id": category_id, "page": str(page), "size": str(size),
            "sort_field": sort_field, "sort_order": sort_order,
        })

    def daren_associate(self, keyword: str) -> list:
        data = self.get("/v1/home/author/associate", params={"keyword": keyword})
        return data.get("data", [])

    def daren_rank(self, rank_type: str = "2", category_id: str = "-1",
                   page: int = 1, size: int = 20) -> dict:
        return self.get("/v5/home/author/hand/write/list", params={
            "rank_type": rank_type, "category_id": category_id,
            "page": str(page), "size": str(size),
        })

    # === 商品 ===

    def product_associate(self, keyword: str) -> list:
        data = self.get("/v2/product/associate", params={"keyword": keyword})
        return data.get("data", [])

    def product_categories(self, deep: int = 4) -> list:
        data = self.get("/v1/product/categoryV7", params={
            "deep": str(deep),
            "synthesis": "0",
            "type": "",
            "right": "0",
        })
        return data.get("data", [])

    def star_categories(self) -> list:
        data = self.get("/v1/common/starCategory", params={"has_star": "1", "is_third": "1"})
        return data.get("data", [])

    def product_fuzzy_category(self) -> dict:
        return self.get("/v5/product/fuzzyCategory")

    @staticmethod
    def _decrypt_response_payload(encrypted_text: str) -> dict:
        try:
            from Crypto.Cipher import AES
        except Exception as exc:
            raise APIError(f"encrypted response requires pycryptodome: {exc}") from exc
        key = os.getenv("CHANMAMA_ENCRYPTED_RESPONSE_KEY")
        if not key:
            raise APIError("缺少 CHANMAMA_ENCRYPTED_RESPONSE_KEY，请在运行环境中配置。")
        try:
            cipher = AES.new(key.encode("utf-8"), AES.MODE_ECB)
            decrypted = cipher.decrypt(base64.b64decode(encrypted_text))
            pad_len = decrypted[-1]
            if pad_len < 1 or pad_len > 16:
                raise ValueError("invalid PKCS7 padding")
            compressed = decrypted[:-pad_len]
            return json.loads(gzip.decompress(compressed).decode("utf-8"))
        except Exception as exc:
            raise APIError(f"encrypted response decrypt failed: {exc}") from exc

    @classmethod
    def _decrypt_if_needed(cls, data: dict) -> dict:
        payload = data.get("data") if isinstance(data, dict) else None
        if isinstance(payload, dict) and payload.get("is_encrypt") and isinstance(payload.get("data"), str):
            result = dict(data)
            result["data"] = cls._decrypt_response_payload(payload["data"])
            return result
        return data

    @staticmethod
    def _extract_rank_items(data: dict) -> list | None:
        payload = data.get("data") if isinstance(data, dict) else None
        candidates = []
        if isinstance(payload, list):
            candidates.append(payload)
        elif isinstance(payload, dict):
            for key in ("list", "items", "products", "rank_list", "rankList", "data"):
                value = payload.get(key)
                if isinstance(value, list):
                    candidates.append(value)
                elif isinstance(value, dict):
                    nested = value.get("list") or value.get("items")
                    if isinstance(nested, list):
                        candidates.append(nested)
        return next((items for items in candidates if isinstance(items, list)), None)

    @staticmethod
    def _looks_like_product_rank_items(items: list | None) -> bool:
        if not items:
            return False
        for item in items[:3]:
            if not isinstance(item, dict):
                continue
            product = item.get("product") if isinstance(item.get("product"), dict) else {}
            merged = {**product, **item}
            has_id = any(merged.get(key) for key in (
                "promotion_id", "product_promotion_id", "dy_promotion_id", "product_id", "id",
            ))
            has_title = any(merged.get(key) for key in (
                "title", "product_title", "name", "product_name",
            ))
            if has_id and has_title:
                return True
        return False

    def product_hot_rank(self, category_id: str, page: int = 1, size: int = 100,
                         rank_type: str = "1") -> dict:
        """Fetch official product hot-rank candidates by category."""
        category_id = str(category_id)
        page_s = str(page)
        size_s = str(size)
        candidates = [
            ("GET", "/v6/board/home/rank/yesterdaySaleRank", {"category_id": category_id, "page": page_s, "size": size_s, "platform": "jinritemai", "is_board": "1"}),
            ("GET", "/v6/board/home/rank/yesterdayHotRank", {"category_id": category_id, "page": page_s, "size": size_s, "is_board": "1"}),
            ("GET", "/v7/board/choose/product/dayRank", {"category_id": category_id, "rank_type": rank_type, "page": page_s, "size": size_s, "is_board": "1"}),
            ("GET", "/v1/product/category/rank", {"category_id": category_id, "page": page_s, "size": size_s}),
            ("POST", "/v1/product/category/rank", {"category_id": category_id, "page": page, "size": size}),
            ("GET", "/v1/product/rank", {"rank_type": rank_type, "category_id": category_id, "page": page_s, "size": size_s}),
            ("POST", "/v1/product/rank", {"rank_type": rank_type, "category_id": category_id, "page": page, "size": size}),
            ("GET", "/v1/product/hot/list", {"category_id": category_id, "page": page_s, "size": size_s}),
            ("POST", "/v1/product/hot/list", {"category_id": category_id, "page": page, "size": size}),
        ]
        errors = []
        for method, path, params in candidates:
            try:
                data = self.get(path, params=params) if method == "GET" else self.post(path, json_data=params)
                data = self._decrypt_if_needed(data)
            except (RateLimitError, AuthError):
                raise
            except Exception as exc:
                errors.append(f"{method} {path}: {exc}")
                continue
            items = self._extract_rank_items(data)
            if self._looks_like_product_rank_items(items):
                result = dict(data)
                result["_rank_source"] = {
                    "method": method,
                    "endpoint": path,
                    "category_id": category_id,
                    "rank_type": rank_type,
                }
                return result
        raise APIError("product hot rank endpoint unavailable: " + " | ".join(errors[-3:]))

    # === 视频 ===

    def aweme_search(self, keyword: str, page: int = 1, size: int = 20,
                     sort_field: str = "like_count", sort_order: str = "desc") -> dict:
        return self.get("/v1/home/aweme/search", params={
            "keyword": keyword, "page": str(page), "size": str(size),
            "sort_field": sort_field, "sort_order": sort_order,
        })

    # === 直播 ===

    def live_room_one(self, page: int = 1, size: int = 20) -> dict:
        return self.get("/v1/home/live/room/one", params={
            "page": str(page), "size": str(size),
        })

    def live_room_search(self, keyword: str, page: int = 1, size: int = 20) -> dict:
        return self.get("/v1/home/live/room/search", params={
            "keyword": keyword, "page": str(page), "size": str(size),
        })

    def live_rank_hours(self, rank_date: str) -> dict:
        path = os.getenv("CHANMAMA_LIVE_RANK_HOURS_ENDPOINT", "/v5/douyin/live/rank/official/hours")
        return self.get(path, params={"date": rank_date})

    def live_rank_official(
        self,
        product_category: str = "总榜",
        star_category: str = "",
        timestamp: int | str | None = None,
        page: int = 1,
        size: int = 50,
        orderby: str = "score",
        order: str = "desc",
    ) -> dict:
        path = os.getenv("CHANMAMA_LIVE_RANK_ENDPOINT", "/v5/douyin/live/rank/official")
        params = {
            "star_category": star_category,
            "product_category": product_category,
            "order": order,
            "orderby": orderby,
            "page": str(page),
            "size": str(size),
        }
        if timestamp is not None:
            params["timestamp"] = str(timestamp)
        return self.get(path, params=params)

    def live_room_info(self, room_id: str) -> dict:
        return self.get("/v1/home/live/room/info", params={"room_id": room_id})

    def live_room_status(self, room_id: str, is_cj_live: bool = False, is_permanent: bool = False) -> dict:
        return self.get("/v1/home/live/room/status", params={
            "room_id": room_id,
            "is_cj_live": "true" if is_cj_live else "false",
            "is_permanent": "true" if is_permanent else "false",
        })

    # === 店铺 ===

    def shop_search(self, keyword: str = "", page: int = 1, size: int = 20,
                    sort_field: str = "total_amount", sort_order: str = "desc") -> dict:
        return self.post("/v2/shop/search", json_data={
            "keyword": keyword,
            "page": page,
            "size": size,
            "sort_field": sort_field,
            "sort_order": sort_order,
        })

    def shop_rank(self, rank_type: str = "1", page: int = 1, size: int = 20) -> dict:
        return self.get("/v1/shop/rank", params={
            "rank_type": rank_type, "page": str(page), "size": str(size),
        })

    def shop_detail(self, shop_id: str) -> dict:
        return self.get("/v2/shop/detail", params={"shop_id": shop_id})

    def shop_product_list(self, shop_id: str, page: int = 1, size: int = 20) -> dict:
        return self.get("/v1/shop/product/list", params={
            "shop_id": shop_id, "page": str(page), "size": str(size),
        })

    # === 商品详情（by promotion_id） ===

    def product_author_analysis(self, promotion_id: str,
                                 date_start: str, date_end: str) -> dict:
        return self.get("/v1/product/new/author/analysis", params={
            "promotion_id": promotion_id,
            "date_start": date_start, "date_end": date_end,
        })

    def product_aweme_list(self, promotion_id: str, page: int = 1, size: int = 20) -> dict:
        return self.get("/v1/product/new/aweme/list", params={
            "promotion_id": promotion_id, "page": str(page), "size": str(size),
        })

    # === 条件查询 ===

    def search_conditions(self) -> dict:
        return self.get("/v1/search/condition/list")


class APIError(Exception):
    pass


class AuthError(APIError):
    pass


class RateLimitError(APIError):
    pass
