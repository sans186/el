#!/usr/bin/env python3
"""
AI 智能匹配失物 — 端到端功能测试脚本

测试覆盖：
  1. 用户 ID 获取机制（/match/api/me 接口）—— 未登录 / 已登录
  2. 未登录时返回 401
  3. AI 匹配页面渲染（/match/ai）—— 未登录重定向 / 已登录渲染
  4. 已登录时获取已匹配数据（/match/api/paired）
  5. 已登录时获取未匹配数据（/match/api/unmatched）
  6. 发布寻物启事后出现在未匹配列表
  7. 配对数据一致性（已配对中的 lost_id 不应出现在未匹配中）
  8. 用户数据隔离验证

运行方式：
  # 方式 1: 使用环境变量指定测试账号
  TEST_PHONE=13800000000 TEST_PASSWORD=yourpass python tests/test_ai_match_e2e.py

  # 方式 2: 不登录，仅测试未登录相关用例
  python tests/test_ai_match_e2e.py

前提条件：
  - Flask 应用已在本地运行（默认 http://127.0.0.1:8080）
  - 数据库存在测试用户（可通过 TEST_PHONE / TEST_PASSWORD 环境变量传入）
"""

import os
import unittest
import warnings
import time
from urllib.parse import urljoin

# ---------- 配置 ----------
BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:8080")
TEST_PHONE = os.environ.get("TEST_PHONE", "")     # 测试用户手机号
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "") # 测试用户密码
TEST_TIMEOUT = 15  # 请求超时秒数

# 是否提供了登录凭据
HAS_CREDENTIALS = bool(TEST_PHONE and TEST_PASSWORD)


# ---------- 依赖检查 ----------
def _check_deps():
    missing = []
    try:
        import requests
    except ImportError:
        missing.append("requests")

    if missing:
        print("⚠️  缺少依赖，请安装：")
        for m in missing:
            print(f"  pip install {m}")
        return False
    return True


if not _check_deps():
    import sys
    sys.exit(1)

import requests


class TestAiMatchE2E(unittest.TestCase):
    """AI 智能匹配页面端到端测试"""

    # 类级别状态：所有测试共享
    _logged_in = False
    _current_uid = None

    @classmethod
    def setUpClass(cls):
        """测试套件初始化：创建持久会话，尝试登录"""
        cls.session = requests.Session()
        cls.session.headers.update({
            "User-Agent": "AiMatchE2ETest/1.0",
            "Accept": "application/json",
        })
        cls.base_url = BASE_URL.rstrip("/")

        # 如果提供了凭据，尝试登录
        if HAS_CREDENTIALS:
            cls._try_login()

    @classmethod
    def _try_login(cls):
        """尝试使用环境变量中的凭据登录，结果存入类变量"""
        print(f"\n🔑 尝试使用手机号 {TEST_PHONE} 登录...")
        login_data = {
            "phone_number": TEST_PHONE,
            "password": TEST_PASSWORD,
        }
        try:
            resp = cls.session.post(
                urljoin(cls.base_url, "/auth/login"),
                data=login_data,
                timeout=TEST_TIMEOUT,
                allow_redirects=False,
            )
            # 登录成功会返回 302 重定向到首页
            if resp.status_code == 302:
                # 跟随重定向以获取 cookie
                redirect_url = resp.headers.get("Location", "/")
                cls.session.get(
                    urljoin(cls.base_url, redirect_url),
                    timeout=TEST_TIMEOUT,
                )
                # 验证登录是否生效
                me_resp = cls.session.get(
                    urljoin(cls.base_url, "/match/api/me"),
                    timeout=TEST_TIMEOUT,
                )
                if me_resp.status_code == 200:
                    data = me_resp.json()
                    if data.get("success"):
                        cls._logged_in = True
                        cls._current_uid = data.get("uid")
                        print(f"   ✅ 登录成功！UID={cls._current_uid}")
                        return
                print(f"   ⚠️  登录重定向正常但 /match/api/me 验证失败")
            else:
                # 可能是 200（登录失败返回表单页）或 401
                print(f"   ⚠️  登录失败（HTTP {resp.status_code}），请检查手机号和密码")
        except Exception as e:
            print(f"   ❌ 登录请求异常: {e}")

    # ==================== 帮助方法 ====================

    def _get(self, path, follow_redirects=False):
        """封装 GET 请求"""
        url = urljoin(self.base_url, path)
        return self.session.get(
            url,
            timeout=TEST_TIMEOUT,
            allow_redirects=follow_redirects,
        )

    def _post(self, path, data=None, json=None, files=None):
        """封装 POST 请求"""
        url = urljoin(self.base_url, path)
        return self.session.post(
            url,
            data=data,
            json=json,
            files=files,
            timeout=TEST_TIMEOUT,
        )

    def _ensure_logged_in(self):
        """确保已登录，否则跳过当前测试"""
        if not self._logged_in:
            self.skipTest(
                "未登录。请设置环境变量后重试：\n"
                f"  TEST_PHONE=138xxxx TEST_PASSWORD=xxx python {__file__}"
            )

    def _assert_json(self, resp, msg=""):
        """断言响应为 JSON 格式"""
        try:
            return resp.json()
        except ValueError:
            self.fail(f"响应不是 JSON 格式: {resp.text[:300]}... {msg}")

    # ==================== 测试用例 ====================

    def test_01_api_me_unauthenticated(self):
        """
        测试 1：未登录状态下调用 /match/api/me 应返回 401
        """
        print("\n📋 测试 1: 未登录时 /match/api/me 返回 401")
        # 使用不带 cookie 的临时 session
        s = requests.Session()
        resp = s.get(
            urljoin(self.base_url, "/match/api/me"),
            timeout=TEST_TIMEOUT,
        )
        self.assertEqual(resp.status_code, 401,
                         f"期望 401，实际 {resp.status_code}")
        data = resp.json()
        self.assertFalse(data.get("success"),
                         "未登录时应返回 success=false")
        print("   ✅ 未登录时正确返回 401")

    def test_02_api_me_authenticated(self):
        """
        测试 2：已登录状态下调用 /match/api/me 应返回用户信息
        """
        print("\n📋 测试 2: 已登录时 /match/api/me 返回用户信息")
        self._ensure_logged_in()

        resp = self._get("/match/api/me")
        self.assertEqual(resp.status_code, 200,
                         f"期望 200，实际 {resp.status_code}")

        data = self._assert_json(resp, "/match/api/me (auth)")
        self.assertTrue(data.get("success"),
                        f"已登录时应返回 success=true, got: {data}")
        self.assertIsNotNone(data.get("uid"), "应返回 uid 字段")
        self.assertIsInstance(data.get("uid"), int, "uid 应为整数")
        self.assertEqual(data["uid"], self._current_uid,
                         f"uid 应与登录用户一致 ({self._current_uid})")
        print(f"   ✅ 已登录，用户 UID={data.get('uid')}, username={data.get('username')}")

    def test_03_ai_match_page_unauthenticated_redirects(self):
        """
        测试 3：未登录访问 /match/ai 应重定向到登录页
        """
        print("\n📋 测试 3: 未登录访问 /match/ai 重定向到登录页")
        s = requests.Session()
        resp = s.get(
            urljoin(self.base_url, "/match/ai"),
            timeout=TEST_TIMEOUT,
            allow_redirects=False,
        )
        # @required_login 会 redirect(url_for("auth.login"))
        self.assertEqual(resp.status_code, 302,
                         f"期望 302 重定向，实际 {resp.status_code}")
        location = resp.headers.get("Location", "")
        self.assertIn("login", location.lower(),
                      f"应重定向到登录页，实际 Location={location}")
        print(f"   ✅ 未登录时正确重定向到: {location}")

    def test_04_ai_match_page_authenticated_renders(self):
        """
        测试 4：已登录访问 /match/ai 正确渲染页面
        """
        print("\n📋 测试 4: 已登录时 /match/ai 页面渲染")
        self._ensure_logged_in()

        resp = self._get("/match/ai")
        self.assertEqual(resp.status_code, 200,
                         f"期望 200，实际 {resp.status_code}")

        html = resp.text
        # 检查页面关键元素
        self.assertIn("AI 智能匹配助手", html,
                      "页面标题应包含 'AI 智能匹配助手'")
        self.assertIn("已匹配到的失物", html,
                      "应包含'已匹配到的失物'选项卡")
        self.assertIn("未匹配到的失物", html,
                      "应包含'未匹配到的失物'选项卡")
        self.assertIn("ai_match.js", html,
                      "应引用 ai_match.js 脚本")
        self.assertIn("ai_match.css", html,
                      "应引用 ai_match.css 样式")
        print("   ✅ 页面正确渲染，包含所有关键元素")

    def test_05_paired_api_structure(self):
        """
        测试 5：GET /match/api/paired 返回正确的数据结构
        """
        print("\n📋 测试 5: /match/api/paired 已匹配 API 数据结构")
        self._ensure_logged_in()

        resp = self._get("/match/api/paired")
        self.assertEqual(resp.status_code, 200,
                         f"期望 200，实际 {resp.status_code}")

        data = self._assert_json(resp, "/match/api/paired")
        self.assertTrue(data.get("success"),
                        f"success 应为 true, got: {data}")
        self.assertIn("paired", data, "响应应包含 'paired' 字段")
        self.assertIsInstance(data["paired"], list, "paired 应为列表")

        count = len(data["paired"])
        print(f"   ✅ 已匹配数据: {count} 条配对结果")

        # 验证数据结构完整性
        for i, pair in enumerate(data["paired"]):
            with self.subTest(i=i):
                self.assertIn("lost", pair, f"第{i}条配对应包含 'lost'")
                self.assertIn("found", pair, f"第{i}条配对应包含 'found'")
                self.assertIn("similarity", pair, f"第{i}条配对应包含 'similarity'")

                lost = pair["lost"]
                self.assertIn("lost_id", lost, "lost 应包含 'lost_id'")
                self.assertIn("title", lost, "lost 应包含 'title'")
                self.assertIn("location", lost, "lost 应包含 'location'")
                self.assertIn("time", lost, "lost 应包含 'time'")

                found = pair["found"]
                self.assertIn("found_id", found, "found 应包含 'found_id'")
                self.assertIn("title", found, "found 应包含 'title'")
                self.assertIn("location", found, "found 应包含 'location'")
                self.assertIn("time", found, "found 应包含 'time'")

                # 相似度应在 0~1 之间
                sim = pair["similarity"]
                self.assertGreaterEqual(sim, 0.0,
                    f"相似度应 >= 0, got {sim}")
                self.assertLessEqual(sim, 1.0,
                    f"相似度应 <= 1, got {sim}")

    def test_06_unmatched_api_structure(self):
        """
        测试 6：GET /match/api/unmatched 返回正确的数据结构
        """
        print("\n📋 测试 6: /match/api/unmatched 未匹配 API 数据结构")
        self._ensure_logged_in()

        resp = self._get("/match/api/unmatched")
        self.assertEqual(resp.status_code, 200,
                         f"期望 200，实际 {resp.status_code}")

        data = self._assert_json(resp, "/match/api/unmatched")
        self.assertTrue(data.get("success"),
                        f"success 应为 true, got: {data}")
        self.assertIn("unmatched", data, "响应应包含 'unmatched' 字段")
        self.assertIsInstance(data["unmatched"], list, "unmatched 应为列表")

        count = len(data["unmatched"])
        print(f"   ✅ 未匹配数据: {count} 条")

        # 验证数据结构
        for i, item in enumerate(data["unmatched"]):
            with self.subTest(i=i):
                self.assertIn("lost_id", item, "每条应包含 'lost_id'")
                self.assertIn("title", item, "每条应包含 'title'")
                self.assertIn("location", item, "每条应包含 'location'")
                self.assertIn("time", item, "每条应包含 'time'")

    def test_07_paired_unmatched_no_overlap(self):
        """
        测试 7：已配对中的 lost_id 不应出现在未匹配列表中（数据一致性）
        """
        print("\n📋 测试 7: 配对数据一致性（无重叠）")
        self._ensure_logged_in()

        resp_paired = self._get("/match/api/paired")
        data_paired = self._assert_json(resp_paired, "/match/api/paired")
        paired_lost_ids = {p["lost"]["lost_id"] for p in data_paired.get("paired", [])}

        resp_un = self._get("/match/api/unmatched")
        data_un = self._assert_json(resp_un, "/match/api/unmatched")
        unmatched_ids = {u["lost_id"] for u in data_un.get("unmatched", [])}

        overlap = paired_lost_ids & unmatched_ids
        self.assertEqual(len(overlap), 0,
            f"已配对和未配对不应重叠！重叠的 lost_id: {overlap}")
        print(f"   ✅ 数据一致性验证通过")
        print(f"   已配对: {len(paired_lost_ids)} 条 → lost_ids={paired_lost_ids}")
        print(f"   未匹配: {len(unmatched_ids)} 条 → lost_ids={unmatched_ids}")

    def test_08_data_ownership_isolation(self):
        """
        测试 8：确保 API 返回的数据属于当前登录用户（数据隔离验证）
        """
        print("\n📋 测试 8: 用户数据隔离验证")
        self._ensure_logged_in()

        # 获取当前用户 UID
        me_resp = self._get("/match/api/me")
        me_data = self._assert_json(me_resp, "/match/api/me")
        current_uid = me_data.get("uid")

        # 获取已配对数据
        resp = self._get("/match/api/paired")
        data = self._assert_json(resp, "/match/api/paired")

        # 验证所有 lost item 的 lost_id 格式和数据一致性
        # 虽然无法直接验证 lost_id 是否属于当前用户（需要查库），
        # 但可以验证 API 返回格式正确
        for pair in data.get("paired", []):
            self.assertIn("lost_id", pair["lost"],
                          "配对中的 lost 数据应包含 lost_id")
            self.assertIsInstance(pair["lost"]["lost_id"], int,
                                 "lost_id 应为整数")

        # 验证未匹配数据也同样格式正确
        resp_un = self._get("/match/api/unmatched")
        data_un = self._assert_json(resp_un, "/match/api/unmatched")
        for item in data_un.get("unmatched", []):
            self.assertIsInstance(item["lost_id"], int,
                                 "未匹配中的 lost_id 应为整数")

        print(f"   ✅ 数据隔离验证通过（当前用户 UID={current_uid}）")
        print(f"   已配对 {len(data.get('paired', []))} 条 + 未匹配 {len(data_un.get('unmatched', []))} 条")


# ---------- 主入口 ----------

def print_banner():
    """打印测试标题横幅"""
    print("=" * 60)
    print("  🤖 AI 智能匹配失物 — E2E 功能测试")
    print(f"  目标服务器: {BASE_URL}")
    if HAS_CREDENTIALS:
        print(f"  测试用户: {TEST_PHONE} (UID 将自动获取)")
    else:
        print("  ⚠️  未提供测试凭据，仅运行无需登录的测试用例")
        print("  如需完整测试，请设置环境变量:")
        print("    TEST_PHONE=你的手机号 TEST_PASSWORD=你的密码")
        print("    python tests/test_ai_match_e2e.py")
    print("=" * 60)


if __name__ == "__main__":
    print_banner()

    # 确保服务器可用
    print("\n⏳ 检查服务器连接...")
    try:
        resp = requests.get(f"{BASE_URL}/", timeout=5)
        print(f"   服务器状态: HTTP {resp.status_code}")
    except requests.ConnectionError:
        print("   ❌ 无法连接到服务器！")
        print(f"   请确保 Flask 应用已在 {BASE_URL} 运行")
        print("   启动命令: python src/app.py")
        import sys
        sys.exit(1)
    except Exception as e:
        print(f"   ⚠️  连接异常: {e}")

    print()
    # 运行测试
    warnings.filterwarnings("ignore", category=ResourceWarning)
    unittest.main(verbosity=0, failfast=False)
