"""Phase 7: Lightweight FastAPI server connecting UI/index.html to Movie Buddy."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from src.generate import generate_recommendations

ROOT_DIR = Path(__file__).resolve().parent.parent
UI_HTML_PATH = ROOT_DIR / "UI" / "index.html"

app = FastAPI(title="Movie Buddy", version="1.0.0")


class RecommendRequest(BaseModel):
    query: str
    top_k: int = 5


@app.get("/", response_class=HTMLResponse)
def serve_ui() -> HTMLResponse:
    html = UI_HTML_PATH.read_text(encoding="utf-8")
    return HTMLResponse(content=html)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    return Response(status_code=204)


@app.post("/api/recommend")
def recommend(payload: RecommendRequest) -> dict[str, Any]:
    top_k = max(1, min(payload.top_k, 5))
    return generate_recommendations(payload.query, top_k=top_k)


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("src.app:app", host="0.0.0.0", port=port, reload=False)
