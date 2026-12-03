# -*- coding: utf-8 -*-
"""蜂巢脾蜜检台 · 摇蜜落桶（养蜂主链，非渥堆/色牢度/冷链同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM extract_batch ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM extract_batch WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待摇')
    data.setdefault("note", '')
    data.setdefault("actor", 'system')
    data.setdefault("gap_hours", 0)
    if data.get("extract_no") in (None, ""):
        raise ValueError("extract_no不能为空")
    if data.get("shift_no") in (None, ""):
        raise ValueError("shift_no不能为空")
    if data.get("kg") in (None, ""):
        raise ValueError("kg不能为空")
    if data.get("gap_hours") in (None, ""):
        raise ValueError("gap_hours不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["kg"] = float(data["kg"])
    data["gap_hours"] = float(data["gap_hours"])

    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    if 'actor' in ['extract_no', 'shift_no', 'kg', 'gap_hours', 'status', 'note', 'actor', 'created_at', 'updated_at']:
        data["actor"] = actor or data.get("actor") or "system"
    cols = ['extract_no', 'shift_no', 'kg', 'gap_hours', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO extract_batch (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("extract_batch", item_id, "create", "摇蜜落桶写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("extract_batch", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE extract_batch SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("extract_batch", item_id, "status", transition_note("extract_batch", str(old.get("status")), status), actor)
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
    return {"title": "摇蜜落桶", "total": len(rows), "by_status": by}


def page_bundle() -> dict[str, Any]:
    return {
        "service": "extract_svc.py",
        "title": "摇蜜落桶",
        "table": "extract_batch",
        "summary": summarize(),
        "note": "摇蜜落桶写口只服务本工序；下游可读须走 hive_gate 联读。",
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
    """蜂场值班核对 1：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对1 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_02() -> str:
    """蜂场值班核对 2：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对2 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_03() -> str:
    """蜂场值班核对 3：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对3 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_04() -> str:
    """蜂场值班核对 4：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对4 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_05() -> str:
    """蜂场值班核对 5：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对5 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_06() -> str:
    """蜂场值班核对 6：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对6 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_07() -> str:
    """蜂场值班核对 7：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对7 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_08() -> str:
    """蜂场值班核对 8：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对8 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_09() -> str:
    """蜂场值班核对 9：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对9 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_10() -> str:
    """蜂场值班核对 10：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对10 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_11() -> str:
    """蜂场值班核对 11：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对11 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_12() -> str:
    """蜂场值班核对 12：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对12 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_13() -> str:
    """蜂场值班核对 13：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对13 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_14() -> str:
    """蜂场值班核对 14：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对14 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_15() -> str:
    """蜂场值班核对 15：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对15 total=' + str(s['total']) + ' by=' + str(s['by_status'])

def wax_check_16() -> str:
    """蜂场值班核对 16：摇蜜落桶与邻工序对照。"""
    s = summarize()
    return '摇蜜落桶核对16 total=' + str(s['total']) + ' by=' + str(s['by_status'])


def wax_bundle() -> list[str]:
    return [fn() for fn in [wax_check_01, wax_check_02, wax_check_03, wax_check_04, wax_check_05, wax_check_06, wax_check_07, wax_check_08, wax_check_09, wax_check_10, wax_check_11, wax_check_12, wax_check_13, wax_check_14, wax_check_15, wax_check_16]]
