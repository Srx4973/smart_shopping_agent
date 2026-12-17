"""
【意图路由与需求解析节点 (Router + Parser 合并)】
职责：
1. 明确追问走规则快路径（0 LLM 调用）；
2. 其余请求单次 LLM 调用同时完成意图判断与购物需求结构化提取；
3. 带入最近会话时间线，支持“刚才那个 / 这两个 / 之前买的”等回头追问。
"""

import json
import re

from app.core.state import ShoppingState
from app.core.llm_client import call_llm, LLMRequestError
from app.core.session_store import get_recent_events

# 明确追问/回指信号
_FOLLOWUP_RE = re.compile(
    r"(刚才|刚刚|之前|前面|上一个|那个|这两个|那两个|它们|第[一二三四五1-5]个|"
    r"哪个最好|哪个更好|有什么区别|区别是什么|为什么.*贵|贵的原因|选哪个|怎么选|"
    r"直接告诉我买哪个|不要长篇大论|给个链接|简短点|多少钱|价格多少|规格是什么|叫什么)"
)
# 明确新购买动词/信号
_NEW_BUY_RE = re.compile(
    r"(我想买|我要买|帮我买|帮我挑|帮我选|帮我查|帮我找|再查|再找|再搜|"
    r"推荐一个|推荐.*买|想买个|打算买|准备买|比价|搜一下)"
)


def _format_turn_brief(turn_history: list) -> str:
    """将最近购买轮次摘要压缩为路由提示词用的极简历史。"""
    if not turn_history:
        return ""
    lines = ["最近购买轮次结构化摘要："]
    for i, turn in enumerate(turn_history[-2:], start=1):
        titles = "、".join(
            f"{s.get('title', '')[:18]}({s.get('real_price', '')}元)"
            for s in turn.get("skus", [])
        )
        lines.append(
            f"- 第{i}轮问题：{turn.get('query', '')}；商品：{titles or '无'}；报告ID：{turn.get('report_id', '')}"
        )
    return "\n".join(lines)


def _format_recent_events(recent_events: list) -> str:
    """将最近会话时间线格式化为路由提示词中的简短上下文。"""
    if not recent_events:
        return ""
    lines = ["最近对话时间线（从旧到新）："]
    for ev in recent_events:
        q = (ev.get("user_query") or "")[:60].replace("\n", " ")
        a = (ev.get("assistant_content") or "")[:120].replace("\n", " ")
        lines.append(f"- 第{ev['turn_no']}轮[{ev['intent']}] 用户：{q} | 助手：{a}")
    return "\n".join(lines)


def router_node(state: ShoppingState):
    """规则预筛追问快路径，并用单次 LLM 调用合并完成意图路由与需求解析。"""
    print("\n--- [节点] 意图路由与需求解析 (Router+Parser) ---")
    query = (state.get("user_query") or "").strip()
    session_id = state.get("session_id", "default_user")
    turn_history = state.get("turn_history", []) or []
    report_history = state.get("report_history", []) or []
    recent_events = get_recent_events(session_id, limit=4)

    # ========== 1. 规则预筛：有历史 + 明确追问/回指 + 无新购买动词 ==========
    has_history = bool(recent_events or turn_history or report_history)
    if has_history and _FOLLOWUP_RE.search(query) and not _NEW_BUY_RE.search(query):
        print(f"⚡ 规则命中追问快路径（0 LLM 调用）: {query[:30]}")
        return {"intent": "追问", "parsed_needs": {}}

    # ========== 2. 单次合并 LLM 调用 ==========
    history_brief = _format_turn_brief(turn_history)
    recent_brief = _format_recent_events(recent_events)

    prompt = f"""你是一个智能购物助手的前置分析器。请分析用户的话，完成两件事并严格以 JSON 输出，不要输出任何解释或 Markdown。

{recent_brief}

{history_brief}

用户最新原话：{query}

判断规则：
1. 如果用户是在提出新的购买需求、要求比价（例如："我想买个手机"），intent 输出 "购买"；
2. 如果用户是在抱怨、要求改变输出格式、或回头询问之前聊过的商品（例如："直接告诉我买哪个"、"不要长篇大论"、"刚才那个手机多少钱"、"这两个有什么区别"），intent 输出 "追问"；
3. 如果 intent 是 "追问"，只输出 {{"intent": "追问"}} 即可；
4. 如果 intent 是 "购买"，必须提取完整购物需求，输出格式：
{{
    "intent": "购买",
    "category": "商品类别",
    "budget": 最高预算数字或null,
    "budget_strict": false,
    "core_needs": ["核心需求"],
    "dislikes": ["讨厌的点"],
    "compare_keys": ["核心规格维度（如手机是RAM/Storage，纸是克重/层数）"],
    "pricing_metric": "算性价比的基础单位（如手机为'同规格总价'，纸为'单卷价'或'百克价'）"
}}

注意：
- budget_strict：用户说"预算卡死/最多不超过/不能超"时为 true；说"左右/大概/想买"等为 false；
- budget 尽量输出纯数字（如 3000），没有明确预算输出 null。
"""

    try:
        result_text = call_llm(prompt)
        clean_text = result_text.replace("```json", "").replace("```", "").strip()
        json_match = re.search(r"\{.*\}", clean_text, re.DOTALL)
        if not json_match:
            raise ValueError("大模型未输出合法 JSON")
        parsed_data = json.loads(json_match.group(0))
    except LLMRequestError as e:
        print(f"❌ 路由/解析异常: {e}")
        return {
            "error": {
                "node": "router",
                "code": "LLM_UNAVAILABLE",
                "message": "需求解析服务暂时不可用，请稍后重试。",
            }
        }
    except Exception as e:
        print(f"❌ 路由/解析格式错误: {e}")
        return {
            "error": {
                "node": "router",
                "code": "PARSE_FAILED",
                "message": "未能理解您的需求，请换个说法重试。",
            }
        }

    intent = str(parsed_data.get("intent", "购买")).strip()
    print(f"路由判定为: {intent}")

    if "追问" in intent:
        return {"intent": "追问", "parsed_needs": {}}

    # ========== 3. 清洗购物需求字段 ==========
    raw_strict = parsed_data.get("budget_strict", False)
    if isinstance(raw_strict, str):
        parsed_data["budget_strict"] = raw_strict.strip().lower() in ("true", "1", "yes", "是")
    else:
        parsed_data["budget_strict"] = bool(raw_strict)

    raw_budget = parsed_data.get("budget")
    if isinstance(raw_budget, (int, float)):
        parsed_data["budget"] = float(raw_budget) if raw_budget > 0 else None
    else:
        nums = re.findall(r"\d+\.?\d*", str(raw_budget or ""))
        parsed_data["budget"] = float(nums[0]) if nums else None

    parsed_data["intent"] = "购买"
    print(f"✅ 解析成功: {parsed_data}")
    return {"intent": "购买", "parsed_needs": parsed_data}