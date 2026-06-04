import json
import os
import random
import re
from utils.embedding_utils import embedding_client
from utils.llm_client import get_vision_client


class AITool:
    """AI 图片识别工具类 —— 封装视觉模型调用"""

    DEFAULT_PROMPT = (
        "请用中文简要描述这张照片中的物品，包括物品类别、颜色、品牌、材质、"
        "特征和状况。如果无法识别，请说明原因。限制在100字以内。"
    )

    STRUCTURED_PROMPT = (
        "请严格按以下 JSON 格式输出这张失物照片的分析结果，不要包含任何额外解释或标记：\n"
        "{\n"
        '  "category": "物品类别（中文）",\n'
        '  "colors": ["主色1", "主色2"],\n'
        '  "brand_or_text": "可见的品牌、Logo或文字，若无则填 null",\n'
        '  "material": "材质",\n'
        '  "size_estimate": "尺寸估计",\n'
        '  "unique_details": "特殊标识、划痕、贴纸等细节",\n'
        '  "condition": "全新/轻度使用/明显磨损/破损",\n'
        '  "summary": "一句话总结，包含类别、颜色和最独特细节"\n'
        "}\n"
        "如果某项信息无法从图片中识别，对应字段值填写 null。确保输出是合法的 JSON。"
    )

    REFINEMENT_PROMPT = (
        "这是之前对同一失物拍摄的其他角度的分析结果：\n"
        "{previous_result}\n\n"
        "请结合上面的已有信息和下面这张新角度的照片，给出更新后的综合分析。"
        "仍然严格按照之前的 JSON 格式输出，修正/补充/细化各字段。"
    )

    GOODS_STRUCTURED_PROMPT = (
        "请严格按以下 JSON 格式输出这张二手商品照片的分析结果，不要包含任何额外解释或标记：\n"
        "{\n"
        '  "is_goods": true,\n'
        '  "category": "电子产品/图书教材/生活用品/服饰鞋包/运动户外/数码配件/家具家电/其他",\n'
        '  "brand": "品牌名称，若无则填 null",\n'
        '  "condition_grade": "全新/9成新/8成新/7成新/6成新及以下/无法判断",\n'
        '  "colors": ["颜色1", "颜色2"],\n'
        '  "keywords": ["关键词1", "关键词2", "关键词3"],\n'
        '  "ai_summary": "50字内卖点描述"\n'
        "}\n"
        "规则：\n"
        "- is_goods: 照片中是否为可出售的二手实体物品？自拍、风景、宠物、食物、截图、文档、"
        "表情包、纯文字等明显不是二手商品的，填 false；否则填 true\n"
        "- category 必须从上述枚举中选择最匹配的一项\n"
        "- keywords 至少3个，用于搜索匹配\n"
        "- ai_summary 简洁描述商品核心卖点（品牌型号、成色、特色功能等），50字以内\n"
        "- 若某项无法识别，填 null（colors填空数组，keywords至少填3个推测词）\n"
        "确保输出是合法的 JSON。"
    )

    GOODS_REFINEMENT_PROMPT = (
        "这是之前对同一商品拍摄的其他角度的分析结果：\n"
        "{previous_result}\n\n"
        "请结合上面的已有信息和下面这张新角度的照片，给出更新后的综合分析。"
        "仍然严格按照之前的 JSON 格式输出，修正/补充/细化各字段。"
    )

    @staticmethod
    def _is_testing():
        """判断是否处于测试模式（通过环境变量 TESTING=1 开启）"""
        return os.environ.get("TESTING") == "1"

    @staticmethod
    def _get_llm():
        """延迟加载视觉模型客户端"""
        return get_vision_client()

    # ---------- JSON 解析 ----------

    @staticmethod
    def _parse_json_response(text):
        """从 AI 返回文本中提取 JSON 对象"""
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        match = re.search(r'```(?:json)?\s*\n?([\s\S]*?)```', text)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        match = re.search(r'\{[\s\S]*\}', text)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        return None

    # ---------- 通用图片分析 ----------

    @staticmethod
    def analyze_image(image_path, llm=None):
        """分析单张图片，返回 AI 生成的描述文本"""
        if llm is None:
            llm = AITool._get_llm()
        try:
            response = llm.image_resp(str(image_path), prompt=AITool.DEFAULT_PROMPT)
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"AI 图片分析失败 ({image_path}): {e}")
            return ""

    @staticmethod
    def analyze_images(image_paths, llm=None):
        """分析多张图片，返回综合描述"""
        if not image_paths:
            return ""
        if llm is None:
            llm = AITool._get_llm()

        descriptions = []
        for path in image_paths:
            desc = AITool.analyze_image(path, llm)
            if desc:
                descriptions.append(desc)

        if not descriptions:
            return ""
        if len(descriptions) == 1:
            return descriptions[0]

        combined = "；".join(descriptions)
        if len(combined) > 500:
            combined = combined[:500] + "..."
        return combined

    # ---------- 失物结构分析 ----------

    @staticmethod
    def analyze_image_structured(image_path, llm=None):
        """分析单张图片，返回结构化的 JSON 字典"""
        if llm is None:
            llm = AITool._get_llm()
        try:
            response = llm.image_resp(str(image_path), prompt=AITool.STRUCTURED_PROMPT)
            content = response.choices[0].message.content.strip()
            return AITool._parse_json_response(content)
        except Exception as e:
            print(f"AI 结构化分析失败 ({image_path}): {e}")
            return None

    @staticmethod
    def analyze_images_structured(image_paths, llm=None):
        """逐张分析多张图片并迭代优化，返回最终的结构化 JSON 字典"""
        if not image_paths:
            return None
        if llm is None:
            llm = AITool._get_llm()

        result = None
        for i, path in enumerate(image_paths):
            if i == 0:
                result = AITool.analyze_image_structured(path, llm)
            else:
                prev_json = json.dumps(result, ensure_ascii=False, indent=2) if result else "无"
                refinement_prompt = AITool.REFINEMENT_PROMPT.replace("{previous_result}", prev_json)
                try:
                    response = llm.image_resp(str(path), prompt=refinement_prompt)
                    content = response.choices[0].message.content.strip()
                    refined = AITool._parse_json_response(content)
                    if refined:
                        result = refined
                except Exception as e:
                    print(f"AI 迭代优化失败 ({path}): {e}")
            if result:
                print(f"AI 分析第 {i+1}/{len(image_paths)} 张: {result.get('category', '未知')}")
        return result

    # ---------- 二手商品分析 ----------

    @staticmethod
    def analyze_goods_image(image_path, llm=None):
        """分析单张二手商品图片，返回结构化 dict"""
        if llm is None:
            llm = AITool._get_llm()
        try:
            response = llm.image_resp(str(image_path), prompt=AITool.GOODS_STRUCTURED_PROMPT)
            content = response.choices[0].message.content.strip()
            return AITool._parse_json_response(content)
        except Exception as e:
            print(f"商品 AI 分析失败 ({image_path}): {e}")
            return None

    @staticmethod
    def analyze_goods_images_structured(image_paths, llm=None):
        """多张商品图片迭代优化分析，返回最终结构化 dict（支持测试模式）"""
        if AITool._is_testing():
            # 测试模式：返回模拟的商品结构化数据
            categories = ["电子产品", "图书教材", "生活用品", "服饰鞋包", "运动户外"]
            brands = ["Apple", "小米", "华为", "无品牌", "Nike", "Adidas"]
            conditions = ["全新", "9成新", "8成新", "7成新"]
            colors = [["黑色"], ["白色"], ["红色"], ["蓝色"], ["黑", "红"]]
            keywords = [["耐用", "实惠", "好用"], ["经典", "畅销", "正品"]]
            return {
                "is_goods": True,
                "category": random.choice(categories),
                "brand": random.choice(brands),
                "condition_grade": random.choice(conditions),
                "colors": random.choice(colors),
                "keywords": random.choice(keywords),
                "ai_summary": f"测试商品，{random.choice(categories)}，成色{random.choice(conditions)}"
            }

        if not image_paths:
            return None
        if llm is None:
            llm = AITool._get_llm()

        result = None
        for i, path in enumerate(image_paths):
            if i == 0:
                result = AITool.analyze_goods_image(path, llm)
            else:
                prev_json = json.dumps(result, ensure_ascii=False, indent=2) if result else "无"
                refinement_prompt = AITool.GOODS_REFINEMENT_PROMPT.replace("{previous_result}", prev_json)
                try:
                    response = llm.image_resp(str(path), prompt=refinement_prompt)
                    content = response.choices[0].message.content.strip()
                    refined = AITool._parse_json_response(content)
                    if refined:
                        result = refined
                except Exception as e:
                    print(f"商品 AI 迭代优化失败 ({path}): {e}")
            if result:
                print(f"商品 AI 分析第 {i+1}/{len(image_paths)} 张: {result.get('category', '未知')}")
        return result

    # ---------- Embedding ----------

    @staticmethod
    def generate_embedding(goods_text):
        """使用 DeepSeek Embedding API 生成文本向量，测试模式下返回随机向量"""
        if AITool._is_testing():
            # 测试模式：返回随机 128 维向量（范围 -1 到 1）
            return [random.uniform(-1, 1) for _ in range(128)]
        return embedding_client.embed(goods_text)
