"""
AI 匹配相似度计算模块 v3（板块 A 最终版）

v3 改进：
- 硬性词条门控：title≥0.4 / category≥0.5 / color≥0.4（不通过立即归零）
- 非线性校准：cal = raw^0.5（开平方拉高低分，推高高分）
- token_set_ratio：标题和描述使用 token 集合比较（比 token_sort 更鲁棒）
- 空字段跳过 + 一方缺失惩罚 ×0.3
- 新权重：title 0.25 / category 0.20 / description 0.25 / color 0.10 / ...
"""

import re
import math
from difflib import SequenceMatcher
from datetime import datetime


# ============================================================
# fuzzywuzzy 等价实现（stdlib difflib）
# ============================================================

def _fuzz_token_sort_ratio(a, b):
    """等价于 fuzzywuzzy.fuzz.token_sort_ratio / 100。

    对中文：将两个字符串拆为字符，排序后比较（对词序不敏感）。
    """
    if not a or not b:
        return 0.0
    a = str(a).strip()
    b = str(b).strip()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0

    # 字符排序（中文字符顺序无关时的鲁棒比较）
    a_sorted = ''.join(sorted(a))
    b_sorted = ''.join(sorted(b))
    sorted_score = SequenceMatcher(None, a_sorted, b_sorted).ratio()

    # 原始字符串比较
    raw_score = SequenceMatcher(None, a, b).ratio()

    # 取两者最大值（token_sort 对词序不敏感，raw 对具体匹配更敏感）
    return max(sorted_score, raw_score)


def _fuzz_partial_ratio(a, b):
    """等价于 fuzzywuzzy.fuzz.partial_ratio / 100。

    短串在长串中滑动，找最佳子串匹配。
    """
    if not a or not b:
        return 0.0
    a = str(a).strip().lower()
    b = str(b).strip().lower()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 1.0

    # 确保 short 是较短的一方
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    len_s, len_l = len(short), len(long)

    if len_s == 0 or len_l == 0:
        return 0.0

    best = 0.0
    # 滑动窗口：比较 short 与 long 的每个等长子串
    for i in range(len_l - len_s + 1):
        sub = long[i:i + len_s]
        ratio = SequenceMatcher(None, short, sub).ratio()
        if ratio > best:
            best = ratio
        if best >= 1.0:
            break

    # 同时尝试比较 short 与 long 的前缀/后缀
    best = max(best, SequenceMatcher(None, short, long[:len_s]).ratio())
    best = max(best, SequenceMatcher(None, short, long[-len_s:]).ratio())

    return best


def _fuzz_token_set_ratio(a, b):
    """等价于 fuzzywuzzy.fuzz.token_set_ratio / 100。

    将两个字符串拆为 bigram token 集合，计算交集/并集 + 排序比较。
    对中文描述中词序不同、部分重叠的场景比 token_sort 更鲁棒。
    """
    if not a or not b:
        return 0.0
    a = str(a).strip()
    b = str(b).strip()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0

    def _bigram_tokens(text):
        """提取字符 bigram 作为 token 集合 + 排序字符串。"""
        cleaned = re.sub(r'[^一-鿿\w]', '', text)
        if len(cleaned) < 2:
            return {cleaned}, cleaned
        tokens = {cleaned[i:i+2] for i in range(len(cleaned)-1)}
        return tokens, cleaned

    tokens_a, cleaned_a = _bigram_tokens(a)
    tokens_b, cleaned_b = _bigram_tokens(b)

    # token_set 逻辑：交集、差集、排序比较
    intersection = tokens_a & tokens_b
    diff_a = tokens_a - tokens_b
    diff_b = tokens_b - tokens_a

    # 排序差集并拼接
    sorted_diff_a = ''.join(sorted(''.join(sorted(d)) for d in diff_a))
    sorted_diff_b = ''.join(sorted(''.join(sorted(d)) for d in diff_b))
    sorted_inter = ''.join(sorted(''.join(sorted(d)) for d in intersection))

    # 组合：intersection + sorted(diff_a) vs intersection + sorted(diff_b)
    combined_a = sorted_inter + sorted_diff_a
    combined_b = sorted_inter + sorted_diff_b

    if combined_a and combined_b:
        token_set_score = SequenceMatcher(None, combined_a, combined_b).ratio()
    else:
        token_set_score = 0.0

    # token Jaccard 奖励
    union = tokens_a | tokens_b
    token_jaccard = len(intersection) / len(union) if union else 0.0

    # 综合：token_set 占 60%，token_jaccard 占 40%
    return token_set_score * 0.6 + token_jaccard * 0.4


# ============================================================
# 类别同义词映射表
# ============================================================
CATEGORY_SYNONYMS = {
    # 纸巾 → 生活用品
    '面巾纸': ['纸巾', '餐巾纸', '卫生纸', '手帕纸', '抽纸', '纸手帕', '生活用品'],
    '纸巾':   ['面巾纸', '餐巾纸', '卫生纸', '手帕纸', '抽纸', '纸手帕', '生活用品'],
    '餐巾纸': ['面巾纸', '纸巾', '卫生纸', '手帕纸', '生活用品'],
    '卫生纸': ['面巾纸', '纸巾', '餐巾纸', '手帕纸', '生活用品'],
    '手帕纸': ['面巾纸', '纸巾', '餐巾纸', '卫生纸', '生活用品'],
    '抽纸':   ['面巾纸', '纸巾', '生活用品'],
    '纸手帕': ['面巾纸', '纸巾', '手帕纸', '生活用品'],
    # 电子类
    '数码/电子': ['电子产品', '数码产品', '手机', '电子设备', '耳机', '充电宝', '平板', '电脑', '笔记本'],
    '电子产品': ['数码/电子', '数码产品', '手机', '电子设备'],
    '手机':     ['数码/电子', '电子产品', '移动电话', '智能手机'],
    '电子设备': ['数码/电子', '电子产品', '手机'],
    '数码产品': ['数码/电子', '电子产品'],
    '耳机':     ['数码/电子', '电子产品', '蓝牙耳机'],
    '充电宝':   ['数码/电子', '电子产品', '移动电源'],
    # 生活用品
    '生活用品': ['日用品', '日常用品', '杂物', '随身物品', '面巾纸', '纸巾'],
    '日用品':   ['生活用品', '日常用品'],
    '随身物品': ['生活用品', '日用品', '小物件'],
    # 衣物
    '衣物':   ['服装', '衣服', '外套', '上衣', '裤子', '鞋', '帽子'],
    '服装':   ['衣物', '衣服', '外套'],
    '衣服':   ['衣物', '服装', '外套'],
    # 饰品
    '饰品':   ['首饰', '配饰', '挂件'],
    '首饰':   ['饰品', '配饰', '挂件'],
    # 文具/书籍
    '文具':   ['笔', '笔记本', '书本', '课本', '教材'],
    '书本':   ['课本', '教材', '书籍', '图书', '文具'],
    '课本':   ['书本', '教材', '书籍', '图书', '文具'],
    # 钥匙
    '钥匙':   ['钥匙串', '钥匙扣', '钥匙包'],
    '钥匙串': ['钥匙', '钥匙扣'],
    '钥匙扣': ['钥匙', '钥匙串'],
    # 卡类
    '卡类':   ['银行卡', '校园卡', '学生卡', '身份证', '公交卡', '门禁卡'],
    '校园卡': ['学生卡', '卡类', '门禁卡'],
    '银行卡': ['卡类', '信用卡'],
    '身份证': ['卡类', '证件'],
    # 包类
    '包类':   ['背包', '双肩包', '手提包', '钱包', '书包', '挎包', '腰包'],
    '双肩包': ['包类', '背包', '书包'],
    '钱包':   ['包类', '卡包'],
    '书包':   ['包类', '双肩包', '背包'],
    # 水杯
    '水杯':   ['杯子', '水壶', '保温杯', '水瓶'],
    '杯子':   ['水杯', '水壶', '保温杯', '水瓶'],
    '保温杯': ['水杯', '杯子', '水壶'],
    # 雨伞
    '雨伞':   ['伞', '遮阳伞', '折叠伞'],
    '伞':     ['雨伞', '遮阳伞', '折叠伞'],
    # 眼镜
    '眼镜':   ['墨镜', '太阳镜', '近视镜', '老花镜'],
    # 运动
    '运动器材': ['运动用品', '球类', '球拍', '跳绳'],
    # 其他
    '化妆品': ['护肤品', '口红', '唇膏'],
    '药品':   ['药', '感冒药', '创可贴'],
    '零食':   ['食品', '糖果', '饼干', '巧克力'],
    '食品':   ['零食', '糖果', '饼干'],
    '乐器':   ['吉他', '尤克里里', '口琴', '笛子'],
    '玩具':   ['玩偶', '手办', '积木', '模型'],
    '工具':   ['刀具', '剪刀', '螺丝刀', '扳手'],
}


def _normalize_cat_name(cat):
    """去除数量修饰词前缀。"""
    if not cat:
        return ''
    cat = str(cat).strip()
    for prefix in ['一个', '一只', '一把', '一条', '一件', '一包', '一瓶', '一台', '一部',
                   '一张', '一本', '一支', '一颗', '一粒', '一块', '一根']:
        if cat.startswith(prefix) and len(cat) > len(prefix):
            return cat[len(prefix):]
    return cat


# ============================================================
# 颜色解析
# ============================================================
def _parse_color_set(color_str):
    if not color_str:
        return set()
    s = str(color_str).strip()
    if s.lower() in ('null', '无', '未知', 'none', ''):
        return set()
    parts = re.split(r'[、，,/|;；\s]+', s)
    return {p.strip() for p in parts if p.strip()}


# ============================================================
# 常用颜色/品牌词库（用于从描述中提取）
# ============================================================
_COMMON_COLORS = [
    '黑色', '白色', '红色', '蓝色', '绿色', '黄色', '紫色', '粉色', '橙色', '棕色',
    '灰色', '金色', '银色', '咖啡色', '米色', '卡其色', '藏青色', '深蓝', '浅蓝',
    '深红', '浅粉', '军绿', '墨绿', '天蓝', '宝蓝', '酒红', '玫红', '象牙白',
    '透明', '无色', '彩色', '花色', '条纹', '格子', '纯色',
]

_COMMON_BRANDS = [
    'Nike', 'nike', 'Adidas', 'adidas', 'Apple', 'apple', 'Samsung', 'samsung',
    'Huawei', 'huawei', '华为', 'Xiaomi', 'xiaomi', '小米', 'OPPO', 'oppo',
    'VIVO', 'vivo', 'Dell', 'Lenovo', '联想', 'HP', 'Sony', 'sony', '索尼',
    'Canon', 'Panasonic', 'Uniqlo', '优衣库', 'ZARA', 'H&M',
    '清风', '心相印', '维达', '洁柔', '得宝', 'Tempo',
    '美的', '格力', '海尔', '苏泊尔', '九阳',
    '晨光', '得力', '真彩', '白雪',
    'LV', 'Gucci', 'Prada', 'Coach', 'Chanel',
    '李宁', '安踏', '特步', '361', '匹克',
    '新百伦', 'New Balance', 'Puma', 'Under Armour',
    '名创优品', '无印良品', 'MUJI',
]


def _try_extract_from_desc(raw, key, candidates):
    """从描述中提取缺失的字段值。"""
    if key in raw and raw[key]:
        return raw[key]
    desc = raw.get('描述', '')
    if not desc:
        return ''
    for cand in candidates:
        if cand in desc:
            return cand
    return ''


# ============================================================
# 各字段相似度函数
# ============================================================

def title_similarity(t1, t2):
    """标题相似度：token_set + token_sort 取最大值 + 子串奖励。"""
    if not t1 or not t2:
        return 0.0
    t1 = str(t1).strip()
    t2 = str(t2).strip()
    if not t1 or not t2:
        return 0.0
    if t1 == t2:
        return 1.0

    # 去除修饰词重新比较
    t1n, t2n = _normalize_cat_name(t1), _normalize_cat_name(t2)

    # 综合 token_set 和 token_sort（短标题 token_set 可能无公共 bigram）
    scores = [
        _fuzz_token_set_ratio(t1, t2),
        _fuzz_token_sort_ratio(t1, t2),
    ]
    if t1n != t1 or t2n != t2:
        scores.append(_fuzz_token_set_ratio(t1n, t2n))
        scores.append(_fuzz_token_sort_ratio(t1n, t2n))

    score = max(scores)

    # 子串包含奖励
    if t1 in t2 or t2 in t1:
        score = max(score, 0.85)

    # >=2 字公共子串奖励
    shorter = t1 if len(t1) <= len(t2) else t2
    longer = t2 if len(t1) <= len(t2) else t1
    for i in range(len(shorter) - 1):
        if shorter[i:i+2] in longer:
            score = max(score, 0.6)
            break

    return min(score, 1.0)


def category_similarity(c1, c2):
    """类别匹配：精确 → 包含 → 同义词映射 → 0。"""
    if not c1 or not c2:
        return 0.0
    c1 = _normalize_cat_name(str(c1).strip())
    c2 = _normalize_cat_name(str(c2).strip())
    if not c1 or not c2:
        return 0.0

    # 精确相等
    if c1 == c2:
        return 1.0

    # 包含关系（"数码/电子" 包含于 "数码/电子产品"）
    if c1 in c2 or c2 in c1:
        return 0.9

    # 同义词表
    syn1 = CATEGORY_SYNONYMS.get(c1, [])
    if c2 in syn1:
        return 0.85
    syn2 = CATEGORY_SYNONYMS.get(c2, [])
    if c1 in syn2:
        return 0.85

    # 间接匹配（通过公共同义词）
    common = set(syn1) & set(syn2)
    if common:
        return 0.7

    # fuzzy 回退（仅当文本很接近时）
    fuzzy = SequenceMatcher(None, c1, c2).ratio()
    if fuzzy >= 0.7:
        return 0.6

    return 0.0


def description_similarity(d1, d2):
    """描述文本：token_set + token_sort 取最大值（短文本 token_sort 更鲁棒）。"""
    if not d1 or not d2:
        return 0.0
    d1 = str(d1).strip()
    d2 = str(d2).strip()
    if not d1 or not d2:
        return 0.0
    return max(_fuzz_token_set_ratio(d1, d2), _fuzz_token_sort_ratio(d1, d2))


def color_similarity(c1, c2):
    """颜色 Jaccard + 部分匹配奖励。"""
    s1 = _parse_color_set(c1)
    s2 = _parse_color_set(c2)
    if not s1 and not s2:
        return -1.0  # 哨兵：双方都无
    if not s1 or not s2:
        return 0.0
    jaccard = len(s1 & s2) / len(s1 | s2)
    if jaccard < 1.0:
        for c in s1:
            for d in s2:
                if c != d and (c in d or d in c):
                    jaccard = max(jaccard, 0.5)
    return jaccard


def brand_similarity(b1, b2):
    """品牌：partial_ratio。
    双方都无 → -1（跳过）；一方为空 → 0.0（惩罚）；双方都有 → 实际得分。
    """
    has_b1 = bool(b1 and str(b1).strip())
    has_b2 = bool(b2 and str(b2).strip())
    if not has_b1 and not has_b2:
        return -1.0  # 双方都无 → 跳过
    if not has_b1 or not has_b2:
        return 0.0   # 一方为空 → 无法比较，返回 0
    b1, b2 = str(b1).strip().lower(), str(b2).strip().lower()
    if b1 == b2:
        return 1.0
    return _fuzz_partial_ratio(b1, b2)


material_similarity = brand_similarity


def feature_similarity(f1, f2):
    """特征：partial_ratio。
    双方都无 → -1；一方为空 → 0.0；双方都有 → 实际得分。
    """
    has_f1 = bool(f1 and str(f1).strip())
    has_f2 = bool(f2 and str(f2).strip())
    if not has_f1 and not has_f2:
        return -1.0
    if not has_f1 or not has_f2:
        return 0.0
    f1, f2 = str(f1).strip()[:80], str(f2).strip()[:80]
    return _fuzz_partial_ratio(f1, f2)


# ============================================================
# 地点相似度
# ============================================================
_LANDMARKS = [
    '图书馆', '食堂', '操场', '教学楼', '宿舍', '校门', '体育馆',
    '实验室', '会议室', '教室', '走廊', '楼梯', '电梯', '洗手间',
    '篮球场', '足球场', '网球场', '游泳馆', '超市', '咖啡厅', '奶茶店',
    '一楼', '二楼', '三楼', '四楼', '五楼', '大厅', '门口', '前台',
    '行政楼', '综合楼', '实训楼', '艺术楼', '医学楼', '工学楼',
    '东区', '西区', '南区', '北区', '中区',
]


def location_similarity(loc1, loc2):
    """地点：精确 → 包含 → partial_ratio → 关键词 Jaccard。
    双方都无 → -1；一方为空 → 0.0；双方都有 → 实际得分。
    """
    has_1 = bool(loc1 and str(loc1).strip())
    has_2 = bool(loc2 and str(loc2).strip())
    if not has_1 and not has_2:
        return -1.0
    if not has_1 or not has_2:
        return 0.0

    loc1, loc2 = str(loc1).strip(), str(loc2).strip()

    if loc1 == loc2:
        return 1.0

    # 包含关系
    if loc1 in loc2 or loc2 in loc1:
        ratio = min(len(loc1), len(loc2)) / max(len(loc1), len(loc2))
        return 0.5 + 0.5 * ratio

    # partial_ratio
    partial = _fuzz_partial_ratio(loc1, loc2)

    # 关键词 Jaccard
    w1 = {lm for lm in _LANDMARKS if lm in loc1}
    w2 = {lm for lm in _LANDMARKS if lm in loc2}
    if w1 and w2:
        landmark_jac = len(w1 & w2) / len(w1 | w2)
        return max(partial, 0.3 + 0.7 * landmark_jac)

    return max(partial, 0.1) if partial > 0.3 else partial


# ============================================================
# 时间衰减
# ============================================================
def time_decay_similarity(t1, t2, half_life_hours=24):
    """时间：指数衰减 2^(-h/24)。
    双方都无 → -1；一方为空 → 0.0；双方都有 → 实际衰减分。
    """
    has_t1 = bool(t1 and str(t1).strip())
    has_t2 = bool(t2 and str(t2).strip())
    if not has_t1 and not has_t2:
        return -1.0
    if not has_t1 or not has_t2:
        return 0.0

    def _parse(s):
        if not s:
            return None
        if isinstance(s, datetime):
            return s
        s = str(s).strip()
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M',
                     '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d'):
            try:
                return datetime.strptime(s, fmt)
            except ValueError:
                continue
        return None

    dt1 = _parse(t1)
    dt2 = _parse(t2)
    if not dt1 or not dt2:
        return 0.0  # 一方无法解析 → 无法比较，不跳过但得 0 分（惩罚）

    delta_h = abs((dt1 - dt2).total_seconds()) / 3600.0
    if delta_h <= 0:
        return 1.0
    return 2.0 ** (-delta_h / half_life_hours)


# ============================================================
# 字段映射 & 权重（v2 新权重）
# ============================================================
FIELD_ALIASES = {
    'title':       ['物品名称', 'itemName', 'title', 'name'],
    'category':    ['类别', 'itemCategory', 'category'],
    'color':       ['颜色', 'colors', 'color'],
    'brand':       ['品牌/标识', '品牌', 'brand_or_text', 'brand'],
    'material':    ['材质', 'material'],
    'size':        ['尺寸', 'size_estimate', 'size'],
    'feature':     ['特征', 'unique_details', 'features'],
    'condition':   ['成色', 'condition'],
    'description': ['描述', 'itemDesc', '备注', 'note'],
    'location':    ['地点', 'location', 'lostPlace', 'foundLocation', 'last_seen_location', 'found_location'],
    'time':        ['时间', 'time', 'lostTime', 'foundTime', 'last_seen_time', 'found_time'],
}

# v3 权重（总和 1.0）
DEFAULT_WEIGHTS = {
    'title':       0.25,
    'category':    0.20,
    'description': 0.25,
    'color':       0.10,
    'brand':       0.05,
    'material':    0.05,
    'location':    0.05,
    'time':        0.05,
}
# 注：'other' 已移除——feature/condition/size 不参与加权求和，仅在硬性检查通过后
# 通过 description 间接体现。双方都缺失的字段权重按比例分配给活跃字段。

# 匹配阈值
MATCH_THRESHOLD = 0.6

# ── v3 硬性词条门控 ──
# 若双方都有值且原始相似度 < 阈值 → 立即返回 0.0
# 若一方缺失 → 跳过该硬性检查（仅记录日志）
HARD_GATES = {
    'title':    0.4,   # 标题/名称至少 40% 相似
    'category': 0.5,   # 类别（含同义词映射）至少 50%
    'color':    0.4,   # 颜色 Jaccard 至少 40%
}

# 哨兵值：表示"双方都无此字段，应跳过"
_SKIP_SENTINEL = -1.0

# 缺失惩罚系数：一方有值另一方为空时，该字段权重 × 此系数
PENALTY_COEFFICIENT = 0.3

# 相似度函数映射
SIM_FUNCTIONS = {
    'title':       title_similarity,
    'category':    category_similarity,
    'description': description_similarity,
    'color':       color_similarity,
    'brand':       brand_similarity,
    'material':    material_similarity,
    'location':    location_similarity,
    'time':        time_decay_similarity,
}


# ============================================================
# 字段提取
# ============================================================

def parse_fields_from_description(description):
    """从【key】value 文本提取字段字典。"""
    if not description:
        return {}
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
            if value and value.lower() not in ('null', 'none', ''):
                fields[key] = value
    return fields


def build_item_dict(description, location='', time='', extra_fields=None):
    """从 DB 结构化描述构建规范 item dict（含自动提取颜色/品牌）。"""
    raw = parse_fields_from_description(description)

    if extra_fields:
        for k, v in extra_fields.items():
            if v and v != 'null':
                raw[k] = str(v)

    # 从描述中提取颜色
    if not raw.get('颜色') and not raw.get('colors'):
        c = _try_extract_from_desc(raw, '颜色', _COMMON_COLORS)
        if c:
            raw['颜色'] = c
    # 从描述中提取品牌
    if not raw.get('品牌') and not raw.get('品牌/标识'):
        b = _try_extract_from_desc(raw, '品牌/标识', _COMMON_BRANDS)
        if b:
            raw['品牌/标识'] = b

    item = {}
    for canon_key, aliases in FIELD_ALIASES.items():
        value = ''
        for alias in aliases:
            if alias in raw and raw[alias]:
                value = raw[alias]
                break
        item[canon_key] = value

    # 丰富 description
    desc_parts = []
    for dk in ('描述', '特征', '备注', '物品名称'):
        v = raw.get(dk, '')
        if v:
            desc_parts.append(v)
    item['description'] = ' '.join(desc_parts) if desc_parts else (description or '')

    if location:
        item['location'] = str(location)
    if time:
        item['time'] = str(time)

    item['_raw'] = raw
    return item


# ============================================================
# 综合相似度计算（v3：硬性门控 + sqrt 校准 + token_set_ratio）
# ============================================================

def compute_match_score(item1, item2, weights=None, debug=False):
    """v3 匹配得分计算。

    流程：
    1) 计算各字段原始相似度 raw ∈ [0,1]
    2) 硬性门控：title/category/color 若双方都有值且 raw < 阈值 → 返回 0.0
    3) 非线性校准：cal = raw ** 0.5（开平方，拉高低分区，提升高分区）
    4) 加权求和：用校准分 cal × 有效权重
    5) 双方都无 → 跳过（权重重分配）；一方缺失 → 惩罚系数 0.3
    """
    if weights is None:
        weights = dict(DEFAULT_WEIGHTS)

    # ── Step 1: 计算原始相似度（4 位小数避免浮点精度）──
    raw_scores = {}
    for key, fn in SIM_FUNCTIONS.items():
        v1 = item1.get(key, '')
        v2 = item2.get(key, '')
        try:
            raw_scores[key] = round(fn(v1, v2), 4)
        except Exception:
            raw_scores[key] = 0.0

    # ── Step 2: 硬性门控 ──
    gate_results = {}
    for gate_key, gate_threshold in HARD_GATES.items():
        raw = raw_scores.get(gate_key, _SKIP_SENTINEL)
        if raw == _SKIP_SENTINEL:
            gate_results[gate_key] = ('SKIP', '-')  # 双方都无 → 跳过检查
            continue

        v1 = str(item1.get(gate_key, '')).strip()
        v2 = str(item2.get(gate_key, '')).strip()
        has_v1, has_v2 = bool(v1), bool(v2)

        if not has_v1 or not has_v2:
            gate_results[gate_key] = ('ONE_EMPTY', 'SKIP')  # 一方缺失 → 跳过检查
        elif raw + 1e-9 < gate_threshold:  # 浮点精度容差
            gate_results[gate_key] = ('FAIL', f'{raw:.4f} < {gate_threshold}')
        else:
            gate_results[gate_key] = ('PASS', f'{raw:.4f} ≥ {gate_threshold}')

    # 任一硬性检查失败 → 立即返回 0
    for gate_key, (status, _) in gate_results.items():
        if status == 'FAIL':
            if debug:
                print(f"\n[硬性门控] ❌ {gate_key} 未通过 → 总分归零")
                for gk, (gs, gd) in gate_results.items():
                    print(f"  {gk:<12} {gs:<10} {gd}")
            return 0.0

    # ── Step 3: 非线性校准 cal = raw ** 0.5 ──
    cal_scores = {}
    for key, raw in raw_scores.items():
        if raw == _SKIP_SENTINEL:
            cal_scores[key] = _SKIP_SENTINEL
        else:
            cal_scores[key] = raw ** 0.5  # sqrt

    # ── Step 4: 分类字段 & 计算有效权重 ──
    field_categories = {}
    skip_w = 0.0
    penalty_w = 0.0
    normal_w = 0.0

    for key, w in weights.items():
        raw = raw_scores.get(key, _SKIP_SENTINEL)
        if raw == _SKIP_SENTINEL:
            field_categories[key] = 'skip'
            skip_w += w
            continue

        v1 = str(item1.get(key, '')).strip()
        v2 = str(item2.get(key, '')).strip()
        has_v1, has_v2 = bool(v1), bool(v2)

        if has_v1 != has_v2:
            field_categories[key] = 'penalty'
            penalty_w += w
        else:
            field_categories[key] = 'normal'
            normal_w += w

    active_total = normal_w + penalty_w
    if active_total == 0:
        return 0.0

    effective_weights = {}
    for key, w in weights.items():
        cat = field_categories.get(key, 'skip')
        if cat == 'skip':
            effective_weights[key] = 0.0
        elif cat == 'penalty':
            base = w * PENALTY_COEFFICIENT
            bonus = skip_w * (w / active_total)
            effective_weights[key] = base + bonus
        else:  # normal
            effective_weights[key] = w + skip_w * (w / active_total)

    # ── Step 5: 加权求和 ──
    total = 0.0
    if debug:
        print(f"\n[相似度明细 v3]  (校准=sqrt(raw), PENALTY={PENALTY_COEFFICIENT})")
        print(f"  {'字段':<12} {'原始值1':<20} {'原始值2':<20} {'原始分':>6} {'校准分':>6} {'权重':>6} {'状态':<12} {'贡献':>8}")
        print(f"  {'─'*100}")
        # 硬性门控状态
        print(f"  [硬性门控]", end='')
        for gk, (gs, gd) in gate_results.items():
            icon = {'PASS': '✅', 'SKIP': '⏭️', 'ONE_EMPTY': '⏭️', 'FAIL': '❌'}.get(gs, '')
            print(f" {gk}={gd} {icon}", end='')
        print()

    for key in weights:
        raw = raw_scores.get(key, _SKIP_SENTINEL)
        cat = field_categories.get(key, 'skip')

        if cat == 'skip':
            if debug:
                print(f"  {key:<12} {'(双方均无)':<20} {'(双方均无)':<20} {'--':>6} {'--':>6} {'--':>6} {'SKIP':<12} {'--':>8}")
            continue

        cal = cal_scores.get(key, 0.0)
        ew = effective_weights.get(key, 0.0)
        contrib = cal * ew
        total += contrib

        if debug:
            v1_str = str(item1.get(key, ''))[:20]
            v2_str = str(item2.get(key, ''))[:20]
            status = 'NORMAL' if cat == 'normal' else f'PENALTY×{PENALTY_COEFFICIENT}'
            print(f"  {key:<12} {v1_str:<20} {v2_str:<20} {raw:>6.4f} {cal:>6.4f} ×{ew:>5.3f} {status:<12} ={contrib:>8.4f}")

    total = round(min(total, 1.0), 4)

    if debug:
        print(f"  {'─'*100}")
        parts = []
        if skip_w > 0:
            parts.append(f"跳过{skip_w:.2f}")
        if penalty_w > 0:
            parts.append(f"惩罚{penalty_w:.2f}×{PENALTY_COEFFICIENT}={penalty_w*PENALTY_COEFFICIENT:.2f}")
        suffix = f"  ({', '.join(parts)})" if parts else ""
        print(f"  {'TOTAL':<12} {'':<20} {'':<20} {'':>6} {'':>6} {'':>6} {'':<12} {total:>8.4f}{suffix}")

    return total


# ============================================================
# 兼容旧调用
# ============================================================

def calculate_similarity(lost, found, weights=None):
    """兼容旧 API。"""
    def _to_item(obj):
        return {
            'title': str(obj.get('title', obj.get('name', ''))),
            'category': str(obj.get('category', '')),
            'description': str(obj.get('features', obj.get('description', ''))),
            'color': str(obj.get('color', '')),
            'brand': str(obj.get('brand', '')),
            'material': str(obj.get('material', '')),
            'size': str(obj.get('size', '')),
            'feature': str(obj.get('features', obj.get('description', ''))),
            'condition': str(obj.get('condition', '')),
            'location': str(obj.get('location', '')),
            'time': str(obj.get('time', '')),
        }
    return compute_match_score(_to_item(lost), _to_item(found), weights=weights)


def is_match(score, threshold=None):
    if threshold is None:
        threshold = MATCH_THRESHOLD
    return score >= threshold
