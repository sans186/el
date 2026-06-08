#!/usr/bin/env python3
"""
AI 匹配端到端测试 — 完整流程：发布 → 匹配 → 写入 match_result → 查询验证

测试流程:
  1. 登录测试账号
  2. 发布一条高度相似的招领启事
  3. 发布一条高度相似的寻物启事（同账号）
  4. 验证发布时触发匹配（即时匹配数 > 0）
  5. 验证匹配结果已写入 match_result（通过 paired API 查询）
  6. 验证已匹配 API 返回一对多结构正确
  7. 验证未匹配 API 不再包含已匹配的寻物
  8. 输出清理提示

运行:
  python tests/test_ai_match_e2e_full.py
  python tests/test_ai_match_e2e_full.py --verbose
  python tests/test_ai_match_e2e_full.py --no-cleanup-prompt  # 不提示清理
"""

import sys
import os
import time
import io
import json
import requests
import argparse
from datetime import datetime
from typing import Optional, Tuple, List, Dict, Any

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════
BASE_URL = os.environ.get("JFOOT_BASE_URL", "http://localhost:8080")
TEST_LOGIN_ID = os.environ.get("TEST_LOGIN_ID", "18096111020")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "1234567")
MAX_POLL = 15        # 最大轮询次数
POLL_SEC = 1.0       # 轮询间隔（秒）
SIM_THRESHOLD = 0.6  # 期望的最低相似度
VERBOSE = False

# ═══════════════════════════════════════════════════════════════
# 工具
# ═══════════════════════════════════════════════════════════════

class Colors:
    GREEN  = "\033[92m"
    RED    = "\033[91m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    BOLD   = "\033[1m"
    RESET  = "\033[0m"

def log(msg: str, level: str = "INFO"):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    icons = {"INFO": "   ", "OK": "✅", "FAIL": "❌", "WARN": "⚠️", "STEP": "▶", "DIAG": "🔍"}
    icon = icons.get(level, "")
    color = {"OK": Colors.GREEN, "FAIL": Colors.RED, "WARN": Colors.YELLOW,
             "STEP": Colors.CYAN}.get(level, "")
    print(f"[{ts}] {color}{icon} {msg}{Colors.RESET}", flush=True)


class TestResult:
    """测试结果收集器"""
    def __init__(self):
        self.results: List[Dict[str, Any]] = []

    def ok(self, step: str, detail: str = ""):
        self.results.append({"step": step, "passed": True, "detail": detail})
        log(f"[{step}] {detail}", "OK")

    def fail(self, step: str, detail: str):
        self.results.append({"step": step, "passed": False, "detail": detail})
        log(f"[{step}] {detail}", "FAIL")

    def warn(self, step: str, detail: str):
        log(f"[{step}] {detail}", "WARN")

    def summarize(self) -> Tuple[int, int]:
        passed = sum(1 for r in self.results if r["passed"])
        total = len(self.results)
        print()
        print("═" * 55)
        print(f"  {Colors.BOLD}测试结果汇总{Colors.RESET}")
        print("─" * 55)
        for r in self.results:
            icon = f"{Colors.GREEN}✅{Colors.RESET}" if r["passed"] else f"{Colors.RED}❌{Colors.RESET}"
            print(f"  {icon} [{r['step']}] {r['detail']}")
        print("─" * 55)
        if passed == total:
            print(f"  {Colors.GREEN}{Colors.BOLD}✅ 全部通过! ({passed}/{total}){Colors.RESET}")
        else:
            print(f"  {Colors.RED}{Colors.BOLD}❌ {total - passed} 项失败 ({passed}/{total}){Colors.RESET}")
        print("═" * 55)
        return passed, total


R = TestResult()

# ═══════════════════════════════════════════════════════════════
# 测试数据生成
# ═══════════════════════════════════════════════════════════════

def build_test_data() -> Dict[str, str]:
    """生成一对高度相似的描述（结构化格式，保证高匹配度）"""
    ts = int(time.time())
    return {
        "ts": ts,
        "category": "黑色双肩包",
        "color": "黑色",
        "brand": "Nike",
        "material": "尼龙",
        "location": "图书馆二楼自习室",
        "feature": f"拉链刻有E2E{ts}",
        "found_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "lost_time": datetime.now().strftime("%Y-%m-%dT%H:%M"),
        "found_name": f"测试招领_双肩包_E2E{ts}",
        "lost_name": f"遗失黑色双肩包_E2E{ts}",
        "found_desc": (
            f"【类别】黑色双肩包；"
            f"【颜色】黑色；"
            f"【品牌/标识】Nike；"
            f"【材质】尼龙；"
            f"【特征】拉链刻有E2E{ts}；"
            f"【成色】九成新"
        ),
        "lost_desc": (
            f"【类别】黑色双肩包；"
            f"【颜色】黑色；"
            f"【品牌/标识】Nike；"
            f"【材质】尼龙；"
            f"【特征】拉链刻有E2E{ts}；"
            f"【成色】较新"
        ),
    }

# ═══════════════════════════════════════════════════════════════
# 步骤 0: 登录
# ═══════════════════════════════════════════════════════════════

def step0_login() -> Optional[Tuple[requests.Session, int]]:
    log("步骤 0: 登录测试账号", "STEP")
    s = requests.Session()
    s.headers.update({"User-Agent": "JFoot-E2E-Test/2.0"})

    resp = s.post(
        f"{BASE_URL}/auth/login",
        data={"login_id": TEST_LOGIN_ID, "password": TEST_PASSWORD},
        allow_redirects=False, timeout=10,
    )
    if resp.status_code != 302:
        R.fail("登录", f"登录接口返回 HTTP {resp.status_code}（期望 302）")
        return None

    me = s.get(f"{BASE_URL}/match/api/me", timeout=5)
    data = me.json()
    if not data.get("success"):
        R.fail("登录", "获取用户信息失败")
        return None

    uid = data["uid"]
    R.ok("登录", f"uid={uid}")
    return s, uid

# ═══════════════════════════════════════════════════════════════
# 步骤 1: 发布招领
# ═══════════════════════════════════════════════════════════════

def placeholder_png(rgb=(200, 200, 255)):
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

def step1_publish_found(session: requests.Session, td: dict) -> Optional[int]:
    log("步骤 1: 发布招领启事", "STEP")
    form = {
        "found_time": td["found_time"],
        "location": td["location"],
        "category": td["category"],
        "colors": td["color"],
        "brand_or_text": td["brand"],
        "material": td["material"],
        "unique_details": td["feature"],
        "condition": "九成新",
        "note": f"E2E测试招领_{td['ts']}",
    }
    buf = placeholder_png(rgb=(200, 220, 255))
    files = {"images": (f"e2e_found_{td['ts']}.png", buf, "image/png")}
    resp = session.post(f"{BASE_URL}/api/home/publish-found", data=form, files=files, timeout=15)
    body = resp.json()

    if not body.get("success"):
        R.fail("发布招领", f"API 返回失败: {body.get('message', body)}")
        return None

    fid = body.get("found_id")
    if not fid or fid <= 0:
        R.fail("发布招领", f"found_id={fid} 无效")
        return None

    match_count = body.get("match_count", len(body.get("matches", [])))
    log(f"  found_id={fid}, 匹配到 {match_count} 条寻物", "INFO")
    if VERBOSE:
        for m in body.get("matches", []):
            log(f"    ↳ lost_id={m.get('lost_id')} score={m.get('score', '?')}", "DIAG")
    R.ok("发布招领", f"found_id={fid}")
    return fid

# ═══════════════════════════════════════════════════════════════
# 步骤 2: 发布寻物（同账号，高相似度）
# ═══════════════════════════════════════════════════════════════

def step2_publish_lost(session: requests.Session, td: dict) -> Optional[Tuple[int, List[dict]]]:
    log("步骤 2: 发布寻物启事（同账号，高相似度）", "STEP")
    form = {
        "itemName": td["lost_name"],
        "itemCategory": td["category"],
        "lostTime": td["lost_time"],
        "lostPlace": td["location"],
        "itemDesc": td["lost_desc"],
    }
    buf = placeholder_png(rgb=(255, 220, 200))
    files = {"images": (f"e2e_lost_{td['ts']}.png", buf, "image/png")}
    resp = session.post(f"{BASE_URL}/api/home/publish-lost", data=form, files=files, timeout=15)
    body = resp.json()

    if not body.get("success"):
        R.fail("发布寻物", f"API 返回失败: {body.get('message', body)}")
        return None

    lid = body.get("lost_id")
    if not lid or lid <= 0:
        R.fail("发布寻物", f"lost_id={lid} 无效")
        return None

    matches = body.get("matches", [])
    match_count = body.get("match_count", len(matches))
    log(f"  lost_id={lid}, 即时匹配数={match_count}", "INFO")
    if matches:
        for m in matches:
            score = m.get("score", 0)
            log(f"    ↳ found_id={m.get('found_id')} score={score:.4f}", "DIAG")

    # ── 断言 1: 发布时应触发匹配 ──
    if match_count > 0 and matches:
        best_score = matches[0].get("score", 0)
        if best_score >= SIM_THRESHOLD:
            R.ok("即时匹配", f"score={best_score:.4f} (>= {SIM_THRESHOLD})")
        else:
            R.fail("即时匹配", f"score={best_score:.4f} < 阈值 {SIM_THRESHOLD}（匹配存在但相似度过低）")
    else:
        R.fail("即时匹配", "发布后即时匹配数=0（匹配算法未触发或未找到匹配）")
        log("  可能原因: ENABLE_SELF_MATCH 未开 / 校区不一致 / 状态不对", "DIAG")

    R.ok("发布寻物", f"lost_id={lid}")
    return lid, matches

# ═══════════════════════════════════════════════════════════════
# 步骤 3: 轮询已匹配 API
# ═══════════════════════════════════════════════════════════════

def step3_poll_paired(session: requests.Session, lid: int,
                      expected_found_id: Optional[int] = None) -> Optional[Dict]:
    log("步骤 3: 验证已匹配 API", "STEP")
    for attempt in range(MAX_POLL):
        resp = session.get(f"{BASE_URL}/match/api/paired", timeout=5)
        body = resp.json()

        if not body.get("success"):
            log(f"  paired API 返回失败 (attempt {attempt+1})", "WARN")
            time.sleep(POLL_SEC)
            continue

        paired = body.get("paired", [])

        for group in paired:
            lost_entry = group.get("lost", group)
            glid = lost_entry.get("lost_id") if isinstance(lost_entry, dict) else group.get("lost_id")

            if isinstance(glid, int) and glid == lid:
                # 找到了！
                matches = group.get("matches", [])
                top_sim = group.get("top_similarity", 0)
                log(f"  lost_id={lid} 出现在 paired 中, matches={len(matches)}条, top_sim={top_sim:.4f}", "INFO")
                if VERBOSE:
                    for m in matches:
                        log(f"    ↳ found_id={m.get('found_id')} sim={m.get('similarity')} title={m.get('title')}", "DIAG")

                # 断言
                if len(matches) > 0:
                    R.ok("已匹配API", f"lost_id={lid} 匹配到 {len(matches)} 条招领, top_sim={top_sim:.4f}")
                    # 如果知道期望的 found_id，验证它在列表中
                    if expected_found_id:
                        found_ids = [m.get("found_id") for m in matches]
                        if expected_found_id in found_ids:
                            log(f"  ✅ expected found_id={expected_found_id} 在匹配列表中", "DIAG")
                        else:
                            R.warn("已匹配API", f"expected found_id={expected_found_id} 不在匹配列表 {found_ids} 中")
                else:
                    R.fail("已匹配API", f"lost_id={lid} 在 paired 中但 matches 为空")
                return group

        # 未找到，显示当前状态
        visible = []
        for g in paired:
            le = g.get("lost", g)
            visible.append(le.get("lost_id") if isinstance(le, dict) else g.get("lost_id"))
        log(f"  轮询 {attempt+1}/{MAX_POLL}: paired lost_ids={visible}", "INFO")
        time.sleep(POLL_SEC)

    # 超时 → 深入诊断
    R.fail("已匹配API", f"等待 {MAX_POLL}s 后 lost_id={lid} 未出现在 paired 中")

    # 诊断：直接请求 paired API 看原始响应
    log("  诊断: 直接查看 paired API 原始响应", "DIAG")
    diag_resp = session.get(f"{BASE_URL}/match/api/paired", timeout=10)
    try:
        diag_body = diag_resp.json()
        paired_count = len(diag_body.get("paired", []))
        log(f"  paired API 返回: success={diag_body.get('success')}, paired={paired_count}条", "DIAG")
        if paired_count == 0:
            log("  ⚠️ paired 为空 — 可能原因:", "WARN")
            log("    1. save_match_result 写入失败（检查 Flask 终端日志）", "WARN")
            log("    2. match_result 表缺少某列（如 match_details）→ INSERT 报错", "WARN")
            log("    3. get_all_match_results_for_user 过滤掉了记录", "WARN")
            log("       (要求 lost_item.status='searching' AND found_item.status='pending')", "WARN")
            log("    4. 修复: 已移除 match_details 列引用, 改用 DELETE+INSERT", "WARN")
    except Exception:
        log(f"  paired API 返回非 JSON: {diag_resp.text[:200]}", "DIAG")

    # 诊断：直接查 unmatched 看 lost_id 是否在那
    log("  诊断: 检查 lost_id 是否在 unmatched 中", "DIAG")
    try:
        un_resp = session.get(f"{BASE_URL}/match/api/unmatched", timeout=10)
        un_body = un_resp.json()
        un_ids = [u.get("lost_id") for u in un_body.get("unmatched", []) if isinstance(u.get("lost_id"), int)]
        if lid in un_ids:
            log(f"  lost_id={lid} 在 unmatched 中 → 匹配未被持久化到 match_result", "WARN")
        else:
            log(f"  lost_id={lid} 不在 unmatched 中 (unmatched={un_ids})", "DIAG")
    except Exception as e:
        log(f"  unmatched API 查询失败: {e}", "WARN")

    return None

# ═══════════════════════════════════════════════════════════════
# 步骤 4: 数据结构验证
# ═══════════════════════════════════════════════════════════════

def step4_validate_structure(group: Dict):
    log("步骤 4: 验证一对多数据结构", "STEP")
    errors = []

    # 必须包含 lost
    if "lost" not in group:
        errors.append("缺少 'lost' 字段")
    else:
        lost = group["lost"]
        for key in ["lost_id", "title", "location", "time"]:
            if key not in lost:
                errors.append(f"lost 缺少 '{key}' 字段")
        if not isinstance(lost.get("lost_id"), int):
            errors.append(f"lost.lost_id 不是整数: {type(lost.get('lost_id'))}")

    # 必须包含 matches
    if "matches" not in group:
        errors.append("缺少 'matches' 字段")
    else:
        matches = group["matches"]
        if not isinstance(matches, list):
            errors.append("matches 不是列表")
        else:
            for i, m in enumerate(matches):
                for key in ["found_id", "title", "similarity"]:
                    if key not in m:
                        errors.append(f"matches[{i}] 缺少 '{key}' 字段")
                if not isinstance(m.get("found_id"), int):
                    errors.append(f"matches[{i}].found_id 不是整数")
                sim = m.get("similarity", -1)
                if not (0 <= sim <= 1):
                    errors.append(f"matches[{i}].similarity={sim} 不在 0~1 范围")

    # 必须包含 top_similarity
    if "top_similarity" not in group:
        errors.append("缺少 'top_similarity' 字段")

    if errors:
        for e in errors:
            R.fail("数据结构", e)
    else:
        R.ok("数据结构", f"一对多格式正确 (lost + {len(group['matches'])} matches)")

# ═══════════════════════════════════════════════════════════════
# 步骤 5: 验证未匹配 API 一致性
# ═══════════════════════════════════════════════════════════════

def step5_check_unmatched(session: requests.Session, lid: int):
    log("步骤 5: 验证未匹配列表一致性", "STEP")
    resp = session.get(f"{BASE_URL}/match/api/unmatched", timeout=5)
    body = resp.json()

    if not body.get("success"):
        R.fail("未匹配API", f"API 返回失败: {body.get('message', '')}")
        return

    unmatched = body.get("unmatched", [])
    unmatched_ids = [u.get("lost_id") for u in unmatched if isinstance(u.get("lost_id"), int)]

    if lid in unmatched_ids:
        R.fail("一致性", f"lost_id={lid} 同时出现在 paired 和 unmatched 中！数据不一致")
    else:
        R.ok("一致性", f"lost_id={lid} 仅在 paired 中（共 {len(unmatched)} 条未匹配）")

# ═══════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════

def main():
    global VERBOSE
    parser = argparse.ArgumentParser(description="AI 匹配端到端测试")
    parser.add_argument("--verbose", "-v", action="store_true", help="详细输出")
    parser.add_argument("--no-cleanup-prompt", action="store_true", help="不提示清理")
    args = parser.parse_args()
    VERBOSE = args.verbose

    # 依赖检查
    try:
        import requests  # noqa
    except ImportError:
        print("pip install requests"); return 1
    try:
        from PIL import Image  # noqa
    except ImportError:
        print("pip install Pillow"); return 1

    print()
    print(f"{Colors.BOLD}╔════════════════════════════════════════════════╗{Colors.RESET}")
    print(f"{Colors.BOLD}║   AI 匹配端到端测试                              ║{Colors.RESET}")
    print(f"{Colors.BOLD}║   发布 → 匹配 → match_result → 查询验证         ║{Colors.RESET}")
    print(f"{Colors.BOLD}╚════════════════════════════════════════════════╝{Colors.RESET}")
    print(f"  服务器: {BASE_URL}")
    print(f"  测试账号: {TEST_LOGIN_ID}")
    print(f"  期望最低相似度: {SIM_THRESHOLD}")
    print()

    # ── 检查连通性 ──
    try:
        requests.get(BASE_URL, timeout=5)
    except requests.ConnectionError:
        log(f"无法连接 {BASE_URL}，请启动 Flask", "FAIL")
        return 1

    # ── 执行测试 ──
    session_uid = step0_login()
    if not session_uid:
        R.summarize()
        return 1
    session, uid = session_uid

    td = build_test_data()
    log(f"测试数据: {td['category']}/{td['color']}/{td['brand']} (ts={td['ts']})", "INFO")

    fid = step1_publish_found(session, td)
    if not fid:
        R.warn("发布招领", "继续尝试发布寻物")

    result = step2_publish_lost(session, td)
    if not result:
        R.summarize()
        return 1
    lid, immediate_matches = result

    # 3. 轮询 paired API
    expected_fid = fid  # 期望匹配到的 found_id
    group = step3_poll_paired(session, lid, expected_fid)

    # 4. 数据结构验证
    if group:
        step4_validate_structure(group)

    # 5. 一致性检查
    step5_check_unmatched(session, lid)

    # ── 清理提示 ──
    print()
    if not args.no_cleanup_prompt:
        log("🧹 测试数据清理", "STEP")
        print(f"  手动清理:")
        print(f"    curl -b cookies.txt -X POST {BASE_URL}/lost/delete/{lid}")
        if fid:
            print(f"    curl -b cookies.txt -X POST {BASE_URL}/find/delete/{fid}")
        print()

    # ── 总结 ──
    passed, total = R.summarize()
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
