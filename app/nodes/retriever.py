"""
【商品检索节点 (Retriever)】
任务：根据 Parser 提取的类目，获取候选商品数据。
职责：负责与外部 API 交互，进行初步的预算硬过滤，并将候选列表写入 State。
"""

from app.core.state import ShoppingState
from app.core.config import FETCHER_MODE
from app.fetchers.mock_fetcher import fetch_mock_data
from app.fetchers.taobao import fetch_taobao_data

def retriever_node(state: ShoppingState):
    print("\n--- [节点] 检索候选商品 (Retriever) ---")

    needs = state.get("parsed_needs", {})

    #把品类和核心需求（型号）拼在一起搜
    category = needs.get("category", "")
    core_needs = needs.get("core_needs", [])

    if core_needs:
        # 比如 "鼠标 罗技 G304"
        keyword = f"{category} {core_needs[0]}"
    else:
        keyword = category if category else "商品"

    # 获取预算
    budget = needs.get("budget")

    # 双重保险：如果 budget 是字符串，强行转成浮点数
    if budget is not None and isinstance(budget, str):
        import re
        nums = re.findall(r"\d+\.?\d*", budget)
        budget = float(nums[0]) if nums else None

    #  1. 调用真实淘宝数据抓取（
    print(f"正在向淘宝发起真实请求，搜索词: {keyword}...")

    if FETCHER_MODE == "mock":
        raw_products = fetch_mock_data(keyword)
    else:
        raw_products = fetch_taobao_data(keyword)

    if not raw_products:
        return { "candidates": [],"error": { "node": "retriever",
                                             "code": "UPSTREAM_NO_DATA",
                                             "message": "暂时无法获取商品数据，请稍后重试或调整搜索条件。"}}

    print(f"从淘宝平台抓取到 {len(raw_products)} 个真实商品。")

    #  2. 初步过滤：使用真实到手价（price）进行预算过滤
    valid_candidates = []
    for p in raw_products:
        # 真实到手价
        current_price = p.get("price", 0)

        if budget and current_price > budget:
            print(f"❌ 淘汰 {p.get('title')[:10]}...：到手价 {current_price} 超出预算 {budget}")
            continue

        valid_candidates.append(p)

    print(f"✅ 初步过滤后，剩余 {len(valid_candidates)} 个候选商品。")

    # 3. 把候选商品塞进全局 State，交给下一个节点 (Filter)
    return {"candidates": valid_candidates}