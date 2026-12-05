import requests
from ..core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME
from ..tools.calculator import calculate_real_price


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

        # ==========================================
        # 2. Python 介入：SKU 签名对齐与真实算价
        # ==========================================
        # 统一大小写，去掉多余字符，比如 16G -> 16GB
        ram = specs["RAM"].replace("G", "GB").replace("GBB", "GB")
        storage = specs["Storage"].replace("G", "GB").replace("GBB", "GB")
        spec_signature = f"{ram}+{storage}"

        real_price = calculate_real_price(
            original_price=product["original_price"],
            discount_rate=product.get("discount_rate", 1.0),
            coupon=product.get("coupon", 0.0),
            shipping_fee=product.get("shipping_fee", 0.0)
        )

        sku_data = {
            "platform": product["platform"],
            "title": title,
            "spec_signature": spec_signature,
            "original_price": product["original_price"],
            "real_price": real_price,
            "quality_score": "通过"
        }
        valid_skus.append(sku_data)
        print(f"✅ 纳入候选: {title} | 配置: {spec_signature} | 真实到手价: {real_price} 元")

    print(f"\n🎯 最终有 {len(valid_skus)} 个商品进入决赛圈。")
    return {"valid_skus": valid_skus}