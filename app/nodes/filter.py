"""
【质量评估与动态 SKU 对齐节点 (Filter)】
任务：对候选商品进行深度清洗。
职责：利用大模型进行需求匹配度评估（淘汰不符合项）；利用大模型进行动态属性对齐（如统一手机内存或卫生纸克重的表述）；调用 Python 工具进行精准算价、动态性价比计算及 SQLite 快照入库。
"""
import datetime
from app.core.state import ShoppingState
from app.tools.llm_client import call_llm, LLMRequestError
from app.tools.calculator import calculate_real_price
from app.tools.db_manager import save_product_snapshot
from app.tools.extractor import extract_spec_signature, extract_unit_count
from app.tools.scorer import evaluate_relative_scores


def filter_node(state: ShoppingState):
    print("\n--- [节点] 质量评估与动态 SKU 对齐 (Filter) ---")
    candidates = state.get("candidates", [])     # 原始商品列表
    needs = state.get("parsed_needs", {})
    compare_keys = needs.get("compare_keys", [])  # 核心规格维度
    pricing_metric = needs.get("pricing_metric", "同规格总价")

    if not candidates:
        return {"valid_skus": []}

    valid_skus = []

    # 第一阶段：过滤、提取、算价
    for product in candidates:
        title = product["title"]
        specs = product["specs"]

        # 1. 评估淘汰
        prompt = f"用户需求：{needs.get('core_needs')}，雷点：{needs.get('dislikes')}。商品：{title}，参数：{specs}。是否淘汰？只输出通过或淘汰。"
        try:
            if "淘汰" in call_llm(prompt):
                print(f"❌ 质量评估未通过: {title}")
                continue
        except LLMRequestError:
            pass

        # 2. 动态对齐与算价
        spec_signature = extract_spec_signature(title, specs, compare_keys)
        real_price = calculate_real_price(
            product["original_price"], product.get("discount_rate", 1.0),
            product.get("coupon", 0.0), product.get("shipping_fee", 0.0)
        )
        unit_count = extract_unit_count(title, pricing_metric) #获得商品总数量用于计算单价
        unit_price = round(real_price / unit_count, 2)  # 保留2位小数

        # 3. 保存证据并暂存
        evidence_id = save_product_snapshot(product, real_price, spec_signature)

        valid_skus.append({
            "platform": product["platform"],
            "title": title,
            "url": product.get("url", "#"),
            "spec_signature": spec_signature,
            "real_price": real_price,
            "unit_count": unit_count,
            "unit_price": unit_price,
            "pricing_metric": pricing_metric,
            "evidence_id": evidence_id,
            "snapshot_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        })
        print(f"✅ 纳入: {product['platform']} | 签名: {spec_signature} | 单价: {unit_price}元")

    #  第二阶段：全局相对打分（必须等所有商品算完才能做对比）
    if valid_skus:
        valid_skus = evaluate_relative_scores(valid_skus)
        for sku in valid_skus:
            print(f"评分: {sku['platform']} | 综合得分: {sku['scores']['total_score']}")

    print(f"\n最终有 {len(valid_skus)} 个商品进入决赛圈。")
    return {"valid_skus": valid_skus}