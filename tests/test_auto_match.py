#!/usr/bin/env python3
"""
后台自动匹配验证脚本：验证发布后系统自动触发匹配并持久化

核心验证点：
  - 发布招领/寻物后，系统**自动**在 publish 接口内部触发匹配计算
  - 匹配结果**自动**写入 match_result 表（无需手动调用任何触发接口）
  - 前端查询 /match/api/paired 能**直接**读到已持久化的匹配结果

运行：
  python tests/test_auto_match.py
  python tests/test_auto_match.py --verbose     # 打印 API 响应详情
"""

import sys, os, time, io, json, requests, argparse
from datetime import datetime
from typing import Optional

# ═══════════════════════════════════════════════
BASE_URL      = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")
POLL_MAX      = 12
POLL_SEC      = 1.0
VERBOSE       = False

# ═══════════════════════════════════════════════
pass_count = 0
fail_count = 0

def ok(msg):
    global pass_count; pass_count += 1
    print(f"  ✅ {msg}", flush=True)

def fail(msg):
    global fail_count; fail_count += 1
    print(f"  ❌ {msg}", flush=True)

def info(msg):
    print(f"  📋 {msg}", flush=True)

def step(n, title):
    print(f"\n{'─'*50}\n▶ 步骤 {n}: {title}\n{'─'*50}", flush=True)

def api_log(label, resp, body=None):
    if not VERBOSE: return
    print(f"    [{label}] HTTP {resp.status_code}", flush=True)
    if body:
        print(f"    [{label}] {json.dumps(body, ensure_ascii=False)[:400]}", flush=True)

# ═══════════════════════════════════════════════

def login() -> Optional[tuple]:
    s = requests.Session()
    s.headers.update({"User-Agent": "AutoMatchTest/1.0"})
    r = s.post(f"{BASE_URL}/auth/login",
               data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
               allow_redirects=False, timeout=10)
    if r.status_code != 302:
        fail(f"登录失败 HTTP {r.status_code}")
        return None
    me = s.get(f"{BASE_URL}/match/api/me", timeout=5).json()
    if not me.get("success"):
        fail("获取用户信息失败")
        return None
    uid = me["uid"]
    ok(f"登录成功 uid={uid}")
    return s, uid

# ═══════════════════════════════════════════════

def make_data():
    ts = int(time.time())
    return {
        "ts": ts, "category": "黑色双肩包", "color": "黑色",
        "brand": "Nike", "material": "尼龙", "location": "图书馆二楼",
        "feature": f"拉链标记AT{ts}",
        "found_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "lost_time":  datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "found_desc": (
            f"【类别】黑色双肩包；【颜色】黑色；【品牌/标识】Nike；"
            f"【材质】尼龙；【特征】拉链标记AT{ts}；【成色】九成新"
        ),
        "lost_desc": (
            f"【类别】黑色双肩包；【颜色】黑色；【品牌/标识】Nike；"
            f"【材质】尼龙；【特征】拉链标记AT{ts}；【成色】较新"
        ),
        "found_name": f"自动匹配测试_招领_{ts}",
        "lost_name":  f"遗失黑色双肩包_{ts}",
    }

def png():
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (80, 80), (200, 220, 255)).save(buf, "PNG")
    buf.seek(0)
    return buf

# ═══════════════════════════════════════════════

def publish_found(s, d) -> Optional[int]:
    form = {
        "found_time": d["found_time"], "location": d["location"],
        "category": d["category"], "colors": d["color"],
        "brand_or_text": d["brand"], "material": d["material"],
        "unique_details": d["feature"], "condition": "九成新",
        "note": d["found_name"],
    }
    files = {"images": (f"at_{d['ts']}.png", png(), "image/png")}
    r = s.post(f"{BASE_URL}/api/home/publish-found", data=form, files=files, timeout=15)
    b = r.json()
    api_log("publish_found", r, b)
    if not b.get("success"): return None
    fid = b.get("found_id", 0)
    mc = b.get("match_count", len(b.get("matches", [])))
    info(f"found_id={fid}  匹配到 {mc} 条寻物（后台自动触发）")
    return fid if fid > 0 else None

def publish_lost(s, d) -> Optional[tuple]:
    form = {
        "itemName": d["lost_name"], "itemCategory": d["category"],
        "lostTime": d["lost_time"], "lostPlace": d["location"],
        "itemDesc": d["lost_desc"],
    }
    files = {"images": (f"al_{d['ts']}.png", png(), "image/png")}
    r = s.post(f"{BASE_URL}/api/home/publish-lost", data=form, files=files, timeout=15)
    b = r.json()
    api_log("publish_lost", r, b)
    if not b.get("success"): return None
    lid = b.get("lost_id", 0)
    matches = b.get("matches", [])
    mc = b.get("match_count", len(matches))
    max_score = max((m.get("score", 0) for m in matches), default=0)
    info(f"lost_id={lid}  即时匹配数={mc}  max_score={max_score:.4f}")
    if VERBOSE:
        for m in matches:
            info(f"  ↳ found_id={m.get('found_id')} score={m.get('score'):.4f} reason={m.get('match_reason','')}")
    return (lid, matches, max_score) if lid > 0 else None

# ═══════════════════════════════════════════════
# 核心：轮询 /match/api/paired，验证后台已持久化
# ═══════════════════════════════════════════════

def poll_paired(s, lost_id, expected_found_id=None) -> Optional[dict]:
    """
    轮询 /match/api/paired。
    不调用任何匹配触发接口 — 完全依赖后台在 publish 时已写入 match_result。
    """
    for i in range(POLL_MAX):
        r = s.get(f"{BASE_URL}/match/api/paired", timeout=10)
        b = r.json()
        api_log(f"poll_paired[{i+1}]", r, b)

        if not b.get("success"):
            info(f"轮询 {i+1}/{POLL_MAX}: API 返回 success=false")
            time.sleep(POLL_SEC)
            continue

        paired = b.get("paired", [])
        visible = []
        for g in paired:
            le = g.get("lost", g)
            lid = le.get("lost_id") if isinstance(le, dict) else g.get("lost_id")
            visible.append(lid)

        info(f"轮询 {i+1}/{POLL_MAX}: paired={len(paired)}条 lost_ids={visible}")

        for g in paired:
            le = g.get("lost", g)
            glid = le.get("lost_id") if isinstance(le, dict) else g.get("lost_id")
            if glid == lost_id:
                top_sim = g.get("top_similarity", 0)
                matches = g.get("matches", [])
                found_ids = [m.get("found_id") for m in matches]
                info(f"  ✅ 找到! lost_id={lost_id} matches={len(matches)}条 top_sim={top_sim:.4f}")
                info(f"     found_ids={found_ids}")
                if expected_found_id and expected_found_id in found_ids:
                    info(f"     expected found_id={expected_found_id} ✓ 在匹配列表中")
                return g

        time.sleep(POLL_SEC)

    return None

# ═══════════════════════════════════════════════

def check_unmatched(s, lost_id):
    r = s.get(f"{BASE_URL}/match/api/unmatched", timeout=10)
    b = r.json()
    api_log("unmatched", r, b)
    ids = {u.get("lost_id") for u in b.get("unmatched", []) if isinstance(u.get("lost_id"), int)}
    return lost_id not in ids

# ═══════════════════════════════════════════════

def main():
    global VERBOSE
    parser = argparse.ArgumentParser(description="后台自动匹配验证")
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()
    VERBOSE = args.verbose

    print()
    print("╔══════════════════════════════════════════════════════╗")
    print("║     后台自动匹配验证                                  ║")
    print("║     发布 → 后台自动触发 → match_result → API 查询    ║")
    print("╚══════════════════════════════════════════════════════╝")
    print(f"  服务器: {BASE_URL}  账号: {TEST_LOGIN_ID}")

    # ── 0. 登录 ──
    step("0", "登录")
    r = login()
    if not r: return 1
    s, uid = r

    # ── 1. 生成数据 ──
    d = make_data()
    info(f"类别={d['category']} 颜色={d['color']} 品牌={d['brand']}")

    # ── 2. 发布招领 ──
    step("1", "发布招领启事 → 系统自动遍历寻物库计算匹配 → 写入 match_result")
    fid = publish_found(s, d)
    if not fid: fail("招领发布失败"); return 1
    ok(f"招领发布成功 found_id={fid}")
    info("（此时后台已自动将匹配结果写入 match_result 表）")

    # ── 3. 发布寻物 ──
    step("2", "发布寻物启事 → 系统自动遍历招领库计算匹配 → 写入 match_result")
    r2 = publish_lost(s, d)
    if not r2: fail("寻物发布失败"); return 1
    lid, im_matches, max_score = r2
    ok(f"寻物发布成功 lost_id={lid}")

    # ── 断言 1：发布时即触发匹配 ──
    step("3", "验证发布时已自动触发匹配")
    if len(im_matches) > 0:
        ok(f"后台自动触发匹配: {len(im_matches)} 条, max_score={max_score:.4f}")
        if max_score >= 0.6:
            ok(f"相似度 {max_score:.4f} >= 0.6 ✓")
        else:
            fail(f"相似度 {max_score:.4f} < 0.6（匹配存在但分数偏低）")
    else:
        fail("发布后即时匹配数=0 — 后台未自动触发匹配！")
        info("  可能原因: ENABLE_SELF_MATCH=False / 校区不同 / 状态不对")

    # ── 步骤 4：轮询 paired API（不调用任何触发接口） ──
    step("4", "轮询 /match/api/paired → 验证 match_result 持久化")
    info("（仅查询，不触发任何匹配 — 验证后台是否已自动写入 match_result）")

    group = poll_paired(s, lid, expected_found_id=fid)

    if group:
        top_sim = group.get("top_similarity", 0)
        matches = group.get("matches", [])
        found_ids = [m.get("found_id") for m in matches]

        ok(f"✅ 后台自动匹配成功！lost_id={lid} 出现在已匹配列表")
        ok(f"   匹配到 {len(matches)} 条招领: found_ids={found_ids}")
        ok(f"   最高相似度: {top_sim:.4f}")

        # ── 步骤 5：一致性 ──
        step("5", "一致性验证")
        if check_unmatched(s, lid):
            ok(f"lost_id={lid} 不在 unmatched 中 ✓")
        else:
            fail(f"lost_id={lid} 同时出现在 unmatched 中 — 数据不一致")
    else:
        fail(f"❌ 后台自动匹配失败！等待 {POLL_MAX}s 后 lost_id={lid} 未出现在 paired 中")
        fail("   根本原因: match_result 表写入失败")
        info("   请检查 Flask 终端日志是否有「保存 match_result 失败」")
        info("   可能原因: 1) match_result 表不存在 2) 列名不匹配 3) FK 约束失败")

    # ── 总结 ──
    print(f"\n{'═'*50}")
    print(f"  结果: {pass_count} 通过 / {fail_count} 失败")
    if fail_count == 0:
        print(f"  ✅ 后台自动匹配机制工作正常")
    else:
        print(f"  ❌ 存在失败项，请检查上述输出")
    print(f"{'═'*50}\n")

    # ── 清理提示 ──
    print("🧹 手动清理测试数据:")
    print(f"  curl -b cookies.txt -X POST {BASE_URL}/lost/delete/{lid}")
    print(f"  curl -b cookies.txt -X POST {BASE_URL}/find/delete/{fid}")
    print()

    return 0 if fail_count == 0 else 1


if __name__ == "__main__":
    try: import requests
    except ImportError: print("pip install requests"); sys.exit(1)
    try: from PIL import Image
    except ImportError: print("pip install Pillow"); sys.exit(1)
    sys.exit(main())
