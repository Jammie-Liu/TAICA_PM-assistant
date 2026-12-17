"""對照組：把整份紀錄（＋既有文件）一次丟給 LLM 整理，不用 RAG、不用 Planning 流程。"""
from core.llm import chat_json

BASELINE_SYSTEM = """請把這份會議／訪談紀錄整理成需求清單，並找出與既有文件衝突的需求。
只回傳 JSON：
{"requirements": [{"description": "需求描述"}],
 "conflicts": [{"description": "衝突的需求", "ref": "與之衝突的既有文件內容"}]}"""


def run_baseline(record: str, docs: dict[str, str]) -> dict:
    doc_text = "\n\n".join(f"【{n}】\n{t}" for n, t in docs.items()) or "（無）"
    out = chat_json(BASELINE_SYSTEM, f"【既有文件】\n{doc_text}\n\n【紀錄】\n{record}")
    out.setdefault("requirements", [])
    out.setdefault("conflicts", [])
    return out
