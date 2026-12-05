from typing import TypedDict, List, Dict

# ================= 1. 定义状态 =================
class ShoppingState(TypedDict):
    user_query: str
    parsed_needs: Dict
    candidates: List[Dict]
    valid_skus: List[Dict]
    final_report: str
    critic_feedback: str
    retry_count: int  # 记录重试次数
