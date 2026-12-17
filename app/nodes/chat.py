"""
【历史回溯与闲聊节点】
职责：处理用户的非购买类追问。
优先读结构化 turn_history 和会话时间线；报告全文只存 SQLite，按需提取。
"""

import json
import re
from app.core.state import ShoppingState
from app.core.llm_client import call_llm, LLMRequestError
from app.core.session_store import get_recent_events, get_report_metadata, get_reports_by_ids


def _format_sku_line(idx: int, sku: dict) -> str:
    """将单个结构化 SKU 摘要格式化为单行文本。"""
    pros = "、".join(sku.get("pros") or [])
    cons = "、".join(sku.get("cons") or [])
    score = sku.get("total_score")
    score_str = f" | 综合分:{score}" if score is not None else ""
    return (
        f"{idx}. 平台:{sku.get('platform', '')} | 商品:{sku.get('title', '')} | "
        f"规格:{sku.get('spec_signature', '')} | 真实到手价:{sku.get('real_price', '')}元 | "
        f"链接:{sku.get('url', '')}{score_str} | 优点:{pros or '无'} | 缺点:{cons or '无'}"
    )


def _build_structured_text(state: ShoppingState, recent_events: list) -> str:
    """拼接历史购买轮次、SKU 摘要与最近会话时间线文本。"""
    lines = []
    turn_history = state.get("turn_history", []) or []
    valid_skus = state.get("valid_skus", []) or []

    if turn_history:
        lines.append("【历史购买轮次结构化记录】")
        for ti, turn in enumerate(turn_history[-5:], start=1):
            lines.append(
                f"第{ti}轮 用户问题：{turn.get('query', '')}；报告ID：{turn.get('report_id', '')}"
            )
            skus = turn.get("skus", []) or []
            if not skus:
                lines.append("  （该轮无有效商品）")
            for si, sku in enumerate(skus, start=1):
                lines.append("  " + _format_sku_line(si, sku))
    elif valid_skus:
        lines.append("【最近一轮商品记录】")
        for si, sku in enumerate(valid_skus, start=1):
            lines.append(_format_sku_line(si, sku))

    if recent_events:
        lines.append("\n【最近会话时间线（含追问）】")
        for ev in recent_events:
            q = (ev.get("user_query") or "")[:120].replace("\n", " ")
            a = (ev.get("assistant_content") or "")[:400].replace("\n", " ")
            lines.append(f"- 第{ev['turn_no']}轮[{ev['intent']}] 用户：{q} | 助手：{a}")

    return "\n".join(lines)


def _collect_report_ids(state: ShoppingState) -> list:
    """收集当前 state 中最近可用报告 ID（去重保留最近 5 个）。"""
    ids = list(state.get("report_history", []) or [])
    for turn in state.get("turn_history", []) or []:
        rid = turn.get("report_id")
        if rid and rid not in ids:
            ids.append(rid)
    return ids[-5:]


def chat_node(state: ShoppingState):
    """两阶段处理追问：先结构化数据回答，需要全文时再按 report_id 从 SQLite 提取。"""
    print("--- [节点] 闲聊/记忆回溯模式 ---")
    query = (state.get("user_query") or "").strip()
    session_id = state.get("session_id", "default_user")
    recent_events = get_recent_events(session_id, limit=6)
    turn_history = state.get("turn_history", []) or []
    valid_skus = state.get("valid_skus", []) or []

    if not recent_events and not turn_history and not valid_skus:
        return {"final_report": "我还没有之前的查询记录，请先告诉我你想买什么。"}

    structured_str = _build_structured_text(state, recent_events)
    report_ids = _collect_report_ids(state)
    meta_list = get_report_metadata(report_ids)

    meta_str = ""
    if meta_list:
        meta_lines = ["【历史报告元数据（可按需拉取全文）】"]
        for m in meta_list:
            meta_lines.append(
                f"- report_id={m['report_id']} | 原问题：{m['user_query'][:40]} | 片段：{m['snippet']}"
            )
        meta_str = "\n".join(meta_lines)

    # ========== 第一阶段：判断是否需要某份报告全文 ==========
    stage1_prompt = f"""你是一个智能购物顾问。请基于下面的结构化商品数据、会话时间线和报告元数据，回答用户最新追问。

{structured_str}

{meta_str}

用户最新问题：{query}

【规则】
1. 如果现有结构化数据已经足够回答（例如区别、价格、规格、哪个更好、选哪个、为什么贵），直接回答；
2. 如果必须查看某份历史报告的全文（例如完整表格、详细优缺点段落），在 need_report_ids 中填对应 report_id（最多 2 个），此时 answer 可留空；
3. 严禁编造数据中不存在的商品、价格、链接、规格。

请严格只输出 JSON：
{{
  "need_report_ids": [],
  "answer": "不需要全文时在这里直接回答"
}}
"""

    need_ids = []
    stage1_answer = ""
    try:
        raw1 = call_llm(stage1_prompt, temperature=0.2)
        clean1 = raw1.replace("```json", "").replace("```", "").strip()
        m = re.search(r"\{.*\}", clean1, re.DOTALL)
        if m:
            data = json.loads(m.group(0))
            raw_need = data.get("need_report_ids", [])
            if isinstance(raw_need, list):
                need_ids = [str(x) for x in raw_need if str(x) in report_ids]
            stage1_answer = str(data.get("answer", "") or "").strip()
    except Exception as e:
        print(f"⚠️ chat 第一阶段失败，回退最近报告全文: {e}")
        need_ids = report_ids[-1:]

    # 不需要全文且有草稿答案
    if not need_ids and stage1_answer:
        return {"final_report": stage1_answer}

    # ========== 第二阶段：按需从 SQLite 拉全文 ==========
    if not need_ids:
        need_ids = report_ids[-1:]

    report_map = get_reports_by_ids(need_ids)
    full_reports_str = ""
    for rid, content in report_map.items():
        # 限制长度防止 token 爆炸
        full_reports_str += f"\n--- 报告 {rid} 全文片段 ---\n{content[:3000]}\n"

    stage2_prompt = f"""你是一个智能购物顾问。请严格基于以下结构化数据、会话时间线和历史报告片段回答用户追问，严禁编造不存在的商品或价格。

{structured_str}

{full_reports_str}

用户最新问题：{query}

【回答要求】
1. 结合最近几轮追问上下文，保持前后指代一致；
2. 如果用户问“这两个有什么区别 / 哪个更好 / 为什么贵 / 我选哪个”，直接对比结构化数据和报告中的依据后给出明确结论；
3. 如果用户要求简短，就简短回答。
"""

    try:
        reply = call_llm(stage2_prompt, temperature=0.3)
        return {"final_report": reply}
    except LLMRequestError as e:
        return {"final_report": f"抱歉，系统繁忙：{e}"}