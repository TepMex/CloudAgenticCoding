from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from polyglot.analysis.report import collect_results
from polyglot.config import load_config
from polyglot.decoding.loop import generate
from polyglot.experiments.runner import build_context
from polyglot.paths import DIST, FRONTEND, RESULTS, ROOT
from polyglot.schedules.engine import parse_schedule
from polyglot.storage.db import Store

app = FastAPI(title="polyglot-llm")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_CTX = None


def ctx():
    global _CTX
    if _CTX is None:
        _CTX = build_context("smoke")
    return _CTX


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "live_model": _CTX is not None}


@app.get("/api/report")
def report() -> dict[str, Any]:
    return collect_results()


@app.get("/api/experiments")
def experiments() -> dict[str, Any]:
    return {"runs": Store().list_runs()}


@app.get("/api/tokenizer")
def tokenizer_stats() -> dict[str, Any]:
    payload = collect_results()
    return {"stats": payload.get("tokenizer"), "vocab": payload.get("vocab_browser")}


@app.post("/api/generate")
def generate_once(body: dict[str, Any]) -> dict[str, Any]:
    c = ctx()
    schedule = parse_schedule(body.get("schedule") or {"type": "none"})
    prompt = body.get("prompt") or "Hello"
    result = generate(
        c.loaded.model,
        c.loaded.tokenizer,
        prompt,
        schedule,
        c.masks,
        max_new_tokens=int(body.get("max_new_tokens") or 32),
        temperature=float(body.get("temperature") or 0.0),
        mask_mode=str(body.get("mask_mode") or "hard"),
        soft_lambda=float(body.get("soft_lambda") or 0.0),
        record_steps=True,
        top_alt=10,
    )
    return {
        "text": result.text,
        "steps": result.steps,
        "stopped_reason": result.stopped_reason,
        "tokens_per_second": result.tokens_per_second,
    }


@app.websocket("/ws/generate")
async def ws_generate(ws: WebSocket) -> None:
    await ws.accept()
    try:
        body = await ws.receive_json()
        c = ctx()
        schedule = parse_schedule(body.get("schedule") or {"type": "none"})

        def on_step(step: dict[str, Any]) -> None:
            # WebSocket send from sync callback is not awaited; steps are also returned at the end.
            step["_live"] = True

        result = generate(
            c.loaded.model,
            c.loaded.tokenizer,
            body.get("prompt") or "Hello",
            schedule,
            c.masks,
            max_new_tokens=int(body.get("max_new_tokens") or 32),
            temperature=float(body.get("temperature") or 0.0),
            mask_mode=str(body.get("mask_mode") or "hard"),
            soft_lambda=float(body.get("soft_lambda") or 0.0),
            record_steps=True,
            top_alt=10,
            on_step=on_step,
        )
        for step in result.steps:
            await ws.send_json({"type": "token", "step": step})
        await ws.send_json({"type": "done", "text": result.text, "stopped_reason": result.stopped_reason})
    except WebSocketDisconnect:
        return


static_dir = DIST if (DIST / "index.html").exists() else FRONTEND / "dist"
if static_dir.exists():
    app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
