"""
資料庫重置工具
用於清空資料並重新初始化索引和驗證規則
⚠️ 注意:會刪除所有資料！
"""
import sys
sys.path.append('.')

from src.database.mongodb_client import MongoDBClient
from loguru import logger

def reset_database():
    """重置資料庫"""
    print("=" * 60)
    print("⚠️  資料庫重置工具")
    print("=" * 60)
    print("\n這將會：")
    print("1. 刪除所有 Collections 的資料")
    print("2. 重新建立索引")
    print("3. 重新設置驗證規則")
    print("\n⚠️  警告：所有資料將被永久刪除！")
    
    confirm = input("\n確定要繼續嗎？請輸入 'DELETE ALL DATA' 確認: ")
    
    if confirm != "DELETE ALL DATA":
        print("❌ 操作已取消")
        return
    
    print("\n開始重置...")
    
    with MongoDBClient(auto_setup=False) as client:
        # 刪除所有資料
        collections = [
            "raw_reviews",
            "processed_reviews",
            "sentiment_results",
            "topics",
            "scraper_logs",
            "analysis_cache"
        ]
        
        for coll_name in collections:
            result = client.db[coll_name].delete_many({})
            logger.info(f"🗑️  {coll_name}: 刪除 {result.deleted_count} 筆資料")
        
        # 重新設置
        logger.info("\n🔧 重新建立索引和驗證規則...")
        client._setup_indexes()
        client._setup_validators()
        
        logger.success("\n✅ 資料庫重置完成！")

if __name__ == "__main__":
    reset_database()