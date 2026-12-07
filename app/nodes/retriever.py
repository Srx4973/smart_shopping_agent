"""
【商品检索节点 (Retriever)】
任务：根据 Parser 提取的类目，获取候选商品数据。
职责：负责与外部 API（或本地 Mock 数据）交互，进行初步的预算硬过滤，并将候选列表写入 State。
"""

import json
import os


def retriever_node(state: dict):
    print("\n--- [节点] 检索候选商品 (Retriever) ---")

    needs = state.get("parsed_needs", {})
    budget = needs.get("budget")

    # 双重保险：如果 budget 是字符串，强行转成浮点数
    if budget is not None and isinstance(budget, str):
        import re
        nums = re.findall(r"\d+\.?\d*", budget)
        budget = float(nums[0]) if nums else None

    # 读取 Mock 数据（实际项目中这里换成 requests.get(电商API)）
    file_path = os.path.join(os.path.dirname(__file__), "../tools/mock_data.json")
    with open(file_path, "r", encoding="utf-8") as f:
        raw_products = json.load(f)

    print(f"从各大平台抓取到 {len(raw_products)} 个原始商品。")

    # 初步过滤：如果用户有预算要求，把原价超出预算的直接淘汰
    valid_candidates = []
    for p in raw_products:
        if budget and p["original_price"] > budget:
            print(f"❌ 淘汰 {p['title']}：原价 {p['original_price']} 超出预算 {budget}")
            continue
        valid_candidates.append(p)

    print(f"✅ 初步过滤后，剩余 {len(valid_candidates)} 个候选商品。")

    # 把候选商品塞进全局 State
    return {"candidates": valid_candidates}