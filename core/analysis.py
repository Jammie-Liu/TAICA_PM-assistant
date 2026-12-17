"""Step 4–6：RAG 比對專案知識庫、RAG 查方法知識庫分類、缺口檢查與追問清單。"""
from .llm import chat_json
from .rag import KnowledgeBase, method_kb

TOP_K = 5          # 每條需求最多取 5 段既有文件
MIN_SIM = 0.45     # 相似度門檻：低於這個值視為「無相關文件」，直接標「新增」
BATCH = 10         # Step 5–6 每次送 10 條需求給 LLM，減少呼叫次數（免費方案每天 100 次）
BATCH_STEP4 = 5    # Step 4 每條需求附 5 段文件，內容較長，每次只送 5 條以免超過每分鐘 tokens 上限


def _batches(items, size=BATCH):
    for i in range(0, len(items), size):
        yield items[i:i + size]


# ---------------- Step 4：比對專案知識庫 ----------------

STEP4_SYSTEM = """你是需求審查助理。每條「新需求」下面列了幾段「既有文件片段」（編號 1、2、3…）。
請逐段判斷新需求和「每一段」的關係：
- 無關：講的是不同的事（主題相近但不是同一件事，也算無關）
- 重複：講同一件事，而且意思相同
- 衝突：講同一件事，但做法或規則互相矛盾，兩者不能同時成立
  例：新需求「廢掉組員投票，改用 AI 評分最高者」vs 片段「組員匿名投票選出最終回答」→ 衝突
  例：新需求「一場競賽可以有多題」vs 片段「題目只講議題，不分小題」→ 衝突
  例：新需求「設定題目數量」vs 片段「不分小題」→ 衝突

片段前面標了 [待確認] 的，代表還沒決定，但如果內容矛盾，仍然要判為「衝突」。
reason 用一句繁體中文說明（只在重複或衝突時需要）。

只回傳 JSON：
{"results": [{"id": "REQ-01", "judgments": [{"no": 1, "relation": "無關|重複|衝突", "reason": "..."}]}]}"""


def _is_pending(snippet: str) -> bool:
    return snippet.startswith("[待確認") or "還沒確定" in snippet or "待討論" in snippet


def step4_compare(reqs: list[dict], project_kb: KnowledgeBase) -> list[str]:
    """LLM 逐段判斷關係；「確定／可能」由程式依片段狀態決定：
    與已決定的需求衝突 → 確定；只與待確認片段衝突 → 可能。"""
    errors = []
    to_check = []
    for r in reqs:
        r["hits"] = project_kb.search(r["description"], k=TOP_K, min_sim=MIN_SIM)
        r.update(relation="新增", level="", ref="", reason="既有文件中沒有相似內容")
        if r["hits"]:
            to_check.append(r)

    for batch in _batches(to_check, BATCH_STEP4):
        body = "\n\n".join(
            f"【{r['id']}】{r['description']}\n既有文件片段：\n"
            + "\n".join(f"{i}. {h['text']}" for i, h in enumerate(r["hits"], 1)) for r in batch)
        try:
            out = {x.get("id"): x for x in chat_json(STEP4_SYSTEM, body).get("results", [])}
        except RuntimeError as e:
            errors.append(f"Step 4 有 {len(batch)} 條需求比對失敗：{e}")
            for r in batch:
                r["reason"] = "比對失敗，未判斷"
            continue
        for r in batch:
            conflicts, dups = [], []
            for j in out.get(r["id"], {}).get("judgments", []):
                try:
                    hit = r["hits"][int(j.get("no")) - 1]
                except (ValueError, TypeError, IndexError):
                    continue
                if j.get("relation") == "衝突":
                    conflicts.append((hit, j.get("reason", "")))
                elif j.get("relation") == "重複":
                    dups.append((hit, j.get("reason", "")))
            sure = [c for c in conflicts if not _is_pending(c[0]["text"])]
            if conflicts:
                hit, reason = (sure or conflicts)[0]
                r.update(relation="衝突", level="確定" if sure else "可能",
                         ref=hit["text"], reason=reason)
            elif dups:
                hit, reason = dups[0]
                r.update(relation="重複", ref=hit["text"], reason=reason)
            else:
                r["reason"] = "相似片段經判斷皆為不同的事"
    return errors


# ---------------- Step 5：查方法知識庫，分類需求 ----------------

STEP5_SYSTEM = """你是需求分析助理。請依照【方法知識庫】中的分類定義，把每條需求分類為：功能、非功能、限制。
只能依據方法知識庫的定義判斷。reason 用一句繁體中文說明依據。

只回傳 JSON：
{"results": [{"id": "REQ-01", "type": "功能|非功能|限制", "reason": "..."}]}"""


def step5_classify(reqs: list[dict], mkb: KnowledgeBase) -> list[str]:
    errors = []
    for batch in _batches(reqs):
        # 每條需求各查 2 段方法知識，合併去重後一起提供給 LLM
        snippets = []
        for r in batch:
            for h in mkb.search("需求分類 " + r["description"], k=2):
                if h["text"] not in snippets:
                    snippets.append(h["text"])
        body = ("【方法知識庫】\n" + "\n".join(f"- {s}" for s in snippets)
                + "\n\n【需求】\n" + "\n".join(f"{r['id']}：{r['description']}" for r in batch))
        try:
            out = {x.get("id"): x for x in chat_json(STEP5_SYSTEM, body).get("results", [])}
        except RuntimeError as e:
            errors.append(f"Step 5 有 {len(batch)} 條需求分類失敗：{e}")
            out = {}
        for r in batch:
            t = out.get(r["id"], {}).get("type")
            r["type"] = t if t in ("功能", "非功能", "限制") else "未分類"
    return errors


# ---------------- Step 6：缺口檢查＋追問清單 ----------------

STEP6_SYSTEM = """你是協助新手 PM 準備下次會議的助理。請參考【方法知識庫】的追問技巧，完成兩件事：

1. vague：找出描述模糊、無法驗收的需求（例如「快一點」「好用」「清楚」「排版再想想」這類沒有具體標準的描述）。
   明確的功能（例如「加上複製按鈕」）不算模糊。每條附一個具體的追問問題。
2. gap_questions：針對【缺少使用者觀點的需求】，每條寫一個追問問題，只問括號中標示缺少的部分（缺使用者→問誰會用；缺目的→問要解決什麼問題）。

問題要具體提到該需求的內容，用繁體中文。
只回傳 JSON：
{"vague": [{"id": "REQ-01", "question": "..."}],
 "gap_questions": [{"id": "REQ-02", "question": "..."}]}"""


def step6_gaps(reqs: list[dict], mkb: KnowledgeBase) -> tuple[dict, list[str]]:
    # 分類失敗（未分類）的也納入檢查，避免 Step 5 失敗時缺口報告變成 0
    funcs = [r for r in reqs if r.get("type") in ("功能", "未分類")]
    no_role = [r for r in funcs if not r.get("user_role", "").strip()]
    no_purpose = [r for r in funcs if not r.get("purpose", "").strip()]
    gap_ids = {r["id"] for r in no_role + no_purpose}
    for r in reqs:
        r["gap"] = "、".join(
            x for x, miss in (("缺使用者", r in no_role), ("缺目的", r in no_purpose)) if miss)

    tips = mkb.search("追問技巧 模糊需求 使用者觀點", k=4)
    errors, vague, gap_q = [], [], []
    for batch in _batches(reqs):
        body = ("【方法知識庫】\n" + "\n".join(f"- {h['text']}" for h in tips)
                + "\n\n【所有需求】\n" + "\n".join(f"{r['id']}：{r['description']}" for r in batch)
                + "\n\n【缺少使用者觀點的需求】\n"
                + ("\n".join(f"{r['id']}：{r['description']}（{r['gap']}）"
                             for r in batch if r["id"] in gap_ids) or "（無）"))
        try:
            out = chat_json(STEP6_SYSTEM, body)
            vague += out.get("vague", [])
            gap_q += [q for q in out.get("gap_questions", []) if q.get("id") in gap_ids]
        except RuntimeError as e:
            errors.append(f"Step 6 有 {len(batch)} 條需求未完成缺口檢查：{e}")

    vague_ids = {v.get("id") for v in vague}
    for r in reqs:
        r["vague"] = r["id"] in vague_ids
    report = {"n_func": len(funcs), "n_no_role": len(no_role), "n_no_purpose": len(no_purpose),
              "vague": vague, "gap_questions": gap_q}
    return report, errors


# ---------------- Step 4–6 串起來 ----------------

def run_steps_4_to_6(result: dict, docs: dict[str, str]) -> dict:
    reqs = result["requirements"]
    errors = []
    pkb = KnowledgeBase("project", docs)
    mkb = method_kb()
    errors += step4_compare(reqs, pkb)
    errors += step5_classify(reqs, mkb)
    report, errs = step6_gaps(reqs, mkb)
    errors += errs
    result["gap_report"] = report
    result["errors"] = result.get("errors", []) + errors
    result["has_docs"] = bool(pkb.chunks)
    return result
