# -*- coding: utf-8 -*-
"""蜂场状态策略（蜜检语义，非扣留/贯验/渥堆/色牢度）。"""
from __future__ import annotations
from typing import Any

ALLOWED_STATUS = {
    "hive_registry": {"草稿", "正式", "休蜂"},
    "harvest_shift": {"待开", "采蜜中", "已收工"},
    "comb_sample": {"未抽", "已抽"},
    "extract_batch": {"待摇", "已落桶"},
    "moisture_refract": {"未测", "已测"},
    "adulteration_screen": {"未清", "可疑", "已清", "退蜜"},
    "fill_batch": {"待灌", "灌装中", "已完成", "已出库"},
    "label_seal": {"草稿", "已封存", "作废"},
}

PAGE_HINTS = {
    "hives": "草稿蜂群禁开采蜜班次、禁开水分折射。",
    "harvests": "采蜜中禁改目标波美度；休蜂蜂群禁开班次。",
    "combs": "休蜂期禁抽巢脾；未抽禁摇蜜落桶。",
    "extracts": "摇蜜间隔未满禁再摇；未抽禁落桶。",
    "moistures": "未测禁掺假筛查；草稿蜂群禁折射。",
    "adulterations": "未清或可疑禁灌装；退蜜禁封标签。",
    "fills": "未灌装禁打标签；三项未齐禁灌装。",
    "labels": "草稿不得冒充已封存；已封存禁回改草稿。",
}

MIN_EXTRACT_GAP_HOURS = 72.0
TARGET_BAUM_BAND = (38.0, 45.0)
BRIX_BAND = (15.0, 22.0)

# f07/wl 标签单轨（Track A 正式轨）：只有这些灌装态算「已灌」，才可挂已封存签；
# 「待灌」一律剔出标签可打集合。齐套灯、label_svc 写口、hive_gate 联读共用此口径。
FILL_SEALABLE_STATUSES = ("灌装中", "已完成")
FILL_PAST_PENDING_STATUSES = ("灌装中", "已完成", "已出库")
LABEL_OFFICIAL_STATUS = "已封存"
LABEL_DRAFT_STATUS = "草稿"
LABEL_VOID_STATUS = "作废"


def fill_is_sealed_state(status: str | None) -> bool:
    return status in FILL_SEALABLE_STATUSES


def can_rollback_fill(old_status: str | None, new_status: str) -> tuple[bool, str]:
    """已灌键烙进蜂群切流账册后拒回刷：越过「待灌」的灌装进度不得退回待灌。"""
    if old_status in FILL_PAST_PENDING_STATUSES and new_status == "待灌":
        return False, (
            f"灌装批已进入「{old_status}」，已灌键拒回刷「待灌」，"
            "灌装进度不可回退（否则标签册与灌装进度对不上）"
        )
    return True, "灌装状态可变更"


def validate_status(table: str, status: str) -> None:
    allowed = ALLOWED_STATUS.get(table)
    if not allowed:
        raise ValueError(f"未知表 {table}")
    if status not in allowed:
        raise ValueError(f"状态「{status}」非法，允许：{' / '.join(sorted(allowed))}")


def transition_note(table: str, old: str, new: str) -> str:
    return f"{table} 从 {old} 改为 {new}；班次联读须重算。"


def assert_target_baum(value: float) -> None:
    lo, hi = TARGET_BAUM_BAND
    if value < lo or value > hi:
        raise ValueError(f"目标波美须在 {lo}～{hi} 工艺带内")


def assert_brix(value: float) -> None:
    lo, hi = BRIX_BAND
    if value < lo or value > hi:
        raise ValueError(f"糖度须在 {lo}～{hi} 可记档")


def can_open_harvest(hive_status: str | None) -> tuple[bool, str]:
    if hive_status in (None, "草稿"):
        return False, "蜂群未建档禁开采蜜班次"
    if hive_status == "休蜂":
        return False, "休蜂期禁开采蜜班次"
    return True, "可开采蜜班次"


def can_sample_comb(hive_status: str | None, shift_status: str | None) -> tuple[bool, str]:
    if hive_status == "休蜂":
        return False, "休蜂期禁抽巢脾"
    if shift_status not in ("采蜜中", "已收工"):
        return False, "班次未开工禁抽巢脾"
    return True, "可抽巢脾"


def can_extract(comb_status: str | None, gap_hours: float, extract_status: str | None) -> tuple[bool, str]:
    if comb_status != "已抽":
        return False, "巢脾未抽禁摇蜜落桶"
    if extract_status == "已落桶" and gap_hours < MIN_EXTRACT_GAP_HOURS:
        return False, f"距上次摇蜜不足 {MIN_EXTRACT_GAP_HOURS}h 禁再摇"
    return True, "可摇蜜落桶"


def can_refract(hive_status: str | None, moisture_status: str | None) -> tuple[bool, str]:
    if hive_status == "草稿":
        return False, "草稿蜂群禁开水分折射"
    return True, "可开水分折射"


def can_screen_adulteration(moisture_status: str | None) -> tuple[bool, str]:
    if moisture_status != "已测":
        return False, "水分未测禁掺假筛查"
    return True, "可开掺假筛查"


def can_open_fill(adul_status: str | None, comb_ok: bool, moisture_ok: bool, screen_ok: bool) -> tuple[bool, str]:
    if adul_status in (None, "未清", "可疑"):
        return False, "掺假未清禁立灌装批"
    if not (comb_ok and moisture_ok and screen_ok):
        return False, "巢脾/水分/掺假三项未齐禁灌装"
    return True, "可立灌装批"


def can_seal_label(fill_status: str | None, adul_status: str | None, label_status: str | None) -> tuple[bool, str]:
    if adul_status == "退蜜":
        return False, "退蜜判定禁封标签"
    if fill_status not in FILL_SEALABLE_STATUSES:
        return False, "未灌装禁打标签封存"
    if label_status == LABEL_OFFICIAL_STATUS:
        return False, "已封存禁回改草稿标签"
    return True, "可封存标签"


def policy_bundle() -> dict[str, Any]:
    return {
        "allowed_status": {k: sorted(v) for k, v in ALLOWED_STATUS.items()},
        "page_hints": [{"slug": k, "hint": v} for k, v in PAGE_HINTS.items()],
        "min_extract_gap_hours": MIN_EXTRACT_GAP_HOURS,
        "target_baum_band": list(TARGET_BAUM_BAND),
        "brix_band": list(BRIX_BAND),
        "note": "本台不使用扣留匣/齐套贯验/放行证/轧染/渥堆/溶样插标语义。",
    }
