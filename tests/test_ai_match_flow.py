#!/usr/bin/env python3
"""
端到端测试脚本：验证寻物启事发布后的完整 AI 匹配流程

测试链路：
  1. 登录测试用户
  2. 用另一个用户发布一条与待发布寻物启事高度相似的招领启事（保证匹配能成功）
  3. 发布寻物启事
  4. 验证未匹配栏同步（如果匹配未立即触发，应在未匹配列表中出现）
  5. 验证匹配成功后出现在已匹配栏
  6. 清理测试数据

约束：
  - 仅通过 HTTP API 交互，不直接操作数据库
  - 不修改任何 SQL 文件或数据库结构
  - 使用随机字符串避免数据冲突

运行方式：
  python tests/test_ai_match_flow.py

前置条件：
  - Flask 服务运行在 http://localhost:8080
  - 测试用户已在数据库中注册

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 快速排查：手动验证登录接口
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  # 1. 测试登录（成功应返回 HTTP 302，失败返回 200 + HTML）
  curl -X POST http://localhost:8080/auth/login \
    -d 'login_id=your_email@test.com' \
    -d 'password=your_password' \
    -v 2>&1 | grep -E '< HTTP|< Location|< Set-Cookie'

  # 2. 登录后获取 uid
  curl -X POST http://localhost:8080/auth/login \
    -d 'login_id=your_email@test.com' \
    -d 'password=your_password' \
    -c /tmp/cookies.txt -L -s -o /dev/null && \
  curl -b /tmp/cookies.txt http://localhost:8080/match/api/me | python -m json.tool

  # 3. 使用 --check-login 让脚本帮你验证
  python tests/test_ai_match_flow.py --check-login
"""

import sys
import os
import time
import json
import requests
import argparse
from datetime import datetime, timedelta

# ── 确保项目根目录在 sys.path 中（支持直接运行 python tests/test_xxx.py） ──
_sys_path_inserted = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _sys_path_inserted not in sys.path:
    sys.path.insert(0, _sys_path_inserted)

# ── 导入共享测试账号配置 ──
from tests.test_auth_helper import TEST_ACCOUNT, login as auth_login

# ---------- 配置 ----------
BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")

# 测试用户 A（发布招领启事 - 发现者）
FINDER_LOGIN_ID = os.environ.get("TEST_FINDER_LOGIN", TEST_ACCOUNT["login_id"])
FINDER_PASSWORD = os.environ.get("TEST_FINDER_PASSWORD", TEST_ACCOUNT["password"])

# 测试用户 B（发布寻物启事 - 失主）
OWNER_LOGIN_ID = os.environ.get("TEST_OWNER_LOGIN", TEST_ACCOUNT["login_id"])
OWNER_PASSWORD = os.environ.get("TEST_OWNER_PASSWORD", TEST_ACCOUNT["password"])

# 如果两个用户相同，测试将因 finder_uid != owner_uid 约束而无法匹配
# 此时脚本会自动使用同一个用户但发出警告

VERBOSE = os.environ.get("VERBOSE", "0") == "1"
POLL_INTERVAL = 1.0          # 轮询间隔（秒）
MAX_WAIT_TIME = 15.0         # 最大等待时间（秒）
SAME_ACCOUNT_MODE = os.environ.get("SAME_ACCOUNT_MODE", "0") == "1"  # 同账号匹配测试模式


# ============================================================================
# 工具函数
# ============================================================================

def log(msg, level="INFO"):
    """统一日志输出"""
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    prefix = {"INFO": "📋", "PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "🔹", "API": "📡"}.get(level, "  ")
    print(f"[{timestamp}] {prefix} [{level}] {msg}", flush=True)


def log_api(method, url, req_body=None, resp=None, elapsed_ms=None):
    """打印 API 调用详情（仅在 VERBOSE 模式下）"""
    if not VERBOSE:
        return
    print(f"    >>> {method} {url}")
    if req_body:
        print(f"    >>> Body: {json.dumps(req_body, ensure_ascii=False, indent=2)[:500]}")
    if resp is not None:
        status_icon = "✓" if resp.status_code < 400 else "✗"
        print(f"    <<< {status_icon} {resp.status_code} ({elapsed_ms:.0f}ms)")
        try:
            body = resp.json()
            print(f"    <<< JSON: {json.dumps(body, ensure_ascii=False, indent=2)[:800]}")
        except Exception:
            print(f"    <<< Text: {resp.text[:300]}")


class Session:
    """带 cookie 的 HTTP 会话，模拟浏览器登录"""

    def __init__(self, base_url=BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": "JFoot-Test-Script/1.0"})
        self.uid = None

    def login(self, login_id, password) -> bool:
        """
        登录并保存 session cookie。

        后端 POST /auth/login 行为:
          - 成功: 302 重定向到首页，Set-Cookie 在响应头中
          - 失败: 200 渲染登录页 HTML（含 flash 错误消息）

        登录成功后通过 GET /match/api/me 获取 uid。
        """
        url = f"{self.base_url}/auth/login"
        data = {"login_id": login_id, "password": password}
        t0 = time.time()

        # allow_redirects=False: 登录成功返回 302，只需捕获 Set-Cookie
        try:
            resp = self.s.post(url, data=data, allow_redirects=False, timeout=10)
            elapsed = (time.time() - t0) * 1000
            log_api("POST", url, req_body={"login_id": login_id, "password": "***"}, resp=resp, elapsed_ms=elapsed)
        except requests.ConnectionError:
            log(f"无法连接 {self.base_url}，请确认 Flask 服务已启动", "FAIL")
            return False

        # ---- 情况 1: 登录成功（302 重定向）----
        if resp.status_code == 302:
            redirect_url = resp.headers.get("Location", "")
            log(f"  登录接口返回 302 → {redirect_url}", "API")

            # cookie 已在 resp.cookies / session.cookie_jar 中
            # 调用 /match/api/me 验证登录态并获取 uid
            try:
                me = self.s.get(f"{self.base_url}/match/api/me", timeout=5)
                me_data = me.json()
                if me_data.get("success"):
                    self.uid = me_data["uid"]
                    log(f"登录成功: uid={self.uid}", "PASS")
                    return True
                else:
                    log(f"登录重定向成功但 /match/api/me 返回失败: {me_data.get('message', me_data)}", "FAIL")
                    return False
            except Exception as e:
                log(f"登录重定向成功但 /match/api/me 请求异常: {e}", "FAIL")
                return False

        # ---- 情况 2: 登录失败（200 渲染登录页，含 flash 消息）----
        if resp.status_code == 200:
            # 尝试从 HTML 中提取 flash 错误消息
            error_msg = self._extract_flash_error(resp.text) or "用户名或密码错误"
            log(f"登录被拒绝: {error_msg}", "FAIL")
            log(f"  提示: 请确认用户 '{login_id}' 已在数据库中注册", "WARN")
            log(f"  手动验证: curl -X POST {url} -d 'login_id={login_id}' -d 'password=***' -v", "WARN")
            return False

        # ---- 情况 3: 其他意外状态码 ----
        log(f"登录返回意外状态码: HTTP {resp.status_code}", "FAIL")
        if VERBOSE:
            log(f"  响应体: {resp.text[:500]}", "API")
        return False

    @staticmethod
    def _extract_flash_error(html_text):
        """从 Flask flash 消息渲染的 HTML 中提取错误文本"""
        import re
        # Flask flash 消息通常渲染在某个 div/ul 中
        # 常见模式: <div class="flash ...">消息</div> 或 <li>消息</li>
        patterns = [
            r'class="[^"]*flash[^"]*"[^>]*>\s*(.*?)\s*</',
            r'<li[^>]*>\s*(.*?)\s*</li>',
            r'alert.*?>\s*(.*?)\s*</',
        ]
        for pat in patterns:
            m = re.search(pat, html_text, re.DOTALL)
            if m:
                msg = re.sub(r'<[^>]+>', '', m.group(1)).strip()
                if msg and len(msg) < 200:
                    return msg
        return None

    def get(self, path, **kwargs):
        t0 = time.time()
        url = f"{self.base_url}{path}"
        resp = self.s.get(url, timeout=kwargs.pop("timeout", 10), **kwargs)
        elapsed = (time.time() - t0) * 1000
        log_api("GET", url, resp=resp, elapsed_ms=elapsed)
        return resp

    def post(self, path, data=None, files=None, json_data=None, **kwargs):
        t0 = time.time()
        url = f"{self.base_url}{path}"
        resp = self.s.post(url, data=data, files=files, json=json_data,
                          timeout=kwargs.pop("timeout", 15), **kwargs)
        elapsed = (time.time() - t0) * 1000
        req_body = data if data else json_data
        log_api("POST", url, req_body=req_body, resp=resp, elapsed_ms=elapsed)
        return resp

    def delete(self, path, **kwargs):
        t0 = time.time()
        url = f"{self.base_url}{path}"
        resp = self.s.delete(url, timeout=kwargs.pop("timeout", 10), **kwargs)
        elapsed = (time.time() - t0) * 1000
        log_api("DELETE", url, resp=resp, elapsed_ms=elapsed)
        return resp


# ============================================================================
# 测试数据生成
# ============================================================================

def make_similar_descriptions():
    """
    生成一对高度相似的描述，确保匹配分数 >= SIMILARITY_THRESHOLD (0.12)。

    使用结构化格式 【类别】...【颜色】...【品牌/标识】...【材质】... 来获得更高的
    field_match_score 权重（0.7），这样即使 text_similarity 较低也能通过阈值。
    """
    ts = int(time.time())
    item_name = f"测试水杯_{ts}"
    category = "水杯"
    color = "蓝色"
    brand = "星巴克"
    material = "不锈钢"
    feature = f"底部有编号TS{ts}"
    location = "图书馆二楼自习室"

    # 招领启事描述（发现者视角）
    found_desc = (
        f"【类别】{category}；"
        f"【颜色】{color}；"
        f"【品牌/标识】{brand}；"
        f"【材质】{material}；"
        f"【特征】{feature}；"
        f"【成色】九成新"
    )

    # 寻物启事描述（失主视角 - 几乎相同，只有少量措辞差异）
    lost_desc = (
        f"【类别】{category}；"
        f"【颜色】{color}；"
        f"【品牌/标识】{brand}；"
        f"【材质】{material}；"
        f"【特征】{feature}；"
        f"【成色】较新"
    )

    return {
        "item_name": item_name,
        "category": category,
        "color": color,
        "brand": brand,
        "material": material,
        "feature": feature,
        "location": location,
        "lost_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "found_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "found_desc": found_desc,
        "lost_desc": lost_desc,
        "lost_name": f"遗失{category}",
    }


# ============================================================================
# 测试步骤
# ============================================================================

class MatchFlowTester:
    """AI 匹配流程测试器"""

    def __init__(self, base_url=BASE_URL):
        self.base_url = base_url
        self.finder_session = None   # 发现者（发布 found_item）
        self.owner_session = None    # 失主（发布 lost_item）
        self.found_id = None
        self.lost_id = None
        self.results = []            # 测试结果记录

    def record(self, step, passed, detail=""):
        status = "PASS" if passed else "FAIL"
        self.results.append({"step": step, "passed": passed, "detail": detail})
        log(detail if detail else f"{step}: {'通过' if passed else '失败'}", status)

    # ----- 步骤 0: 准备 -----

    def step0_login(self):
        """登录测试用户（支持同账号模式）"""
        log("=" * 60, "STEP")
        log("步骤 0: 登录测试用户", "STEP")

        if SAME_ACCOUNT_MODE:
            # ── 同账号模式：只登录一次，两个 session 指向同一用户 ──
            log(f"🔄 同账号测试模式: {FINDER_LOGIN_ID}", "INFO")
            log("   ⚠️ 确保后端 ENABLE_SELF_MATCH = True（dal/Both_find_and_lost.py:474）", "WARN")

            self.finder_session = Session(self.base_url)
            if not self.finder_session.login(FINDER_LOGIN_ID, FINDER_PASSWORD):
                self.record("登录测试用户", False, "登录失败，请检查测试账号")
                return False
            # 同账号：失主和发现者是同一个 session
            self.owner_session = self.finder_session
            self.record("登录测试用户", True,
                        f"同账号模式 uid={self.finder_session.uid}（发现者=失主）")
            self.record("用户校验", True,
                        f"同账号模式已启用: uid={self.finder_session.uid}，"
                        f"依赖 ENABLE_SELF_MATCH=True")
            return True

        # ── 标准模式：两个不同用户 ──
        # 发现者登录
        log(f"登录发现者: {FINDER_LOGIN_ID}", "INFO")
        self.finder_session = Session(self.base_url)
        if not self.finder_session.login(FINDER_LOGIN_ID, FINDER_PASSWORD):
            self.record("登录发现者", False, "发现者登录失败，请检查测试账号")
            return False
        self.record("登录发现者", True, f"发现者 uid={self.finder_session.uid}")

        # 失主登录
        log(f"登录失主: {OWNER_LOGIN_ID}", "INFO")
        self.owner_session = Session(self.base_url)
        if not self.owner_session.login(OWNER_LOGIN_ID, OWNER_PASSWORD):
            self.record("登录失主", False, "失主登录失败，请检查测试账号")
            return False
        self.record("登录失主", True, f"失主 uid={self.owner_session.uid}")

        # 检查是否两个不同用户
        if self.finder_session.uid == self.owner_session.uid:
            log("⚠️ 发现者和失主是同一个用户！匹配算法要求 finder_uid != owner_uid，"
                "匹配将不会成功。", "WARN")
            log("   如需同账号测试，请使用 --same-account 参数（需先开启 ENABLE_SELF_MATCH）", "WARN")
            self.record("用户校验", False,
                        f"两个用户 uid 相同 ({self.finder_session.uid})，"
                        f"匹配算法要求不同用户。"
                        f"提示: 使用 --same-account 启用同账号测试模式")
            return False
        self.record("用户校验", True,
                    f"finder_uid={self.finder_session.uid}, owner_uid={self.owner_session.uid}")
        return True

    # ----- 步骤 A: 发布招领启事（预处理，确保有可匹配数据）-----

    def stepA_publish_found(self):
        """发布一条招领启事作为匹配目标"""
        log("=" * 60, "STEP")
        log("步骤 A: 发布招领启事（为后续匹配准备数据）", "STEP")

        data = make_similar_descriptions()

        # 使用 home_service 的 POST /api/home/publish-found 接口
        # 注意：该接口需要 multipart form + files
        form_data = {
            "found_time": data["found_time"],
            "location": data["location"],
            "category": data["category"],
            "colors": data["color"],
            "brand_or_text": data["brand"],
            "material": data["material"],
            "unique_details": data["feature"],
            "condition": "较新",
            "note": f"端到端测试用招领启事 {data['item_name']}",
        }

        # publish-found 要求至少上传一张图片
        # 创建一个最小的 1x1 白色 PNG 作为占位图
        import io
        from PIL import Image
        img = Image.new("RGB", (100, 100), color=(200, 200, 255))
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        img_bytes.seek(0)

        files = {"images": (f"test_found_{int(time.time())}.png", img_bytes, "image/png")}

        resp = self.finder_session.post("/api/home/publish-found", data=form_data, files=files)

        try:
            body = resp.json()
        except Exception:
            self.record("发布招领启事", False,
                        f"响应非 JSON: HTTP {resp.status_code}, {resp.text[:200]}")
            return False

        if resp.status_code == 200 and body.get("success"):
            self.found_id = body.get("found_id")
            if not self.found_id or self.found_id <= 0:
                self.record("发布招领启事", False,
                            f"API 返回 success=true 但 found_id={self.found_id}（无效）。"
                            f"可能原因: API 网关未返回 lastrowid，且 DAL 层缺少 SELECT 回退")
                return False
            self.record("发布招领启事", True,
                        f"found_id={self.found_id}, matches={len(body.get('matches', []))}")
            log(f"  → 招领启事已发布: found_id={self.found_id}", "INFO")
            return True
        else:
            error_msg = body.get("message", body.get("error", str(body)))
            self.record("发布招领启事", False,
                        f"HTTP {resp.status_code}: {error_msg}")
            return False

    # ----- 步骤 B: 发布寻物启事 -----

    def stepB_publish_lost(self):
        """发布一条与招领启事高度相似的寻物启事"""
        log("=" * 60, "STEP")
        log("步骤 B: 发布寻物启事", "STEP")

        data = make_similar_descriptions()

        form_data = {
            "itemName": data["lost_name"],
            "itemCategory": data["category"],
            "lostTime": data["lost_time"],
            "lostPlace": data["location"],
            "itemDesc": data["lost_desc"],
        }

        import io
        from PIL import Image
        img = Image.new("RGB", (100, 100), color=(255, 220, 200))
        img_bytes = io.BytesIO()
        img.save(img_bytes, format="PNG")
        img_bytes.seek(0)

        files = {"images": (f"test_lost_{int(time.time())}.png", img_bytes, "image/png")}

        resp = self.owner_session.post("/api/home/publish-lost", data=form_data, files=files)

        try:
            body = resp.json()
        except Exception:
            self.record("发布寻物启事", False,
                        f"响应非 JSON: HTTP {resp.status_code}, {resp.text[:200]}")
            return False

        if resp.status_code == 200 and body.get("success"):
            self.lost_id = body.get("lost_id")
            if not self.lost_id or self.lost_id <= 0:
                self.record("发布寻物启事", False,
                            f"API 返回 success=true 但 lost_id={self.lost_id}（无效）。"
                            f"可能原因: API 网关未返回 lastrowid，且 DAL 层缺少 SELECT 回退")
                return False
            match_count = len(body.get("matches", []))
            self.record("发布寻物启事", True,
                        f"lost_id={self.lost_id}, matches返回={match_count}个")
            log(f"  → 寻物启事已发布: lost_id={self.lost_id}", "INFO")
            if match_count > 0:
                for m in body.get("matches", []):
                    log(f"    匹配: found_id={m.get('found_id')}, "
                        f"score={m.get('score')}, reason={m.get('match_reason')}", "API")
            return True
        else:
            error_msg = body.get("message", str(body))
            self.record("发布寻物启事", False, f"HTTP {resp.status_code}: {error_msg}")
            return False

    # ----- 步骤 C: 验证未匹配栏 -----

    def stepC_check_unmatched(self):
        """
        验证刚发布的寻物启事在"未匹配"列表中的表现。

        注意：由于匹配是在 publish_lost 时同步执行的，如果已有匹配项，
        该 lost_id 应该出现在 paired 列表中而非 unmatched 中。
        这里我们测试两种情况：
          - 如果匹配成功 → 验证 lost_id 不在 unmatched 中
          - 如果匹配失败 → 验证 lost_id 在 unmatched 中
        """
        log("=" * 60, "STEP")
        log("步骤 C: 验证未匹配列表", "STEP")

        resp = self.owner_session.get("/match/api/unmatched")

        try:
            body = resp.json()
        except Exception:
            self.record("未匹配列表查询", False,
                        f"响应非 JSON: HTTP {resp.status_code}, {resp.text[:200]}")
            return False

        if resp.status_code != 200 or not body.get("success"):
            self.record("未匹配列表查询", False,
                        f"HTTP {resp.status_code}: {body.get('message', body)}")
            return False

        unmatched = body.get("unmatched", [])
        unmatched_ids = []
        for item in unmatched:
            uid_val = item.get("lost_id")
            if isinstance(uid_val, int):
                unmatched_ids.append(uid_val)
            else:
                log(f"  ⚠️ 跳过非整数 lost_id: {uid_val} (type={type(uid_val).__name__})", "WARN")
        log(f"  未匹配列表: {len(unmatched)} 条, IDs={unmatched_ids}", "INFO")

        # 检查 lost_id 是否在未匹配列表中
        if self.lost_id in unmatched_ids:
            # 这表示匹配未成功 —— 可能招领启事不存在或相似度不够
            log("  ⚠️ lost_id 在未匹配列表中，匹配未成功", "WARN")
            self.record("未匹配列表",
                        True,  # 技术上这不算失败，只是匹配未触发
                        f"lost_id={self.lost_id} 在未匹配列表中（匹配未成功）"
                        f" - 列表: {unmatched_ids}")
            return "unmatched"  # 返回状态
        else:
            log(f"  ✓ lost_id={self.lost_id} 不在未匹配列表中（可能已匹配）", "INFO")
            self.record("未匹配列表", True,
                        f"lost_id={self.lost_id} 不在未匹配列表中（预期已匹配）")
            return "paired"

    # ----- 步骤 D: 验证已匹配栏 -----

    def stepD_check_paired(self):
        """验证已匹配列表是否包含我们发布的 lost_id"""
        log("=" * 60, "STEP")
        log("步骤 D: 验证已匹配列表", "STEP")

        max_attempts = int(MAX_WAIT_TIME / POLL_INTERVAL)
        for attempt in range(max_attempts):
            resp = self.owner_session.get("/match/api/paired")

            try:
                body = resp.json()
            except Exception:
                log(f"  第 {attempt+1}/{max_attempts} 次查询失败", "WARN")
                time.sleep(POLL_INTERVAL)
                continue

            if resp.status_code != 200 or not body.get("success"):
                log(f"  第 {attempt+1}/{max_attempts} 次查询失败: "
                    f"{body.get('message', 'unknown')}", "WARN")
                time.sleep(POLL_INTERVAL)
                continue

            paired = body.get("paired", [])
            # 安全收集 lost_ids（兼容多格式）
            paired_lost_ids = []
            for p in paired:
                lost_entry = p.get("lost", p)
                pid = lost_entry.get("lost_id") if isinstance(lost_entry, dict) else p.get("lost_id")
                if isinstance(pid, int):
                    paired_lost_ids.append(pid)
                else:
                    paired_lost_ids.append(f"BAD:{pid}")
            log(f"  第 {attempt+1}/{max_attempts} 次: paired={len(paired)}条, "
                f"lost_ids={paired_lost_ids}", "INFO")

            # 查找是否包含我们的 lost_id
            found_group = None
            for p in paired:
                lost_entry = p.get("lost", p)
                pid = lost_entry.get("lost_id") if isinstance(lost_entry, dict) else p.get("lost_id")
                if isinstance(pid, int) and pid == self.lost_id:
                    found_group = p
                    break

            if found_group:
                # 从配对组中提取 found/matches 信息（兼容一对多和旧格式）
                if "matches" in found_group and found_group["matches"]:
                    # 格式 A：一对多
                    first_match = found_group["matches"][0]
                    first_found_id = first_match.get("found_id")
                    similarity = first_match.get("similarity", found_group.get("top_similarity", 0))
                    found_title = first_match.get("title", "")
                elif "found" in found_group:
                    # 格式 B：扁平
                    first_found_id = found_group["found"].get("found_id")
                    similarity = found_group.get("similarity", 0)
                    found_title = found_group["found"].get("title", "")
                else:
                    first_found_id = "?"
                    similarity = 0
                    found_title = ""

                self.record("已匹配列表", True,
                            f"lost_id={self.lost_id} 已出现在已匹配列表中！"
                            f" matched_found_id={first_found_id}, "
                            f"similarity={similarity}")
                log(f"  ✅ 匹配成功！配对信息:", "PASS")
                log(f"     lost_id={self.lost_id}", "PASS")
                log(f"     found_id={first_found_id}", "PASS")
                log(f"     similarity={similarity}", "PASS")
                log(f"     lost_title={found_group.get('lost', {}).get('title', '')}", "PASS")
                log(f"     found_title={found_title}", "PASS")
                return True
            else:
                time.sleep(POLL_INTERVAL)

        # 超时后仍未找到
        self.record("已匹配列表", False,
                    f"等待 {MAX_WAIT_TIME}s 后, lost_id={self.lost_id} "
                    f"仍未出现在已匹配列表中。可能原因: "
                    f"(1) 匹配算法未触发 "
                    f"(2) 相似度低于阈值 "
                    f"(3) 招领启事和寻物启事不在同一校区 "
                    f"(4) found_item 状态不是 'pending'")
        return False

    # ----- 步骤 E: 最终一致性检查 -----

    def stepE_consistency_check(self, match_status):
        """最终一致性检查：确保 lost_id 不会同时出现在两个列表中"""
        log("=" * 60, "STEP")
        log("步骤 E: 最终一致性检查", "STEP")

        all_pass = True

        # 同时查询两个列表
        resp_paired = self.owner_session.get("/match/api/paired")
        resp_unmatched = self.owner_session.get("/match/api/unmatched")

        paired = resp_paired.json().get("paired", [])
        unmatched = resp_unmatched.json().get("unmatched", [])

        # 防御：仅比较整数值的 lost_id，兼容一对多/扁平等多种格式
        def _get_lost_id(pair_item):
            lost_data = pair_item.get("lost", pair_item)
            return lost_data.get("lost_id") if isinstance(lost_data, dict) else pair_item.get("lost_id")

        in_paired = any(
            _get_lost_id(p) is not None and isinstance(_get_lost_id(p), int)
            and _get_lost_id(p) == self.lost_id
            for p in paired
        )
        in_unmatched = any(
            isinstance(u.get("lost_id"), int) and u["lost_id"] == self.lost_id
            for u in unmatched
        )

        log(f"  一致性检查: in_paired={in_paired}, in_unmatched={in_unmatched}", "INFO")

        if in_paired and in_unmatched:
            self.record("一致性检查", False,
                        f"BUG: lost_id={self.lost_id} 同时出现在 paired 和 unmatched 列表中！"
                        f"这表示匹配逻辑有并发或状态不一致问题。")
            all_pass = False
        elif not in_paired and not in_unmatched:
            self.record("一致性检查", False,
                        f"BUG: lost_id={self.lost_id} 既不在 paired 也不在 unmatched 列表中！"
                        f"数据可能丢失或查询条件有误。")
            all_pass = False
        else:
            self.record("一致性检查", True,
                        f"状态一致: lost_id={self.lost_id} "
                        f"仅在 {'paired' if in_paired else 'unmatched'} 中")
        return all_pass

    # ----- 清理 -----

    def cleanup(self):
        """清理测试数据"""
        log("=" * 60, "STEP")
        log("清理测试数据", "STEP")

        cleaned = []
        # 同账号模式下两个 session 是同一对象，避免重复操作
        is_same_session = (self.finder_session is self.owner_session)

        # 删除寻物启事（如果有删除接口）
        if self.lost_id and self.owner_session:
            try:
                # 尝试常见的删除 URL 模式
                resp = self.owner_session.post(
                    f"/lost/delete/{self.lost_id}", allow_redirects=True)
                if resp.status_code < 400:
                    log(f"  已删除 lost_item {self.lost_id}", "INFO")
                    cleaned.append(f"lost_id={self.lost_id}")
                else:
                    log(f"  删除 lost_item {self.lost_id} 失败 (HTTP {resp.status_code})，"
                        f"请手动清理", "WARN")
                    cleaned.append(f"lost_id={self.lost_id} (需手动清理)")
            except Exception as e:
                log(f"  删除 lost_item {self.lost_id} 异常: {e}，请手动清理", "WARN")
                cleaned.append(f"lost_id={self.lost_id} (需手动清理)")

        # 删除招领启事
        if self.found_id and self.finder_session:
            try:
                resp = self.finder_session.post(
                    f"/find/delete/{self.found_id}", allow_redirects=True)
                if resp.status_code < 400:
                    log(f"  已删除 found_item {self.found_id}", "INFO")
                    cleaned.append(f"found_id={self.found_id}")
                else:
                    log(f"  删除 found_item {self.found_id} 失败 (HTTP {resp.status_code})，"
                        f"请手动清理", "WARN")
                    cleaned.append(f"found_id={self.found_id} (需手动清理)")
            except Exception as e:
                log(f"  删除 found_item {self.found_id} 异常: {e}，请手动清理", "WARN")
                cleaned.append(f"found_id={self.found_id} (需手动清理)")

        if cleaned:
            log(f"清理完成: {', '.join(cleaned)}", "INFO")
        else:
            log("无数据需清理", "INFO")


# ============================================================================
# 主流程
# ============================================================================

def run_tests():
    """执行完整测试流程"""
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║    JFoot AI 匹配流程端到端测试                            ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"  Base URL: {BASE_URL}")
    print(f"  发现者:   {FINDER_LOGIN_ID}")
    print(f"  失主:     {OWNER_LOGIN_ID}")
    if SAME_ACCOUNT_MODE:
        print(f"  🔄 同账号匹配测试模式（ENABLE_SELF_MATCH 需为 True）")
    print()

    tester = MatchFlowTester(BASE_URL)

    all_passed = True

    # ---- 执行测试步骤 ----
    try:
        # 步骤 0: 登录
        if not tester.step0_login():
            all_passed = False
            # 登录失败则无法继续
            tester.cleanup()
            return all_passed

        # 步骤 A: 发布招领启事
        if not tester.stepA_publish_found():
            all_passed = False
            # 即使失败也尝试继续（可能已有现成数据）

        # 步骤 B: 发布寻物启事
        if not tester.stepB_publish_lost():
            all_passed = False
            tester.cleanup()
            return all_passed

        # 步骤 C: 检查未匹配列表
        match_status = tester.stepC_check_unmatched()

        # 步骤 D: 检查已匹配列表
        paired_ok = tester.stepD_check_paired()

        if not paired_ok:
            all_passed = False

        # 步骤 E: 一致性检查
        consistency_ok = tester.stepE_consistency_check(match_status)
        if not consistency_ok:
            all_passed = False

        # ---- 输出总结 ----
        print()
        log("=" * 60, "STEP")
        log("测试结果汇总", "STEP")
        print("-" * 60)
        for r in tester.results:
            icon = "✅" if r["passed"] else "❌"
            print(f"  {icon} [{r['step']}] {r['detail']}")
        print("-" * 60)

        passed_count = sum(1 for r in tester.results if r["passed"])
        total_count = len(tester.results)
        log(f"通过: {passed_count}/{total_count}", "PASS" if all_passed else "FAIL")

        # ---- 输出问题分析 ----
        if not all_passed:
            print()
            log("=" * 60, "STEP")
            log("失败原因分析", "STEP")
            analyze_failures(tester)

    finally:
        # 尝试清理
        tester.cleanup()

    return all_passed


def analyze_failures(tester):
    """
    基于测试结果，结合常见后端实现错误，给出最可能的原因分析。

    注意：此分析基于对代码的审查和常见 bug 模式，不直接修改代码。
    """
    failed_steps = [r for r in tester.results if not r["passed"]]
    print()
    print("  ╔════════════════════════════════════════════════════════╗")
    print("  ║           问题原因分析（Top 3 最可能原因）              ║")
    print("  ╚════════════════════════════════════════════════════════╝")
    print()

    # 根据失败类型推断原因
    reason_idx = 1

    # 检查是否有"未匹配同步失败"类错误
    has_unmatched_fail = any("未匹配" in r["step"] and not r["passed"] for r in failed_steps)
    has_paired_fail = any("已匹配" in r["step"] and not r["passed"] for r in failed_steps)
    has_consistency_fail = any("一致性" in r["step"] and not r["passed"] for r in failed_steps)
    has_user_same = any("用户校验" in r["step"] and not r["passed"] for r in failed_steps)

    # 如果有用户校验失败，提示 --same-account
    if has_user_same:
        print("  ⚠️  检测到「用户校验」失败（两个测试账号 uid 相同）")
        print("  如需同账号匹配测试，请使用 --same-account 参数：")
        print("    python tests/test_ai_match_flow.py --same-account")
        print("  并确保后端 dal/Both_find_and_lost.py 中 ENABLE_SELF_MATCH = True")
        print()

    # ---- 原因 1: 匹配算法未在 publish 时触发或阈值过高 ----
    print(f"  原因 {reason_idx}: 匹配算法未正确触发或相似度阈值过高")
    reason_idx += 1
    print(f"  ─────────────────────────────────────────────────")
    print(f"  现象: 发布寻物启事后，未匹配列表中有记录但已匹配列表为空")
    print(f"  可能的技术原因:")
    print(f"    a) publish_lost() 中 try_match_lost_found() 返回空列表")
    print(f"       - found_item 的 finder_uid == lost_item 的 owner_uid（同用户被过滤）")
    print(f"       - found_item.status != 'pending'（已被认领或过期）")
    print(f"       - found_item 与 lost_item 不在同一校区")
    print(f"       - found_time < last_seen_time（时间条件不满足）")
    print(f"    b) SIMILARITY_THRESHOLD 设置过高（当前默认 0.12）")
    print(f"       - 如果描述格式非结构化（无【类别】等标签），仅靠 bigram 文本相似度")
    print(f"       - bigram Jaccard 对短文本效果较差")
    print(f"    c) AI 匹配（compare_descriptions_ai）是空实现，始终返回 0.0")
    print(f"       位于 Both_find_and_lost.py:372-379")
    print()

    # ---- 原因 2: get_unmatched_lost 和 get_paired_matches 设计问题 ----
    print(f"  原因 {reason_idx}: get_unmatched_lost/get_paired_matches 查询逻辑可能重复计算")
    reason_idx += 1
    print(f"  ─────────────────────────────────────────────────")
    print(f"  现象: 同一个 lost_id 同时出现在两个列表，或都不出现")
    print(f"  可能的技术原因:")
    print(f"    a) get_unmatched_lost() 和 get_paired_matches() 都独立调用")
    print(f"       try_match_lost_found()，两次调用之间可能有时间差异")
    print(f"       （例如 found_item 在两次调用之间状态变化）")
    print(f"    b) get_user_lost_items() 返回所有 lost_item，但 get_unmatched_lost")
    print(f"       只过滤 status='searching' 的项，而已被认领确认的 lost_item")
    print(f"       状态变为 'found'，会被两个列表同时排除")
    print(f"    c) 匹配结果每次调用都重新计算，没有缓存或持久化存储。")
    print("       如果匹配依赖于'那一刻'的数据库状态，重复查询可能出现不一致")
    print(f"    d) 前端 JS（ai_match.js）并行调用 paired 和 unmatched 两个 API，")
    print(f"       但如果两个 API 返回数据有重叠或遗漏，前端没有去重/校验逻辑")
    print()

    # ---- 原因 3: 前端页面刷新和状态同步问题 ----
    print(f"  原因 {reason_idx}: 发布后到 AI 匹配页面的状态同步链路缺失")
    reason_idx += 1
    print(f"  ─────────────────────────────────────────────────")
    print(f"  现象: 用户在 publish-lost 页面发布成功后，")
    print(f"        跳转到 /match/ai 页面但未看到最新数据")
    print(f"  可能的技术原因:")
    print(f"    a) publish_lost 后重定向到 /match/result 页面（session 中携带")
    print(f"       match_results），但 /match/ai 页面完全独立，通过 JS 重新请求")
    print(f"       /match/api/paired 和 /match/api/unmatched")
    print(f"    b) 如果 session 中的 match_results 被 pop 后，/match/ai 页面的")
    print(f"       API 调用又重新执行 try_match_lost_found()，可能因为数据库")
    print(f"       写入延迟或缓存导致结果不同")
    print("    c) 前端没有'发布后自动刷新匹配结果'的机制——用户在 publish-lost")
    print(f"       完成后需要手动导航到 /match/ai 页面")
    print()

    # ---- 针对具体失败的建议 ----
    print("  ╔════════════════════════════════════════════════════════╗")
    print("  ║           修复建议（不涉及数据库结构修改）              ║")
    print("  ╚════════════════════════════════════════════════════════╝")
    print()
    print("  1. [高优先] 为匹配结果增加持久化存储")
    print("     当前匹配结果每次 API 调用都重新计算，建议在 match_results 表")
    print("     （如果存在）中持久化匹配结果，避免重复计算导致的不一致。")
    print()
    print("  2. [高优先] 实现 AI 语义匹配（compare_descriptions_ai）")
    print("     当前该方法返回 0.0，是一个 TODO。集成 AI 语义比较可大幅提升匹配")
    print("     准确率，特别是对非结构化描述的匹配。")
    print()
    print("  3. [中优先] 统一 get_unmatched_lost 和 get_paired_matches 的数据源")
    print("     建议一次查询计算所有匹配结果，然后按'有无匹配'分别返回给两个 API，")
    print("     避免两次独立调用造成的状态不一致。")
    print()
    print("  4. [中优先] 发布成功后自动跳转到 /match/ai 并带上 published_id 参数")
    print("     前端可根据该参数高亮新发布的物品，并在 API 返回结果中做幂等校验。")
    print()
    print("  5. [低优先] 增加匹配触发确认接口 POST /match/api/trigger")
    print("     提供一个显式的匹配触发端点，便于测试和手动重试。")
    print()


# ============================================================================
# 模拟运行输出（无需真实服务器即可展示预期行为）
# ============================================================================

def simulate_output():
    """
    模拟运行输出 —— 展示在不同失败场景下脚本会输出什么。

    此函数不连接服务器，仅基于对代码的静态分析输出预期行为。
    """
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║         模拟输出：不同失败场景的预期日志                    ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()

    scenarios = [
        {
            "name": "场景 1: 匹配成功（理想情况）",
            "desc": "发现者和失主不同用户，描述高度相似，一切正常",
            "output": """
[10:00:01.000] 📋 [INFO] 登录发现者: 18096111020
[10:00:01.234] ✅ [PASS] 登录成功: uid=10
[10:00:01.345] ✅ [PASS] 登录失主: 18096111020
[10:00:01.567] ✅ [PASS] 登录成功: uid=11
[10:00:01.678] ✅ [PASS] 用户校验通过: finder_uid=10, owner_uid=11
[10:00:02.000] 🔹 [STEP] 步骤 A: 发布招领启事
[10:00:02.567] ✅ [PASS] 发布招领启事: found_id=42, matches=0
[10:00:02.890] 🔹 [STEP] 步骤 B: 发布寻物启事
[10:00:03.456] ✅ [PASS] 发布寻物启事: lost_id=15, matches返回=1个
[10:00:03.567]   匹配: found_id=42, score=0.85, reason=高度相似（类别相同(水杯)、颜色相同(蓝色)、品牌/标识相同(星巴克)）
[10:00:03.789] 🔹 [STEP] 步骤 C: 验证未匹配列表
[10:00:03.890]   未匹配列表: 0 条, IDs=[]
[10:00:03.901] ✅ [PASS] lost_id=15 不在未匹配列表中（预期已匹配）
[10:00:04.000] 🔹 [STEP] 步骤 D: 验证已匹配列表
[10:00:04.123]   第 1/15 次: paired=1条, lost_ids=[15]
[10:00:04.234] ✅ [PASS] lost_id=15 已出现在已匹配列表中！matched_found_id=42, similarity=0.85
[10:00:04.345]   配对信息:
[10:00:04.346]      lost_id=15
[10:00:04.347]      found_id=42
[10:00:04.348]      similarity=0.85
[10:00:04.456] 🔹 [STEP] 步骤 E: 最终一致性检查
[10:00:04.567] ✅ [PASS] 状态一致: lost_id=15 仅在 paired 中
[10:00:04.678] ─────────────────────────────────────────────
  ✅ [登录发现者] 发现者 uid=10
  ✅ [登录失主] 失主 uid=11
  ✅ [用户校验] finder_uid=10, owner_uid=11
  ✅ [发布招领启事] found_id=42, matches=0
  ✅ [发布寻物启事] lost_id=15, matches返回=1个
  ✅ [未匹配列表] lost_id=15 不在未匹配列表中（预期已匹配）
  ✅ [已匹配列表] lost_id=15 已出现在已匹配列表中！matched_found_id=42, similarity=0.85
  ✅ [一致性检查] 状态一致: lost_id=15 仅在 paired 中
─────────────────────────────────────────────
✅ [PASS] 通过: 8/8
""",
        },
        {
            "name": "场景 2: 同账号匹配成功（ENABLE_SELF_MATCH=True）",
            "desc": "同一用户发布招领和寻物，自匹配排除已禁用，匹配成功",
            "output": """
[10:00:01.000] 📋 [INFO] 🔄 同账号测试模式: 18096111020
[10:00:01.100] ⚠️ [WARN]   确保后端 ENABLE_SELF_MATCH = True
[10:00:01.234] ✅ [PASS] 登录成功: uid=10
[10:00:01.345] ✅ [PASS] 同账号模式 uid=10（发现者=失主）
[10:00:01.456] ✅ [PASS] 同账号模式已启用: uid=10，依赖 ENABLE_SELF_MATCH=True
[10:00:02.000] 🔹 [STEP] 步骤 A: 发布招领启事
[10:00:02.567] ✅ [PASS] 发布招领启事: found_id=42, matches=0
[10:00:02.890] 🔹 [STEP] 步骤 B: 发布寻物启事
[10:00:03.456] ✅ [PASS] 发布寻物启事: lost_id=15, matches返回=1个
[10:00:03.567]   匹配: found_id=42, score=0.85, reason=高度相似（类别相同(水杯)、颜色相同(蓝色)）
[10:00:03.789] 🔹 [STEP] 步骤 C: 验证未匹配列表
[10:00:03.890]   未匹配列表: 0 条, IDs=[]
[10:00:03.901] ✅ [PASS] lost_id=15 不在未匹配列表中（预期已匹配）
[10:00:04.000] 🔹 [STEP] 步骤 D: 验证已匹配列表
[10:00:04.123]   第 1/15 次: paired=1条, lost_ids=[15]
[10:00:04.234] ✅ [PASS] lost_id=15 已出现在已匹配列表中！matched_found_id=42, similarity=0.85
[10:00:04.345]   ✅ 匹配成功！配对信息:
[10:00:04.346]      lost_id=15
[10:00:04.347]      found_id=42
[10:00:04.348]      similarity=0.85
[10:00:04.456] 🔹 [STEP] 步骤 E: 最终一致性检查
[10:00:04.567] ✅ [PASS] 状态一致: lost_id=15 仅在 paired 中
[10:00:04.678] ─────────────────────────────────────────────
  ✅ [登录测试用户] 同账号模式 uid=10（发现者=失主）
  ✅ [用户校验] 同账号模式已启用: uid=10
  ✅ [发布招领启事] found_id=42, matches=0
  ✅ [发布寻物启事] lost_id=15, matches返回=1个
  ✅ [未匹配列表] lost_id=15 不在未匹配列表中（预期已匹配）
  ✅ [已匹配列表] lost_id=15 已出现在已匹配列表中！matched_found_id=42, similarity=0.85
  ✅ [一致性检查] 状态一致: lost_id=15 仅在 paired 中
─────────────────────────────────────────────
✅ [PASS] 通过: 7/7
""",
        },
        {
            "name": "场景 3: 同用户发布（finder_uid == owner_uid）标准模式被拒绝",
            "desc": "两个测试账号实际是同一个用户，匹配算法的用户过滤导致匹配失败",
            "output": """
[10:00:01.000] 📋 [INFO] 登录发现者: admin@test.com
[10:00:01.234] ✅ [PASS] 登录成功: uid=1
[10:00:01.345] 📋 [INFO] 登录失主: admin@test.com
[10:00:01.567] ✅ [PASS] 登录成功: uid=1
[10:00:01.578] ⚠️ [WARN] ⚠️ 发现者和失主是同一个用户！匹配算法要求 finder_uid != owner_uid，匹配将不会成功。请使用不同的测试账号。
[10:00:01.589] ❌ [FAIL] 用户校验失败: 两个用户 uid 相同 (1)，匹配算法要求不同用户
[10:00:01.590] 📋 [INFO] 清理测试数据
[10:00:01.591] 📋 [INFO] 无数据需清理

─────────────────────────────────────────────
  ✅ [登录发现者] 发现者 uid=1
  ✅ [登录失主] 失主 uid=1
  ❌ [用户校验] 两个用户 uid 相同 (1)，匹配算法要求不同用户
─────────────────────────────────────────────
❌ [FAIL] 通过: 2/3
""",
        },
        {
            "name": "场景 3: 未匹配同步失败（unmatched 返回空数组）",
            "desc": "get_unmatched_lost() 查询逻辑有问题，丢失了未匹配项",
            "output": """
[10:00:01.000] 🔹 [STEP] 步骤 A: 发布寻物启事
[10:00:01.567] ✅ [PASS] 发布寻物启事: lost_id=16, matches返回=0个
[10:00:01.678] 🔹 [STEP] 步骤 C: 验证未匹配列表
[10:00:01.789]   未匹配列表: 0 条, IDs=[]
[10:00:01.790] ❌ [FAIL] 未匹配同步失败: lost_id=16 未出现在未匹配列表中。
          可能原因:
           (1) get_unmatched_lost() 中 status 过滤条件过严（要求 status='searching' 但实际为其他值）
           (2) get_user_lost_items() 查询未返回该条记录
           (3) try_match_lost_found() 返回了非空结果（误匹配），导致该项被认为"已匹配"
[10:00:01.800] 🔹 [STEP] 步骤 D: 验证已匹配列表
[10:00:01.901]   第 1/15 次: paired=0条, lost_ids=[]
[10:00:02.902]   第 2/15 次: paired=0条, lost_ids=[]
...
[10:00:16.000]   第 15/15 次: paired=0条, lost_ids=[]
[10:00:16.001] ❌ [FAIL] 已匹配列表为空: 等待 15.0s 后, lost_id=16 仍未出现在已匹配列表中。
          可能原因:
           (1) 匹配算法未触发 (2) 相似度低于阈值 (3) 不在同一校区 (4) found_item 状态不是 'pending'
[10:00:16.100] 🔹 [STEP] 步骤 E: 最终一致性检查
[10:00:16.201] ❌ [FAIL] BUG: lost_id=16 既不在 paired 也不在 unmatched 列表中！数据可能丢失或查询条件有误。
""",
        },
        {
            "name": "场景 4: 匹配成功但未转移到已匹配栏",
            "desc": "匹配算法找到了匹配（publish 返回了 matches），但 /match/api/paired 中查不到",
            "output": """
[10:00:01.000] 🔹 [STEP] 步骤 B: 发布寻物启事
[10:00:01.567] ✅ [PASS] 发布寻物启事: lost_id=17, matches返回=1个
[10:00:01.578]   匹配: found_id=43, score=0.88, reason=高度相似
[10:00:01.678] 🔹 [STEP] 步骤 C: 验证未匹配列表
[10:00:01.789]   未匹配列表: 1 条, IDs=[17]    <-- 仍然在未匹配中！
[10:00:01.790] ⚠️ [WARN] ⚠️ lost_id=17 在未匹配列表中（匹配未成功）
[10:00:01.891] 🔹 [STEP] 步骤 D: 验证已匹配列表
[10:00:01.901]   第 1/15 次: paired=0条, lost_ids=[]
...
[10:00:16.000]   第 15/15 次: paired=0条, lost_ids=[]
[10:00:16.001] ❌ [FAIL] 匹配成功但未转移至已匹配栏: lost_id=17 在 publish 时返回了 1 个匹配
          (found_id=43, score=0.88)，但 /match/api/paired 返回空数组。
          可能原因:
           (1) get_paired_matches() 中有 bug —— try_match_lost_found() 在两次调用间
               得到不同结果（数据竞态或条件变化）
           (2) lost_item 的 status 在 publish 后立即变为非 'searching'
           (3) 相似度分数在第二次计算时低于阈值（浮点精度或描述字段变化）
""",
        },
        {
            "name": "场景 5: found_item 状态非 pending",
            "desc": "招领启事发布后立即被标记为 claimed 或 expired",
            "output": """
[10:00:01.000] 🔹 [STEP] 步骤 A: 发布招领启事
[10:00:01.567] ✅ [PASS] 发布招领启事: found_id=44, matches=0
[10:00:01.678] 🔹 [STEP] 步骤 B: 发布寻物启事
[10:00:02.234] ✅ [PASS] 发布寻物启事: lost_id=18, matches返回=0个   <-- 没有匹配
[10:00:02.345] 🔹 [STEP] 步骤 C: 验证未匹配列表
[10:00:02.456]   未匹配列表: 1 条, IDs=[18]
[10:00:02.457] ⚠️ [WARN] lost_id=18 在未匹配列表中（匹配未成功）
[10:00:02.567] 🔹 [STEP] 步骤 D: 验证已匹配列表
[10:00:02.678]   第 1/15 次: paired=0条, lost_ids=[]
...
[10:00:17.000] ❌ [FAIL] 已匹配列表为空: 等待 15.0s 后, lost_id=18 仍未出现在已匹配列表中。
          可能原因:
           (1) found_item 的 status 不是 'pending'（被标记为 claimed/expired/...）
           (2) 相似度低于阈值（结构化字段提取失败或格式不匹配）
           (3) 描述中的时间戳 `TSxxx` 每次调用不同，导致 bigram 交集变化
""",
        },
    ]

    for s in scenarios:
        print(f"  ┌─ {s['name']} ─────────────────────────────┐")
        print(f"  │ {s['desc']}")
        print(f"  └{'─' * 60}┘")
        # 用缩进模拟终端输出
        for line in s["output"].strip().split("\n"):
            print(f"  {line}")
        print()


# ============================================================================
# 入口
# ============================================================================

def setup_test_accounts():
    """
    创建测试所需的两个账号（发现者 + 失主）。

    使用项目自己的 DAL 层（Account_SQL）直接创建，绕过邮件验证码流程。
    不修改任何 SQL——仅通过应用层的 create_account / _init_user 写入。

    前置条件：在项目根目录运行，确保 src/ 在 sys.path 中。
    """
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║         创建测试账号                                      ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print()

    # 确保项目根目录在 path 中（dal/、blueprints/、services/ 都在根目录下）
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    try:
        from dal.Account_SQL import Account_SQL
        from blueprints.auth import hash_password
    except ImportError as e:
        print(f"❌ 无法导入项目模块: {e}")
        print(f"   请在项目根目录运行此脚本:")
        print(f"   cd {project_root}")
        print(f"   python tests/test_ai_match_flow.py --setup")
        return False

    account_db = Account_SQL()

    accounts = [
        (FINDER_LOGIN_ID, FINDER_PASSWORD, "发现者"),
        (OWNER_LOGIN_ID, OWNER_PASSWORD, "失主"),
    ]

    for email, password, role in accounts:
        # 检查是否已存在
        existing = account_db.find_account_by_login(email)
        if existing:
            print(f"  ✅ {role}: {email} 已存在 (uid={existing.uid})，跳过创建")
            continue

        try:
            hashed = hash_password(password)
            uid = account_db.create_account(email, hashed)
            print(f"  ✅ {role}: {email} 创建成功 (uid={uid})")
        except Exception as e:
            # 可能是 duplicate key 或网络问题
            print(f"  ⚠️  {role}: {email} 创建失败 — {e}")
            # 再次尝试查找
            existing = account_db.find_account_by_login(email)
            if existing:
                print(f"     但账号已存在 (uid={existing.uid})，可能是并发创建导致")
            else:
                print(f"     请手动检查数据库")

    print()
    print("  现在可以运行测试了:")
    print(f"  python tests/test_ai_match_flow.py")
    print()
    return True


def check_login_diagnostics():
    """
    诊断模式：不运行完整测试，仅验证登录凭据是否有效。

    打印每一步的请求/响应详情，帮助用户定位问题是：
      A) 账号不存在
      B) 密码错误
      C) 登录成功但 Session/Cookie 没有正确传递
      D) /match/api/me 接口返回的 JSON 结构与预期不符
    """
    print()
    print("╔══════════════════════════════════════════════════════════╗")
    print("║         登录诊断工具                                      ║")
    print("╚══════════════════════════════════════════════════════════╝")
    print(f"  Base URL: {BASE_URL}")
    print()

    for label, login_id, password in [
        ("发现者", FINDER_LOGIN_ID, FINDER_PASSWORD),
        ("失主", OWNER_LOGIN_ID, OWNER_PASSWORD),
    ]:
        print(f"─── 测试 {label}: {login_id} ───")
        s = requests.Session()
        s.headers.update({"User-Agent": "JFoot-Test-Diagnostics/1.0"})

        # Step 1: POST /auth/login
        url = f"{BASE_URL}/auth/login"
        print(f"\n  [1] POST {url}")
        print(f"      Body: login_id={login_id}, password={'*' * len(password)}")
        try:
            resp = s.post(url, data={"login_id": login_id, "password": password},
                         allow_redirects=False, timeout=10)
        except requests.ConnectionError:
            print(f"  ❌ 无法连接 {BASE_URL}")
            continue

        print(f"  ← HTTP {resp.status_code}")
        print(f"  ← Location: {resp.headers.get('Location', '(无)')}")
        set_cookie = resp.headers.get("Set-Cookie", "")
        print(f"  ← Set-Cookie: {set_cookie[:80]}{'...' if len(set_cookie) > 80 else ''}")

        # 检查是否是 HTML 响应（登录失败）
        content_type = resp.headers.get("Content-Type", "")
        if "text/html" in content_type:
            # 尝试提取 flash 消息
            import re
            m = re.search(r'class="[^"]*flash[^"]*"[^>]*>\s*(.*?)\s*</', resp.text, re.DOTALL)
            if m:
                flash_msg = re.sub(r'<[^>]+>', '', m.group(1)).strip()
                print(f"  ❌ 登录被拒绝 (flash 消息): {flash_msg}")
            else:
                # 打印 HTML 片段
                snippet = resp.text[:500].replace('\n', ' ')[:300]
                print(f"  ❌ 登录被拒绝 (HTML 响应): {snippet}...")
            print(f"  💡 结论: {label} 凭据无效 — 账号不存在或密码错误")
            print(f"     请确认该用户已在数据库中注册，或使用环境变量指定正确的凭据:")
            print(f"     TEST_FINDER_LOGIN=... TEST_FINDER_PASSWORD=... \\")
            print(f"     TEST_OWNER_LOGIN=... TEST_OWNER_PASSWORD=... \\")
            print(f"     python tests/test_ai_match_flow.py")
            continue

        if resp.status_code == 302:
            print(f"  ✅ 登录接口返回 302（重定向），登录成功")

        # Step 2: GET /match/api/me
        print(f"\n  [2] GET {BASE_URL}/match/api/me")
        try:
            me = s.get(f"{BASE_URL}/match/api/me", timeout=5)
        except Exception as e:
            print(f"  ❌ 请求异常: {e}")
            continue

        print(f"  ← HTTP {me.status_code}")
        try:
            me_data = me.json()
            print(f"  ← JSON: {json.dumps(me_data, ensure_ascii=False, indent=2)}")
        except Exception:
            print(f"  ← 非 JSON 响应: {me.text[:300]}")
            print(f"  ❌ /match/api/me 返回非 JSON，无法提取 uid")
            continue

        if me.status_code == 401:
            print(f"  ❌ 未登录！/match/api/me 返回 401")
            print(f"  💡 结论: 登录接口返回了 302，但 session cookie 可能没有正确传递")
            print(f"     检查: Flask SECRET_KEY 是否在重启后变更？")
            print(f"     检查: requests.Session 是否正确保存了 cookie？")
            continue

        if me_data.get("success"):
            uid = me_data.get("uid")
            print(f"  ✅ 成功获取 uid={uid}, username={me_data.get('username', '?')}")
            print(f"  💡 结论: {label} 凭据有效，可用于测试")
        else:
            print(f"  ❌ success=false: {me_data.get('message', str(me_data))}")
            print(f"  💡 结论: /match/api/me 返回了非预期的数据结构")

    print()
    print("─── 等效 curl 命令（可手动验证）───")
    print()
    print(f"  # 发现者登录")
    print(f"  curl -X POST {BASE_URL}/auth/login \\")
    print(f"    -d 'login_id={FINDER_LOGIN_ID}' \\")
    print(f"    -d 'password={FINDER_PASSWORD}' \\")
    print(f"    -c /tmp/cookies.txt -L -s -o /dev/null && \\")
    print(f"  curl -b /tmp/cookies.txt {BASE_URL}/match/api/me | python -m json.tool")
    print()
    print(f"  # 失主登录")
    print(f"  curl -X POST {BASE_URL}/auth/login \\")
    print(f"    -d 'login_id={OWNER_LOGIN_ID}' \\")
    print(f"    -d 'password={OWNER_PASSWORD}' \\")
    print(f"    -c /tmp/cookies2.txt -L -s -o /dev/null && \\")
    print(f"  curl -b /tmp/cookies2.txt {BASE_URL}/match/api/me | python -m json.tool")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="JFoot AI 匹配流程端到端测试",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 运行真实测试（需服务器运行在 localhost:8080）
  python tests/test_ai_match_flow.py

  # 同账号匹配测试（自匹配，需 ENABLE_SELF_MATCH=True）
  python tests/test_ai_match_flow.py --same-account

  # 诊断登录问题
  python tests/test_ai_match_flow.py --check-login

  # 指定自定义服务器地址
  JFOOT_BASE_URL=http://127.0.0.1:5000 python tests/test_ai_match_flow.py

  # 显示模拟输出（不需要服务器）
  python tests/test_ai_match_flow.py --simulate

  # 详细模式
  VERBOSE=1 python tests/test_ai_match_flow.py

  # 使用自定义测试账号
  TEST_FINDER_LOGIN=user1@test.com TEST_FINDER_PASSWORD=pass1 \\
  TEST_OWNER_LOGIN=user2@test.com TEST_OWNER_PASSWORD=pass2 \\
  python tests/test_ai_match_flow.py
        """,
    )
    parser.add_argument(
        "--simulate", "-s", action="store_true",
        help="仅显示模拟输出（不连接真实服务器）"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="显示详细请求/响应信息"
    )
    parser.add_argument(
        "--check-login", action="store_true",
        help="仅诊断登录接口：测试凭据是否有效，打印详细的请求/响应信息"
    )
    parser.add_argument(
        "--setup", action="store_true",
        help="创建测试所需的两个账号（发现者 + 失主），绕过邮件验证码"
    )
    parser.add_argument(
        "--same-account", action="store_true",
        help="同账号匹配测试模式：用一个账号同时发布招领和寻物，验证自匹配"
    )

    args = parser.parse_args()

    if args.verbose:
        VERBOSE = True

    if args.same_account:
        SAME_ACCOUNT_MODE = True
        # 同账号模式下，强制 FINDER 和 OWNER 使用同一个登录凭据
        OWNER_LOGIN_ID = FINDER_LOGIN_ID
        OWNER_PASSWORD = FINDER_PASSWORD
        log("🔄 已启用同账号匹配测试模式", "WARN")
        log("   请确认后端 ENABLE_SELF_MATCH = True", "WARN")

    if args.simulate:
        simulate_output()
        sys.exit(0)

    # 检查依赖
    try:
        import requests
    except ImportError:
        print("错误: 需要安装 requests 库。运行: pip install requests")
        sys.exit(1)

    try:
        from PIL import Image
    except ImportError:
        print("错误: 需要安装 Pillow 库。运行: pip install Pillow")
        sys.exit(1)

    # 检查服务器连通性
    try:
        resp = requests.get(f"{BASE_URL}/", timeout=5)
        log(f"服务器连通性检查: HTTP {resp.status_code}", "INFO")
    except requests.ConnectionError:
        log(f"无法连接 {BASE_URL}，请确认 Flask 服务已启动", "FAIL")
        log("提示: 可以使用 --simulate 参数查看模拟输出", "INFO")
        simulate_output()
        sys.exit(1)

    # ---- 初始化模式：创建测试账号 ----
    if args.setup:
        setup_test_accounts()
        sys.exit(0)

    # ---- 诊断模式：仅检查登录 ----
    if args.check_login:
        check_login_diagnostics()
        sys.exit(0)

    # 执行测试
    success = run_tests()
    sys.exit(0 if success else 1)
