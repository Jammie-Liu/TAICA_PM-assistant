"""專案資料存在 data/projects/<專案名稱>/ 底下的 JSON 與文字檔。"""
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data" / "projects"


def _safe(name: str) -> str:
    return re.sub(r"[^\w\-\u4e00-\u9fff]", "_", name.strip()) or "project"


def list_projects() -> list[str]:
    ROOT.mkdir(parents=True, exist_ok=True)
    return sorted(p.name for p in ROOT.iterdir() if (p / "project.json").exists())


def _path(name: str) -> Path:
    return ROOT / _safe(name)


def create_project(name: str, product: str, users: str, notes: str) -> str:
    d = _path(name)
    (d / "docs").mkdir(parents=True, exist_ok=True)
    save_background(name, product, users, notes)
    return d.name


def load_project(name: str) -> dict:
    return json.loads((_path(name) / "project.json").read_text(encoding="utf-8"))


def save_background(name: str, product: str, users: str, notes: str) -> None:
    d = _path(name)
    d.mkdir(parents=True, exist_ok=True)
    data = {"name": name, "product": product, "users": users, "notes": notes,
            "updated": datetime.now().strftime("%Y-%m-%d %H:%M")}
    (d / "project.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def save_doc(name: str, filename: str, text: str) -> None:
    (_path(name) / "docs" / _safe(filename)).write_text(text, encoding="utf-8")


def list_docs(name: str) -> dict[str, str]:
    d = _path(name) / "docs"
    if not d.exists():
        return {}
    return {p.name: p.read_text(encoding="utf-8") for p in sorted(d.iterdir())}


def background_text(p: dict) -> str:
    return f"產品：{p['product']}\n主要使用者：{p['users']}\n其他補充：{p['notes'] or '（無）'}"


def delete_project(name: str) -> None:
    import shutil
    shutil.rmtree(_path(name), ignore_errors=True)
