"""
【多维加权评分模块】
职责：基于比例打分法（Ratio Scoring）计算商品相对性价比。
包含：价格平滑过渡算法、商家信誉权重、评论真实性权重，彻底避免极差归一化导致的评分断层。
"""

def evaluate_relative_scores(skus: list) -> list:
    """
    基于真实淘宝数据的相对比例打分（Ratio Scoring）
    维度：价格(30%) + 店铺质量(30%) + 评价热度(20%) + 评价真实置信度(20%)
    """
    if not skus:
        return skus

    # 找到全场最低的到手价作为价格得分基准
    min_price = min(sku["price"] for sku in skus)
    if min_price <= 0:
        min_price = 0.01

    for sku in skus:
        # ==========================================
        # 1. 价格得分 (30%)
        # ==========================================
        price_score = (min_price / sku["price"]) * 100 if sku["price"] > 0 else 0
        if sku.get("is_over_budget"):
            price_score *= 0.9  # 略超软预算，价格分轻微惩罚，避免无脑压过预算内商品

        # ==========================================
        # 2. 店铺信誉得分 (30%) - 解析真实的淘宝评分
        # ==========================================
        shop_score = 75.0  # 默认基础分
        ratings = sku.get("shop_ratings", {})
        if "宝贝质量" in ratings:
            try:
                # 淘宝评分格式如："4.8分 超过99%同行"，我们提取 4.8
                score_str = ratings["宝贝质量"].split("分")[0]
                score_val = float(score_str)
                shop_score = (score_val / 5.0) * 100  # 将5分制映射到百分制
            except Exception:
                pass

        # ==========================================
        # 3. 评价热度得分 (20%) - 基于真实评价数量
        # ==========================================
        review_total = sku.get("review_total", 0)
        if review_total > 1000:
            review_score = 95.0
        elif review_total > 500:
            review_score = 85.0
        elif review_total > 100:
            review_score = 75.0
        else:
            review_score = 60.0

        # ==========================================
        # 4. 评价真实性置信度得分（大模型审查给的分）
        # ==========================================
        confidence = sku.get("review_confidence", 5.0)
        confidence_score = confidence * 10  # 将 0-10 映射到 0-100

        # ==========================================
        # 5.综合加权计算
        # ==========================================
        # 加权计算
        total_score = (
                (price_score * 0.3) +
                (shop_score * 0.3) +
                (review_score * 0.2) +
                (confidence_score * 0.2)
        )

        sku["scores"] = {
            "total_score": round(total_score, 1),
            "price_score": round(price_score, 1),
            "shop_score": round(shop_score, 1),
            "review_score": review_score,
            "confidence_score": round(confidence_score, 1),
            "is_over_budget": bool(sku.get("is_over_budget", False))
        }

    # 按照总分降序排序
    skus.sort(key=lambda x: x["scores"]["total_score"], reverse=True)
    return skus