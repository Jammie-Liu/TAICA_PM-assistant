"""跑評估：python -m eval.run_eval [案例名稱…] [--cached]

每個案例放在 test_data/eval/<案例>/：
- record.txt      紀錄原文
- gold.md         標準答案（格式見 eval/metrics.py 的 parse_gold）
- background.txt  專案背景（選填）
- docs/*.md       專案既有文件（選填）

會呼叫 API 的地方：流程版每案例約 10 次、對照組每案例 1 次。
結果存在 eval/results/<案例>.json；加 --cached 只用已存的結果重算指標，不呼叫 API。
"""
import json
import sys
import time
from pathlib import Path

from core.agent import run_steps_1_to_3, step0_plan
from core.analysis import run_steps_4_to_6
from eval.baseline import run_baseline
from eval.metrics import conflict_detection, parse_gold, requirement_scores

CASES = Path("test_data/eval")
OUT = Path("eval/results")


def run_case(case: Path) -> dict:
    record = (case / "record.txt").read_text(encoding="utf-8")
    bg_file = case / "background.txt"
    background = bg_file.read_text(encoding="utf-8") if bg_file.exists() else "（未提供）"
    docs = {p.name: p.read_text(encoding="utf-8") for p in sorted((case / "docs").glob("*"))} \
        if (case / "docs").exists() else {}

    t = time.time()
    plan = step0_plan(record, background)  # 評估時直接採用 AI 計畫，不人工修改
    res = run_steps_1_to_3(record, plan["record_type"], background, plan["plan"])
    res = run_steps_4_to_6(res, docs)
    pipeline_sec = round(time.time() - t, 1)

    t = time.time()
    base = run_baseline(record, docs)
    baseline_sec = round(time.time() - t, 1)
    return {"record_type": plan["record_type"], "pipeline": res, "baseline": base,
            "pipeline_sec": pipeline_sec, "baseline_sec": baseline_sec}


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
             "| 方法 | 需求召回率 | 需求準確率 | 衝突偵測率 | AI 列出 | 配對成功 | 標準答案 | 花費秒數 |",
             "|---|---|---|---|---|---|---|---|"]
    for key, label, sec in (("baseline", "單次提示", out["baseline_sec"]),
                            ("pipeline", "RAG＋Planning", out["pipeline_sec"])):
        s = sc[key]
        c = s["conflict"]
        conf = f"{c['detected']}/{c['n_gold']}" if c["n_gold"] else "—"
        lines.append(f"| {label} | {s['recall']:.0%} | {s['precision']:.0%} | {conf} | "
                     f"{s['n_ai']} | {s['matched']} | {s['n_gold']} | {sec} |")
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
        if cached and f.exists():
            out = json.loads(f.read_text(encoding="utf-8"))
        else:
            print(f"執行 {case.name} …（約 11 次 API 呼叫）")
            out = run_case(case)
            f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        sections.append(report(case.name, out, score(case, out)))
    md = "# 評估結果\n\n" + "\n\n".join(sections) + "\n"
    (OUT / "report.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
