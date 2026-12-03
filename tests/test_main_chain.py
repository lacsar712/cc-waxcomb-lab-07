# -*- coding: utf-8 -*-
import os
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("WAXCOMB_DATA", str(ROOT / ".testdata2"))

from auth import login  # noqa: E402
from seed import seed_data  # noqa: E402
from services import hive_svc, harvest_svc, hive_gate  # noqa: E402
from services.policy import policy_bundle  # noqa: E402


def test_login_and_policy():
    seed_data()
    assert login("dispatcher", "waxcomb")
    pb = policy_bundle()
    assert "hive_registry" in pb["allowed_status"]


def test_create_hive_and_snapshot():
    seed_data()
    item = hive_svc.create_item(
        {"hive_no": "HV-TEST-99", "yard": "测试场", "frames": 20, "status": "正式"},
        "dispatcher",
    )
    assert item["hive_no"] == "HV-TEST-99"
    harvest = harvest_svc.create_item(
        {"shift_no": "SH-TEST-99", "hive_no": "HV-TEST-99", "target_baum": 42, "status": "待开"},
        "dispatcher",
    )
    assert harvest["shift_no"] == "SH-TEST-99"
    snap = hive_gate.snapshot("SH-TEST-99")
    assert snap["shift"]["shift_no"] == "SH-TEST-99"
