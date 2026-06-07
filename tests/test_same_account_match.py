#!/usr/bin/env python3
"""
同账号匹配测试脚本：验证 ENBLE_SELF_MATCH 开启后自己的寻物与自己的招领能匹配

使用场景：
  后端 ENABLE_SELF_MATCH = True 时，同一用户发布的寻物启事和招领启事之间应该能产生匹配。

测试流程：
  1. 使用同一测试账号登录
  2. 发布一条招领启事（found_item）
  3. 发布一条高度相似的寻物启事（lost_item）
  4. 轮询已匹配 API，等待 lost_id 出现在 paired 列表中
  5. 验证 lost_id 不出现在 unmatched 列表中（一致性检查）

前置条件：
  - Flask 运行在 http://localhost:8080
  - dal/Both_find_and_lost.py 中 ENABLE_SELF_MATCH = True

运行：
  # 默认配置（手机号 18096111020 / 密码 1234567）
  python tests/test_same_account_match.py

  # 自定义账号
  TEST_LOGIN_ID=your_phone TEST_PASSWORD=your_pass python tests/test_same_account_match.py

  # 自定义服务器
  JFOOT_BASE_URL=http://127.0.0.1:5000 python tests/test_same_account_match.py
"""

import sys
import os
import time
import io
import requests

# ── 配置 ──
BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")
POLL_INTERVAL = 1.0     # 轮询间隔（秒）
MAX_WAIT = 10           # 最大等待轮询次数
VERBOSE = os.environ.get("VERBOSE", "0") == "1"


# ── 日志工具 ──
def log(msg, level="INFO"):
    ts = time.strftime("%H:%M:%S")
    prefix = {"INFO": "📋", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹"}.get(level, "  ")
    print(f"[{ts}] {prefix} [{level}] {msg}", flush=True)


# ── 测试数据生成 ──
def build_similar_pair():
    """
    构建一对高度相似的招领/寻物描述。
    使用结构化格式 【类别】...【颜色】... 等确保字段匹配得分高。
    """
    ts = int(time.time())
    return {
        "ts": ts,
        "category": "黑色双肩包",
        "color": "黑色",
        "brand": "Nike",
        "material": "尼龙",
        "feature": f"拉链有TS{ts}标记",
        "location": "图书馆二楼自习室",
        "found_time": time.strftime("%Y-%m-%dT%H:%M"),
        "lost_time": time.strftime("%Y-%m-%dT%H:%M"),
        "found_desc": (
            f"【类别】黑色双肩包；"
            f"【颜色】黑色；"
            f"【品牌/标识】Nike；"
            f"【材质】尼龙；"
            f"【特征】拉链有TS{ts}标记；"
            f"【成色】九成新"
        ),
        "lost_desc": (
            f"【类别】黑色双肩包；"
            f"【颜色】黑色；"
            f"【品牌/标识】Nike；"
            f"【材质】尼龙；"
            f"【特征】拉链有TS{ts}标记；"
            f"【成色】较新"
        ),
        "lost_name": f"遗失黑色双肩包_{ts}",
    }


def make_placeholder_png(color=(200, 200, 255)):
    """生成 100x100 占位图片"""
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


# ── API 操作 ──
def do_login(session):
    """登录并返回 uid，失败返回 None"""
    resp = session.post(
        f"{BASE_URL}/auth/login",
        data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
        allow_redirects=False, timeout=10,
    )
    if resp.status_code != 302:
        log(f"登录失败 (HTTP {resp.status_code})", "FAIL")
        return None

    me = session.get(f"{BASE_URL}/match/api/me", timeout=5)
    me_data = me.json()
    if me_data.get("success"):
        return me_data["uid"]
    log("登录后获取 uid 失败", "FAIL")
    return None


def publish_found(session, data):
    """发布招领启事，返回 found_id 或 None"""
    buf = make_placeholder_png(color=(200, 220, 255))
    form = {
        "found_time": data["found_time"],
        "location": data["location"],
        "category": data["category"],
        "colors": data["color"],
        "brand_or_text": data["brand"],
        "material": data["material"],
        "unique_details": data["feature"],
        "condition": "九成新",
        "note": f"同账号测试招领_{data['ts']}",
    }
    files = {"images": (f"same_found_{data['ts']}.png", buf, "image/png")}
    resp = session.post(f"{BASE_URL}/api/home/publish-found", data=form, files=files, timeout=15)
    body = resp.json()
    if body.get("success") and body.get("found_id"):
        return body["found_id"]
    log(f"发布招领失败: {body.get('message', body)}", "FAIL")
    return None


def publish_lost(session, data):
    """发布寻物启事，返回 lost_id 或 None"""
    buf = make_placeholder_png(color=(255, 220, 200))
    form = {
        "itemName": data["lost_name"],
        "itemCategory": data["category"],
        "lostTime": data["lost_time"],
        "lostPlace": data["location"],
        "itemDesc": data["lost_desc"],
    }
    files = {"images": (f"same_lost_{data['ts']}.png", buf, "image/png")}
    resp = session.post(f"{BASE_URL}/api/home/publish-lost", data=form, files=files, timeout=15)
    body = resp.json()
    if body.get("success") and body.get("lost_id"):
        matches = body.get("matches", [])
        match_count = body.get("match_count", len(matches))
        if matches:
            for m in matches:
                log(f"  📡 publish-lost 返回匹配: found_id={m.get('found_id')}, "
                    f"score={m.get('score', 'N/A')}", "INFO")
        return body["lost_id"], match_count
    log(f"发布寻物失败: {body.get('message', body)}", "FAIL")
    return None, 0


def poll_paired(session, lost_id):
    """
    轮询已匹配列表，找到指定 lost_id 的匹配结果。

    支持三种后端返回格式（渐进兼容）：
      格式 A（一对多）: {"paired": [{"lost": {...}, "matches": [{...}, ...], "top_similarity": 0.9}]}
      格式 B（扁平）:   {"paired": [{"lost": {...}, "found": {...}, "similarity": 0.9}]}
      格式 C（极简）:   {"paired": [{"lost_id": 1, "found_id": 3, "similarity": 0.9}]}
    """
    for i in range(MAX_WAIT):
        resp = session.get(f"{BASE_URL}/match/api/paired", timeout=5)
        body = resp.json()
        paired = body.get("paired", [])

        for p in paired:
            matches = None

            # ── 格式 A：一对多 ──
            if "matches" in p and "lost" in p:
                lid = p["lost"].get("lost_id")
                if isinstance(lid, int) and lid == lost_id:
                    matches = p["matches"]
            # ── 格式 B：扁平 ──
            elif "found" in p and "lost" in p:
                lid = p["lost"].get("lost_id")
                if isinstance(lid, int) and lid == lost_id:
                    matches = [p["found"]]
            # ── 格式 C：极简 ──
            elif "lost_id" in p and "found_id" in p:
                if isinstance(p["lost_id"], int) and p["lost_id"] == lost_id:
                    matches = [{"found_id": p["found_id"], "similarity": p.get("similarity", 0)}]

            if matches:
                for m in matches:
                    fid = m.get("found_id")
                    if isinstance(fid, int) and fid > 0:
                        sim = m.get("similarity", 0)
                        return fid, sim

        # 日志：显示当前可见的 lost_ids
        visible_ids = []
        for p in paired:
            if "lost" in p:
                lid = p["lost"].get("lost_id")
            else:
                lid = p.get("lost_id")
            visible_ids.append(lid if isinstance(lid, int) else f"BAD:{lid}")

        log(f"  轮询 {i+1}/{MAX_WAIT}: paired={len(paired)}条, lost_ids={visible_ids}", "INFO")
        time.sleep(POLL_INTERVAL)

    return None, 0


def check_not_in_unmatched(session, lost_id):
    """确认 lost_id 不在未匹配列表中（一致性）"""
    resp = session.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
    unmatched = resp.json().get("unmatched", [])
    unmatched_ids = set()
    for u in unmatched:
        uid_val = u.get("lost_id")
        if isinstance(uid_val, int):
            unmatched_ids.add(uid_val)
    return lost_id not in unmatched_ids


# ── 主流程 ──
def main():
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║     同账号 AI 匹配测试（自匹配）                          ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"  服务器:   {BASE_URL}")
    print(f"  测试账号: {TEST_LOGIN_ID}")
    print(f"  模式:     同一账号发布招领 + 寻物")
    print(f"  前置条件: ENABLE_SELF_MATCH = True")
    print()

    # ── 0. 检查连通性 ──
    log("检查服务器连通性...", "STEP")
    try:
        r = requests.get(f"{BASE_URL}/", timeout=5)
        log(f"服务器在线 (HTTP {r.status_code})", "PASS")
    except requests.ConnectionError:
        log(f"无法连接 {BASE_URL}！请先启动 Flask", "FAIL")
        return 1

    # ── 1. 登录 ──
    log("登录测试账号...", "STEP")
    s = requests.Session()
    s.headers.update({"User-Agent": "SameAccountMatch/1.0"})
    uid = do_login(s)
    if not uid:
        return 1
    log(f"登录成功: uid={uid}", "PASS")

    # ── 2. 生成测试数据 ──
    data = build_similar_pair()
    log(f"测试数据已生成: {data['category']} / {data['color']} / {data['brand']} (ts={data['ts']})", "INFO")

    # ── 3. 发布招领启事 ──
    log("发布招领启事（同账号）...", "STEP")
    found_id = publish_found(s, data)
    if not found_id:
        return 1
    log(f"招领启事已发布: found_id={found_id}", "PASS")

    # ── 4. 发布寻物启事 ──
    log("发布寻物启事（同账号）...", "STEP")
    lost_id, immediate_matches = publish_lost(s, data)
    if not lost_id:
        log(f"⚠️ 注意: found_id={found_id} 未清理", "WARN")
        return 1
    log(f"寻物启事已发布: lost_id={lost_id}, 即时匹配数={immediate_matches}", "PASS")

    # ── 5. 轮询已匹配列表 ──
    log("轮询已匹配列表...", "STEP")
    matched_found_id, similarity = poll_paired(s, lost_id)

    if not matched_found_id:
        log(f"❌ 匹配失败: lost_id={lost_id} 未出现在已匹配列表中（等待 {MAX_WAIT}s）", "FAIL")

        # 诊断
        log("", "INFO")
        log("━━━ 失败诊断 ━━━", "WARN")
        log("请逐一检查以下条件:", "WARN")
        log(f"  1. ENABLE_SELF_MATCH = True? → 检查 dal/Both_find_and_lost.py:474", "WARN")
        log(f"  2. found_item.status = 'pending'? → found_id={found_id}", "WARN")
        log(f"  3. lost_item.status = 'searching'? → lost_id={lost_id}", "WARN")
        log(f"  4. 同校区? → 用户和物品是否在同一校区", "WARN")
        log(f"  5. 相似度 >= SIMILARITY_THRESHOLD (0.12)?", "WARN")
        log(f"  6. found_time >= lost_time? → 时间条件", "WARN")
        log("━━━━━━━━━━━━━━━━", "WARN")
        return 1

    # ── 6. 一致性验证 ──
    log(f"✅ 匹配成功！lost_id={lost_id} ↔ found_id={matched_found_id}, similarity={similarity:.4f}", "PASS")

    consistent = check_not_in_unmatched(s, lost_id)
    if consistent:
        log(f"一致性检查通过: lost_id={lost_id} 仅在已匹配列表中 ✓", "PASS")
    else:
        log(f"⚠️ 一致性警告: lost_id={lost_id} 同时出现在两个列表中", "FAIL")
        return 1

    # ── 7. 输出结论 ──
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║     ✅ 同账号匹配测试通过！                               ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"  用户:      uid={uid}")
    print(f"  招领启事:  found_id={found_id}")
    print(f"  寻物启事:  lost_id={lost_id}")
    print(f"  匹配得分:  {similarity:.4f}")
    print(f"  结论:      自己的寻物 ✅ 与自己的招领 ✅ 成功匹配")
    print()
    print("  ⚠️  恢复提醒:")
    print("  测试完成后，请将 dal/Both_find_and_lost.py:474 改回:")
    print("    ENABLE_SELF_MATCH = False")
    print()
    print(f"  🧹 手动清理测试数据:")
    print(f"    curl -b cookies.txt -X POST {BASE_URL}/lost/delete/{lost_id}")
    print(f"    curl -b cookies.txt -X POST {BASE_URL}/find/delete/{found_id}")
    print()

    return 0


if __name__ == "__main__":
    # 依赖检查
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

    sys.exit(main())
