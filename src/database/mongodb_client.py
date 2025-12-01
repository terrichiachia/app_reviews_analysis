"""
MongoDB Client
職責:
1. 管理資料庫連線
2. 動態建立和管理索引
3. 資料驗證
4. CRUD 操作
"""

import os
import sys
from datetime import datetime
from typing import List, Dict, Optional, Any, Tuple
from urllib.parse import quote_plus

# === 確保專案根在 sys.path，讓 config 可被 import ===
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from pymongo import MongoClient, ASCENDING, DESCENDING, UpdateOne
from pymongo.errors import DuplicateKeyError, OperationFailure
from loguru import logger
from config.config import Config


# === 強制 loguru 印到 console（避免無輸出） ===
logger.remove()
logger.add(sys.stderr, level="INFO")


def _safe_mongo_uri(uri: str) -> str:
    """
    若 Mongo URI 的 username/password 含特殊字元（如 @, :, /），
    PyMongo 會要求 RFC3986 encode。
    這裡做最小修正：只 encode user/pass。
    """
    if not uri:
        raise ValueError("Config.MONGO_URI 為空，請檢查 .env")

    # 只處理 mongodb://user:pass@host... 這種格式
    if "mongodb://" not in uri or "@" not in uri:
        return uri

    try:
        prefix, rest = uri.split("mongodb://", 1)
        userinfo, hostpart = rest.split("@", 1)

        if ":" in userinfo:
            user, pwd = userinfo.split(":", 1)
            user_enc = quote_plus(user)
            pwd_enc = quote_plus(pwd)
            return f"mongodb://{user_enc}:{pwd_enc}@{hostpart}"
        else:
            # 沒有密碼就只 encode user
            return f"mongodb://{quote_plus(userinfo)}@{hostpart}"
    except Exception:
        # 解析失敗就原樣回傳，讓 PyMongo 自己報錯
        return uri


class MongoDBClient:
    """MongoDB Client: 負責動態索引管理和資料驗證"""

    def __init__(self, auto_setup: bool = True):
        """
        Initialize MongoDB 連線

        Args:
            auto_setup: 是否自動設置索引和驗證規則
        """
        try:
            uri = _safe_mongo_uri(Config.MONGO_URI)

            self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)

            # 測試連線
            self.client.admin.command("ping")
            logger.success("✅ MongoDB 連線成功")

            # 選擇資料庫
            self.db = self.client[Config.MONGO_DB]

            # Collections 參照
            self.raw_reviews = self.db["raw_reviews"]
            self.processed_reviews = self.db["processed_reviews"]
            self.sentiment_results = self.db["sentiment_results"]
            self.topics = self.db["topics"]
            self.scraper_logs = self.db["scraper_logs"]
            self.analysis_cache = self.db["analysis_cache"]

            # 自動設置
            if auto_setup:
                self._setup_indexes()
                self._setup_validators()

        except Exception as e:
            logger.error(f"MongoDB 連線失敗: {e}")
            raise

    # =========================
    # 索引管理
    # =========================
    def _setup_indexes(self):
        """
        建立和管理所有索引
        重複執行 create_index 不會出錯（MongoDB 會識別同名索引）
        """
        logger.info("🔧 設置索引中...")
        try:
            # raw_reviews
            self.raw_reviews.create_index(
                "review_id",
                unique=True,
                name="idx_review_id",
            )

            # 複合索引: 常用查詢組合
            self.raw_reviews.create_index(
                [
                    ("app_name", ASCENDING),
                    ("platform", ASCENDING),
                    ("review_date", DESCENDING),
                ],
                name="idx_app_platform_date",
            )

            # 單一索引：rating
            self.raw_reviews.create_index(
                [("rating", ASCENDING)],
                name="idx_rating",
            )

            # 複合索引：APP + 日期
            self.raw_reviews.create_index(
                [
                    ("app_name", ASCENDING),
                    ("review_date", DESCENDING),
                ],
                name="idx_app_date",
            )

            logger.success("✅ raw_reviews 索引設置完成")

            # processed_reviews
            logger.info("🔧 processed_reviews 索引設置中...")

            self.processed_reviews.create_index(
                "review_id",
                unique=True,
                name="idx_processed_review_id",
            )

            self.processed_reviews.create_index(
                [("sentiment", ASCENDING)],
                name="idx_sentiment",
            )

            self.processed_reviews.create_index(
                [("tags", ASCENDING)],
                name="idx_tags",
            )

            self.processed_reviews.create_index(
                [
                    ("app_name", ASCENDING),
                    ("sentiment", ASCENDING),
                    ("review_date", DESCENDING),
                ],
                name="idx_app_sentiment_date",
            )

            self.processed_reviews.create_index(
                [("is_crash_related", ASCENDING)],
                name="idx_crash",
            )

            logger.success("✅ processed_reviews 索引設置完成")

            # scraper_logs
            logger.info("🔧 scraper_logs 索引設置中...")

            self.scraper_logs.create_index(
                [("timestamp", DESCENDING)],
                name="idx_timestamp",
            )

            self.scraper_logs.create_index(
                [
                    ("app_name", ASCENDING),
                    ("status", ASCENDING),
                ],
                name="idx_app_status",
            )

            logger.success("✅ scraper_logs 索引設置完成")

            # analysis_cache
            logger.info("🔧 analysis_cache 索引設置中...")

            # TTL 索引：7天後過期（欄位固定用 created_at）
            self.analysis_cache.create_index(
                [("created_at", ASCENDING)],
                expireAfterSeconds=604800,
                name="idx_cache_ttl",
            )

            self.analysis_cache.create_index(
                [("cache_key", ASCENDING)],
                unique=True,
                name="idx_cache_key",
            )

            logger.success("✅ analysis_cache 索引設置完成")
            logger.success("🎉 所有索引設置完成！")

        except Exception as e:
            logger.warning(f"⚠️ 索引建立過程有警告: {e}")

    # =========================
    # 驗證規則
    # =========================
    def _setup_validators(self):
        """
        設定資料驗證規則（MongoDB Schema Validation）
        """
        logger.info("🔧 設置資料驗證規則中...")
        try:
            raw_reviews_validator = {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": [
                        "review_id",
                        "app_name",
                        "platform",
                        "review_date",
                        "rating",
                        "content",
                    ],
                    "properties": {
                        "review_id": {"bsonType": "string"},
                        "app_name": {"bsonType": "string"},
                        "platform": {
                            "bsonType": "string",
                            "enum": ["google_play", "app_store"],
                        },
                        "review_date": {"bsonType": "date"},
                        "rating": {
                            "bsonType": "int",
                            "minimum": 1,
                            "maximum": 5,
                        },
                        "content": {"bsonType": "string"},
                    },
                }
            }

            self.db.command(
                {
                    "collMod": "raw_reviews",
                    "validator": raw_reviews_validator,
                    "validationLevel": "moderate",
                }
            )
            logger.success("✅ raw_reviews 驗證規則設置完成")

            processed_reviews_validator = {
                "$jsonSchema": {
                    "bsonType": "object",
                    "required": ["review_id", "sentiment"],
                    "properties": {
                        "review_id": {"bsonType": "string"},
                        "sentiment": {
                            "enum": ["positive", "negative", "neutral"],
                        },
                        "sentiment_score": {
                            "bsonType": ["double", "int"],
                            "minimum": 0,
                            "maximum": 1,
                        },
                        "tags": {"bsonType": "array"},
                        "is_crash_related": {"bsonType": "bool"},
                    },
                }
            }

            self.db.command(
                {
                    "collMod": "processed_reviews",
                    "validator": processed_reviews_validator,
                    "validationLevel": "moderate",
                }
            )

            logger.success("✅ processed_reviews 驗證規則設置完成")
            logger.success("✅ 資料驗證設置完成")

        except OperationFailure as e:
            logger.warning(f"資料驗證設置失敗（可忽略）: {e}")
        except Exception as e:
            logger.warning(f"⚠️ 資料驗證設置過程有警告: {e}")

    # =========================
    # 工具
    # =========================
    def list_indexes(self, collection_name: str) -> List[Dict[str, Any]]:
        collection = self.db[collection_name]
        indexes = list(collection.list_indexes())

        logger.info(f"\n{collection_name} 索引列表:")
        for idx in indexes:
            logger.info(f" - {idx['name']}: {idx.get('key', {})}")

        return indexes

    # =========================
    # 寫入操作
    # =========================
    def insert_review(self, review_data: Dict[str, Any]) -> bool:
        try:
            self.raw_reviews.update_one(
                {"review_id": review_data["review_id"]},
                {"$set": review_data},
                upsert=True,
            )
            return True
        except Exception as e:
            logger.error(f"插入評論失敗: {e}")
            return False

    def bulk_insert_reviews(self, reviews_list: List[Dict[str, Any]]) -> Optional[int]:
        if not reviews_list:
            logger.warning("⚠️ 評論列表為空，跳過插入")
            return 0

        try:
            operations = [
                UpdateOne(
                    {"review_id": review["review_id"]},
                    {"$set": review},
                    upsert=True,
                )
                for review in reviews_list
            ]

            result = self.raw_reviews.bulk_write(operations, ordered=False)

            inserted = result.upserted_count
            updated = result.modified_count

            logger.info(f"批次操作完成: 新增 {inserted}筆, 更新 {updated}筆評論")
            return inserted + updated

        except KeyError as e:
            logger.error(f"評論資料缺少必要欄位: {e}")
            return None
        except Exception as e:
            logger.error(f"批次插入失敗: {e}")
            return None

    # =========================
    # 查詢操作
    # =========================
    def get_review_count(
        self,
        app_name: Optional[str] = None,
        platform: Optional[str] = None,
        collection: str = "raw",
    ) -> int:
        query: Dict[str, Any] = {}
        if app_name:
            query["app_name"] = app_name
        if platform:
            query["platform"] = platform

        coll = self.raw_reviews if collection == "raw" else self.processed_reviews
        return coll.count_documents(query)

    def get_date_range(self, app_name: Optional[str] = None) -> Dict[str, Any]:
        query = {"app_name": app_name} if app_name else {}

        oldest = self.raw_reviews.find_one(query, sort=[("review_date", ASCENDING)])
        newest = self.raw_reviews.find_one(query, sort=[("review_date", DESCENDING)])

        return {
            "oldest": oldest["review_date"] if oldest else None,
            "newest": newest["review_date"] if newest else None,
        }

    def get_reviews(
        self,
        query: Optional[Dict[str, Any]] = None,
        limit: int = 0,
        collection: str = "raw",
    ) -> List[Dict[str, Any]]:
        query = query or {}
        coll = self.raw_reviews if collection == "raw" else self.processed_reviews
        return list(coll.find(query).limit(limit))

    # =========================
    # 日誌操作
    # =========================
    def log_scraper_run(
        self,
        app_name: str,
        platform: str,
        status: str,
        count: int,
        message: str = "",
    ):
        log_data = {
            "app_name": app_name,
            "platform": platform,
            "status": status,
            "count": count,
            "message": message,
            "timestamp": datetime.now(),
        }
        self.scraper_logs.insert_one(log_data)

    def get_scraper_logs(
        self, app_name: Optional[str] = None, limit: int = 10
    ) -> List[Dict[str, Any]]:
        query = {"app_name": app_name} if app_name else {}
        return list(
            self.scraper_logs.find(query)
            .sort("timestamp", DESCENDING)
            .limit(limit)
        )

    # =========================
    # 統計
    # =========================
    def get_statistics(self) -> Dict[str, Any]:
        total_count = self.raw_reviews.count_documents({})

        pipeline = [
            {
                "$group": {
                    "_id": {
                        "app_name": "$app_name",
                        "platform": "$platform",
                    },
                    "count": {"$sum": 1},
                    "avg_rating": {"$avg": "$rating"},
                    "min_date": {"$min": "$review_date"},
                    "max_date": {"$max": "$review_date"},
                }
            },
            {"$sort": {"_id.app_name": 1}},
        ]

        app_stats = list(self.raw_reviews.aggregate(pipeline))

        return {
            "total_count": total_count,
            "app_stats": app_stats,
            "last_updated": datetime.now(),
        }

    # =========================
    # 程式層驗證
    # =========================
    def validate_review_data(self, review_data: Dict[str, Any]) -> Tuple[bool, str]:
        required_fields = [
            "review_id",
            "app_name",
            "platform",
            "review_date",
            "rating",
            "content",
        ]

        for field in required_fields:
            if field not in review_data:
                return False, f"缺少必要欄位: {field}"

        if review_data["platform"] not in ["google_play", "app_store"]:
            return False, f"無效的平台: {review_data['platform']}"

        if not (1 <= int(review_data["rating"]) <= 5):
            return False, f"評分必須在1到5之間: {review_data['rating']}"

        return True, ""

    # =========================
    # 資源管理
    # =========================
    def close(self):
        if hasattr(self, "client"):
            self.client.close()
            logger.info("MongoDB 連線已關閉")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# =========================
# 測試
# =========================
def test_connection():
    logger.info("=" * 60)
    logger.info("測試 MongoDB 連線")
    logger.info("=" * 60)

    try:
        with MongoDBClient() as client:
            test_review = {
                "review_id": "test123",
                "app_name": "TestApp",
                "platform": "google_play",
                "content": "這是測試評論",
                "rating": 5,
                "review_date": datetime.now(),
                "created_at": datetime.now(),
            }

            is_valid, error_msg = client.validate_review_data(test_review)
            if is_valid:
                logger.success("✅ 驗證資料通過")
                client.insert_review(test_review)
                logger.success("✅ 測試資料插入成功")
            else:
                logger.error(f"❌ 資料驗證失敗: {error_msg}")

            count = client.get_review_count(app_name="TestApp")
            logger.info(f"TestApp 評論數量: {count}")

            client.list_indexes("raw_reviews")

            client.raw_reviews.delete_one({"review_id": "test123"})
            logger.success("✅ 測試資料刪除成功")

        logger.success("🎉 MongoDB 連線測試完成")

    except Exception as e:
        logger.error(f"測試失敗: {e}")
        raise


if __name__ == "__main__":
    os.makedirs("logs", exist_ok=True)
    logger.add("logs/mongodb_test_{time}.log", rotation="1 day")
    test_connection()
