"""
【需求解析节点 (Parser)】
任务：接收用户的自然语言输入。
职责：调用大模型，提取出结构化的购物需求（预算、核心需求、雷点、动态比对维度），并写入全局 State。
"""

import json
import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME


def parser_node(state: dict):
    print("\n--- [节点] 解析需求 (Parser) ---")

    user_query = state["user_query"]

    prompt = f"""
    你是一个专业的购物需求分析师。请从用户的话中提取以下信息，并严格以 JSON 格式输出，不要输出任何多余的解释。

    用户原话：{user_query}

    输出格式要求：
    {{
        "category": "商品类别（如手机、笔记本电脑）",
        "budget": 最高预算（纯数字，没有则为 null）,
        "core_needs": ["核心需求1", "核心需求2"],
        "dislikes": ["不喜欢的点1"],
        "compare_keys": ["需要进行规格对比的核心维度（比如手机是RAM和Storage，卫生纸是克重、层数和包数）"]
    }}
    """

    data = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1
    }

    try:
        resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data)
        if resp.status_code == 200:
            result_text = resp.json()["choices"][0]["message"]["content"]
            # 清理 markdown 代码块标记
            clean_text = result_text.replace("```json", "").replace("```", "").strip()

            parsed_data = json.loads(clean_text)
            print(f"✅ 解析成功: {parsed_data}")
            # 返回要更新到 State 中的字段
            return {"parsed_needs": parsed_data}
        else:
            print(f"❌ 大模型请求失败，状态码: {resp.status_code}")
            return {"parsed_needs": {"error": "系统繁忙，请稍后再试"}}

    except Exception as e:
        print(f"❌ 解析异常: {e}")
        return {"parsed_needs": {"error": str(e)}}
