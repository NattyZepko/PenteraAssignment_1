# HTTPX Code Agent

This project is a small agent that answers questions about the local `httpx` repository (`D:\\Repos\\httpx`). It uses:
- An MCP-style server for read-only symbol lookups across the repo (class/function names).
- A local FAISS vector index built from code chunks for semantic retrieval.
- A simple agent flow (Router -> Retriever -> Synthesizer) that grounds answers in retrieved snippets and includes file:line citations.

## Setup

I run this on Windows PowerShell.

```powershell
# (Optional) virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Required environment variables
$env:HTTPX_ROOT = "D:\\Repos\\httpx"              # local clone path (read-only)
$env:GOOGLE_API_KEY = "<your-gemini-key>"         # use a key that has access to Gemini 2.5
```

If you prefer a file, edit `.env` at the project root:

```
HTTPX_ROOT=D:\\Repos\\httpx
GOOGLE_API_KEY=AIza...
INDEX_DIR=./index
```

The code loads `.env` automatically, but I won't be attaching it for obvious reasons.

## Build the index (RAG)

```powershell
python .\rag_index.py
```

This scans `D:\\Repos\\httpx`, chunks files by simple regex (class/def boundaries), embeds with `models/text-embedding-004`, and saves a FAISS index in `./index`.

## Run the servers

I run the HTTP agent server and the MCP server in separate terminals.

```powershell
# Agent (FastAPI)
uvicorn app:app --host 0.0.0.0 --port 8000

# MCP search (FastAPI)
uvicorn mcp_server:app --host 0.0.0.0 --port 7000
```

Tip: Starting via `uvicorn` shows clear startup logs and import errors.

## Query examples (PowerShell)

PowerShell formats JSON into tables; use `Select-Object -ExpandProperty` to see full text.

```powershell
# Symbol-specific explanation (with verbose search summary)
Invoke-RestMethod -Uri "http://localhost:8000/query" -Method POST -Headers @{ "Content-Type" = "application/json" } -Body '{"query":"Explain HTTPTransport.handle_async_request","top_k":10,"verbose":true}' | Select-Object -ExpandProperty answer

# SSL validation (default top_k=8, verbose off)
Invoke-RestMethod -Uri "http://localhost:8000/query" -Method POST -Headers @{ "Content-Type" = "application/json" } -Body '{"query":"How does httpx validate SSL certificates?"}' | Select-Object -ExpandProperty answer

# Proxy support
Invoke-RestMethod -Uri "http://localhost:8000/query" -Method POST -Headers @{ "Content-Type" = "application/json" } -Body '{"query":"Where in the code is proxy support implemented?"}' | Select-Object -ExpandProperty answer
```

If you prefer `curl.exe` (avoids PS formatting):

```powershell
curl.exe -X POST http://localhost:8000/query -H "Content-Type: application/json" -d "{\"query\":\"Explain HTTPTransport.handle_async_request\",\"top_k\":10,\"verbose\":true}"
```

## API Parameters
- **`query`**: The question or symbol to explain. Examples: `"Explain HTTPTransport.handle_async_request"`, `"How does httpx validate SSL certificates?"`.
- **`top_k`**: Number of FAISS chunks to retrieve (defaults to `8`). Higher values include more context but produce longer answers. Example: `10`.
- **`verbose`**: Adds a short search summary (MCP hits count, FAISS chunk count, and a note about citations). Defaults to `true`.

Example JSON body:
```json
{
	"query": "Explain HTTPTransport.handle_async_request",
	"top_k": 10,
	"verbose": true
}
```

## Assumptions
- I have a local read-only copy of `httpx` at `D:\\Repos\\httpx`.
- `GOOGLE_API_KEY` has access to current Gemini chat models (2.5).
- Internet access for embeddings and chat.

## Limitations
- Chunking uses regex; it’s simple and may split poorly for complex scopes.
- Symbol search in MCP is heuristic; may return usages as well as definitions.
- Answers are only as good as retrieved snippets; the agent will hedge when evidence is weak.

## Notes on models
- As of Sep 24, 2025, Gemini 1.0 models were retired. This agent targets `models/gemini-2.5-flash` (fallback `models/gemini-2.5-pro`) for chat, and `models/text-embedding-004` for embeddings.
- If your key doesn’t have access, change the model name in `agent.py`.

## One-command run (quick test)

If the index is already built and `.env` is set, you can run:

```powershell
uvicorn app:app --port 8000
```

Then query:

```powershell
Invoke-RestMethod -Uri "http://localhost:8000/query" -Method POST -Headers @{ "Content-Type" = "application/json" } -Body '{"query":"Explain Response.stream","top_k":10}' | Select-Object -ExpandProperty answer
```
