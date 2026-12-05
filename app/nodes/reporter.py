import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME


def reporter_node(state: dict):
    print("\n--- [节点] 生成比价报告 (Reporter) ---")

    valid_skus = state.get("valid_skus", [])
    needs = state.get("parsed_needs", {})
    feedback = state.get("critic_feedback", "")

    if not valid_skus:
        return {"final_report": "抱歉，经过筛选，没有找到符合您预算和需求的商品。"}

    # 构建给大模型看的数据
    data_str = ""
    for sku in valid_skus:
        data_str += f"- 平台：{sku['platform']} | 商品：{sku['title']} | 配置：{sku['spec_signature']} | 真实到手价：{sku['real_price']}元\n"

    prompt = f"""
    你是一个专业的购物导购专家。请根据以下真实的比价数据，为用户生成一份极具专业度的购买建议报告。

    用户需求：{needs}

    候选商品数据：
    {data_str}

    【要求】：
    1. 必须使用 Markdown 格式，包含一个价格对比表格。
    2. 结合用户的核心需求（如打游戏、直屏等）给出最终的推荐结论。
    3. 如果不同平台有差价，请明确指出。
    """

    # 🔥 核心：如果这是被打回的第二次尝试，要把审查意见加进去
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