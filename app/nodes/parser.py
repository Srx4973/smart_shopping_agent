"""
【需求解析节点 (Parser)】
任务：接收用户的自然语言输入。
职责：调用大模型，提取出结构化的购物需求（预算、核心需求、雷点、动态比对维度），并写入全局 State。
"""

import json
from app.core.state import ShoppingState
from app.tools.llm_client import call_llm, LLMRequestError


def parser_node(state: ShoppingState):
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

    try:
        result_text = call_llm(prompt)
        clean_text = result_text.replace("```json", "").replace("```", "").strip()
        return {"parsed_needs": json.loads(clean_text)}
    except LLMRequestError as e:
        #这里抛出 error，后面 graph 会直接短路拦截
        return {"parsed_needs": {"error": str(e)}}
    except Exception as e:
        return {"parsed_needs": {"error": f"解析格式错误: {e}"}}
