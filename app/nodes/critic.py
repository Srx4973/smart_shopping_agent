"""
【交叉审查节点 (Critic)】
任务：拦截大模型幻觉。
职责：校验报告与底层真实数据的价格和商品存在性；重写无新信息时提前收敛止损。
"""

import re
from app.core.state import ShoppingState
from app.core.utils import _reports_similar


def _extract_markdown_table_rows(report: str) -> list:
    rows = []
    for line in report.splitlines():
        line = line.strip()
        if not (line.startswith("|") and line.endswith("|")):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 4:
            continue
        if all(re.fullmatch(r"[-:\s]+", c) for c in cells):
            continue
        if "商品名称" in cells[0] or "真实到手价" in "".join(cells):
            continue
        rows.append(cells)
    return rows


def _clean_cell_text(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("*", "").replace("`", "").strip()


def _deterministic_verify(report: str, valid_skus: list):
    if not valid_skus:
        return True, ""

    valid_prices = {round(float(s["real_price"]), 2) for s in valid_skus}
    valid_titles = [s.get("title", "").strip() for s in valid_skus if s.get("title")]
    rows = _extract_markdown_table_rows(report)

    if rows:
        for cells in rows:
            title_cell = _clean_cell_text(cells[0])
            price_cell = cells[3].replace(",", "")
            nums = re.findall(r"\d+(?:\.\d+)?", price_cell)
            if nums:
                price_val = round(float(nums[0]), 2)
                if price_val not in valid_prices:
                    return False, (
                        f"价格幻觉：报告表格中「{title_cell}」的真实到手价为 {price_val} 元，"
                        f"底层真实数据为 {sorted(valid_prices)} 元，请修正。"
                    )
            if valid_titles and not any(
                t[:15] in title_cell or title_cell[:15] in t for t in valid_titles
            ):
                return False, f"推荐逻辑错误：报告中的商品「{title_cell}」在底层真实数据中不存在。"
        return True, ""

    report_nums = [
        round(float(x), 2)
        for x in re.findall(r"\d+(?:\.\d+)?", report.replace(",", ""))
    ]
    if not any(p in report_nums for p in valid_prices):
        return False, "报告未包含底层真实到手价，请按标准表格输出真实价格。"
    return True, ""


def critic_node(state: ShoppingState):
    print("\n--- [节点] 严格审查 (Critic) ---")

    report = state.get("final_report", "")
    valid_skus = state.get("valid_skus", [])
    retry_count = state.get("retry_count", 0)

    if not valid_skus or "未能在当前平台找到" in report:
        return {"critic_feedback": "【通过】", "convergence_failed": False}

    # 重试时检查两版报告是否几乎相同，避免死循环
    prev_report = state.get("_prev_report", "")
    if retry_count > 0 and prev_report and _reports_similar(prev_report, report):
        return {
            "final_report": "> ⚠️ 审查未能收敛（两版报告几乎相同），请谨慎参考。\n\n" + report,
            "critic_feedback": "【通过】",
            "convergence_failed": True,
            "retry_count": retry_count,
        }

    passed, feedback = _deterministic_verify(report, valid_skus)

    if passed:
        print("✅ 审查通过！")
        return {"critic_feedback": "【通过】", "convergence_failed": False}

    print(f"❌ 审查不通过，打回重写！原因: {feedback}")
    new_retry = retry_count + 1
    result = {
        "critic_feedback": f"【驳回】{feedback}",
        "retry_count": new_retry,
        "convergence_failed": False,
    }
    if new_retry >= 2:
        result["final_report"] = (
            "> ⚠️ 本报告经过 2 次重写仍未通过审查，请谨慎参考。\n\n" + report
        )
    return result