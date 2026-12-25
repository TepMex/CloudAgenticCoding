from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from polyglot.paths import RESULTS_V2, ensure_dirs
from polyglot.v2 import PROTOCOL_VERSION


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  protocol TEXT,
  experiment_id TEXT,
  suite TEXT,
  condition TEXT,
  seed INTEGER,
  model_id TEXT,
  quantization TEXT,
  dataset_hash TEXT,
  config_hash TEXT,
  status TEXT,
  started_at REAL,
  finished_at REAL,
  provenance_json TEXT,
  metrics_json TEXT
);
CREATE TABLE IF NOT EXISTS samples (
  run_id TEXT,
  sample_id TEXT,
  status TEXT,
  payload_json TEXT,
  PRIMARY KEY (run_id, sample_id)
);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


def make_run_id(
    *,
    experiment_id: str,
    suite: str,
    condition: str,
    seed: int,
    model_id: str,
    quantization: str,
    dataset_hash: str,
    protocol: str = PROTOCOL_VERSION,
) -> str:
    model = model_id.replace("/", "_")
    return f"{protocol}|{model}|{quantization}|{dataset_hash[:12]}|{experiment_id}|{suite}|{condition}|seed{seed}"


class StoreV2:
    def __init__(self, path: Path | None = None) -> None:
        ensure_dirs()
        self.path = path or (RESULTS_V2 / "polyglot_v2.sqlite")
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def start_run(self, run_id: str, meta: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT OR REPLACE INTO runs(
              run_id, protocol, experiment_id, suite, condition, seed, model_id, quantization,
              dataset_hash, config_hash, status, started_at, provenance_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'running', ?, ?)
            """,
            (
                run_id,
                meta.get("protocol_version", PROTOCOL_VERSION),
                meta.get("experiment_id"),
                meta.get("suite"),
                meta.get("condition"),
                meta.get("seed"),
                meta.get("model_id"),
                meta.get("quantization"),
                meta.get("dataset_hash"),
                meta.get("config_hash"),
                time.time(),
                json.dumps(meta, ensure_ascii=False),
            ),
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

    def save_sample(self, run_id: str, sample_id: str, payload: dict[str, Any]) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO samples(run_id, sample_id, status, payload_json) VALUES (?, ?, 'done', ?)",
            (run_id, str(sample_id), json.dumps(payload, ensure_ascii=False)),
        )
        self.conn.commit()

    def load_sample(self, run_id: str, sample_id: str) -> dict[str, Any] | None:
        row = self.conn.execute(
            "SELECT payload_json FROM samples WHERE run_id=? AND sample_id=? AND status='done'",
            (run_id, str(sample_id)),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def load_samples(self, run_id: str) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT payload_json FROM samples WHERE run_id=? AND status='done'",
            (run_id,),
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def list_runs(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT run_id, protocol, experiment_id, suite, condition, seed, model_id, quantization,
                   dataset_hash, status, started_at, finished_at, metrics_json
            FROM runs
            """
        ).fetchall()
        out = []
        for row in rows:
            out.append(
                {
                    "run_id": row[0],
                    "protocol": row[1],
                    "experiment_id": row[2],
                    "suite": row[3],
                    "condition": row[4],
                    "seed": row[5],
                    "model_id": row[6],
                    "quantization": row[7],
                    "dataset_hash": row[8],
                    "status": row[9],
                    "started_at": row[10],
                    "finished_at": row[11],
                    "metrics": json.loads(row[12]) if row[12] else {},
                }
            )
        return out
