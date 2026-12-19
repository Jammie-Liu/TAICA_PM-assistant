"""把上傳的檔案轉成純文字：txt / md / csv 直接讀，docx、pdf 先抽出文字。"""
import io


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp950"):  # cp950＝Windows 繁中（Big5），Excel 存的 csv 常用這個
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def read_upload(f) -> str:
    data = f.getvalue()
    ext = f.name.rsplit(".", 1)[-1].lower()
    if ext == "pdf":
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    if ext == "docx":
        from docx import Document
        doc = Document(io.BytesIO(data))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:  # 表格逐列轉成「欄｜欄」
            lines += [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        return "\n".join(lines)
    return _decode(data)
