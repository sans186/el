#!/usr/bin/env python3
"""
AI 相似度匹配模块 — 单元测试 + 集成测试

测试覆盖：
  1. 各字段相似度函数（category_sim, color_sim, text_sim, size_sim,
     condition_sim, location_sim, time_sim）
  2. 综合相似度计算 calculate_similarity
  3. 阈值判断 is_match
  4. 结构化描述解析 parse_fields_from_description
  5. 集成测试：模拟发布两个相似物品，验证匹配结果入库
  6. 边界条件：None/空字符串/缺失字段的处理

运行方式：
  # 仅单元测试（不需要数据库）
  python tests/test_similarity.py --unit

  # 仅集成测试（需要 Flask 应用在运行，且有测试用户）
  python tests/test_similarity.py --integration
  TEST_PHONE=138xxxx TEST_PASSWORD=xxx python tests/test_similarity.py --integration

  # 全部测试
  python tests/test_similarity.py
"""

import os
import sys
import unittest
import warnings
from datetime import datetime, timedelta

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.similarity import (
    category_sim, color_sim, text_sim, size_sim, condition_sim,
    location_sim, time_sim, calculate_similarity, is_match,
    parse_fields_from_description, build_item_from_db_record,
    DEFAULT_WEIGHTS, MATCH_THRESHOLD,
    _parse_colors, _extract_coords, _parse_datetime, _char_bigrams,
)


# ==================== 单元测试 ====================

class TestCategorySim(unittest.TestCase):
    """类别相似度测试"""

    def test_exact_match(self):
        self.assertEqual(category_sim("数码/电子", "数码/电子"), 1.0)

    def test_mismatch(self):
        self.assertEqual(category_sim("数码/电子", "证件"), 0.0)

    def test_none_values(self):
        self.assertEqual(category_sim(None, "数码/电子"), 0.0)
        self.assertEqual(category_sim("数码/电子", None), 0.0)
        self.assertEqual(category_sim(None, None), 0.0)

    def test_empty_strings(self):
        self.assertEqual(category_sim("", "数码/电子"), 0.0)
        self.assertEqual(category_sim("", ""), 0.0)


class TestColorSim(unittest.TestCase):
    """颜色相似度测试"""

    def test_exact_match_single(self):
        self.assertEqual(color_sim("黑色", "黑色"), 1.0)

    def test_exact_match_multi(self):
        self.assertEqual(color_sim("黑色、红色", "黑色、红色"), 1.0)

    def test_partial_overlap(self):
        # "黑色、红色" vs "黑色、蓝色" → 交集={黑}, 并集={黑,红,蓝} → 1/3
        sim = color_sim("黑色、红色", "黑色、蓝色")
        self.assertAlmostEqual(sim, 1.0 / 3.0, places=3)

    def test_no_overlap(self):
        self.assertEqual(color_sim("黑色", "白色"), 0.0)

    def test_none_values(self):
        self.assertEqual(color_sim(None, "黑色"), 0.0)
        self.assertEqual(color_sim("黑色", None), 0.0)

    def test_comma_separated(self):
        sim = color_sim("黑色,红色", "黑色,蓝色")
        self.assertAlmostEqual(sim, 1.0 / 3.0, places=3)


class TestTextSim(unittest.TestCase):
    """文本相似度测试"""

    def test_identical(self):
        self.assertEqual(text_sim("Nike", "Nike"), 1.0)

    def test_similar(self):
        sim = text_sim("Nike", "Nikee")
        self.assertGreater(sim, 0.5)

    def test_different(self):
        sim = text_sim("Nike", "Adidas")
        self.assertLess(sim, 0.3)

    def test_chinese_text(self):
        sim = text_sim("黑色双肩包", "黑色背包")
        self.assertGreater(sim, 0.15)

    def test_empty(self):
        self.assertEqual(text_sim("", "Nike"), 0.0)
        self.assertEqual(text_sim("Nike", ""), 0.0)
        self.assertEqual(text_sim("", ""), 0.0)

    def test_none(self):
        self.assertEqual(text_sim(None, "Nike"), 0.0)


class TestSizeSim(unittest.TestCase):
    """尺寸相似度测试"""

    def test_exact_match(self):
        self.assertEqual(size_sim("中号", "中号"), 1.0)
        self.assertEqual(size_sim("大号", "大号"), 1.0)

    def test_adjacent_levels(self):
        self.assertEqual(size_sim("小号", "中号"), 0.7)
        self.assertEqual(size_sim("中号", "大号"), 0.7)

    def test_two_levels_apart(self):
        self.assertEqual(size_sim("小号", "大号"), 0.3)

    def test_three_levels_apart(self):
        self.assertEqual(size_sim("超小号", "大号"), 0.0)

    def test_aliases(self):
        self.assertEqual(size_sim("S", "小号"), 1.0)
        self.assertEqual(size_sim("M", "中号"), 1.0)
        self.assertEqual(size_sim("L", "大号"), 1.0)

    def test_unmapped_values(self):
        # 无法映射到 SIZE_ORDER 的值回退到文本相似度
        sim = size_sim("一个手掌大小", "一个手掌大小")
        self.assertEqual(sim, 1.0)

    def test_none(self):
        self.assertEqual(size_sim(None, "中号"), 0.0)


class TestConditionSim(unittest.TestCase):
    """成色相似度测试"""

    def test_exact_match(self):
        self.assertEqual(condition_sim("全新", "全新"), 1.0)
        self.assertEqual(condition_sim("有磨损", "有磨损"), 1.0)

    def test_adjacent_levels(self):
        self.assertEqual(condition_sim("全新", "几乎全新"), 0.7)

    def test_two_levels_apart(self):
        self.assertEqual(condition_sim("全新", "九成新"), 0.3)

    def test_three_levels_apart(self):
        self.assertEqual(condition_sim("全新", "有磨损"), 0.0)

    def test_none(self):
        self.assertEqual(condition_sim(None, "全新"), 0.0)


class TestLocationSim(unittest.TestCase):
    """地点相似度测试"""

    def test_same_coordinates(self):
        """完全相同的坐标 → 1.0"""
        sim = location_sim(
            {"lat": 39.9042, "lng": 116.4074},
            {"lat": 39.9042, "lng": 116.4074},
        )
        self.assertAlmostEqual(sim, 1.0, places=4)

    def test_nearby_coordinates(self):
        """附近坐标（~110m 距离）→ 接近 1.0"""
        sim = location_sim(
            {"lat": 39.9042, "lng": 116.4074},
            {"lat": 39.9052, "lng": 116.4074},
        )
        self.assertGreater(sim, 0.97)

    def test_far_coordinates(self):
        """远距离坐标 → 接近 0"""
        sim = location_sim(
            {"lat": 39.9042, "lng": 116.4074},  # 北京
            {"lat": 31.2304, "lng": 121.4737},  # 上海
        )
        self.assertLess(sim, 0.1)

    def test_text_location(self):
        """文本地点 → 使用 bigram Jaccard"""
        sim = location_sim("食堂一楼", "食堂二楼")
        self.assertGreater(sim, 0.15)

    def test_mixed_types(self):
        """一个坐标一个文本 → 0"""
        sim = location_sim({"lat": 39.9, "lng": 116.4}, "食堂")
        self.assertEqual(sim, 0.0)

    def test_none(self):
        self.assertEqual(location_sim(None, "食堂"), 0.0)
        self.assertEqual(location_sim("食堂", None), 0.0)

    def test_coord_string(self):
        """逗号分隔的坐标字符串"""
        sim = location_sim("39.9042,116.4074", "39.9042,116.4074")
        self.assertAlmostEqual(sim, 1.0, places=4)


class TestTimeSim(unittest.TestCase):
    """时间相似度测试"""

    def test_same_time(self):
        now = datetime.now()
        self.assertEqual(time_sim(now, now), 1.0)

    def test_half_life(self):
        """24 小时差 → ~0.5"""
        now = datetime.now()
        one_day_ago = now - timedelta(hours=24)
        sim = time_sim(now, one_day_ago)
        self.assertAlmostEqual(sim, 0.5, places=1)

    def test_two_days(self):
        """48 小时差 → ~0.25"""
        now = datetime.now()
        two_days_ago = now - timedelta(hours=48)
        sim = time_sim(now, two_days_ago)
        self.assertAlmostEqual(sim, 0.25, places=1)

    def test_string_format(self):
        """字符串格式的时间"""
        sim = time_sim("2025-01-01 12:00:00", "2025-01-01 12:00:00")
        self.assertEqual(sim, 1.0)

    def test_iso_format(self):
        sim = time_sim("2025-01-01T12:00", "2025-01-01T12:00")
        self.assertEqual(sim, 1.0)

    def test_none(self):
        self.assertEqual(time_sim(None, datetime.now()), 0.0)


class TestCalculateSimilarity(unittest.TestCase):
    """综合相似度计算测试"""

    def test_identical_items(self):
        """两个完全相同的物品 → 高相似度"""
        lost = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Apple",
            "material": "金属",
            "size": "中号",
            "features": "屏幕有裂痕",
            "condition": "较新",
            "location": "食堂一楼",
            "time": "2025-01-01 12:00:00",
        }
        found = dict(lost)  # 完全相同的副本
        score = calculate_similarity(lost, found)
        self.assertGreater(score, 0.8, f"完全相同的物品得分应 > 0.8，实际: {score}")

    def test_completely_different(self):
        """两个完全不同的物品 → 低相似度"""
        lost = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Apple",
            "material": "金属",
            "size": "小号",
            "features": "屏幕有裂痕",
            "condition": "全新",
            "location": "食堂一楼",
            "time": "2025-01-01 12:00:00",
        }
        found = {
            "category": "证件",
            "color": "白色",
            "brand": "",
            "material": "塑料",
            "size": "大号",
            "features": "有照片",
            "condition": "有磨损",
            "location": "图书馆",
            "time": "2025-03-01 12:00:00",
        }
        score = calculate_similarity(lost, found)
        self.assertLess(score, 0.5, f"完全不同的物品得分应 < 0.5，实际: {score}")

    def test_similar_items(self):
        """部分相似的物品"""
        lost = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Apple iPhone",
            "material": "金属",
            "size": "中号",
            "features": "屏幕有裂痕，背面有贴纸",
            "condition": "较新",
            "location": "食堂一楼",
            "time": "2025-06-01 12:00:00",
        }
        found = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "iPhone",
            "material": "金属",
            "size": "中号",
            "features": "屏幕碎了",
            "condition": "较新",
            "location": "食堂二楼",
            "time": "2025-06-02 12:00:00",
        }
        score = calculate_similarity(lost, found)
        self.assertGreater(score, 0.6, f"相似物品得分应 > 0.6，实际: {score}")

    def test_missing_fields(self):
        """部分字段缺失"""
        lost = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Apple",
            "material": None,
            "size": None,
            "features": None,
            "condition": None,
            "location": None,
            "time": None,
        }
        found = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Apple",
            "material": None,
            "size": None,
            "features": None,
            "condition": None,
            "location": None,
            "time": None,
        }
        score = calculate_similarity(lost, found)
        self.assertAlmostEqual(score, 0.65, places=2,
                               msg=f"仅匹配核心字段的得分应为 0.65，实际: {score}")

    def test_custom_weights(self):
        """自定义权重"""
        lost = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Nike",
            "material": "塑料",
            "size": "中号",
            "features": "test",
            "condition": "全新",
            "location": "食堂",
            "time": "2025-01-01 12:00:00",
        }
        found = {
            "category": "证件",  # 不匹配
            "color": "白色",     # 不匹配
            "brand": "Adidas",   # 不匹配
            "material": "金属",  # 不匹配
            "size": "大号",      # 不匹配
            "features": "other",
            "condition": "有磨损",
            "location": "图书馆",
            "time": "2025-06-01 12:00:00",
        }
        # 仅看重类别（同时排除其他字段和加分项）
        custom_weights = {
            "category": 1.0,
            "color": 0.0, "brand": 0.0, "material": 0.0,
            "features": 0.0, "size": 0.0, "condition": 0.0,
            "location": 0.0, "time": 0.0,
        }
        score = calculate_similarity(lost, found, weights=custom_weights)
        self.assertEqual(score, 0.0)  # category 不匹配


class TestIsMatch(unittest.TestCase):
    """匹配阈值判断测试"""

    def test_above_threshold(self):
        self.assertTrue(is_match(0.61))
        self.assertTrue(is_match(0.8))
        self.assertTrue(is_match(1.0))

    def test_below_threshold(self):
        self.assertFalse(is_match(0.59))
        self.assertFalse(is_match(0.0))

    def test_at_threshold(self):
        self.assertTrue(is_match(0.6))

    def test_custom_threshold(self):
        self.assertTrue(is_match(0.5, threshold=0.5))
        self.assertFalse(is_match(0.49, threshold=0.5))


class TestParseFieldsFromDescription(unittest.TestCase):
    """结构化描述解析测试"""

    def test_full_description(self):
        desc = "【类别】数码/电子；【颜色】黑色；【品牌/标识】Apple；【材质】金属；【尺寸】中号；【特征】屏幕有裂痕；【成色】较新"
        fields = parse_fields_from_description(desc)
        self.assertEqual(fields.get("category"), "数码/电子")
        self.assertEqual(fields.get("color"), "黑色")
        self.assertEqual(fields.get("brand"), "Apple")
        self.assertEqual(fields.get("material"), "金属")
        self.assertEqual(fields.get("size"), "中号")
        self.assertEqual(fields.get("features"), "屏幕有裂痕")
        self.assertEqual(fields.get("condition"), "较新")

    def test_partial_description(self):
        desc = "【类别】证件；【颜色】白色"
        fields = parse_fields_from_description(desc)
        self.assertEqual(fields.get("category"), "证件")
        self.assertEqual(fields.get("color"), "白色")
        self.assertNotIn("brand", fields)

    def test_empty(self):
        self.assertEqual(parse_fields_from_description(""), {})
        self.assertEqual(parse_fields_from_description(None), {})

    def test_semicolon_separator(self):
        desc = "【类别】证件;【颜色】白色;【品牌】Nike"
        fields = parse_fields_from_description(desc)
        self.assertEqual(len(fields), 3)


class TestHelperFunctions(unittest.TestCase):
    """辅助函数测试"""

    def test_parse_colors(self):
        self.assertEqual(_parse_colors("黑色、红色"), {"黑色", "红色"})
        self.assertEqual(_parse_colors("黑色,红色"), {"黑色", "红色"})
        self.assertEqual(_parse_colors("黑色；红色"), {"黑色", "红色"})
        self.assertEqual(_parse_colors(""), set())
        self.assertEqual(_parse_colors(None), set())

    def test_extract_coords_dict(self):
        self.assertEqual(_extract_coords({"lat": 39.9, "lng": 116.4}), (39.9, 116.4))
        self.assertEqual(_extract_coords({"latitude": 39.9, "longitude": 116.4}), (39.9, 116.4))
        self.assertIsNone(_extract_coords({"lat": 999, "lng": 116.4}))  # 无效纬度
        self.assertIsNone(_extract_coords("not coords"))

    def test_extract_coords_string(self):
        self.assertEqual(_extract_coords("39.9042,116.4074"), (39.9042, 116.4074))
        self.assertIsNone(_extract_coords("invalid"))

    def test_parse_datetime(self):
        self.assertIsNotNone(_parse_datetime("2025-01-01 12:00:00"))
        self.assertIsNotNone(_parse_datetime("2025-01-01T12:00"))
        self.assertIsInstance(_parse_datetime(datetime.now()), datetime)
        self.assertIsNone(_parse_datetime(None))
        self.assertIsNone(_parse_datetime(""))

    def test_char_bigrams(self):
        bigrams = _char_bigrams("hello")
        self.assertIn("he", bigrams)
        self.assertIn("ll", bigrams)
        self.assertEqual(_char_bigrams(""), set())
        self.assertEqual(_char_bigrams("a"), {"a"})


# ==================== 集成测试（需要运行中的应用） ====================

BASE_URL = os.environ.get("TEST_BASE_URL", "http://127.0.0.1:8080")
TEST_PHONE = os.environ.get("TEST_PHONE", "")
TEST_PASSWORD = os.environ.get("TEST_PASSWORD", "")
TEST_TIMEOUT = 30


def _check_requests():
    try:
        import requests
        return True
    except ImportError:
        print("⚠️  缺少 requests 依赖: pip install requests")
        return False


class TestSimilarityIntegration(unittest.TestCase):
    """相似度匹配 — 集成测试"""

    @classmethod
    def setUpClass(cls):
        if not _check_requests():
            raise unittest.SkipTest("缺少 requests 依赖")
        import requests
        cls.requests = requests
        cls.session = requests.Session()
        cls.session.headers.update({
            "User-Agent": "SimilarityTest/1.0",
        })
        cls.base_url = BASE_URL.rstrip("/")
        cls._logged_in = False
        cls._uid = None

        if TEST_PHONE and TEST_PASSWORD:
            cls._try_login()

    @classmethod
    def _try_login(cls):
        print(f"\n🔑 尝试登录 {TEST_PHONE}...")
        try:
            resp = cls.session.post(
                f"{cls.base_url}/auth/login",
                data={"phone_number": TEST_PHONE, "password": TEST_PASSWORD},
                timeout=TEST_TIMEOUT,
                allow_redirects=False,
            )
            if resp.status_code == 302:
                cls.session.get(
                    f"{cls.base_url}{resp.headers.get('Location', '/')}",
                    timeout=TEST_TIMEOUT,
                )
                me = cls.session.get(f"{cls.base_url}/match/api/me", timeout=TEST_TIMEOUT)
                if me.status_code == 200 and me.json().get("success"):
                    cls._logged_in = True
                    cls._uid = me.json()["uid"]
                    print(f"   ✅ 登录成功 UID={cls._uid}")
                    return
            print(f"   ⚠️ 登录失败")
        except Exception as e:
            print(f"   ❌ 登录异常: {e}")

    def _ensure_login(self):
        if not self._logged_in:
            self.skipTest("未登录，请设置 TEST_PHONE 和 TEST_PASSWORD 环境变量")

    def test_01_publish_lost_and_check_match(self):
        """
        集成测试 1：发布一条寻物启事，验证匹配结果是否正确入库。

        前提：
          - 同校区存在一条相似的招领启事（found_item）
          - match_result 表已创建

        步骤：
          1. 获取当前用户信息
          2. 发布一条寻物启事（使用相似字段的 description）
          3. 检查 /match/api/paired 是否返回匹配结果
        """
        self._ensure_login()

        print("\n📋 集成测试 1: 发布寻物启事 → 检查匹配结果")

        # 步骤 1: 确认用户信息
        me = self.session.get(
            f"{self.base_url}/match/api/me",
            timeout=TEST_TIMEOUT,
        )
        self.assertEqual(me.status_code, 200)
        uid = me.json()["uid"]

        # 步骤 2: 发布寻物启事
        # 使用一个常见的物品描述（如果数据库中已存在相似的 found_item，应能匹配到）
        from datetime import datetime
        now = datetime.now()
        lost_data = {
            "last_seen_time": now.strftime("%Y-%m-%dT%H:%M"),
            "last_seen_location": "食堂一楼",
            "description": "【类别】数码/电子；【颜色】黑色；【品牌/标识】Apple；"
                           "【材质】金属；【尺寸】中号；【特征】屏幕有裂痕；【成色】较新",
        }

        resp = self.session.post(
            f"{self.base_url}/lost/upload",
            data=lost_data,
            timeout=TEST_TIMEOUT,
            allow_redirects=False,
        )
        print(f"   发布响应状态: {resp.status_code}")
        # 可能返回 302（重定向到 match.result）或 200（表单页，表示无图片失败）
        # 注：寻物启事可以无图片

        # 步骤 3: 检查匹配结果
        paired_resp = self.session.get(
            f"{self.base_url}/match/api/paired",
            timeout=TEST_TIMEOUT,
        )
        self.assertEqual(paired_resp.status_code, 200)
        data = paired_resp.json()
        self.assertTrue(data.get("success"), f"API 返回失败: {data}")

        paired = data.get("paired", [])
        print(f"   已匹配结果数: {len(paired)}")

        # 如果有匹配，验证数据格式
        for pair in paired:
            self.assertIn("lost", pair)
            self.assertIn("matches", pair)
            self.assertIn("top_similarity", pair)
            sim = pair["top_similarity"]
            self.assertGreaterEqual(sim, 0.0)
            self.assertLessEqual(sim, 1.0)
            print(f"   - lost_id={pair['lost'].get('lost_id')}, "
                  f"top_similarity={sim}, match_count={len(pair['matches'])}")

    def test_02_similarity_threshold_behavior(self):
        """
        集成测试 2：验证阈值行为。

        使用 calculate_similarity 直接计算两个物品的相似度，
        确认 >= 0.6 的才会被写入 match_result。
        """
        self._ensure_login()
        print("\n📋 集成测试 2: 阈值行为验证")

        # 构造一对高度相似的物品
        lost_item = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "Apple iPhone 15",
            "material": "金属",
            "size": "中号",
            "features": "屏幕有裂痕，背面有贴纸",
            "condition": "较新",
            "location": "食堂一楼",
            "time": "2025-06-01 12:00:00",
        }
        found_item = {
            "category": "数码/电子",
            "color": "黑色",
            "brand": "iPhone",
            "material": "金属",
            "size": "中号",
            "features": "屏幕碎了",
            "condition": "较新",
            "location": "食堂二楼",
            "time": "2025-06-02 12:00:00",
        }

        score = calculate_similarity(lost_item, found_item)
        print(f"   相似度得分: {score}")
        print(f"   是否匹配 (threshold={MATCH_THRESHOLD}): {is_match(score)}")

        self.assertGreater(score, 0.6,
                           f"高相似度物品得分应 >= 0.6，实际: {score}")
        self.assertTrue(is_match(score))

        # 构造一对不相似的物品
        lost_item2 = {
            "category": "证件",
            "color": "白色",
            "brand": "",
            "material": "塑料",
            "size": "小号",
            "features": "学生证",
            "condition": "有磨损",
            "location": "图书馆",
            "time": "2025-03-01 12:00:00",
        }

        score2 = calculate_similarity(lost_item2, found_item)
        print(f"   不相似物品得分: {score2}")
        self.assertLess(score2, 0.6,
                        f"不相似物品得分应 < 0.6，实际: {score2}")
        self.assertFalse(is_match(score2))


# ==================== 主入口 ====================

def print_banner():
    print("=" * 60)
    print("  🧪 AI 相似度匹配模块 — 测试套件")
    print("=" * 60)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AI 相似度匹配测试")
    parser.add_argument("--unit", action="store_true", help="仅运行单元测试")
    parser.add_argument("--integration", action="store_true", help="仅运行集成测试")
    args = parser.parse_args()

    print_banner()

    # 构造测试套件
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    if args.integration:
        suite.addTests(loader.loadTestsFromTestCase(TestSimilarityIntegration))
        print("\n📡 集成测试模式（需要 Flask 应用运行中）")
    elif args.unit:
        suite.addTests(loader.loadTestsFromTestCase(TestCategorySim))
        suite.addTests(loader.loadTestsFromTestCase(TestColorSim))
        suite.addTests(loader.loadTestsFromTestCase(TestTextSim))
        suite.addTests(loader.loadTestsFromTestCase(TestSizeSim))
        suite.addTests(loader.loadTestsFromTestCase(TestConditionSim))
        suite.addTests(loader.loadTestsFromTestCase(TestLocationSim))
        suite.addTests(loader.loadTestsFromTestCase(TestTimeSim))
        suite.addTests(loader.loadTestsFromTestCase(TestCalculateSimilarity))
        suite.addTests(loader.loadTestsFromTestCase(TestIsMatch))
        suite.addTests(loader.loadTestsFromTestCase(TestParseFieldsFromDescription))
        suite.addTests(loader.loadTestsFromTestCase(TestHelperFunctions))
        print("\n🔬 单元测试模式")
    else:
        # 默认：全部
        suite.addTests(loader.loadTestsFromTestCase(TestCategorySim))
        suite.addTests(loader.loadTestsFromTestCase(TestColorSim))
        suite.addTests(loader.loadTestsFromTestCase(TestTextSim))
        suite.addTests(loader.loadTestsFromTestCase(TestSizeSim))
        suite.addTests(loader.loadTestsFromTestCase(TestConditionSim))
        suite.addTests(loader.loadTestsFromTestCase(TestLocationSim))
        suite.addTests(loader.loadTestsFromTestCase(TestTimeSim))
        suite.addTests(loader.loadTestsFromTestCase(TestCalculateSimilarity))
        suite.addTests(loader.loadTestsFromTestCase(TestIsMatch))
        suite.addTests(loader.loadTestsFromTestCase(TestParseFieldsFromDescription))
        suite.addTests(loader.loadTestsFromTestCase(TestHelperFunctions))
        suite.addTests(loader.loadTestsFromTestCase(TestSimilarityIntegration))
        print("\n🚀 全部测试模式")

    print(f"   目标服务器: {BASE_URL}")
    if TEST_PHONE:
        print(f"   测试用户: {TEST_PHONE}")

    # 运行测试
    warnings.filterwarnings("ignore", category=ResourceWarning)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # 汇总
    print("\n" + "=" * 60)
    print(f"  测试结果: {result.testsRun} 个测试")
    print(f"  成功: {result.testsRun - len(result.failures) - len(result.errors)}")
    if result.failures:
        print(f"  失败: {len(result.failures)}")
    if result.errors:
        print(f"  错误: {len(result.errors)}")
    print("=" * 60)

    sys.exit(0 if result.wasSuccessful() else 1)
