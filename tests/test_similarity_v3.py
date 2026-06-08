#!/usr/bin/env python3
"""
AI 匹配算法 v3 全面测试脚本

覆盖：
  - 正向测试：相同物品 / 同义词变体 / 口语化描述 / 颜色变体 / 缺失字段 / 时空差异
  - 负向测试：硬性门控（类别/颜色/标题不匹配） / 低相似度
  - 边界测试：缺失硬性字段 / 极端描述长度 / 大时间差 / 同义词映射

阈值：
  - 生产环境 MATCH_THRESHOLD = 0.6
  - 本测试使用 0.45 作为宽松阈值，用于验证算法相对排序正确性
  - 硬性门控 (title < 0.4 / category < 0.5 / color < 0.4) 的用例期望得 0.0

运行：
  python tests/test_similarity_v3.py
  python tests/test_similarity_v3.py --threshold 0.45  # 自定义阈值
  python tests/test_similarity_v3.py --verbose          # 打印每个用例的相似度明细
"""

import sys
import os
import argparse

# 确保项目根目录在 sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.similarity import (
    calculate_similarity,
    compute_match_score,
    build_item_dict,
    is_match,
    MATCH_THRESHOLD,
    title_similarity,
    category_similarity,
    color_similarity,
    description_similarity,
)


# ============================================================
# 测试用例
# ============================================================
# 每个用例格式:
#   name:         用例名称
#   lost:         dict 寻物物品字段
#   found:        dict 招领物品字段
#   should_match: True=期望得分≥阈值, False=期望得分<阈值
#   expect_zero:  True=期望被硬性门控拦截(得分=0.0)
#   min_score:    期望最低分 (None=不检查)
#   max_score:    期望最高分 (None=不检查)
#   note:         测试目的说明

TEST_CASES = [
    # ═══════════════════════════════════════════════════════════
    # 正向测试 (should_match=True)
    # ═══════════════════════════════════════════════════════════

    {
        "name": "P1-完全相同物品",
        "lost": {"title": "面巾纸", "category": "生活用品", "color": "白色", "brand": "清风", "description": "柔软纸巾"},
        "found": {"title": "面巾纸", "category": "生活用品", "color": "白色", "brand": "清风", "description": "柔软纸巾"},
        "should_match": True,
        "min_score": 0.90,
        "note": "所有字段完全相同，应得极高分数",
    },

    {
        "name": "P2-同义词变体(面巾纸vs纸巾)",
        "lost": {"title": "面巾纸", "category": "面巾纸", "color": "绿色、金色", "brand": "清风", "description": "一包纸手帕"},
        "found": {"title": "一包纸巾", "category": "生活用品", "color": "绿色,金色", "brand": "清风", "description": "纸巾 手帕纸"},
        "should_match": True,
        "min_score": 0.70,
        "note": "title用token_set+token_sort, category通过同义词映射(面巾纸→生活用品), 颜色Jaccard=1.0",
    },

    {
        "name": "P3-口语化描述(Nike书包)",
        "lost": {"title": "黑色双肩包", "category": "包类", "color": "黑色", "brand": "Nike", "description": "黑色双肩包，耐克牌子"},
        "found": {"title": "一个黑色的书包", "category": "包类", "color": "黑色", "brand": "Nike", "description": "黑色的书包 Nike 牌子"},
        "should_match": True,
        "min_score": 0.60,
        "note": "标题有数量修饰词(一个/黑色的)差异, token_set应能正确处理",
    },

    {
        "name": "P4-颜色变体(深黑vs黑)",
        "lost": {"title": "耳机", "category": "数码/电子", "color": "深黑色", "brand": "Sony", "description": "头戴式耳机"},
        "found": {"title": "耳机", "category": "数码/电子", "color": "黑色", "brand": "Sony", "description": "头戴式耳机 索尼"},
        "should_match": True,
        "min_score": 0.60,
        "note": "颜色部分匹配(深黑vs黑), Jaccard至少有0.5的部分匹配分",
    },

    {
        "name": "P5-缺失品牌材质",
        "lost": {"title": "水杯", "category": "生活用品", "color": "蓝色", "description": "保温杯 500ml"},
        "found": {"title": "水杯", "category": "生活用品", "color": "蓝色", "brand": "乐扣乐扣", "material": "不锈钢", "description": "蓝色保温杯"},
        "should_match": True,
        "min_score": 0.65,
        "note": "品牌材质一方缺失→惩罚系数0.3, 但title/category/color/desc都应高分",
    },

    {
        "name": "P6-时空差异",
        "lost": {"title": "校园卡", "category": "卡类", "color": "蓝色", "location": "图书馆二楼", "time": "2026-06-01 10:00:00", "description": "学生卡"},
        "found": {"title": "校园卡", "category": "卡类", "color": "蓝色", "location": "食堂", "time": "2026-06-08 12:00:00", "description": "一张校园卡"},
        "should_match": True,
        "min_score": 0.55,
        "note": "时间差7天→衰减至~0.5, 地点不同→部分匹配, 但核心字段全匹配",
    },

    {
        "name": "P7-详细描述vs简短",
        "lost": {"title": "钥匙", "category": "生活用品", "color": "银色", "description": "一把银色的钥匙 上面有个小熊挂件 在操场丢失"},
        "found": {"title": "钥匙", "category": "生活用品", "color": "银色", "description": "银色钥匙"},
        "should_match": True,
        "min_score": 0.70,
        "note": "一方描述详细一方简短, token_set应能处理部分重叠",
    },

    # ═══════════════════════════════════════════════════════════
    # 负向测试 (should_match=False) — 硬性门控拦截
    # ═══════════════════════════════════════════════════════════

    {
        "name": "N1-类别完全不同(面巾纸vs手机)",
        "lost": {"title": "面巾纸", "category": "生活用品", "color": "白色", "description": "纸巾"},
        "found": {"title": "iPhone", "category": "数码/电子", "color": "黑色", "description": "苹果手机"},
        "should_match": False,
        "expect_zero": True,
        "note": "title不匹配+category不匹配+color不匹配→硬性门控全部失败→0分",
    },

    {
        "name": "N2-颜色完全不同",
        "lost": {"title": "手机", "category": "数码/电子", "color": "红色", "description": "红色手机"},
        "found": {"title": "手机", "category": "数码/电子", "color": "蓝色", "description": "蓝色手机"},
        "should_match": False,
        "expect_zero": True,
        "note": "title/category匹配但color Jaccard=0<0.4→硬性门控归零",
    },

    {
        "name": "N3-标题完全不同",
        "lost": {"title": "水杯", "category": "生活用品", "color": "绿色", "description": "绿色水杯 保温"},
        "found": {"title": "玩偶", "category": "玩具", "color": "绿色", "description": "绿色玩偶 公仔"},
        "should_match": False,
        "expect_zero": True,
        "note": "颜色同为绿色但title完全不匹配(0.0<0.4), category不匹配→硬性拦截",
    },

    {
        "name": "N4-标题相似但类别不匹配",
        "lost": {"title": "红色外套", "category": "衣物", "color": "红色", "description": "红色外套 羽绒服"},
        "found": {"title": "红色手机壳", "category": "数码/电子", "color": "红色", "description": "红色手机保护壳"},
        "should_match": False,
        "expect_zero": True,
        "note": "颜色相同(红色), title有部分token重叠(红色), 但category不匹配→硬性拦截",
    },

    {
        "name": "N5-类别不同(无同义词映射)",
        "lost": {"title": "数学课本", "category": "文具", "color": "白色", "description": "高等数学教材"},
        "found": {"title": "篮球", "category": "运动器材", "color": "橙色", "description": "斯伯丁篮球"},
        "should_match": False,
        "expect_zero": True,
        "note": "所有硬性字段都不匹配→必然归零",
    },

    # ═══════════════════════════════════════════════════════════
    # 边界测试
    # ═══════════════════════════════════════════════════════════

    {
        "name": "E1-颜色缺失(跳过颜色硬检)",
        "lost": {"title": "黑色双肩包", "category": "包类", "color": "黑色", "brand": "Nike", "description": "黑色书包"},
        "found": {"title": "黑色双肩包", "category": "包类", "brand": "Nike", "description": "耐克黑色书包"},
        "should_match": True,
        "min_score": 0.65,
        "note": "found无颜色→硬性颜色检查跳过, 其他字段应正常匹配",
    },

    {
        "name": "E2-双方都无颜色(硬检跳过)",
        "lost": {"title": "雨伞", "category": "生活用品", "description": "折叠伞 深蓝色"},
        "found": {"title": "雨伞", "category": "生活用品", "description": "一把折叠雨伞"},
        "should_match": True,
        "min_score": 0.60,
        "note": "双方都无颜色字段→跳过颜色硬检+跳过color权重, title+category+desc驱动",
    },

    {
        "name": "E3-时间差很大(>30天)",
        "lost": {"title": "手机", "category": "数码/电子", "color": "黑色", "time": "2026-05-01 10:00:00", "description": "手机"},
        "found": {"title": "手机", "category": "数码/电子", "color": "黑色", "time": "2026-06-08 12:00:00", "description": "手机"},
        "should_match": True,
        "min_score": 0.70,
        "note": "时间差38天→衰减至~0.33, 但time权重仅0.05, 核心字段权重高应>0.7",
    },

    {
        "name": "E4-极短描述vs极长描述",
        "lost": {"title": "手机", "category": "数码/电子", "color": "黑色", "description": "丢"},
        "found": {"title": "手机", "category": "数码/电子", "color": "黑色", "description": "一部黑色的智能手机 在昨天下午三点左右的时候 在图书馆二楼的阅览室丢失 手机壳是蓝色的 屏幕有裂纹"},
        "should_match": True,
        "min_score": 0.65,
        "note": "一方描述只有1字, token_set处理极端长度差异的鲁棒性",
    },

    {
        "name": "E5-仅title+category无其他字段",
        "lost": {"title": "校园卡", "category": "卡类"},
        "found": {"title": "校园卡", "category": "卡类"},
        "should_match": True,
        "min_score": 0.60,
        "note": "只有title和category→其他字段全SKIP, 权重归一化到title/category/desc(desc从title回退)",
    },

    {
        "name": "E6-同义词类别(校园卡→学生卡)",
        "lost": {"title": "校园卡", "category": "校园卡", "color": "蓝色", "description": "学生卡 蓝色 带挂绳"},
        "found": {"title": "校园卡", "category": "学生卡", "color": "蓝色", "description": "蓝色校园卡 有挂绳"},
        "should_match": True,
        "min_score": 0.70,
        "note": "同title(校园卡), category通过同义词映射(校园卡→学生卡), 颜色一致",
    },

    {
        "name": "E7-品牌不同但其他全匹配",
        "lost": {"title": "手机", "category": "数码/电子", "color": "黑色", "brand": "Apple", "description": "手机"},
        "found": {"title": "手机", "category": "数码/电子", "color": "黑色", "brand": "Samsung", "description": "手机"},
        "should_match": True,
        "min_score": 0.75,
        "note": "品牌不同但权重仅0.05, title/category/color/desc全匹配应>0.75",
    },
]


# ============================================================
# 运行测试
# ============================================================

def run_tests(threshold=0.45, verbose=False):
    """运行所有测试用例并打印结果。"""
    print("=" * 95)
    print(f"AI 匹配算法 v3 全面测试")
    print(f"阈值: {threshold} (生产环境: {MATCH_THRESHOLD})")
    print("=" * 95)
    print(f"{'#':<3} {'用例名称':<28} {'得分':>7} {'匹配':>6} {'期望':>6} {'状态':<6} {'说明'}")
    print("-" * 95)

    passed = 0
    failed = 0
    failures = []

    for i, case in enumerate(TEST_CASES, 1):
        name = case["name"]
        lost = case["lost"]
        found = case["found"]
        should_match = case.get("should_match", True)
        expect_zero = case.get("expect_zero", False)
        min_score = case.get("min_score")
        max_score = case.get("max_score")
        note = case.get("note", "")

        # 计算得分
        score = calculate_similarity(lost, found)
        match = score >= threshold

        # 判断结果
        reasons = []
        if expect_zero:
            ok = (score == 0.0)
            if not ok:
                reasons.append(f"期望硬性归零但得分={score:.4f}")
        elif should_match:
            ok = match
            if not ok:
                reasons.append(f"期望匹配但得分={score:.4f}<{threshold}")
        else:
            ok = not match
            if not ok:
                reasons.append(f"期望不匹配但得分={score:.4f}≥{threshold}")

        if min_score is not None and score < min_score:
            ok = False
            reasons.append(f"得分{score:.4f}<最低预期{min_score:.4f}")
        if max_score is not None and score > max_score:
            ok = False
            reasons.append(f"得分{score:.4f}>最高预期{max_score:.4f}")

        status = "✅" if ok else "❌"
        match_str = "是" if match else "否"
        expect_str = "是" if should_match else "否"
        if expect_zero:
            expect_str = "0"

        print(f"{i:<3} {name:<28} {score:>7.4f} {match_str:>6} {expect_str:>6} {status:<6} {note[:50]}")

        if ok:
            passed += 1
        else:
            failed += 1
            failures.append((i, name, score, reasons))

        # verbose 模式打印明细
        if verbose and not ok:
            print(f"      ❌ 失败原因: {'; '.join(reasons)}")
            # 重新计算并打印明细
            _to_item = calculate_similarity.__code__  # won't work, compute manually
            try:
                from utils.similarity import build_item_dict as bid, compute_match_score as cms
                i1 = bid(
                    f"【物品名称】{lost.get('title','')}；【类别】{lost.get('category','')}" +
                    (f"；【颜色】{lost.get('color','')}" if lost.get('color') else '') +
                    (f"；【品牌/标识】{lost.get('brand','')}" if lost.get('brand') else '') +
                    (f"；【描述】{lost.get('description','')}" if lost.get('description') else ''),
                    location=lost.get('location', ''),
                    time=lost.get('time', ''),
                )
                i2 = bid(
                    f"【物品名称】{found.get('title','')}；【类别】{found.get('category','')}" +
                    (f"；【颜色】{found.get('color','')}" if found.get('color') else '') +
                    (f"；【品牌/标识】{found.get('brand','')}" if found.get('brand') else '') +
                    (f"；【描述】{found.get('description','')}" if found.get('description') else ''),
                    location=found.get('location', ''),
                    time=found.get('time', ''),
                )
                cms(i1, i2, debug=True)
            except Exception:
                pass

    print("-" * 95)
    print(f"通过: {passed}/{len(TEST_CASES)}  |  失败: {failed}/{len(TEST_CASES)}")

    if failures:
        print(f"\n❌ 失败用例详情:")
        for idx, name, score, reasons in failures:
            print(f"  #{idx} {name}: score={score:.4f} 原因: {'; '.join(reasons)}")

    print()
    return passed, failed


def run_quick_smoke():
    """快速冒烟测试（不依赖框架的纯函数测试）。"""
    print("=" * 60)
    print("快速冒烟测试 (纯函数)")
    print("=" * 60)

    checks = []

    # 1. title_similarity 基础功能
    s = title_similarity("面巾纸", "一包纸巾")
    checks.append(("title(面巾纸,一包纸巾)≥0.4", s >= 0.4, f"{s:.4f}"))

    s = title_similarity("手机", "手机")
    checks.append(("title(手机,手机)==1.0", s == 1.0, f"{s:.4f}"))

    s = title_similarity("水杯", "玩偶")
    checks.append(("title(水杯,玩偶)<0.4", s < 0.4, f"{s:.4f}"))

    # 2. category_similarity 同义词映射
    s = category_similarity("面巾纸", "生活用品")
    checks.append(("cat(面巾纸,生活用品)≥0.5", s >= 0.5, f"{s:.4f}"))

    s = category_similarity("数码/电子", "运动器材")
    checks.append(("cat(数码/电子,运动器材)==0.0", s == 0.0, f"{s:.4f}"))

    s = category_similarity("校园卡", "学生卡")
    checks.append(("cat(校园卡,学生卡)≥0.5", s >= 0.5, f"{s:.4f}"))

    # 3. color_similarity Jaccard
    s = color_similarity("绿色、金色", "绿色,金色")
    checks.append(("color(绿金,绿金)==1.0", s == 1.0, f"{s:.4f}"))

    s = color_similarity("红色", "蓝色")
    checks.append(("color(红,蓝)==0.0", s == 0.0, f"{s:.4f}"))

    s = color_similarity("深黑色", "黑色")
    checks.append(("color(深黑,黑)≥0.5", s >= 0.5, f"{s:.4f}"))

    # 4. description_similarity
    s = description_similarity("黑色双肩包 耐克牌子", "黑色的书包 Nike 牌子")
    checks.append(("desc(口语化)≥0.3", s >= 0.3, f"{s:.4f}"))

    # 5. calculate_similarity 集成
    s = calculate_similarity(
        {"title": "面巾纸", "category": "面巾纸", "color": "绿色、金色", "brand": "清风", "description": "纸巾"},
        {"title": "一包纸巾", "category": "生活用品", "color": "绿色,金色", "brand": "清风", "description": "纸巾"},
    )
    checks.append(("integrate(面巾纸,纸巾)≥0.45", s >= 0.45, f"{s:.4f}"))

    # 6. 硬性门控
    s = calculate_similarity(
        {"title": "手机", "category": "数码/电子", "color": "红色", "description": ""},
        {"title": "手机", "category": "数码/电子", "color": "蓝色", "description": ""},
    )
    checks.append(("hard-gate(红vs蓝)==0.0", s == 0.0, f"{s:.4f}"))

    # Print results
    passed = 0
    for desc, ok, detail in checks:
        status = "✅" if ok else "❌"
        if ok:
            passed += 1
        print(f"  {status} {desc}: {detail}")

    print(f"\n  通过: {passed}/{len(checks)}")
    return passed == len(checks)


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI 匹配算法 v3 全面测试")
    parser.add_argument("--threshold", "-t", type=float, default=0.45,
                        help="匹配阈值 (默认: 0.45)")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="打印失败用例的相似度明细")
    parser.add_argument("--smoke", "-s", action="store_true",
                        help="仅运行快速冒烟测试")
    args = parser.parse_args()

    if args.smoke:
        ok = run_quick_smoke()
        sys.exit(0 if ok else 1)

    # 冒烟测试
    print()
    smoke_ok = run_quick_smoke()
    if not smoke_ok:
        print("\n⚠️  冒烟测试未通过，请先检查基础函数!")

    print()

    # 完整测试
    passed, failed = run_tests(threshold=args.threshold, verbose=args.verbose)

    sys.exit(0 if failed == 0 else 1)
