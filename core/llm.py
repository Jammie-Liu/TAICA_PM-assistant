"""Groq API 呼叫：要求回傳 JSON，失敗自動重試。

免費方案限制（每個模型）：每分鐘 8,000 tokens、每天 100 次請求。
Groq 計算每分鐘 tokens 時會把「輸入＋最大輸出長度」都算進去，所以最大輸出長度不能設太大。
"""
import json
import os
import re
import time

import groq
from groq import Groq

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
# gpt-oss 會先「思考」再回答；思考太多會把輸出額度用完、JSON 被截斷，所以限制思考量
REASONING = os.environ.get("GROQ_REASONING", "medium")
MAX_OUTPUT = 4096

# 累計 token 用量（評估時用來比較兩種方法的成本）
USAGE = {"calls": 0, "tokens": 0}


def _client() -> Groq:
    # 金鑰從環境變數 GROQ_API_KEY 讀取（部署到 Streamlit Cloud 時放在 Secrets）
    return Groq(api_key=os.environ.get("GROQ_API_KEY", "missing-key"), max_retries=0)


def _retry_after(e: Exception, default: float) -> float:
    try:
        return min(float(e.response.headers.get("retry-after", default)) + 1, 65)
    except (AttributeError, TypeError, ValueError):
        return default


class QuotaExhausted(RuntimeError):
    """Groq 免費額度用完，要等很久才會回補：直接告訴使用者，不要一直重試。"""


def _wait_seconds(e: Exception) -> float:
    """從錯誤訊息「Please try again in 18m33.6s」讀出要等幾秒。"""
    m = re.search(r"try again in (?:(\d+)h)?(?:(\d+)m)?(?:([\d.]+)s)?", str(e))
    if not m or not any(m.groups()):
        return 0.0
    h, mi, se = (float(x) if x else 0.0 for x in m.groups())
    return h * 3600 + mi * 60 + se


def chat_json(system: str, user: str, retries: int = 4) -> dict:
    """送出提示並把回覆解析成 dict。
    - 速率限制（429）：照 Groq 指定的秒數等待後重試
    - JSON 沒寫完（400）：改用「少思考」模式重試一次
    - 其他錯誤：等待 5、10、15 秒後重試"""
    last_err = None
    effort = REASONING
    for attempt in range(retries):
        try:
            resp = _client().chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0,
                reasoning_effort=effort,
                max_completion_tokens=MAX_OUTPUT,
            )
            USAGE["calls"] += 1
            USAGE["tokens"] += resp.usage.total_tokens
            return json.loads(resp.choices[0].message.content)
        except groq.RateLimitError as e:
            last_err = e
            wait = _wait_seconds(e)
            if wait > 70:  # 每天額度用完（不是每分鐘的限制），等不到，直接結束
                raise QuotaExhausted(
                    f"Groq 免費額度已用完，約 {wait / 60:.0f} 分鐘後才能再使用。") from e
            time.sleep(_retry_after(e, 20))
        except groq.BadRequestError as e:
            # 通常是「思考」用掉太多輸出額度，JSON 沒寫完 → 改成少思考再試；已經是少思考仍失敗就放棄
            last_err = e
            if effort == "low":
                break
            effort = "low"
        except Exception as e:  # noqa: BLE001 - 其他錯誤也重試
            last_err = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"LLM 呼叫失敗（重試 {retries} 次）：{last_err}")
