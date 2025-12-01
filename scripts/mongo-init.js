// 連線到securities_reviews資料庫
// 設定要建立的Collections名單
// 逐一建立每個Collection


// 取得資料庫實例
db = db.getSiblingDB('securities_reviews');

print('開始初始化資料庫...')

// Collections 設定
const collections = [
    {name: 'raw_reviews', description: '原始評論資料'},
    {name: 'processed_reviews', description: '處理後的評論資料'},
    {name: 'sentiment_results', description: '情緒分析結果'},
    {name: 'topics', description: '主題模型結果'},
    {name: 'scraper_logs', description: '爬蟲日誌紀錄'},
    {name: 'analysis_cache', description: '分析結果快取'}
]

// 建立 Collections
// iterate through collections array and create each collection
collections.forEach(function(coll)){
    try {
        db.createcCollection(coll.name);
        print('${coll.name.padEnd(20)} - ${coll.description}');
    } catch (e) {
        print('${coll.name.padEnd(25)} - 已存在或建立失敗');
    }
}

print('初始化完成')
print('資料庫名稱: ' + db.getName());
print('Collections 總數: ' + db.getCollectionNames().length);