#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""race_wc_label_07 · SH-勐腊-04 两路贴标员并发抢打签 + 五页对读验收脚本。

按工单顺序走五页：标签封存 → 灌装批 → 掺假筛查 → 水分折射 → 蜂群册。
两路贴标员（labeler07a / labeler07b，各自会话）在同一班次对同一灌装批
并点「封存打签」，核验：

1. 事故批 SH-勐腊-04 / FL-勐腊-04（待灌）：单签尝试与两路并发均被拒
   （400 + 拒因含「未灌装」），正式行零增，灌装全程仍待灌；
2. 已灌争用批 SH-勐腊-04-RACE / FL-勐腊-04-RACE（已完成）：两路并发
   恰好一路成功、一路被单轨闸拒，label_seal 仅一条已封存正式行；
3. 五个 HTML 页（带登录会话）与对应 API/联读均可达且数据对读一致；
4. 拒因写入 audit_log（action=seal_rejected），可追溯。

退出码 0 = 全部验收通过；非 0 = 有红。脚本兼容修复前基线（会如实报红）。
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parent.parent if HERE.parent.name == "scripts" else HERE.parent
sys.path.insert(0, str(ROOT / "backend"))

DATA_DIR = Path(os.environ.get("RACE_DATA", "/tmp/race_wc_label_07_data"))
shutil.rmtree(DATA_DIR, ignore_errors=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)
os.environ["WAXCOMB_DATA"] = str(DATA_DIR)
os.environ.setdefault("WAXCOMB_FRONTEND", str(ROOT / "frontend"))

import requests  # noqa: E402
from waitress import serve  # noqa: E402
from app_factory import create_app  # noqa: E402
from db import connect, ensure_db  # noqa: E402
from auth import _hash, ensure_users  # noqa: E402

SHIFT = "SH-勐腊-04"
PENDING_FILL = "FL-勐腊-04"
RACE_SHIFT = "SH-勐腊-04-RACE"
DONE_RACE_FILL = "FL-勐腊-04-RACE"

CHECKS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return int(port)


def _insert_chain(conn, shift: str, hive: str, fill_no: str, fill_status: str) -> None:
    ts = "2026-12-04T03:30:00+08:00"
    conn.execute(
        "INSERT INTO hive_registry(hive_no,yard,frames,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (hive, "勐腊坝", 22.0, "正式", f"{shift} 主群", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO harvest_shift(shift_no,hive_no,target_baum,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (shift, hive, 42.0, "已收工", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO comb_sample(sample_no,shift_no,cells_pct,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (f"CB-{shift[-2:]}", shift, 86.0, "已抽", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO extract_batch(extract_no,shift_no,kg,gap_hours,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?,?)",
        (f"EX-{shift[-2:]}", shift, 310.0, 80.0, "已落桶", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO moisture_refract(refract_no,shift_no,brix,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (f"MR-{shift[-2:]}", shift, 18.6, "已测", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO adulteration_screen(screen_no,shift_no,flag,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (f"AD-{shift[-2:]}", shift, "无异常", "已清", "seed", "seed", ts, ts),
    )
    conn.execute(
        "INSERT INTO fill_batch(fill_no,shift_no,liters,status,note,actor,created_at,updated_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (fill_no, shift, 120.0, fill_status, "争用/事故批次", "seed", ts, ts),
    )


def seed_scenario() -> None:
    ensure_db()
    ensure_users()
    with connect() as conn:
        for u in ("labeler07a", "labeler07b"):
            conn.execute(
                "INSERT OR IGNORE INTO users(username,password,role) VALUES (?,?,?)",
                (u, _hash("waxcomb"), "dispatcher"),
            )
        _insert_chain(conn, SHIFT, "HV-勐腊-04", PENDING_FILL, "待灌")
        _insert_chain(conn, RACE_SHIFT, "HV-勐腊-04竞", DONE_RACE_FILL, "待灌")
        conn.commit()


def main() -> int:
    port = int(os.environ.get("RACE_PORT") or free_port())
    base = f"http://127.0.0.1:{port}"
    seed_scenario()
    app = create_app()
    server = threading.Thread(
        target=lambda: serve(app, host="127.0.0.1", port=port, threads=8),
        name="race-waitress",
        daemon=True,
    )
    server.start()

    for _ in range(60):
        try:
            r = requests.get(base + "/login", timeout=2)
            if r.status_code == 200:
                break
        except requests.RequestException:
            time.sleep(0.25)
    else:
        check("服务器启动 /login", False, "60 次轮询未就绪")
        return _report()

    def login(user: str) -> requests.Session:
        s = requests.Session()
        r = s.post(base + "/api/login", json={"username": user, "password": "waxcomb"}, timeout=10)
        assert r.status_code == 200, r.text
        return s

    sa = login("labeler07a")
    sb = login("labeler07b")
    sd = login("dispatcher")

    def get_json(s: requests.Session, path: str):
        r = s.get(base + path, timeout=15)
        ct = r.headers.get("content-type", "")
        return r.status_code, (r.json() if ct.startswith("application/json") else r.text)

    def post_json(s: requests.Session, path: str, body: dict):
        r = s.post(base + path, json=body, timeout=15)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, {"_text": r.text}

    # ========== 第 1 页：标签封存 ==========
    print("\n=== 五页走查 1/5 · 标签封存 ===")
    r = sa.get(base + "/labels.html", timeout=10)
    check("标签封存页 GET /labels.html（已登录）", r.status_code == 200 and "标签封存" in r.text, f"http={r.status_code}")

    code, labels = get_json(sa, "/api/labels")
    label_count_before = len(labels.get("items", [])) if code == 200 else -1
    check("标签列表 API 可读", code == 200 and isinstance(labels.get("items"), list), f"http={code} count={label_count_before}")

    code, snap = get_json(sa, f"/api/gate/snapshot?shift_no={requests.utils.quote(SHIFT)}")
    seal = next((c for c in snap.get("readiness", {}).get("checks", []) if c["code"] == "seal_label"), {})
    check("齐套灯 seal_label 对 SH-勐腊-04 判阻断", code == 200 and seal.get("ok") is False, seal.get("detail", ""))
    check("齐套灯拒因含未灌装+待灌态", "未灌装" in seal.get("detail", "") and "待灌" in seal.get("detail", ""), seal.get("detail", ""))
    track = snap.get("label_track") or {}
    check("快照挂正式单轨 label_track", track.get("mode") == "official_single" and track.get("sealable") is False,
          json.dumps(track, ensure_ascii=False))

    # 事故动作：待灌批直接点封存打签（标签席甲）
    code, body = post_json(sa, "/api/labels", {
        "label_no": "LB-勐腊-04-事故签", "fill_no": PENDING_FILL,
        "batch_code": "WX-ML04-2026", "status": "已封存", "note": "标签台打出封存签",
    })
    reason = body.get("error", "") if isinstance(body, dict) else ""
    check("待灌批单点封存被拒 HTTP400 且读拒因", code == 400 and "未灌装" in reason, f"http={code} reason={reason}")

    code, labels2 = get_json(sa, "/api/labels")
    incident_sealed = [x for x in labels2.get("items", []) if x.get("fill_no") == PENDING_FILL and x.get("status") == "已封存"]
    check("拒后标签列表正式封存零增、列表不涨",
          code == 200 and len(labels2.get("items", [])) == label_count_before and not incident_sealed,
          f"before={label_count_before} after={len(labels2.get('items', []))} sealed={len(incident_sealed)}")

    # ========== 第 2 页：灌装批 ==========
    print("\n=== 五页走查 2/5 · 灌装批 ===")
    r = sa.get(base + "/fills.html", timeout=10)
    check("灌装批页 GET /fills.html（已登录）", r.status_code == 200 and "灌装批" in r.text, f"http={r.status_code}")
    code, fills = get_json(sa, "/api/fills")
    pending = next((f for f in fills.get("items", []) if f["fill_no"] == PENDING_FILL), None)
    check("灌装详情对读：FL-勐腊-04 仍为待灌", code == 200 and pending is not None and pending["status"] == "待灌",
          f"status={pending['status'] if pending else '缺失'}")
    code, fsnap = get_json(sa, f"/api/gate/snapshot?shift_no={requests.utils.quote(SHIFT)}")
    fcard = next((c for c in fsnap.get("readiness", {}).get("checks", []) if c["code"] == "fill"), {})
    check("灌装齐套卡反映上游三项已齐", fcard.get("ok") is True, fcard.get("detail", ""))

    # ========== 第 3 页：掺假筛查 ==========
    print("\n=== 五页走查 3/5 · 掺假筛查 ===")
    r = sa.get(base + "/adulterations.html", timeout=10)
    check("掺假筛查页 GET /adulterations.html（已登录）", r.status_code == 200 and "掺假" in r.text, f"http={r.status_code}")
    code, aduls = get_json(sa, "/api/adulterations")
    ad = next((a for a in aduls.get("items", []) if a["screen_no"] == "AD-04"), None)
    check("掺假记录 AD-04（SH-勐腊-04）已清", code == 200 and ad is not None and ad["status"] == "已清",
          f"status={ad['status'] if ad else '缺失'}")

    # ========== 第 4 页：水分折射 ==========
    print("\n=== 五页走查 4/5 · 水分折射 ===")
    r = sa.get(base + "/moistures.html", timeout=10)
    check("水分折射页 GET /moistures.html（已登录）", r.status_code == 200 and "水分" in r.text, f"http={r.status_code}")
    code, moists = get_json(sa, "/api/moistures")
    mr = next((m for m in moists.get("items", []) if m["refract_no"] == "MR-04"), None)
    check("水分记录 MR-04（SH-勐腊-04）已测 18.6", code == 200 and mr is not None and mr["status"] == "已测",
          f"status={mr['status'] if mr else '缺失'}")

    # ========== 第 5 页：蜂群册 ==========
    print("\n=== 五页走查 5/5 · 蜂群册 ===")
    r = sa.get(base + "/hives.html", timeout=10)
    check("蜂群册页 GET /hives.html（已登录）", r.status_code == 200 and "蜂群" in r.text, f"http={r.status_code}")
    code, hives = get_json(sa, "/api/hives")
    hv = next((h for h in hives.get("items", []) if h["hive_no"] == "HV-勐腊-04"), None)
    check("蜂群 HV-勐腊-04 正式在册", code == 200 and hv is not None and hv["status"] == "正式",
          f"status={hv['status'] if hv else '缺失'}")

    # ========== 争用 1：事故待灌批两路并点（都应被灌装闸拒） ==========
    print("\n=== 争用 1 · SH-勐腊-04 待灌批两路贴标员并点 ===")
    barrier = threading.Barrier(2)
    race1: list[tuple[str, int, str]] = []
    rlock = threading.Lock()

    def race_pending(s: requests.Session, actor: str, label_no: str) -> None:
        barrier.wait()
        code, body = post_json(s, "/api/labels", {
            "label_no": label_no, "fill_no": PENDING_FILL,
            "batch_code": "WX-RACE-07", "status": "已封存", "note": "两路抢打签-待灌",
        })
        msg = body.get("error", "") if isinstance(body, dict) else str(body)
        with rlock:
            race1.append((actor, code, msg))

    t1 = threading.Thread(target=race_pending, args=(sa, "贴标员-甲", "LB-R07-待灌-甲"))
    t2 = threading.Thread(target=race_pending, args=(sb, "贴标员-乙", "LB-R07-待灌-乙"))
    t1.start(); t2.start(); t1.join(30); t2.join(30)
    print("race-pending outcomes:", race1)
    check("待灌争用两路均被拒（400+未灌装）", len(race1) == 2 and all(c == 400 and "未灌装" in m for _, c, m in race1), str(race1))
    with connect() as conn:
        n = conn.execute("SELECT COUNT(*) c FROM label_seal WHERE fill_no=?", (PENDING_FILL,)).fetchone()["c"]
    check("待灌事故批标签表零行", n == 0, f"rows={n}")

    # ========== 争用 2：已灌批两路并点（恰一路成功，单轨） ==========
    print("\n=== 争用 2 · SH-勐腊-04-RACE 已完成批两路并点（单轨） ===")
    code, fills = get_json(sd, "/api/fills")
    done_fill = next(f for f in fills["items"] if f["fill_no"] == DONE_RACE_FILL)
    for target in ("灌装中", "已完成"):
        code, body = post_json(sd, f"/api/fills/{done_fill['id']}/status", {"status": target})
        check(f"灌装推进 {target}（正向不堵）", code == 200, f"http={code} body={body}")

    barrier2 = threading.Barrier(2)
    race2: list[tuple[str, int, str]] = []

    def race_done(s: requests.Session, actor: str, label_no: str) -> None:
        barrier2.wait()
        code, body = post_json(s, "/api/labels", {
            "label_no": label_no, "fill_no": DONE_RACE_FILL,
            "batch_code": "WX-RACE-07-DONE", "status": "已封存", "note": "两路抢打签-已灌",
        })
        msg = body.get("error", "") if isinstance(body, dict) else str(body)
        with rlock:
            race2.append((actor, code, msg))

    t3 = threading.Thread(target=race_done, args=(sa, "贴标员-甲", "LB-R07-已灌-甲"))
    t4 = threading.Thread(target=race_done, args=(sb, "贴标员-乙", "LB-R07-已灌-乙"))
    t3.start(); t4.start(); t3.join(30); t4.join(30)
    print("race-done outcomes:", race2)
    wins = [r for r in race2 if r[1] == 200]
    losses = [r for r in race2 if r[1] in (400, 409)]
    check("已灌争用恰一路打签成功", len(wins) == 1, str(race2))
    check("败者收到单轨拒因", len(losses) == 1 and ("单轨" in losses[0][2] or "已有正式封存" in losses[0][2]), str(race2))
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT id,label_no,status,actor FROM label_seal WHERE fill_no=? ORDER BY id", (DONE_RACE_FILL,)).fetchall()]
        fill_now = conn.execute("SELECT status FROM fill_batch WHERE fill_no=?", (PENDING_FILL,)).fetchone()["status"]
        rej = conn.execute("SELECT COUNT(*) c FROM audit_log WHERE action='seal_rejected'").fetchone()["c"]
    sealed = [r for r in rows if r["status"] == "已封存"]
    check("已灌批正式封存行唯一（双落杜绝）", len(sealed) == 1, f"rows={rows}")
    check("事故批灌装态全程仍为待灌", fill_now == "待灌", f"fill={fill_now}")
    check("拒因已入审计账册 seal_rejected", rej >= 3, f"seal_rejected={rej}")

    return _report()


def _report() -> int:
    passed = sum(1 for _, ok, _ in CHECKS if ok)
    failed = len(CHECKS) - passed
    print("\n" + "=" * 64)
    print(f"race_wc_label_07 验收：{passed} 通过 / {failed} 失败")
    for name, ok, detail in CHECKS:
        if not ok:
            print(f"  红项：{name} — {detail}")
    print("RACE_WC_LABEL_07_RESULT:", "PASS" if failed == 0 else "FAIL")
    print("=" * 64)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
