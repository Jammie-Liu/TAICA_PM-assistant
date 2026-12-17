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


# ---------------- Step 1：依議題切段、整理成條列重點 ----------------

CHUNK_CHARS = 3000  # 長紀錄先切成約 3000 字的段落，避免超過模型長度與速率限制


def split_chunks(record: str, size: int = CHUNK_CHARS) -> list[str]:
    """依「空行／換行」切，盡量不把一句話切斷。"""
    chunks, cur = [], ""
    for line in record.splitlines(keepends=True):
        if len(cur) + len(line) > size and cur:
            chunks.append(cur)
            cur = ""
        cur += line
    if cur.strip():
        chunks.append(cur)
    return chunks


STEP1_SYSTEM = """你是協助新手 PM 整理會議紀錄的助理。紀錄可能口語、跳躍、省略主詞，同一件事可能分散在不同段落。
請依「議題」重新分組，把每個議題整理成清楚的條列重點：
- 補上被省略的主詞（例如「那個要審」→「書籍上架需要審核」），但只能根據紀錄與專案背景補，不可新增紀錄沒有的內容
- 同一議題分散在不同段落的內容要合併
- 保留「待討論、還沒確定」的語氣，不要把它寫成已決定

只回傳 JSON：
{"segments": [{"topic": "議題名稱", "points": ["重點1", "重點2"]}]}"""


def step1_segment(chunk: str, background: str, plan: list[str]) -> list[dict]:
    user = (f"【專案背景】\n{background}\n\n【已確認的處理計畫】\n" + "\n".join(plan)
            + f"\n\n【紀錄】\n{chunk}")
    return chat_json(STEP1_SYSTEM, user).get("segments", [])


# ---------------- Step 2：抽取需求候選，每條附原文引用 ----------------

ROUTE_RULES = {
    "internal_meeting": """這是內部需求會議。
- 需求＝描述「系統要做到什麼」的內容（功能、畫面、規則、效能等）
- 以下都「不是」需求，不要列入 requirements：會議時間／地點、分工（誰負責什麼）、行政提醒、待辦事項
- 決議裡如果有描述系統功能，可以列為需求；但「什麼時候做」「誰做」不算""",
    "interview": """這是利害關係人／使用者訪談。
- 從受訪者的痛點與期望推出需求，例如痛點「找不到書」、期望「用課名搜尋」→ 需求「可用課名搜尋書籍」
- user_role 填受訪者的角色，purpose 填這個需求要解決的痛點""",
}

STEP2_SYSTEM = """你是協助新手 PM 抽取需求的助理。

{route}

共同規則：
1. 每條需求都必須附上 quote：從【紀錄原文】中「逐字複製」的一句話（10–60 字），不可改寫、不可合併多句、不可翻譯
2. 只能抽取紀錄中有人提過的內容，不可自行推測或補充合理但沒人提過的需求
3. 還在討論、沒有結論的事項（例如「要不要…？」「兩種想法」「要問老師」）不要列為需求，改列在 open_questions
4. user_role：紀錄中明確提到這個功能是給誰用的才填（例如「學生端」「老師端」「管理員」）；需求位在某個角色的小標題底下（例如「老師端」標題下的條列）也算明確提到。都沒提到就填空字串，不要猜
5. purpose：紀錄中明確提到這個功能要解決什麼問題才填，沒提到就填空字串，不要猜
6. description 用一句完整的繁體中文描述需求，補上省略的主詞；要保留原文的關鍵詞（例如「加時間按鈕」不可改成「時間篩選按鈕」），也不可加上原文沒說的目的或理由（例如不可自行加「以提升互動性」）

只回傳 JSON：
{{"requirements": [{{"description": "...", "quote": "...", "user_role": "", "purpose": ""}}],
  "open_questions": [{{"question": "下次要確認的問題", "quote": "..."}}]}}"""


def step2_extract(chunk: str, segments: list[dict], record_type: str,
                  background: str, plan: list[str]) -> dict:
    seg_text = "\n".join(f"- {s.get('topic')}：" + "；".join(s.get("points", [])) for s in segments)
    user = (f"【專案背景】\n{background}\n\n【已確認的處理計畫】\n" + "\n".join(plan)
            + f"\n\n【Step 1 整理的議題重點（僅供理解，quote 不可從這裡複製）】\n{seg_text}"
            + f"\n\n【紀錄原文】\n{chunk}")
    result = chat_json(STEP2_SYSTEM.format(route=ROUTE_RULES[record_type]), user)
    result.setdefault("requirements", [])
    result.setdefault("open_questions", [])
    return result


# ---------------- Step 1–3 串起來 ----------------

def _dedupe(items: list[dict], key: str) -> list[dict]:
    """不同段落可能抽到同一條需求：描述相似度 ≥ 90 就視為重複，只留第一條。"""
    from rapidfuzz import fuzz
    kept = []
    for it in items:
        if not any(fuzz.token_set_ratio(it.get(key, ""), k.get(key, "")) >= 90 for k in kept):
            kept.append(it)
    return kept


def run_steps_1_to_3(record: str, record_type: str, background: str, plan: list[str]) -> dict:
    from .verify import verify_quote

    segments, reqs, questions, errors = [], [], [], []
    for i, chunk in enumerate(split_chunks(record), 1):
        try:
            segs = step1_segment(chunk, background, plan)
            segments += segs
        except RuntimeError as e:
            errors.append(f"第 {i} 段 Step 1 失敗：{e}")
            segs = []
        try:
            out = step2_extract(chunk, segs, record_type, background, plan)
            reqs += out["requirements"]
            questions += out["open_questions"]
        except RuntimeError as e:
            errors.append(f"第 {i} 段 Step 2 失敗（此段需求未抽取）：{e}")

    reqs = _dedupe(reqs, "description")
    questions = _dedupe(questions, "question")
    for n, r in enumerate(reqs, 1):
        r["id"] = f"REQ-{n:02d}"
        r["status"], r["match_score"] = verify_quote(r.get("quote", ""), record)
    return {"segments": segments, "requirements": reqs,
            "open_questions": questions, "errors": errors}
