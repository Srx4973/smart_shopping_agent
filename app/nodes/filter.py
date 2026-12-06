"""
【质量评估与动态 SKU 对齐节点 (Filter)】
任务：对候选商品进行深度清洗。
职责：利用大模型进行需求匹配度评估（淘汰不符合项）；利用大模型进行动态属性对齐（如统一手机内存或卫生纸克重的表述）；调用 Python 工具进行精准算价及 SQLite 快照入库。
"""
import datetime
from app.core.state import ShoppingState
from app.tools.llm_client import call_llm, LLMRequestError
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


def extract_spec_signature(title: str, specs: dict, compare_keys: list) -> str:
    """ 利用大模型根据动态维度，提取标准 SKU 签名"""
    if not compare_keys:
        return "标准版"

    prompt = f"""
    你是一个极其严谨的规格归一化专家。
    请根据维度 {compare_keys}，从商品标题和参数中提取标准签名。
    ⚠️ 要求：
    1. 仔细检查参数字典 {specs}，不要遗漏任何信息。
    2. 如果标题和参数里有单位不一致的（如 140g 和 140克），请统一成字典里的原值。
    3. 用下划线连接，不要输出任何其他文字。
    
    商品标题：{title}
    商品参数：{specs}
    
    示例输出（假设维度是 品牌、克重、层数）：维达_140g_4层
    """
    try:
        return call_llm(prompt)
    except Exception:
        return "未知规格"


def filter_node(state: dict):
    print("\n--- [节点] 质量评估与动态 SKU 对齐 (Filter) ---")
    candidates = state.get("candidates", [])
    needs = state.get("parsed_needs", {})
    #获取 Parser 节点动态解析出的比对维度（如手机是RAM/Storage，卫生纸是克重/层数）
    compare_keys = needs.get("compare_keys", [])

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
        try:
            res_text = call_llm(prompt)
            if "淘汰" in res_text:
                print(f"❌ 质量评估未通过: {title}")
                continue
        except LLMRequestError:
            print(f"⚠️ 质量评估限流，默认放行: {title}")

        # ==========================================
        # 2. SKU 动态对齐
        # ==========================================
        # 删掉了写死的 ram 和 storage，改成让大模型根据 compare_keys 去提取
        spec_signature = extract_spec_signature(title, specs, compare_keys)

        # ==========================================
        # 3. 算价
        # ==========================================
        real_price = calculate_real_price(
            original_price=product["original_price"],
            discount_rate=product.get("discount_rate", 1.0),
            coupon=product.get("coupon", 0.0),
            shipping_fee=product.get("shipping_fee", 0.0)
        )

        # 保存入 SQLite 并获取证据 ID
        evidence_id = save_product_snapshot(product, real_price, spec_signature)

        # 执行多维评分
        scores = evaluate_product_score(product, real_price)

        sku_data = {
            "platform": product["platform"],
            "title": product["title"],
            "url": product.get("url", "#"),
            "spec_signature": spec_signature,
            "original_price": product["original_price"],
            "real_price": real_price,
            "evidence_id": evidence_id,  # 塞入证据链
            "snapshot_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),  # 加入时间戳
            "scores": scores  # 塞入评分
        }
        valid_skus.append(sku_data)
        print(f"✅ 纳入: {product['platform']} | 签名: {spec_signature} | 到手价: {real_price} | 综合评分: {scores['total_score']}")

    print(f"\n最终有 {len(valid_skus)} 个商品进入决赛圈。")
    return {"valid_skus": valid_skus}