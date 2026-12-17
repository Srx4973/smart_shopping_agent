"""
【报告生成节点 (Reporter)】
任务：生成最终的购买建议。
职责：将对齐后的真实数据、性价比指标及综合评分喂给大模型，强制其输出结构化 Markdown 报告。
"""

from app.core.state import ShoppingState
from app.core.llm_client import call_llm, LLMRequestError
from app.core.session_store import save_report


def reporter_node(state: ShoppingState):
    """生成结构化 Markdown 比价报告并保存到 SQLite，返回报告 ID 与上一轮文本。"""
    print("\n--- [节点] 生成比价报告 (Reporter) ---")

    valid_skus = state.get("valid_skus", [])
    needs = state.get("parsed_needs", {})
    feedback = state.get("critic_feedback", "")
    budget = needs.get("budget")

    if not valid_skus:
        return {
            "final_report": "抱歉，经过筛选，没有找到符合您预算和需求的商品。",
            "_prev_report": state.get("final_report", ""),
            "current_report_id": "",
        }

    # 把带有 Evidence ID 和真实到手价的数据拼接起来
    data_str = ""
    for sku in valid_skus:
        pros_str = "、".join(sku.get("pros", [])) if sku.get("pros") else "暂无明确优点"
        cons_str = "、".join(sku.get("cons", [])) if sku.get("cons") else "暂无明确缺点"
        shop_quality = sku.get("shop_ratings", {}).get("宝贝质量", "暂无评分")

        over_budget_note = "预算内"
        if sku.get("is_over_budget") and budget:
            try:
                over_pct = (float(sku["real_price"]) - float(budget)) / float(budget) * 100
                over_budget_note = f"略超预算约 {over_pct:.1f}%"
            except Exception:
                over_budget_note = "略超预算"

        data_str += f"""
        - 平台：{sku['platform']} | 商品：{sku['title']}
        - 规格配置：{sku['spec_signature']} | 真实到手价：{sku['real_price']}元
        - 店铺质量分：{shop_quality} | 评价真实置信度：{sku.get('review_confidence', 5.0)}/10
         - 预算状态：{over_budget_note}
        - 真实优点：{pros_str}
        - 真实缺点：{cons_str}
        - 促销标签：{sku.get('promo_tags', [])}
        - 抓取时间：{sku['snapshot_time']} | 商品链接：{sku['url']}
        - (内部证据码，仅供审查官看，不要写在报告里：{sku['evidence_id']})
        """

    prompt = f"""
       你是一个专业的购物导购专家。请根据以下真实的比价数据，为用户生成一份极具专业度的购买建议报告。

       用户需求：{needs}

       候选商品数据（包含真实价格、店铺评分、评价置信度以及真实的优缺点）：
       {data_str}

       【输出规范】：
       1. 必须分为四个模块：【事实清单】、【推断与推荐】、【风险提示】、【时效提示】。
       2. 必须使用 Markdown 格式，事实清单的表格表头**必须严格固定为以下 7 列**：
          | 商品名称 | 平台 | 规格配置 | 真实到手价 | 店铺质量分 | 评价置信度 | 商品详情 |
       3. 【商品详情】列：必须使用 Markdown 的链接语法 `[点击跳转](URL)` 把链接放进去。
       4. 【推断与推荐】：**必须结合“真实优缺点”、“店铺质量分”和“评价置信度”进行深度分析**。
          - 说明为什么推荐它（例如：虽然价格略高，但评价真实度极高，且没有严重的硬伤）。
          - 必须在推荐理由中直接引用提供的【真实优点】和【真实缺点】。
       5. 【风险提示】：基于提供的【真实缺点】和店铺数据盲区，给出购买建议。
       6. 【时效提示】：在报告最后明确提示：“*以上价格抓取于 {valid_skus[0]['snapshot_time']}，实际价格以平台页面为准*”。
       7. 如果某商品在数据中标记为“略超预算”，必须在【推断与推荐】或【风险提示】中明确写出超出预算的大致比例（如“超出预算约 10%”），并说明是否值得考虑；严禁隐瞒超预算事实。
       """

    # 如果这是被打回的第二次尝试，要把审查意见加进去
    if feedback and "驳回" in feedback:
        prompt += f"\n\n⚠️ 【重要修改指令】：你上一版报告存在以下问题被驳回了，请务必修正：\n{feedback}\n"

    try:
        report = call_llm(prompt, temperature=0.3)
        session_id = state.get("session_id", "default_user")
        report_id = save_report(session_id, state.get("user_query", ""), report)

        return {
            "final_report": report,
            "_prev_report": state.get("final_report", ""),
            "current_report_id": report_id,
        }
    except LLMRequestError:
        return {"final_report": "抱歉，AI 报告生成服务当前繁忙。"}