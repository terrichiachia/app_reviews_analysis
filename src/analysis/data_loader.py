'''
Tool:資料載入
用於從 MongoDB 載入評論並轉換為 pandas DataFrame
'''

import os
import sys
from typing import Optional, Dict, Any, List
import pandas as pd
from datetime import datetime, timedelta

# 將專案目錄加入 Path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.database.mongodb_client import MongoDBClient
from loguru import logger

class ReviewDataLoader:
    '''評論資料Loader'''
    def __init__(self):
        self.client = MongoDBClient(auto_setup=False)

    

    def load_raw_reviews(
        self,
        app_name: Optional[str] = None,
        platform: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        rating: Optional[int] = None,
        limit: int=0
    ) -> pd.DataFrame:
        '''
        載入原始評論資料
        Args:
            app_name: APP 名稱篩選
            platform: 平台篩選 (google_play or app_store)
            start_date: 開始日期
            end_date: 結束日期
            rating: 評分篩選 (1-5)
            limit: 限制筆數 (0=不限制)
        Returns:
            pd.DataFrame: 評論資料
        '''
        query = self._build_query(app_name, platform, start_date, end_date, rating)

        logger.info(f'查詢條件: {query}')
        reviews = self.client.get_reviews(query=query, limit=limit, collection='raw')

        if not reviews:
            logger.warning('查詢結果為空')
            return pd.DataFrame()
        
        df = pd.DataFrame(reviews)

        # 移除 MongoDB 的 _id 欄位
        if '_id' in df.columns:
            df = df.drop('_id', axis=1)

        # 確保日期欄位是 datetime 格式
        if 'review_date' in df.columns:
            df['review_date'] = pd.to_datetime(df['review_date'])

        if 'created_at' in df.columns:
            df['created_at'] = pd.to_datetime(df['created_at'])

        logger.success(f'✅ 成功載入 {len(df)} 筆評論資料')

        return df
    
    def load_processed_reviews(
        self,
        app_name: Optional[str] = None,
        sentiment: Optional[str] = None,
        is_crash_related: Optional[bool] = None,
        limit: int = 0
    ) -> pd.DataFrame:
        '''
        載入處理後的評論資料
        Args:
            app_name: APP 名稱篩選
            sentiment: 情感篩選
            is_crash_related: 是否crashed
            limit: 限制筆數
        Returns:
            pd.DataFrame: 處理後的評論資料
        '''
        query: Dict[str,Any] = {}

        if app_name:
            query['app_name'] = app_name
        if sentiment:
            query['sentiment'] = sentiment
        if is_crash_related is not None:
            query['is_crash_related'] = is_crash_related

        logger.info(f'查詢條件: {query}')
        reviews = self.client.get_reviews(query=query, limit=limit, collection='processed')
        
        if not reviews:
            logger.warning('查詢結果為空')
            return pd.DataFrame()
        
        df = pd.DataFrame(reviews)

        if '_id' in df.columns:
            df = df.drop('_id', axis=1)

        logger.success(f'成功載入 {len(df)} 筆處理後的評論資料')
        return df
    
    def load_merged_reviews(
        self,
        app_name: Optional[str] = None,
        platform: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        limit: int = 0
    ) -> pd.DataFrame:
        '''
        載入合併的評論資料 (raw + processed)

        Returns:
            pd.DataFrame: 合併的評論資料
        '''
        # 載入原始資料
        raw_df = self.load_raw_reviews(
            app_name=app_name,
            platform=platform,
            start_date=start_date,
            end_date=end_date,
            limit=limit
        )
        if raw_df.empty:
            return pd.DataFrame()
        
        # 載入處理後的資料
        processed_df = self.load_processed_reviews(app_name=app_name, limit=0)

        if processed_df.empty:
            logger.warning('沒有處理後的資料，僅返回原始資料')
            return raw_df
        
        # 合併資料
        merged_df = df.merge(
            raw_df,
            processed_df,
            on='review_id',
            how='left',
            suffixes=('', '_processed')
        )
        logger.success(f'成功合併 {len(merged_df)} 筆評論資料')
        return merged_df
    
    def get_summary_stats(self, app_name: Optional[str] = None) -> Dict[str, Any]:
        '''
        統計摘要
        
        Returns:
            Dict: 統計資訊
        '''
        stats = self.client.get_statistics()

        if app_name:
            app_stats = [s for s in stats['app_stats'] if s['_id']['app_name'] == app_name]
            return {
                'app_name': app_name,
                'stats': app_stats,
                'last_updated': stats['last_updated']
            }
        return stats
    
    def _build_query(
        self,
        app_name: Optional[str],
        platform: Optional[str],
        start_date: Optional[datetime],
        end_date: Optional[datetime],
        rating: Optional[int]
    ) -> Dict[str, Any]:
        '''建立查詢條件'''
        query: Dict[str, Any] = {}

        if app_name:
            query['app_name'] = app_name
        
        if platform:
            query['platform'] = platform

        if start_date or end_date:
            query['review_date'] = {}
            if start_date:
                query['review_date']['$gte'] = start_date # 在 start_date之後
            if end_date:
                query['review_date']['$lte'] = end_date # 在 end_date 之前

        if rating:
            query['rating'] = rating
        
        return query
    
    def close(self):
        '''關閉 MongoDB 連線'''
        self.client.close()

    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        
