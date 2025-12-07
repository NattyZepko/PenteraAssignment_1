import os
import re
from typing import List, Dict, Optional, Tuple
from fastapi import FastAPI, Query
from pydantic import BaseModel

# MCP-like minimal server: read-only code search over local repo
# The server exposes /search endpoint that searches for symbol definitions
# in the local clone of httpx at D:\\Repos\\httpx

HTTPX_ROOT = os.environ.get("HTTPX_ROOT", r"D:\\Repos\\httpx")

app = FastAPI(title="MCP Code Search Server", version="0.1")

# Search window configuration constants
CONTEXT_BEFORE_LINES = 8  # number of lines to include before a hit
CONTEXT_AFTER_LINES = 12  # number of lines to include after a hit
ONE_BASED_LINE_OFFSET = 1  # convert 0-based index to 1-based line numbers

class SearchRequest(BaseModel):
    query: str
    max_results: int = 10

class CodeHit(BaseModel):
    file_path: str
    start_line: int
    end_line: int
    snippet: str

class SearchResponse(BaseModel):
    hits: List[CodeHit]


def iter_repo_files(root: str) -> List[str]:
    paths = []
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if fn.endswith(".py"):
                paths.append(os.path.join(dirpath, fn))
    return paths


def read_file(path: str) -> List[str]:
    with open(path, "r", encoding="utf-8") as f:
        return f.readlines()


def find_symbol_hits(query: str, max_results: int) -> List[CodeHit]:
    # Basic heuristic: look for class/function definitions or usages containing the query
    # Prefer definition forms: class <Name>, def <name>
    pattern_defs = [
        rf"^\s*class\s+{re.escape(query)}\b",
        rf"^\s*def\s+{re.escape(query)}\b",
        rf"^\s*async\s+def\s+{re.escape(query)}\b",
    ]
    pattern_usage = rf"{re.escape(query)}"

    hits: List[CodeHit] = []
    files = iter_repo_files(HTTPX_ROOT)
    for path in files:
        lines = read_file(path)
        for i, line in enumerate(lines):
            line_no = i + ONE_BASED_LINE_OFFSET
            matched_def = any(re.search(p, line) for p in pattern_defs)
            matched_use = re.search(pattern_usage, line) and not matched_def
            if matched_def or matched_use:
                # capture window around line
                start = max(ONE_BASED_LINE_OFFSET, line_no - CONTEXT_BEFORE_LINES)
                end = min(len(lines), line_no + CONTEXT_AFTER_LINES)
                snippet = "".join(lines[start - ONE_BASED_LINE_OFFSET:end])
                hits.append(CodeHit(file_path=path, start_line=start, end_line=end, snippet=snippet))
                if len(hits) >= max_results:
                    return hits
    return hits


@app.post("/search", response_model=SearchResponse)
async def search(req: SearchRequest):
    hits = find_symbol_hits(req.query, req.max_results)
    return SearchResponse(hits=hits)
