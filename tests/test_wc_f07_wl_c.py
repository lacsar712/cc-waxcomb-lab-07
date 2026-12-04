# -*- coding: utf-8 -*-
"""争用失败测 · test_wc_f07_wl_c。

场景：同一班次（SH-勐腊-04）两名贴标员在同一时刻对同一灌装批
（FL-勐腊-04-RACE，待灌/或已灌）并点「封存打签」。工单要求：

- 两路不得都成功（基线无单轨约束，会双落两条已封存正式行）；
- 同批打签单轨：label_seal 中该 fill_no 至多一条 status='已封存' 正式行；
- 败者得到可识别的拒因（ValueError），不得静默双写；
- 对「待灌」争用：两路都必须被灌装闸拦下（本测主场景）；
- 对「已完成」争用：恰好一路成功、一路被单轨/唯一约束拦下。

修复前本文件应红（探针已复现两路均 OK、双行落库）。
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("WAXCOMB_DATA", str(ROOT / ".testdata_f07_c"))

import pytest  # noqa: E402

import db  # noqa: E402
from db import connect, ensure_db  # noqa: E402
from services import label_svc  # noqa: E402

SHIFT_NO = "SH-勐腊-04"
PENDING_FILL = "FL-勐腊-04-待灌争用"
DONE_FILL = "FL-勐腊-04-已灌争用"


def _chain(conn, fill_no: str, fill_status: str) -> None:
    ts = "2026-12-04T03:30:00+08:00"
    conn.execute(
        "INSERT OR IGNORE INTO hive_registry(hive_no,yard,frames,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("HV-勐腊-04", "勐腊坝", 22.0, "正式", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT OR IGNORE INTO harvest_shift(shift_no,hive_no,target_baum,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (SHIFT_NO, "HV-勐腊-04", 42.0, "已收工", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT OR IGNORE INTO comb_sample(sample_no,shift_no,cells_pct,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("CB-勐腊-04", SHIFT_NO, 86.0, "已抽", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT OR IGNORE INTO extract_batch(extract_no,shift_no,kg,gap_hours,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        ("EX-勐腊-04", SHIFT_NO, 310.0, 80.0, "已落桶", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT OR IGNORE INTO moisture_refract(refract_no,shift_no,brix,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("MR-勐腊-04", SHIFT_NO, 18.6, "已测", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT OR IGNORE INTO adulteration_screen(screen_no,shift_no,flag,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("AD-勐腊-04", SHIFT_NO, "无异常", "已清", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO fill_batch(fill_no,shift_no,liters,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (fill_no, SHIFT_NO, 120.0, fill_status, "争用批次", "seed", ts, ts),
    )
    conn.commit()


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    db_path = tmp_path / "waxcomb_f07_c.sqlite3"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    monkeypatch.setattr(db, "DATA", tmp_path)
    ensure_db()
    with connect() as conn:
        _chain(conn, PENDING_FILL, "待灌")
        _chain(conn, DONE_FILL, "已完成")
    yield db_path


def _race_create(fill_no: str, label_a: str, label_b: str):
    """两路贴标员并点打签，返回 [(actor, outcome, detail)]。"""
    barrier = threading.Barrier(2)
    outcomes: list[tuple[str, str, str]] = []
    lock = threading.Lock()

    def worker(actor: str, label_no: str) -> None:
        barrier.wait()
        try:
            item = label_svc.create_item(
                {"label_no": label_no, "fill_no": fill_no,
                 "batch_code": "WX-RACE-04", "status": "已封存",
                 "note": "两路抢打签"},
                actor,
            )
            with lock:
                outcomes.append((actor, "OK", str(item["id"])))
        except Exception as e:  # noqa: BLE001 - 争用测试需收集败因
            with lock:
                outcomes.append((actor, "RAISE", f"{type(e).__name__}: {e}"))

    t1 = threading.Thread(target=worker, args=("贴标员-甲", label_a))
    t2 = threading.Thread(target=worker, args=("贴标员-乙", label_b))
    t1.start()
    t2.start()
    t1.join(timeout=30)
    t2.join(timeout=30)
    assert not t1.is_alive() and not t2.is_alive(), "争用线程超时"
    return outcomes


def test_c1_pending_fill_two_labelers_both_blocked(fresh_db):
    """待灌争用：两路都不得成功，正式行零增。"""
    outcomes = _race_create(PENDING_FILL, "LB-C-待灌-甲", "LB-C-待灌-乙")
    assert len(outcomes) == 2
    ok = [o for o in outcomes if o[1] == "OK"]
    raised = [o for o in outcomes if o[1] == "RAISE"]
    assert ok == [], f"待灌批次两路抢打均不得成功：{outcomes}"
    assert len(raised) == 2
    assert all("未灌装" in o[2] for o in raised), outcomes
    with connect() as conn:
        rows = conn.execute(
            "SELECT label_no,status FROM label_seal WHERE fill_no=? ORDER BY id", (PENDING_FILL,)
        ).fetchall()
    assert [dict(r) for r in rows] == []


def test_c2_done_fill_two_labelers_exactly_one_winner_single_track(fresh_db):
    """已灌争用：恰好一路成功、一路被单轨拒；库中仅一条已封存正式行。"""
    outcomes = _race_create(DONE_FILL, "LB-C-已灌-甲", "LB-C-已灌-乙")
    ok = [o for o in outcomes if o[1] == "OK"]
    raised = [o for o in outcomes if o[1] == "RAISE"]
    assert len(ok) == 1, f"同批打签必须单轨，恰一路成功：{outcomes}"
    assert len(raised) == 1, f"败者须收到拒因：{outcomes}"
    assert ("单轨" in raised[0][2] or "已有正式封存" in raised[0][2] or "IntegrityError" in raised[0][2]), outcomes
    with connect() as conn:
        rows = conn.execute(
            "SELECT id,label_no,status,actor FROM label_seal WHERE fill_no=? ORDER BY id", (DONE_FILL,)
        ).fetchall()
        sealed = [dict(r) for r in rows if r["status"] == "已封存"]
    assert len(sealed) == 1, f"已封存正式行必须唯一：{[dict(r) for r in rows]}"
    assert sealed[0]["label_no"] in ("LB-C-已灌-甲", "LB-C-已灌-乙")
    # 胜方 actor 落账
    assert sealed[0]["actor"] in ("贴标员-甲", "贴标员-乙")


def test_c3_concurrent_status_seal_on_two_drafts_single_row(fresh_db):
    """两条草稿同时转封存：唯一部分索引/事务闸保证只落一条正式行。"""
    d1 = label_svc.create_item(
        {"label_no": "LB-C-草稿-甲", "fill_no": DONE_FILL, "batch_code": "WX-RACE-04", "status": "草稿"},
        "贴标员-甲",
    )
    d2 = label_svc.create_item(
        {"label_no": "LB-C-草稿-乙", "fill_no": DONE_FILL, "batch_code": "WX-RACE-04", "status": "草稿"},
        "贴标员-乙",
    )
    barrier = threading.Barrier(2)
    results: list[str] = []
    rlock = threading.Lock()

    def bump(item_id: int, actor: str) -> None:
        barrier.wait()
        try:
            label_svc.update_status(item_id, "已封存", actor)
            with rlock:
                results.append("OK")
        except Exception as e:  # noqa: BLE001
            with rlock:
                results.append(f"RAISE:{e}")

    t1 = threading.Thread(target=bump, args=(d1["id"], "贴标员-甲"))
    t2 = threading.Thread(target=bump, args=(d2["id"], "贴标员-乙"))
    t1.start(); t2.start(); t1.join(30); t2.join(30)
    assert sorted(results) == ["OK", "RAISE"] or sum(1 for r in results if r == "OK") == 1, results
    with connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) c FROM label_seal WHERE fill_no=? AND status='已封存'", (DONE_FILL,)
        ).fetchone()["c"]
    assert n == 1
