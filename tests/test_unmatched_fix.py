#!/usr/bin/env python3
"""
独立测试脚本：验证 AI 匹配"未匹配列表"修复效果

测试流程：
  1. 使用测试账号登录（手机号 18096111020 / 密码 1234567）
  2. 获取真实 uid（通过 /match/api/me）
  3. 发布一条测试寻物启事
  4. 调用 /match/api/unmatched 验证新物品是否出现
  5. 调用 /match/api/paired 验证数据一致性
  6. 输出诊断结论

前置条件：
  - Flask 已重启（让 DAL lastrowid 修复生效）
  - 服务运行在 http://localhost:8080

运行：
  python tests/test_unmatched_fix.py
"""

import sys
import os
import time
import json
import requests

BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")
VERBOSE = os.environ.get("VERBOSE", "0") == "1"


def log(msg, level="INFO"):
    ts = time.strftime("%H:%M:%S")
    p = {"INFO": "📋", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹"}.get(level, "")
    print(f"[{ts}] {p} [{level}] {msg}", flush=True)


def main():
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
        log(f"无法连接 {BASE_URL}！请先启动 Flask: cd jfoot && python src/app.py", "FAIL")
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
        log(f"登录失败: HTTP {login_resp.status_code}（302 才表示成功）", "FAIL")
        # 尝试提取错误消息
        import re
        m = re.search(r'class="[^"]*flash[^"]*"[^>]*>\s*(.*?)\s*</', login_resp.text, re.DOTALL)
        if m:
            log(f"  错误: {re.sub(r'<[^>]+>', '', m.group(1)).strip()}", "FAIL")
        else:
            log(f"  响应片段: {login_resp.text[:200]}", "FAIL")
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
    log(f"当前用户 uid={real_uid}（动态获取，非硬编码）", "PASS")

    # ── Step 4: 发布测试寻物启事 ──
    log("步骤 4/6: 发布测试寻物启事", "STEP")
    ts = int(time.time())
    item_desc = f"【类别】测试物品_{ts}；【颜色】红色；【品牌/标识】JFoot测试；【材质】塑料"

    # 生成占位图片
    import io
    try:
        from PIL import Image
    except ImportError:
        log("需要 Pillow: pip install Pillow", "FAIL")
        return False

    img = Image.new("RGB", (50, 50), color=(255, 100, 100))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    form = {
        "itemName": f"测试物品_{ts}",
        "itemCategory": "测试类别",
        "lostTime": time.strftime("%Y-%m-%dT%H:%M"),
        "lostPlace": "测试地点-图书馆",
        "itemDesc": item_desc,
    }
    files = {"images": (f"test_{ts}.png", buf, "image/png")}

    pub_resp = s.post(f"{BASE_URL}/api/home/publish-lost", data=form, files=files, timeout=15)

    if pub_resp.status_code != 200:
        log(f"发布失败: HTTP {pub_resp.status_code}", "FAIL")
        log(f"  响应: {pub_resp.text[:300]}", "FAIL")
        return False

    pub_data = pub_resp.json()
    if not pub_data.get("success"):
        log(f"发布失败: {pub_data.get('message', str(pub_data))}", "FAIL")
        return False

    lost_id = pub_data.get("lost_id")
    match_count = pub_data.get("match_count", 0)

    if not lost_id or lost_id <= 0:
        log(f"发布返回无效 lost_id={lost_id}！这是 lastrowid 回归 bug", "FAIL")
        log(f"  请确认 Flask 已重启（让 dal/Find_SQL.py 和 dal/Lost_SQL.py 的修复生效）", "WARN")
        return False

    log(f"发布成功: lost_id={lost_id}, 匹配数={match_count}", "PASS")

    # ── Step 5: 验证未匹配列表 ──
    log("步骤 5/6: 验证未匹配列表包含新物品", "STEP")

    max_wait = 5
    unmatched_found = False
    for attempt in range(max_wait):
        un_resp = s.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
        un_data = un_resp.json()
        unmatched = un_data.get("unmatched", [])
        unmatched_ids = [u["lost_id"] for u in unmatched]

        if lost_id in unmatched_ids:
            log(f"未匹配列表包含 lost_id={lost_id} ✓", "PASS")
            log(f"  未匹配共 {len(unmatched)} 条: {unmatched_ids}", "INFO")
            unmatched_found = True
            break
        else:
            log(f"  第 {attempt+1}/{max_wait} 次: 未匹配 {len(unmatched)} 条, IDs={unmatched_ids}", "INFO")
            time.sleep(1)

    if not unmatched_found:
        # 检查是否跑到了已匹配列表
        pa_resp = s.get(f"{BASE_URL}/match/api/paired", timeout=5)
        pa_data = pa_resp.json()
        paired = pa_data.get("paired", [])
        paired_lost_ids = [p["lost"]["lost_id"] for p in paired]

        if lost_id in paired_lost_ids:
            log(f"lost_id={lost_id} 出现在已匹配列表中（不在未匹配列表）", "WARN")
            log(f"  → 这说明 try_match_lost_found() 找到了匹配候选", "WARN")
            log(f"  → 如果匹配不合理（假阳性），需提高 SIMILARITY_THRESHOLD", "WARN")
        else:
            log(f"lost_id={lost_id} 既不在未匹配也不在已匹配列表中！", "FAIL")
            log(f"  未匹配: {unmatched_ids}", "FAIL")
            log(f"  已匹配: {paired_lost_ids}", "FAIL")
            log(f"  可能原因:", "FAIL")
            log(f"    (a) Flask 未重启，DAL 修复未生效 → 物品实际未入库", "FAIL")
            log(f"    (b) lost_item.status 不是 'searching' → 检查数据库", "FAIL")
            log(f"    (c) get_user_lost_items() 查询未返回该条 → API 网关延迟", "FAIL")
        return False

    # ── Step 6: 一致性检查 ──
    log("步骤 6/6: 数据一致性检查", "STEP")
    pa_resp = s.get(f"{BASE_URL}/match/api/paired", timeout=5)
    pa_data = pa_resp.json()
    paired_ids = [p["lost"]["lost_id"] for p in pa_data.get("paired", [])]

    un_resp = s.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
    un_data = un_resp.json()
    unmatched_ids = [u["lost_id"] for u in un_data.get("unmatched", [])]

    overlap = set(paired_ids) & set(unmatched_ids)
    if overlap:
        log(f"一致性错误: lost_id {overlap} 同时出现在两个列表中", "FAIL")
        return False
    else:
        log(f"一致性检查通过（无重叠）", "PASS")

    # ── 总结 ──
    print()
    log("═" * 60, "STEP")
    log("验证结论", "STEP")
    print(f"  用户 uid={real_uid}（动态获取 ✓）")
    print(f"  发布 lost_id={lost_id}（ID 有效 ✓）")
    if unmatched_found:
        print(f"  未匹配列表包含该物品 ✓")
    print(f"  数据一致性检查通过 ✓")
    print()
    log("修复验证成功！未匹配列表正常工作。", "PASS")
    print()
    log(f"注意: 测试数据 lost_id={lost_id} 未自动清理，请手动处理", "WARN")
    return True


if __name__ == "__main__":
    # 检查依赖
    try:
        import requests
    except ImportError:
        print("请安装 requests: pip install requests")
        sys.exit(1)
    try:
        from PIL import Image
    except ImportError:
        print("请安装 Pillow: pip install Pillow")
        sys.exit(1)

    success = main()
    sys.exit(0 if success else 1)
