"""Step 3：用 rapidfuzz 模糊比對，確認 AI 給的引用真的出現在原紀錄中。"""
import re

from rapidfuzz import fuzz

THRESHOLD = 85  # 相似度 ≥ 85 分視為「找得到出處」

VERIFIED = "已驗證"
INFERRED = "推論，待確認"


def _norm(text: str) -> str:
    # 去掉空白與標點，避免「空格、全半形標點」不同造成比對失敗
    return re.sub(r"[\s\W_]+", "", text).lower()


def verify_quote(quote: str, record: str) -> tuple[str, float]:
    q, r = _norm(quote), _norm(record)
    if len(q) < 2:
        return INFERRED, 0.0
    score = fuzz.partial_ratio(q, r)
    return (VERIFIED if score >= THRESHOLD else INFERRED), round(score, 1)
