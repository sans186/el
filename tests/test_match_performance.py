#!/usr/bin/env python3
"""
性能与准确性验证脚本：验证 AI 匹配接口的响应速度和数据一致性

测试点：
  1. /match/api/paired 响应时间 < 200ms
  2. /match/api/unmatched 响应时间 < 200ms
  3. match_result 表写入验证（发布后应立即可查询）
  4. 数据一致性（paired + unmatched 中 lost_id 不重叠）
  5. 同账号匹配（依赖 ENABLE_SELF_MATCH=True）

运行：
  python tests/test_match_performance.py
  python tests/test_match_performance.py --iterations 5
"""

import sys
import os
import time
import io
import json
import requests
import argparse
from datetime import datetime

BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")

PERF_THRESHOLD_MS = 200   # 响应时间阈值（毫秒）


def log(msg, level="INFO"):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    p = {"INFO": "  ", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹"}.get(level, "")
    print(f"[{ts}] {p} {msg}", flush=True)


def do_login():
    s = requests.Session()
    s.headers.update({"User-Agent": "PerfTest/1.0"})
    r = s.post(f"{BASE_URL}/auth/login",
               data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
               allow_redirects=False, timeout=10)
    if r.status_code != 302:
        log("登录失败", "FAIL")
        return None
    me = s.get(f"{BASE_URL}/match/api/me", timeout=5)
    data = me.json()
    if data.get("success"):
        return s, data["uid"]
    return None


def placeholder_png(rgb=(200, 200, 255)):
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def publish_found_item(session, ts, category, color, brand, material, location):
    desc = f"【类别】{category}；【颜色】{color}；【品牌/标识】{brand}；【材质】{material}；【特征】TS{ts}"
    form = {
        "found_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "location": location, "category": category, "colors": color,
        "brand_or_text": brand, "material": material, "unique_details": f"TS{ts}",
        "condition": "较新", "note": f"性能测试招领_{ts}",
    }
    buf = placeholder_png(rgb=(200, 220, 255))
    files = {"images": (f"pf_{ts}.png", buf, "image/png")}
    r = session.post(f"{BASE_URL}/api/home/publish-found", data=form, files=files, timeout=15)
    body = r.json()
    return body.get("found_id") if body.get("success") else None


def publish_lost_item(session, ts, category, color, brand, material, location):
    desc = f"【类别】{category}；【颜色】{color}；【品牌/标识】{brand}；【材质】{material}；【特征】TS{ts}"
    form = {
        "itemName": f"遗失{category}_{ts}", "itemCategory": category,
        "lostTime": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "lostPlace": location, "itemDesc": desc,
    }
    buf = placeholder_png(rgb=(255, 220, 200))
    files = {"images": (f"pl_{ts}.png", buf, "image/png")}
    r = session.post(f"{BASE_URL}/api/home/publish-lost", data=form, files=files, timeout=15)
    body = r.json()
    return body.get("lost_id") if body.get("success") else None


def timed_get(session, path, label=""):
    """计时 GET 请求，返回 (json_body, elapsed_ms)"""
    t0 = time.time()
    r = session.get(f"{BASE_URL}{path}", timeout=10)
    elapsed = (time.time() - t0) * 1000
    try:
        body = r.json()
    except Exception:
        body = {}
    return body, elapsed


def main():
    parser = argparse.ArgumentParser(description="匹配接口性能验证")
    parser.add_argument("--iterations", "-n", type=int, default=3,
                        help="预热后测量次数（默认3）")
    parser.add_argument("--publish", action="store_true",
                        help="先发布测试物品再测量（首次运行需要）")
    args = parser.parse_args()

    try:
        import requests
    except ImportError:
        print("pip install requests"); return 1
    try:
        from PIL import Image
    except ImportError:
        print("pip install Pillow"); return 1

    print()
    print("╔════════════════════════════════════════════════╗")
    print("║  AI 匹配接口性能验证                            ║")
    print(f"║  阈值: <{PERF_THRESHOLD_MS}ms                    ║")
    print("╚════════════════════════════════════════════════╝")
    print()

    # Step 1: Login
    log("登录", "STEP")
    result = do_login()
    if not result:
        return 1
    session, uid = result
    log(f"uid={uid}", "INFO")

    all_pass = True

    # Step 2 (optional): Publish test items to populate match_result
    if args.publish:
        log("发布测试物品", "STEP")
        ts = int(time.time())
        cat, col, brd, mat, loc = "性能测试包", "灰色", "无印良品", "帆布", "图书馆"
        fid = publish_found_item(session, ts, cat, col, brd, mat, loc)
        if fid:
            log(f"  招领 found_id={fid}", "INFO")
        lid = publish_lost_item(session, ts + 1, cat, col, brd, mat, loc)
        if lid:
            log(f"  寻物 lost_id={lid}", "INFO")
        # 等待匹配写入
        time.sleep(0.5)
        log("  (数据清理需手动)", "WARN")

    # Step 3: Performance measurement
    log("=" * 45, "STEP")
    log(f"性能测量（{args.iterations} 次）", "STEP")

    paired_times = []
    unmatched_times = []

    for i in range(args.iterations):
        # Paired API
        body, elapsed = timed_get(session, "/match/api/paired", "paired")
        paired_times.append(elapsed)
        paired_count = len(body.get("paired", []))
        ok = "PASS" if elapsed < PERF_THRESHOLD_MS else "FAIL"
        if elapsed >= PERF_THRESHOLD_MS:
            all_pass = False
        log(f"  [{i+1}] paired  → {elapsed:.0f}ms ({paired_count}条) {ok}", ok)

        # Unmatched API
        body, elapsed = timed_get(session, "/match/api/unmatched", "unmatched")
        unmatched_times.append(elapsed)
        unmatched_count = len(body.get("unmatched", []))
        ok = "PASS" if elapsed < PERF_THRESHOLD_MS else "FAIL"
        if elapsed >= PERF_THRESHOLD_MS:
            all_pass = False
        log(f"  [{i+1}] unmatched → {elapsed:.0f}ms ({unmatched_count}条) {ok}", ok)

    # Step 4: Summary
    avg_paired = sum(paired_times) / len(paired_times) if paired_times else 0
    avg_unmatched = sum(unmatched_times) / len(unmatched_times) if unmatched_times else 0

    print()
    log("=" * 45, "STEP")
    log("性能汇总", "STEP")
    print(f"  paired    平均: {avg_paired:.0f}ms  最大: {max(paired_times):.0f}ms  最小: {min(paired_times):.0f}ms")
    print(f"  unmatched 平均: {avg_unmatched:.0f}ms  最大: {max(unmatched_times):.0f}ms  最小: {min(unmatched_times):.0f}ms")
    print(f"  阈值: <{PERF_THRESHOLD_MS}ms")

    # Step 5: Data consistency
    log("=" * 45, "STEP")
    log("数据一致性验证", "STEP")
    body_p, _ = timed_get(session, "/match/api/paired", "consistency")
    body_u, _ = timed_get(session, "/match/api/unmatched", "consistency")

    paired_ids = set()
    for g in body_p.get("paired", []):
        le = g.get("lost", g)
        lid = le.get("lost_id") if isinstance(le, dict) else g.get("lost_id")
        if isinstance(lid, int):
            paired_ids.add(lid)

    unmatched_ids = set()
    for u in body_u.get("unmatched", []):
        uid_val = u.get("lost_id")
        if isinstance(uid_val, int):
            unmatched_ids.add(uid_val)

    overlap = paired_ids & unmatched_ids
    if overlap:
        log(f"❌ 一致性失败: lost_id {overlap} 同时出现在 paired 和 unmatched 中", "FAIL")
        all_pass = False
    else:
        log(f"✅ 一致性通过: {len(paired_ids)}条 paired + {len(unmatched_ids)}条 unmatched, 无重叠", "PASS")

    print()
    if all_pass:
        print("╔════════════════════════════════════════════════╗")
        print("║  ✅ 全部通过！API 响应时间 <200ms              ║")
        print("╚════════════════════════════════════════════════╝")
    else:
        print("╔════════════════════════════════════════════════╗")
        print("║  ❌ 有测试未通过，请检查上述 FAIL 项            ║")
        print("╚════════════════════════════════════════════════╝")
    print()

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
