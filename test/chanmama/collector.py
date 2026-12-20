"""数据采集编排 — 分页拉取达人、视频数据，写入 SQLite"""
import io
import sys
import time
import logging
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from chanmama_client import ChanmamaClient, AuthError, RateLimitError, APIError
from store import get_db, save_daren, save_video, save_categories, log_crawl

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("collector")

DATA_DIR = Path(__file__).parent / "data"

# 达人搜索推荐关键词（覆盖各品类）
DAREN_KEYWORDS = [
    "美妆", "护肤", "穿搭", "美食", "母婴", "家居", "数码", "运动",
    "个护", "珠宝", "零食", "茶叶", "生鲜", "女装", "男装", "内衣",
    "鞋包", "配饰", "日用", "家电", "家具", "宠物", "图书", "教育",
    "汽车", "游戏", "旅行", "音乐", "舞蹈", "搞笑",
]


def collect_categories(client: ChanmamaClient, conn):
    """采集商品分类树"""
    logger.info("采集商品分类...")
    try:
        data = client.product_categories()
        if data:
            save_categories(conn, data)
            log_crawl(conn, "categories", "success", items=len(data))
            logger.info("分类采集完成: %d 个", len(data))
    except Exception as e:
        log_crawl(conn, "categories", "error", error=str(e))
        logger.error("分类采集失败: %s", e)


def collect_daren_by_keyword(client: ChanmamaClient, conn, keyword: str,
                              max_pages: int = 5, page_size: int = 20):
    """按关键词搜索达人，翻页采集"""
    total = 0
    for page in range(1, max_pages + 1):
        try:
            data = client.daren_search(keyword, page=page, size=page_size)
            items = data.get("data", {}).get("list", [])
            page_info = data.get("data", {}).get("page_info", {})

            for item in items:
                save_daren(conn, item)
                total += 1

            actual_total = page_info.get("totalCount", 0)
            total_pages = page_info.get("totalPage", 0)
            logger.info("  [%s] page=%d/%d items=%d total=%s",
                        keyword, page, min(total_pages, max_pages),
                        len(items), f"{actual_total:,}")

            if page >= total_pages or not items:
                break

            time.sleep(0.5)  # 页间延迟

        except (AuthError, RateLimitError):
            raise
        except APIError as e:
            logger.warning("  [%s] page=%d API错误: %s", keyword, page, e)
            log_crawl(conn, "daren_search", "error", keyword=keyword, page=page, error=str(e))
            break
        except Exception as e:
            logger.error("  [%s] page=%d 异常: %s", keyword, page, e)
            break

    log_crawl(conn, "daren_search", "success", keyword=keyword, items=total)
    return total


def collect_videos(client: ChanmamaClient, conn, keyword: str,
                   max_pages: int = 3, page_size: int = 20):
    """按关键词搜索视频"""
    total = 0
    for page in range(1, max_pages + 1):
        try:
            data = client.aweme_search(keyword, page=page, size=page_size)
            items = data.get("data", {}).get("list", [])
            page_info = data.get("data", {}).get("page_info", {})

            for item in items:
                save_video(conn, item)
                total += 1

            total_pages = page_info.get("totalPage", 0)
            logger.info("  [%s] page=%d/%d items=%d",
                        keyword, page, min(total_pages, max_pages), len(items))

            if page >= total_pages or not items:
                break

        except APIError as e:
            logger.warning("  [%s] API错误: %s", keyword, e)
            break

    log_crawl(conn, "video_search", "success", keyword=keyword, items=total)
    return total


def main():
    conn = get_db()
    client = ChanmamaClient()

    # 1. 采集商品分类
    collect_categories(client, conn)

    # 2. 批量采集达人
    logger.info("=" * 60)
    logger.info("开始批量采集达人 (%d 个关键词)", len(DAREN_KEYWORDS))
    logger.info("=" * 60)

    total_daren = 0
    for kw in DAREN_KEYWORDS:
        count = collect_daren_by_keyword(client, conn, kw, max_pages=3, page_size=20)
        total_daren += count
        logger.info("  [%s] 累计: %d 条", kw, total_daren)

    logger.info("达人采集完成: 共 %d 条", total_daren)

    # 3. 采集部分视频
    logger.info("=" * 60)
    logger.info("采集视频数据 (Top 10 关键词)")
    logger.info("=" * 60)

    total_videos = 0
    for kw in DAREN_KEYWORDS[:10]:
        count = collect_videos(client, conn, kw, max_pages=2, page_size=20)
        total_videos += count

    logger.info("视频采集完成: 共 %d 条", total_videos)

    # 4. 统计
    import sqlite3
    daren_count = conn.execute("SELECT COUNT(*) FROM daren").fetchone()[0]
    video_count = conn.execute("SELECT COUNT(*) FROM video").fetchone()[0]
    cat_count = conn.execute("SELECT COUNT(*) FROM product_category").fetchone()[0]

    logger.info("=" * 60)
    logger.info("数据库统计:")
    logger.info("  达人: %d", daren_count)
    logger.info("  视频: %d", video_count)
    logger.info("  品类: %d", cat_count)

    conn.close()


if __name__ == "__main__":
    main()
