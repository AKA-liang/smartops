import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote, urlparse

import aiomysql
import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from lib.agent_pool import get_agent_pool
from lib.milvus_config import products_collection_name
from lib.product_identity import (
    ProductIdentityError,
    product_status_from_row,
    resolve_product_identities,
    resolve_source_row_identities,
)
from lib.product_read_repo import ProductReadUnavailable, get_product_read_repo

logger = structlog.get_logger()
router = APIRouter()


class MatchRequest(BaseModel):
    mode: str = "products"
    direction: str = ""
    daren_id: int = 0
    product_ids: list[str] = []
    top_k: int = 20
    min_commission: float = 5.0
    follower_max: int = 5_000_000
    require_live: bool = False
    require_commerce: bool = False
    candidate_source: str = "all"

    @field_validator("product_ids", mode="before")
    @classmethod
    def normalize_ids(cls, value):
        seen: set[str] = set()
        result: list[str] = []
        for raw in value or []:
            text = str(raw).strip()
            if text and text not in seen:
                seen.add(text)
                result.append(text)
        return result[:10]


@dataclass
class DarenCandidate:
    id: str
    source: str
    name: str
    platform: str
    follower_count: int
    min_commission_rate: float
    categories: list[str]
    price_range: tuple[float, float] | None
    history_product_ids: list[str]
    notes: str
    douyin_id: str | None = None
    contact_wechat: str | None = None
    contact_phone: str | None = None
    live_count_30: int = 0
    product_count: int = 0
    gmv_30_num: float = 0
    volume_30_num: float = 0
    snapshot_date: str | None = None


def _safe_json(raw: Any, fallback: Any):
    if raw is None:
        return fallback
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _money_from_cents(value: Any) -> float:
    try:
        return round(float(value or 0) / 100, 2)
    except (TypeError, ValueError):
        return 0.0


def _rate_from_basis(value: Any) -> float:
    try:
        return round(float(value or 0) / 100, 2)
    except (TypeError, ValueError):
        return 0.0


def _parse_price_range(raw: Any) -> tuple[float, float] | None:
    data = _safe_json(raw, {})
    if not isinstance(data, dict):
        return None
    lo = data.get("min")
    hi = data.get("max")
    try:
        lo_f = float(lo)
        hi_f = float(hi)
    except (TypeError, ValueError):
        return None
    return (lo_f, hi_f) if hi_f > lo_f else None


def _price_fit(price: float, price_range: tuple[float, float] | None) -> float:
    if not price_range or price <= 0:
        return 0.5
    lo, hi = price_range
    if lo <= price <= hi:
        return 1.0
    span = max(hi - lo, 1.0)
    distance = lo - price if price < lo else price - hi
    return max(0.0, 1.0 - distance / span)


def _text_tokens(*parts: Any) -> set[str]:
    text = " ".join(str(part or "") for part in parts)
    for sep in [">", "/", "\\", "，", ",", "、", "|", ";", "；", " "]:
        text = text.replace(sep, " ")
    return {token.strip().lower() for token in text.split() if token.strip()}


def _category_score(product_categories: set[str], daren_categories: list[str]) -> float:
    if not daren_categories:
        return 0.4
    daren_tokens = _text_tokens(*daren_categories)
    if not product_categories or not daren_tokens:
        return 0.0
    hits = len(product_categories & daren_tokens)
    if hits:
        return min(1.0, hits / max(1, min(len(product_categories), len(daren_tokens))))
    joined_products = " ".join(product_categories)
    for category in daren_categories:
        text = str(category).lower()
        if text and (text in joined_products or any(token in text for token in product_categories)):
            return 0.7
    return 0.0


def _follower_fit(count: int, max_followers: int) -> float:
    if count <= 0:
        return 0.45
    if count >= max_followers:
        return 0.0
    sweet_min, sweet_max = 50_000, 2_000_000
    if sweet_min <= count <= sweet_max:
        return 1.0
    if count < sweet_min:
        return max(0.45, count / sweet_min)
    return max(0.35, 1 - (count - sweet_max) / max(max_followers - sweet_max, 1))


def _commerce_evidence(candidate: DarenCandidate) -> float:
    if candidate.source == "manual_profile":
        return min(1.0, len(candidate.history_product_ids) / 3)
    signals = [
        candidate.live_count_30 > 0,
        candidate.product_count > 0,
        candidate.gmv_30_num > 0,
        candidate.volume_30_num > 0,
    ]
    return sum(1 for value in signals if value) / len(signals)


def _daren_categories_from_row(row: dict[str, Any]) -> list[str]:
    cats = _safe_json(row.get("preferredCategories"), [])
    if not isinstance(cats, list):
        return []
    result = []
    for item in cats:
        if isinstance(item, dict) and item.get("category"):
            result.append(str(item["category"]).strip())
        elif isinstance(item, str):
            result.append(item.strip())
    return [item for item in result if item]


async def _seller_cards(
    raw_ids: list[str | int],
    distances: dict[str, float] | None = None,
    *,
    ids_are_source_rows: bool = False,
) -> list[dict[str, Any]]:
    distances = distances or {}
    if not raw_ids:
        return []
    try:
        if ids_are_source_rows:
            identities = await resolve_source_row_identities(raw_ids, require_online=False)
        else:
            identities = await resolve_product_identities(raw_ids, require_online=False)
    except (ProductIdentityError, ProductReadUnavailable):
        identities = []
        for raw_id in raw_ids:
            try:
                if ids_are_source_rows:
                    identities.extend(await resolve_source_row_identities([raw_id], require_online=False))
                else:
                    identities.extend(await resolve_product_identities([raw_id], require_online=False))
            except Exception:
                continue
    if not identities:
        return []

    row_ids = [identity.source_row_id for identity in identities]
    placeholders = ",".join(["%s"] * len(row_ids))
    result = await get_product_read_repo().query(
        f"""
        SELECT id, product_id, product_name, category_name, shop_name, product_price,
               lowest_price, commission_rate, sales, dsr, product_img, deleted, product_online
        FROM regimental_activity_seller
        WHERE id IN ({placeholders})
        """,
        tuple(row_ids),
    )
    by_row_id = {int(row.get("id") or 0): row for row in result.rows}
    cards: list[dict[str, Any]] = []
    for identity in identities:
        row = by_row_id.get(identity.source_row_id)
        if not row:
            continue
        price = _money_from_cents(row.get("product_price") or row.get("lowest_price"))
        cards.append({
            "product_id": identity.product_id,
            "source_row_id": identity.source_row_id,
            "product_name": row.get("product_name", ""),
            "category": row.get("category_name", ""),
            "shop_name": row.get("shop_name", ""),
            "price": price,
            "commission_rate": _rate_from_basis(row.get("commission_rate")),
            "sales_volume_30d": int(row.get("sales") or 0),
            "positive_rate": float(row.get("dsr") or 0),
            "image_url": row.get("product_img", "") or "",
            "status": product_status_from_row(row),
            "semantic_score": float(distances.get(str(identity.source_row_id), distances.get(identity.product_id, 0)) or 0),
        })
    return cards


async def _manual_daren_candidates() -> list[DarenCandidate]:
    pool = await get_agent_pool()
    rows = await pool.query(
        """
        SELECT id, name, platform, followerCount, minCommissionRate, preferredCategories,
               priceRange, historicalProductIds, notes, douyinId, contactWechat, contactPhone
        FROM DarenProfile
        WHERE status = 1
        ORDER BY updatedAt DESC
        LIMIT 800
        """
    )
    candidates: list[DarenCandidate] = []
    for row in rows:
        history = _safe_json(row.get("historicalProductIds"), [])
        if not isinstance(history, list):
            history = []
        candidates.append(DarenCandidate(
            id=str(row.get("id")),
            source="manual_profile",
            name=row.get("name", ""),
            platform=row.get("platform", "抖音"),
            follower_count=int(row.get("followerCount") or 0),
            min_commission_rate=float(row.get("minCommissionRate") or 0),
            categories=_daren_categories_from_row(row),
            price_range=_parse_price_range(row.get("priceRange")),
            history_product_ids=[str(item) for item in history if str(item).strip()],
            notes=row.get("notes", "") or "",
            douyin_id=row.get("douyinId"),
            contact_wechat=row.get("contactWechat"),
            contact_phone=row.get("contactPhone"),
        ))
    return candidates


async def _chanmama_daren_candidates(limit: int = 800) -> tuple[list[DarenCandidate], str | None]:
    raw_url = os.getenv("CHANMAMA_DB_URL") or os.getenv("CHANMAMA_MYSQL_URL")
    if not raw_url:
        return [], "未配置蝉妈妈数据库连接，已仅使用人工达人档案"
    url = raw_url.replace("mysql+pymysql://", "mysql://")
    parsed = urlparse(url)
    try:
        conn = await aiomysql.connect(
            host=parsed.hostname or "localhost",
            port=parsed.port or 3306,
            user=unquote(parsed.username or ""),
            password=unquote(parsed.password or ""),
            db=parsed.path.lstrip("/"),
            autocommit=True,
            connect_timeout=3,
            charset="utf8mb4",
        )
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT s.rank_date, s.author_id, s.nickname, s.follower_count, s.gmv_30_num,
                       s.volume_30_num, s.live_count_30, s.product_count, s.category_group,
                       s.main_sale_category, d.v6_category, d.v7_category, d.v11_category
                FROM chanmama_daren_snapshot s
                LEFT JOIN chanmama_daren d ON d.author_id = s.author_id
                WHERE s.rank_date = (SELECT MAX(rank_date) FROM chanmama_daren_snapshot)
                ORDER BY s.gmv_30_num DESC, s.volume_30_num DESC
                LIMIT %s
                """,
                (limit,),
            )
            rows = await cur.fetchall()
        conn.close()
    except Exception as e:
        return [], f"蝉妈妈达人快照不可用：{str(e)[:120]}"

    candidates: list[DarenCandidate] = []
    for row in rows:
        categories = [
            row.get("main_sale_category"),
            row.get("category_group"),
            row.get("v6_category"),
            row.get("v7_category"),
            row.get("v11_category"),
        ]
        candidates.append(DarenCandidate(
            id=str(row.get("author_id") or ""),
            source="chanmama_snapshot",
            name=row.get("nickname") or row.get("author_id") or "",
            platform="蝉妈妈",
            follower_count=int(row.get("follower_count") or 0),
            min_commission_rate=0,
            categories=[str(item) for item in categories if item],
            price_range=None,
            history_product_ids=[],
            notes="来自蝉妈妈达人快照",
            live_count_30=int(row.get("live_count_30") or 0),
            product_count=int(row.get("product_count") or 0),
            gmv_30_num=float(row.get("gmv_30_num") or 0),
            volume_30_num=float(row.get("volume_30_num") or 0),
            snapshot_date=str(row.get("rank_date") or ""),
        ))
    return candidates, None


def _score_daren(candidate: DarenCandidate, source_cards: list[dict[str, Any]], req: MatchRequest) -> dict[str, Any] | None:
    if candidate.follower_count >= req.follower_max:
        return None
    if req.require_live and candidate.source == "chanmama_snapshot" and candidate.live_count_30 <= 0:
        return None
    if req.require_commerce and _commerce_evidence(candidate) <= 0:
        return None

    product_tokens = _text_tokens(*(card.get("category") for card in source_cards), *(card.get("product_name") for card in source_cards))
    avg_price = sum(float(card.get("price") or 0) for card in source_cards) / max(1, len(source_cards))
    avg_commission = sum(float(card.get("commission_rate") or 0) for card in source_cards) / max(1, len(source_cards))
    category_fit = _category_score(product_tokens, candidate.categories)
    commission_fit = 1.0 if candidate.min_commission_rate <= 0 else min(1.0, avg_commission / max(candidate.min_commission_rate, 1))
    price_fit = _price_fit(avg_price, candidate.price_range)
    evidence = _commerce_evidence(candidate)
    follower_fit = _follower_fit(candidate.follower_count, req.follower_max)
    contact_fit = 1.0 if (candidate.contact_wechat or candidate.contact_phone or candidate.douyin_id) else 0.2

    score = (
        0.30 * category_fit
        + 0.20 * commission_fit
        + 0.15 * price_fit
        + 0.20 * evidence
        + 0.10 * follower_fit
        + 0.05 * contact_fit
    )
    reasons = []
    if category_fit >= 0.65:
        reasons.append("类目和商品方向匹配")
    if commission_fit >= 1:
        reasons.append("商品佣金满足达人要求")
    if price_fit >= 0.8:
        reasons.append("价格带适合达人历史偏好")
    if evidence >= 0.5:
        reasons.append("有带货或直播数据支撑")
    if follower_fit >= 0.8:
        reasons.append("粉丝规模适合合作测试")
    if contact_fit >= 1:
        reasons.append("联系方式已维护")

    return {
        "daren_id": candidate.id,
        "source": candidate.source,
        "name": candidate.name,
        "platform": candidate.platform,
        "follower_count": candidate.follower_count,
        "min_commission_rate": candidate.min_commission_rate,
        "categories": candidate.categories,
        "douyin_id": candidate.douyin_id,
        "contact_wechat": candidate.contact_wechat,
        "contact_phone": candidate.contact_phone,
        "score": round(score, 4),
        "score_breakdown": {
            "category": round(category_fit, 4),
            "commission": round(commission_fit, 4),
            "price": round(price_fit, 4),
            "commerce": round(evidence, 4),
            "follower": round(follower_fit, 4),
            "contact": round(contact_fit, 4),
        },
        "reasons": reasons or ["基础条件可继续人工判断"],
        "data_quality": {
            "source": candidate.source,
            "has_contact": bool(candidate.contact_wechat or candidate.contact_phone or candidate.douyin_id),
            "history_product_count": len(candidate.history_product_ids),
            "live_count_30": candidate.live_count_30,
            "product_count": candidate.product_count,
            "gmv_30_num": candidate.gmv_30_num,
            "volume_30_num": candidate.volume_30_num,
            "snapshot_date": candidate.snapshot_date,
        },
    }


async def _match_product_to_daren(req: MatchRequest, source_cards: list[dict[str, Any]]) -> dict[str, Any]:
    manual = await _manual_daren_candidates()
    chanmama, chanmama_warning = await _chanmama_daren_candidates()
    if req.candidate_source == "manual":
        candidates = manual
    elif req.candidate_source == "chanmama":
        candidates = chanmama
    else:
        candidates = manual + chanmama

    scored = []
    seen = set()
    for candidate in candidates:
        key = (candidate.source, candidate.id)
        if key in seen:
            continue
        seen.add(key)
        item = _score_daren(candidate, source_cards, req)
        if item:
            scored.append(item)
    scored.sort(key=lambda row: row["score"], reverse=True)
    return {
        "direction": "product_to_daren",
        "source_count": len(source_cards),
        "candidate_count": len(candidates),
        "warnings": [chanmama_warning] if chanmama_warning else [],
        "daren_recommendations": scored[: max(1, min(req.top_k, 50))],
    }


async def _products_by_categories(categories: list[str], limit: int) -> list[dict[str, Any]]:
    if not categories:
        return []
    clauses = []
    params: list[Any] = []
    for category in categories[:8]:
        if not category:
            continue
        clauses.append("(category_name LIKE %s OR product_name LIKE %s)")
        params.extend([f"%{category}%", f"%{category}%"])
    if not clauses:
        return []
    params.append(limit)
    result = await get_product_read_repo().query(
        f"""
        SELECT id, product_id, product_name, category_name, shop_name, product_price,
               lowest_price, commission_rate, sales, dsr, product_img, deleted, product_online
        FROM regimental_activity_seller
        WHERE ({' OR '.join(clauses)})
        ORDER BY deleted ASC, product_online DESC, sales DESC
        LIMIT %s
        """,
        tuple(params),
    )
    cards = []
    for row in result.rows:
        cards.append({
            "product_id": str(row.get("product_id") or ""),
            "source_row_id": int(row.get("id") or 0),
            "product_name": row.get("product_name", ""),
            "category": row.get("category_name", ""),
            "shop_name": row.get("shop_name", ""),
            "price": _money_from_cents(row.get("product_price") or row.get("lowest_price")),
            "commission_rate": _rate_from_basis(row.get("commission_rate")),
            "sales_volume_30d": int(row.get("sales") or 0),
            "positive_rate": float(row.get("dsr") or 0),
            "image_url": row.get("product_img", "") or "",
            "status": product_status_from_row(row),
            "semantic_score": 0.0,
        })
    return cards


async def _milvus_recall(source_cards: list[dict[str, Any]], top_k: int) -> tuple[list[dict[str, Any]], str | None]:
    try:
        from pymilvus import MilvusClient

        milvus_host = os.environ.get("MILVUS_HOST", "127.0.0.1")
        milvus_port = int(os.environ.get("MILVUS_PORT", "19530"))
        mc = MilvusClient(uri=f"http://{milvus_host}:{milvus_port}", timeout=15)
        collection = products_collection_name()
        mc.load_collection(collection)
        source_row_ids = [int(card["source_row_id"]) for card in source_cards if card.get("source_row_id")]
        source_vectors = mc.get(
            collection_name=collection,
            ids=source_row_ids,
            output_fields=["description_vec"],
        )
        vectors = [row["description_vec"] for row in source_vectors if row.get("description_vec")]
        if not vectors:
            return [], "源商品缺少向量，已改用类目召回"
        dim = len(vectors[0])
        avg_vector = [0.0] * dim
        for vector in vectors:
            for i in range(dim):
                avg_vector[i] += vector[i]
        for i in range(dim):
            avg_vector[i] /= len(vectors)
        search_results = mc.search(
            collection_name=collection,
            data=[avg_vector],
            limit=max(top_k * 8, 80),
            output_fields=["source_row_id", "product_id", "status"],
        )
        seen = {str(item) for item in source_row_ids}
        hit_ids: list[int] = []
        distances: dict[str, float] = {}
        for hits in search_results:
            for hit in hits:
                entity = hit.get("entity", {})
                raw_id = str(entity.get("source_row_id") or hit.get("id", "")).strip()
                if not raw_id or raw_id in seen:
                    continue
                seen.add(raw_id)
                hit_ids.append(int(raw_id))
                distances[raw_id] = float(hit.get("distance", 0) or 0)
                if len(hit_ids) >= top_k * 8:
                    break
        return await _seller_cards(hit_ids, distances, ids_are_source_rows=True), None
    except Exception as e:
        return [], f"向量召回不可用，已改用类目召回：{str(e)[:120]}"


def _score_product(card: dict[str, Any], daren: DarenCandidate, source_row_ids: set[str]) -> dict[str, Any]:
    price = float(card.get("price") or 0)
    commission = float(card.get("commission_rate") or 0)
    sales = int(card.get("sales_volume_30d") or 0)
    dsr = float(card.get("positive_rate") or 0)
    category = str(card.get("category") or "")
    category_fit = _category_score(_text_tokens(category, card.get("product_name")), daren.categories)
    commission_fit = min(1.0, commission / max(daren.min_commission_rate, 1))
    price_fit = _price_fit(price, daren.price_range)
    semantic = float(card.get("semantic_score") or 0)
    sales_fit = min(1.0, sales / 10000)
    dsr_fit = min(1.0, dsr / 100) if dsr > 5 else min(1.0, dsr / 5)
    score = 0.25 * category_fit + 0.20 * commission_fit + 0.15 * price_fit + 0.20 * semantic + 0.15 * sales_fit + 0.05 * dsr_fit
    reasons = []
    if category_fit >= 0.65:
        reasons.append("符合达人偏好类目")
    if commission >= daren.min_commission_rate:
        reasons.append(f"佣金 {commission}% 满足要求")
    if price_fit >= 0.8:
        reasons.append("价格带适合")
    if semantic >= 0.65:
        reasons.append("与历史带货商品相似")
    if sales > 1000:
        reasons.append("近30天销量有验证")
    card = dict(card)
    card["score"] = round(score, 4)
    card["reasons"] = reasons or ["基础商品条件可跟进"]
    card["score_breakdown"] = {
        "category": round(category_fit, 4),
        "commission": round(commission_fit, 4),
        "price": round(price_fit, 4),
        "semantic": round(semantic, 4),
        "sales": round(sales_fit, 4),
        "shop_score": round(dsr_fit, 4),
    }
    card["data_quality"] = {
        "source": "milvus_recall_cloud_hydration" if semantic > 0 else "category_cloud_search",
        "has_price": price > 0,
        "has_sales": sales > 0,
        "has_category": bool(category),
        "excluded_source_product": str(card.get("source_row_id") or "") in source_row_ids,
    }
    return card


async def _match_daren_to_product(req: MatchRequest, daren: DarenCandidate, source_cards: list[dict[str, Any]]) -> dict[str, Any]:
    warnings = []
    recall_cards = []
    if source_cards:
        recall_cards, warning = await _milvus_recall(source_cards, req.top_k)
        if warning:
            warnings.append(warning)
    if not recall_cards:
        recall_cards = await _products_by_categories(daren.categories, max(req.top_k * 8, 80))
    source_row_ids = {str(card.get("source_row_id")) for card in source_cards}
    seen = set(source_row_ids)
    scored = []
    for card in recall_cards:
        source_row_id = str(card.get("source_row_id") or "")
        if not source_row_id or source_row_id in seen:
            continue
        seen.add(source_row_id)
        if float(card.get("commission_rate") or 0) < req.min_commission:
            continue
        scored.append(_score_product(card, daren, source_row_ids))
    scored.sort(key=lambda row: row["score"], reverse=True)
    return {
        "direction": "daren_to_product",
        "source_count": len(source_cards),
        "candidate_count": len(recall_cards),
        "warnings": warnings,
        "recommendations": scored[: max(1, min(req.top_k, 50))],
    }


async def _load_manual_daren(daren_id: int) -> DarenCandidate | None:
    candidates = await _manual_daren_candidates()
    for candidate in candidates:
        if candidate.id == str(daren_id):
            return candidate
    return None


async def _write_history(req: MatchRequest, source_ids: list[str], result_ids: list[str], payload: dict[str, Any]):
    try:
        pool = await get_agent_pool()
        await pool.execute(
            """
            INSERT INTO MatchHistory (darenId, inputProductIds, resultProductIds, matchParams)
            VALUES (%s, %s, %s, %s)
            """,
            (
                req.daren_id if req.daren_id else None,
                json.dumps(source_ids, ensure_ascii=False),
                json.dumps(result_ids, ensure_ascii=False),
                json.dumps({
                    "mode": req.mode,
                    "direction": payload.get("direction"),
                    "top_k": req.top_k,
                    "candidate_source": req.candidate_source,
                    "warnings": payload.get("warnings", []),
                }, ensure_ascii=False),
            ),
        )
    except Exception as e:
        logger.warning("match_history_write_failed", error=str(e)[:200])


@router.post("/match")
async def match_products(req: MatchRequest):
    direction = req.direction or ("daren_to_product" if req.mode == "daren" else "product_to_daren")
    req.top_k = max(1, min(req.top_k, 50))

    try:
        if direction == "daren_to_product":
            daren = await _load_manual_daren(req.daren_id)
            if not daren:
                raise HTTPException(404, "达人不存在或已被删除")
            source_cards = await _seller_cards(daren.history_product_ids[:10])
            payload = await _match_daren_to_product(req, daren, source_cards)
            await _write_history(req, [card["product_id"] for card in source_cards], [row["product_id"] for row in payload["recommendations"]], payload)
            return payload

        if not req.product_ids:
            raise HTTPException(400, "请至少选择 1 个商品")
        source_cards = await _seller_cards(req.product_ids)
        if not source_cards:
            raise HTTPException(404, "未找到可用于匹配的有效商品")
        payload = await _match_product_to_daren(req, source_cards)
        await _write_history(req, [card["product_id"] for card in source_cards], [row["daren_id"] for row in payload["daren_recommendations"]], payload)
        return payload
    except HTTPException:
        raise
    except ProductReadUnavailable as e:
        raise HTTPException(503, str(e)[:200])
    except Exception as e:
        logger.exception("match_failed", error=str(e)[:200])
        raise HTTPException(500, f"匹配失败：{str(e)[:160]}")
