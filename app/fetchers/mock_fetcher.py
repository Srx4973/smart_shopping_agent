

def fetch_mock_data(keyword: str) -> list:
    return [
        {
            "platform": "淘宝",
            "item_id": "mock_1001",
            "title": "Redmi K70 12GB+256GB 直屏 游戏手机",
            "url": "https://item.taobao.com/item.htm?id=mock_1001",
            "price": 2499.0,
            "original_price": 2699.0,
            "promo_tags": ["包邮", "百亿补贴"],
            "skus": [
                {"sku_id": "s1", "name": "12GB+256GB 墨羽", "price": 2499.0, "stock": 100},
                {"sku_id": "s2", "name": "16GB+512GB 墨羽", "price": 2899.0, "stock": 50},
            ],
            "shop_name": "Redmi官方旗舰店",
            "shop_ratings": {"宝贝质量": "4.9分 超过99%同行"},
            "shop_tags": ["官方旗舰店"],
            "reviews": [
                {"rate": "1", "content": "直屏打原神很流畅，发热控制不错", "date": "2026-12-01"},
                {"rate": "1", "content": "续航好，屏幕素质高", "date": "2026-12-05"},
                {"rate": "0", "content": "包装有点简陋", "date": "2026-12-08"},
            ],
            "review_keywords": ["流畅(88次)", "直屏(65次)", "发热低(42次)"],
            "review_total": 1200,
            "real_sales": "2万+",
        },
        {
            "platform": "淘宝",
            "item_id": "mock_1002",
            "title": "iQOO Neo9 12GB+256GB 直屏 电竞手机",
            "url": "https://item.taobao.com/item.htm?id=mock_1002",
            "price": 2299.0,
            "original_price": 2499.0,
            "promo_tags": ["包邮"],
            "skus": [
                {"sku_id": "s3", "name": "12GB+256GB 格斗黑", "price": 2299.0, "stock": 80},
                {"sku_id": "s4", "name": "16GB+512GB 格斗黑", "price": 2799.0, "stock": 30},
            ],
            "shop_name": "iQOO官方旗舰店",
            "shop_ratings": {"宝贝质量": "4.8分 超过95%同行"},
            "shop_tags": ["官方旗舰店"],
            "reviews": [
                {"rate": "1", "content": "打游戏帧率稳定，直屏舒服", "date": "2026-12-02"},
                {"rate": "0", "content": "拍照一般，其他还好", "date": "2026-12-06"},
            ],
            "review_keywords": ["帧率稳(70次)", "游戏流畅(50次)", "拍照一般(20次)"],
            "review_total": 800,
            "real_sales": "1万+",
        },
    ]