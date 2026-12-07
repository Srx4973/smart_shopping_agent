"""
【多维加权评分模块】
职责：基于比例打分法（Ratio Scoring）计算商品相对性价比。
包含：价格平滑过渡算法、商家信誉权重、评论真实性权重，彻底避免极差归一化导致的评分断层。
"""

def evaluate_relative_scores(skus: list) -> list:
    """动态相对评分：基于比例打分法（Ratio Scoring），避免极差归一化导致的断崖式分差。 """
    if not skus:
        return skus

    # 1. 找到最便宜的商品单价作为基准
    min_unit_price = min(sku["unit_price"] for sku in skus)
    if min_unit_price <= 0:
        min_unit_price = 0.01  # 兜底防除0

    for sku in skus:
        # 2. 价格得分：基准价 / 当前价 * 100
        # 如果商品是最便宜的，得100分；如果贵20%，得 83.3 分。平滑过渡。
        price_score = (min_unit_price / sku["unit_price"]) * 100

        # 3. 模拟真实的店铺信誉与评价得分
        # 如果换成真实数据，这里可以接入“店铺评分”、“差评率”等指标
        if sku["platform"] == "京东":
            seller_score = 95  # 京东自营信誉极高
            review_score = 90  # 质量有保障
        elif sku["platform"] == "淘宝":
            seller_score = 80
            review_score = 75
        else:  # 拼多多
            seller_score = 65  # 百亿补贴有正品，但第三方店铺风险高
            review_score = 70

        # 4. 加权计算 (30% 价格 + 40% 评价 + 30% 店铺)
        # 评价权重最高，因为买纸/手机，真实反馈最重要
        total_score = (price_score * 0.3) + (review_score * 0.4) + (seller_score * 0.3)

        sku["scores"] = {
            "total_score": round(total_score, 1),
            "price_score": round(price_score, 1),
            "seller_score": seller_score,
            "review_score": review_score
        }

    # 按照总分降序排序（分数高的排前面）
    skus.sort(key=lambda x: x["scores"]["total_score"], reverse=True)
    return skus