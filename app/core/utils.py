import re


def _report_fingerprint(report: str) -> set:
    """去掉日期/价格/数字等变化部分，取正文的 8-gram shingle 集合。"""
    text = re.sub(r'\d{4}[-/年]\d{1,2}[-/月]\d{1,2}日?', '', report)
    text = re.sub(r'[¥$]?\d+(?:\.\d+)?', '', text)
    text = re.sub(r'\s+', '', text)
    if len(text) < 8:
        return {text}
    return {text[i:i + 8] for i in range(len(text) - 7)}


def _reports_similar(r1: str, r2: str, threshold: float = 0.85) -> bool:
    s1, s2 = _report_fingerprint(r1), _report_fingerprint(r2)
    if not s1 or not s2:
        return False
    return len(s1 & s2) / len(s1 | s2) >= threshold