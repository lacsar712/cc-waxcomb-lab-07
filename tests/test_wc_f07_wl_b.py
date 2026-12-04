# -*- coding: utf-8 -*-
"""失败测乙 · test_wc_f07_wl_b。

场景：标签席在标签封存页对 SH-勐腊-04 点「联读」，齐套灯（readiness 的
seal_label 卡）必须把「待灌」判为不可打签（红/阻断），且灯的裁决必须与
标签写口的实际拦截一致——不许出现「灯上红、写口放行」的假绿/假一致。

工单点名假绿分属 label_svc、fill_svc、hive_gate 三层，故本测同时核对：
- hive_gate.snapshot 的 seal_label 检查与 label_track 轨道结论；
- label_svc.seal_gate_for_fill 的只读裁决与写口同一口径；
- fill_svc 的已灌集合口径（待灌剔出）；
- 正向：灌装转「已完成」后灯才转可打签。

修复前本文件应红（基线写口不拦、且快照没有统一轨道裁决）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("WAXCOMB_DATA", str(ROOT / ".testdata_f07_b"))

import pytest  # noqa: E402

import db  # noqa: E402
from db import connect, ensure_db  # noqa: E402
from services import fill_svc, hive_gate, label_svc  # noqa: E402

SHIFT_NO = "SH-勐腊-04"
FILL_NO = "FL-勐腊-04"


def build_mengla_04(conn, fill_status: str = "待灌", adul_status: str = "已清") -> None:
    ts = "2026-12-04T03:30:00+08:00"
    conn.execute(
        "INSERT INTO hive_registry(hive_no,yard,frames,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("HV-勐腊-04", "勐腊坝", 22.0, "正式", "SH-勐腊-04 主群", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO harvest_shift(shift_no,hive_no,target_baum,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (SHIFT_NO, "HV-勐腊-04", 42.0, "已收工", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO comb_sample(sample_no,shift_no,cells_pct,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("CB-勐腊-04", SHIFT_NO, 86.0, "已抽", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO extract_batch(extract_no,shift_no,kg,gap_hours,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        ("EX-勐腊-04", SHIFT_NO, 310.0, 80.0, "已落桶", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO moisture_refract(refract_no,shift_no,brix,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("MR-勐腊-04", SHIFT_NO, 18.6, "已测", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO adulteration_screen(screen_no,shift_no,flag,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("AD-勐腊-04", SHIFT_NO, "无异常", adul_status, "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO fill_batch(fill_no,shift_no,liters,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (FILL_NO, SHIFT_NO, 300.0, fill_status, "LB侧还待灌装", "seed", ts, ts),
    )
    conn.commit()


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    db_path = tmp_path / "waxcomb_f07_b.sqlite3"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    monkeypatch.setattr(db, "DATA", tmp_path)
    ensure_db()
    with connect() as conn:
        build_mengla_04(conn)
    yield db_path


def _seal_check(snap: dict) -> dict:
    return next(c for c in snap["readiness"]["checks"] if c["code"] == "seal_label")


def test_b1_readiness_lamp_paints_pending_fill_blocked_not_green(fresh_db):
    """乙-核心：待灌批次的标签齐套灯必须是阻断（ok=False），拒因写明未灌装与待灌态。"""
    snap = hive_gate.snapshot(SHIFT_NO)
    seal = _seal_check(snap)
    assert seal["ok"] is False, "待灌不得把封标签灯涂成可打签绿"
    assert "未灌装" in seal["detail"]
    assert "待灌" in seal["detail"], "拒因须对读灌装详情中的待灌态"
    assert snap["fill"]["status"] == "待灌"
    # 总览不得宣称主链可继续
    assert snap["readiness"]["blocked_count"] >= 1


def test_b2_snapshot_carries_single_track_label_verdict(fresh_db):
    """乙-轨道：联读快照挂被选的正式单轨裁决，标签读引用只挂这一条轨。"""
    snap = hive_gate.snapshot(SHIFT_NO)
    track = snap.get("label_track")
    assert track is not None, "hive_gate 快照须给出 label_track 轨道结论"
    assert track["mode"] == "official_single"
    assert track["fill_no"] == FILL_NO
    assert track["fill_status"] == "待灌"
    assert track["sealable"] is False
    assert "未灌装" in track["reason"]


def test_b3_lamp_agrees_with_label_write_port_and_fill_index(fresh_db):
    """乙-一致性：灯、label_svc 只读裁决、实际写口三者对「待灌」同判拒。"""
    snap = hive_gate.snapshot(SHIFT_NO)
    lamp_ok = _seal_check(snap)["ok"]

    verdict = label_svc.seal_gate_for_fill(FILL_NO)
    assert verdict["ok"] is False
    assert verdict["fill_status"] == "待灌"
    assert verdict["track"] == "official_single"
    assert "未灌装" in verdict["reason"]
    assert verdict["ok"] == lamp_ok

    # fill_svc 已灌集合必须剔出待灌
    assert FILL_NO not in fill_svc.filled_fill_nos()

    # 写口实际行为与灯一致：必须拒，而不是悄悄写出封存签（基线此处即假绿红）
    write_allowed = True
    try:
        label_svc.create_item(
            {"label_no": "LB-勐腊-04-乙", "fill_no": FILL_NO,
             "batch_code": "WX-ML04-2026", "status": "已封存"},
            "贴标员-乙",
        )
    except ValueError:
        write_allowed = False
    assert write_allowed is False, "齐套灯判阻断时，标签写口不得放行封存"
    with connect() as conn:
        c = conn.execute(
            "SELECT COUNT(*) c FROM label_seal WHERE fill_no=? AND status='已封存'", (FILL_NO,)
        ).fetchone()["c"]
    assert c == 0


def test_b4_lamp_turns_green_only_after_fill_completed(fresh_db):
    """正向边界：只堵未灌装；灌装完成后齐套灯应转可打签。"""
    fill = fill_svc.get_by_fill_no(FILL_NO)
    fill_svc.update_status(fill["id"], "灌装中", "灌装员")
    fill_svc.update_status(fill["id"], "已完成", "灌装员")
    assert FILL_NO in fill_svc.filled_fill_nos()

    snap = hive_gate.snapshot(SHIFT_NO)
    seal = _seal_check(snap)
    assert seal["ok"] is True, f"已完成灌装应可封标签，实际：{seal['detail']}"
    assert snap["label_track"]["sealable"] is True
    verdict = label_svc.seal_gate_for_fill(FILL_NO)
    assert verdict["ok"] is True
