"""
【报告生成节点 (Reporter)】
任务：生成最终的购买建议。
职责：将对齐后的真实数据、性价比指标及综合评分喂给大模型，强制其输出结构化 Markdown 报告。
"""

from app.core.state import ShoppingState
from app.tools.llm_client import call_llm, LLMRequestError


def reporter_node(state: ShoppingState):
    print("\n--- [节点] 生成比价报告 (Reporter) ---")

    valid_skus = state.get("valid_skus", [])
    needs = state.get("parsed_needs", {})
    feedback = state.get("critic_feedback", "")

    if not valid_skus:
        return {"final_report": "抱歉，经过筛选，没有找到符合您预算和需求的商品。"}

    # 把带有 Evidence ID 和真实到手价的数据拼接起来
    data_str = ""
    for sku in valid_skus:
        data_str += f"""
        - 平台：{sku['platform']} | 商品：{sku['title']}
        - 规格配置：{sku['spec_signature']} | 总到手价：{sku['real_price']}元
        - 性价比指标：{sku['unit_price']}元/{sku['pricing_metric']} | 综合推荐评分：{sku['scores']['total_score']}分
        - 抓取时间：{sku['snapshot_time']} | 商品链接：{sku['url']}
        - (内部证据码，仅供审查官看，不要写在报告里：{sku['evidence_id']})
        """

    prompt = f"""
       你是一个专业的购物导购专家。请根据以下真实的比价数据，为用户生成一份极具专业度的购买建议报告。

       用户需求：{needs}

       候选商品数据（包含底层真实价格、性价比单价和综合评分）：
       {data_str}

       【输出规范】：
       1. 必须分为四个模块：【事实清单】、【推断与推荐】、【风险提示】、【时效提示】。
       2. 必须使用 Markdown 格式，事实清单的表格表头**必须严格固定为以下 7 列**：
          | 商品名称 | 平台 | 规格配置 | 真实到手价 | 性价比单价 | 抓取时间 | 商品详情 |
       3. 【商品详情】列：必须使用 Markdown 的链接语法 `[点击跳转](URL)` 把链接放进去。
       4. 【推断与推荐】：**绝对不能只看总价！** 必须结合“性价比单价”和“综合推荐评分”给出推荐结论。说明为什么推荐它。
       5. 【风险提示】：明确说明数据盲区（如：未核实拼多多店铺资质等）。
       6. 【时效提示】：在报告最后明确提示：“*以上价格抓取于 {valid_skus[0]['snapshot_time']}，实际价格以平台页面为准*”。
       """

    # 核心：如果这是被打回的第二次尝试，要把审查意见加进去
    if feedback and "驳回" in feedback:
        prompt += f"\n\n⚠️ 【重要修改指令】：你上一版报告存在以下问题被驳回了，请务必修正：\n{feedback}\n"

    try:
        report = call_llm(prompt, temperature=0.3)

        # 追加历史记录
        history = state.get("report_history", [])
        history.append(report)

        # 为了防 Token 爆炸，只保留最近 3 次的报告
        if len(history) > 3:
            history = history[-3:]

        return {"final_report": report, "report_history": history}
    except LLMRequestError:
        return {"final_report": "抱歉，AI 报告生成服务当前繁忙。"}