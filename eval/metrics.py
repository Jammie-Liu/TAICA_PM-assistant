"""評估指標：需求召回率、需求準確率、衝突偵測率。

配對方式：相似度 = max(語意相似度, 字面重疊度)
- 語意相似度：embedding 餘弦相似度（換句話說也認得，但短句容易低估，例如「中文化」vs「改成中文」只有 0.36）
- 字面重疊度：rapidfuzz partial_ratio（共用的字多就高）
由高到低一對一配對，相似度 ≥ MATCH_SIM 才算配對成功。自動配對不保證正確，配對明細一定要人工檢查。
"""
import re

MATCH_SIM = 0.7


def parse_gold(md: str) -> dict:
    """讀標準答案 Markdown：
    - 需求表格：以「| G-」開頭的列，欄位：編號｜需求描述｜原文出處｜類型
    - 「## 應偵測到的衝突」底下的條列：「- 需求描述 ↔ 既有文件關鍵字（例如 R-12）」"""
    reqs, conflicts, section = [], [], ""
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("#"):
            section = s
            continue
        if s.startswith("| G-"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            reqs.append({"id": cells[0], "description": cells[1]})
        elif "衝突" in section and s.startswith("-") and "↔" in s:
            desc, key = s.lstrip("- ").split("↔", 1)
            conflicts.append({"description": desc.strip(), "key": key.strip()})
    return {"requirements": reqs, "conflicts": conflicts}


def _sim_matrix(a: list[str], b: list[str]):
    from core.rag import embed
    import numpy as np
    if not a or not b:
        return np.zeros((len(a), len(b)))
    return np.array(embed(a)) @ np.array(embed(b)).T


def _norm(t: str) -> str:
    return re.sub(r"[\s\W_]+", "", t).lower()


def _combined_matrix(a: list[str], b: list[str]):
    from rapidfuzz import fuzz
    sims = _sim_matrix(a, b)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            sims[i, j] = max(sims[i, j], fuzz.partial_ratio(_norm(x), _norm(y)) / 100)
    return sims


def match(ai: list[str], gold: list[str], threshold: float = MATCH_SIM) -> list[tuple[int, int, float]]:
    """貪婪一對一配對：每次取相似度最高的一組，用過的就不再用。"""
    sims = _combined_matrix(ai, gold)
    pairs = sorted(((sims[i, j], i, j) for i in range(len(ai)) for j in range(len(gold))), reverse=True)
    used_a, used_g, out = set(), set(), []
    for s, i, j in pairs:
        if s < threshold:
            break
        if i not in used_a and j not in used_g:
            used_a.add(i)
            used_g.add(j)
            out.append((i, j, round(float(s), 3)))
    return out


def requirement_scores(ai: list[str], gold: list[str]) -> dict:
    pairs = match(ai, gold)
    tp = len(pairs)
    return {"matched": tp, "n_ai": len(ai), "n_gold": len(gold),
            "recall": round(tp / len(gold), 3) if gold else 0.0,
            "precision": round(tp / len(ai), 3) if ai else 0.0,
            "pairs": pairs}


def conflict_detection(found: list[dict], gold_conflicts: list[dict]) -> dict:
    """埋入／標註的衝突中，有幾個被找到：
    AI 的衝突描述與標準答案相似（≥ 0.6），且依據片段包含標準答案的關鍵字（例如 R-12）。"""
    hit = []
    if found and gold_conflicts:
        sims = _sim_matrix([g["description"] for g in gold_conflicts], [f["description"] for f in found])
        for gi, g in enumerate(gold_conflicts):
            keys = [k for k in re.split(r"[、,，\s]+", g["key"]) if k]
            ok = any(sims[gi, fi] >= 0.6 and any(k in f.get("ref", "") for k in keys)
                     for fi, f in enumerate(found))
            hit.append(ok)
    n = len(gold_conflicts)
    return {"detected": sum(hit), "n_gold": n, "rate": round(sum(hit) / n, 3) if n else 0.0}
