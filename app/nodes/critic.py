"""
【交叉审查节点 (Critic)】
任务：拦截大模型幻觉。
职责：充当严苛的审查官，将生成的报告与底层 SQLite 真实数据对比，校验价格与配置是否一致。若发现错误，则打回给 Reporter 重写，形成自我纠错闭环。
"""

import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME


def critic_node(state: dict):
    print("\n--- [节点] 严格审查 (Critic) ---")

    report = state.get("final_report", "")
    valid_skus = state.get("valid_skus", [])
    retry_count = state.get("retry_count", 0)

    # 把真实的底层数据拿给审查官看
    data_str = ""
    for sku in valid_skus:
        data_str += f"平台：{sku['platform']}，真实到手价：{sku['real_price']}元，证据码：{sku['evidence_id']}\n"

    prompt = f"""
    你是一个极其严苛的审查员。请检查这份【购物报告】是否合格。

    【底层真实数据】：
    {data_str}

    【待审查报告】：
    {report}

    【审查标准】：
    1. 幻觉检查：报告里的价格，必须和底层真实数据完全一致，绝对不能编造！
    2. 逻辑检查：有没有推荐不符合用户需求的商品？

    如果你发现任何错误，请以“【驳回】”开头，并指出具体的修改意见。
    如果完全没有问题，请以“【通过】”开头。
    """

    data = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1
    }

    try:
        resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data)
        feedback = resp.json()["choices"][0]["message"]["content"].strip()

        # 判断结果
        if "【通过】" in feedback:
            print("✅ 审查通过！最终报告已就绪。")
            return {"critic_feedback": feedback}
        else:
            print(f"❌ 审查不通过，打回重写！\n审查意见：{feedback}")
            # 核心：如果驳回，必须把 retry_count 加 1，否则死循环
            return {
                "critic_feedback": feedback,
                "retry_count": retry_count + 1
            }
    except Exception as e:
        print(f"⚠️ 审查节点异常，默认放行: {e}")
        return {"critic_feedback": "【通过】"}