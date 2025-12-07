import os
import sys
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
import httpx

from agent import explain_question

load_dotenv()
app = FastAPI(title="HTTPX Code Agent", version="0.1")

class QueryRequest(BaseModel):
    query: str
    top_k: int = 8
    verbose: bool = True

class QueryResponse(BaseModel):
    answer: str

@app.post("/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    try:
        answer = explain_question(req.query, top_k=req.top_k, verbose=req.verbose)
        return QueryResponse(answer=answer)
    except Exception as e:
        return QueryResponse(answer=f"Server error: {e}")

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    # CLI mode: python app.py "question" or 'curl -X POST ...'
    if len(sys.argv) > 1 and sys.argv[1] != "serve":
        q = " ".join(sys.argv[1:])
        print(explain_question(q))
    else:
        uvicorn.run(app, host="0.0.0.0", port=8000)
