"""專案需求整理助手 - Streamlit 介面。執行：streamlit run app.py"""
import streamlit as st

from core import storage
from core.agent import RECORD_TYPES, run_steps_1_to_3, step0_plan
from core.analysis import run_steps_4_to_6

st.set_page_config(page_title="專案需求整理助手", page_icon="📋", layout="wide")
st.title("📋 專案需求整理助手")


def read_upload(f) -> str:
    return f.read().decode("utf-8", errors="ignore")


# ---------- 側邊欄：選擇或建立專案 ----------
with st.sidebar:
    st.header("專案")
    projects = storage.list_projects()
    choice = st.selectbox("選擇專案", ["➕ 建立新專案"] + projects)

if choice == "➕ 建立新專案":
    st.subheader("建立新專案")
    with st.form("new_project"):
        name = st.text_input("專案名稱", placeholder="例：校園二手書平台")
        product = st.text_area("產品是什麼", placeholder="例：讓大學生買賣二手教科書的網站")
        users = st.text_area("主要使用者是誰", placeholder="例：買家（大學生）、賣家（畢業生）、管理員")
        notes = st.text_area("其他補充（選填）", placeholder="例：只做校內交易、第一版不做金流")
        if st.form_submit_button("建立專案", type="primary"):
            if not (name and product and users):
                st.error("請填寫專案名稱、產品、主要使用者")
            else:
                storage.create_project(name, product, users, notes)
                st.success("已建立，請從左側選擇專案")
                st.rerun()
    st.stop()

project = storage.load_project(choice)
tab_bg, tab_docs, tab_run = st.tabs(["① 專案背景", "② 專案既有文件", "③ 整理紀錄"])

# ---------- ① 專案背景（可手動編輯） ----------
with tab_bg:
    st.caption(f"最後更新：{project['updated']}　｜　開會改方向時，請記得回來更新")
    with st.form("edit_bg"):
        product = st.text_area("產品是什麼", project["product"])
        users = st.text_area("主要使用者是誰", project["users"])
        notes = st.text_area("其他補充", project["notes"])
        if st.form_submit_button("儲存背景"):
            storage.save_background(choice, product, users, notes)
            st.success("已儲存")
            st.rerun()

# ---------- ② 專案既有文件 ----------
with tab_docs:
    st.caption("舊需求清單、名詞定義、業務規則（txt / md）")
    files = st.file_uploader("上傳文件", type=["txt", "md"], accept_multiple_files=True)
    if files and st.button("儲存文件"):
        for f in files:
            storage.save_doc(choice, f.name, read_upload(f))
        st.success(f"已儲存 {len(files)} 份文件")
    docs = storage.list_docs(choice)
    for fname, text in docs.items():
        with st.expander(f"📄 {fname}"):
            st.text(text[:2000])

# ---------- ③ 整理紀錄 ----------
with tab_run:
    up = st.file_uploader("上傳紀錄（txt / md）", type=["txt", "md"], key="record_file")
    pasted = st.text_area("或直接貼上紀錄", height=200)
    record = read_upload(up) if up else pasted

    if st.button("Step 0：判斷類型並擬定計畫", type="primary", disabled=not record.strip()):
        with st.spinner("AI 正在閱讀紀錄…"):
            try:
                st.session_state.step0 = step0_plan(record, storage.background_text(project))
                st.session_state.record = record
                st.session_state.plan_confirmed = False
            except RuntimeError as e:
                st.error(str(e))

    s0 = st.session_state.get("step0")
    if s0:
        st.markdown("### 執行計畫（請確認或修改）")
        st.info(f"**判斷依據：** {s0.get('reason', '')}")
        types = list(RECORD_TYPES)
        rtype = st.radio("紀錄類型", types, index=types.index(s0["record_type"]),
                         format_func=RECORD_TYPES.get, horizontal=True)
        plan_text = st.text_area("計畫步驟（可直接修改，一行一步）",
                                 "\n".join(s0["plan"]), height=180)
        if st.button("✅ 確認計畫"):
            st.session_state.confirmed = {
                "record_type": rtype,
                "plan": [line for line in plan_text.splitlines() if line.strip()],
            }
            st.session_state.plan_confirmed = True

    if st.session_state.get("plan_confirmed"):
        c = st.session_state.confirmed
        st.success(f"計畫已確認：{RECORD_TYPES[c['record_type']]}路線，共 {len(c['plan'])} 步")
        if st.button("Step 1–3：切段 → 抽需求 → 驗證出處", type="primary"):
            with st.spinner("AI 正在整理紀錄…（長紀錄會分段處理，請稍候）"):
                st.session_state.result = run_steps_1_to_3(
                    st.session_state.record, c["record_type"],
                    storage.background_text(project), c["plan"])

    res = st.session_state.get("result")
    if res and st.session_state.get("plan_confirmed"):
        for err in res["errors"]:
            st.warning(err)

        with st.expander(f"Step 1：議題重點（{len(res['segments'])} 個議題）"):
            for seg in res["segments"]:
                st.markdown(f"**{seg.get('topic', '')}**")
                for pt in seg.get("points", []):
                    st.markdown(f"- {pt}")

        reqs = res["requirements"]
        analyzed = "gap_report" in res
        if not analyzed and st.button("Step 4–6：比對既有文件 → 分類 → 缺口檢查", type="primary"):
            if not storage.list_docs(choice):
                st.info("尚未上傳專案既有文件，所有需求都會標為「新增」")
            with st.spinner("比對既有文件與方法知識庫中…（第一次會下載 embedding 模型，約需 1 分鐘）"):
                res = run_steps_4_to_6(res, storage.list_docs(choice))
                st.session_state.result = res
            st.rerun()

        n_ok = sum(r["status"] == "已驗證" for r in reqs)
        st.markdown(f"### 📋 需求清單（{len(reqs)} 條，已驗證 {n_ok}、待確認 {len(reqs) - n_ok}）")
        rel_icon = {"新增": "🆕 新增", "重複": "🔁 重複", "衝突": "🔴 衝突"}
        rows = []
        for r in reqs:
            row = {"編號": r["id"], "描述": r.get("description", "")}
            if analyzed:
                rel = rel_icon.get(r["relation"], r["relation"])
                row["類型"] = r.get("type", "")
                row["與既有文件"] = f"{rel}（{r['level']}）" if r.get("level") else rel
            row.update({"原文出處": r.get("quote", ""),
                        "驗證狀態": ("✅ " if r["status"] == "已驗證" else "⚠️ ") + r["status"],
                        "使用者角色": r.get("user_role", ""), "目的": r.get("purpose", "")})
            if analyzed:
                row["缺口"] = "、".join(x for x in (r.get("gap", ""), "描述模糊" if r.get("vague") else "") if x)
            rows.append(row)
        st.dataframe(rows, hide_index=True, width="stretch")

        if analyzed:
            conflicts = [r for r in reqs if r["relation"] == "衝突"]
            dups = [r for r in reqs if r["relation"] == "重複"]
            st.markdown(f"### ⚠️ 衝突提醒（{len(conflicts)} 條）")
            if not conflicts:
                st.caption("沒有發現與既有文件衝突的需求")
            for r in sorted(conflicts, key=lambda x: x["level"] != "確定"):
                box = st.error if r["level"] == "確定" else st.warning
                box(f"**{r['id']}「{r['description']}」與既有文件衝突（{r['level']}）**\n\n"
                    f"依據片段：{r['ref']}\n\n說明：{r['reason']}")
            if dups:
                with st.expander(f"🔁 與既有文件重複（{len(dups)} 條）"):
                    for r in dups:
                        st.markdown(f"- **{r['id']}** {r['description']}　←　{r['ref']}")

            g = res["gap_report"]
            st.markdown("### 👤 使用者觀點缺口報告")
            c1, c2, c3 = st.columns(3)
            c1.metric("功能需求", g["n_func"])
            c2.metric("未說明服務的使用者", g["n_no_role"])
            c3.metric("未說明要解決的問題", g["n_no_purpose"])
            st.caption(f"{g['n_func']} 項功能中，有 {g['n_no_role']} 項未說明服務的使用者、"
                       f"{g['n_no_purpose']} 項未說明要解決的問題")

        st.markdown("### ❓ 下次追問清單")
        st.markdown("**沒有結論的討論**")
        for q in res["open_questions"] or [{"question": "（無）", "quote": ""}]:
            quote = f"　<small>（原文：{q['quote']}）</small>" if q.get("quote") else ""
            st.markdown(f"- {q.get('question', '')}{quote}", unsafe_allow_html=True)
        if analyzed:
            g = res["gap_report"]
            st.markdown("**模糊、無法驗收的需求**")
            for q in g["vague"] or [{"id": "", "question": "（無）"}]:
                st.markdown(f"- {q.get('id', '')} {q.get('question', '')}")
            st.markdown("**缺少使用者觀點的需求**")
            for q in g["gap_questions"] or [{"id": "", "question": "（無）"}]:
                st.markdown(f"- {q.get('id', '')} {q.get('question', '')}")
