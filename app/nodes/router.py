"""
【意图路由节点】
职责：系统的第一道安检门。利用大模型判断用户意图。
将当前请求精准分发至“购买流程（Parser）”或“历史回溯/闲聊流程（Chat）”，避免无效的 API 调用。
"""

from app.core.state import ShoppingState
from app.tools.llm_client import call_llm


def router_node(state: ShoppingState):
    print("\n--- [节点] 意图路由 (Router) ---")
    query = state["user_query"]

    prompt = f"""
    你是一个智能路由中枢。请判断用户的最新问题属于哪种意图：
    1. 购买：用户提出了新的购买需求、要求比价（例如：“我想买个手机”）。
    2. 追问：用户在抱怨、要求改变输出格式、或者询问刚刚聊过的内容（例如：“直接告诉我买哪个”、“不要长篇大论”、“刚刚查的纸多少钱”）。

    用户问题：{query}

    请只输出 "购买" 或 "追问"。不要输出任何解释。
    """
    try:
        intent = call_llm(prompt)
        print(f"路由判定为: {intent}")
        return {"intent": intent}
    except Exception:
        print("路由失败，默认走购买流程")
        return {"intent": "购买"}