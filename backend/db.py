# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(os.environ.get("WAXCOMB_DATA") or "/data")
DB_PATH = DATA / "waxcomb.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hive_registry(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hive_no TEXT NOT NULL, yard TEXT NOT NULL, frames REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS harvest_shift(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  shift_no TEXT NOT NULL, hive_no TEXT NOT NULL, target_baum REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS comb_sample(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sample_no TEXT NOT NULL, shift_no TEXT NOT NULL, cells_pct REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS extract_batch(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  extract_no TEXT NOT NULL, shift_no TEXT NOT NULL, kg REAL NOT NULL, gap_hours REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS moisture_refract(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  refract_no TEXT NOT NULL, shift_no TEXT NOT NULL, brix REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS adulteration_screen(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  screen_no TEXT NOT NULL, shift_no TEXT NOT NULL, flag TEXT NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS fill_batch(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  fill_no TEXT NOT NULL, shift_no TEXT NOT NULL, liters REAL NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS label_seal(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  label_no TEXT NOT NULL, fill_no TEXT NOT NULL, batch_code TEXT NOT NULL,
  status TEXT NOT NULL, note TEXT, actor TEXT, created_at TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
-- f07/wl：同批打签单轨——一个灌装批至多一条「已封存」正式标签行。
-- 草稿/作废行不受限；并发抢打时由该部分唯一索引做最终硬闸。
CREATE UNIQUE INDEX IF NOT EXISTS ux_label_seal_one_official_per_fill
  ON label_seal(fill_no) WHERE status = '已封存';
CREATE INDEX IF NOT EXISTS idx_fill_batch_status ON fill_batch(status);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=8.0)
    conn.row_factory = sqlite3.Row
    # 两路贴标员并发写同一批时，写锁等待而非立刻 database is locked
    conn.execute("PRAGMA busy_timeout=8000")
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()
