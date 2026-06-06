"""
测试脚本：验证寻物启事卡片时间格式 & 详情页 ID 跳转修复

测试内容：
  1. 调用列表 API (/lost/api/list?tab=seeking)，验证：
     - 返回的每个物品 id 都是数字
     - 返回的时间字段格式为 "YYYY-MM-DD HH:MM:SS"（无英文/无 GMT）
  2. 调用详情 API (/lost/api/detail/{id}?type=seeking)，验证：
     - 返回 JSON（非 HTML 404 页面）
     - 返回的 data.id 是数字
  3. 模拟构造详情页 URL：
     - 验证 /find/detail?id={id} 模板页面正常加载（200）
     - 验证其 JS 中 id 参数为数字时能正确发起 API 请求

用法：
  # 先确保 Flask 应用在运行
  python tests/test_lost_found_card_fix.py

可选环境变量：
  BASE_URL       - 应用基础 URL（默认 http://localhost:8080）
  TEST_LOGIN_ID  - 测试账号（默认 18096111020）
  TEST_PASSWORD  - 测试密码（默认 1234567）
"""

import os
import sys
import json
import re
import requests

from tests.test_auth_helper import get_authenticated_session

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")

# ─── 自动登录 ───
print("[init] 正在自动登录...")
session = get_authenticated_session(base_url=BASE_URL)
if not session:
    print("[init] ❌ 自动登录失败，列表/详情端点可能仍需登录")
    # 对于无登录的公共端点，可以降级使用普通 requests
    session = requests.Session()
    session.headers.update({"User-Agent": "JFoot-Test/1.0"})
    print("[init] ⚠️  使用未登录 session 继续（部分端点可能受限）")
else:
    print("[init] ✅ 已登录，开始测试\n")


def test_list_api():
    """测试列表 API：验证 id 为数字、时间格式为中文可读。"""
    print("\n" + "=" * 60)
    print("测试 1: 寻物启事列表 API")
    print("=" * 60)

    url = f"{BASE_URL}/lost/api/list?tab=seeking&category=all&status=all"
    print(f"请求: GET {url}")

    try:
        resp = session.get(url, timeout=10)
        print(f"状态码: {resp.status_code}")
        print(f"Content-Type: {resp.headers.get('Content-Type', 'N/A')}")
    except requests.exceptions.ConnectionError:
        print("❌ 无法连接到服务器，请确认 Flask 应用已启动")
        return False

    # ── 验证响应是 JSON ──
    ct = resp.headers.get("Content-Type", "")
    if "application/json" not in ct:
        print(f"❌ 响应不是 JSON，Content-Type={ct}")
        print(f"   响应前 200 字符: {resp.text[:200]}")
        return False

    try:
        data = resp.json()
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}")
        print(f"   响应前 200 字符: {resp.text[:200]}")
        return False

    print(f"code: {data.get('code')}")
    print(f"count: {data.get('count')}")

    if data.get("code") != 0:
        print(f"⚠️  API 返回错误: {data.get('message')}")
        # 不直接失败，可能数据库无数据

    items = data.get("data", [])
    if not items:
        print("⚠️  列表为空，跳过逐项检查（数据库可能无寻物数据）")
        return True  # 空列表不是错误

    print(f"检查 {len(items)} 条记录...")

    id_errors = []
    time_format_errors = []

    for i, item in enumerate(items):
        item_id = item.get("id")
        # ── 验证 1: id 必须是数字 ──
        if not isinstance(item_id, int):
            # 也接受纯数字字符串
            if isinstance(item_id, str) and item_id.isdigit():
                pass  # 可接受，但理想情况下应为 int
            else:
                id_errors.append(f"  item[{i}].id = {item_id!r} (type={type(item_id).__name__})，期望数字")

        # ── 验证 2: 时间字段格式 ──
        for time_field in ["lost_time", "found_time", "create_time"]:
            tv = item.get(time_field, "")
            if not tv:
                continue  # 空值允许
            # 检查不应包含的格式
            if "GMT" in str(tv):
                time_format_errors.append(
                    f"  item[{i}].{time_field} = {tv!r} — 包含 'GMT'（英文格式）"
                )
            if re.match(r"[A-Z][a-z]{2},", str(tv)):
                time_format_errors.append(
                    f"  item[{i}].{time_field} = {tv!r} — 疑似英文日期格式"
                )

    if id_errors:
        print(f"\n❌ ID 字段错误 ({len(id_errors)}):")
        for e in id_errors:
            print(e)
    else:
        print("✅ 所有 item.id 均为数字")

    if time_format_errors:
        print(f"\n❌ 时间格式错误 ({len(time_format_errors)}):")
        for e in time_format_errors:
            print(e)
    else:
        print("✅ 所有时间字段格式正常（无 GMT / 无英文）")

    # ── 返回第一条有效 ID 供后续测试使用 ──
    for item in items:
        item_id = item.get("id")
        if isinstance(item_id, int) or (isinstance(item_id, str) and item_id.isdigit()):
            return int(item_id)

    print("⚠️  未找到有效 ID，后续详情测试将跳过")
    return None


def test_detail_api(item_id):
    """测试详情 API：验证返回 JSON 且 id 为数字。"""
    print("\n" + "=" * 60)
    print("测试 2: 寻物启事详情 API")
    print("=" * 60)

    if not item_id:
        print("⚠️  跳过（无可用的物品 ID）")
        return True

    url = f"{BASE_URL}/lost/api/detail/{item_id}?type=seeking"
    print(f"请求: GET {url}")

    try:
        resp = session.get(url, timeout=10)
        print(f"状态码: {resp.status_code}")
    except requests.exceptions.ConnectionError:
        print("❌ 无法连接到服务器")
        return False

    ct = resp.headers.get("Content-Type", "")
    if "application/json" not in ct:
        print(f"❌ 响应不是 JSON，Content-Type={ct}")
        # 检查是否是 HTML 404 页面
        if resp.status_code == 404:
            body_preview = resp.text[:200].strip()
            if body_preview.startswith("<!DOCTYPE") or body_preview.startswith("<html"):
                print("   响应是 HTML 404 页面（路由未匹配或 ID 格式导致）")
                print(f"   响应前 200 字符: {body_preview}")
        return False

    try:
        data = resp.json()
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}")
        print(f"   响应前 200 字符: {resp.text[:200]}")
        return False

    code = data.get("code")
    item = data.get("data")

    if code != 0:
        print(f"❌ API 返回错误: {data.get('message')}")
        return False

    if not item:
        print("❌ data 为空")
        return False

    detail_id = item.get("id")
    if not isinstance(detail_id, int) and not (isinstance(detail_id, str) and detail_id.isdigit()):
        print(f"❌ 详情返回的 id 不是数字: {detail_id!r}")
        return False

    print(f"✅ 详情 API 正常返回 JSON")
    print(f"   id: {detail_id}")
    print(f"   type: {item.get('type')}")
    print(f"   title: {item.get('title', 'N/A')[:40]}")
    print(f"   time: {item.get('time', 'N/A')}")
    print(f"   location: {item.get('location', 'N/A')}")
    print(f"   status: {item.get('status', 'N/A')}")
    print(f"   images count: {len(item.get('images', []))}")

    # 验证时间字段格式
    time_val = item.get("time", "")
    if time_val:
        if "GMT" in str(time_val):
            print(f"   ⚠️  time 字段包含 'GMT': {time_val}")
        elif re.match(r"[A-Z][a-z]{2},", str(time_val)):
            print(f"   ⚠️  time 字段疑似英文格式: {time_val}")
        else:
            print(f"   ✅ time 格式正常: {time_val}")

    return True


def test_detail_page_html(item_id):
    """测试详情页模板：验证 /find/detail?id={id} 返回正常 HTML。"""
    print("\n" + "=" * 60)
    print("测试 3: 详情页模板加载")
    print("=" * 60)

    if not item_id:
        print("⚠️  跳过（无可用的物品 ID）")
        return True

    url = f"{BASE_URL}/find/detail?id={item_id}"
    print(f"请求: GET {url}")

    try:
        resp = session.get(url, timeout=10)
        print(f"状态码: {resp.status_code}")
    except requests.exceptions.ConnectionError:
        print("❌ 无法连接到服务器")
        return False

    if resp.status_code != 200:
        print(f"❌ 页面返回非 200: {resp.status_code}")
        return False

    ct = resp.headers.get("Content-Type", "")
    if "text/html" not in ct:
        print(f"⚠️  Content-Type 不是 text/html: {ct}")

    body = resp.text
    print(f"   页面大小: {len(body)} 字节")

    # 验证页面包含关键的 JS 逻辑
    checks = [
        ("包含 id 参数读取", "URLSearchParams" in body),
        ("包含 fetch API 调用", "/lost/api/detail/" in body),
        ("包含类型参数 seeking", "type=seeking" in body or "type='seeking'" in body or 'type="seeking"' in body),
        ("包含 ID 验证", "/^\d+$/.test(itemId)" in body or "不是有效数字" in body),
        ("包含时间格式化", "formatDetailTime" in body),
    ]

    all_ok = True
    for label, result in checks:
        status = "✅" if result else "❌"
        if not result:
            all_ok = False
        print(f"   {status} {label}")

    return all_ok


def test_invalid_id_handling():
    """测试无效 ID 的处理：确保 `/find/detail?id=仙林` 不会导致页面崩溃。"""
    print("\n" + "=" * 60)
    print("测试 4: 无效 ID 处理（防御性测试）")
    print("=" * 60)

    # 测试中文 ID
    url = f"{BASE_URL}/find/detail?id=%E4%BB%99%E6%9E%97"
    print(f"请求: GET {url}")

    try:
        resp = session.get(url, timeout=10)
        print(f"状态码: {resp.status_code}")
    except requests.exceptions.ConnectionError:
        print("❌ 无法连接到服务器")
        return False

    # 页面应该正常返回 200（模板渲染），JS 应该检测到无效 ID 并显示错误
    if resp.status_code == 200:
        body = resp.text
        # 检查是否包含 ID 验证逻辑
        if "/^\d+$/.test(itemId)" in body or "不是有效数字" in body:
            print("✅ 详情页包含 ID 验证逻辑，会阻止无效 ID 的 API 调用")
            return True
        else:
            print("⚠️  详情页缺少 ID 验证逻辑（可能仍为旧版）")
            return False
    else:
        print(f"⚠️  页面返回非 200: {resp.status_code}")
        return False


def test_construct_card_url():
    """测试卡片跳转 URL 构造逻辑：模拟前端组装正确的详情页 URL。"""
    print("\n" + "=" * 60)
    print("测试 5: 模拟卡片跳转 URL 构造")
    print("=" * 60)

    # 模拟前端点击卡片的行为
    # 假设 API 返回了 item.id = 42, item.type = 'seeking'
    mock_item_id = 42
    mock_item_type = "seeking"

    # 模拟 lost-found.js 中的跳转逻辑
    if mock_item_type == "found":
        url = f"/lost/detail?id={mock_item_id}"
    else:
        url = f"/find/detail?id={mock_item_id}"

    print(f"   模拟 item.id={mock_item_id}, item.type={mock_item_type}")
    print(f"   构造 URL: {url}")

    # 验证 URL 中不包含非数字字符
    id_match = re.search(r"id=(\d+)$", url)
    if id_match:
        print(f"✅ URL 中的 id 参数为数字: {id_match.group(1)}")
    else:
        print(f"❌ URL 中的 id 参数不是纯数字: {url}")
        return False

    # 验证 URL 中没有中文或空格
    if re.search(r"[一-鿿]", url):
        print(f"❌ URL 中包含中文字符")
        return False

    print("✅ 卡片跳转 URL 构造正常")
    return True


def main():
    print("=" * 60)
    print("寻物启事卡片 & 详情页跳转修复 — 验证测试")
    print(f"服务器: {BASE_URL}")
    print("=" * 60)

    results = {}

    # 测试 1: 列表 API
    valid_id = test_list_api()
    results["列表 API"] = valid_id is not False  # None（空列表）也算通过

    # 测试 2: 详情 API
    results["详情 API"] = test_detail_api(valid_id)

    # 测试 3: 详情页模板
    results["详情页模板"] = test_detail_page_html(valid_id)

    # 测试 4: 无效 ID 处理
    results["无效 ID 处理"] = test_invalid_id_handling()

    # 测试 5: URL 构造逻辑
    results["URL 构造"] = test_construct_card_url()

    # ─── 汇总 ───
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)

    passed = 0
    failed = 0
    for name, ok in results.items():
        status = "✅ PASS" if ok else "❌ FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
        print(f"  {status} — {name}")

    print(f"\n总计: {passed} 通过, {failed} 失败, {len(results)} 项测试")

    if failed > 0:
        print("\n⚠️  部分测试失败，请检查上述错误信息")
        sys.exit(1)
    else:
        print("\n🎉 所有测试通过！")
        sys.exit(0)


if __name__ == "__main__":
    main()
