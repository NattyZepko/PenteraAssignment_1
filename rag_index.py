import os
from dotenv import load_dotenv
import json
from typing import List, Tuple
from pathlib import Path

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.vectorstores import FAISS

import re # Simple code-aware chunking: function/class-level by regex fallback to windowed

load_dotenv()
HTTPX_ROOT = os.environ.get("HTTPX_ROOT", r"D:\\Repos\\httpx") # path to local httpx clone, adjust as needed
INDEX_DIR = os.environ.get("INDEX_DIR", "./index")  # directory to store FAISS index and metadata
INDEX_PATH = Path(INDEX_DIR) / "faiss_index" # path to FAISS index
META_PATH = Path(INDEX_DIR) / "meta.jsonl" # path to metadata file


def list_py_files(root: str) -> List[Path]:
    # Prefer source over tests: skip any path segment named 'tests'
    files: List[Path] = []
    for dp, dn, filenames in os.walk(root):
        # Skip test directories entirely because who needs test code in answers amIrite???
        parts = Path(dp).parts
        if any(p.lower() == "tests" for p in parts):
            continue
        for f in filenames:
            if f.endswith(".py"):
                files.append(Path(dp) / f)
    return files


def chunk_file(path: Path) -> List[Tuple[str, dict]]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    chunks: List[Tuple[str, dict]] = []

    # regex splits for classes and defs
    boundaries = [0]
    for i, line in enumerate(lines):
        if re.match(r"^\s*class\s+\w+", line) or re.match(r"^\s*(async\s+)?def\s+\w+", line):
            boundaries.append(i)
    boundaries.append(len(lines))

    for b1, b2 in zip(boundaries, boundaries[1:]):
        window = lines[b1:b2]
        if not window:
            continue
        start = b1 + 1
        end = b2
        content = "\n".join(window)
        header = next((l for l in window if re.match(r"^\s*class\s+\w+|^\s*(async\s+)?def\s+\w+", l)), None)
        symbol = None
        if header:
            m = re.search(r"class\s+(\w+)|def\s+(\w+)|async\s+def\s+(\w+)", header)
            symbol = next((g for g in m.groups() if g), None)
        meta = {"file_path": str(path), "start_line": start, "end_line": end, "symbol": symbol}
        chunks.append((content, meta))
    return chunks


def build_index() -> None:
    files = list_py_files(HTTPX_ROOT)
    docs = []
    metas = []
    for p in files:
        for content, meta in chunk_file(p):
            docs.append(content)
            metas.append(meta)
    embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")  # requires GOOGLE_API_KEY
    vs = FAISS.from_texts(docs, embeddings, metadatas=metas)
    Path(INDEX_DIR).mkdir(parents=True, exist_ok=True)
    vs.save_local(str(INDEX_PATH))
    with open(META_PATH, "w", encoding="utf-8") as f:
        for m in metas:
            f.write(json.dumps(m) + "\n")


def load_index() -> FAISS:
    embeddings = GoogleGenerativeAIEmbeddings(model="models/text-embedding-004")
    return FAISS.load_local(str(INDEX_PATH), embeddings, allow_dangerous_deserialization=True)

if __name__ == "__main__":
    build_index()
    print("Index built at", INDEX_PATH)
