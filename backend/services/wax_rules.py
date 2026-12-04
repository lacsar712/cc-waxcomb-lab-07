# -*- coding: utf-8 -*-
"""蜂场主链 readiness：把联读快照翻成中文可点结论。"""
from __future__ import annotations
from typing import Any
from services.policy import (
    MIN_EXTRACT_GAP_HOURS,
    can_extract,
    can_open_fill,
    can_open_harvest,
    can_refract,
    can_sample_comb,
    can_screen_adulteration,
    can_seal_label,
)


def _st(row: dict[str, Any] | None, key: str = "status") -> str | None:
    if not row:
        return None
    return str(row.get(key) or "") or None


def readiness_from_snapshot(snap: dict[str, Any]) -> dict[str, Any]:
    hive = snap.get("hive") or {}
    shift = snap.get("shift") or {}
    comb = snap.get("comb") or {}
    extract = snap.get("extract") or {}
    moisture = snap.get("moisture") or {}
    adul = snap.get("adulteration") or {}
    fill = snap.get("fill") or {}
    label = snap.get("label") or {}

    checks: list[dict[str, Any]] = []
    harv_ok, harv_msg = can_open_harvest(_st(hive))
    checks.append({"code": "open_harvest", "title": "可否开班次", "ok": harv_ok, "detail": harv_msg})

    comb_ok, comb_msg = can_sample_comb(_st(hive), _st(shift))
    checks.append({"code": "sample_comb", "title": "可否抽巢脾", "ok": comb_ok, "detail": comb_msg})

    gap = float(extract.get("gap_hours") or 0) if extract else 0.0
    ext_ok, ext_msg = can_extract(_st(comb), gap, _st(extract))
    checks.append({"code": "extract", "title": "可否摇蜜", "ok": ext_ok, "detail": ext_msg})

    ref_ok, ref_msg = can_refract(_st(hive), _st(moisture))
    checks.append({"code": "refract", "title": "可否折射", "ok": ref_ok, "detail": ref_msg})

    scr_ok, scr_msg = can_screen_adulteration(_st(moisture))
    checks.append({"code": "adulteration", "title": "可否筛查", "ok": scr_ok, "detail": scr_msg})

    fill_ok, fill_msg = can_open_fill(
        _st(adul),
        _st(comb) == "已抽",
        _st(moisture) == "已测",
        _st(adul) in ("已清", "退蜜"),
    )
    checks.append({"code": "fill", "title": "可否灌装", "ok": fill_ok, "detail": fill_msg})

    seal_ok, seal_msg = can_seal_label(_st(fill), _st(adul), _st(label))
    official_label = snap.get("official_label") or None
    if official_label and str(official_label.get("status") or "") == "已封存":
        # Track A 单轨：该灌装批已有正式封存行，齐套灯与 label_svc 写口闸同判
        # 「不可再封」，杜绝灯显绿而写口拒的假绿（即使最新一行是草稿/作废）。
        seal_ok = False
        seal_msg = (
            f"灌装批 {fill.get('fill_no') or official_label.get('fill_no') or '?'} "
            f"已有正式封存标签「{official_label.get('label_no')}」：同批打签单轨，禁止重复封存"
        )
    elif not seal_ok and fill:
        # f07/wl：拒因必须把灌装批号与当前灌装态带到齐套灯上，
        # 标签席一眼认出「待灌」而非泛泛的「未灌装」，杜绝把待灌涂成可打签绿。
        seal_msg = (
            f"{seal_msg}（灌装批 {fill.get('fill_no') or '?'} "
            f"当前状态「{_st(fill) or '未知'}」）"
        )
    checks.append({"code": "seal_label", "title": "可否封标签", "ok": seal_ok, "detail": seal_msg})

    checks.append({
        "code": "extract_gap",
        "title": "摇蜜间隔",
        "ok": (not extract) or gap >= MIN_EXTRACT_GAP_HOURS or _st(extract) != "已落桶",
        "detail": f"最近间隔 {gap}h，下限 {MIN_EXTRACT_GAP_HOURS}h" if extract else "尚无摇蜜记录",
    })

    blocked = [c for c in checks if not c["ok"]]
    return {
        "shift_no": snap.get("shift_no"),
        "ready_count": sum(1 for c in checks if c["ok"]),
        "blocked_count": len(blocked),
        "checks": checks,
        "blocked": blocked,
        "summary_zh": ("主链可继续" if not blocked else "；".join(c["detail"] for c in blocked[:4])),
    }
