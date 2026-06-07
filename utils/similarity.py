"""
AI 匹配相似度计算模块

提供各字段相似度函数和综合相似度计算。

字段权重设计（来源: match_service / Both_find_and_lost 原始权重）：
  类别 (category)  : 0.25
  颜色 (color)     : 0.20
  品牌 (brand)     : 0.20
  材质 (material)  : 0.10
  特征 (features)  : 0.10
  尺寸 (size)      : 0.05
  成色 (condition) : 0.05
  地点 (location)  : 0.03  (加分项，仅当双方都有地点信息)
  时间 (time)      : 0.02  (加分项，仅当双方都有时间信息)

匹配阈值: 0.6
"""

import re
import math
from datetime import datetime, timedelta


# ==================== 配置 ====================

# 字段权重（核心属性合计 1.0，地点和时间作为加分项）
DEFAULT_WEIGHTS = {
    "category": 0.25,
    "color": 0.20,
    "brand": 0.20,
    "material": 0.10,
    "features": 0.10,
    "size": 0.05,
    "condition": 0.05,
    "location": 0.03,
    "time": 0.02,
}

# 匹配阈值（总分 >= 此值视为匹配成功）
MATCH_THRESHOLD = 0.6

# 地点距离阈值（米），超过此距离 location_sim 衰减为 0
MAX_LOCATION_DISTANCE_M = 5000.0

# 时间相似度半衰期（小时）
TIME_HALF_LIFE_HOURS = 24.0

# 尺寸等级映射（小 → 大）
SIZE_ORDER = {
    "超小号": 0, "特小号": 0, "极小": 0,
    "小号": 1, "小": 1, "S": 1,
    "中号": 2, "中": 2, "M": 2,
    "大号": 3, "大": 3, "L": 3,
    "加大号": 4, "特大号": 4, "XL": 4, "XXL": 5,
}

# 成色等级映射（新 → 旧）
CONDITION_ORDER = {
    "全新": 0, "几乎全新": 1, "较新": 2, "九成新": 2,
    "八成新": 3, "七成新": 4, "有磨损": 5, "有使用痕迹": 5,
    "较旧": 6, "很旧": 7, "破损": 8,
}


# ==================== 工具函数 ====================

def _safe_str(value):
    """将任意值安全转为字符串，None/空返回空字符串。"""
    if value is None:
        return ""
    return str(value).strip()


def _parse_colors(color_str):
    """
    解析颜色字符串为小写颜色集合。
    支持顿号、逗号、分号、空格分隔。
    """
    if not color_str:
        return set()
    text = _safe_str(color_str)
    # 按常见分隔符拆分
    parts = re.split(r'[、，,;；\s]+', text)
    return {p.strip().lower() for p in parts if p.strip()}


# ==================== 1. 类别相似度 ====================

def category_sim(cat1, cat2):
    """
    类别相似度：完全相同 = 1.0，否则 0.0。

    类别为固定值（证件/数码电子/书籍文具/服饰箱包/生活用品/运动器材/其他），
    不做模糊匹配。
    """
    c1 = _safe_str(cat1)
    c2 = _safe_str(cat2)
    if not c1 or not c2:
        return 0.0
    return 1.0 if c1 == c2 else 0.0


# ==================== 2. 颜色相似度 ====================

def color_sim(colors1, colors2):
    """
    颜色相似度：Jaccard 系数（交集 / 并集）。

    多个颜色按顿号/逗号分隔，有任意重叠即得分。
    例如 "黑色、红色" vs "黑色、蓝色" → 交集 {黑}, 并集 {黑,红,蓝} → 1/3 ≈ 0.33
    """
    set1 = _parse_colors(colors1) if isinstance(colors1, str) else set(colors1 or [])
    set2 = _parse_colors(colors2) if isinstance(colors2, str) else set(colors2 or [])
    if not set1 or not set2:
        return 0.0
    intersection = set1 & set2
    union = set1 | set2
    return len(intersection) / len(union) if union else 0.0


# ==================== 3. 文本相似度（通用，用于品牌/材质/特征） ====================

def _char_bigrams(text):
    """生成字符级二元组分集合（用于 Jaccard 相似度）。"""
    if not text:
        return set()
    cleaned = re.sub(r'[^一-鿿\w]', '', str(text))
    if len(cleaned) < 2:
        return {cleaned} if cleaned else set()
    return {cleaned[i:i + 2] for i in range(len(cleaned) - 1)}


def text_sim(t1, t2):
    """
    通用文本相似度：基于字符二元组 Jaccard 系数。

    适用于品牌、材质、特征等短文本字段。
    """
    s1 = _safe_str(t1)
    s2 = _safe_str(t2)
    if not s1 or not s2:
        return 0.0
    b1 = _char_bigrams(s1)
    b2 = _char_bigrams(s2)
    if not b1 or not b2:
        # 回退：逐字比较
        if s1 == s2:
            return 1.0
        return 0.0
    intersection = b1 & b2
    union = b1 | b2
    return len(intersection) / len(union) if union else 0.0


# ==================== 4. 尺寸相似度 ====================

def size_sim(size1, size2):
    """
    尺寸相似度：基于尺寸等级顺序的近似匹配。

    完全相同 = 1.0
    相差 1 级 = 0.7
    相差 2 级 = 0.3
    相差 >= 3 级 = 0.0
    """
    s1 = _safe_str(size1)
    s2 = _safe_str(size2)
    if not s1 or not s2:
        return 0.0

    # 尝试映射到等级
    level1 = SIZE_ORDER.get(s1)
    level2 = SIZE_ORDER.get(s2)

    if level1 is not None and level2 is not None:
        diff = abs(level1 - level2)
        if diff == 0:
            return 1.0
        elif diff == 1:
            return 0.7
        elif diff == 2:
            return 0.3
        else:
            return 0.0

    # 无法映射到等级时，回退到文本相似
    return text_sim(s1, s2)


# ==================== 5. 成色相似度 ====================

def condition_sim(cond1, cond2):
    """
    成色相似度：基于成色等级顺序的近似匹配（同尺寸逻辑）。

    完全相同 = 1.0
    相差 1 级 = 0.7
    相差 2 级 = 0.3
    相差 >= 3 级 = 0.0
    """
    c1 = _safe_str(cond1)
    c2 = _safe_str(cond2)
    if not c1 or not c2:
        return 0.0

    level1 = CONDITION_ORDER.get(c1)
    level2 = CONDITION_ORDER.get(c2)

    if level1 is not None and level2 is not None:
        diff = abs(level1 - level2)
        if diff == 0:
            return 1.0
        elif diff == 1:
            return 0.7
        elif diff == 2:
            return 0.3
        else:
            return 0.0

    # 回退到文本相似
    return text_sim(c1, c2)


# ==================== 6. 地点相似度 ====================

def _haversine_distance(lat1, lng1, lat2, lng2):
    """
    Haversine 公式计算两点间的球面距离（米）。
    """
    R = 6371000.0  # 地球半径（米）
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def location_sim(loc1, loc2):
    """
    地点相似度。

    优先判断是否为地理坐标（dict 格式 {lat, lng} 或逗号分隔的 "lat,lng"）：
      - 如果双方都是坐标，使用 Haversine 距离 + 线性衰减计算相似度
      - 否则使用文本相似度（bigram Jaccard）

    距离线性衰减：0 米 → 1.0, MAX_LOCATION_DISTANCE_M 米 → 0.0
    """
    coord1 = _extract_coords(loc1)
    coord2 = _extract_coords(loc2)

    if coord1 and coord2:
        lat1, lng1 = coord1
        lat2, lng2 = coord2
        dist = _haversine_distance(lat1, lng1, lat2, lng2)
        if dist <= 0:
            return 1.0
        sim = 1.0 - (dist / MAX_LOCATION_DISTANCE_M)
        return max(0.0, min(1.0, sim))

    # 非坐标 → 文本相似度
    s1 = _safe_str(loc1) if not isinstance(loc1, dict) else ""
    s2 = _safe_str(loc2) if not isinstance(loc2, dict) else ""
    if not s1 or not s2:
        return 0.0
    return text_sim(s1, s2)


def _extract_coords(location):
    """
    从地点字段提取 (lat, lng) 元组，失败返回 None。

    支持格式：
      - dict: {"lat": 39.9, "lng": 116.4}
      - str:  "39.9,116.4"
    """
    if isinstance(location, dict):
        try:
            lat = float(location.get("lat", location.get("latitude", None)))
            lng = float(location.get("lng", location.get("lon", location.get("longitude", None))))
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return (lat, lng)
        except (ValueError, TypeError):
            pass

    if isinstance(location, str):
        parts = location.strip().split(",")
        if len(parts) == 2:
            try:
                lat = float(parts[0].strip())
                lng = float(parts[1].strip())
                if -90 <= lat <= 90 and -180 <= lng <= 180:
                    return (lat, lng)
            except (ValueError, TypeError):
                pass

    return None


# ==================== 7. 时间相似度 ====================

def time_sim(t1, t2):
    """
    时间相似度：基于时间差的指数衰减。

    使用半衰期公式：sim = 2^(-|delta| / half_life)
      - 时间差 0 小时 → 1.0
      - 时间差 24 小时（半衰期） → 0.5
      - 时间差 72 小时 → ~0.125
    """
    dt1 = _parse_datetime(t1)
    dt2 = _parse_datetime(t2)
    if dt1 is None or dt2 is None:
        return 0.0

    delta_hours = abs((dt1 - dt2).total_seconds()) / 3600.0
    if delta_hours <= 0:
        return 1.0
    sim = 2.0 ** (-delta_hours / TIME_HALF_LIFE_HOURS)
    return max(0.0, min(1.0, sim))


def _parse_datetime(value):
    """尝试将多种格式的时间值解析为 datetime 对象，失败返回 None。"""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value

    s = str(value).strip()
    if not s:
        return None

    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


# ==================== 综合相似度 ====================

def calculate_similarity(lost, found, weights=None):
    """
    计算一条寻物启事和一条招领启事的综合相似度。

    Args:
        lost: dict，寻物物品对象，包含字段:
            category, color, brand, material, size, features, condition, location, time
            所有字段可能为 None。
        found: dict，招领物品对象，字段同上。
        weights: dict，可选的自定义权重字典（key 同 DEFAULT_WEIGHTS）。

    Returns:
        float: 0.0 ~ 1.0 的综合相似度得分。
    """
    if weights is None:
        weights = DEFAULT_WEIGHTS

    # 安全获取字段值
    def _get(obj, key):
        if not isinstance(obj, dict):
            return None
        return obj.get(key)

    total = 0.0
    details = {}

    # ── 核心属性（权重合计 1.0） ──
    # 1. 类别
    cat_s = category_sim(_get(lost, "category"), _get(found, "category"))
    total += cat_s * weights.get("category", 0.25)
    details["category"] = round(cat_s, 4)

    # 2. 颜色
    col_s = color_sim(_get(lost, "color"), _get(found, "color"))
    total += col_s * weights.get("color", 0.20)
    details["color"] = round(col_s, 4)

    # 3. 品牌
    brand_s = text_sim(_get(lost, "brand"), _get(found, "brand"))
    total += brand_s * weights.get("brand", 0.20)
    details["brand"] = round(brand_s, 4)

    # 4. 材质
    mat_s = text_sim(_get(lost, "material"), _get(found, "material"))
    total += mat_s * weights.get("material", 0.10)
    details["material"] = round(mat_s, 4)

    # 5. 特征
    feat_s = text_sim(_get(lost, "features"), _get(found, "features"))
    total += feat_s * weights.get("features", 0.10)
    details["features"] = round(feat_s, 4)

    # 6. 尺寸
    size_s = size_sim(_get(lost, "size"), _get(found, "size"))
    total += size_s * weights.get("size", 0.05)
    details["size"] = round(size_s, 4)

    # 7. 成色
    cond_s = condition_sim(_get(lost, "condition"), _get(found, "condition"))
    total += cond_s * weights.get("condition", 0.05)
    details["condition"] = round(cond_s, 4)

    # ── 加分项（地点 + 时间） ──
    loc_s = location_sim(_get(lost, "location"), _get(found, "location"))
    total += loc_s * weights.get("location", 0.03)
    details["location"] = round(loc_s, 4)

    time_s = time_sim(_get(lost, "time"), _get(found, "time"))
    total += time_s * weights.get("time", 0.02)
    details["time"] = round(time_s, 4)

    # 限制在 [0, 1] 范围内
    total = max(0.0, min(1.0, total))

    return round(total, 4)


def is_match(score, threshold=None):
    """
    判断相似度得分是否达到匹配阈值。

    Args:
        score: 相似度得分 (0~1)
        threshold: 自定义阈值，默认 MATCH_THRESHOLD (0.6)

    Returns:
        bool
    """
    if threshold is None:
        threshold = MATCH_THRESHOLD
    return score >= threshold


def parse_fields_from_description(description):
    """
    从结构化描述文本中提取字段字典。

    输入格式：【类别】数码/电子；【颜色】黑色；【品牌/标识】Nike；...

    Returns:
        dict，如 {'category': '数码/电子', 'color': '黑色', 'brand': 'Nike'}
    """
    if not description:
        return {}

    # 字段名映射：【描述中的中文键】 → 统一字段名
    KEY_MAP = {
        "类别": "category",
        "颜色": "color",
        "品牌": "brand",
        "品牌/标识": "brand",
        "材质": "material",
        "材料": "material",
        "尺寸": "size",
        "大小": "size",
        "特征": "features",
        "描述": "features",
        "备注": "features",
        "成色": "condition",
        "新旧程度": "condition",
        "地点": "location",
        "位置": "location",
        "时间": "time",
    }

    fields = {}
    segments = re.split(r'[；;]', str(description))
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        m = re.match(r'【(.+?)】\s*(.+)', seg)
        if m:
            key = m.group(1).strip()
            value = m.group(2).strip()
            if value and value != 'null':
                unified_key = KEY_MAP.get(key, key)
                fields[unified_key] = value

    return fields


def build_item_from_db_record(row, item_type):
    """
    从数据库查询结果行构建用于相似度计算的标准物品 dict。

    Args:
        row: 数据库查询行（dict-like 或 tuple）
        item_type: 'lost' 或 'found'

    Returns:
        dict with keys: id, type, category, color, brand, material,
                        size, features, condition, location, time
    """
    parsed = parse_fields_from_description(
        row.get('description', '') if hasattr(row, 'get') else ''
    )

    if item_type == 'lost':
        return {
            "id": row.get('lost_id', 0) if hasattr(row, 'get') else 0,
            "type": "lost",
            "category": parsed.get("category", ""),
            "color": parsed.get("color", ""),
            "brand": parsed.get("brand", ""),
            "material": parsed.get("material", ""),
            "size": parsed.get("size", ""),
            "features": parsed.get("features", ""),
            "condition": parsed.get("condition", ""),
            "location": parsed.get("location") or (
                row.get('last_seen_location', '') if hasattr(row, 'get') else ''
            ),
            "time": parsed.get("time") or (
                str(row.get('last_seen_time', '')) if hasattr(row, 'get') else ''
            ),
        }
    else:
        return {
            "id": row.get('found_id', 0) if hasattr(row, 'get') else 0,
            "type": "found",
            "category": parsed.get("category", ""),
            "color": parsed.get("color", ""),
            "brand": parsed.get("brand", ""),
            "material": parsed.get("material", ""),
            "size": parsed.get("size", ""),
            "features": parsed.get("features", ""),
            "condition": parsed.get("condition", ""),
            "location": parsed.get("location") or (
                row.get('found_location', '') if hasattr(row, 'get') else ''
            ),
            "time": parsed.get("time") or (
                str(row.get('found_time', '')) if hasattr(row, 'get') else ''
            ),
        }
