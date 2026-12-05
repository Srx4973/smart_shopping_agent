from langgraph.graph import StateGraph, END
from ..core.state import ShoppingState
from ..nodes.parser import parser_node
from ..nodes.retriever import retriever_node
from ..nodes.filter import filter_node
from ..nodes.reporter import reporter_node
from ..nodes.critic import critic_node


# 搭建图
workflow = StateGraph(ShoppingState)
workflow.add_node("parser", parser_node)
workflow.add_node("retriever", retriever_node)
workflow.add_node("filter", filter_node)
workflow.add_node("reporter", reporter_node)
workflow.add_node("critic", critic_node)

# 设置入口和连线
workflow.set_entry_point("parser")
workflow.add_edge("parser", "retriever")
workflow.add_edge("retriever", "filter")
workflow.add_edge("filter", "reporter")
workflow.add_edge("reporter", "critic")
workflow.add_edge("critic", END)


#条件路由：决定是结束，还是打回重写
def check_critic(state: ShoppingState):
    feedback = state.get("critic_feedback", "")
    retry = state.get("retry_count", 0)

    # 如果通过，或者重试超过 2 次（防止无限循环），就结束
    if "【通过】" in feedback or retry >= 2:
        return END
    else:
        # 打回给 Reporter 重写
        return "reporter"


workflow.add_conditional_edges(
    "critic",
    check_critic,
    {
        END: END,
        "reporter": "reporter"
    }
)

app = workflow.compile()