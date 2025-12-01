"""
評論處理流程
整合文字處理和情感分析，批次處理評論並存入 processed_reviews
GPU 加速版本
"""

import os
import sys
from datetime import datetime
from typing import List, Dict, Any, Optional
import pandas as pd
from loguru import logger

# 確保專案根在 sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.database.mongodb_client import MongoDBClient
from src.analysis.text_processor import TextProcessor
from src.analysis.sentiment_analyzer import SentimentAnalyzer


class ReviewProcessor:
    """評論處理器（GPU 加速版本）"""
    
    def __init__(
        self,
        text_processor: Optional[TextProcessor] = None,
        sentiment_analyzer: Optional[SentimentAnalyzer] = None,
        db_client: Optional[MongoDBClient] = None,
        use_gpu: bool = True,  # 新增：是否使用 GPU
        gpu_batch_size: int = 256  # 新增：GPU 批次大小
    ):
        """
        初始化評論處理器
        
        Args:
            text_processor: 文字處理器實例
            sentiment_analyzer: 情感分析器實例
            db_client: MongoDB 客戶端實例
            use_gpu: 是否使用 GPU（自動偵測）
            gpu_batch_size: GPU 批次處理大小
        """
        logger.info("🔧 初始化 ReviewProcessor")
        
        # 決定使用的設備
        device = None if use_gpu else -1  # None = 自動選擇, -1 = 強制 CPU
        
        # 初始化各組件
        if text_processor is None:
            self.text_processor = TextProcessor(
                device=device,
                batch_size=gpu_batch_size
            )
        else:
            self.text_processor = text_processor
        
        if sentiment_analyzer is None:
            self.sentiment_analyzer = SentimentAnalyzer(
                device='cuda' if use_gpu else 'cpu',
                batch_size=gpu_batch_size
            )
        else:
            self.sentiment_analyzer = sentiment_analyzer
        
        self.db_client = db_client or MongoDBClient(auto_setup=False)
        
        # 顯示設備資訊
        logger.info("=" * 60)
        logger.info("設備資訊")
        logger.info("=" * 60)
        logger.info(f"文字處理器: {self.text_processor.get_device_info()}")
        logger.info(f"情感分析器: {self.sentiment_analyzer.get_device_info()}")
        logger.info("=" * 60)
        
        logger.success("✅ ReviewProcessor 初始化完成")
    
    def process_review(self, review: Dict[str, Any]) -> Dict[str, Any]:
        """
        處理單一評論
        
        Args:
            review: 原始評論資料
            
        Returns:
            Dict: 處理後的評論資料
        """
        content = review.get('content', '')
        
        # 分詞
        tokens = self.text_processor.tokenize(content, remove_stopwords=True)
        
        # 情感分析
        sentiment_result = self.sentiment_analyzer.analyze(content)
        
        # 簡單的崩潰關鍵字偵測
        crash_keywords = ['閃退', '當機', '卡住', 'crash', '崩潰', '強制關閉', '無回應']
        is_crash_related = any(keyword in content for keyword in crash_keywords)
        
        # 建立處理後的資料
        processed = {
            'review_id': review['review_id'],
            'app_name': review.get('app_name'),
            'platform': review.get('platform'),
            'review_date': review.get('review_date'),
            'rating': review.get('rating'),
            'content': content,
            'tokens': tokens,
            'token_count': len(tokens),
            'sentiment': sentiment_result['sentiment'],
            'sentiment_score': sentiment_result['sentiment_score'],
            'sentiment_probabilities': sentiment_result['probabilities'],
            'is_crash_related': is_crash_related,
            'tags': self._extract_tags(tokens, sentiment_result['sentiment']),
            'processed_at': datetime.now()
        }
        
        return processed
    
    def process_batch(
        self,
        reviews: List[Dict[str, Any]],
        batch_size: Optional[int] = None,
        save_to_db: bool = True
    ) -> List[Dict[str, Any]]:
        """
        批次處理評論（GPU 加速）
        
        Args:
            reviews: 評論列表
            batch_size: 批次大小（None 使用預設值）
            save_to_db: 是否儲存到資料庫
            
        Returns:
            List[Dict]: 處理後的評論列表
        """
        if not reviews:
            logger.warning("⚠️ 評論列表為空")
            return []
        
        logger.info("=" * 60)
        logger.info(f"開始處理 {len(reviews)} 筆評論...")
        logger.info("=" * 60)
        
        import time
        start_time = time.time()
        
        # 提取文字內容
        texts = [r.get('content', '') for r in reviews]
        
        # 批次分詞
        logger.info("📝 執行批次分詞...")
        tokenize_start = time.time()
        all_tokens = self.text_processor.batch_tokenize(
            texts,
            batch_size=batch_size,
            show_progress=True
        )
        tokenize_time = time.time() - tokenize_start
        logger.info(f"✅ 分詞完成，耗時: {tokenize_time:.2f} 秒 ({len(texts)/tokenize_time:.1f} 筆/秒)")
        
        # 批次情感分析
        logger.info("😊 執行批次情感分析...")
        sentiment_start = time.time()
        all_sentiments = self.sentiment_analyzer.batch_analyze(
            texts,
            batch_size=batch_size,
            show_progress=True
        )
        sentiment_time = time.time() - sentiment_start
        logger.info(f"✅ 情感分析完成，耗時: {sentiment_time:.2f} 秒 ({len(texts)/sentiment_time:.1f} 筆/秒)")
        
        # 組合結果
        logger.info("🔧 組合處理結果...")
        processed_reviews = []
        for i, review in enumerate(reviews):
            tokens = all_tokens[i] if i < len(all_tokens) else []
            sentiment_result = all_sentiments[i] if i < len(all_sentiments) else {
                'sentiment': 'neutral',
                'sentiment_score': 0.5,
                'probabilities': {}
            }
            
            content = review.get('content', '')
            crash_keywords = ['閃退', '當機', '卡住', 'crash', '崩潰', '強制關閉', '無回應']
            is_crash_related = any(keyword in content for keyword in crash_keywords)
            
            processed = {
                'review_id': review['review_id'],
                'app_name': review.get('app_name'),
                'platform': review.get('platform'),
                'review_date': review.get('review_date'),
                'rating': review.get('rating'),
                'content': content,
                'tokens': tokens,
                'token_count': len(tokens),
                'sentiment': sentiment_result['sentiment'],
                'sentiment_score': sentiment_result['sentiment_score'],
                'sentiment_probabilities': sentiment_result['probabilities'],
                'is_crash_related': is_crash_related,
                'tags': self._extract_tags(tokens, sentiment_result['sentiment']),
                'processed_at': datetime.now()
            }
            
            processed_reviews.append(processed)
        
        total_time = time.time() - start_time
        
        logger.success("=" * 60)
        logger.success(f"✅ 處理完成 {len(processed_reviews)} 筆評論")
        logger.success(f"⏱️  總耗時: {total_time:.2f} 秒 ({len(reviews)/total_time:.1f} 筆/秒)")
        logger.success(f"   - 分詞: {tokenize_time:.2f} 秒")
        logger.success(f"   - 情感分析: {sentiment_time:.2f} 秒")
        logger.success("=" * 60)
        
        # 儲存到資料庫
        if save_to_db:
            self._save_to_db(processed_reviews)
        
        # 清理 GPU 快取
        self.text_processor.clear_gpu_cache()
        self.sentiment_analyzer.clear_gpu_cache()
        
        return processed_reviews
    
    def process_unprocessed_reviews(
        self,
        app_name: Optional[str] = None,
        limit: int = 0
    ) -> int:
        """
        處理尚未處理的評論
        
        Args:
            app_name: 指定 APP 名稱
            limit: 限制處理數量
            
        Returns:
            int: 處理的評論數量
        """
        logger.info("🔍 尋找未處理的評論...")
        
        # 取得已處理的 review_id
        processed_ids = set(
            doc['review_id']
            for doc in self.db_client.processed_reviews.find({}, {'review_id': 1})
        )
        
        logger.info(f"已處理: {len(processed_ids)} 筆")
        
        # 取得所有原始評論
        query = {}
        if app_name:
            query['app_name'] = app_name
        
        raw_reviews = self.db_client.get_reviews(query=query, limit=limit, collection="raw")
        
        # 過濾未處理的
        unprocessed = [r for r in raw_reviews if r['review_id'] not in processed_ids]
        
        logger.info(f"找到 {len(unprocessed)} 筆未處理的評論")
        
        if not unprocessed:
            logger.info("✅ 沒有需要處理的評論")
            return 0
        
        # 批次處理
        self.process_batch(unprocessed, save_to_db=True)
        
        return len(unprocessed)
    
    def _extract_tags(self, tokens: List[str], sentiment: str) -> List[str]:
        """提取標籤"""
        tags = []
        
        feature_keywords = {
            '介面', 'UI', '設計', '功能', '操作', '使用', '體驗',
            '速度', '效能', '流暢', '穩定', '更新', '版本'
        }
        
        problem_keywords = {
            '閃退', '當機', 'bug', '錯誤', '問題', '無法', '不能',
            '卡', '慢', '延遲', '崩潰', '修復', '改善'
        }
        
        tokens_set = set(tokens)
        
        if tokens_set & feature_keywords:
            tags.append('功能相關')
        
        if tokens_set & problem_keywords:
            tags.append('問題回報')
        
        if sentiment == 'positive':
            tags.append('正面評價')
        elif sentiment == 'negative':
            tags.append('負面評價')
        
        return tags
    
    def _save_to_db(self, processed_reviews: List[Dict[str, Any]]) -> None:
        """儲存處理後的評論到資料庫"""
        if not processed_reviews:
            return
        
        logger.info(f"💾 儲存 {len(processed_reviews)} 筆處理後的評論到資料庫...")
        
        try:
            from pymongo import UpdateOne
            
            operations = [
                UpdateOne(
                    {'review_id': review['review_id']},
                    {'$set': review},
                    upsert=True
                )
                for review in processed_reviews
            ]
            
            result = self.db_client.processed_reviews.bulk_write(operations, ordered=False)
            
            logger.success(
                f"✅ 儲存完成: 新增 {result.upserted_count} 筆, "
                f"更新 {result.modified_count} 筆"
            )
            
        except Exception as e:
            logger.error(f"❌ 儲存失敗: {e}")
    
    def close(self):
        """關閉資源"""
        if self.db_client:
            self.db_client.close()
        
        # 最後清理一次 GPU 快取
        self.text_processor.clear_gpu_cache()
        self.sentiment_analyzer.clear_gpu_cache()


# 測試和執行
if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("評論處理流程 (GPU 加速)")
    logger.info("=" * 60)
    
    try:
        # 初始化處理器（使用 GPU）
        processor = ReviewProcessor(use_gpu=True, gpu_batch_size=256)
        
        # 處理所有未處理的評論
        count = processor.process_unprocessed_reviews()
        
        logger.success(f"🎉 處理完成！共處理 {count} 筆評論")
        
        # 關閉資源
        processor.close()
        
    except Exception as e:
        logger.error(f"❌ 處理失敗: {e}")
        raise