"""
【商品检索节点 (Retriever)】
任务：根据 Parser 提取的类目，获取候选商品数据。
职责：负责与外部数据源交互，把原始候选列表写入 State；预算软硬过滤统一交给 Filter 节点处理。
"""

from app.core.state import ShoppingState
from app.core.config import FETCHER_MODE
from app.fetchers.mock_fetcher import fetch_mock_data
from app.fetchers.taobao import fetch_taobao_data


def retriever_node(state: ShoppingState):
    print("\n--- [节点] 检索候选商品 (Retriever) ---")

    needs = state.get("parsed_needs", {})

    # 把品类和核心需求（型号）拼在一起搜
    category = needs.get("category", "")
    core_needs = needs.get("core_needs", [])

    if core_needs:
        # 比如 "鼠标 罗技 G304"
        keyword = f"{category} {core_needs[0]}"
    else:
        keyword = category if category else "商品"

    print(f"正在获取候选商品（mode={FETCHER_MODE}），搜索词: {keyword}...")

    if FETCHER_MODE == "mock":
        raw_products = fetch_mock_data(keyword)
    else:
        raw_products = fetch_taobao_data(keyword)

    if not raw_products:
        return {
            "candidates": [],
            "error": {
                "node": "retriever",
                "code": "UPSTREAM_NO_DATA",
                "message": "暂时无法获取商品数据，请稍后重试或调整搜索条件。",
            },
        }

    print(f"成功获取 {len(raw_products)} 个原始候选商品，交由 Filter 做预算与质量筛选。")

    return {"candidates": raw_products}