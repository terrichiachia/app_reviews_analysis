import os
from dotenv import load_dotenv
import random

load_dotenv()

class Config:
    # MongoDB設定
    MONGO_URI = os.getenv('MONGO_URI')
    MONGO_DB = 'securities_reviews'

    # 目標APP列表
    TARGET_APPS = {
        # 目標爬取: 元大:投資先生, 富邦:富邦e點通, 國泰:國泰證券, 永豐:大戶投
        'google_play':[
            {'app_id':'com.yuanta.android.nexus', 'name':'元大證券'},
            {'app_id':'com.fbs', 'name': '富邦證券'},
            {'app_id':'com.cathaysec.eservice', 'name': '國泰證券'},
            {'app_id':'com.sinopac.ismartstock', 'name': '永豐證券'}
        ],
        'app_store':[
            {'app_id':1382114621, 'name':'元大證券'},
            {'app_id':363720354, 'name':'富邦證券'},
            {'app_id':1228503534, 'name':'國泰證券'},
            {'app_id':1551600164, 'name':'永豐證券'}
        ]
    }

    # 爬蟲設定
    SCRAPER_CONFIG = {
        'lang': 'zh-TW',
        'country': 'tw',
        'review_count': 3000,
        'delay_between_requests': random.randint(2,5)
    }
