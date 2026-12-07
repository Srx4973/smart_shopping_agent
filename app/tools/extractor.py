import re
from app.tools.llm_client import call_llm

def extract_spec_signature(title: str, specs: dict, compare_keys: list) -> str:
    if not compare_keys: return "标准版"
    prompt = f"""
    你是规格归一化专家。请根据维度 {compare_keys}，提取商品的标准签名，用下划线连接。
    商品标题：{title}，参数：{specs}
    只输出签名，不要任何解释。
    """
    try:
        return call_llm(prompt)
    except Exception:
        return "未知规格"


def extract_unit_count(title: str, metric: str) -> float:
    if not metric or "总价" in metric: return 1.0
    prompt = f"""
    标题：{title}。我们需要提取指标：{metric} 的总数量。
    例如：指标是单卷价，标题里有27卷，就输出27。百克价就输出140。
    只能输出纯数字！
    """
    try:
        num_str = call_llm(prompt)
        nums = re.findall(r"\d+\.?\d*", num_str)
        if nums: return float(nums[0])
    except Exception:
        pass
    return 1.0