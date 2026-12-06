"""
【工作流编排模块】
使用 LangGraph 将各个独立节点组装成有向图。
定义了节点间的流转顺序（Edges）以及条件路由（Conditional Edges，如审查不通过时的打回重写机制）。
"""
import sqlite3
import requests
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.state import ShoppingState
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME

# 导入所有业务节点
from app.nodes.router import router_node
from app.nodes.parser import parser_node
from app.nodes.retriever import retriever_node
from app.nodes.filter import filter_node
from app.nodes.reporter import reporter_node
from app.nodes.critic import critic_node


# 1. 补充缺失的闲聊节点
def chat_node(state: ShoppingState):
    print("--- [节点] 闲聊/记忆回溯模式 ---")
    query = state.get("user_query", "")
    # 顺便读取一下历史记忆里是否有上一次的报告
    last_report = state.get("final_report", "")

    prompt = f"""
    你是一个友好的购物助手。
    用户现在说：{query}
    参考信息：如果用户问历史，这是上一轮的报告内容：{last_report}
    请简短、拟人化地回复用户。不要输出任何技术术语。
    """
    data = {"model": MODEL_NAME, "messages": [{"role": "user", "content": prompt}], "temperature": 0.7}
    try:
        resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data)
        if resp.status_code == 200:
            reply = resp.json()["choices"][0]["message"]["content"]
            return {"final_report": reply}
    except Exception as e:
        print(f"闲聊节点异常: {e}")

    return {"final_report": "我在听，请告诉我你需要什么帮助？"}


# 2. 建立 SQLite 记忆连接
conn = sqlite3.connect("checkpoints.db", check_same_thread=False)
memory = SqliteSaver(conn)

# 3. 搭建图
workflow = StateGraph(ShoppingState)

# 注册所有节点
workflow.add_node("router", router_node)
workflow.add_node("parser", parser_node)
workflow.add_node("retriever", retriever_node)
workflow.add_node("filter", filter_node)
workflow.add_node("reporter", reporter_node)
workflow.add_node("critic", critic_node)
workflow.add_node("chat", chat_node)  # 注册闲聊节点

# 4. 设置入口
workflow.set_entry_point("router")


# ==========================================
# 5. 第一层条件路由：意图判断
# ==========================================
def check_intent(state: ShoppingState):
    if state.get("intent") == "闲聊":
        return "chat"
    return "parser"


workflow.add_conditional_edges(
    "router",
    check_intent,
    {
        "parser": "parser",
        "chat": "chat"  # 指向定义的 chat 节点
    }
)

# ==========================================
# 6. 购物主流程的固定连线
# ==========================================
workflow.add_edge("parser", "retriever")
workflow.add_edge("retriever", "filter")
workflow.add_edge("filter", "reporter")
workflow.add_edge("reporter", "critic")

# 闲聊完成后直接结束
workflow.add_edge("chat", END)


# ==========================================
# 7. 第二层条件路由：Critic 审查判断
# ==========================================
def check_critic(state: ShoppingState):
    feedback = state.get("critic_feedback", "")
    retry = state.get("retry_count", 0)
    if "【通过】" in feedback or retry >= 2:
        return END
    else:
        return "reporter"


workflow.add_conditional_edges(
    "critic",
    check_critic,
    {
        END: END,
        "reporter": "reporter"
    }
)

# 8. 编译图，并注入 SQLite 记忆
app = workflow.compile(checkpointer=memory)