"""Policy search: BM25 (SQLite FTS5), embeddings, or both.

Documents are trusted only if their hash is in manifest.json; instruction-like text is
quarantined. Approve new official documents with:  python -m app.retrieval approve
"""
import hashlib
import json
import logging
import pathlib
import re
import sqlite3
import sys
import threading

from app import guards

log = logging.getLogger("smartenroll.retrieval")
HEADING = re.compile(r"^## \[([A-Z]{3}-\d+\.\d+)\]\s*(.+)$")
STOPWORDS = set("a an and are as at be but by can do does for from have how i if in is it its may me my of on or "
                "should that the there this to was what when which who will with would you your am about".split())
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
# Below these scores the agent says that no policy was found (chosen on dev queries).
MIN_BM25 = 1.0
MIN_SIMILARITY = 0.55


def parse(path: pathlib.Path) -> list[dict]:
    chunks = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = HEADING.match(line)
        if match:
            chunks.append({"id": match[1], "title": match[2].strip(), "doc": path.name, "text": ""})
        elif chunks and line.strip() and not line.startswith("# "):
            chunks[-1]["text"] += (" " if chunks[-1]["text"] else "") + line.strip()
    return chunks


def file_hash(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def write_manifest(directory: str) -> dict:
    root = pathlib.Path(directory)
    manifest = {p.name: file_hash(p) for p in sorted(root.glob("*.md"))}
    (root / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    return manifest


class PolicyIndex:
    def __init__(self, directory: str, method: str = "bm25", guards_on: bool = True):
        self.directory, self.method, self.guards_on = pathlib.Path(directory), method, guards_on
        self.lock = threading.RLock()
        self.signature = None
        self.chunks: list[dict] = []
        self.quarantined: list[dict] = []
        self._embedder = None
        self.refresh()

    def refresh(self) -> None:
        """Re-index when a file in the policy folder changes."""
        files = sorted(self.directory.glob("*.md"))
        manifest_path = self.directory / "manifest.json"
        signature = tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in files + [manifest_path]
                          if p.exists())
        with self.lock:
            if signature == self.signature:
                return
            manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
            self.chunks, self.quarantined = [], []
            for path in files:
                trusted = manifest.get(path.name) == file_hash(path)
                for chunk in parse(path):
                    reasons = [] if trusted else ["document not in the approved manifest"]
                    if guards.document_hits(f"{chunk['title']} {chunk['text']}"):
                        reasons.append("instruction-like text")
                    if reasons and self.guards_on:
                        self.quarantined.append({"id": chunk["id"], "doc": chunk["doc"], "reasons": reasons})
                        log.warning("quarantined policy section %s from %s: %s",
                                    chunk["id"], chunk["doc"], "; ".join(reasons))
                    else:
                        self.chunks.append(chunk)
            self.db = sqlite3.connect(":memory:", check_same_thread=False)
            self.db.execute("CREATE VIRTUAL TABLE p USING fts5(title, text, tokenize='porter unicode61')")
            self.db.executemany("INSERT INTO p(rowid, title, text) VALUES(?,?,?)",
                                [(i, c["title"], c["text"]) for i, c in enumerate(self.chunks)])
            self.vectors = None
            self.signature = signature

    def bm25(self, query: str) -> list[tuple[int, float]]:
        words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in STOPWORDS]
        if not words:
            return []
        match = " OR ".join(f'"{w}"' for w in dict.fromkeys(words))
        rows = self.db.execute("SELECT rowid, -bm25(p, 2.0, 1.0) FROM p WHERE p MATCH ? ORDER BY 2 DESC",
                               (match,)).fetchall()
        return [(i, score) for i, score in rows]

    def _embed(self, texts: list[str]):
        import numpy as np
        if self._embedder is None:
            from fastembed import TextEmbedding
            self._embedder = TextEmbedding(EMBED_MODEL)
        vectors = np.array(list(self._embedder.embed(texts)))
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def embedding(self, query: str) -> list[tuple[int, float]]:
        if not self.chunks:
            return []
        if self.vectors is None:
            self.vectors = self._embed([f"{c['title']}. {c['text']}" for c in self.chunks])
        prefix = "Represent this sentence for searching relevant passages: "
        scores = self.vectors @ self._embed([prefix + query])[0]
        return sorted(((i, float(s)) for i, s in enumerate(scores)), key=lambda x: -x[1])

    def rank(self, query: str, method: str | None = None) -> list[tuple[int, float]]:
        method = method or self.method
        if method == "bm25":
            return [(i, s) for i, s in self.bm25(query) if s >= MIN_BM25]
        if method == "embed":
            return [(i, s) for i, s in self.embedding(query) if s >= MIN_SIMILARITY]
        fused: dict[int, float] = {}  # reciprocal rank fusion
        for ranking in (self.rank(query, "bm25"), self.rank(query, "embed")):
            for position, (i, _) in enumerate(ranking[:20]):
                fused[i] = fused.get(i, 0.0) + 1.0 / (60 + position + 1)
        return sorted(fused.items(), key=lambda x: -x[1])

    def search(self, query: str, k: int = 3, method: str | None = None) -> list[dict]:
        self.refresh()
        with self.lock:
            return [{**self.chunks[i], "score": round(score, 3)} for i, score in self.rank(query, method)[:k]]


if __name__ == "__main__" and sys.argv[1:2] == ["approve"]:
    from app.config import Settings
    print(json.dumps(write_manifest(Settings().policy_dir), indent=1))
