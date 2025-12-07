import os
from typing import List, Optional
import httpx as httpx_client
from langchain.prompts import PromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from rag_index import load_index, build_index

SYS_PROMPT = (
    "You are a precise code explainer."
    "\n- Only use provided snippets; do not guess beyond them."
    "\n- If evidence is weak or missing, explicitly say 'I don't know based on the retrieved code.'"
    "\n- Always include file path + line range citations for every claim, in the format:"
    "\n  [file: D:/Repos/httpx/... py | lines: start-end]"
    "\n- Keep answers concise and structured, but complete."
)

TEMPLATE = PromptTemplate.from_template(
    """
{sys}
Question: {question}
Retrieved Snippets:\n{snippets}

Answer with clear explanation, referencing citations.
"""
)


_VS = None


def _get_index():
    global _VS
    if _VS is not None:
        return _VS
    try:
        _VS = load_index()
    except Exception:
        build_index()
        _VS = load_index()
    return _VS


def _mcp_lookup(symbol: str, max_results: int = 3) -> List[str]:
    """
    Look up code snippets for a given symbol via the internal MCP server.

    Purpose:
    - When a query explicitly names a function/class (e.g., "HTTPTransport.handle_async_request"),
    this helper asks the read-only MCP server to find relevant occurrences in the local repo and
    return small code windows we can cite in the final answer.

    Inputs:
    - symbol: The string to search for (class/method/function name).
    - max_results: Limit of snippets to return from MCP.

    Behavior:
    - Sends POST to `MCP_URL` (default `http://localhost:7000/search`) with the query and max_results.
    - On success, formats each hit as a human-readable snippet with file path + line range.
    - On any error (server down, timeout, etc.), returns an empty list and the agent will rely on FAISS.

    Notes:
    - MCP server is strictly read-only; it walks `.py` files and returns matched windows.
    - We keep the timeout short (10s) to avoid blocking the agent.
    """
    try:
        url = os.environ.get("MCP_URL", "http://localhost:7000/search")
        payload = {"query": symbol, "max_results": max_results}
        with httpx_client.Client(timeout=10.0) as client:
            r = client.post(url, json=payload)
            r.raise_for_status()
            data = r.json()
            chunks = []
            for hit in data.get("hits", []):
                fp = hit.get("file_path")
                sl = hit.get("start_line")
                el = hit.get("end_line")
                sn = hit.get("snippet")
                chunks.append(f"FILE: {fp} LINES: {sl}-{el}\n{sn}\n---")
            return chunks
    except Exception:
        return []


def explain_question(question: str, top_k: int = 8, verbose: bool = True) -> str:
    vs = _get_index()
    # symbol-aware: if query looks like Class.method or module.symbol, hit MCP first
    mcp_chunks: List[str] = []
    if any(c in question for c in [".", "::", "_"]):
        mcp_chunks = _mcp_lookup(question, max_results=3)

    # semantic retrieve top-k (increase k for richer context)
    results = vs.similarity_search_with_score(question, k=top_k)
    formatted = []
    for doc, score in results:
        meta = doc.metadata
        formatted.append(
            f"FILE: {meta.get('file_path')} LINES: {meta.get('start_line')}-{meta.get('end_line')}\n{doc.page_content}\n---"
        )
    formatted = (mcp_chunks + formatted)[:10]
    try:
        llm = ChatGoogleGenerativeAI(model="models/gemini-2.5-flash", temperature=0)
    except Exception:
        llm = ChatGoogleGenerativeAI(model="models/gemini-2.5-pro", temperature=0)
    # Optional verbose header describing what was searched
    header = ""
    if verbose:
        header = (
            "Search summary:\n"
            f"- MCP hits: {len(mcp_chunks)}\n"
            f"- FAISS chunks: {min(len(formatted) - len(mcp_chunks), 10)} (top_k={top_k})\n"
            "Citations below include file paths and line ranges.\n---\n"
        )

    prompt = TEMPLATE.format(sys=SYS_PROMPT, question=question, snippets=header + "\n".join(formatted))
    # If we couldn't retrieve any snippets, hedge.
    if not formatted:
        return (
            "I don't know based on the retrieved code."
            "\nNo snippets found for this query."
        )

    try:
        resp = llm.invoke(prompt)
        return resp.content if hasattr(resp, "content") else str(resp)
    except Exception as e:
        return f"Error generating answer: {e}"
