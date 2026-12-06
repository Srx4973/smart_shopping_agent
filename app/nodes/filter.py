import datetime
import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME
from app.tools.calculator import calculate_real_price
from app.tools.db_manager import save_product_snapshot


def evaluate_product_score(product: dict, real_price: float) -> dict:
    """模拟多维加权评分模型"""
    # 1. 价格得分（越便宜分越高，满分100）
    price_score = max(0, 100 - (real_price / 3000) * 100)

    # 2. 商家信誉得分（Mock：京东 90，拼多多 70）
    seller_score = 90 if product["platform"] == "京东" else 70

    # 3. 评论真实性得分（Mock：假设大模型提取到的）
    review_score = 85

    # 加权计算 (30% 价格 + 40% 评论 + 30% 商家)
    total_score = (price_score * 0.3) + (review_score * 0.4) + (seller_score * 0.3)
    return {
        "total_score": round(total_score, 1),
        "price_score": round(price_score, 1),
        "seller_score": seller_score,
        "review_score": review_score
    }


def filter_node(state: dict):
    print("\n--- [节点] 质量评估与 SKU 对齐 (Filter) ---")
    candidates = state.get("candidates", [])
    needs = state.get("parsed_needs", {})

    if not candidates:
        print("❌ 没有候选商品！")
        return {"valid_skus": []}

    valid_skus = []

    for product in candidates:
        title = product["title"]
        specs = product["specs"]

        # ==========================================
        # 1. 大模型介入：评估质量与需求匹配度
        # ==========================================
        prompt = f"""
        用户的需求是：{needs.get('core_needs')}，不喜欢的点是：{needs.get('dislikes')}。
        商品的标题是：{title}
        商品的参数是：{specs}

        请判断这个商品是否满足用户的需求（尤其是绝不能有用户讨厌的点）。
        只输出 "通过" 或 "淘汰"，并给出一句话理由。
        格式：结果|理由
        """
        data = {
            "model": MODEL_NAME,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1
        }

        try:
            resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data)
            res_text = resp.json()["choices"][0]["message"]["content"].strip()

            if "淘汰" in res_text:
                print(f"❌ 质量评估未通过: {title} (原因: {res_text})")
                continue  # 跳过这个商品，检查下一个
        except Exception as e:
            print(f"⚠️ 质量评估节点出错，默认放行: {e}")


        # SKU 对齐
        # 统一大小写，去掉多余字符，比如 16G -> 16GB
        ram = specs["RAM"].replace("G", "GB").replace("GBB", "GB")
        storage = specs["Storage"].replace("G", "GB").replace("GBB", "GB")
        spec_signature = f"{ram}+{storage}"

        # 算价
        real_price = calculate_real_price(
            original_price=product["original_price"],
            discount_rate=product.get("discount_rate", 1.0),
            coupon=product.get("coupon", 0.0),
            shipping_fee=product.get("shipping_fee", 0.0)
        )


        # 保存入 SQLite 并获取证据 ID
        evidence_id = save_product_snapshot(product, real_price, spec_signature)

        #  执行多维评分
        scores = evaluate_product_score(product, real_price)

        sku_data = {
            "platform": product["platform"],
            "title": product["title"],
            "url": product.get("url", "#"),
            "spec_signature": spec_signature,
            "original_price": product["original_price"],
            "real_price": real_price,
            "evidence_id": evidence_id,  # 塞入证据链
            "snapshot_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),#  加入时间戳
            "scores": scores  # 塞入评分
        }
        valid_skus.append(sku_data)
        print(f"✅ 纳入: {product['platform']} | 到手价 {real_price} | 综合评分: {scores['total_score']}")

    print(f"\n最终有 {len(valid_skus)} 个商品进入决赛圈。")
    return {"valid_skus": valid_skus}