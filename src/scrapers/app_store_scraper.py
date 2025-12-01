# src/scrapers/app_store_scraper.py
import os
import sys
import time
from datetime import datetime
from typing import List, Dict, Any, Optional

import requests
from loguru import logger
from tqdm import tqdm

# 讓 Python 找到專案根
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.database.mongodb_client import MongoDBClient
from config.config import Config


class AppStoreScraper:
    """
    使用 Apple RSS (JSON) 抓 App Store 評論
    RSS 每頁最多 50 筆，支援翻頁直到抓滿或沒有更多資料
    """

    def __init__(self):
        self.db_client = MongoDBClient()
        self.config = Config.SCRAPER_CONFIG

        # requests 預設 header，避免被當成機器人
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        }

    def scrape_app_reviews(
        self, app_id: str, app_name: str, count: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        爬取 App Store 評論（RSS）
        Args:
            app_id: 可接受 'id123' or '123'
            app_name: APP 名稱
            count: 需要的評論數（預設用 Config）
        """
        if count is None:
            count = self.config["review_count"]

        # 清理 app_id
        if isinstance(app_id, str):
            app_id_clean = app_id.strip()
            if app_id_clean.lower().startswith("id"):
                app_id_clean = app_id_clean[2:]
            app_id_int = int(app_id_clean)
        else:
            app_id_int = int(app_id)

        country = self.config.get("country", "tw")
        logger.info(f"開始爬取 {app_name} (App Store RSS) id={app_id_int}")

        all_reviews: List[Dict[str, Any]] = []
        page = 1  # RSS page 從 1 開始

        try:
            with tqdm(total=count, desc=f"爬取 {app_name} (iOS)") as pbar:
                while len(all_reviews) < count:
                    url = (
                        f"https://itunes.apple.com/{country}/rss/customerreviews/"
                        f"page={page}/id={app_id_int}/sortby=mostrecent/json"
                    )

                    r = requests.get(url, headers=self.headers, timeout=15)

                    if r.status_code != 200:
                        logger.warning(
                            f"{app_name} RSS 回應非 200 (page={page}): {r.status_code}"
                        )
                        break

                    data = r.json()
                    entries = data.get("feed", {}).get("entry", [])

                    # 第一個 entry 常常是 app 資訊，不是評論
                    if entries and isinstance(entries, list):
                        review_entries = entries[1:] if len(entries) > 1 else []
                    else:
                        review_entries = []

                    if not review_entries:
                        logger.warning(f"{app_name} 已無更多評論 (page={page})")
                        break

                    for e in review_entries:
                        formatted = self._format_review(e, app_name, "app_store")
                        all_reviews.append(formatted)
                        pbar.update(1)
                        if len(all_reviews) >= count:
                            break

                    page += 1
                    time.sleep(self.config["delay_between_requests"])

            # 批次寫入 MongoDB
            if all_reviews:
                self.db_client.bulk_insert_reviews(all_reviews)
                logger.success(f"{app_name} 完成：共 {len(all_reviews)} 則 iOS 評論")
            else:
                logger.warning(f"{app_name} 沒抓到任何 iOS 評論")

            return all_reviews

        except Exception as e:
            logger.error(f"{app_name} RSS 爬取失敗: {e}")
            return []

    def _parse_date(self, s: Optional[str]) -> Optional[datetime]:
        """RSS 日期通常是 ISO 8601 字串"""
        if not s:
            return None
        try:
            # e.g. "2025-11-21T03:12:45-07:00" or "...Z"
            return datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None

    def _format_review(self, entry: dict, app_name: str, platform: str) -> Dict[str, Any]:
        """把 RSS entry 轉成 raw_reviews schema（content 必為字串）"""
        review_id = (
            entry.get("id", {}).get("label")
            or entry.get("id", "")
            or ""
        )

        author = entry.get("author", {}) or {}
        author_name = (
            author.get("name", {}).get("label")
            or author.get("name", "")
            or "anonymous"
        )

        content = (
            entry.get("content", {}).get("label")
            if isinstance(entry.get("content"), dict)
            else entry.get("content")
        )
        if content is None:
            content = ""

        rating_raw = (
            entry.get("im:rating", {}).get("label")
            if isinstance(entry.get("im:rating"), dict)
            else entry.get("im:rating")
        )
        try:
            rating = int(rating_raw) if rating_raw is not None else 0
        except Exception:
            rating = 0

        version = (
            entry.get("im:version", {}).get("label")
            if isinstance(entry.get("im:version"), dict)
            else entry.get("im:version")
        ) or "unknown"

        updated = (
            entry.get("updated", {}).get("label")
            if isinstance(entry.get("updated"), dict)
            else entry.get("updated")
        )
        review_date = self._parse_date(updated)

        return {
            "review_id": f"{platform}_{review_id}",
            "app_name": app_name,
            "platform": platform,
            "content": content,                 # ✅ 符合 validator (string)
            "rating": rating,
            "review_date": review_date or datetime.now(),
            "app_version": version,
            "user_name": author_name,
            "reply_text": None,
            "thumbs_up": 0,
            "created_at": datetime.now(),       # ✅ 符合 validator
            "raw_data": entry,
        }

    def scrape_all_apps(self):
        """爬取所有目標 App Store APP"""
        for app_config in Config.TARGET_APPS["app_store"]:
            self.scrape_app_reviews(
                app_id=app_config["app_id"],
                app_name=app_config["name"],
                count=self.config["review_count"],
            )
            logger.info(f"等待 {self.config['delay_between_requests']} 秒...")
            time.sleep(self.config["delay_between_requests"])
