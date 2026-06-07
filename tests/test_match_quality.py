#!/usr/bin/env python3
"""
全面匹配质量测试 — 覆盖场景 A~D + 相似度质量验证

测试场景：
  A: 先招领后寻物（同账号），验证立即匹配 + 相似度 >= 0.6
  B: 先寻物后招领（同账号），验证反向匹配
  C: 低相似物品，验证不匹配或匹配度低于阈值
  D: 批量发布 + 一对多聚合验证

前置条件：
  - Flask 运行在 http://localhost:8080
  - dal/Both_find_and_lost.py: ENABLE_SELF_MATCH = True, DEBUG_MATCH_SCORE = True
  - services/home_service.py: publish_lost 已修复（itemDesc 不再嵌套在【描述】内）

运行：
  python tests/test_match_quality.py
  python tests/test_match_quality.py --verbose
  python tests/test_match_quality.py --scene A     # 只运行场景 A
"""

import sys
import os
import time
import io
import json
import requests
import argparse
from datetime import datetime

# ── 配置 ──
BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")
MAX_POLL = 12       # 最大轮询次数
POLL_SEC = 1.0      # 轮询间隔（秒）
VERBOSE = False

# ── 结果追踪 ──
ALL_RESULTS = []


def log(msg, level="INFO"):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    p = {"INFO": "  ", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹", "DIAG": "🔬"}.get(level, "  ")
    print(f"[{ts}] {p} {msg}", flush=True)


def record(scene, step, passed, detail=""):
    ALL_RESULTS.append({"scene": scene, "step": step, "passed": passed, "detail": detail})
    level = "PASS" if passed else "FAIL"
    log(f"[{scene}] {step}: {'✓' if passed else '✗'} {detail}", level)


# ── 登录 ──
def do_login():
    s = requests.Session()
    s.headers.update({"User-Agent": "MatchQualityTest/1.0"})
    resp = s.post(f"{BASE_URL}/auth/login",
                  data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
                  allow_redirects=False, timeout=10)
    if resp.status_code != 302:
        log(f"登录失败 (HTTP {resp.status_code})", "FAIL")
        return None
    me = s.get(f"{BASE_URL}/match/api/me", timeout=5)
    data = me.json()
    if data.get("success"):
        uid = data["uid"]
        log(f"登录成功: uid={uid}", "INFO")
        return s, uid
    log("获取 uid 失败", "FAIL")
    return None


# ── 占位图片 ──
def placeholder_png(rgb=(200, 200, 255)):
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ── 发布招领 ──
def publish_found(session, ts, category, color, brand, material, feature, location):
    desc = (
        f"【类别】{category}；"
        f"【颜色】{color}；"
        f"【品牌/标识】{brand}；"
        f"【材质】{material}；"
        f"【特征】{feature}；"
        f"【成色】九成新"
    )
    form = {
        "found_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "location": location,
        "category": category,
        "colors": color,
        "brand_or_text": brand,
        "material": material,
        "unique_details": feature,
        "condition": "九成新",
        "note": f"品质测试招领_{ts}",
    }
    buf = placeholder_png(rgb=(200, 220, 255))
    files = {"images": (f"qf_{ts}.png", buf, "image/png")}
    resp = session.post(f"{BASE_URL}/api/home/publish-found", data=form, files=files, timeout=15)
    body = resp.json()
    if body.get("success") and body.get("found_id"):
        fid = body["found_id"]
        mcount = body.get("match_count", len(body.get("matches", [])))
        log(f"  发布招领: found_id={fid}, 即时匹配数={mcount}", "INFO")
        return fid, desc, mcount
    log(f"  发布招领失败: {body}", "FAIL")
    return None, desc, 0


# ── 发布寻物 ──
def publish_lost(session, ts, category, color, brand, material, feature, location, name_prefix="遗失"):
    """
    发布寻物启事。itemDesc 以【开头（结构化），publish_lost 修复后会直接拼接。
    """
    item_name = f"{name_prefix}{category}_{ts}"
    item_desc = (
        f"【类别】{category}；"
        f"【颜色】{color}；"
        f"【品牌/标识】{brand}；"
        f"【材质】{material}；"
        f"【特征】{feature}；"
        f"【成色】较新"
    )
    form = {
        "itemName": item_name,
        "itemCategory": category,
        "lostTime": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "lostPlace": location,
        "itemDesc": item_desc,
    }
    buf = placeholder_png(rgb=(255, 220, 200))
    files = {"images": (f"ql_{ts}.png", buf, "image/png")}
    resp = session.post(f"{BASE_URL}/api/home/publish-lost", data=form, files=files, timeout=15)
    body = resp.json()
    if body.get("success") and body.get("lost_id"):
        lid = body["lost_id"]
        mcount = body.get("match_count", len(body.get("matches", [])))
        matches = body.get("matches", [])
        log(f"  发布寻物: lost_id={lid}, 即时匹配数={mcount}", "INFO")
        if matches:
            for m in matches:
                log(f"    ↳ matched found_id={m.get('found_id')} score={m.get('score', '?')}", "DIAG")
        return lid, item_desc, mcount, matches
    log(f"  发布寻物失败: {body}", "FAIL")
    return None, item_desc, 0, []


# ── 轮询已匹配 API ──
def poll_paired(session, expected_lost_id):
    """
    轮询 /match/api/paired，检查 expected_lost_id 是否出现。
    返回 (matched_found_id, similarity) 或 (None, 0)
    """
    for i in range(MAX_POLL):
        resp = session.get(f"{BASE_URL}/match/api/paired", timeout=5)
        body = resp.json()
        paired = body.get("paired", [])

        for group in paired:
            lost_entry = group.get("lost", group)
            lid = lost_entry.get("lost_id") if isinstance(lost_entry, dict) else group.get("lost_id")

            if isinstance(lid, int) and lid == expected_lost_id:
                # 从 matches 或 found 中提取
                if "matches" in group and group["matches"]:
                    m = group["matches"][0]
                    return m.get("found_id"), m.get("similarity", 0)
                elif "found" in group:
                    return group["found"].get("found_id"), group.get("similarity", 0)

        if VERBOSE:
            visible = []
            for g in paired:
                le = g.get("lost", g)
                visible.append(le.get("lost_id") if isinstance(le, dict) else g.get("lost_id"))
            log(f"  轮询 {i+1}/{MAX_POLL}: paired lost_ids={visible}", "INFO")
        time.sleep(POLL_SEC)

    return None, 0


# ═══════════════════════════════════════════════════════════════
#  场景 A: 先招领后寻物（同账号匹配）
# ═══════════════════════════════════════════════════════════════
def scene_a(session):
    log("=" * 55, "STEP")
    log("场景 A: 先发招领 → 后发寻物（同账号，高相似度）", "STEP")

    ts = int(time.time())
    cat, col, brd, mat, feat, loc = "黑色双肩包", "黑色", "Nike", "尼龙", f"拉链标记TS{ts}", "图书馆二楼"

    # 1. 发布招领
    fid, fdesc, _ = publish_found(session, ts, cat, col, brd, mat, feat, loc)
    if not fid:
        record("A", "发布招领", False)
        return False
    record("A", "发布招领", True, f"found_id={fid}")

    # 2. 发布寻物（高相似）
    lid, ldesc, im, im_matches = publish_lost(session, ts + 1, cat, col, brd, mat, feat, loc)
    if not lid:
        record("A", "发布寻物", False)
        return False
    record("A", "发布寻物", True, f"lost_id={lid}, 即时匹配={im}")

    # 3. 检查即时匹配（publish 返回）
    if im > 0 and im_matches:
        score = im_matches[0].get("score", 0)
        log(f"  即时匹配得分: {score:.4f}", "DIAG")
        record("A", "即时匹配", score >= 0.6, f"score={score:.4f}")
    else:
        record("A", "即时匹配", False, "即时匹配数=0")
        # 即使没有即时匹配也继续检查 API

    # 4. 轮询 API
    matched_fid, sim = poll_paired(session, lid)
    if matched_fid:
        record("A", "API匹配", sim >= 0.6, f"lost={lid}↔found={matched_fid} similarity={sim:.4f}")
        log(f"  匹配度: {sim:.4f} ({sim*100:.1f}%)", "PASS" if sim >= 0.6 else "WARN")
    else:
        record("A", "API匹配", False, f"lost_id={lid} 未出现在 paired 列表中")

    log(f"场景 A 数据: found_id={fid}, lost_id={lid} (需手动清理)", "WARN")
    return True


# ═══════════════════════════════════════════════════════════════
#  场景 B: 先寻物后招领（反向匹配）
# ═══════════════════════════════════════════════════════════════
def scene_b(session):
    log("=" * 55, "STEP")
    log("场景 B: 先发寻物 → 后发招领（反向匹配验证）", "STEP")

    ts = int(time.time()) + 100
    cat, col, brd, mat, feat, loc = "蓝色保温杯", "蓝色", "膳魔师", "不锈钢", f"底部刻字B{ts}", "食堂一楼"

    # 1. 先发寻物（此时还没有匹配）
    lid, ldesc, im, _ = publish_lost(session, ts, cat, col, brd, mat, feat, loc)
    if not lid:
        record("B", "发布寻物", False)
        return False
    record("B", "发布寻物", True, f"lost_id={lid}")

    # 2. 再发招领（应该触发反向匹配）
    fid, fdesc, fm = publish_found(session, ts + 1, cat, col, brd, mat, feat, loc)
    if not fid:
        record("B", "发布招领", False)
        return False
    record("B", "发布招领", True, f"found_id={fid}, 匹配到{lm}条寻物")

    # 3. 轮询 API（检查 lost_id 是否出现在 paired 中）
    matched_fid, sim = poll_paired(session, lid)
    if matched_fid:
        record("B", "反向匹配", sim >= 0.6, f"lost={lid}↔found={matched_fid} similarity={sim:.4f}")
        log(f"  反向匹配度: {sim:.4f} ({sim*100:.1f}%)", "PASS" if sim >= 0.6 else "WARN")
    else:
        record("B", "反向匹配", False, f"lost_id={lid} 未出现在 paired 中")

    log(f"场景 B 数据: found_id={fid}, lost_id={lid}", "WARN")
    return True


# ═══════════════════════════════════════════════════════════════
#  场景 C: 低相似物品（不应匹配）
# ═══════════════════════════════════════════════════════════════
def scene_c(session):
    log("=" * 55, "STEP")
    log("场景 C: 低相似度物品（不同类别/颜色）验证不匹配", "STEP")

    ts = int(time.time()) + 200

    # 招领：黑色双肩包
    fid, _, _ = publish_found(session, ts, "黑色双肩包", "黑色", "Nike", "尼龙", f"双肩包TS{ts}", "图书馆")
    if not fid:
        record("C", "发布招领", False)
        return False

    # 寻物：红色雨伞（完全不同）
    lid, _, im, _ = publish_lost(session, ts + 1, "红色雨伞", "红色", "天堂", "塑料", f"雨伞TS{ts+1}", "食堂")
    if not lid:
        record("C", "发布寻物", False)
        return False

    record("C", "发布物品", True, f"found_id={fid}(双肩包) lost_id={lid}(雨伞)")

    # 即时匹配应为0
    if im == 0:
        record("C", "即时匹配=0", True, "正确：低相似物品不应即时匹配")
    else:
        record("C", "即时匹配=0", False, f"低相似物品产生了{im}个匹配（可能是误匹配）")

    # API 检查
    matched_fid, sim = poll_paired(session, lid)
    if matched_fid is None:
        record("C", "API中无匹配", True, "正确：低相似物品不出现在 paired 中")
    else:
        record("C", "API中无匹配", sim < 0.3, f"匹配度={sim:.4f}（应远低于阈值）")
        log(f"  ⚠️ 意外匹配: similarity={sim:.4f}", "WARN")

    return True


# ═══════════════════════════════════════════════════════════════
#  场景 D: 批量发布 + 一对多聚合
# ═══════════════════════════════════════════════════════════════
def scene_d(session):
    log("=" * 55, "STEP")
    log("场景 D: 批量发布 + 一对多聚合验证", "STEP")

    ts_base = int(time.time()) + 300
    cat, col, loc = "测试钱包", "棕色", "教学楼一楼"

    # 1. 发布 1 条寻物
    lid, _, _, _ = publish_lost(session, ts_base, cat, col, "COACH", "皮革", f"钱包刻字D{ts_base}", loc)
    if not lid:
        record("D", "发布寻物", False)
        return False
    record("D", "发布寻物", True, f"lost_id={lid}")

    # 2. 发布 3 条招领（同类别色系，不同品牌/材质）
    found_ids = []
    for i, (brand, mat) in enumerate([("COACH", "皮革"), ("MK", "皮革"), ("GUCCI", "帆布")]):
        ts = ts_base + i + 1
        fid, _, _ = publish_found(session, ts, cat, col, brand, mat, f"钱包刻字D{ts_base}", loc)
        if fid:
            found_ids.append((fid, brand))
            log(f"  [{i+1}/3] 发布 found_id={fid} ({brand}/{mat})", "INFO")

    if not found_ids:
        record("D", "批量发布", False, "未能成功发布招领")
        return False
    record("D", "批量发布", True, f"发布了{len(found_ids)}条招领")

    # 3. 验证一对多聚合
    resp = session.get(f"{BASE_URL}/match/api/paired", timeout=5)
    paired = resp.json().get("paired", [])
    for group in paired:
        le = group.get("lost", group)
        glid = le.get("lost_id") if isinstance(le, dict) else group.get("lost_id")
        if glid == lid:
            matches = group.get("matches", [])
            match_count = len(matches)
            top_sim = group.get("top_similarity", 0)
            log(f"  一对多聚合: lost_id={lid} 匹配到 {match_count} 条招领, top_sim={top_sim:.4f}", "INFO")
            for m in matches:
                log(f"    ↳ found_id={m.get('found_id')} sim={m.get('similarity', 0):.4f} title={m.get('title', '')}", "DIAG")
            record("D", "一对多聚合", match_count >= 1, f"{match_count}条匹配, top_sim={top_sim:.4f}")
            break
    else:
        record("D", "一对多聚合", False, f"lost_id={lid} 不在 paired 列表中")

    return True


# ═══════════════════════════════════════════════════════════════
#  主流程
# ═══════════════════════════════════════════════════════════════

def print_header():
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║     AI 匹配质量全面测试                                   ║")
    print("║     场景 A/B/C/D — 触发时机 + 相似度 + 一对多            ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"  服务器: {BASE_URL}")
    print(f"  测试账号: {TEST_LOGIN_ID}")
    print()


def print_summary():
    print()
    print("═" * 55)
    print("  测试结果汇总")
    print("═" * 55)
    total = len(ALL_RESULTS)
    passed = sum(1 for r in ALL_RESULTS if r["passed"])
    for r in ALL_RESULTS:
        icon = "✅" if r["passed"] else "❌"
        print(f"  {icon} [{r['scene']}] {r['step']}: {r['detail']}")
    print(f"  通过: {passed}/{total}")
    if passed == total:
        print("  ✅ 全部通过！")
    else:
        print(f"  ❌ {total - passed} 项未通过")
    print()


def main():
    global VERBOSE, MAX_POLL

    parser = argparse.ArgumentParser(description="AI 匹配质量测试")
    parser.add_argument("--scene", choices=["A", "B", "C", "D"], help="只运行指定场景")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--poll", type=int, default=12, help="轮询次数 (默认12)")
    args = parser.parse_args()

    VERBOSE = args.verbose
    MAX_POLL = args.poll

    # 依赖检查
    try:
        import requests
    except ImportError:
        print("请安装: pip install requests"); return 1
    try:
        from PIL import Image
    except ImportError:
        print("请安装: pip install Pillow"); return 1

    print_header()

    # 登录
    result = do_login()
    if not result:
        log("登录失败，终止", "FAIL"); return 1
    session, uid = result

    # 运行场景
    scenes = {
        "A": scene_a,
        "B": scene_b,
        "C": scene_c,
        "D": scene_d,
    }

    if args.scene:
        scenes[args.scene](session)
    else:
        for name in ["A", "B", "C", "D"]:
            log("", "INFO")
            try:
                scenes[name](session)
            except Exception as e:
                log(f"场景 {name} 异常: {e}", "FAIL")
                if VERBOSE:
                    import traceback
                    traceback.print_exc()

    print_summary()
    return 0 if all(r["passed"] for r in ALL_RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
