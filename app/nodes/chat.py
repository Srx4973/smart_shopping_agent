"""
【历史回溯与闲聊节点】
职责：处理用户的非购买类追问（如“刚才哪个最好”、“给个链接”、“第2个多少钱”）。
优先从结构化 turn_history / valid_skus 中定位商品，避免塞多份完整 Markdown 报告。
"""

import re
from app.core.state import ShoppingState
from app.core.llm_client import call_llm, LLMRequestError


def _format_sku_line(idx: int, sku: dict) -> str:
    pros = "、".join(sku.get("pros") or [])
    cons = "、".join(sku.get("cons") or [])
    score = sku.get("total_score")
    score_str = f" | 综合分:{score}" if score is not None else ""
    return (
        f"{idx}. 平台:{sku.get('platform', '')} | 商品:{sku.get('title', '')} | "
        f"规格:{sku.get('spec_signature', '')} | 真实到手价:{sku.get('real_price', '')}元 | "
        f"链接:{sku.get('url', '')}{score_str} | 优点:{pros or '无'} | 缺点:{cons or '无'}"
    )


def chat_node(state: ShoppingState):
    print("--- [节点] 闲聊/记忆回溯模式 ---")
    query = (state.get("user_query") or "").strip()
    turn_history = state.get("turn_history", []) or []
    report_history = state.get("report_history", []) or []
    valid_skus = state.get("valid_skus", []) or []

    if not turn_history and not report_history and not valid_skus:
        return {"final_report": "我还没有之前的查询记录，请先告诉我你想买什么。"}

    # ========== 1. 组装结构化历史 ==========
    lines = []
    if turn_history:
        lines.append("【历史轮次结构化记录】")
        for ti, turn in enumerate(turn_history[-5:], start=1):
            lines.append(f"第{ti}轮 用户问题：{turn.get('query', '')}")
            skus = turn.get("skus", []) or []
            if not skus:
                lines.append("  （该轮无有效商品）")
            for si, sku in enumerate(skus, start=1):
                lines.append("  " + _format_sku_line(si, sku))
    elif valid_skus:
        lines.append("【最近一轮商品记录】")
        for si, sku in enumerate(valid_skus, start=1):
            lines.append(_format_sku_line(si, sku))

    # ========== 2. 显式识别“第N个” ==========
    target_hint = ""
    m = re.search(r"第\s*([一二三四五1-5])\s*个", query)
    if m and turn_history:
        mapping = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
        raw_idx = m.group(1)
        n = mapping.get(raw_idx, int(raw_idx) if raw_idx.isdigit() else None)
        latest_skus = turn_history[-1].get("skus", []) or []
        if n and 1 <= n <= len(latest_skus):
            target_hint = (
                f"用户明确询问最近一轮的第 {n} 个商品：\n"
                + _format_sku_line(n, latest_skus[n - 1])
            )

    # ========== 3. 最近报告片段兜底（截断防 token 膨胀） ==========
    reports_brief = ""
    if report_history:
        for i, rep in enumerate(report_history[-2:], start=1):
            reports_brief += f"\n--- 历史报告片段{i} ---\n{rep[:1500]}\n"

    structured_str = "\n".join(lines)
    prompt = f"""你是一个智能购物顾问。请严格基于下面的结构化历史商品数据和历史报告片段，回答用户的最新追问。
严禁编造数据中不存在的价格、链接、规格或商品。

{structured_str}

{target_hint}

{reports_brief}

用户最新问题：{query}

【回答要求】
1. 如果用户问“刚才哪个最好/给个链接/多少钱/规格是什么/第N个商品是什么”，直接引用对应商品的结构化数据回答；
2. 如果用户要求简短/不要长篇大论，就简短直接回答；
3. 如果用户问的是早期某轮商品，按历史轮次记录定位回答；
4. 不要输出无关寒暄。
"""

    try:
        reply = call_llm(prompt, temperature=0.3)
        return {"final_report": reply}
    except LLMRequestError as e:
        return {"final_report": f"抱歉，系统繁忙：{e}"}