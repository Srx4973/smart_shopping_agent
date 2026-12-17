"""
【全局状态定义模块】
定义了贯穿整个 LangGraph 工作流的 ShoppingState (TypedDict)。
所有 Agent 节点都通过读取和修改这个 State 来传递数据（如用户需求、候选商品、审查意见等）。
"""

from typing import TypedDict, List, Dict


# ================= 1. 定义状态 =================
class ShoppingState(TypedDict):
    session_id: str            # 当前会话 ID
    user_query: str            # 用户问题
    intent: str                # 判断意图
    parsed_needs: Dict         # 分析需求
    candidates: List[Dict]     # 刚抓回来的原始商品列表
    valid_skus: List[Dict]     # 真正有资格被推荐的商品
    final_report: str          # 本轮最终报告/回答
    report_history: List[str]  # 最近报告 ID 列表（不再是完整 Markdown 文本）
    current_report_id: str     # 本轮 Reporter 刚保存的报告 ID
    critic_feedback: str       # 审查反馈意见
    retry_count: int           # 记录重试次数
    error: Dict                # 统一顶层错误：{"node","code","message"}
    _prev_report: str          # 上一轮报告文本，用于状态指纹
    convergence_failed: bool   # 是否审查未收敛
    turn_history: List[Dict]   # 每轮结构化摘要（含 report_id 和 skus）