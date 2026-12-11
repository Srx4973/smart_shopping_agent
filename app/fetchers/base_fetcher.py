import requests
from app.core.config import TAOBAO_API_URL, JO_API_KEY


def request_taobao_api(endpoint: str, params: dict) -> dict:
    """
    统一请求淘宝 API
    :param endpoint: 接口路径，如 /api/taobao/search-item-list/v2
    :param params: 请求参数
    """
    url = f"{TAOBAO_API_URL}{endpoint}"

    if params is None:
        params = {}
    params["token"] = JO_API_KEY

    headers = {
        "Accept": "application/json"
    }

    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            # 成功状态码是 0
            if data.get("code") == 0 or data.get("success"):
                return data.get("data", {})
            else:
                print(f"❌ API 业务报错 [{endpoint}]: {data}")
        else:
            print(f"❌ HTTP 报错 [{endpoint}]: {resp.status_code} - {resp.text}")
    except Exception as e:
        print(f"❌ 请求异常 [{endpoint}]: {e}")

    return {}