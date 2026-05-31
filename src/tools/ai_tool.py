import json
import os
import re
import sys
from pathlib import Path

_ai_src = Path(__file__).resolve().parent.parent.parent / "AI" / "src"
if str(_ai_src) not in sys.path:
    sys.path.insert(0, str(_ai_src))

# DeepSeek 单例
_deepseek_instance = None
_deepseek_initialized = False


class AITool:
    """AI 图片识别工具类 —— 封装 AI/src 的视觉模型调用"""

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

    # ---------- 二手商品专用提示词 ----------

    GOODS_STRUCTURED_PROMPT = (
        "请严格按以下 JSON 格式输出这张二手商品照片的分析结果，不要包含任何额外解释或标记：\n"
        "{\n"
        '  "category": "电子产品/图书教材/生活用品/服饰鞋包/运动户外/数码配件/家具家电/其他",\n'
        '  "brand": "品牌名称，若无则填 null",\n'
        '  "condition_grade": "全新/9成新/8成新/7成新/6成新及以下/无法判断",\n'
        '  "colors": ["颜色1", "颜色2"],\n'
        '  "keywords": ["关键词1", "关键词2", "关键词3"],\n'
        '  "ai_summary": "50字内卖点描述"\n'
        "}\n"
        "规则：\n"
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

    GOODS_EMBEDDING_PROMPT = (
        "请将以下二手商品信息转换为一个128维的浮点数向量（embedding），"
        "每个维度的值在 -1 到 1 之间。向量应能反映商品的类别、品牌、成色、颜色和关键词等语义特征，"
        "使得相似商品的向量余弦相似度更高。\n\n"
        "商品信息：\n"
        "{goods_text}\n\n"
        "请严格按 JSON 数组格式输出 128 个浮点数，不要包含任何额外解释或标记。"
        "示例格式: [0.12, -0.34, 0.56, ...]"
    )

    @staticmethod
    def _get_llm():
        """延迟加载 LLM 实例，避免模块导入时连接 API"""
        from LLM_CLASS import current_llm
        return current_llm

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

    @staticmethod
    def _parse_json_response(text):
        """从 AI 返回文本中提取 JSON 对象"""
        if not text:
            return None
        # 尝试直接解析
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # 尝试提取 ```json ... ``` 代码块
        match = re.search(r'```(?:json)?\s*\n?([\s\S]*?)```', text)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                pass
        # 尝试提取 { ... } 最外层
        match = re.search(r'\{[\s\S]*\}', text)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        return None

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
        """逐张分析多张图片并迭代优化，返回最终的结构化 JSON 字典

        流程：
        1. 第一张图片 → 结构化分析
        2. 后续图片 → 携带前一轮结果作为上下文，逐步修正/补充
        3. 返回最后一轮的优化结果
        """
        if not image_paths:
            return None
        if llm is None:
            llm = AITool._get_llm()

        result = None
        for i, path in enumerate(image_paths):
            if i == 0:
                result = AITool.analyze_image_structured(path, llm)
            else:
                # 将前一轮结果传给下一轮作为优化上下文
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

    # ---------- 二手商品专用方法 ----------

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
        """多张商品图片迭代优化分析，返回最终结构化 dict"""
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

    @staticmethod
    def generate_embedding(goods_text, llm=None):
        """使用 DeepSeek 根据商品描述文本生成 128 维向量，失败返回 None"""
        if llm is None:
            llm = get_deepseek()
            if llm is None:
                print("[embedding] DeepSeek 不可用，跳过向量生成")
                return None
        try:
            prompt = AITool.GOODS_EMBEDDING_PROMPT.replace("{goods_text}", goods_text)
            response = llm.resp(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=2048,
            )
            content = response.choices[0].message.content.strip()
            vec = json.loads(content)
            if isinstance(vec, list) and len(vec) == 128 and all(isinstance(v, (int, float)) for v in vec):
                return [float(v) for v in vec]
            # 尝试从代码块提取
            match = re.search(r'\[[\s\S]*?\]', content)
            if match:
                vec = json.loads(match.group(0))
                if isinstance(vec, list) and len(vec) == 128:
                    return [float(v) for v in vec]
            print(f"[embedding] 向量格式异常: 长度={len(vec) if isinstance(vec, list) else 'N/A'}")
            return None
        except Exception as e:
            print(f"[embedding] 生成失败: {e}")
            return None


def get_deepseek():
    """获取 DeepSeek 客户端单例，用于文本生成和 embedding"""
    global _deepseek_instance, _deepseek_initialized
    if _deepseek_instance is not None:
        return _deepseek_instance
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash")
    if not api_key:
        if not _deepseek_initialized:
            print("[deepseek] DEEPSEEK_API_KEY 未设置，embedding 功能不可用")
            _deepseek_initialized = True
        return None
    try:
        from LLM_CLASS import LLM
        _deepseek_instance = LLM(model=model, api_key=api_key, url=base_url)
        print(f"[deepseek] 已连接: {model}")
        _deepseek_initialized = True
        return _deepseek_instance
    except Exception as e:
        print(f"[deepseek] 初始化失败: {e}")
        _deepseek_initialized = True
        return None