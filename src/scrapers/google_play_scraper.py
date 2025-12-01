# src/scrapers/google_play_scraper.py

from google_play_scraper import app, reviews, Sort
from datetime import datetime
import time
from tqdm import tqdm
from loguru import logger
from src.database.mongodb_client import MongoDBClient
from config.config import Config

class GooglePlayScraper:
    def __init__(self):
        self.db_client = MongoDBClient()
        self.config = Config.SCRAPER_CONFIG

    def scrape_app_reviews(self, app_id, app_name, count=3000):
        '''
        爬取 Google Play 評論
        Args:
            app_id: APP 的 package name
            app_name: APP 名稱
            count: 要爬取的評論數量
        '''
        logger.info(f'開始爬取: {app_name} (Google Play)')

        all_reviews = []
        continuation_token = None

        try:
            # 先獲取 APP 基本資訊
            app_info = app(app_id, lang=self.config['lang'], country=self.config['country'])
            logger.info(f"APP 資訊: {app_info['title']} - 評分 {app_info['score']}")

            # 分批爬取評論
            with tqdm(total=count, desc=f'爬取 {app_name}') as pbar:
                while len(all_reviews) < count:
                    result, continuation_token = reviews(
                        app_id,
                        lang=self.config['lang'],
                        country=self.config['country'],
                        sort=Sort.NEWEST,
                        count=min(200, count - len(all_reviews)),
                        continuation_token=continuation_token
                    )

                    if not result:
                        logger.warning(f'{app_name} 已無更多評論')
                        break

                    # 轉換格式並儲存
                    for review in result:
                        formatted_review = self._format_review(review, app_name, 'google_play')
                        all_reviews.append(formatted_review)

                    pbar.update(len(result))

                    # 避免被擋,加入延遲
                    time.sleep(self.config['delay_between_requests'])

                    # 如果沒有下一頁,結束
                    if not continuation_token:
                        break

            # 批次寫入 MongoDB
            if all_reviews:
                self.db_client.bulk_insert_reviews(all_reviews)
                logger.success(f"{app_name} 完成：共 {len(all_reviews)} 則評論")
            return all_reviews
        
        except Exception as e:
            logger.error(f'{app_name} 爬取失敗: {e}')
            return []
        
    def _format_review(self, review: dict, app_name: str, platform: str):
        """統一評論格式（符合 raw_reviews validator）"""
        return {
            "review_id": f"{platform}_{review.get('reviewId')}",
            "app_name": app_name,
            "platform": platform,
            "content": review.get("content", ""),
            "rating": int(review.get("score", 0)),
            "review_date": review.get("at"),
            "app_version": review.get("reviewCreatedVersion", "unknown"),
            "user_name": review.get("userName", "anonymous"),
            "reply_text": review.get("replyContent"),
            "thumbs_up": review.get("thumbsUpCount", 0),
            "created_at": datetime.now(),
            "raw_data": review,
        }
    
    def scrape_all_apps(self):
        """爬取所有目標 Google Play APP"""
        for app_config in Config.TARGET_APPS["google_play"]:
            self.scrape_app_reviews(
                app_id=app_config["app_id"],
                app_name=app_config["name"],
                count=self.config["review_count"],
            )
            logger.info(f"等待 {self.config['delay_between_requests']} 秒...")
            time.sleep(self.config["delay_between_requests"])
