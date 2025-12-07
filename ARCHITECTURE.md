# Architecture

This is a simple, readable agentic system designed to answer questions about the local `httpx` repo using grounded code snippets and explicit citations. The design favors clarity and minimalism over complexity.

## Overview

- Router (HTTP): Accepts a question from the user.
- Code Locator (MCP): If the query names a symbol (e.g., `HTTPTransport.handle_async_request`), the agent first calls a read-only MCP server to locate relevant definitions/usages and return small code windows (with file path + line ranges).
- Retriever (FAISS): Independently runs semantic search over a local FAISS index built from chunked code.
- Synthesizer (LLM): Composes a concise answer grounded in the provided snippets. Every claim should include a citation like `[file: D:/Repos/httpx/...py | lines: s-e]`.

## Components

- MCP server (`mcp_server.py`):
	- Endpoint: `POST /search { query, max_results }`
	- Behavior: Walks `HTTPX_ROOT`, scans `.py` files, and returns matching lines with a small window around each hit.
	- Read-only: Uses `open(..., 'r')` only. It never modifies files.

- RAG index (`rag_index.py`):
	- Chunker: Simple regex for class and def boundaries; falls back to windowed chunks.
	- Embeddings: `models/text-embedding-004` (Gemini).
	- Vector store: FAISS saved under `INDEX_DIR`.

- Agent (`agent.py`):
	- Flow: detect symbol → MCP lookup → FAISS retrieval → merge up to 10 chunks → LLM generate.
	- Guardrails: If no snippets, answer “I don’t know based on the retrieved code.”
	- Citations: Always include file paths and line ranges for claims.
	- Tunables: Exposes `top_k` to control retrieval size.

- HTTP app (`app.py`):
	- Endpoint `POST /query { query, top_k }` returns `{ answer }`.
	- Endpoint `GET /health` returns `{ status: ok }`.
	- Loads `.env` for environment variables.

## Design Choices & Rationale

- Minimal, transparent code so it’s easy to understand and modify.
- Regex chunking avoids heavy AST complexity; good enough for function/class-level retrieval.
- FAISS + local embeddings keep the system fast and deterministic.
- MCP provides targeted symbol lookups to improve grounding for explicit class/method queries.

## Grounding & Correctness

- The agent only uses retrieved snippets to answer.
- It includes citations with file paths and line ranges, so you can verify claims directly.
- When evidence is weak or missing, it hedges and tells you what it searched.

## Limitations & Future Improvements

- Chunking may split awkwardly around decorators or nested scopes; an AST-based splitter could improve this.
- MCP search is heuristic; could be extended to parse symbols more precisely.
- Adding a “verbose” mode to show counts (hits and chunks) can further improve traceability.
