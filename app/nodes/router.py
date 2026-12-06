import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME


def router_node(state: dict):
    print("\n--- [节点] 意图路由 (Router) ---")
    query = state["user_query"]

    prompt = f"""
    你是一个智能路由中枢。请判断用户的最新问题属于哪种意图：
    1. 购买意图：用户想买某个东西，或者要求比价。
    2. 闲聊/历史询问：询问刚刚聊过什么，或者闲聊。

    用户问题：{query}

    请只输出 "购买" 或 "闲聊"。不要输出任何解释。
    """
    data = {"model": MODEL_NAME, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1}

    try:
        resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data)
        if resp.status_code == 200:
            intent = resp.json()["choices"][0]["message"]["content"].strip()
            print(f"路由判定为: {intent}")
            return {"intent": intent}
    except:
        pass

    return {"intent": "购买"}  # 默认走购买