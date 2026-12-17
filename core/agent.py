"""Planning Agent 各步驟。今天只有 Step 0：判斷紀錄類型並撰寫執行計畫。"""
from .llm import chat_json

RECORD_TYPES = {
    "internal_meeting": "內部需求會議",
    "interview": "利害關係人／使用者訪談",
}

STEP0_SYSTEM = """你是協助新手 PM 整理需求的助理。請判斷一份紀錄的類型，並寫出處理計畫。

類型只能是以下兩種之一：
- internal_meeting：團隊內部的需求會議（重點是功能、決議、待辦）
- interview：利害關係人或使用者訪談（重點是角色、痛點、期望）

「計畫」是你（AI）接下來要如何「處理這份紀錄」的步驟，不是專案團隊要去做的事。
不要寫「與開發團隊討論」「安排某人執行」這類團隊行動，也不要加入紀錄中沒有的內容。

依類型選路線：
- internal_meeting → 從紀錄中整理「功能／決議／待辦」
- interview → 從紀錄中整理「角色／痛點／期望」
計畫寫 3–6 個步驟，每步一句繁體中文，要點名這份紀錄的主要議題。
範例（internal_meeting）：「依議題切段：登入、上架審核、報表」「抽出功能需求並附原文引用」「標出決議與待辦，但不列為需求」「檢查哪些功能沒說明服務的使用者」

只回傳 JSON：
{"record_type": "internal_meeting 或 interview",
 "reason": "判斷依據，一兩句，引用紀錄中的線索",
 "topics": ["紀錄中的主要議題", "..."],
 "plan": ["步驟1", "步驟2", "..."]}"""


def step0_plan(record: str, background: str) -> dict:
    user = f"【專案背景】\n{background}\n\n【紀錄全文】\n{record[:12000]}"
    result = chat_json(STEP0_SYSTEM, user)
    if result.get("record_type") not in RECORD_TYPES:
        result["record_type"] = "internal_meeting"
    result.setdefault("plan", [])
    result.setdefault("topics", [])
    return result
