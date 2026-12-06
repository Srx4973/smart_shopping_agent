"""
【报告生成节点 (Reporter)】
任务：生成最终的购买建议。
职责：将对齐后的真实数据与证据链喂给大模型，强制其按照"事实"与"推断"分块输出结构化 Markdown 报告。
"""

import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME


def reporter_node(state: dict):
    print("\n--- [节点] 生成比价报告 (Reporter) ---")

    valid_skus = state.get("valid_skus", [])
    needs = state.get("parsed_needs", {})
    feedback = state.get("critic_feedback", "")

    if not valid_skus:
        return {"final_report": "抱歉，经过筛选，没有找到符合您预算和需求的商品。"}

    # 把带有 Evidence ID 和真实到手价的数据拼接起来
    data_str = ""
    for sku in valid_skus:
        data_str += f"- 平台：{sku['platform']} | 商品：{sku['title']} | 配置：{sku['spec_signature']} | 真实到手价：{sku['real_price']}元 " \
                    f"- 抓取时间：{sku['snapshot_time']} | 商品链接：{sku['url']} | (内部证据码，仅供审查官看，不要写在报告里：{sku['evidence_id']})\n"


    prompt = f"""
       你是一个专业的购物导购专家。请根据以下真实的比价数据，为用户生成一份极具专业度的购买建议报告。

       用户需求：{needs}

       候选商品数据（包含底层真实价格和快照证据ID）：
       {data_str}

       【输出规范】：
        1. 必须分为四个模块：【事实清单】、【推断与推荐】、【风险提示】、【时效提示】。
        2. 必须使用 Markdown 格式，包含一个价格对比表格。
        3. 【事实清单】：表格中**必须**包含一列“商品详情”，请使用 Markdown 的链接语法 `[点击跳转](URL)` 把链接放进去。
        4. 【推断与推荐】：结合评分，给出推荐结论。说明“为什么推荐它”。
        5. 【风险提示】：明确说明数据盲区（如：未核实拼多多店铺资质等）。
        6. 【时效提示】：因为价格会变动，请根据“抓取时间”在报告最后明确提示用户：“*以上价格抓取于 XXX 时间，实际价格以平台页面为准*”。
        """

    #  核心：如果这是被打回的第二次尝试，要把审查意见加进去
    if feedback and "驳回" in feedback:
        prompt += f"\n\n⚠️ 【重要修改指令】：你上一版报告存在以下问题被驳回了，请务必修正：\n{feedback}\n"

    data = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3
    }

    try:
        resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data)
        report = resp.json()["choices"][0]["message"]["content"]
        print("✅ 报告初稿已生成。")
        return {"final_report": report}
    except Exception as e:
        print(f"❌ 报告生成失败: {e}")
        return {"final_report": "报告生成失败。"}