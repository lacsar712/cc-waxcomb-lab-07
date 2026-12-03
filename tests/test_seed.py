# -*- coding: utf-8 -*-
import os
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("WAXCOMB_DATA", str(ROOT / ".testdata"))

from db import ensure_db, connect  # noqa: E402
from seed import seed_data  # noqa: E402


def test_seed_has_main_chain_rows():
    ensure_db()
    seed_data()
    with connect() as conn:
        assert conn.execute("SELECT COUNT(*) c FROM hive_registry").fetchone()["c"] >= 4
        assert conn.execute("SELECT COUNT(*) c FROM harvest_shift").fetchone()["c"] >= 3
        assert conn.execute("SELECT COUNT(*) c FROM label_seal").fetchone()["c"] >= 1
