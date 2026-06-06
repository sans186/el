"""
测试失物展示界面类别筛选功能
验证招领启事和寻物启事的类别 chip 筛选是否独立且正确工作

用法：
    python tests/test_category_filter.py

可选环境变量：
    BASE_URL       - 后端地址（默认 http://localhost:8080）
    TEST_LOGIN_ID  - 测试账号（默认 18096111020）
    TEST_PASSWORD  - 测试密码（默认 1234567）
"""
import os
import sys
import json
import requests

# ─── 从共享模块导入自动登录 ───
from tests.test_auth_helper import get_authenticated_session

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")

# ─── 自动登录 ───
print("[init] 正在自动登录...")
session = get_authenticated_session(base_url=BASE_URL)
if not session:
    print("[init] ❌ 自动登录失败，无法继续测试")
    sys.exit(1)
print("[init] ✅ 已登录，开始测试\n")


def test_api(tab, category, desc):
    """调用 /lost/api/list 并返回结果"""
    params = {"tab": tab, "category": category, "status": "all"}
    resp = session.get(f"{BASE_URL}/lost/api/list", params=params)
    data = resp.json()

    result = "PASS" if data.get("code") == 0 else "FAIL"
    count = data.get("count", 0)
    items = data.get("data", [])

    # 验证所有返回物品的 description 或 title 包含类别关键词
    cat_map = {
        'card': ['证件', '身份证', '学生证', '校园卡', '银行卡', '公交卡'],
        'digital': ['数码', '手机', '电脑', '平板', '耳机', '充电宝', '电子'],
        'daily': ['生活', '水杯', '雨伞', '钥匙', '衣物', '服饰', '箱包', '生活用品'],
        'book': ['书籍', '书', '文具', '教材', '本子'],
        'other': ['其他'],
    }

    keywords = cat_map.get(category, [])
    match_ok = True
    mismatch_items = []
    for item in items:
        desc = (item.get("description") or "") + (item.get("title") or "")
        if not any(kw in desc for kw in keywords):
            match_ok = False
            mismatch_items.append(f"  id={item['id']} title={item.get('title','')[:40]}")

    filter_ok = "PASS" if match_ok else "FAIL"

    print(f"\n{'='*60}")
    print(f"测试: {desc}")
    print(f"  API: GET /lost/api/list?tab={tab}&category={category}&status=all")
    print(f"  HTTP: {result} | 返回数量: {count}")
    print(f"  类别过滤: {filter_ok}")
    if mismatch_items:
        print(f"  不匹配项 ({len(mismatch_items)}):")
        for m in mismatch_items[:5]:
            print(m)
        if len(mismatch_items) > 5:
            print(f"  ...及其他 {len(mismatch_items)-5} 项")
    return result == "PASS" and filter_ok == "PASS"


def main():
    print("=" * 60)
    print("失物展示界面类别筛选功能测试")
    print(f"服务器: {BASE_URL}")
    print("=" * 60)

    all_pass = True

    # ─── Test 1: 招领启事 — 全部 ───
    r = test_api("found", "all", "招领启事 — 全部（基准）")
    all_pass = all_pass and r

    # ─── Test 2: 招领启事 — 证件 ───
    r = test_api("found", "card", "招领启事 — 证件")
    all_pass = all_pass and r

    # ─── Test 3: 招领启事 — 数码 ───
    r = test_api("found", "digital", "招领启事 — 数码")
    all_pass = all_pass and r

    # ─── Test 4: 招领启事 — 生活 ───
    r = test_api("found", "daily", "招领启事 — 生活")
    all_pass = all_pass and r

    # ─── Test 5: 招领启事 — 书籍 ───
    r = test_api("found", "book", "招领启事 — 书籍")
    all_pass = all_pass and r

    # ─── Test 6: 招领启事 — 其他 ───
    r = test_api("found", "other", "招领启事 — 其他")
    all_pass = all_pass and r

    # ─── Test 7: 寻物启事 — 全部 ───
    r = test_api("seeking", "all", "寻物启事 — 全部（基准）")
    all_pass = all_pass and r

    # ─── Test 8: 寻物启事 — 证件 ───
    r = test_api("seeking", "card", "寻物启事 — 证件")
    all_pass = all_pass and r

    # ─── Test 9: 寻物启事 — 数码 ───
    r = test_api("seeking", "digital", "寻物启事 — 数码")
    all_pass = all_pass and r

    # ─── Test 10: 寻物启事 — 生活 ───
    r = test_api("seeking", "daily", "寻物启事 — 生活")
    all_pass = all_pass and r

    # ─── Test 11: 寻物启事 — 书籍 ───
    r = test_api("seeking", "book", "寻物启事 — 书籍")
    all_pass = all_pass and r

    # ─── Test 12: 寻物启事 — 其他 ───
    r = test_api("seeking", "other", "寻物启事 — 其他")
    all_pass = all_pass and r

    # ─── Test 13: 交叉验证 — 招领和寻物结果互不交叉 ───
    print(f"\n{'='*60}")
    print("测试: 交叉验证 — 搜索池独立性")

    resp_found = session.get(f"{BASE_URL}/lost/api/list", params={"tab": "found", "category": "all"})
    resp_seeking = session.get(f"{BASE_URL}/lost/api/list", params={"tab": "seeking", "category": "all"})

    found_ids = {item["id"] for item in resp_found.json().get("data", []) if item.get("type") == "found"}
    seeking_ids = {item["id"] for item in resp_seeking.json().get("data", []) if item.get("type") == "seeking"}

    # 招领结果不应包含寻物类型
    found_has_seeking = any(item.get("type") == "seeking" for item in resp_found.json().get("data", []))
    seeking_has_found = any(item.get("type") == "found" for item in resp_seeking.json().get("data", []))

    cross_ok = not found_has_seeking and not seeking_has_found
    print(f"  招领结果包含寻物类型: {'是 ⚠️' if found_has_seeking else '否 ✅'}")
    print(f"  寻物结果包含招领类型: {'是 ⚠️' if seeking_has_found else '否 ✅'}")
    print(f"  交叉验证: {'PASS' if cross_ok else 'FAIL'}")
    all_pass = all_pass and cross_ok

    # ─── Test 14: 状态筛选 + 类别筛选组合 ───
    print(f"\n{'='*60}")
    print("测试: 寻物启事 — 状态 + 类别组合筛选")
    resp = session.get(f"{BASE_URL}/lost/api/list", params={
        "tab": "seeking", "category": "card", "status": "未找到"
    })
    data = resp.json()
    items = data.get("data", [])
    combo_ok = all(
        item.get("type") == "seeking" and item.get("status") == "searching"
        for item in items
    )
    print(f"  状态=未找到 + 类别=证件")
    print(f"  返回数量: {len(items)}")
    print(f"  所有项 status='searching': {'是 ✅' if combo_ok else '否 ⚠️'}")
    print(f"  组合筛选: {'PASS' if combo_ok else 'FAIL'}")

    # ─── 总结 ───
    print(f"\n{'='*60}")
    if all_pass:
        print("🎉 所有测试通过！")
    else:
        print("⚠️  存在测试失败，请检查上方输出。")
    print("=" * 60)

    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
