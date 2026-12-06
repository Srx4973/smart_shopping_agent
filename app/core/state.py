"""
【全局状态定义模块】
定义了贯穿整个 LangGraph 工作流的 ShoppingState (TypedDict)。
所有 Agent 节点都通过读取和修改这个 State 来传递数据（如用户需求、候选商品、审查意见等）。
"""

from typing import TypedDict, List, Dict

# ================= 1. 定义状态 =================
class ShoppingState(TypedDict):
    user_query: str
    intent: str
    parsed_needs: Dict
    candidates: List[Dict]
    valid_skus: List[Dict]
    final_report: str
    critic_feedback: str
    retry_count: int  # 记录重试次数
