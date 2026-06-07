"""
物品描述规范化模块

将用户填写的寻物/招领信息拼接为统一的规范化文本，
用于 AI 匹配时的相似度计算（不修改用户看到的内容，不存储到数据库）。

设计原则：
- 寻物和招领使用对称模板，确保文本语义可比性
- 缺失字段填"无"，保证模板结构完整
- 对自由文本做基本清理（替换换行为空格、去除多余空白）
"""

import re


def _clean_text(text):
    """清理文本：替换换行为空格，合并多余空白，去除首尾空格。"""
    if not text:
        return ''
    return re.sub(r'\s+', ' ', str(text).strip())


def _or_default(value, default='无'):
    """如果值为空，返回默认值。"""
    cleaned = _clean_text(value)
    return cleaned if cleaned else default


def normalize_lost_item(title='', category='', description='', color='',
                        brand='', location='', lost_time=''):
    """生成寻物启事规范化文本。

    模板：
    【寻物】物品名称：{title}。品类：{category}。特征描述：{description}。
    颜色：{color}。品牌：{brand}。丢失地点：{location}。丢失时间：{lost_time}。

    Args:
        title: 物品名称
        category: 品类
        description: 用户填写的自由特征描述
        color: 颜色
        brand: 品牌/标识
        location: 丢失地点
        lost_time: 丢失时间

    Returns:
        规范化文本字符串
    """
    parts = [
        f"物品名称：{_or_default(title)}",
        f"品类：{_or_default(category)}",
        f"特征描述：{_or_default(description)}",
        f"颜色：{_or_default(color)}",
        f"品牌：{_or_default(brand)}",
        f"丢失地点：{_or_default(location)}",
        f"丢失时间：{_or_default(lost_time)}",
    ]
    return "【寻物】" + "。".join(parts) + "。"


def normalize_found_item(title='', category='', description='', color='',
                         brand='', location='', found_time=''):
    """生成招领启事规范化文本。

    模板：
    【招领】物品名称：{title}。品类：{category}。特征描述：{description}。
    颜色：{color}。品牌：{brand}。拾到地点：{location}。拾到时间：{found_time}。

    Args:
        title: 物品名称
        category: 品类
        description: 用户填写的自由特征描述
        color: 颜色
        brand: 品牌/标识
        location: 拾到地点
        found_time: 拾到时间

    Returns:
        规范化文本字符串
    """
    parts = [
        f"物品名称：{_or_default(title)}",
        f"品类：{_or_default(category)}",
        f"特征描述：{_or_default(description)}",
        f"颜色：{_or_default(color)}",
        f"品牌：{_or_default(brand)}",
        f"拾到地点：{_or_default(location)}",
        f"拾到时间：{_or_default(found_time)}",
    ]
    return "【招领】" + "。".join(parts) + "。"


def _parse_structured_desc(description):
    """从结构化描述文本中提取字段字典。

    支持格式：【字段名】值；【字段名】值
    分隔符：；（中文分号）或 ;（英文分号）

    Args:
        description: 结构化描述文本

    Returns:
        dict，如 {'类别': '数码/电子', '颜色': '黑色'}
    """
    fields = {}
    if not description:
        return fields

    # 按字段分隔符（；或;）拆分各段
    segments = re.split(r'[；;]', str(description))
    for seg in segments:
        seg = seg.strip()
        if not seg:
            continue
        # 匹配 【key】value 格式
        m = re.match(r'【(.+?)】\s*(.+)', seg)
        if m:
            key = m.group(1).strip()
            value = m.group(2).strip()
            if value and value != 'null':
                fields[key] = value

    return fields


def normalize_from_db_desc(description, item_type, location='', time=''):
    """从数据库已有的结构化描述文本反向解析并生成规范化文本。

    用于匹配时从数据库记录动态生成规范化文本（避免修改表结构存储）。

    Args:
        description: 数据库中存储的结构化描述文本
        item_type: 'lost' 或 'found'
        location: 地点（lost: last_seen_location, found: found_location）
        time: 时间（lost: last_seen_time, found: found_time）

    Returns:
        规范化文本字符串
    """
    fields = _parse_structured_desc(description)

    title = fields.get('物品名称', '')
    category = fields.get('类别', '')
    color = fields.get('颜色', '')
    brand = fields.get('品牌/标识', '')

    # 特征描述：优先取【描述】或【特征】，其次取【备注】，都没有则用原始描述的前100字
    desc = (fields.get('描述', '') or
            fields.get('特征', '') or
            fields.get('备注', '') or
            fields.get('物品名称', ''))

    # 如果没有从结构化字段中提取到任何内容，将原始描述作为特征描述
    if not any([title, category, color, brand, desc]):
        desc = _clean_text(description) if description else ''

    if item_type == 'lost':
        return normalize_lost_item(
            title=title,
            category=category,
            description=desc,
            color=color,
            brand=brand,
            location=location,
            lost_time=time,
        )
    else:
        return normalize_found_item(
            title=title,
            category=category,
            description=desc,
            color=color,
            brand=brand,
            location=location,
            found_time=time,
        )
