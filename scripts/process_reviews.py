"""
評論處理執行腳本
用於批次處理評論資料
"""

import os
import sys
import argparse
from loguru import logger

# 確保專案根在 sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.preprocessing.review_processor import ReviewProcessor


def main():
    parser = argparse.ArgumentParser(description='處理評論資料')
    parser.add_argument(
        '--app-name',
        type=str,
        help='指定要處理的 APP 名稱'
    )
    parser.add_argument(
        '--limit',
        type=int,
        default=0,
        help='限制處理數量 (0 = 不限制)'
    )
    
    args = parser.parse_args()
    
    logger.info("=" * 60)
    logger.info("開始處理評論")
    logger.info("=" * 60)
    
    if args.app_name:
        logger.info(f"APP: {args.app_name}")
    if args.limit > 0:
        logger.info(f"限制: {args.limit} 筆")
    
    try:
        # 初始化處理器
        processor = ReviewProcessor()
        
        # 處理未處理的評論
        count = processor.process_unprocessed_reviews(
            app_name=args.app_name,
            limit=args.limit
        )
        
        logger.success(f"🎉 處理完成！共處理 {count} 筆評論")
        
        # 關閉資源
        processor.close()
        
    except Exception as e:
        logger.error(f"❌ 處理失敗: {e}")
        raise


if __name__ == "__main__":
    main()