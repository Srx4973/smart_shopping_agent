"""
【质量评估与动态 SKU 对齐节点 (Filter)】
任务：对候选商品进行深度清洗。
职责：利用大模型进行需求匹配度评估（淘汰不符合项）；利用大模型进行动态属性对齐（如统一手机内存或卫生纸克重的表述）；调用 Python 工具进行精准算价、动态性价比计算及 SQLite 快照入库。
"""
import datetime
import json
import re
from app.core.state import ShoppingState
from app.tools.llm_client import call_llm, LLMRequestError
from app.tools.db_manager import save_product_snapshot
from app.tools.scorer import evaluate_relative_scores


def filter_node(state: ShoppingState):
    print("\n--- [节点] 质量评估与深度审查 (Filter) ---")
    candidates = state.get("candidates", [])
    needs = state.get("parsed_needs", {})

    if not candidates:
        return {"valid_skus": []}

    valid_skus = []

    for product in candidates:
        title = product["title"]
        skus = product.get("skus", [])
        price = product["price"]

        # 1. SKU 选择 (假设选最便宜或符合用户特定要求的)
        final_price = price
        final_sku_name = "默认规格"
        if skus:
            # 简单挑个最便宜的SKU演示
            cheapest_sku = min(skus, key=lambda x: x["price"])
            final_price = cheapest_sku["price"]
            final_sku_name = cheapest_sku["name"]

        # 2. 构造深度审查 Prompt
        prompt = f"""
        你是一个极其严苛的购物质量审查员，任务是帮用户避坑。

        【用户需求】：{needs.get('core_needs')}，雷点：{needs.get('dislikes')}
        【商品信息】：{title}
        【到手价格】：{final_price}元 (预算：{needs.get('budget')})
        【店铺评分】：{product.get('shop_ratings', {})}
        【历史评价数】：{product.get('review_total', 0)} 条
        【抓取到的评价文本】：{product.get('reviews', [])}
        【淘宝官方提炼关键词】：{product.get('review_keywords', [])}

        【审查任务】：
        1. 评价真实性评估：结合评价文本和官方关键词，评估这些评价是否真实（例如：全是一模一样的模板词、或者默认好评，真实度就低）。给出 0-10 的置信度分数。
        2. 优缺点提取：提取真实好评点（Pros）和真实差评点（Cons）。必须基于给定文本，严禁瞎编。
        3. 质量淘汰判定：如果商品触碰用户雷点、或者店铺评分极低（低于 4.5）、或者评价中频繁出现严重质量问题，请直接“淘汰”。否则“通过”。

        请严格输出以下 JSON 格式（不要输出 Markdown 标记，不要输出任何多余解释）：
        {{
            "review_confidence": 8.5,
            "pros": ["质量很好", "发货快"],
            "cons": ["包装简陋", "有漏液"],
            "is_pass": true,
            "reject_reason": "如果有淘汰理由填在这里"
        }}
        """

        try:
            res_text = call_llm(prompt)
            # 清洗可能带出的 Markdown 标记
            clean_text = res_text.replace("```json", "").replace("```", "").strip()

            # 使用正则提取 JSON 块（防止大模型废话）
            json_match = re.search(r'\{.*\}', clean_text, re.DOTALL)
            if json_match:
                review_data = json.loads(json_match.group(0))
            else:
                raise ValueError("大模型未输出合法 JSON")

            # 判断是否淘汰
            if not review_data.get("is_pass", True):
                print(f"❌ 质量审查严苛淘汰: {title[:10]}... | 原因: {review_data.get('reject_reason')}")
                continue

            print(f"✅ 质量审查通过: {title[:10]}... | 评价置信度: {review_data.get('review_confidence')}")

        except Exception as e:
            print(f"⚠️ 大模型审查失败，降级放行: {e}")
            review_data = {
                "review_confidence": 5.0,
                "pros": [],
                "cons": [],
                "is_pass": True
            }

        # 3. 记录证据链
        evidence_id = save_product_snapshot(product, final_price, final_sku_name)

        # 4. 组装下游标准数据
        sku_data = {
            "platform": product["platform"],
            "title": title,
            "url": product["url"],
            "spec_signature": final_sku_name,
            "original_price": product["original_price"],
            "real_price": final_price,
            "promo_tags": product.get("promo_tags", []),
            "shop_name": product.get("shop_name", ""),
            "shop_ratings": product.get("shop_ratings", {}),
            "review_total": product.get("review_total", 0),
            "review_keywords": product.get("review_keywords", []),
            "review_confidence": review_data.get("review_confidence", 5.0),  # 评价真实性
            "pros": review_data.get("pros", []),  # 真实优点
            "cons": review_data.get("cons", []),  # 真实缺点
            "evidence_id": evidence_id,
            "snapshot_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        valid_skus.append(sku_data)

    # 5. 全局相对打分
    if valid_skus:
        for v in valid_skus:
            v["price"] = v["real_price"]

        valid_skus = evaluate_relative_scores(valid_skus)
        for v in valid_skus:
            print(f"最终评分: {v['platform']} | {v['title'][:10]} | 得分: {v['scores']['total_score']}")

    return {"valid_skus": valid_skus}