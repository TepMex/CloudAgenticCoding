from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from polyglot.paths import RESULTS, ensure_dirs


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  experiment_id TEXT,
  suite TEXT,
  condition TEXT,
  seed INTEGER,
  model_id TEXT,
  status TEXT,
  started_at REAL,
  finished_at REAL,
  metrics_json TEXT
);
CREATE TABLE IF NOT EXISTS samples (
  run_id TEXT,
  sample_id TEXT,
  status TEXT,
  payload_json TEXT,
  PRIMARY KEY (run_id, sample_id)
);
CREATE TABLE IF NOT EXISTS steps (
  run_id TEXT,
  sample_id TEXT,
  step INTEGER,
  payload_json TEXT
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


class Store:
    def __init__(self, path: Path | None = None) -> None:
        ensure_dirs()
        self.path = path or (RESULTS / "polyglot.sqlite")
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def start_run(self, run_id: str, experiment_id: str, suite: str, condition: str, seed: int, model_id: str) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO runs(run_id, experiment_id, suite, condition, seed, model_id, status, started_at)
            VALUES (?, ?, ?, ?, ?, ?, 'running', ?)
            """,
            (run_id, experiment_id, suite, condition, seed, model_id, time.time()),
        )
        self.conn.commit()

    def finish_run(self, run_id: str, status: str, metrics: dict[str, Any]) -> None:
        self.conn.execute(
            "UPDATE runs SET status=?, finished_at=?, metrics_json=? WHERE run_id=?",
            (status, time.time(), json.dumps(metrics, ensure_ascii=False), run_id),
        )
        self.conn.commit()

    def sample_done(self, run_id: str, sample_id: str) -> bool:
        row = self.conn.execute(
            "SELECT status FROM samples WHERE run_id=? AND sample_id=?",
            (run_id, str(sample_id)),
        ).fetchone()
        return bool(row and row[0] == "done")

    def save_sample(self, run_id: str, sample_id: str, payload: dict[str, Any], steps: list[dict[str, Any]] | None = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO samples(run_id, sample_id, status, payload_json) VALUES (?, ?, 'done', ?)",
            (run_id, str(sample_id), json.dumps(payload, ensure_ascii=False)),
        )
        if steps:
            self.conn.executemany(
                "INSERT INTO steps(run_id, sample_id, step, payload_json) VALUES (?, ?, ?, ?)",
                [(run_id, str(sample_id), int(step.get("step", i)), json.dumps(step, ensure_ascii=False)) for i, step in enumerate(steps)],
            )
        self.conn.commit()

    def load_samples(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT payload_json FROM samples WHERE run_id=? AND status='done'", (run_id,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def list_runs(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT run_id, experiment_id, suite, condition, seed, model_id, status, started_at, finished_at, metrics_json FROM runs"
        ).fetchall()
        out = []
        for row in rows:
            out.append(
                {
                    "run_id": row[0],
                    "experiment_id": row[1],
                    "suite": row[2],
                    "condition": row[3],
                    "seed": row[4],
                    "model_id": row[5],
                    "status": row[6],
                    "started_at": row[7],
                    "finished_at": row[8],
                    "metrics": json.loads(row[9]) if row[9] else {},
                }
            )
        return out

    def set_meta(self, key: str, value: Any) -> None:
        self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))
        self.conn.commit()

    def get_meta(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        if not row:
            return default
        return json.loads(row[0])
