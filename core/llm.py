"""Groq API 呼叫：要求回傳 JSON，失敗自動重試。"""
import json
import os
import time

from groq import Groq

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
# gpt-oss 會先「思考」再回答；思考太多會把輸出額度用完、JSON 被截斷，所以限制思考量並放大輸出上限
REASONING = os.environ.get("GROQ_REASONING", "medium")


def _client() -> Groq:
    # 金鑰從環境變數 GROQ_API_KEY 讀取（部署到 Streamlit Cloud 時放在 Secrets）
    return Groq(api_key=os.environ.get("GROQ_API_KEY", "missing-key"))


def chat_json(system: str, user: str, retries: int = 3, wait: float = 5.0) -> dict:
    """送出提示並把回覆解析成 dict；遇到速率限制或格式錯誤就等待後重試。"""
    last_err = None
    for attempt in range(retries):
        try:
            resp = _client().chat.completions.create(
                model=MODEL,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0,
                reasoning_effort=REASONING,
                max_completion_tokens=8192,
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as e:  # noqa: BLE001 - 任何錯誤都重試
            last_err = e
            time.sleep(wait * (attempt + 1))
    raise RuntimeError(f"LLM 呼叫失敗（重試 {retries} 次）：{last_err}")
