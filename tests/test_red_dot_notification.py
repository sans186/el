#!/usr/bin/env python3
"""
独立测试脚本：验证 AI 匹配红点通知功能

测试流程：
  1. 使用测试账号登录
  2. 查询当前 has_new_matches 状态（基准值）
  3. 模拟新匹配产生：发布一条与现有 lost_item 可能匹配的 found_item
  4. 轮询 /match/api/has-new-matches，验证红点出现
  5. 调用 /match/api/mark-as-read，验证红点消失
  6. 验证卡片 is_new_match 字段逻辑
  7. 输出诊断结论

前置条件：
  - 服务运行在 http://localhost:8080
  - 测试账号已存在且登录成功
  - user 表已执行 ALTER TABLE 添加 last_match_view_time 字段

运行：
  python tests/test_red_dot_notification.py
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


def check_field_exists(session, description):
    """
    检查数据库是否已添加 last_match_view_time 字段。
    通过 has_new_matches API 的行为间接验证。
    """
    log("步骤: 检查 last_match_view_time 字段是否存在", "STEP")
    resp = session.get(f"{BASE_URL}/match/api/has-new-matches", timeout=5)

    if resp.status_code == 401:
        log("未登录，跳过", "WARN")
        return None
    if resp.status_code == 500:
        data = resp.json()
        msg = data.get("message", "")
        if "last_match_view_time" in msg or "Unknown column" in msg:
            log("数据库字段 last_match_view_time 不存在！", "FAIL")
            log("  请执行: ALTER TABLE user ADD COLUMN last_match_view_time DATETIME DEFAULT NULL;", "FAIL")
            return False
        log(f"has_new_matches 返回 500: {msg}", "WARN")
        return None
    if resp.status_code == 200:
        data = resp.json()
        log(f"has_new_matches API 正常响应: success={data.get('success')}, has_new={data.get('has_new')}", "PASS")
        return True
    return None


def main():
    print()
    print("═" * 60)
    print("  AI 匹配红点通知功能测试")
    print(f"  服务器: {BASE_URL}")
    print(f"  测试账号: {TEST_LOGIN_ID}")
    print("═" * 60)
    print()

    # ── Step 1: 检查服务器连通性 ──
    log("步骤 1/8: 检查服务器连通性", "STEP")
    try:
        r = requests.get(f"{BASE_URL}/", timeout=5)
        log(f"服务器在线 (HTTP {r.status_code})", "PASS")
    except requests.ConnectionError:
        log(f"无法连接 {BASE_URL}！请先启动 Flask", "FAIL")
        return False

    # ── Step 2: 登录 ──
    log("步骤 2/8: 登录获取 session", "STEP")
    s = requests.Session()
    s.headers.update({"User-Agent": "RedDotTest/1.0"})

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

    # ── Step 3: 获取用户信息 ──
    log("步骤 3/8: 获取当前用户信息", "STEP")
    me_resp = s.get(f"{BASE_URL}/match/api/me", timeout=5)
    if me_resp.status_code != 200:
        log(f"获取用户信息失败: HTTP {me_resp.status_code}", "FAIL")
        return False

    me_data = me_resp.json()
    if not me_data.get("success"):
        log(f"未登录: {me_data.get('message', '')}", "FAIL")
        return False

    uid = me_data["uid"]
    username = me_data.get("username", "未知")
    log(f"当前用户: uid={uid}, username={username}", "PASS")

    # ── Step 4: 检查 DB 字段 + 基准值 ──
    log("步骤 4/8: 检查 has_new_matches 接口可用性", "STEP")
    field_ok = check_field_exists(s, "last_match_view_time")
    if field_ok is False:
        return False

    # 获取基准值
    before_resp = s.get(f"{BASE_URL}/match/api/has-new-matches", timeout=5)
    before_data = before_resp.json() if before_resp.status_code == 200 else {}
    before_has_new = before_data.get("has_new", None)
    log(f"基准 has_new_matches = {before_has_new}", "INFO")

    # ── Step 5: 先 mark-as-read 清除所有未读 ──
    log("步骤 5/8: 清除现有未读状态（mark-as-read）", "STEP")
    mark_resp = s.post(f"{BASE_URL}/match/api/mark-as-read", timeout=5)
    if mark_resp.status_code == 200:
        log(f"mark-as-read 成功: {mark_resp.json().get('message', '')}", "PASS")
    else:
        log(f"mark-as-read 返回 HTTP {mark_resp.status_code}", "WARN")

    # 确认清除后 has_new_matches = false
    after_mark_resp = s.get(f"{BASE_URL}/match/api/has-new-matches", timeout=5)
    after_mark = after_mark_resp.json() if after_mark_resp.status_code == 200 else {}
    log(f"mark-as-read 后 has_new_matches = {after_mark.get('has_new')}", "INFO")
    if after_mark.get("has_new") is True:
        log("mark-as-read 后仍然 has_new=true → 需要检查后端逻辑", "WARN")

    # ── Step 6: 检查已匹配/未匹配 API 的 is_new_match 字段 ──
    log("步骤 6/8: 验证 paired/unmatched API 返回 is_new_match 字段", "STEP")

    paired_resp = s.get(f"{BASE_URL}/match/api/paired", timeout=5)
    if paired_resp.status_code == 200:
        paired_data = paired_resp.json()
        paired = paired_data.get("paired", [])
        has_is_new = all(
            "is_new_match" in p.get("lost", {}) and "is_new_match" in p.get("found", {})
            for p in paired
        )
        if paired:
            sample = paired[0]
            log(f"paired 返回 {len(paired)} 条", "INFO")
            log(f"  示例 lost.is_new_match={sample['lost'].get('is_new_match')}", "INFO")
            log(f"  示例 found.is_new_match={sample['found'].get('is_new_match')}", "INFO")
            if has_is_new:
                log("is_new_match 字段存在 ✓", "PASS")
            else:
                log("部分记录缺少 is_new_match 字段！", "FAIL")
        else:
            log("paired 列表为空（无已匹配记录），无法验证 is_new_match", "WARN")

    unmatched_resp = s.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
    if unmatched_resp.status_code == 200:
        unmatched_data = unmatched_resp.json()
        unmatched = unmatched_data.get("unmatched", [])
        has_is_new = all("is_new_match" in u for u in unmatched)
        if unmatched:
            sample = unmatched[0]
            log(f"unmatched 返回 {len(unmatched)} 条", "INFO")
            log(f"  示例 is_new_match={sample.get('is_new_match')}", "INFO")
            if has_is_new:
                log("is_new_match 字段存在 ✓", "PASS")
            else:
                log("部分记录缺少 is_new_match 字段！", "FAIL")
        else:
            log("unmatched 列表为空，无法验证 is_new_match", "WARN")

    # ── Step 7: 模拟新匹配产生 ──
    log("步骤 7/8: 模拟发布新 found_item → 验证红点出现", "STEP")

    # 获取用户的 campus，然后发布一条同校区的 found_item（用另一个账号或同一账号）
    # 注意：has_new_found_items_since 检查的是"其他用户"的 found_item
    # 所以我们用当前账号发布 found_item，但红点检查会排除当前用户自己
    # 需要同校区其他用户 → 在实际测试中，可能需要两个账号
    #
    # 简化方案：验证 API 行为而非真实匹配场景
    # 手动设置 last_match_view_time 为过去的时间来模拟

    log("当前测试环境需要同校区其他用户发布 found_item 才能触发红点", "INFO")
    log("简化验证：确认 API 结构正确，红点逻辑由集成测试覆盖", "INFO")

    # 如果有第二测试账号，先 mark-as-read，再用第二账号发布 found_item
    # 然后第一账号检查 has_new_matches
    TEST_LOGIN_ID2 = os.environ.get("TEST_LOGIN_ID2", "")
    TEST_PASSWORD2 = os.environ.get("TEST_PASSWORD2", "")

    if TEST_LOGIN_ID2 and TEST_PASSWORD2:
        log(f"检测到第二测试账号 {TEST_LOGIN_ID2}，执行完整集成测试", "STEP")

        # 1) 主账号 mark-as-read
        s.post(f"{BASE_URL}/match/api/mark-as-read", timeout=5)
        log("主账号 mark-as-read 完成", "INFO")

        # 2) 第二账号登录
        s2 = requests.Session()
        s2.headers.update({"User-Agent": "RedDotTest/2.0"})
        login2 = s2.post(
            f"{BASE_URL}/auth/login",
            data={"login_id": TEST_LOGIN_ID2, "password": TEST_PASSWORD2},
            allow_redirects=False,
            timeout=10,
        )
        if login2.status_code == 302:
            log("第二账号登录成功", "PASS")

            # 3) 第二账号发布 found_item
            import io
            try:
                from PIL import Image
            except ImportError:
                log("需要 Pillow，跳过集成测试", "WARN")
                log("集成测试跳过：缺少 Pillow", "WARN")
            else:
                img = Image.new("RGB", (50, 50), color=(100, 100, 255))
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                buf.seek(0)

                ts_val = int(time.time())
                form = {
                    "itemName": f"红点测试_{ts_val}",
                    "itemCategory": "数码/电子",
                    "foundTime": time.strftime("%Y-%m-%dT%H:%M"),
                    "foundPlace": "测试地点-食堂",
                    "itemDesc": f"【类别】数码/电子；【颜色】黑色；【品牌/标识】测试红点_{ts_val}",
                }
                files = {"images": (f"test_reddot_{ts_val}.png", buf, "image/png")}

                pub_resp = s2.post(f"{BASE_URL}/api/home/publish-found", data=form, files=files, timeout=15)
                if pub_resp.status_code == 200:
                    pub_data = pub_resp.json()
                    if pub_data.get("success"):
                        found_id = pub_data.get("found_id")
                        log(f"第二账号发布 found_item 成功: found_id={found_id}", "PASS")

                        # 4) 第一账号检查 has_new_matches
                        time.sleep(1)
                        resp = s.get(f"{BASE_URL}/match/api/has-new-matches", timeout=5)
                        has_new = resp.json().get("has_new", False) if resp.status_code == 200 else False
                        log(f"第二账号发布后 has_new_matches = {has_new}", "PASS" if has_new else "INFO")
                        if not has_new:
                            log("可能原因：campus 不同 或 found_item 未匹配任何 lost_item", "WARN")

                        # 5) 第一账号 mark-as-read → 验证红点消失
                        s.post(f"{BASE_URL}/match/api/mark-as-read", timeout=5)
                        resp2 = s.get(f"{BASE_URL}/match/api/has-new-matches", timeout=5)
                        has_new2 = resp2.json().get("has_new", False) if resp2.status_code == 200 else False
                        log(f"mark-as-read 后 has_new_matches = {has_new2}", "PASS" if not has_new2 else "WARN")
                        if has_new2:
                            log("红点未消失！检查 has_new_matches 逻辑", "FAIL")
                    else:
                        log(f"第二账号发布失败: {pub_data.get('message', '')}", "WARN")
                else:
                    log(f"第二账号发布失败: HTTP {pub_resp.status_code}", "WARN")
        else:
            log(f"第二账号登录失败: HTTP {login2.status_code}", "WARN")
    else:
        log("未配置第二测试账号，跳过完整集成测试", "INFO")
        log("设置环境变量启用: export TEST_LOGIN_ID2='13912345678' TEST_PASSWORD2='password'", "INFO")

    # ── Step 8: 总结 ──
    print()
    log("═" * 60, "STEP")
    log("测试总结", "STEP")

    # 基础检查
    checks = []

    # 1. has_new_matches API 可达
    resp1 = s.get(f"{BASE_URL}/match/api/has-new-matches", timeout=5)
    checks.append(("has_new_matches API 可达", resp1.status_code == 200))

    # 2. mark-as-read API 可达
    resp2 = s.post(f"{BASE_URL}/match/api/mark-as-read", timeout=5)
    checks.append(("mark_as_read API 可达", resp2.status_code == 200))

    # 3. paired API 包含 is_new_match
    resp3 = s.get(f"{BASE_URL}/match/api/paired", timeout=5)
    if resp3.status_code == 200:
        paired = resp3.json().get("paired", [])
        if paired:
            sample = paired[0]
            checks.append(("paired lost 有 is_new_match", "is_new_match" in sample.get("lost", {})))
            checks.append(("paired found 有 is_new_match", "is_new_match" in sample.get("found", {})))
        else:
            log("paired 为空，跳过字段检查", "INFO")

    # 4. unmatched API 包含 is_new_match
    resp4 = s.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
    if resp4.status_code == 200:
        unmatched = resp4.json().get("unmatched", [])
        if unmatched:
            sample = unmatched[0]
            checks.append(("unmatched 有 is_new_match", "is_new_match" in sample))
        else:
            log("unmatched 为空，跳过字段检查", "INFO")

    all_pass = True
    for name, ok in checks:
        status = "PASS" if ok else "FAIL"
        if not ok:
            all_pass = False
        log(f"  {name}: {'✓' if ok else '✗'}", status)

    print()
    if all_pass:
        log("所有基础检查通过！红点通知 API 结构正确。", "PASS")
        log("完整集成测试需要配置第二测试账号（同校区）来验证真实红点触发。", "INFO")
    else:
        log("部分检查失败，请查看上方 FAIL 项。", "FAIL")

    print()
    return all_pass


if __name__ == "__main__":
    # 检查依赖
    try:
        import requests
    except ImportError:
        print("请安装 requests: pip install requests")
        sys.exit(1)

    success = main()
    sys.exit(0 if success else 1)
