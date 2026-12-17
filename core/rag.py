"""RAG 知識層：文件切段 → Embedding（本機多語模型）→ Chroma 向量庫 → 查詢。"""
import re
from functools import lru_cache
from pathlib import Path

import chromadb

EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
METHOD_DIR = Path(__file__).resolve().parent.parent / "knowledge"


@lru_cache(maxsize=1)
def _embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(EMBED_MODEL)


def embed(texts: list[str]) -> list[list[float]]:
    return _embedder().encode(texts, normalize_embeddings=True).tolist()


def chunk_document(name: str, text: str) -> list[dict]:
    """依行切段，每段前面加上所在的標題（例如「[待確認]」），讓比對時知道這段的狀態。
    表格的每一列、條列的每一項各成一段；太短的行（分隔線等）略過。"""
    chunks, heading = [], ""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            heading = s.lstrip("#").strip()
            continue
        if re.fullmatch(r"[|\-:\s]*", s) or s.startswith("| 編號") or s.startswith(">"):
            continue
        s = s.strip("|-*• ").replace(" | ", "｜")
        if len(s) < 6:
            continue
        prefix = f"[{heading}] " if heading else ""
        chunks.append({"text": prefix + s, "source": name})
    return chunks


class KnowledgeBase:
    """記憶體內的 Chroma 集合：每次執行時用目前的文件重建，文件改了就不會查到舊內容。"""

    def __init__(self, name: str, docs: dict[str, str]):
        self.chunks = [c for fname, text in docs.items() for c in chunk_document(fname, text)]
        self.col = chromadb.EphemeralClient().get_or_create_collection(
            name, metadata={"hnsw:space": "cosine"})
        if self.chunks:
            self.col.add(ids=[str(i) for i in range(len(self.chunks))],
                         documents=[c["text"] for c in self.chunks],
                         embeddings=embed([c["text"] for c in self.chunks]),
                         metadatas=[{"source": c["source"]} for c in self.chunks])

    def search(self, query: str, k: int = 3, min_sim: float = 0.0) -> list[dict]:
        """回傳最相似的前 k 段，相似度低於 min_sim 的不要（相似度 = 1 - cosine 距離）。"""
        if not self.chunks:
            return []
        r = self.col.query(query_embeddings=embed([query]), n_results=min(k, len(self.chunks)))
        hits = []
        for doc, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
            sim = round(1 - dist, 3)
            if sim >= min_sim:
                hits.append({"text": doc, "source": meta["source"], "sim": sim})
        return hits


def method_kb() -> KnowledgeBase:
    docs = {p.name: p.read_text(encoding="utf-8") for p in sorted(METHOD_DIR.glob("*.md"))}
    return KnowledgeBase("method", docs)
