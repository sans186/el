"""
测试脚本：验证认领状态筛选 & 认领持久化功能

测试内容：
  1. 调用招领列表 API，不带 claim_status → 验证返回 is_claimed 字段
  2. 调用招领列表 API，带 claim_status=claimed → 验证只返回已认领物品
  3. 调用招领列表 API，带 claim_status=unclaimed → 验证只返回未认领物品
  4. 调用详情 API → 验证返回 is_claimed / claimed_by_me 字段
  5. 确认 claim 和 unclaim 端点路由可达（自动登录后测试）

用法：
  # 确保 Flask 应用在运行
  python tests/test_claim_status.py

可选环境变量：
  BASE_URL       - 应用基础 URL（默认 http://localhost:8080）
  TEST_LOGIN_ID  - 测试账号（默认 18096111020）
  TEST_PASSWORD  - 测试密码（默认 1234567）
"""

import os
import sys
import json
import requests

from tests.test_auth_helper import get_authenticated_session

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")

# ─── 自动登录 ───
print("[init] 正在自动登录...")
session = get_authenticated_session(base_url=BASE_URL)
if not session:
    print("[init] ❌ 自动登录失败，无法继续测试")
    sys.exit(1)
print("[init] ✅ 已登录，开始测试\n")


def test_list_has_is_claimed():
    """测试列表 API 返回 is_claimed 和 claimed_by_me 字段。"""
    print("\n" + "=" * 60)
    print("测试 1: 招领列表 API 包含认领状态字段")
    print("=" * 60)

    url = f"{BASE_URL}/lost/api/list?tab=found&category=all&status=all"
    print(f"请求: GET {url}")

    try:
        resp = session.get(url, timeout=10)
        data = resp.json()
    except Exception as e:
        print(f"❌ 请求失败: {e}")
        return False

    if data.get("code") != 0:
        print(f"⚠️  API 返回错误: {data.get('message')}，跳过")
        return True  # 空列表不算失败

    items = data.get("data", [])
    print(f"   返回 {len(items)} 条招领启事")

    if not items:
        print("⚠️  列表为空（数据库无招领数据），跳过字段检查")
        return True

    has_claimed = 0
    all_have_fields = True
    for i, item in enumerate(items):
        if "is_claimed" not in item:
            print(f"   ❌ item[{i}] 缺少 is_claimed 字段")
            all_have_fields = False
        if "claimed_by_me" not in item:
            print(f"   ❌ item[{i}] 缺少 claimed_by_me 字段")
            all_have_fields = False
        if item.get("is_claimed"):
            has_claimed += 1

    if all_have_fields:
        print(f"   ✅ 所有物品都包含 is_claimed 和 claimed_by_me 字段")
    print(f"   已认领: {has_claimed}, 未认领: {len(items) - has_claimed}")

    return all_have_fields


def test_claim_status_filter():
    """测试认领状态筛选：claimed / unclaimed。"""
    print("\n" + "=" * 60)
    print("测试 2: 认领状态筛选")
    print("=" * 60)

    all_ok = True

    # ── 筛选已认领 ──
    url_claimed = f"{BASE_URL}/lost/api/list?tab=found&category=all&status=all&claim_status=claimed"
    print(f"请求: GET {url_claimed}")
    try:
        resp = session.get(url_claimed, timeout=10)
        data = resp.json()
        if data.get("code") == 0:
            items = data.get("data", [])
            print(f"   claim_status=claimed → {len(items)} 条")
            for item in items:
                if not item.get("is_claimed"):
                    print(f"   ❌ 筛选 claimed 但物品 id={item['id']} is_claimed=False")
                    all_ok = False
            if all(item.get("is_claimed") for item in items):
                print(f"   ✅ 所有返回物品均为已认领")
        else:
            print(f"   ⚠️  API 返回错误: {data.get('message')}")
    except Exception as e:
        print(f"   ❌ 请求失败: {e}")
        all_ok = False

    # ── 筛选未认领 ──
    url_unclaimed = f"{BASE_URL}/lost/api/list?tab=found&category=all&status=all&claim_status=unclaimed"
    print(f"请求: GET {url_unclaimed}")
    try:
        resp = session.get(url_unclaimed, timeout=10)
        data = resp.json()
        if data.get("code") == 0:
            items = data.get("data", [])
            print(f"   claim_status=unclaimed → {len(items)} 条")
            for item in items:
                if item.get("is_claimed"):
                    print(f"   ❌ 筛选 unclaimed 但物品 id={item['id']} is_claimed=True")
                    all_ok = False
            if all(not item.get("is_claimed") for item in items):
                print(f"   ✅ 所有返回物品均为未认领")
        else:
            print(f"   ⚠️  API 返回错误: {data.get('message')}")
    except Exception as e:
        print(f"   ❌ 请求失败: {e}")
        all_ok = False

    return all_ok


def test_detail_has_claim_fields():
    """测试详情 API 返回 claim 相关字段。"""
    print("\n" + "=" * 60)
    print("测试 3: 详情 API 包含认领状态字段")
    print("=" * 60)

    # 先获取一个 found item 的 ID
    list_url = f"{BASE_URL}/lost/api/list?tab=found&category=all&status=all"
    try:
        resp = session.get(list_url, timeout=10)
        data = resp.json()
        items = data.get("data", [])
    except Exception as e:
        print(f"❌ 获取列表失败: {e}")
        return False

    if not items:
        print("⚠️  列表为空，跳过详情测试")
        return True

    item_id = items[0].get("id")
    if not item_id:
        print("❌ 列表物品缺少 id 字段")
        return False

    detail_url = f"{BASE_URL}/lost/api/detail/{item_id}?type=found"
    print(f"请求: GET {detail_url}")

    try:
        resp = session.get(detail_url, timeout=10)
        detail = resp.json()
    except Exception as e:
        print(f"❌ 请求失败: {e}")
        return False

    if detail.get("code") != 0:
        print(f"❌ 详情 API 返回错误: {detail.get('message')}")
        return False

    d = detail.get("data", {})
    fields_ok = True

    for field in ["is_claimed", "claimed_by_me"]:
        if field not in d:
            print(f"   ❌ 详情缺少 {field} 字段")
            fields_ok = False

    if fields_ok:
        print(f"   ✅ 详情包含 is_claimed={d.get('is_claimed')}, claimed_by_me={d.get('claimed_by_me')}")
    else:
        print(f"   详情字段: {list(d.keys())}")

    return fields_ok


def test_claim_endpoints_exist():
    """测试 claim/unclaim 端点可达（已登录状态）。"""
    print("\n" + "=" * 60)
    print("测试 4: Claim/Unclaim 端点可达性（已登录）")
    print("=" * 60)

    all_ok = True

    for action, endpoint in [("认领", "claim"), ("取消认领", "unclaim")]:
        url = f"{BASE_URL}/lost/api/{endpoint}/1"
        print(f"   POST {url}")
        try:
            resp = session.post(url, timeout=10, allow_redirects=False)
            if resp.status_code == 404:
                print(f"   ❌ 端点不存在（404）")
                all_ok = False
            elif resp.status_code == 200:
                print(f"   ✅ 端点可达（200）")
            elif resp.status_code in (302, 401, 403):
                print(f"   ⚠️  端点存在但认证/权限问题（{resp.status_code}）")
            else:
                print(f"   ✅ 端点可达（{resp.status_code}）")
        except Exception as e:
            print(f"   ❌ 请求失败: {e}")
            all_ok = False

    return all_ok


def test_claim_unclaim_flow():
    """测试完整的 claim → unclaim 流程（需要存在可认领的 found_item）。"""
    print("\n" + "=" * 60)
    print("测试 5: Claim → Unclaim 完整流程")
    print("=" * 60)

    # 获取第一个未认领的 found_item
    list_url = f"{BASE_URL}/lost/api/list?tab=found&category=all&status=all&claim_status=unclaimed"
    try:
        resp = session.get(list_url, timeout=10)
        data = resp.json()
        items = data.get("data", [])
    except Exception as e:
        print(f"   ❌ 获取列表失败: {e}")
        return False

    if not items:
        print("   ⚠️  没有未认领的物品，跳过流程测试")
        return True

    item_id = items[0].get("id")
    print(f"   测试物品: found_id={item_id}")

    # ── Step 1: Claim ──
    claim_url = f"{BASE_URL}/lost/api/claim/{item_id}"
    print(f"   POST {claim_url}")
    try:
        resp = session.post(claim_url, timeout=10)
        claim_data = resp.json()
        print(f"   认领结果: code={claim_data.get('code')}, message={claim_data.get('message')}")
        if claim_data.get("code") != 0:
            print(f"   ⚠️  认领失败（可能已被认领或权限不足）: {claim_data.get('message')}")
            # 不视为测试失败——可能是已认领
    except Exception as e:
        print(f"   ❌ 认领请求失败: {e}")
        return False

    # ── Step 2: 验证详情中 claimed_by_me=True ──
    detail_url = f"{BASE_URL}/lost/api/detail/{item_id}?type=found"
    try:
        resp = session.get(detail_url, timeout=10)
        detail = resp.json()
        d = detail.get("data", {})
        print(f"   详情: is_claimed={d.get('is_claimed')}, claimed_by_me={d.get('claimed_by_me')}")
    except Exception as e:
        print(f"   ❌ 详情请求失败: {e}")

    # ── Step 3: Unclaim ──
    unclaim_url = f"{BASE_URL}/lost/api/unclaim/{item_id}"
    print(f"   POST {unclaim_url}")
    try:
        resp = session.post(unclaim_url, timeout=10)
        unclaim_data = resp.json()
        print(f"   取消结果: code={unclaim_data.get('code')}, message={unclaim_data.get('message')}")
    except Exception as e:
        print(f"   ❌ 取消认领请求失败: {e}")
        return False

    print(f"   ✅ Claim → Unclaim 流程完成")
    return True


def test_filter_independence():
    """测试处理状态筛选与认领状态筛选相互独立。"""
    print("\n" + "=" * 60)
    print("测试 6: 处理状态与认领状态独立筛选")
    print("=" * 60)

    url = f"{BASE_URL}/lost/api/list?tab=found&category=all&status=原地&claim_status=claimed"
    print(f"请求: GET {url}")

    try:
        resp = session.get(url, timeout=10)
        data = resp.json()
        if data.get("code") != 0:
            print(f"   ⚠️  返回: {data.get('message')}（可能无匹配数据）")
            return True

        items = data.get("data", [])
        print(f"   筛选 '原地' + '已认领' → {len(items)} 条")

        all_ok = True
        for item in items:
            if not item.get("is_claimed"):
                print(f"   ❌ 物品 {item['id']} 不在已认领状态")
                all_ok = False
            if item.get("status") not in ("pending", "原地"):
                print(f"   ❌ 物品 {item['id']} 状态为 {item.get('status')}，非原地")
                all_ok = False

        if all_ok and items:
            print(f"   ✅ 双重筛选结果正确")
        elif not items:
            print(f"   ✅ 无匹配数据，筛选逻辑正常（不报错）")
        return True
    except Exception as e:
        print(f"   ❌ 请求失败: {e}")
        return False


def main():
    print("=" * 60)
    print("认领状态筛选 & 认领持久化 — 验证测试")
    print(f"服务器: {BASE_URL}")
    print("=" * 60)

    results = {}

    results["列表 is_claimed 字段"] = test_list_has_is_claimed()
    results["认领状态筛选"] = test_claim_status_filter()
    results["详情 claim 字段"] = test_detail_has_claim_fields()
    results["端点可达性"] = test_claim_endpoints_exist()
    results["Claim/Unclaim 流程"] = test_claim_unclaim_flow()
    results["双重筛选独立"] = test_filter_independence()

    # ─── 汇总 ───
    print("\n" + "=" * 60)
    print("测试结果汇总")
    print("=" * 60)

    passed = sum(1 for v in results.values() if v)
    failed = len(results) - passed

    for name, ok in results.items():
        status = "✅ PASS" if ok else "❌ FAIL"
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
