#!/usr/bin/env python3
"""
独立测试脚本：验证 AI 匹配"未匹配列表"修复效果 + 同账号完整匹配流程

测试流程（默认模式）：
  1. 使用测试账号登录
  2. 获取真实 uid（通过 /match/api/me）
  3. 发布一条测试寻物启事
  4. 调用 /match/api/unmatched 验证新物品是否出现
  5. 调用 /match/api/paired 验证数据一致性
  6. 输出诊断结论

测试流程（--full-match 模式，需要 ENABLE_SELF_MATCH=True）：
  1. 登录
  2. 发布一条招领启事（作为匹配目标）
  3. 发布一条高度相似的寻物启事
  4. 轮询等待匹配完成
  5. 验证寻物启事出现在已匹配列表中
  6. 验证一致性

前置条件：
  - Flask 已启动
  - 服务运行在 http://localhost:8080
  - --full-match 模式需要 ENABLE_SELF_MATCH = True

运行：
  # 默认模式：只测试未匹配列表
  python tests/test_unmatched_fix.py

  # 完整匹配流程（同账号）
  python tests/test_unmatched_fix.py --full-match
"""

import sys
import os
import time
import json
import requests
import argparse

BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")
VERBOSE = os.environ.get("VERBOSE", "0") == "1"


def log(msg, level="INFO"):
    ts = time.strftime("%H:%M:%S")
    p = {"INFO": "📋", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹"}.get(level, "")
    print(f"[{ts}] {p} [{level}] {msg}", flush=True)


def make_test_data():
    """生成一对高度相似的描述（同账号匹配用）"""
    ts = int(time.time())
    category = "测试水杯"
    color = "蓝色"
    brand = "星巴克"
    material = "不锈钢"
    feature = f"底部编号TS{ts}"
    location = "图书馆二楼自习室"

    found_desc = (
        f"【类别】{category}；"
        f"【颜色】{color}；"
        f"【品牌/标识】{brand}；"
        f"【材质】{material}；"
        f"【特征】{feature}；"
        f"【成色】九成新"
    )
    lost_desc = (
        f"【类别】{category}；"
        f"【颜色】{color}；"
        f"【品牌/标识】{brand}；"
        f"【材质】{material}；"
        f"【特征】{feature}；"
        f"【成色】较新"
    )

    return {
        "ts": ts,
        "category": category,
        "color": color,
        "brand": brand,
        "location": location,
        "found_desc": found_desc,
        "lost_desc": lost_desc,
        "lost_name": f"遗失{category}_{ts}",
        "found_time": time.strftime("%Y-%m-%dT%H:%M"),
        "lost_time": time.strftime("%Y-%m-%dT%H:%M"),
    }


def publish_found_item(session, base_url):
    """发布一条招领启事，返回 found_id 或 None"""
    data = make_test_data()

    import io
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=(200, 200, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    form = {
        "found_time": data["found_time"],
        "location": data["location"],
        "category": data["category"],
        "colors": data["color"],
        "brand_or_text": data["brand"],
        "material": "不锈钢",
        "unique_details": data["found_desc"],
        "condition": "九成新",
        "note": f"同账号匹配测试招领 {data['ts']}",
    }
    files = {"images": (f"test_found_{data['ts']}.png", buf, "image/png")}

    resp = session.post(f"{base_url}/api/home/publish-found", data=form, files=files, timeout=15)
    if resp.status_code != 200:
        log(f"发布招领失败: HTTP {resp.status_code}", "FAIL")
        return None

    body = resp.json()
    if not body.get("success"):
        log(f"发布招领失败: {body.get('message', str(body))}", "FAIL")
        return None

    found_id = body.get("found_id")
    if not found_id or found_id <= 0:
        log(f"发布招领返回无效 found_id={found_id}", "FAIL")
        return None

    log(f"招领启事已发布: found_id={found_id}", "PASS")
    return found_id


def publish_lost_item(session, base_url):
    """发布一条寻物启事，返回 (lost_id, match_count)"""
    data = make_test_data()

    import io
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=(255, 220, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    form = {
        "itemName": data["lost_name"],
        "itemCategory": data["category"],
        "lostTime": data["lost_time"],
        "lostPlace": data["location"],
        "itemDesc": data["lost_desc"],
    }
    files = {"images": (f"test_lost_{data['ts']}.png", buf, "image/png")}

    resp = session.post(f"{base_url}/api/home/publish-lost", data=form, files=files, timeout=15)
    if resp.status_code != 200:
        log(f"发布寻物失败: HTTP {resp.status_code}", "FAIL")
        return None, 0

    body = resp.json()
    if not body.get("success"):
        log(f"发布寻物失败: {body.get('message', str(body))}", "FAIL")
        return None, 0

    lost_id = body.get("lost_id")
    if not lost_id or lost_id <= 0:
        log(f"发布寻物返回无效 lost_id={lost_id}", "FAIL")
        return None, 0

    match_count = body.get("match_count", len(body.get("matches", [])))
    matches = body.get("matches", [])
    log(f"寻物启事已发布: lost_id={lost_id}, 匹配数={match_count}", "PASS")
    if matches:
        for m in matches:
            log(f"  匹配: found_id={m.get('found_id')}, score={m.get('score', 'N/A')}", "INFO")
    return lost_id, match_count


def check_paired(session, base_url, lost_id, max_wait=10):
    """
    轮询已匹配列表，检查 lost_id 是否出现。返回 found_id 或 None。

    兼容三种后端返回格式：
      格式 A（一对多）: {"paired": [{"lost": {...}, "matches": [{...}, ...]}]}
      格式 B（扁平）:   {"paired": [{"lost": {...}, "found": {...}, "similarity": 0.9}]}
    """
    for attempt in range(max_wait):
        resp = session.get(f"{base_url}/match/api/paired", timeout=5)
        body = resp.json()
        paired = body.get("paired", [])

        for p in paired:
            lost_entry = p.get("lost", p)  # 格式 A/B 有 "lost"，格式 C 是扁平
            lid = lost_entry.get("lost_id") if isinstance(lost_entry, dict) else p.get("lost_id")

            if isinstance(lid, int) and lid == lost_id:
                # 格式 A：从 matches 中取
                if "matches" in p:
                    for m in p["matches"]:
                        fid = m.get("found_id")
                        if isinstance(fid, int) and fid > 0:
                            similarity = m.get("similarity", 0)
                            log(f"lost_id={lost_id} 已匹配到 found_id={fid}, similarity={similarity}", "PASS")
                            return fid
                # 格式 B：从 found 中取
                if "found" in p:
                    fid = p["found"].get("found_id")
                    similarity = p.get("similarity", 0)
                    if isinstance(fid, int) and fid > 0:
                        log(f"lost_id={lost_id} 已匹配到 found_id={fid}, similarity={similarity}", "PASS")
                        return fid

        # 日志：安全收集所有 lost_ids
        visible_ids = []
        for p in paired:
            if "lost" in p:
                lid = p["lost"].get("lost_id")
            else:
                lid = p.get("lost_id")
            visible_ids.append(lid if isinstance(lid, int) else f"BAD:{lid}")
        log(f"  第 {attempt+1}/{max_wait} 次轮询: paired={len(paired)}条, lost_ids={visible_ids}", "INFO")
        time.sleep(1)

    log(f"等待 {max_wait}s 后 lost_id={lost_id} 仍未出现在已匹配列表", "FAIL")
    return None


def get_paired_lost_ids(paired_data):
    """
    从 paired 数据中安全提取所有 lost_id（兼容一对多、扁平等多种格式）。
    返回 int 类型的 lost_id 列表，过滤掉非整数项。
    """
    ids = []
    for p in (paired_data or []):
        lost_entry = p.get("lost", p)
        lid = lost_entry.get("lost_id") if isinstance(lost_entry, dict) else p.get("lost_id")
        if isinstance(lid, int):
            ids.append(lid)
    return ids


def check_unmatched(session, base_url, lost_id):
    """检查 lost_id 是否在未匹配列表中"""
    resp = session.get(f"{base_url}/match/api/unmatched", timeout=5)
    body = resp.json()
    unmatched = body.get("unmatched", [])

    # 安全提取 lost_id：若后端返回非整数（如 API 网关列序问题），过滤并告警
    unmatched_ids = []
    for u in unmatched:
        raw_id = u.get("lost_id")
        if isinstance(raw_id, int):
            unmatched_ids.append(raw_id)
        else:
            log(f"⚠️ 跳过非整数 lost_id: {raw_id} (type={type(raw_id).__name__})", "WARN")
    log(f"未匹配列表: {len(unmatched)} 条, IDs={unmatched_ids}", "INFO")
    return lost_id in unmatched_ids


def main_default():
    """默认模式：仅测试未匹配列表"""
    print()
    print("═" * 60)
    print("  AI 匹配未匹配列表修复验证")
    print(f"  服务器: {BASE_URL}")
    print(f"  测试账号: {TEST_LOGIN_ID}")
    print("═" * 60)
    print()

    # ── Step 1: 检查服务器连通性 ──
    log("步骤 1/6: 检查服务器连通性", "STEP")
    try:
        r = requests.get(f"{BASE_URL}/", timeout=5)
        log(f"服务器在线 (HTTP {r.status_code})", "PASS")
    except requests.ConnectionError:
        log(f"无法连接 {BASE_URL}！请先启动 Flask", "FAIL")
        return False

    # ── Step 2: 登录 ──
    log("步骤 2/6: 登录获取 session", "STEP")
    s = requests.Session()
    s.headers.update({"User-Agent": "UnmatchedFixTest/1.0"})

    login_resp = s.post(
        f"{BASE_URL}/auth/login",
        data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
        allow_redirects=False,
        timeout=10,
    )

    if login_resp.status_code != 302:
        log(f"登录失败: HTTP {login_resp.status_code}", "FAIL")
        return False
    log("登录成功 (HTTP 302)", "PASS")

    # ── Step 3: 获取真实 uid ──
    log("步骤 3/6: 获取真实用户 ID", "STEP")
    me_resp = s.get(f"{BASE_URL}/match/api/me", timeout=5)
    if me_resp.status_code != 200:
        log(f"获取用户信息失败: HTTP {me_resp.status_code}", "FAIL")
        return False

    me_data = me_resp.json()
    if not me_data.get("success"):
        log(f"未登录: {me_data.get('message', '')}", "FAIL")
        return False

    real_uid = me_data["uid"]
    log(f"当前用户 uid={real_uid}", "PASS")

    # ── Step 4: 发布测试寻物启事 ──
    log("步骤 4/6: 发布测试寻物启事", "STEP")
    lost_id, match_count = publish_lost_item(s, BASE_URL)
    if not lost_id:
        return False

    # ── Step 5: 验证未匹配列表 ──
    log("步骤 5/6: 验证未匹配列表包含新物品", "STEP")

    max_wait = 5
    unmatched_found = False
    for attempt in range(max_wait):
        in_unmatched = check_unmatched(s, BASE_URL, lost_id)
        if in_unmatched:
            log(f"未匹配列表包含 lost_id={lost_id} ✓", "PASS")
            unmatched_found = True
            break
        else:
            time.sleep(1)

    if not unmatched_found:
        # 检查是否跑到了已匹配列表
        resp = s.get(f"{BASE_URL}/match/api/paired", timeout=5)
        paired = resp.json().get("paired", [])
        paired_ids = get_paired_lost_ids(paired)

        if lost_id in paired_ids:
            log(f"lost_id={lost_id} 出现在已匹配列表中（不在未匹配列表）", "WARN")
            log("  → 这说明 try_match_lost_found() 找到了匹配候选", "WARN")
        else:
            log(f"lost_id={lost_id} 既不在未匹配也不在已匹配列表中！", "FAIL")
        return False

    # ── Step 6: 一致性检查 ──
    log("步骤 6/6: 数据一致性检查", "STEP")
    resp = s.get(f"{BASE_URL}/match/api/paired", timeout=5)
    paired_ids = get_paired_lost_ids(resp.json().get("paired", []))

    resp = s.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
    unmatched_ids = [u["lost_id"] for u in resp.json().get("unmatched", [])
                     if isinstance(u.get("lost_id"), int)]

    overlap = set(paired_ids) & set(unmatched_ids)
    if overlap:
        log(f"一致性错误: lost_id {overlap} 同时出现在两个列表中", "FAIL")
        return False
    log("一致性检查通过（无重叠）", "PASS")

    # ── 总结 ──
    print()
    log("═" * 60, "STEP")
    log("验证结论", "STEP")
    print(f"  用户 uid={real_uid}")
    print(f"  发布 lost_id={lost_id}（ID 有效 ✓）")
    if unmatched_found:
        print(f"  未匹配列表包含该物品 ✓")
    print(f"  数据一致性检查通过 ✓")
    print()
    log("修复验证成功！未匹配列表正常工作。", "PASS")
    print()
    log(f"注意: 测试数据 lost_id={lost_id} 未自动清理，请手动处理", "WARN")
    return True


def main_full_match():
    """
    完整匹配流程：用同一账号发布招领 + 寻物，验证两者能匹配。

    前置条件：
        dal/Both_find_and_lost.py 中 ENABLE_SELF_MATCH = True
    """
    print()
    print("═" * 60)
    print("  同账号完整匹配流程测试")
    print(f"  服务器: {BASE_URL}")
    print(f"  测试账号: {TEST_LOGIN_ID}")
    print("  ⚠️  需要 ENABLE_SELF_MATCH = True")
    print("═" * 60)
    print()

    # ── Step 1: 检查服务器 ──
    log("步骤 1/7: 检查服务器连通性", "STEP")
    try:
        r = requests.get(f"{BASE_URL}/", timeout=5)
        log(f"服务器在线 (HTTP {r.status_code})", "PASS")
    except requests.ConnectionError:
        log(f"无法连接 {BASE_URL}", "FAIL")
        return False

    # ── Step 2: 登录 ──
    log("步骤 2/7: 登录", "STEP")
    s = requests.Session()
    s.headers.update({"User-Agent": "SameAccountMatchTest/1.0"})

    login_resp = s.post(
        f"{BASE_URL}/auth/login",
        data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
        allow_redirects=False, timeout=10,
    )
    if login_resp.status_code != 302:
        log(f"登录失败: HTTP {login_resp.status_code}", "FAIL")
        return False
    log("登录成功", "PASS")

    # ── Step 3: 获取 uid ──
    log("步骤 3/7: 获取用户 ID", "STEP")
    me = s.get(f"{BASE_URL}/match/api/me", timeout=5)
    me_data = me.json()
    if not me_data.get("success"):
        log(f"获取用户信息失败", "FAIL")
        return False
    uid = me_data["uid"]
    log(f"当前用户 uid={uid}", "PASS")

    # ── Step 4: 发布招领启事 ──
    log("步骤 4/7: 发布招领启事（同账号）", "STEP")
    found_id = publish_found_item(s, BASE_URL)
    if not found_id:
        log("招领启事发布失败，无法继续", "FAIL")
        return False

    # ── Step 5: 发布寻物启事 ──
    log("步骤 5/7: 发布寻物启事（同账号）", "STEP")
    lost_id, match_count = publish_lost_item(s, BASE_URL)
    if not lost_id:
        log("寻物启事发布失败", "FAIL")
        log(f"注意: found_id={found_id} 未被清理，请手动处理", "WARN")
        return False

    # ── Step 6: 轮询已匹配列表 ──
    log("步骤 6/7: 验证已匹配列表", "STEP")
    matched_found_id = check_paired(s, BASE_URL, lost_id, max_wait=10)

    if matched_found_id:
        log(f"✅ 同账号匹配成功！lost_id={lost_id} ↔ found_id={matched_found_id}", "PASS")

        # 额外验证：确保不在未匹配列表中
        in_unmatched = check_unmatched(s, BASE_URL, lost_id)
        if in_unmatched:
            log(f"⚠️ 一致性警告: lost_id={lost_id} 同时出现在两个列表中", "FAIL")
            return False
        else:
            log("一致性检查: lost_id 仅在已匹配列表中 ✓", "PASS")
    else:
        log(f"❌ 匹配失败: lost_id={lost_id} 未匹配到任何 found_item", "FAIL")

        # 诊断
        in_unmatched = check_unmatched(s, BASE_URL, lost_id)
        if in_unmatched:
            log(f"  诊断: lost_id={lost_id} 仍在未匹配列表中", "INFO")
            log("  可能原因:", "WARN")
            log("    (a) ENABLE_SELF_MATCH 未开启", "WARN")
            log("    (b) 相似度低于阈值 SIMILARITY_THRESHOLD", "WARN")
            log("    (c) found_item 状态不是 'pending'", "WARN")
            log("    (d) 校区不一致", "WARN")
        else:
            log(f"  诊断: lost_id={lost_id} 既不在已匹配也不在未匹配", "INFO")
            log("  可能原因: get_user_lost_items() 查询未返回该条记录", "WARN")
        return False

    # ── Step 7: 总结 ──
    print()
    log("═" * 60, "STEP")
    log("测试结果汇总", "STEP")
    print(f"  用户: uid={uid}")
    print(f"  招领启事: found_id={found_id}")
    print(f"  寻物启事: lost_id={lost_id}")
    print(f"  匹配结果: lost_id={lost_id} ↔ found_id={matched_found_id}")
    print()
    log("✅ 同账号匹配测试通过！自己的寻物与自己的招领成功匹配。", "PASS")
    print()
    log(f"注意: 测试数据 found_id={found_id}, lost_id={lost_id} 未自动清理", "WARN")
    print("  手动清理:")
    print(f"    curl -b cookies.txt -X POST {BASE_URL}/lost/delete/{lost_id}")
    print(f"    curl -b cookies.txt -X POST {BASE_URL}/find/delete/{found_id}")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="AI 匹配测试工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 默认模式：仅测试未匹配列表
  python tests/test_unmatched_fix.py

  # 完整匹配流程（同账号）
  python tests/test_unmatched_fix.py --full-match

  # 指定服务器
  JFOOT_BASE_URL=http://127.0.0.1:5000 python tests/test_unmatched_fix.py --full-match
        """,
    )
    parser.add_argument(
        "--full-match", action="store_true",
        help="完整匹配流程：发布招领+寻物，验证同账号匹配"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="详细输出"
    )
    args = parser.parse_args()

    if args.verbose:
        VERBOSE = True

    # 检查依赖
    try:
        import requests
    except ImportError:
        print("请安装: pip install requests")
        sys.exit(1)
    try:
        from PIL import Image
    except ImportError:
        print("请安装: pip install Pillow")
        sys.exit(1)

    if args.full_match:
        success = main_full_match()
    else:
        success = main_default()

    sys.exit(0 if success else 1)
