from app.fetchers.base_fetcher import request_taobao_api


def safe_float(val) -> float:
    """防御式类型转换，防止 None 或空字符串导致崩溃"""
    try:
        return float(val) if val else 0.0
    except:
        return 0.0


def search_items(keyword: str, limit: int = 10) -> list:
    """搜索商品并提取列表数据"""
    print(f"🔍 淘宝搜索: {keyword}")
    data = request_taobao_api("/api/taobao/search-item-list/v2", {"keyword": keyword, "page": 1})
    items = data.get("itemsArray", [])
    return items[:limit]


def get_item_detail(item_id: str) -> dict:
    """商品详情 V12 (解析真实到手价、SKU、店铺ID)"""
    raw_data = request_taobao_api("/api/taobao/get-item-detail/v12", {"itemId": item_id})
    if not raw_data or not raw_data.get("data"): return {}

    base = raw_data["data"]
    item_info = raw_data.get("ItemInfo", {})
    promo_model = item_info.get("promotionModel", {})

    # 提取真实到手价
    promo_price = base.get("price", 0)
    promo_tags = []
    if promo_model:
        # 拿促销价（到手价）
        price_model = promo_model.get("promotionPriceModel", {})
        if price_model.get("promotionPrice"):
            promo_price = price_model["promotionPrice"]

        # 拿标签（包邮、百亿补贴等）
        for tag in promo_model.get("promotionTagModel", []):
            if tag.get("tagDisplay"):
                promo_tags.append(tag["tagDisplay"])

    # 解析 SKU 规格
    skus = []
    for s in base.get("skus", []):
        skus.append({
            "sku_id": s.get("skuID"),
            "name": s.get("name"),   # 例如：净含量:250ml
            "price": safe_float(s.get("price")),
            "stock": s.get("stock", 0)
        })

    seller_info = base.get("sellerInfo", {})

    return {
        "title": base.get("title", ""),
        "base_price": safe_float(base.get("price")),
        "promo_price": safe_float(promo_price),
        "promo_tags": promo_tags,
        "skus": skus,
        "seller_id": seller_info.get("sellerId", ""),
        "shop_id": seller_info.get("shopID", ""),
        "shop_name": seller_info.get("shopTitle", "")
    }


def get_item_comments(item_id: str, limit: int = 5) -> dict:
    """商品评价 V3 (解析评价正文、追评、以及官方关键词)"""
    data = request_taobao_api("/api/taobao/get-item-comment/v3", {"itemId": item_id, "page": 1})
    comments_list = data.get("comments", [])
    keywords_list = data.get("keywords", [])

    parsed_comments = []
    for c in comments_list[:limit]:
        content = c.get("content", "")
        # 拼接追评（追评往往更有参考价值）
        if c.get("append") and c["append"].get("content"):
            content += f" (追评: {c['append']['content']})"
        parsed_comments.append({
            "rate": c.get("rate", ""),# "1"通常代表好评
            "content": content,
            "date": c.get("date", "")
        })

    # 官方提取的关键词（极强，直接喂给大模型）
    keywords = [f"{k.get('word')}({k.get('count')}次)" for k in keywords_list]
    return {
        "comments": parsed_comments,
        "keywords": keywords,
        "total_count": data.get("total", 0)
    }


def get_shop_detail(shop_id: str, seller_id: str) -> dict:
    """店铺详情 V1 (解析店铺评分与信誉标签)"""
    if not shop_id: return {}
    payload = {"shopId": shop_id, "sellerId": seller_id if seller_id else shop_id}
    data = request_taobao_api("/api/taobao/get-shop-detail/v1", payload)

    if not data or not data.get("signInfoDTO"): return {}
    sign_info = data["signInfoDTO"]

    # 解析评分列表（宝贝质量、物流速度等）
    ratings = {}
    for eval_item in sign_info.get("evaluateList", []):
        ratings[eval_item.get("title",
                              "")] = f"{eval_item.get('score', '')}分 {eval_item.get('peerComparisonInfo', '')}".strip()

    return {
        "shop_name": sign_info.get("shopName", ""),
        "fans": sign_info.get("fansNum", ""),
        "ratings": ratings,
        "tags": sign_info.get("shopTagList", [])# 例如：红人店、近一年30万回头客
    }


def fetch_taobao_data(keyword: str) -> list:
    """聚合抓取真实数据"""
    print(f"--- [Fetcher] 开始抓取淘宝真实数据 ---")
    search_results = search_items(keyword, limit=3)
    final_products = []

    for item in search_results:
        item_id = item.get("item_id")
        if not item_id: continue

        try:  #核心容错：单个商品报错不影响整体流程
            # 1. 详情
            detail = get_item_detail(item_id)
            if not detail: continue

            # 2. 评价
            review_data = get_item_comments(item_id, limit=5)

            # 3. 店铺
            shop_info = get_shop_detail(detail.get("shop_id", ""), detail.get("seller_id", ""))

            # 4. 拼装完整结构
            final_products.append({
                "platform": "淘宝",
                "item_id": item_id,
                "title": detail["title"],
                "url": f"https://item.taobao.com/item.htm?id={item_id}",
                "price": detail["promo_price"],
                "original_price": detail["base_price"],
                "promo_tags": detail["promo_tags"],
                "skus": detail["skus"],
                "shop_name": detail["shop_name"],
                "shop_ratings": shop_info.get("ratings", {}),
                "shop_tags": shop_info.get("tags", []),
                "reviews": review_data["comments"],
                "review_keywords": review_data["keywords"],
                "review_total": review_data["total_count"],
                "real_sales": item.get("realSales", "")
            })
            print(f"✅ 抓取成功: {detail['title'][:10]}... | 到手价: {detail['promo_price']}")

        except Exception as e:
            print(f"⚠️ 商品 {item_id} 抓取失败，跳过: {e}")

    return final_products