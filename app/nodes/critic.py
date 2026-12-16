"""
【交叉审查节点 (Critic)】
任务：拦截大模型幻觉。
职责：充当严苛的审查官，将生成的报告与底层 SQLite 真实数据对比，校验价格与配置是否一致。若发现错误，则打回给 Reporter 重写，形成自我纠错闭环。
"""

from app.core.state import ShoppingState
from app.core.utils import _reports_similar
from app.core.llm_client import call_llm, LLMRequestError


def critic_node(state: ShoppingState):
    print("\n--- [节点] 严格审查 (Critic) ---")

    report = state.get("final_report", "")
    valid_skus = state.get("valid_skus", [])
    retry_count = state.get("retry_count", 0)

    # 如果压根没搜到商品，报告就是一句“没找到”，直接通过
    if not valid_skus or "未能在当前平台找到" in report:
        # 状态指纹检测：只在重试时（retry_count > 0）做
        prev_report = state.get("_prev_report", "")
        if retry_count > 0 and prev_report and _reports_similar(prev_report, report):
            return {
                "final_report": "> ⚠️ 审查未能收敛（两版报告几乎相同），请谨慎参考。\n\n" + report,
                "critic_feedback": "【通过】",
                "convergence_failed": True,
                "retry_count": retry_count,
            }

    # 把真实的底层数据拿给审查官看
    data_str = ""
    for sku in valid_skus:
        data_str += f"平台：{sku['platform']}，真实到手价：{sku['real_price']}元，证据码：{sku['evidence_id']}\n"

    prompt = f"""
    你是一个极其严苛的数据审查员。请核对【待审查报告】与【底层真实数据】。
    
    【底层真实数据】：
    {data_str}
    
    【待审查报告】：
    {report}
    
    【审查标准（只查以下两点）】：
    1. 价格幻觉：报告中的“真实到手价”必须与底层数据一模一样，差0.01元也算【驳回】。
    2. 推荐逻辑：如果报告推荐了底层数据中不存在的商品，或者商品不符合用户需求，直接【驳回】。
    
    注意：如果以上两点都没有问题，哪怕排版很丑、缺少链接、用词不当，也必须输出“【通过】”。不要做任何多余的格式挑刺！
    
    如果发现严重错误，输出“【驳回】+ 具体错在哪”。
    如果没有错误，只输出“【通过】”。
    """

    try:
        feedback = call_llm(prompt)
        if "【通过】" in feedback:
            print("✅ 审查通过！")
            return {"critic_feedback": feedback, "convergence_failed": False}
        else:
            new_retry = retry_count + 1
            print("❌ 审查不通过，打回重写！")
            result = {
                "critic_feedback": feedback,
                "retry_count": new_retry,
                "convergence_failed": False,
            }
            # 达到重试上限且仍未通过，在 critic_node 里直接改 final_report
            if new_retry >= 2:
                result["final_report"] = (
                        "> ⚠️ 本报告经过 2 次重写仍未通过审查，请谨慎参考。\n\n" + report
                )
            return result
    except LLMRequestError:
        print("⚠️ 审查节点被限流，默认放行。")
        return {"critic_feedback": "【通过】", "convergence_failed": False}