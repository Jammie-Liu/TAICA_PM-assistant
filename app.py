"""專案需求整理助手 - Streamlit 介面。執行：streamlit run app.py"""
import streamlit as st

from core import storage, ui
from core.readers import read_upload
from core.agent import RECORD_TYPES, run_steps_1_to_3, step0_plan
from core.analysis import run_steps_4_to_6

NEW_PROJECT = "建立新專案…"

st.set_page_config(page_title="專案需求整理助手", layout="wide")
ui.apply_style()
ui.masthead("專案需求整理助手", "把會議紀錄整理成有出處的需求清單，並找出衝突與該追問的事")


# ---------- 側邊欄：選擇或建立專案 ----------
with st.sidebar:
    st.header("專案")
    projects = storage.list_projects()
    if "goto" in st.session_state:  # 建立或刪除專案後，直接切到指定的專案
        st.session_state.project_choice = st.session_state.pop("goto")
    choice = st.selectbox("選擇專案", [NEW_PROJECT] + projects, key="project_choice")
    st.caption("每個專案各自保存背景與既有文件。")
    if choice != NEW_PROJECT:
        with st.popover("刪除專案"):
            st.write(f"確定要刪除「{choice}」嗎？專案背景和既有文件會一起刪除，無法復原。")
            if st.button("確定刪除", type="primary"):
                storage.delete_project(choice)
                for k in ("step0", "plan_confirmed", "confirmed", "result", "record"):
                    st.session_state.pop(k, None)
                st.session_state.goto = NEW_PROJECT
                st.rerun()

if choice == NEW_PROJECT:
    st.subheader("建立新專案")
    st.caption("背景會幫 AI 補上紀錄裡省略的主詞，也用來判斷哪些功能沒說明服務對象。")
    with st.form("new_project"):
        name = st.text_input("專案名稱", placeholder="例：校園二手書平台")
        product = st.text_area("產品是什麼", placeholder="例：讓大學生買賣二手教科書的網站")
        users = st.text_area("主要使用者是誰", placeholder="例：買家（大學生）、賣家（畢業生）、管理員")
        notes = st.text_area("其他補充（選填）", placeholder="例：只做校內交易、第一版不做金流")
        if st.form_submit_button("建立專案", type="primary"):
            if not (name and product and users):
                st.error("還缺欄位：專案名稱、產品是什麼、主要使用者是誰都要填。")
            else:
                st.session_state.goto = storage.create_project(name, product, users, notes)
                st.rerun()
    st.stop()

project = storage.load_project(choice)
tab_bg, tab_docs, tab_run = st.tabs(["專案背景", "既有文件", "整理紀錄"])

# ---------- 專案背景（可手動編輯） ----------
with tab_bg:
    st.caption(f"最後更新：{project['updated']}。開會改了方向，記得回來更新，否則新決議會被誤判成衝突。")
    with st.form("edit_bg"):
        product = st.text_area("產品是什麼", project["product"])
        users = st.text_area("主要使用者是誰", project["users"])
        notes = st.text_area("其他補充", project["notes"])
        if st.form_submit_button("儲存背景"):
            storage.save_background(choice, product, users, notes)
            st.success("背景已儲存。")
            st.rerun()

# ---------- 既有文件 ----------
with tab_docs:
    st.caption("舊需求清單、名詞定義、業務規則（txt / md / csv / docx / pdf）。新需求會跟這些文件比對，找出重複與衝突。")
    files = st.file_uploader("上傳文件", type=["txt", "md", "csv", "docx", "pdf"], accept_multiple_files=True)
    if files and st.button("儲存文件"):
        saved = 0
        for f in files:
            text = read_upload(f)
            if text.strip():
                storage.save_doc(choice, f.name, text)
                saved += 1
            else:
                st.warning(f"「{f.name}」讀不到文字（可能是掃描成圖片的 PDF），沒有儲存。")
        if saved:
            st.success(f"已儲存 {saved} 份文件。")
    docs = storage.list_docs(choice)
    if not docs:
        st.markdown('<div class="entries"><div class="empty">還沒有文件。沒有文件時，所有需求都會標為「新增」。'
                    '</div></div>', unsafe_allow_html=True)
    for fname, text in docs.items():
        with st.expander(fname):
            st.text(text[:2000])

# ---------- 整理紀錄 ----------
with tab_run:
    s0 = st.session_state.get("step0")
    confirmed = st.session_state.get("plan_confirmed")
    res = st.session_state.get("result") if confirmed else None
    analyzed = bool(res and "gap_report" in res)
    done = 3 if analyzed else 2 if res else 1 if confirmed else 0
    ui.stages(current=min(done + 1, 3), done=done)

    up = st.file_uploader("上傳紀錄（txt / md / csv / docx / pdf）", type=["txt", "md", "csv", "docx", "pdf"], key="record_file")
    pasted = st.text_area("或直接貼上紀錄", height=200,
                          placeholder="貼上需求會議、利害關係人訪談或使用者訪談的紀錄")
    record = read_upload(up) if up else pasted
    if up and not record.strip():
        st.warning(f"「{up.name}」讀不到文字（可能是掃描成圖片的 PDF），請改用複製貼上。")

    if st.button("擬定整理計畫", type="primary", disabled=not record.strip()):
        plan = None
        with st.spinner("正在閱讀紀錄、判斷類型…"):
            try:
                plan = step0_plan(record, storage.background_text(project))
            except RuntimeError as e:
                st.error(str(e))
        if plan:
            st.session_state.step0 = plan
            st.session_state.record = record
            st.session_state.plan_confirmed = False
            st.rerun()

    if s0:
        st.markdown("### 整理計畫")
        st.caption("AI 先說明打算怎麼處理這份紀錄。看過、需要時修改，確認後才開始整理。")
        ui.note("判斷依據", s0.get("reason", ""))
        types = list(RECORD_TYPES)
        rtype = st.radio("紀錄類型", types, index=types.index(s0["record_type"]),
                         format_func=RECORD_TYPES.get, horizontal=True)
        plan_text = st.text_area("計畫步驟（可直接修改，一行一步）",
                                 "\n".join(s0["plan"]), height=170)
        if st.button("確認計畫"):
            st.session_state.confirmed = {
                "record_type": rtype,
                "plan": [line for line in plan_text.splitlines() if line.strip()],
            }
            st.session_state.plan_confirmed = True
            st.rerun()

    if confirmed:
        c = st.session_state.confirmed
        st.success(f"計畫已確認：{RECORD_TYPES[c['record_type']]}，共 {len(c['plan'])} 步。")
        if st.button("整理需求", type="primary"):
            with st.spinner("切段、抽出需求、核對原文出處中…（長紀錄會分段處理）"):
                st.session_state.result = run_steps_1_to_3(
                    st.session_state.record, c["record_type"],
                    storage.background_text(project), c["plan"])
            st.rerun()

    if res:
        for err in res["errors"]:
            st.warning(err)

        reqs = res["requirements"]
        if not analyzed and st.button("比對既有文件並檢查缺口", type="primary"):
            if not storage.list_docs(choice):
                st.info("這個專案還沒有既有文件，所有需求都會標為「新增」。")
            with st.spinner("比對既有文件與方法知識庫中…（第一次會下載 embedding 模型，約 1 分鐘）"):
                st.session_state.result = run_steps_4_to_6(res, storage.list_docs(choice))
            st.rerun()

        n_ok = sum(r["status"] == "已驗證" for r in reqs)
        conflicts = [r for r in reqs if r.get("relation") == "衝突"]
        dups = [r for r in reqs if r.get("relation") == "重複"]
        g = res.get("gap_report", {})
        questions = res["open_questions"] + g.get("vague", []) + g.get("gap_questions", [])

        st.markdown("### 整理結果")
        cells = [("需求", f"{len(reqs)} 條", False),
                 ("找得到原文", f"{n_ok} 條", False),
                 ("待確認出處", f"{len(reqs) - n_ok} 條", len(reqs) - n_ok > 0)]
        if analyzed:
            n_sure = sum(r["level"] == "確定" for r in conflicts)
            cells += [("衝突", f"{len(conflicts)} 條", n_sure > 0),
                      ("重複", f"{len(dups)} 條", False),
                      ("下次追問", f"{len(questions)} 題", False)]
        ui.totals(cells)

        labels = ["需求清單"]
        if analyzed:
            labels += [f"衝突（{len(conflicts)}）", "使用者觀點缺口"]
        labels.append(f"下次追問（{len(questions)}）")
        tabs = dict(zip(labels, st.tabs(labels)))

        with tabs["需求清單"]:
            rows = []
            for r in reqs:
                row = {"編號": r["id"], "描述": r.get("description", "")}
                if analyzed:
                    row["類型"] = r.get("type", "")
                    row["與既有文件"] = r["relation"] + (f"（{r['level']}）" if r.get("level") else "")
                row.update({"原文出處": r.get("quote", ""),
                            "出處核對": "找得到原文" if r["status"] == "已驗證" else "推論，待確認",
                            "使用者角色": r.get("user_role", ""), "目的": r.get("purpose", "")})
                if analyzed:
                    row["缺口"] = "、".join(x for x in (r.get("gap", ""),
                                                       "描述模糊" if r.get("vague") else "") if x)
                rows.append(row)
            st.dataframe(rows, hide_index=True, width="stretch",
                         column_config={"編號": st.column_config.TextColumn(width="small"),
                                        "描述": st.column_config.TextColumn(width="large"),
                                        "原文出處": st.column_config.TextColumn(width="large")})
            st.caption("「推論，待確認」＝AI 給的引用在原紀錄裡找不到，可能是 AI 自己補的，請回頭核對。")

        if analyzed:
            with tabs[f"衝突（{len(conflicts)}）"]:
                st.caption("確定＝與已決定的需求矛盾；可能＝與還沒定案的內容矛盾，或需要推論才成立。")
                ui.entries([{"id": r["id"], "stamp": r["level"],
                             "stamp_cls": "sure" if r["level"] == "確定" else "maybe",
                             "body": r["description"],
                             "refs": [("依據", r["ref"], True), ("說明", r["reason"], False)]}
                            for r in sorted(conflicts, key=lambda x: x["level"] != "確定")])
                if dups:
                    st.markdown("### 與既有文件重複")
                    ui.entries([{"id": r["id"], "stamp": "重複", "stamp_cls": "plain",
                                 "body": r["description"], "refs": [("既有", r["ref"], True)]}
                                for r in dups])

            with tabs["使用者觀點缺口"]:
                ui.lead(f"{g['n_func']} 項功能中，有 <b>{g['n_no_role']}</b> 項沒說明服務的使用者、"
                        f"<b>{g['n_no_purpose']}</b> 項沒說明要解決的問題。")
                ui.entries([{"id": r["id"], "stamp": r["gap"], "stamp_cls": "maybe",
                             "body": r["description"]} for r in reqs if r.get("gap")])

        with tabs[f"下次追問（{len(questions)}）"]:
            st.markdown("### 沒有結論的討論")
            ui.entries([{"id": "", "body": q.get("question", ""),
                         "refs": [("原文", q.get("quote", ""), True)]} for q in res["open_questions"]])
            if analyzed:
                st.markdown("### 描述模糊、無法驗收")
                ui.entries([{"id": q.get("id", ""), "body": q.get("question", "")} for q in g["vague"]])
                st.markdown("### 缺少使用者觀點")
                ui.entries([{"id": q.get("id", ""), "body": q.get("question", "")}
                            for q in g["gap_questions"]])
