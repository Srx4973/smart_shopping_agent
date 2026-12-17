"""
【质量评估与动态 SKU 对齐节点 (Filter)】
职责：
1. 硬规则前置过滤（预算 / 店铺评分）；
2. 确定性规则选择 SKU 与价格（防 LLM 幻觉）；
3. 批量调用一次 LLM 做评价真实性评估与优缺点提取；
4. 记录证据链并交给 scorer 打分。
"""
import datetime
import json
import re

from app.core.state import ShoppingState
from app.core.llm_client import call_llm
from app.tools.db_manager import save_product_snapshot
from app.tools.scorer import evaluate_relative_scores


def _parse_shop_quality(shop_ratings: dict):
    """从 {'宝贝质量': '4.9分 超过99%同行'} 中解析出 4.9；解析失败返回 None。"""
    if not shop_ratings:
        return None
    raw = shop_ratings.get("宝贝质量")
    if not raw:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*分", str(raw))
    return float(m.group(1)) if m else None

def _compute_hard_budget(candidates, needs):
    """
    计算动态硬预算上限：
    - 无预算 -> None
    - budget_strict=True（用户明确卡死预算）-> 直接返回原预算
    - 非严格预算：用当前候选商品的价格离散度算浮动比例：
      ratio = (最高价 - 最低价) / 平均价，再钳制在 5% ~ 20%
      候选少于 2 个时默认按 15% 浮动
    """
    budget = needs.get("budget")
    if budget is None:
        return None

    budget = float(budget)
    if needs.get("budget_strict", False):
        return budget

    # 从真实候选里找有效价格
    prices = [float(p.get("price") or 0) for p in candidates if float(p.get("price") or 0) > 0]
    if len(prices) < 2:
        # 候选太少，用保守默认 15%
        return round(budget * 1.15, 2)

    avg_price = sum(prices) / len(prices)
    spread = max(prices) - min(prices)

    # 同类商品真实价差 / 均价 = 动态浮动比例
    ratio = spread / avg_price if avg_price > 0 else 0.15

    # 防止极端：限制在 5% ~ 20% 之间
    ratio = max(0.05, min(ratio, 0.20))

    return round(budget * (1 + ratio), 2)


def _select_sku_by_rules(skus: list, needs: dict, hard_budget=None):
    """
    确定性 SKU 选择：
    - 有预算：先筛 <= 预算；全部超预算时返回 None（商品淘汰）
    - 预算内按 core_needs/compare_keys 关键词匹配 name
    - 匹配不到则取预算内最便宜 SKU
    - 无 SKU 返回 None（由外层用商品基础价兜底）
    """
    if not skus:
        return None

    budget = needs.get("budget")
    limit = hard_budget if hard_budget is not None else budget
    candidates = list(skus)

    if limit is not None:
        in_limit = [s for s in candidates if float(s.get("price") or 0) <= float(limit)]
        if not in_limit:
            return None
        candidates = in_limit

    keywords = []
    for key in ("core_needs", "compare_keys"):
        val = needs.get(key) or []
        if isinstance(val, list):
            keywords.extend([str(x) for x in val if x])

    matched = [s for s in candidates if any(k in (s.get("name") or "") for k in keywords)]
    pool = matched if matched else candidates
    return min(pool, key=lambda s: float(s.get("price") or 0))


def _build_batch_prompt(items: list, needs: dict) -> str:
    """把多个商品合成一个批量 prompt，只让 LLM 做评价分析，不选 SKU/不报价格。"""
    blocks = []
    for idx, item in enumerate(items):
        product = item["product"]
        sku_name = item["sku_name"]
        reviews = product.get("reviews", [])[:3]
        review_text = "\n".join(
            f"- [{r.get('rate', '')}] {str(r.get('content', ''))[:120]}"
            for r in reviews
        ) or "无评价文本"
        keywords = product.get("review_keywords", [])[:8]

        blocks.append(f"""
        【商品 {idx}】
        标题：{product.get('title', '')}
        选定规格：{sku_name}
        店铺评分：{product.get('shop_ratings', {})}
        评价总数：{product.get('review_total', 0)}
        官方关键词：{keywords}
        评价摘录：
        {review_text}
        """)

    return f"""你是严苛的购物质量审查员。请根据用户需求和每个商品的评价信息，批量输出评估结果。

            用户需求：{needs.get('core_needs')}，雷点：{needs.get('dislikes')}，预算：{needs.get('budget')}
            
            {''.join(blocks)}
            
            【审查要求】
            1. 评估评价真实性 review_confidence（0-10 分）；
            2. 基于评价文本提取 pros（真实优点）和 cons（真实缺点），严禁瞎编；
            3. 若触碰用户雷点或存在严重质量问题，is_pass=false 并给 reject_reason，否则 is_pass=true。
            
            【输出格式】
            必须只输出一个 JSON 数组，不要输出任何解释或 Markdown：
            [
              {{
                "index": 0,
                "review_confidence": 8.5,
                "pros": ["优点1"],
                "cons": ["缺点1"],
                "is_pass": true,
                "reject_reason": ""
              }}
            ]
            数组长度必须等于商品数量，index 对应【商品 idx】。
            """


def _parse_batch_result(raw_text: str, n: int) -> list:
    """解析批量 JSON；失败返回空列表由外层降级。"""
    text = raw_text.replace("```json", "").replace("```", "").strip()
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    # 按 index 对齐，缺失则补降级对象
    by_index = {}
    for item in data:
        if isinstance(item, dict) and isinstance(item.get("index"), int):
            by_index[item["index"]] = item
    result = []
    for i in range(n):
        result.append(by_index.get(i, {}))
    return result


def filter_node(state: ShoppingState):
    print("\n--- [节点] 质量评估与深度审查 (Filter) ---")
    candidates = state.get("candidates", [])
    needs = state.get("parsed_needs", {})
    hard_budget = _compute_hard_budget(candidates, needs)

    if not candidates:
        return {"valid_skus": []}

    # ========== 1. 硬规则前置过滤 + SKU 确定性选择 ==========
    shortlisted = []
    for product in candidates:
        title = product.get("title", "")[:12]

        # 店铺评分 < 4.5 直接淘汰
        shop_score = _parse_shop_quality(product.get("shop_ratings", {}))
        if shop_score is not None and shop_score < 4.5:
            print(f"❌ 规则淘汰 {title}... | 店铺评分 {shop_score} < 4.5")
            continue

        # 确定性选 SKU（同时完成预算拦截）
        selected_sku = _select_sku_by_rules(product.get("skus", []), needs,hard_budget=hard_budget)
        if product.get("skus") and selected_sku is None:
            print(f"❌ 规则淘汰 {title}... | 所有 SKU 均超预算")
            continue

        if selected_sku is not None:
            sku_name = selected_sku.get("name") or "默认规格"
            final_price = float(selected_sku.get("price") or 0)
            if final_price <= 0:
                final_price = float(product.get("price") or 0)
        else:
            sku_name = "默认规格"
            final_price = float(product.get("price") or 0)

        if hard_budget is not None and final_price > float(hard_budget):
            print(f"❌ 规则淘汰 {title}... | 价格 {final_price} > 硬上限 {hard_budget}")
            continue

        is_over_budget = bool(needs.get("budget") is not None and final_price > float(needs["budget"]))
        shortlisted.append({
            "product": product,
            "sku_name": sku_name,
            "final_price": final_price,
            "is_over_budget": is_over_budget,
        })

    if not shortlisted:
        return {"valid_skus": []}

    # ========== 2. 批量一次 LLM 调用做评价审查 ==========
    batch_prompt = _build_batch_prompt(shortlisted, needs)
    batch_degraded = False

    try:
        raw = call_llm(batch_prompt)
        review_results = _parse_batch_result(raw, len(shortlisted))
        if len(review_results) != len(shortlisted):
            batch_degraded = True
    except Exception as e:
        print(f"⚠️ 批量审查失败，整体降级放行: {e}")
        batch_degraded = True
        review_results = []

    # ========== 3. 组装 sku_data + 证据链 ==========
    valid_skus = []
    for idx, item in enumerate(shortlisted):
        product = item["product"]
        sku_name = item["sku_name"]
        final_price = item["final_price"]

        rv = review_results[idx] if idx < len(review_results) and isinstance(review_results[idx], dict) else {}

        degraded = batch_degraded or not rv
        if degraded:
            review_data = {
                "review_confidence": 5.0,
                "pros": [],
                "cons": [],
                "is_pass": True,
                "degraded": True,
            }
        else:
            pros = rv.get("pros") if isinstance(rv.get("pros"), list) else []
            cons = rv.get("cons") if isinstance(rv.get("cons"), list) else []
            try:
                confidence = float(rv.get("review_confidence", 5.0))
            except Exception:
                confidence = 5.0
            review_data = {
                "review_confidence": confidence,
                "pros": [str(x) for x in pros],
                "cons": [str(x) for x in cons],
                "is_pass": bool(rv.get("is_pass", True)),
                "degraded": False,
            }

        if not review_data.get("is_pass", True):
            print(f"❌ 质量审查淘汰: {product.get('title', '')[:12]}... | 原因: {rv.get('reject_reason', '')}")
            continue

        evidence_id = save_product_snapshot(product, final_price, sku_name)

        sku_data = {
            "platform": product["platform"],
            "title": product["title"],
            "url": product["url"],
            "spec_signature": sku_name,
            "original_price": product["original_price"],
            "real_price": final_price,
            "is_over_budget": item["is_over_budget"],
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

    # ========== 4. 相对打分 ==========
    if valid_skus:
        for v in valid_skus:
            v["price"] = v["real_price"]
        valid_skus = evaluate_relative_scores(valid_skus)
        for v in valid_skus:
            print(f"最终评分: {v['platform']} | {v['title'][:10]} | 得分: {v['scores']['total_score']}")

    return {"valid_skus": valid_skus}