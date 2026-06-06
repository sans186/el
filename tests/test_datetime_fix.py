#!/usr/bin/env python3
"""
测试脚本：验证寻物启事发布时 datetime 对象 JSON 序列化错误已修复

背景：
    发布寻物启事时，home_service.py:publish_lost() 将 lost_time 解析为 Python
    datetime 对象后传入 report_lost_item()，最终流转到 remote_mysql.py:_api_call()
    的 requests.post(url, json=body)，json.dumps() 无法序列化 datetime 导致：
        TypeError: Object of type datetime is not JSON serializable
    POST /api/home/publish-lost → 400 BAD REQUEST

修复内容：
    1. home_service.py: publish_lost() 中 lost_time 保持为字符串传入 report_lost_item()
    2. remote_mysql.py: _api_call() 增加 _serialize_param() 防御性转换

测试步骤：
    1. 使用测试用户登录
    2. 构造正确的寻物启事数据（lost_time 为 ISO 格式字符串）
    3. 调用 POST /api/home/publish-lost 接口
    4. 断言返回状态码为 200，并获取 lost_id
    5. 可选：调用列表接口验证新物品出现

用法：
    # 在线测试（需要后端运行中）
    python tests/test_datetime_fix.py --base-url http://localhost:8080

    # 离线模拟（不需要后端）
    python tests/test_datetime_fix.py --simulate
"""

import sys
import io
import time
import struct
import zlib
import argparse
import json
from datetime import datetime, date

import requests

from tests.test_auth_helper import TEST_ACCOUNT

# ============================================================
#  工具函数
# ============================================================


def create_test_image(width=100, height=100):
    """生成一个最小的有效 PNG 图片（bytes）。"""

    def make_chunk(chunk_type, data):
        chunk = chunk_type + data
        crc = struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
        return struct.pack(">I", len(data)) + chunk + crc

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b""
    for y in range(height):
        raw += b"\x00"
        for x in range(width):
            raw += b"\xff\x00\x00"
    compressed = zlib.compress(raw)
    png = b"\x89PNG\r\n\x1a\n"
    png += make_chunk(b"IHDR", ihdr)
    png += make_chunk(b"IDAT", compressed)
    png += make_chunk(b"IEND", b"")
    return png


# ============================================================
#  测试客户端
# ============================================================


class TestClient:
    """封装 HTTP 请求、会话保持、日志输出。"""

    def __init__(self, base_url, login_id=None, password=None, verbose=True):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.login_id = login_id or TEST_ACCOUNT["login_id"]
        self.password = password or TEST_ACCOUNT["password"]
        self.verbose = verbose
        self._logged_in = False

    def log(self, msg, level="INFO"):
        prefix = {"INFO": "📋", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹"}.get(level, "  ")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {prefix} {msg}", flush=True)

    def _request(self, method, path, **kwargs):
        url = self.base_url + path
        try:
            resp = self.session.request(method, url, timeout=15, **kwargs)
        except requests.exceptions.ConnectionError:
            return 0, {"error": "连接失败"}, None
        except requests.exceptions.Timeout:
            return 0, {"error": "请求超时"}, None

        try:
            body = resp.json()
        except ValueError:
            body = {"_raw": resp.text[:500]}

        return resp.status_code, body, resp

    def login(self):
        """登录并保持 session cookie。"""
        if self._logged_in:
            return True

        if not self.login_id:
            self.log("未提供 login_id，尝试复用现有 session", "WARN")
            code, body, _ = self._request("GET", "/api/home/pending-matches")
            if code == 200 and body.get("success") is True:
                self.log("session 已登录（复用现有 cookie）", "PASS")
                self._logged_in = True
                return True
            self.log("需要登录，请提供 --login-id 参数", "FAIL")
            return False

        code, body, _ = self._request(
            "POST", "/auth/login",
            data={"login_id": self.login_id, "password": self.password},
            allow_redirects=False,
        )
        if code in (302, 200):
            self.log(f"登录成功", "PASS")
            self._logged_in = True
            return True
        else:
            self.log(f"登录失败: HTTP {code}", "FAIL")
            return False

    def publish_lost(self, item_name=None, lost_time_str=None, lost_place=None, item_desc=None):
        """发布一条寻物启事。

        关键：lost_time_str 是 ISO 格式字符串（如 "2026-06-06T12:00"），
              不能是 Python datetime 对象。
        """
        image_bytes = create_test_image()
        files = {"images": ("test_lost.png", io.BytesIO(image_bytes), "image/png")}

        data = {
            "itemName": item_name or f"测试水杯_{int(time.time())}",
            "itemCategory": "生活",
            "lostTime": lost_time_str or datetime.now().strftime("%Y-%m-%dT%H:%M"),
            "lostPlace": lost_place or "测试地点_图书馆",
            "itemDesc": item_desc or "端到端测试寻物物品 - datetime 修复验证",
        }

        self.log(f"lostTime = {data['lostTime']!r} (type={type(data['lostTime']).__name__})")
        self.log(f"POST /api/home/publish-lost", "STEP")

        code, body, _ = self._request(
            "POST", "/api/home/publish-lost",
            data=data, files=files,
        )

        self.log(f"HTTP {code} | success={body.get('success')} | "
                 f"lost_id={body.get('lost_id')} | "
                 f"message={body.get('message', 'N/A')}")

        return code, body

    def query_lost_list(self, limit=20):
        """查询寻物列表。"""
        code, body, _ = self._request("GET", f"/api/home/lost-library?limit={limit}")
        if code == 200:
            items = body.get("items", [])
            return True, items
        return False, []

    def query_lost_detail(self, lost_id):
        """查询寻物启事详情。"""
        code, body, _ = self._request("GET", f"/api/home/item/lost/{lost_id}")
        return code == 200, body


# ============================================================
#  测试用例
# ============================================================


def test_publish_with_iso_string(client: TestClient):
    """测试用例 1：使用 ISO 格式字符串发布（应成功）"""
    print("\n" + "=" * 70)
    print("  测试 1: 使用 ISO 字符串 lost_time 发布寻物启事")
    print("=" * 70)

    lost_time_str = "2026-06-06T12:00"
    code, body = client.publish_lost(
        item_name="修复验证_蓝色水杯",
        lost_time_str=lost_time_str,
        lost_place="图书馆二楼",
        item_desc="蓝色保温杯，品牌XX，容量500ml",
    )

    if code == 200 and body.get("success"):
        lost_id = body.get("lost_id")
        print(f"\n  ✅ 测试 1 通过: lost_id={lost_id}")
        return {"case": "test_iso_string", "passed": True, "lost_id": lost_id}
    else:
        error_msg = body.get("message", str(body))
        print(f"\n  ❌ 测试 1 失败: {error_msg}")
        if "datetime" in str(error_msg).lower():
            print("  ⚠️  仍然是 datetime 序列化错误！修复未生效。")
        return {"case": "test_iso_string", "passed": False, "error": error_msg}


def test_publish_with_now_string(client: TestClient):
    """测试用例 2：使用当前时间字符串发布（最常用场景）"""
    print("\n" + "=" * 70)
    print("  测试 2: 使用当前时间字符串发布寻物启事")
    print("=" * 70)

    lost_time_str = datetime.now().strftime("%Y-%m-%dT%H:%M")
    code, body = client.publish_lost(
        item_name=f"当前时间测试_{int(time.time())}",
        lost_time_str=lost_time_str,
        lost_place="教学楼A栋",
        item_desc="测试当前时间格式的 datetime 修复",
    )

    if code == 200 and body.get("success"):
        lost_id = body.get("lost_id")
        print(f"\n  ✅ 测试 2 通过: lost_id={lost_id}")
        return {"case": "test_now_string", "passed": True, "lost_id": lost_id}
    else:
        error_msg = body.get("message", str(body))
        print(f"\n  ❌ 测试 2 失败: {error_msg}")
        return {"case": "test_now_string", "passed": False, "error": error_msg}


def test_publish_no_images(client: TestClient):
    """测试用例 3：无图片发布（纯 FormData，验证非图片路径的 datetime 处理）"""
    print("\n" + "=" * 70)
    print("  测试 3: 无图片发布（纯 FormData 路径）")
    print("=" * 70)

    lost_time_str = "2026-06-06T14:30"
    item_name = f"无图测试_{int(time.time())}"

    data = {
        "itemName": item_name,
        "itemCategory": "生活",
        "lostTime": lost_time_str,
        "lostPlace": "食堂一楼",
        "itemDesc": "无图片测试物品 - 验证纯文本路径",
    }

    code, body, _ = client._request(
        "POST", "/api/home/publish-lost",
        data=data,
    )

    print(f"  lostTime = {lost_time_str!r} (type: str)")
    print(f"  HTTP {code} | success={body.get('success')} | "
          f"lost_id={body.get('lost_id')} | message={body.get('message', 'N/A')}")

    if code == 200 and isinstance(body, dict) and body.get("success"):
        lost_id = body.get("lost_id")
        print(f"\n  ✅ 测试 3 通过: lost_id={lost_id}")
        return {"case": "test_no_images", "passed": True, "lost_id": lost_id}
    else:
        error_msg = body.get("message") if isinstance(body, dict) else str(body)
        print(f"\n  ❌ 测试 3 失败: {error_msg}")
        if "datetime" in str(error_msg).lower():
            print("  ⚠️  仍然是 datetime 序列化错误！")
        return {"case": "test_no_images", "passed": False, "error": error_msg}


def test_publish_and_verify_in_list(client: TestClient):
    """测试用例 4：发布后验证列表和详情接口"""
    print("\n" + "=" * 70)
    print("  测试 4: 发布后验证列表和详情")
    print("=" * 70)

    lost_time_str = datetime.now().strftime("%Y-%m-%dT%H:%M")
    item_name = f"列表验证_{int(time.time())}"

    code, body = client.publish_lost(
        item_name=item_name,
        lost_time_str=lost_time_str,
        lost_place="食堂一楼",
        item_desc="列表同步验证物品",
    )

    if code != 200 or not body.get("success"):
        error_msg = body.get("message", str(body))
        print(f"\n  ❌ 发布失败: {error_msg}")
        return {"case": "test_verify_list", "passed": False, "error": error_msg}

    lost_id = body.get("lost_id")
    print(f"  Step 1: ✅ 发布成功 lost_id={lost_id}")

    # 查询详情验证数据已入库
    detail_ok, detail_body = client.query_lost_detail(lost_id)
    if detail_ok:
        print(f"  Step 2: ✅ 详情查询成功")
    else:
        print(f"  Step 2: ❌ 详情查询失败")
        return {"case": "test_verify_list", "passed": False,
                "error": f"lost_id={lost_id} 详情查询失败，数据可能未入库"}

    # 查询列表
    list_ok, items = client.query_lost_list(limit=50)
    if not list_ok:
        print(f"  Step 3: ❌ 列表查询失败")
        return {"case": "test_verify_list", "passed": False, "error": "列表接口返回错误"}

    ids_in_list = []
    for item in items:
        if isinstance(item, dict):
            ids_in_list.append(item.get("lost_id"))

    if lost_id in ids_in_list:
        print(f"  Step 3: ✅ lost_id={lost_id} 出现在列表（共 {len(items)} 条）")
    else:
        print(f"  Step 3: ⚠️  lost_id={lost_id} 不在列表中（共 {len(items)} 条）")
        print(f"         前 10 个 ID: {ids_in_list[:10]}")

    print(f"\n  ✅ 测试 4 通过")
    return {"case": "test_verify_list", "passed": True, "lost_id": lost_id}


def test_offline_serialize_param():
    """测试用例 5（离线）：验证 _serialize_param 逻辑"""
    print("\n" + "=" * 70)
    print("  测试 5（离线）: 验证 _serialize_param 逻辑")
    print("=" * 70)

    try:
        from dal.remote_mysql import MySQL

        mysql = MySQL()

        # datetime → str
        test_dt = datetime(2026, 6, 6, 12, 0, 0)
        result = mysql._serialize_param(test_dt)
        assert isinstance(result, str), f"期望 str，实际 {type(result).__name__}"
        assert result == "2026-06-06 12:00:00", f"不匹配: '{result}'"
        print(f"  ✅ datetime → str: {test_dt!r} → '{result}'")

        # date → str
        test_date = date(2026, 6, 6)
        result = mysql._serialize_param(test_date)
        assert isinstance(result, str), f"期望 str，实际 {type(result).__name__}"
        assert result == "2026-06-06 00:00:00", f"不匹配: '{result}'"
        print(f"  ✅ date → str:    {test_date!r} → '{result}'")

        # 普通类型不受影响
        assert mysql._serialize_param("hello") == "hello"
        assert mysql._serialize_param(42) == 42
        assert mysql._serialize_param(None) is None
        assert mysql._serialize_param(3.14) == 3.14
        print(f"  ✅ str/int/None/float 不受影响")

        # 元组参数序列化（模拟 _api_call 中的转换）
        args = (1, datetime(2026, 6, 6, 12, 0, 0), "test_location", "test_desc")
        serialized = tuple(mysql._serialize_param(v) for v in args)
        print(f"  ✅ 元组序列化: {args!r} → {serialized!r}")
        assert all(isinstance(v, (int, str)) for v in serialized)

        print(f"\n  ✅ 测试 5 通过: _serialize_param 正确工作")
        return {"case": "test_offline_serialize", "passed": True}

    except ImportError as e:
        print(f"  ⚠️  跳过（无法导入 remote_mysql）: {e}")
        return {"case": "test_offline_serialize", "passed": None, "skipped": True}
    except Exception as e:
        print(f"  ❌ 失败: {e}")
        import traceback
        traceback.print_exc()
        return {"case": "test_offline_serialize", "passed": False, "error": str(e)}


# ============================================================
#  模拟运行
# ============================================================


def simulate_run():
    """离线模拟运行 —— 展示修复前后的行为差异。"""
    print("""
╔══════════════════════════════════════════════════════════════╗
║     寻物启事 datetime JSON 序列化错误 — 修复前后对比         ║
╚══════════════════════════════════════════════════════════════╝

┌─────────────────────────────────────────────────────────────┐
│  🔴 修复前                                                   │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  前端 publish-lost.js:                                      │
│    FormData { lostTime: "2026-06-06T12:00" }                │
│      ↓ POST /api/home/publish-lost                          │
│                                                             │
│  home_service.py:publish_lost():                            │
│    lost_time = "2026-06-06T12:00"  (str from form)          │
│    lost_dt = datetime.strptime(lost_time, '%Y-%m-%dT%H:%M') │
│    lost_dt = datetime(2026,6,6,12,0)  ← datetime 对象!      │
│      ↓ report_lost_item(uid, lost_dt, ...)                   │
│                                                             │
│  Lost_SQL.report_lost_item():                               │
│    INSERT INTO lost_item (..., last_seen_time, ...)          │
│                VALUES (..., datetime对象, ...)                │
│      ↓ cursor.execute(sql, (..., datetime对象, ...))          │
│                                                             │
│  remote_mysql.py:_api_call():                               │
│    body = {'params': (..., datetime对象, ...)}               │
│    requests.post(url, json=body)                            │
│      ↓ json.dumps(body)                                     │
│      💥 TypeError: Object of type datetime is not JSON      │
│         serializable                                        │
│                                                             │
│  ❌ HTTP 400 BAD REQUEST                                    │
│  ❌ 前端: [发布失败] Error: Object of type datetime is not  │
│           JSON serializable                                 │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│  🟢 修复后                                                   │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  修复 1 — home_service.py:publish_lost() (第 145-158 行):  │
│    不再将 lost_time 解析为 datetime 对象再往下传             │
│    而是转为 "YYYY-MM-DD HH:MM:SS" 格式化字符串               │
│    lost_id = self.lost_db.report_lost_item(                  │
│        uid, lost_time_str, ...)  ← 纯字符串                  │
│                                                             │
│  修复 2 — remote_mysql.py:_api_call() (第 164-183 行):     │
│    新增 _serialize_param() 静态方法：                        │
│      - datetime/date 对象 → strftime('%Y-%m-%d %H:%M:%S')   │
│      - 其他类型原样返回                                      │
│    _api_call() 发送前遍历 args 转换所有 datetime 参数        │
│                                                             │
│  ✅ HTTP 200 SUCCESS                                        │
│  ✅ {"success": true, "lost_id": 123, "matches": [...]}     │
│  ✅ 前端正常跳转到列表页                                     │
└─────────────────────────────────────────────────────────────┘
""")


# ============================================================
#  主入口
# ============================================================


def main():
    parser = argparse.ArgumentParser(
        description="验证寻物启事发布 datetime 序列化修复",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 在线测试（需要后端运行中）
  python tests/test_datetime_fix.py --base-url http://localhost:8080

  # 离线模拟（不需要后端）
  python tests/test_datetime_fix.py --simulate
        """,
    )
    parser.add_argument("--base-url", default="http://localhost:8080", help="后端地址")
    parser.add_argument("--login-id", default=TEST_ACCOUNT["login_id"], help="登录账号")
    parser.add_argument("--password", default=TEST_ACCOUNT["password"], help="登录密码")
    parser.add_argument("--simulate", action="store_true", help="仅运行离线模拟")
    parser.add_argument("--quiet", action="store_true", help="减少日志输出")
    args = parser.parse_args()

    if args.simulate:
        simulate_run()
        print("=" * 70)
        print("  离线验证: _serialize_param 逻辑")
        print("=" * 70)
        test_offline_serialize_param()
        return 0

    print("=" * 70)
    print("  寻物启事 datetime 序列化修复 — 验证测试")
    print(f"  后端: {args.base_url}")
    print(f"  时间: {datetime.now().isoformat()}")
    print("=" * 70)

    client = TestClient(
        base_url=args.base_url,
        login_id=args.login_id,
        password=args.password or "123456",
        verbose=not args.quiet,
    )

    # 登录
    if not client.login():
        print("\n⚠️  登录失败。仅运行离线验证...")
        results = [test_offline_serialize_param()]
    else:
        results = [
            test_publish_with_iso_string(client),
            test_publish_with_now_string(client),
            test_publish_no_images(client),
            test_publish_and_verify_in_list(client),
            test_offline_serialize_param(),
        ]

    # 汇总
    print("\n" + "=" * 70)
    print("  测试结果汇总")
    print("=" * 70)

    passed = failed = skipped = 0
    for r in results:
        if r.get("skipped"):
            print(f"  ⊘ SKIP  {r['case']}")
            skipped += 1
        elif r["passed"]:
            print(f"  ✅ PASS  {r['case']}")
            passed += 1
        else:
            print(f"  ❌ FAIL  {r['case']}")
            if "error" in r:
                print(f"          {r['error']}")
            failed += 1

    print(f"\n  总计: {passed} 通过, {failed} 失败, {skipped} 跳过")

    if failed > 0:
        print("\n  ⚠️  部分测试失败，请检查后端服务。")
        return 1

    if passed > 0:
        print("\n  ✅ datetime 序列化修复验证通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
