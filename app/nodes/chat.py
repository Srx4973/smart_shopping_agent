"""
【历史回溯与闲聊节点】
职责：处理用户的非购买类追问（如“刚才哪个最好”、“给个链接”）。
直接从 LangGraph 的 Checkpointer 记忆中提取上一轮的最终报告，实现极低 Token 成本的快速应答。
"""


from app.core.state import ShoppingState
from app.tools.llm_client import call_llm,LLMRequestError


def chat_node(state: ShoppingState):
    print("--- [节点] 闲聊/记忆回溯模式 ---")
    query = state.get("user_query", "")
    history = state.get("report_history", "")
    # 如果记忆是空的
    if not history:
        return {"final_report": "我还没有之前的查询记录，请先告诉我你想买什么。"}

    # 把所有历史报告拼在一起（最多3份）
    all_reports_str = ""
    for i, rep in enumerate(history):
        all_reports_str += f"\n--- 历史报告 {i + 1} ---\n{rep}\n"

    prompt = f"""
    你是一个智能购物顾问。你拥有已经经过严格审查的【购买建议报告】。
    请完全基于报告，回答用户的最新指令。这是你们之前所有的对话报告记录：
    {all_reports_str}
    
    用户现在的指令是：{query}
    
    【要求】：
    1. 仔细阅读所有的历史报告，找出用户问的商品。
    2. 如果用户问“刚刚那个商品哪个最好”，请直接从报告里提取推荐结论和链接。
    3. 如果早期报告里有某个商品，而最新的报告说“没找到”，请告诉用户：“刚才没搜到新的，但根据之前的记录，XX是最好的”。
    """
    try:
        reply = call_llm(prompt, temperature=0.7)
        return {"final_report": reply}
    except  LLMRequestError as e:
        return {"final_report":f"抱歉，系统繁忙：{e}"}