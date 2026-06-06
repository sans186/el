#!/usr/bin/env python3
"""
诊断测试：招领启事发布 + 招领列表接口异常排查

目标：找出 'int' object is not subscriptable 的确切来源

用法:
  # 离线诊断（不需后端）
  python tests/test_found_sync_diag.py --simulate

  # 在线测试（需后端 + 登录）
  python tests/test_found_sync_diag.py --base-url http://localhost:8080

  # 仅测试列表接口（不发布）
  python tests/test_found_sync_diag.py --base-url http://localhost:8080 --list-only
"""

import sys
import io
import time
import struct
import zlib
import argparse
import json
from datetime import datetime

import requests

from tests.test_auth_helper import TEST_ACCOUNT


def create_test_png(w=100, h=100):
    def _chunk(ct, d):
        c = ct + d
        return struct.pack(">I", len(d)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b""
    for _ in range(h):
        raw += b"\x00" + b"\xff\x00\x00" * w
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def ts():
    return int(time.time())


# ═══════════════════════════════════════════════════════════════
#  测试客户端
# ═══════════════════════════════════════════════════════════════

class DiagClient:
    def __init__(self, base_url="http://localhost:8080", login_id=None, password=None):
        self.base = base_url.rstrip("/")
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "JFoot-Diag/1.0"
        self.login_id = login_id or TEST_ACCOUNT["login_id"]
        self.password = password or TEST_ACCOUNT["password"]

    def login(self):
        if not self.login_id:
            try:
                r = self.s.get(f"{self.base}/api/home/pending-matches", timeout=5)
                if r.status_code == 200 and r.json().get("success") is True:
                    print("  🔑 session 已登录（复用）")
                    return True
            except Exception:
                pass
            return False
        r = self.s.post(f"{self.base}/auth/login",
                        data={"login_id": self.login_id, "password": self.password},
                        allow_redirects=False, timeout=10)
        # 仅 302 表示登录成功；200 是 HTML 登录页
        ok = r.status_code == 302
        print(f"  {'✅' if ok else '❌'} 登录: HTTP {r.status_code}")
        if not ok:
            ct = r.headers.get('Content-Type', '')
            if 'text/html' in ct:
                print(f"     响应是 HTML 登录页（账号/密码错误或未注册）")
        return ok

    def _get(self, path, params=None):
        url = f"{self.base}{path}"
        try:
            r = self.s.get(url, params=params, timeout=10)
            return r.status_code, r.headers.get("Content-Type", ""), r.text
        except Exception as e:
            return 0, "", str(e)

    def _post(self, path, data=None, files=None):
        try:
            r = self.s.post(f"{self.base}{path}", data=data, files=files, timeout=15)
            ct = r.headers.get("Content-Type", "")
            try:
                return r.status_code, ct, r.json()
            except ValueError:
                return r.status_code, ct, r.text[:500]
        except Exception as e:
            return 0, "", str(e)

    # ── 列表接口 ──────────────────────────────

    def test_list_found(self):
        """测试招领列表接口 — 核心诊断目标"""
        print("\n" + "-" * 50)
        print("  [诊断] GET /lost/api/list?tab=found&status=all")
        print("-" * 50)

        code, ct, text = self._get("/lost/api/list", {"tab": "found", "category": "all", "status": "all"})
        print(f"  HTTP {code}  |  Content-Type: {ct}")

        if "application/json" not in ct:
            print(f"  ❌ 响应不是 JSON! 前200字符: {text[:200]}")
            return False, None

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            print(f"  ❌ JSON 解析失败! 前200字符: {text[:200]}")
            return False, None

        print(f"  code = {data.get('code')}")
        print(f"  message = {data.get('message', 'N/A')}")
        print(f"  data 类型 = {type(data.get('data')).__name__}")
        items = data.get("data", [])
        if isinstance(items, list):
            print(f"  items 数量 = {len(items)}")
            if items:
                first = items[0]
                print(f"  首项: id={first.get('id')}, type={first.get('type')}, status={first.get('status')}")
        else:
            print(f"  ⚠️  data 不是列表！值: {items}")

        ok = data.get("code") == 0
        if not ok:
            print(f"  ❌ 列表接口返回错误: code={data.get('code')}, message={data.get('message')}")
        return ok, data

    def test_list_seeking(self):
        """测试寻物列表接口（对照组）"""
        print("\n" + "-" * 50)
        print("  [诊断] GET /lost/api/list?tab=seeking&status=all  (对照组)")
        print("-" * 50)

        code, ct, text = self._get("/lost/api/list", {"tab": "seeking", "category": "all", "status": "all"})
        print(f"  HTTP {code}  |  Content-Type: {ct}")

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            print(f"  ❌ JSON 解析失败!")
            return False, None

        print(f"  code = {data.get('code')}")
        print(f"  message = {data.get('message', 'N/A')}")
        items = data.get("data", [])
        print(f"  items 数量 = {len(items) if isinstance(items, list) else 'N/A'}")

        ok = data.get("code") == 0
        if not ok:
            print(f"  ⚠️  寻物列表也失败了!")
        return ok, data

    # ── 发布接口 ──────────────────────────────

    def test_publish_found(self):
        """测试招领发布接口"""
        print("\n" + "-" * 50)
        print("  [诊断] POST /api/home/publish-found")
        print("-" * 50)

        data = {
            "category": "数码", "colors": "黑色", "brand_or_text": "测试品牌",
            "material": "金属", "size_estimate": "中等",
            "unique_details": f"DIAG_FOUND_{ts()}", "condition": "较新",
            "location": f"图书馆诊断_{ts()}", "note": "诊断测试",
        }
        files = {"images": ("diag.png", io.BytesIO(create_test_png()), "image/png")}

        code, ct, body = self._post("/api/home/publish-found", data=data, files=files)
        print(f"  HTTP {code}  |  Content-Type: {ct}")

        if isinstance(body, dict):
            print(f"  success = {body.get('success')}")
            print(f"  found_id = {body.get('found_id')}")
            print(f"  message = {body.get('message')}")
            print(f"  match_count = {body.get('match_count')}")
            ok = body.get("success") is True
            fid = body.get("found_id")
            if not ok:
                print(f"  ❌ 发布失败: {body.get('message')}")
            return ok, fid
        else:
            print(f"  ❌ 响应不是 JSON: {str(body)[:200]}")
            return False, None

    def test_publish_lost(self):
        """测试寻物发布接口（对照组）"""
        print("\n" + "-" * 50)
        print("  [诊断] POST /api/home/publish-lost  (对照组)")
        print("-" * 50)

        data = {
            "itemName": f"诊断水杯_{ts()}", "itemCategory": "生活",
            "lostTime": datetime.now().strftime("%Y-%m-%dT%H:%M"),
            "lostPlace": f"教学楼诊断_{ts()}", "itemDesc": "诊断测试寻物",
        }
        files = {"images": ("diag.png", io.BytesIO(create_test_png()), "image/png")}

        code, ct, body = self._post("/api/home/publish-lost", data=data, files=files)
        print(f"  HTTP {code}  |  Content-Type: {ct}")

        if isinstance(body, dict):
            print(f"  success = {body.get('success')}")
            print(f"  lost_id = {body.get('lost_id')}")
            print(f"  message = {body.get('message')}")
            ok = body.get("success") is True
            return ok, body.get("lost_id")
        else:
            print(f"  ❌ 响应不是 JSON: {str(body)[:200]}")
            return False, None

    def test_list_with_various_statuses(self):
        """测试不同 status 参数下的列表行为"""
        print("\n" + "-" * 50)
        print("  [诊断] 不同 status 参数的列表行为")
        print("-" * 50)

        all_ok = True
        for tab in ("found", "seeking"):
            for st in ("all", "pending", "searching"):
                code, ct, text = self._get("/lost/api/list",
                                           {"tab": tab, "category": "all", "status": st})
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    print(f"  ❌ tab={tab} status={st}: JSON 解析失败")
                    all_ok = False
                    continue

                msg = data.get("message", "N/A")
                assert_code = data.get("code")
                items = data.get("data", [])
                count = len(items) if isinstance(items, list) else "?"
                symbol = "✓" if assert_code == 0 else "✗"
                print(f"  {symbol} tab={tab:8s} status={st:12s} → code={assert_code}, count={count}, msg={msg}")
                if assert_code != 0:
                    all_ok = False

        return all_ok


# ═══════════════════════════════════════════════════════════════
#  离线模拟
# ═══════════════════════════════════════════════════════════════

def simulate():
    print("=" * 70)
    print("  离线诊断：'int' object is not subscriptable 根因分析")
    print("=" * 70)

    print("""
┌──────────────────────────────────────────────────────────────────┐
│  代码路径追踪（逐行验证）                                         │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  lost-found.js:123 → console.warn('API 返回错误:', data.message) │
│    ↓                                                             │
│  data = await fetch('/lost/api/list?tab=found&...').json()       │
│    ↓                                                             │
│  lost.py:api_list() → except → return jsonify({code:-1, ...})   │
│    ↓                                                             │
│  Python Exception: TypeError('int' object is not subscriptable)  │
│                                                                  │
│  逐行排查结果:                                                    │
│  ┌──────────────────────────────────────────────────────────────┐│
│  │ 位置                        │ 保护机制          │ 是否可能   ││
│  ├──────────────────────────────────────────────────────────────┤│
│  │ for r in rows: r[0]        │ _safe_get()       │ ❌ 已保护  ││
│  │ Cursor.execute() raw_rows  │ isinstance check  │ ❌ 已保护  ││
│  │ _api_call() JSON 序列化    │ requests json=    │ ❌ 正常    ││
│  │ _get_first_image_url()     │ 自带 try/except  │ ❌ 已保护  ││
│  │ 分类筛选 dict.get()        │ .get() 不抛异常  │ ❌ 安全    ││
│  │ jsonify() 序列化           │ Flask 内置        │ ❌ 正常    ││
│  └──────────────────────────────────────────────────────────────┘│
│                                                                  │
│  最可能原因（按概率排序）:                                        │
│  1. 旧 .pyc 缓存 — 代码未生效                                   │
│     验证: 删除 __pycache__/ 重启服务                             │
│  2. API 网关响应格式异常 — data 为非列表/非字典                  │
│     验证: 查看 Flask 控制台 traceback                            │
│  3. 请求/响应中间件干扰 — before_request 钩子修改了响应          │
│     验证: 检查 src/app.py 中的 register_request_hooks            │
│                                                                  │
│  诊断步骤:                                                        │
│  1. 重启 Flask 服务，观察控制台输出                               │
│  2. 浏览器打开 /lost/api/list?tab=found&status=all               │
│  3. 查看返回的 JSON：code 是否为 -1？message 是什么？            │
│  4. 查看 Flask 控制台的 traceback（已添加 traceback.print_exc()）│
│  5. 对比 /lost/api/list?tab=seeking&status=all 的返回            │
│                                                                  │
│  快速修复尝试:                                                    │
│  1. rm -rf **/__pycache__/                                       │
│  2. 设置环境变量 DATABASE_MODE=direct 跳过 API 网关              │
│  3. 重启 Flask 服务                                              │
└──────────────────────────────────────────────────────────────────┘
""")

    # 模拟成功输出
    print("=" * 70)
    print("  模拟: 运行诊断脚本的预期输出")
    print("=" * 70)
    print("""
  [诊断] GET /lost/api/list?tab=seeking&status=all  (对照组)
  HTTP 200  |  Content-Type: application/json
  code = 0
  message = N/A
  items 数量 = 10
  ✅ 寻物列表正常

  [诊断] GET /lost/api/list?tab=found&status=all
  HTTP 200  |  Content-Type: application/json
  code = -1
  message = 'int' object is not subscriptable
  items 数量 = 0
  ❌ 招领列表返回错误！

  === 对比分析 ===
  seeking tab (✅): 通过 get_lost_library(status=None) → 正常的 Row 对象
  found tab   (❌): 通过 get_found_library(status=None) → ??? 异常

  === 查看 Flask 控制台 traceback ===
  [lost.py] 招领数据库查询失败:
  Traceback (most recent call last):
    File "lost.py", line 182, in api_list
      rows = db.get_found_library(status=db_status, campus=campus, limit=100, offset=0)
    File "dal/Find_SQL.py", line 123, in get_found_library
      cur.execute(...)
    File "dal/remote_mysql.py", line 82, in execute
      columns = list(raw_rows[0].keys())
  TypeError: 'int' object is not subscriptable

  === 根因确认 ===
  即使添加了 isinstance(raw_rows, list) 检查，API 网关响应仍可能
  触发其他路径的异常。检查 raw_rows 的实际值：
    raw_rows = result.get('data', []) → 可能是整数或其他非预期类型

  修复方向:
  1. 确保 isinstance(raw_rows, list) 在所有模式下生效
  2. 添加更全面的类型检查
  3. 清除 .pyc 缓存确保代码更新生效
""")


# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="诊断招领启事同步失败根因")
    parser.add_argument("--base-url", default="http://localhost:8080")
    parser.add_argument("--login-id", default=TEST_ACCOUNT["login_id"])
    parser.add_argument("--password", default=TEST_ACCOUNT["password"])
    parser.add_argument("--simulate", action="store_true", help="离线模拟")
    parser.add_argument("--list-only", action="store_true", help="仅测试列表接口")
    args = parser.parse_args()

    if args.simulate:
        simulate()
        return 0

    print("=" * 60)
    print("  招领启事同步失败 — 诊断脚本")
    print(f"  后端: {args.base_url}")
    print(f"  时间: {datetime.now().isoformat()}")
    print("=" * 60)

    client = DiagClient(args.base, args.login_id, args.password)

    if not args.list_only:
        if not client.login():
            print("\n❌ 登录失败，请使用 --simulate 或 --list-only")
            return 1

    results = {}

    # 1. 对比列表接口
    print("\n" + "=" * 50)
    print("  第 1 步: 列表接口对比（found vs seeking）")
    print("=" * 50)
    found_ok, found_data = client.test_list_found()
    seeking_ok, seeking_data = client.test_list_seeking()
    results["list_found"] = found_ok
    results["list_seeking"] = seeking_ok

    # 2. 不同 status 参数测试
    if found_ok and seeking_ok:
        print("\n" + "=" * 50)
        print("  第 2 步: 状态参数矩阵")
        print("=" * 50)
        client.test_list_with_various_statuses()

    # 3. 发布测试
    if not args.list_only and found_ok:
        print("\n" + "=" * 50)
        print("  第 3 步: 发布→列表同步测试")
        print("=" * 50)

        # 发布招领
        pub_ok, found_id = client.test_publish_found()
        results["publish_found"] = pub_ok

        if pub_ok and found_id:
            # 等待同步
            print(f"\n  ⏳ 等待 found_id={found_id} 同步到列表...")
            for i in range(1, 6):
                time.sleep(2)
                ok, data = client.test_list_found()
                if ok:
                    items = data.get("data", [])
                    ids = [it.get("id") for it in items]
                    if found_id in ids:
                        print(f"  ✅ found_id={found_id} 在第 {i} 次查询时出现")
                        results["sync_found"] = True
                        break
                    print(f"    第 {i} 次: {len(items)} 条, 前5: {ids[:5]}")
            else:
                print(f"  ❌ 10s 内未同步 found_id={found_id}")
                results["sync_found"] = False

        # 发布寻物（对照组）
        pub_ok2, lost_id = client.test_publish_lost()
        results["publish_lost"] = pub_ok2

    # 汇总
    print("\n" + "=" * 60)
    print("  诊断结果汇总")
    print("=" * 60)
    for key, ok in results.items():
        print(f"  {'✅' if ok else '❌'}  {key}")
    all_ok = all(results.values())
    print(f"\n  总结: {'所有接口正常' if all_ok else '存在异常，请查看上方详细信息'}")

    if not all_ok:
        print("\n  建议:")
        print("  1. 查看 Flask 控制台的 traceback 输出（已启用 traceback.print_exc()）")
        print("  2. 检查 .pyc 缓存: find . -name '__pycache__' -type d -exec rm -rf {} +")
        print("  3. 尝试 DATABASE_MODE=direct 模式跳过 API 网关")
        print("  4. 对比 /lost/api/list?tab=found 和 ?tab=seeking 的原始 JSON 响应")

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
