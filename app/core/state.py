"""
【全局状态定义模块】
定义了贯穿整个 LangGraph 工作流的 ShoppingState (TypedDict)。
所有 Agent 节点都通过读取和修改这个 State 来传递数据（如用户需求、候选商品、审查意见等）。
"""

from typing import TypedDict, List, Dict


# ================= 1. 定义状态 =================
class ShoppingState(TypedDict):
    user_query: str            # 用户问题
    intent: str                # 判断意图
    parsed_needs: Dict         # 分析需求
    candidates: List[Dict]     # 刚抓回来的原始商品列表
    valid_skus: List[Dict]     # 真正有资格被推荐的商品
    final_report: str
    report_history: List[str]  # 记录所有的历史报告
    critic_feedback: str       # 审查，反馈意见
    retry_count: int           # 记录重试次数
    error: Dict                # 统一顶层错误：{"node","code","message"}
    _prev_report: str          # 上一轮报告，用于状态指纹
    convergence_failed: bool   # 是否审查未收敛
    turn_history: List[Dict]   # 每轮结构化摘要：[{"query","category","budget","skus":[...]}]