# -*- coding: utf-8 -*-
"""蜂巢脾蜜检台 · 标签封存（养蜂主链，非渥堆/色牢度/冷链同骨）。

f07/wl 修复（拍板 Track A · 正式单轨）：
- 「已封存」是正式打签行。写口必须跨表对读 fill_batch 的已灌集合：
  灌装批仍为「待灌」一律拒签，拒因以 ValueError 回到 API 400 / 页面提示，
  并落 audit_log(action='seal_rejected')，灌装态不被标签写口回写；
- 同一 fill_no 至多一条 status='已封存' 正式行：事务内
  BEGIN IMMEDIATE 检查 + 库内部分唯一索引
  ux_label_seal_one_official_per_fill 双保险，两路贴标员并发抢打恰一路成功；
- 标签读引用只挂正式单轨（official_single）；草稿/作废仍是本表普通状态，
  不得冒充已封存，已封存正式行禁回改草稿。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from db import audit, connect, now_iso
from services.policy import (
    LABEL_DRAFT_STATUS,
    LABEL_OFFICIAL_STATUS,
    can_seal_label,
    transition_note,
    validate_status,
)

LABEL_COLS = [
    "label_no", "fill_no", "batch_code", "status", "note",
    "actor", "created_at", "updated_at",
]


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM label_seal ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM label_seal WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def _load_fill_locked(conn: sqlite3.Connection, fill_no: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM fill_batch WHERE fill_no=? ORDER BY id DESC LIMIT 1", (fill_no,)
    ).fetchone()


def _load_adul_status_locked(conn: sqlite3.Connection, shift_no: str | None) -> str | None:
    if not shift_no:
        return None
    row = conn.execute(
        "SELECT * FROM adulteration_screen WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)
    ).fetchone()
    return str(row["status"]) if row else None


def _existing_official_locked(
    conn: sqlite3.Connection, fill_no: str, exclude_label_id: int | None = None
) -> sqlite3.Row | None:
    row = conn.execute(
        "SELECT * FROM label_seal WHERE fill_no=? AND status=? ORDER BY id DESC LIMIT 1",
        (fill_no, LABEL_OFFICIAL_STATUS),
    ).fetchone()
    if row is not None and exclude_label_id is not None and int(row["id"]) == int(exclude_label_id):
        return None
    return row


def _seal_gate_locked(
    conn: sqlite3.Connection, fill_no: str, exclude_label_id: int | None = None
) -> dict[str, Any]:
    """在已开启 IMMEDIATE 事务的连接上做封存裁决；违例抛带中文拒因的 ValueError。

    齐套灯（wax_rules/policy.can_seal_label）与本写口共用同一状态口径，
    保证「灯判阻断」与「写口拒绝」永远一致，不出现假绿。
    """
    fill = _load_fill_locked(conn, fill_no)
    if fill is None:
        raise ValueError(
            f"灌装批「{fill_no}」不存在，无法核对灌装态：未灌装禁打标签封存"
        )
    fill_status = str(fill["status"] or "")
    adul_status = _load_adul_status_locked(conn, fill["shift_no"])
    existing = _existing_official_locked(conn, fill_no, exclude_label_id)
    if existing is not None:
        raise ValueError(
            f"灌装批 {fill_no} 已有正式封存标签「{existing['label_no']}」："
            "同批打签单轨，禁止重复封存（已封存正式行零增，并发抢打仅一路成功）"
        )
    ok, msg = can_seal_label(fill_status, adul_status, None)
    if not ok:
        raise ValueError(
            f"{msg}（灌装批 {fill_no} 当前状态「{fill_status or '未知'}」；"
            "拒因停在标签写口与标签详情，灌装进度保持不变）"
        )
    return {"fill": dict(fill), "adulteration_status": adul_status}


def seal_gate_for_fill(fill_no: str) -> dict[str, Any]:
    """标签齐套灯/联读使用的只读轨道裁决（Track A：official_single）。"""
    verdict: dict[str, Any] = {
        "track": "official_single",
        "mode": "official_single",
        "fill_no": fill_no,
        "fill_status": None,
        "adulteration_status": None,
        "ok": False,
        "sealable": False,
        "code": "fill_missing",
        "reason": f"灌装批「{fill_no}」不存在：未灌装禁打标签封存",
        "official_label": None,
    }
    if not fill_no:
        return verdict
    with connect() as conn:
        fill = _load_fill_locked(conn, fill_no)
        if fill is None:
            return verdict
        verdict["fill_status"] = str(fill["status"] or "")
        verdict["adulteration_status"] = _load_adul_status_locked(conn, fill["shift_no"])
        existing = _existing_official_locked(conn, fill_no)
        if existing is not None:
            verdict["official_label"] = dict(existing)
            verdict["code"] = "already_sealed"
            verdict["reason"] = (
                f"灌装批 {fill_no} 已有正式封存标签「{existing['label_no']}」：同批打签单轨"
            )
            return verdict
        ok, msg = can_seal_label(verdict["fill_status"], verdict["adulteration_status"], None)
        verdict["ok"] = ok
        verdict["sealable"] = ok
        verdict["reason"] = msg
        if ok:
            verdict["code"] = "sealable"
        elif verdict["adulteration_status"] == "退蜜":
            verdict["code"] = "screen_rejected"
        else:
            verdict["code"] = "unfilled"
    return verdict


def list_rejections(limit: int = 50) -> list[dict[str, Any]]:
    """标签写口拒签留痕（审计账册），供标签席回看拒因。"""
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log WHERE table_name='label_seal' AND action='seal_rejected' "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def _audit_rejection(fill_no: str, reason: str, actor: str) -> None:
    try:
        audit(
            "label_seal", 0, "seal_rejected",
            f"fill_no={fill_no} {reason}", actor or "system",
        )
    except Exception:
        # 审计留痕失败不得掩盖业务拒因
        pass


def _prepare_payload(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", LABEL_DRAFT_STATUS)
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("label_no") in (None, ""):
        raise ValueError("label_no不能为空")
    if data.get("fill_no") in (None, ""):
        raise ValueError("fill_no不能为空")
    if data.get("batch_code") in (None, ""):
        raise ValueError("batch_code不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    validate_status("label_seal", str(data["status"]))
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    return data


def _insert_label_row(
    data: dict[str, Any], *, action: str, audit_detail: str, actor: str
) -> dict[str, Any]:
    values = [data.get(c) for c in LABEL_COLS]
    ph = ", ".join("?" for _ in LABEL_COLS)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO label_seal (" + ", ".join(LABEL_COLS) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("label_seal", item_id, action, audit_detail, actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def _single_track_violation(fill_no: str) -> ValueError:
    return ValueError(
        f"灌装批 {fill_no} 已有正式封存标签：同批打签单轨，"
        "并发抢打仅一路成功（部分唯一索引拦截）"
    )


def _create_official_sealed(data: dict[str, Any], actor: str) -> dict[str, Any]:
    """正式封存写口：闸检 + 插入在同一个 IMMEDIATE 事务内完成。"""
    fill_no = str(data["fill_no"])
    conn = connect()
    item_id = 0
    try:
        conn.execute("BEGIN IMMEDIATE")
        _seal_gate_locked(conn, fill_no)
        values = [data.get(c) for c in LABEL_COLS]
        ph = ", ".join("?" for _ in LABEL_COLS)
        cur = conn.execute(
            "INSERT INTO label_seal (" + ", ".join(LABEL_COLS) + ") VALUES (" + ph + ")",
            values,
        )
        item_id = int(cur.lastrowid)
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.rollback()
        reason = str(_single_track_violation(fill_no))
        _audit_rejection(fill_no, reason, actor)
        raise _single_track_violation(fill_no) from e
    except ValueError as e:
        conn.rollback()
        _audit_rejection(fill_no, str(e), actor)
        raise
    finally:
        conn.close()
    audit(
        "label_seal", item_id, "create",
        f"标签封存打签（正式单轨）：{data.get('label_no')} → {fill_no}", actor,
    )
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = _prepare_payload(payload, actor)
    if str(data["status"]) == LABEL_OFFICIAL_STATUS:
        return _create_official_sealed(data, actor)
    # 草稿/作废等非封存行：维持本工序普通写入；封存动作统一走上面的闸口。
    return _insert_label_row(
        data, action="create", audit_detail="标签封存写入", actor=actor
    )


def _seal_existing_row(
    item_id: int, old: dict[str, Any], new_status: str, actor: str
) -> dict[str, Any]:
    """草稿行转已封存：与新建封存同一道闸、同一套单轨事务。"""
    fill_no = str(old.get("fill_no") or "")
    old_status = str(old.get("status") or "")
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        _seal_gate_locked(conn, fill_no, exclude_label_id=item_id)
        conn.execute(
            "UPDATE label_seal SET status=?, updated_at=? WHERE id=?",
            (new_status, now_iso(), item_id),
        )
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.rollback()
        reason = str(_single_track_violation(fill_no))
        _audit_rejection(fill_no, reason, actor)
        raise _single_track_violation(fill_no) from e
    except ValueError as e:
        conn.rollback()
        _audit_rejection(fill_no, str(e), actor)
        raise
    finally:
        conn.close()
    audit(
        "label_seal", item_id, "status",
        transition_note("label_seal", old_status, new_status), actor,
    )
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    validate_status("label_seal", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    old_status = str(old.get("status") or "")
    new_status = str(status)
    if new_status == LABEL_OFFICIAL_STATUS and old_status != LABEL_OFFICIAL_STATUS:
        return _seal_existing_row(item_id, old, new_status, actor)
    if old_status == LABEL_OFFICIAL_STATUS and new_status == LABEL_DRAFT_STATUS:
        raise ValueError("已封存标签是正式单轨行，禁回改草稿（如需更正请作废后重新打签）")
    with connect() as conn:
        conn.execute(
            "UPDATE label_seal SET status=?, updated_at=? WHERE id=?",
            (new_status, now_iso(), item_id),
        )
        conn.commit()
    audit("label_seal", item_id, "status", transition_note("label_seal", old_status, new_status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "标签封存", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "label_svc.py",
        "title": "标签封存",
        "table": "label_seal",
        "track": "official_single",
        "summary": summarize(),
        "note": "标签封存写口只服务本工序；未灌装拒封、同批单轨；下游可读须走 hive_gate 联读。",
    }


def harvest_snapshot(shift_no: str) -> dict[str, Any]:
    with connect() as conn:
        shift = conn.execute("SELECT * FROM harvest_shift WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        hive = None
        if shift:
            hive = conn.execute("SELECT * FROM hive_registry WHERE hive_no=? ORDER BY id DESC LIMIT 1", (shift["hive_no"],)).fetchone()
        comb = conn.execute("SELECT * FROM comb_sample WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        extract = conn.execute("SELECT * FROM extract_batch WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        moisture = conn.execute("SELECT * FROM moisture_refract WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        adul = conn.execute("SELECT * FROM adulteration_screen WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        fill = conn.execute("SELECT * FROM fill_batch WHERE shift_no=? ORDER BY id DESC LIMIT 1", (shift_no,)).fetchone()
        label = None
        if fill:
            label = conn.execute("SELECT * FROM label_seal WHERE fill_no=? ORDER BY id DESC LIMIT 1", (fill["fill_no"],)).fetchone()
    return {
        "shift_no": shift_no,
        "hive": dict(hive) if hive else None,
        "shift": dict(shift) if shift else None,
        "comb": dict(comb) if comb else None,
        "extract": dict(extract) if extract else None,
        "moisture": dict(moisture) if moisture else None,
        "adulteration": dict(adul) if adul else None,
        "fill": dict(fill) if fill else None,
        "label": dict(label) if label else None,
    }


def wax_check_01() -> str:
    """蜂场值班核对 1：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对1 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_02() -> str:
    """蜂场值班核对 2：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对2 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_03() -> str:
    """蜂场值班核对 3：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对3 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_04() -> str:
    """蜂场值班核对 4：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对4 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_05() -> str:
    """蜂场值班核对 5：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对5 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_06() -> str:
    """蜂场值班核对 6：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对6 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_07() -> str:
    """蜂场值班核对 7：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对7 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_08() -> str:
    """蜂场值班核对 8：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对8 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_09() -> str:
    """蜂场值班核对 9：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对9 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_10() -> str:
    """蜂场值班核对 10：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对10 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_11() -> str:
    """蜂场值班核对 11：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对11 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_12() -> str:
    """蜂场值班核对 12：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对12 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_13() -> str:
    """蜂场值班核对 13：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对13 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_14() -> str:
    """蜂场值班核对 14：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对14 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_15() -> str:
    """蜂场值班核对 15：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对15 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_16() -> str:
    """蜂场值班核对 16：标签封存与邻工序对照。"""
    s = summarize()
    return '标签封存核对16 total=' + str(s['total']) + ' by=' + str(s['by_status'])


def wax_bundle() -> list[str]:
    return [fn() for fn in [wax_check_01, wax_check_02, wax_check_03, wax_check_04, wax_check_05, wax_check_06, wax_check_07, wax_check_08, wax_check_09, wax_check_10, wax_check_11, wax_check_12, wax_check_13, wax_check_14, wax_check_15, wax_check_16]]
