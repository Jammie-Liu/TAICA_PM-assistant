"""專案需求整理助手 - Streamlit 介面。執行：streamlit run app.py"""
import streamlit as st

from core import storage
from core.agent import RECORD_TYPES, run_steps_1_to_3, step0_plan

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
        n_ok = sum(r["status"] == "已驗證" for r in reqs)
        st.markdown(f"### 需求清單（{len(reqs)} 條，已驗證 {n_ok}、待確認 {len(reqs) - n_ok}）")
        st.dataframe(
            [{"編號": r["id"], "描述": r.get("description", ""), "原文出處": r.get("quote", ""),
              "驗證狀態": ("✅ " if r["status"] == "已驗證" else "⚠️ ") + r["status"],
              "比對分數": r["match_score"], "使用者角色": r.get("user_role", ""),
              "目的": r.get("purpose", "")} for r in reqs],
            hide_index=True, width="stretch")

        if res["open_questions"]:
            st.markdown("### 下次會議要確認的事")
            for q in res["open_questions"]:
                st.markdown(f"- {q.get('question', '')}　<small>（原文：{q.get('quote', '')}）</small>",
                            unsafe_allow_html=True)
