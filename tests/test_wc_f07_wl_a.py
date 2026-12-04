# -*- coding: utf-8 -*-
"""失败测甲 · test_wc_f07_wl_a。

场景：LB 侧 SH-勐腊-04 的灌装批 FL-勐腊-04 仍为「待灌」，标签台却打出了
「已封存」签。工单验收：

- 未灌装批次点封存打签必须被拒（拒因含「未灌装禁打标签封存」）；
- label_seal 正式封存行零增、标签列表不上涨；
- 灌装批详情仍为「待灌」，写标签不得回写灌装态；
- 草稿转封存的旧写口同样封堵；
- 正向：灌装推进到「已完成」后允许打签，且同批只能有一条正式封存行。

本文件在修复前应对当前（无跨表闸的）label_svc 复现红。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("WAXCOMB_DATA", str(ROOT / ".testdata_f07_a"))

import pytest  # noqa: E402

import db  # noqa: E402
from db import connect, ensure_db  # noqa: E402
from services import fill_svc, label_svc  # noqa: E402

SHIFT_NO = "SH-勐腊-04"
FILL_NO = "FL-勐腊-04"


def build_mengla_04(conn, fill_status: str = "待灌") -> None:
    """照 SH-勐腊-04 走完整主链到灌装批（标签尚未打）。"""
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
        ("AD-勐腊-04", SHIFT_NO, "无异常", "已清", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO fill_batch(fill_no,shift_no,liters,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (FILL_NO, SHIFT_NO, 300.0, fill_status, "LB侧还待灌装", "seed", ts, ts),
    )
    conn.commit()


@pytest.fixture()
def fresh_db(tmp_path, monkeypatch):
    db_path = tmp_path / "waxcomb_f07_a.sqlite3"
    monkeypatch.setattr(db, "DB_PATH", db_path)
    monkeypatch.setattr(db, "DATA", tmp_path)
    ensure_db()
    with connect() as conn:
        build_mengla_04(conn)
    yield db_path


def _sealed_payload(label_no: str, status: str = "已封存", note: str = "标签台点封存打签") -> dict:
    return {
        "label_no": label_no,
        "fill_no": FILL_NO,
        "batch_code": "WX-ML04-2026",
        "status": status,
        "note": note,
    }


def test_a1_unfilled_seal_create_is_rejected_with_reason(fresh_db):
    """甲-核心：未灌装直接写「已封存」必须抛拒因，而不是写出封存签。"""
    with pytest.raises(ValueError) as exc:
        label_svc.create_item(_sealed_payload("LB-勐腊-04-甲"), "贴标员-甲")
    reason = str(exc.value)
    assert "未灌装" in reason, f"拒因须含『未灌装禁打标签封存』，实际：{reason}"
    assert FILL_NO in reason or "待灌" in reason


def test_a2_no_official_sealed_row_and_list_does_not_grow(fresh_db):
    """甲-验收：已封存正式零增、标签列表不上涨。"""
    before = label_svc.list_items()
    with pytest.raises(ValueError):
        label_svc.create_item(_sealed_payload("LB-勐腊-04-甲2"), "贴标员-甲")
    after = label_svc.list_items()
    assert len(after) == len(before), "被拒的打签不得在标签簿留下正式行"
    with connect() as conn:
        sealed = conn.execute(
            "SELECT COUNT(*) c FROM label_seal WHERE fill_no=? AND status='已封存'", (FILL_NO,)
        ).fetchone()["c"]
        total = conn.execute("SELECT COUNT(*) c FROM label_seal WHERE fill_no=?", (FILL_NO,)).fetchone()["c"]
    assert sealed == 0
    assert total == 0


def test_a3_fill_still_pending_after_rejected_label(fresh_db):
    """甲-验收：灌装详情对灌装态——拒签不得回写灌装批，仍为待灌。"""
    with pytest.raises(ValueError):
        label_svc.create_item(_sealed_payload("LB-勐腊-04-甲3"), "贴标员-甲")
    fill = fill_svc.get_by_fill_no(FILL_NO)
    assert fill is not None
    assert fill["status"] == "待灌"
    with connect() as conn:
        row = conn.execute("SELECT status FROM fill_batch WHERE fill_no=?", (FILL_NO,)).fetchone()
    assert row["status"] == "待灌"


def test_a4_draft_to_sealed_transition_also_blocked(fresh_db):
    """旧写口 update_status：草稿标签转已封存同样要过灌装闸，且行保持草稿。"""
    draft = label_svc.create_item(_sealed_payload("LB-勐腊-04-草", status="草稿", note="先建草稿"), "贴标员-乙")
    assert draft["status"] == "草稿"
    with pytest.raises(ValueError, match="未灌装"):
        label_svc.update_status(draft["id"], "已封存", "贴标员-乙")
    again = label_svc.get_item(draft["id"])
    assert again["status"] == "草稿"
    with connect() as conn:
        sealed = conn.execute(
            "SELECT COUNT(*) c FROM label_seal WHERE fill_no=? AND status='已封存'", (FILL_NO,)
        ).fetchone()["c"]
    assert sealed == 0


def test_a5_rejection_leaves_audit_reason_not_label_row(fresh_db):
    """拒因进审计账册（拒因可追溯），但不产生标签正式行。"""
    with pytest.raises(ValueError):
        label_svc.create_item(_sealed_payload("LB-勐腊-04-甲5"), "贴标员-甲")
    with connect() as conn:
        rej = conn.execute(
            "SELECT COUNT(*) c FROM audit_log WHERE table_name='label_seal' AND action='seal_rejected'"
        ).fetchone()["c"]
    assert rej >= 1


def test_a6_filled_batch_allows_seal_but_single_track(fresh_db):
    """正向不堵：灌装推进（待灌→灌装中→已完成）后可打签；同批第二张正式签被单轨拒。"""
    fill = fill_svc.get_by_fill_no(FILL_NO)
    fill_svc.update_status(fill["id"], "灌装中", "灌装员-丙")
    fill_svc.update_status(fill["id"], "已完成", "灌装员-丙")
    ok = label_svc.create_item(_sealed_payload("LB-勐腊-04-正"), "贴标员-甲")
    assert ok["status"] == "已封存"
    with pytest.raises(ValueError, match="单轨|已有正式封存"):
        label_svc.create_item(
            {"label_no": "LB-勐腊-04-正2", "fill_no": FILL_NO,
             "batch_code": "WX-ML04-2026", "status": "已封存"},
            "贴标员-乙",
        )
    with connect() as conn:
        rows = conn.execute(
            "SELECT label_no FROM label_seal WHERE fill_no=? AND status='已封存' ORDER BY id", (FILL_NO,)
        ).fetchall()
    assert [r["label_no"] for r in rows] == ["LB-勐腊-04-正"]
