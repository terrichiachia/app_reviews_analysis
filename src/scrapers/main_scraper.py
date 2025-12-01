# src/scrapers/main_scraper.py
from loguru import logger
from src.scrapers.google_play_scraper import GooglePlayScraper
from src.scrapers.app_store_scraper import AppStoreScraper
from src.database.mongodb_client import MongoDBClient
import sys

# 設定日誌
logger.add(
    'logs/scraper_{time}.log',
    rotation='1 day',
    retention='7 days',
    level='INFO'
)

def main():
    logger.info('=' * 50)
    logger.info('證券 APP 評論爬蟲開始執行')
    logger.info('=' * 50)

    # 初始化
    db_client = MongoDBClient()
    gp_scraper = GooglePlayScraper()
    as_scraper = AppStoreScraper()

    try:
        # 爬取 Google Play
        logger.info('開始爬取 Google Play 評論...')
        gp_scraper.scrape_all_apps()

        # 爬取 App Store
        logger.info('開始爬取 App Store 評論...')
        as_scraper.scrape_all_apps()

        # 統計結果
        logger.info('=' * 50)
        logger.info('爬取完成!統計結果:')
        logger.info('=' * 50)

        total_count = db_client.get_review_count()
        logger.info(f'總評論數量: {total_count}')

        for app_name in ['元大證券', '國泰證券', '富邦證券', '永豐證券']:
            gp_count = db_client.get_review_count(app_name=app_name, platform="google_play")
            as_count = db_client.get_review_count(app_name=app_name, platform="app_store")
            date_range = db_client.get_date_range(app_name=app_name)

            logger.info(f'\n{app_name}')
            logger.info(f' Google Play: {gp_count} 則')
            logger.info(f' App Store: {as_count} 則')
            logger.info(f"  時間範圍: {date_range['oldest']} ~ {date_range['newest']}")
    except Exception as e:
        logger.error(f'爬取過程發生錯誤: {e}')
        sys.exit(1)

if __name__  == '__main__':
    main()