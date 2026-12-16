"""
【大模型统一通信客户端】
职责：全局底层基建设施。
封装了底层 HTTP 请求、超时控制、重试机制以及自定义异常（LLMRequestError）。
所有业务节点必须通过此客户端调用大模型，以保证系统的高可用与异常可捕获。
"""
import time
import requests
from app.core.config import GLM_API_KEY, MODEL_URL, MODEL_NAME


class LLMRequestError(Exception):
    """自定义大模型请求异常，用于中断 LangGraph 流程"""
    pass


def call_llm(prompt: str, temperature: float = 0.1) -> str:
    """统一的大模型调用入口，自带重试机制，失败直接抛异常"""
    data = {
        "model": MODEL_NAME,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature
    }

    max_retries = 3
    for attempt in range(max_retries):
        try:
            resp = requests.post(MODEL_URL, headers={"Authorization": f"Bearer {GLM_API_KEY}"}, json=data, timeout=50)
            if resp.status_code == 200:
                return resp.json()["choices"][0]["message"]["content"].strip()
            elif 400 <= resp.status_code < 500 and resp.status_code != 429:
                raise LLMRequestError(f"请求参数错误 {resp.status_code}，不重试")
            else:
                print(f"⚠️ API 异常: {resp.status_code}，第 {attempt + 1} 次重试")
        except LLMRequestError:
            raise
        except Exception as e:
            print(f"⚠️ 网络异常: {e}")

        if attempt < max_retries - 1:
            time.sleep(2 ** attempt * 2)

    # 3次都失败了，直接抛出异常，中断整个 LangGraph 流程
    raise LLMRequestError("大模型服务不可用，请稍后再试。")