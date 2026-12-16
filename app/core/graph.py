"""
【工作流编排模块】
使用 LangGraph 将各个独立节点组装成有向图。
定义了节点间的流转顺序（Edges）以及条件路由（Conditional Edges，如审查不通过时的打回重写机制）。
"""
import sqlite3
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.state import ShoppingState
from app.nodes.router import router_node
from app.nodes.parser import parser_node
from app.nodes.retriever import retriever_node
from app.nodes.filter import filter_node
from app.nodes.reporter import reporter_node
from app.nodes.critic import critic_node
from app.nodes.chat import chat_node

conn = sqlite3.connect("checkpoints.db", check_same_thread=False)
memory = SqliteSaver(conn)

workflow = StateGraph(ShoppingState)

# 注册节点
workflow.add_node("router", router_node)
workflow.add_node("parser", parser_node)
workflow.add_node("retriever", retriever_node)
workflow.add_node("filter", filter_node)
workflow.add_node("reporter", reporter_node)
workflow.add_node("critic", critic_node)
workflow.add_node("chat", chat_node)

workflow.set_entry_point("router")

# 意图路由
workflow.add_conditional_edges("router",
    lambda state: "chat" if state.get("intent") == "追问" else "parser",
    {"parser": "parser", "chat": "chat"}
)
workflow.add_edge("chat", END)

# 安检门：如果 Parser 挂了，直接结束
workflow.add_conditional_edges("parser",
    lambda state: END if "error" in state.get("error") else "retriever",
    {END: END, "retriever": "retriever"}
)

# 主流程连线
# 安检门：如果没抓到候选商品，直接 END，不走后面的空流程
workflow.add_conditional_edges(
    "retriever",
    lambda state: END if (state.get("error") or not state.get("candidates")) else "filter",
    {END: END, "filter": "filter"}
)

workflow.add_edge("filter", "reporter")
workflow.add_edge("reporter", "critic")

# 审查打回逻辑
def check_critic(state: ShoppingState):
    feedback = state.get("critic_feedback", "")
    retry = state.get("retry_count", 0)
    return END if ("【通过】" in feedback or retry >= 2) else "reporter"

workflow.add_conditional_edges("critic", check_critic, {END: END, "reporter": "reporter"})

# 编译图，并注入 SQLite 记忆
app = workflow.compile(checkpointer=memory)