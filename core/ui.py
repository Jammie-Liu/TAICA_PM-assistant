"""介面樣式與小元件：帳簿式的格線、紅筆批註式的衝突標記。

只負責「長相」，不含任何流程邏輯。所有使用者內容都先經過 html.escape，避免紀錄中的文字被當成 HTML。
"""
from html import escape

import streamlit as st

CSS = """
<style>
:root {
  --ink: #1D2620;          /* 正文墨色 */
  --ink-soft: #4A5750;     /* 次要文字（由墨色調淡，不用灰） */
  --ledger: #2E6A4E;       /* 帳簿綠：主要動作、目前位置 */
  --ledger-tint: #E3ECE6;  /* 帳簿綠淡底 */
  --rule: #CFD8D1;         /* 格線 */
  --rule-strong: #9FB2A6;
  --paper: #F7F8F5;
  --panel: #ECEFEA;
  --red-ink: #A3322A;      /* 紅筆：確定衝突 */
  --red-tint: #F6E7E4;
  --amber-ink: #8A5A12;    /* 鉛筆褐：可能衝突、待確認 */
  --amber-tint: #F5EDDD;
}
.stApp, .stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3,
.stApp button, .stApp input, .stApp textarea {
  font-family: "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", system-ui, sans-serif;
}
/* 圖示用的是字型，不能被上面的字體蓋掉，否則會顯示成英文字 */
[data-testid="stIconMaterial"], .stApp [data-testid="stIconMaterial"] {
  font-family: "Material Symbols Rounded" !important;
}
::selection { background: var(--ledger-tint); color: var(--ink); }
textarea, input { caret-color: var(--ledger); }
[data-testid="stDecoration"] { display: none; }
.block-container { padding-top: 2.2rem; max-width: 1180px; }

/* 標題：帳簿首頁的雙線 */
.masthead { border-bottom: 3px double var(--rule-strong); padding-bottom: .6rem; margin-bottom: 1.4rem; }
.masthead h1 { font-size: 1.55rem; font-weight: 700; letter-spacing: .02em; margin: 0; padding: 0; color: var(--ink); }
.masthead p { margin: .25rem 0 0; color: var(--ink-soft); font-size: .92rem; }

h3 { font-size: 1.12rem !important; font-weight: 700 !important; margin-top: 1.6rem !important; }

/* 按鈕：方正、像蓋章的按鍵 */
.stButton button, .stFormSubmitButton button, .stDownloadButton button {
  border-radius: 4px; font-weight: 600; letter-spacing: .02em;
  transition: background-color .18s ease-out, border-color .18s ease-out;
}
.stButton button:focus-visible, .stFormSubmitButton button:focus-visible {
  outline: 2px solid var(--ledger); outline-offset: 2px;
}

/* 分頁：帳簿的索引標籤 */
.stTabs [data-baseweb="tab-list"] { gap: 1.6rem; border-bottom: 1px solid var(--rule); }
.stTabs [data-baseweb="tab"] { font-weight: 600; color: var(--ink-soft); padding: .4rem 0; }
.stTabs [aria-selected="true"] { color: var(--ledger); }

/* 提示框改成帳簿的邊註 */
[data-testid="stAlert"] { border-radius: 4px; border: 1px solid var(--rule); }

/* 側邊欄 */
[data-testid="stSidebar"] { border-right: 1px solid var(--rule); }
[data-testid="stSidebar"] h2 { font-size: 1rem; letter-spacing: .04em; }

/* 進度列：三欄帳簿表頭 */
.stages { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid var(--rule-strong); border-radius: 4px; margin: .2rem 0 1.4rem; background: #fff; }
.stage { padding: .65rem .9rem; border-left: 1px solid var(--rule); color: var(--ink-soft); font-size: .9rem; }
.stage:first-child { border-left: none; }
.stage b { display: block; font-size: .98rem; color: var(--ink-soft); }
.stage.now { background: var(--ledger-tint); }
.stage.now b { color: var(--ledger); }
.stage.done b { color: var(--ink); }
.stage .state { font-size: .8rem; }

/* 合計列：帳簿的小計 */
.totals { display: flex; flex-wrap: wrap; border-top: 1px solid var(--rule-strong); border-bottom: 3px double var(--rule-strong); margin: .4rem 0 1.2rem; background: #fff; }
.totals div { flex: 1 1 8rem; padding: .55rem .9rem; border-left: 1px solid var(--rule); }
.totals div:first-child { border-left: none; }
.totals span { display: block; font-size: .8rem; color: var(--ink-soft); }
.totals strong { font-size: 1.15rem; font-variant-numeric: tabular-nums; }
.totals .red strong { color: var(--red-ink); }

/* 條目：一行一筆，用格線分隔（衝突、追問共用） */
.entries { border-top: 1px solid var(--rule-strong); }
.entry { display: grid; grid-template-columns: 8.5rem 1fr; gap: .2rem 1rem; padding: .8rem .2rem; border-bottom: 1px solid var(--rule); }
.entry .id { font-weight: 700; font-variant-numeric: tabular-nums; color: var(--ink); }
.entry .body { color: var(--ink); line-height: 1.6; max-width: 72ch; }
.entry .ref { margin-top: .35rem; color: var(--ink-soft); font-size: .9rem; }
.entry .ref q { quotes: "「" "」"; }
.stamp { display: inline-block; white-space: nowrap; margin-top: .3rem; padding: 0 .45rem; border: 1.5px solid currentColor; border-radius: 3px; font-size: .78rem; font-weight: 700; letter-spacing: .08em; }
.stamp.sure { color: var(--red-ink); background: var(--red-tint); }
.stamp.maybe { color: var(--amber-ink); background: var(--amber-tint); }
.stamp.plain { color: var(--ink-soft); }
.empty { color: var(--ink-soft); padding: .8rem .2rem; border-bottom: 1px solid var(--rule); }
.lead { font-size: 1.02rem; line-height: 1.7; max-width: 72ch; margin: .2rem 0 .8rem; }
.lead b { color: var(--red-ink); }
.note { border: 1px solid var(--rule); background: #fff; border-radius: 4px; padding: .7rem .9rem; color: var(--ink); max-width: 72ch; line-height: 1.6; }
.note span { color: var(--ink-soft); }
@media (max-width: 640px) {
  .entry { grid-template-columns: 1fr; }
  .stages { grid-template-columns: 1fr; }
  .stage { border-left: none; border-top: 1px solid var(--rule); }
  .stage:first-child { border-top: none; }
}
</style>
"""


def apply_style():
    st.markdown(CSS, unsafe_allow_html=True)


def masthead(title: str, subtitle: str):
    st.markdown(f'<div class="masthead"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
                unsafe_allow_html=True)


def stages(current: int, done: int):
    """三階段進度：current＝目前在第幾階段（1–3），done＝已完成幾個階段。"""
    names = [("擬定計畫", "判斷紀錄類型，確認處理方式"),
             ("整理需求", "切段、抽出需求、核對原文出處"),
             ("比對與檢查", "比對既有文件、分類、找出缺口")]
    cells = []
    for i, (name, desc) in enumerate(names, 1):
        cls = "done" if i <= done else ("now" if i == current else "")
        state = "已完成" if i <= done else ("進行中" if i == current else desc)
        cells.append(f'<div class="stage {cls}"><b>{i}　{name}</b><span class="state">{state}</span></div>')
    st.markdown(f'<div class="stages">{"".join(cells)}</div>', unsafe_allow_html=True)


def totals(items: list[tuple[str, object, bool]]):
    """合計列：(標籤, 數字, 是否用紅筆)"""
    cells = "".join(f'<div class="{"red" if red else ""}"><span>{escape(label)}</span>'
                    f'<strong>{escape(str(value))}</strong></div>' for label, value, red in items)
    st.markdown(f'<div class="totals">{cells}</div>', unsafe_allow_html=True)


def entries(rows: list[dict]):
    """條目列表。每筆：id、body、stamp（文字）、stamp_cls（sure/maybe/plain）、refs（[(標籤, 內容)]）"""
    if not rows:
        st.markdown('<div class="entries"><div class="empty">沒有項目。</div></div>', unsafe_allow_html=True)
        return
    out = []
    for r in rows:
        stamp = (f'<span class="stamp {r.get("stamp_cls", "plain")}">{escape(r["stamp"])}</span>'
                 if r.get("stamp") else "")
        refs = "".join(f'<div class="ref">{escape(k)}：<q>{escape(v)}</q></div>' if q else
                       f'<div class="ref">{escape(k)}：{escape(v)}</div>'
                       for k, v, q in r.get("refs", []) if v)
        out.append(f'<div class="entry"><div class="id">{escape(r.get("id", ""))}<br>{stamp}</div>'
                   f'<div class="body">{escape(r["body"])}{refs}</div></div>')
    st.markdown(f'<div class="entries">{"".join(out)}</div>', unsafe_allow_html=True)


def note(label: str, text: str):
    st.markdown(f'<div class="note"><span>{escape(label)}</span>　{escape(text)}</div>',
                unsafe_allow_html=True)


def lead(html_text: str):
    """一句結論（呼叫端負責 escape 內容）。"""
    st.markdown(f'<p class="lead">{html_text}</p>', unsafe_allow_html=True)
