"""
【工作流编排模块】
使用 LangGraph 将各个独立节点组装成有向图。
定义节点流转顺序与条件路由（安检门、审查打回等）。
"""
import os
import sqlite3

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.trace import traced
from app.core.state import ShoppingState
from app.nodes.router import router_node
from app.nodes.parser import parser_node
from app.nodes.retriever import retriever_node
from app.nodes.filter import filter_node
from app.nodes.reporter import reporter_node
from app.nodes.critic import critic_node
from app.nodes.chat import chat_node


# ================= 1. 持久化连接 =================
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
conn = sqlite3.connect(
    os.path.join(BASE_DIR, "checkpoints.db"),
    check_same_thread=False
)
memory = SqliteSaver(conn)


# ================= 2. 路由函数 =================
def route_by_intent(state: ShoppingState) -> str:
    """容错判断意图：包含“追问”即走 chat，其余走购买流程。"""
    intent = (state.get("intent") or "").strip()
    return "chat" if "追问" in intent else "parser"


def route_after_parser(state: ShoppingState) -> str:
    """parser 报错直接结束，否则进入检索。"""
    return END if state.get("error") else "retriever"


def route_after_retriever(state: ShoppingState) -> str:
    """retriever 报错或没有候选商品，直接结束，避免空流程。"""
    if state.get("error") or not state.get("candidates"):
        return END
    return "filter"


def check_critic(state: ShoppingState) -> str:
    """审查通过或达到重试上限则结束，否则打回 reporter。"""
    feedback = state.get("critic_feedback", "")
    retry = state.get("retry_count", 0)
    if "【通过】" in feedback or retry >= 2:
        return END
    return "reporter"


# ================= 3. 组装图 =================
workflow = StateGraph(ShoppingState)

# 注册节点
workflow.add_node("router", traced("router", router_node))
workflow.add_node("parser", traced("parser", parser_node))
workflow.add_node("retriever", traced("retriever", retriever_node))
workflow.add_node("filter", traced("filter", filter_node))
workflow.add_node("reporter", traced("reporter", reporter_node))
workflow.add_node("critic", traced("critic", critic_node))
workflow.add_node("chat", traced("chat", chat_node))

workflow.set_entry_point("router")

# 意图路由
workflow.add_conditional_edges(
    "router",
    route_by_intent,
    {"parser": "parser", "chat": "chat"}
)
workflow.add_edge("chat", END)

# 解析后安检门
workflow.add_conditional_edges(
    "parser",
    route_after_parser,
    {END: END, "retriever": "retriever"}
)

# 检索后安检门
workflow.add_conditional_edges(
    "retriever",
    route_after_retriever,
    {END: END, "filter": "filter"}
)

# 主流程
workflow.add_edge("filter", "reporter")
workflow.add_edge("reporter", "critic")

# 审查打回循环
workflow.add_conditional_edges(
    "critic",
    check_critic,
    {END: END, "reporter": "reporter"}
)

# 编译图，并注入 SQLite 记忆
app = workflow.compile(checkpointer=memory)