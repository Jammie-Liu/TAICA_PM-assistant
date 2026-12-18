"""跑評估：python -m eval.run_eval [案例名稱…] [--cached]

每個案例放在 test_data/eval/<案例>/：
- record.txt      紀錄原文
- gold.md         標準答案（格式見 eval/metrics.py 的 parse_gold）
- background.txt  專案背景（選填）
- docs/*.md       專案既有文件（選填）

會呼叫 API 的地方：流程版每案例約 10 次、對照組每案例 1 次。
結果存在 eval/results/<模型>/<案例>.json；流程版、對照組分別存檔，中斷後重跑會從沒完成的部分接著跑。
加 --cached 只用已存的結果重算指標，不呼叫 API。
"""
import json
import sys
import time
from pathlib import Path

from core.agent import run_steps_1_to_3, step0_plan
from core.analysis import run_steps_4_to_6
from core.llm import MODEL, USAGE
from eval.baseline import run_baseline
from eval.metrics import conflict_detection, parse_gold, requirement_scores

CASES = Path("test_data/eval")
OUT = Path("eval/results") / MODEL.split("/")[-1]  # 不同模型分開存，避免互相覆蓋


def _load_case(case: Path):
    record = (case / "record.txt").read_text(encoding="utf-8")
    bg_file = case / "background.txt"
    background = bg_file.read_text(encoding="utf-8") if bg_file.exists() else "（未提供）"
    docs = {p.name: p.read_text(encoding="utf-8") for p in sorted((case / "docs").glob("*"))} \
        if (case / "docs").exists() else {}
    return record, background, docs


def _measure(fn):
    """執行 fn，回傳（結果, 秒數, API 次數, tokens）。"""
    c0, t0, start = USAGE["calls"], USAGE["tokens"], time.time()
    out = fn()
    return out, round(time.time() - start, 1), USAGE["calls"] - c0, USAGE["tokens"] - t0


def run_case(case: Path, saved: dict) -> dict:
    """流程版和對照組分開跑、分開存檔：其中一個失敗時，另一個的結果不會白費。"""
    record, background, docs = _load_case(case)
    out = dict(saved)
    f = OUT / f"{case.name}.json"

    if "pipeline" not in out:
        def pipeline():
            plan = step0_plan(record, background)  # 評估時直接採用 AI 計畫，不人工修改
            res = run_steps_1_to_3(record, plan["record_type"], background, plan["plan"])
            return plan["record_type"], run_steps_4_to_6(res, docs)
        (rtype, res), sec, calls, tokens = _measure(pipeline)
        if res["errors"]:
            # 有步驟失敗（多半是額度用完）→ 結果不完整，不存檔，避免污染評估
            raise RuntimeError(f"{case.name} 流程版有步驟失敗，結果不採用：{res['errors']}")
        out.update(record_type=rtype, pipeline=res, pipeline_sec=sec,
                   pipeline_calls=calls, pipeline_tokens=tokens)
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    if "baseline" not in out:
        base, sec, calls, tokens = _measure(lambda: run_baseline(record, docs))
        out.update(baseline=base, baseline_sec=sec, baseline_calls=calls, baseline_tokens=tokens)
        f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def score(case: Path, out: dict) -> dict:
    gold = parse_gold((case / "gold.md").read_text(encoding="utf-8"))
    g = [x["description"] for x in gold["requirements"]]
    p_reqs = out["pipeline"]["requirements"]
    p_conf = [{"description": r["description"], "ref": r.get("ref", "")}
              for r in p_reqs if r.get("relation") == "衝突"]
    return {
        "pipeline": {**requirement_scores([r["description"] for r in p_reqs], g),
                     "conflict": conflict_detection(p_conf, gold["conflicts"])},
        "baseline": {**requirement_scores([r.get("description", "") for r in out["baseline"]["requirements"]], g),
                     "conflict": conflict_detection(out["baseline"]["conflicts"], gold["conflicts"])},
        "gold": gold,
    }


def report(name: str, out: dict, sc: dict) -> str:
    lines = [f"## {name}（{out['record_type']}）", "",
             "| 方法 | 需求召回率 | 需求準確率 | 衝突偵測率 | AI 列出 | 配對成功 | 標準答案 | 秒數 | API 次數 | tokens |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for key, label in (("baseline", "單次提示"), ("pipeline", "RAG＋Planning")):
        s = sc[key]
        c = s["conflict"]
        conf = f"{c['detected']}/{c['n_gold']}" if c["n_gold"] else "—"
        lines.append(f"| {label} | {s['recall']:.0%} | {s['precision']:.0%} | {conf} | "
                     f"{s['n_ai']} | {s['matched']} | {s['n_gold']} | {out[key + '_sec']} | "
                     f"{out.get(key + '_calls', '—')} | {out.get(key + '_tokens', '—')} |")
    # 配對明細，讓人工檢查自動配對是否合理
    gold = sc["gold"]["requirements"]
    for key, items in (("pipeline", [r["description"] for r in out["pipeline"]["requirements"]]),
                       ("baseline", [r.get("description", "") for r in out["baseline"]["requirements"]])):
        lines += ["", f"<details><summary>{key} 配對明細</summary>", "",
                  "| 標準答案 | AI 需求 | 相似度 |", "|---|---|---|"]
        matched_ai = set()
        for i, j, s in sorted(sc[key]["pairs"], key=lambda x: x[1]):
            matched_ai.add(i)
            lines.append(f"| {gold[j]['id']} {gold[j]['description']} | {items[i]} | {s} |")
        hit_g = {j for _, j, _ in sc[key]["pairs"]}
        lines += [f"| {g['id']} {g['description']} | ❌ 漏抓 | |" for k, g in enumerate(gold) if k not in hit_g]
        lines += [f"| ❌ 不在標準答案 | {x} | |" for k, x in enumerate(items) if k not in matched_ai]
        lines += ["", "</details>"]
    return "\n".join(lines)


def main():
    cached = "--cached" in sys.argv
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    cases = [CASES / n for n in names] if names else sorted(p for p in CASES.iterdir() if p.is_dir())
    OUT.mkdir(parents=True, exist_ok=True)
    sections = []
    for case in cases:
        f = OUT / f"{case.name}.json"
        saved = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        if not cached and not ("pipeline" in saved and "baseline" in saved):
            print(f"執行 {case.name} …（流程版約 10 次、對照組 1 次 API；已存檔的部分會跳過）")
            try:
                saved = run_case(case, saved)
            except RuntimeError as e:
                print(f"⚠️ {e}")
        if "pipeline" in saved and "baseline" in saved:
            sections.append(report(case.name, saved, score(case, saved)))
        else:
            sections.append(f"## {case.name}\n\n（尚未完成）")
    md = "# 評估結果\n\n" + "\n\n".join(sections) + "\n"
    (OUT / "report.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
