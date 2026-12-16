"""
【需求解析节点 (Parser)】
任务：接收用户的自然语言输入。
职责：调用大模型，提取出结构化的购物需求（预算、核心需求、雷点、动态比对维度），并写入全局 State。
"""
import re
import json
from app.core.state import ShoppingState
from app.core.llm_client import call_llm, LLMRequestError


def parser_node(state: ShoppingState):
    print("\n--- [节点] 解析需求 (Parser) ---")

    user_query = state["user_query"]

    prompt = f"""
    你是一个专业的购物需求分析师。请从用户的话中提取以下信息，并严格以 JSON 格式输出，不要输出任何多余的解释。

    用户原话：{user_query}

    输出格式要求：
    {{
        "category": "商品类别",
        "budget": 最高预算,
        "core_needs": ["核心需求"],
        "dislikes": ["讨厌的点"],
        "compare_keys": ["核心规格维度（如手机是RAM/Storage，纸是克重/层数）"],
        "pricing_metric": "算性价比的基础单位（如：手机为'同规格总价'，纸为'单卷价'或'百克价'，大米为'每斤价'）"
    }}
    """

    try:
        result_text = call_llm(prompt)
        clean_text = result_text.replace("```json", "").replace("```", "").strip()
        parsed_data = json.loads(clean_text)

        # 核心：数据清洗，强制把 budget 变成数字
        budget_str = str(parsed_data.get("budget", ""))
        # 从字符串里提取数字，例如 "3000元" 变成 3000.0
        nums = re.findall(r"\d+\.?\d*", budget_str)
        if nums:
            parsed_data["budget"] = float(nums[0])
        else:
            parsed_data["budget"] = None

        print(f"✅ 解析成功: {parsed_data}")
        return {"parsed_needs": parsed_data}
    except LLMRequestError as e:
        #这里抛出 error，后面 graph 会直接短路拦截
        print(f"❌ 解析异常: {e}")
        return {"error": {
                "node": "parser",
                "code": "LLM_UNAVAILABLE",
                "message": "需求解析服务暂时不可用，请稍后重试。"
            }
        }
    except Exception as e:
        print(f"❌ 解析格式错误: {e}")
        return {"error": {
                "node": "parser",
                "code": "PARSE_FAILED",
                "message": "未能理解您的需求，请重试。"
            }
        }
