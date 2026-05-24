import sys
from pathlib import Path

_ai_src = Path(__file__).resolve().parent.parent.parent / "AI" / "src"
if str(_ai_src) not in sys.path:
    sys.path.insert(0, str(_ai_src))


class AITool:
    """AI 图片识别工具类 —— 封装 AI/src 的视觉模型调用"""

    DEFAULT_PROMPT = (
        "请用中文简要描述这张照片中的物品，包括物品类别、颜色、品牌、材质、"
        "特征和状况。如果无法识别，请说明原因。限制在100字以内。"
    )

    @staticmethod
    def _get_llm():
        """延迟加载 LLM 实例，避免模块导入时连接 API"""
        from AI.src.LLM_CLASS import current_llm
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
        """分析多张图片，返回综合描述

        单张图片直接返回该图片描述；
        多张图片逐张分析后拼接为综合描述，超出 500 字截断。
        """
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