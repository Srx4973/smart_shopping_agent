"""
【质量评估与动态 SKU 对齐节点 (Filter)】
职责：利用大模型进行深度审查（评价真伪、优缺点提取），同时结合用户需求精准挑选 SKU。
"""
import datetime
import json
import re
from app.core.state import ShoppingState
from app.core.llm_client import call_llm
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

        # 将 SKU 列表转为字符串，提供给大模型选择
        sku_options = "\n".join([f"- 规格: {s['name']} | 价格: {s['price']}元" for s in skus]) if skus else "无具体规格"

        # 构造终极审查 Prompt
        prompt = f"""
        你是一个极其严苛的购物质量审查员，任务是帮用户避坑并选出最合适的规格。

        【用户需求】：{needs.get('core_needs')}，雷点：{needs.get('dislikes')}，预算：{needs.get('budget')}
        【商品信息】：{title}
        【店铺评分】：{product.get('shop_ratings', {})}
        【历史评价数】：{product.get('review_total', 0)} 条
        【抓取到的评价文本】：{product.get('reviews', [])}
        【淘宝官方提炼关键词】：{product.get('review_keywords', [])}
        
        【可用规格(SKU)列表】：
        {sku_options}

        【审查任务】：
        1. 评价真实性评估：结合评价文本和关键词，评估评价真实度（0-10分）。
        2. 优缺点提取：提取真实好评点（Pros）和真实差评点（Cons）。必须基于文本，严禁瞎编。
        3. 质量淘汰判定：若触碰雷点、店铺评分低于4.5、或频繁出现严重质量问题，输出 "is_pass": false。
        4. **规格精选 (SKU Selection)**：结合用户需求，从上方提供的规格列表中选出一个最合适的。如果用户没有特殊要求，选最便宜的那个。如果全部超预算，选最便宜的。
        
        请严格输出以下 JSON 格式（不要输出 Markdown 标记）：
        {{
            "review_confidence": 8.5,
            "pros": ["质量很好"],
            "cons": ["包装简陋"],
            "is_pass": true,
            "reject_reason": "",
            "selected_sku_name": "净含量:250ml",  
            "final_price": 291.42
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

            # 防幻觉：LLM 选的 SKU 必须回查真实 skus，价格以真实 SKU 为准
            skus = product.get("skus", [])
            llm_sku_name = (review_data.get("selected_sku_name") or "").strip()

            matched_sku = None
            if llm_sku_name and skus:
                for s in skus:
                    if s.get("name") == llm_sku_name:
                        matched_sku = s
                        break

            if matched_sku is not None:
                final_sku_name = matched_sku["name"]
                sku_price = float(matched_sku.get("price") or 0)
                final_price = sku_price if sku_price > 0 else float(product["price"])
            else:
                # LLM 没给出合法 SKU：按确定性规则选最便宜的 SKU，否则用商品基础价
                if skus:
                    cheapest = min(skus, key=lambda s: float(s.get("price") or 0))
                    final_sku_name = cheapest["name"]
                    sku_price = float(cheapest.get("price") or 0)
                    final_price = sku_price if sku_price > 0 else float(product["price"])
                else:
                    final_sku_name = "默认规格"
                    final_price = float(product["price"])

            # 预算终极拦截
            if needs.get("budget") and final_price > float(needs["budget"]):
                print(f"❌ 预算超标淘汰: {title[:10]}... | 价格: {final_price} > {needs['budget']}")
                continue

            print(f"✅ 审查通过: {title[:10]}... | 规格: {final_sku_name} | 价格: {final_price} | 置信度: {review_data.get('review_confidence')}")

        except Exception as e:
            print(f"⚠️ 大模型审查失败，降级放行: {e}")
            review_data = {"review_confidence": 5.0, "pros": [], "cons": [], "is_pass": True,"degraded": True}
            final_sku_name = "默认规格"
            final_price = product["price"]

        # 记录证据链
        evidence_id = save_product_snapshot(product, final_price, final_sku_name)

        # 组装下游标准数据
        sku_data = {
            "platform": product["platform"],
            "title": title,
            "url": product["url"],
            "spec_signature": final_sku_name,
            "original_price": product["original_price"],
            "real_price": final_price, # 这里是大模型选出的精准价格
            "promo_tags": product.get("promo_tags", []),
            "shop_name": product.get("shop_name", ""),
            "shop_ratings": product.get("shop_ratings", {}),
            "review_total": product.get("review_total", 0),
            "review_keywords": product.get("review_keywords", []),
            "review_confidence": review_data.get("review_confidence", 5.0),
            "degraded": review_data.get("degraded", False),
            "pros": review_data.get("pros", []),
            "cons": review_data.get("cons", []),
            "evidence_id": evidence_id,
            "snapshot_time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        valid_skus.append(sku_data)

    # 全局相对打分
    if valid_skus:
        for v in valid_skus:
            v["price"] = v["real_price"]

        valid_skus = evaluate_relative_scores(valid_skus)
        for v in valid_skus:
            print(f"最终评分: {v['platform']} | {v['title'][:10]} | 得分: {v['scores']['total_score']}")

    return {"valid_skus": valid_skus}