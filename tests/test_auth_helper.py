"""
tests/test_auth_helper.py — 共享登录辅助模块

为所有测试脚本提供统一的自动登录功能。
使用 requests.Session 保持 cookie-based 认证（Flask session）。

使用方式：
    from tests.test_auth_helper import login, get_authenticated_session, TEST_ACCOUNT

    # 方式 1：登录已有 session
    s = requests.Session()
    if not login(s, base_url="http://localhost:8080"):
        sys.exit(1)

    # 方式 2：一步获取已认证 session
    s = get_authenticated_session(base_url="http://localhost:8080")
    if not s:
        sys.exit(1)

环境变量（可选覆盖默认值）：
    TEST_LOGIN_ID  - 测试账号（默认 18096111020）
    TEST_PASSWORD  - 测试密码（默认 1234567）
    BASE_URL       - 后端地址（默认 http://localhost:8080）
"""

import os
import sys
import requests

# ═══════════════════════════════════════════════════════════════
#  测试账号配置（模块级常量，可通过环境变量覆盖）
# ═══════════════════════════════════════════════════════════════

TEST_ACCOUNT = {
    "login_id": os.environ.get("TEST_LOGIN_ID", "18096111020"),
    "password": os.environ.get("TEST_PASSWORD", "1234567"),
}

DEFAULT_BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")


# ═══════════════════════════════════════════════════════════════
#  登录函数
# ═══════════════════════════════════════════════════════════════


def login(session: requests.Session, base_url: str = None,
          login_id: str = None, password: str = None,
          verbose: bool = True) -> bool:
    """使用测试账号登录，session 自动保存 cookie。

    Flask 后端 POST /auth/login 行为：
      - 成功: HTTP 302 → 首页，Set-Cookie 在响应头
      - 失败: HTTP 200 → 渲染登录页 HTML（含 flash 错误消息）

    Args:
        session: requests.Session 实例
        base_url: 后端地址（默认 http://localhost:8080）
        login_id: 登录标识（默认使用 TEST_ACCOUNT 中的值）
        password: 密码（默认使用 TEST_ACCOUNT 中的值）
        verbose: 是否输出日志

    Returns:
        True 登录成功，False 登录失败
    """
    base = (base_url or DEFAULT_BASE_URL).rstrip("/")
    lid = login_id or TEST_ACCOUNT["login_id"]
    pwd = password or TEST_ACCOUNT["password"]

    url = f"{base}/auth/login"
    data = {"login_id": lid, "password": pwd}

    if verbose:
        print(f"[auth] 正在登录: {lid} @ {base}")

    try:
        resp = session.post(url, data=data, allow_redirects=False, timeout=10)
    except requests.ConnectionError as e:
        if verbose:
            print(f"[auth] ❌ 无法连接 {base}: {e}")
        return False
    except requests.Timeout:
        if verbose:
            print(f"[auth] ❌ 连接超时 {base}")
        return False

    # 登录成功 → 302 重定向（cookie 已自动保存到 session）
    if resp.status_code == 302:
        if verbose:
            print(f"[auth] ✅ 登录成功 (HTTP 302)，cookie 已保存")
        return True

    # 登录失败 → 200 返回 HTML 登录页
    if resp.status_code == 200:
        error_msg = _extract_flash_error(resp.text) or "账号或密码错误"
        if verbose:
            print(f"[auth] ❌ 登录失败: {error_msg}")
            print(f"[auth]    提示: 请确认账号 '{lid}' 已注册且密码正确")
        return False

    # 其他意外状态码
    if verbose:
        print(f"[auth] ❌ 登录返回意外状态码: HTTP {resp.status_code}")
        if verbose:
            print(f"[auth]    响应: {resp.text[:200]}")
    return False


def get_authenticated_session(base_url: str = None,
                              login_id: str = None,
                              password: str = None,
                              verbose: bool = True) -> requests.Session | None:
    """创建并返回一个已登录的 requests.Session。

    登录失败时返回 None。
    """
    s = requests.Session()
    s.headers.update({"User-Agent": "JFoot-Test/1.0"})

    if login(s, base_url=base_url, login_id=login_id, password=password, verbose=verbose):
        return s
    return None


def check_login_status(session: requests.Session, base_url: str = None) -> bool:
    """检查 session 是否已登录（通过调用 /api/home/pending-matches 验证）。

    Returns:
        True 已登录，False 未登录
    """
    base = (base_url or DEFAULT_BASE_URL).rstrip("/")
    try:
        r = session.get(f"{base}/api/home/pending-matches", timeout=5)
        if r.status_code == 200:
            data = r.json()
            return data.get("success") is True
    except Exception:
        pass
    return False


# ═══════════════════════════════════════════════════════════════
#  内部辅助
# ═══════════════════════════════════════════════════════════════


def _extract_flash_error(html_text: str) -> str | None:
    """从 Flask flash 消息渲染的 HTML 中提取错误文本。"""
    import re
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
