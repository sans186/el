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
        '  "is_item": true,\n'
        '  "not_item_reason": "非物品原因，is_item为true时填null",\n'
        '  "category": "物品类别（中文）",\n'
        '  "colors": ["主色1", "主色2"],\n'
        '  "brand_or_text": "可见的品牌、Logo或文字，若无则填 null",\n'
        '  "material": "材质",\n'
        '  "size_estimate": "尺寸估计",\n'
        '  "unique_details": "特殊标识、划痕、贴纸等细节",\n'
        '  "condition": "全新/轻度使用/明显磨损/破损",\n'
        '  "summary": "一句话总结，包含类别、颜色和最独特细节"\n'
        "}\n\n"
        "【重要】先判断照片中是否确实包含一个真实的、可拾取的实体物品。"
        "以下情况 is_item 必须为 false：人物自拍/合影、纯风景/天空/地面、"
        "手机截图/聊天记录/文档、表情包/网络图片/二次元、宠物/动物/食物、"
        "纯文字/二维码、虚拟物品/游戏道具、不雅内容。"
        "当 is_item 为 false 时，not_item_reason 用中文简要说明原因，"
        "其余字段填写 null。如果某项信息无法从图片中识别，对应字段值填写 null。"
        "确保输出是合法的 JSON。"
    )

    REFINEMENT_PROMPT = (
        "这是之前对同一失物拍摄的其他角度的分析结果：\n"
        "{previous_result}\n\n"
        "请结合上面的已有信息和下面这张新角度的照片，给出更新后的综合分析。"
        "仍然严格按照之前的 JSON 格式输出，修正/补充/细化各字段。"
    )

    GOODS_STRUCTURED_PROMPT = (
        "你是一个专业的校园二手商品鉴定助手。请仔细分析这张商品照片，严格按以下 JSON 格式输出，"
        "不要包含任何额外解释或markdown代码块标记：\n"
        "{\n"
        '  "is_goods": true,\n'
        '  "category": "枚举值",\n'
        '  "brand": "品牌名或null",\n'
        '  "model": "型号或null",\n'
        '  "condition_grade": "成色等级",\n'
        '  "condition_detail": "成色说明",\n'
        '  "colors": ["颜色"],\n'
        '  "keywords": ["词1","词2","词3","词4","词5","词6","词7","词8"],\n'
        '  "ai_summary": "卖点描述"\n'
        "}\n\n"
        "=== 字段详解 ===\n\n"
        "【is_goods】true=可交易的实体二手商品，false=人物自拍/风景/宠物/食物/截图/文档/表情包/纯文字/虚拟物品\n\n"
        "【category】必须从以下枚举中选最匹配的一项：\n"
        "  - 电子产品：手机、平板、笔记本电脑、耳机、音响、相机、智能手表、游戏机\n"
        "  - 图书教材：教材、考研考公资料、四六级、小说、专业参考书、笔记\n"
        "  - 生活用品：台灯、风扇、收纳箱、水杯、床上用品、洗护、雨伞、插座\n"
        "  - 服饰鞋包：衣服、鞋子、包包、配饰、帽子、围巾\n"
        "  - 运动户外：球类、球拍、健身器材、瑜伽垫、户外装备、自行车\n"
        "  - 数码配件：充电器、数据线、手机壳、支架、U盘、鼠标、键盘、屏幕膜\n"
        "  - 家具家电：电饭煲、热水壶、桌椅、置物架、加湿器、取暖器\n"
        "  - 其他：上述类别无法涵盖的实体商品\n\n"
        "【brand】仔细查看产品上的品牌Logo、标签、包装盒文字。常见品牌包括：Apple、华为、小米、OPPO、vivo、"
        "联想、戴尔、惠普、三星、索尼、佳能、尼康、罗技、雷蛇、李宁、安踏、Nike、Adidas、"
        "无印良品、名创优品等。如确实无法识别则填null\n\n"
        '【model】具体型号或规格。格式参考："iPhone 14 Pro"、"MateBook X Pro 2023"、'
        '"RTX 3060"、"A4大小"、"500ml"等。若无法确定填null\n\n'
        "【condition_grade】全新/9成新/8成新/7成新/6成新及以下/无法判断\n"
        "  判断标准：全新(未拆或仅拆封)→9成新(轻微痕迹)→8成新(正常使用痕)→7成新(明显瑕疵)→6成新以下(较多磨损)\n\n"
        "【condition_detail】20字内，需包含：是否有划痕/磕碰、屏幕是否完好、功能是否正常、配件是否齐全\n"
        '  示例："屏幕完好仅边框轻微划痕，功能正常，带充电器"\n\n'
        "【colors】数组，从最明显到次要排列，如[\"深空灰\",\"黑色\"]。尽量精准命名（象牙白>白，藏青>蓝）\n\n"
        "【keywords】不少于8个精准关键词，覆盖：品类词+品牌词+型号词+功能词+场景词+成色词+人群词+交易词\n"
        "  示例：[\"iPad\",\"平板电脑\",\"Apple\",\"9成新\",\"学习\",\"考研\",\"手写笔\",\"性价比高\"]\n\n"
        "【ai_summary】80字内卖点描述。格式：品牌型号+成色+核心亮点+适合人群+交易建议\n"
        '  示例："Apple iPad Air 5，9成新屏幕完好仅轻微使用痕迹，带Apple Pencil手写笔，'
        '适合考研党和设计专业同学，性价比高于闲鱼同款"\n\n'
        "=== Few-Shot 示例 ===\n\n"
        "示例1 — 一台银色的MacBook笔记本电脑，屏幕亮着，旁边有充电器：\n"
        '{"is_goods":true,"category":"电子产品","brand":"Apple","model":"MacBook Pro 2022款",'
        '"condition_grade":"8成新","condition_detail":"屏幕完好，机身底部有轻微划痕，功能正常带充电器",'
        '"colors":["银色"],"keywords":["MacBook","笔记本电脑","Apple","8成新","编程","设计","学生","性价比高"],'
        '"ai_summary":"Apple MacBook Pro 2022款银色，8成新功能完好仅底部轻微划痕，'
        '带原装充电器，适合编程设计和日常学习，比闲鱼均价便宜"}\n\n'
        "示例2 — 一本《高等数学》同济版教材，封面有折痕：\n"
        '{"is_goods":true,"category":"图书教材","brand":null,"model":"同济大学第7版",'
        '"condition_grade":"7成新","condition_detail":"封面有折痕和少量笔记，内页完整无缺页，可正常使用",'
        '"colors":["绿色"],"keywords":["高等数学","同济版","教材","考研","7成新","数学","大物","笔记"],'
        '"ai_summary":"同济版高等数学第7版，7成新有少量笔记但内页完整无缺页，'
        '考研必备教材，适合大一理工科和考研复习同学"}\n\n'
        "确保输出是纯 JSON，不要带```json```标记。"
    )

    GOODS_SYSTEM_PROMPT = (
        "你是一个专业的大学校园二手商品鉴定专家，服务于国内高校二手交易平台。"
        "你的用户都是在校大学生，他们上传的二手商品主要包括：\n"
        "1. 电子产品：手机、平板、笔记本、耳机、音响、相机、智能手表、Switch游戏机\n"
        "2. 图书教材：考研资料、四六级真题、专业教材、小说、考公资料、学霸笔记\n"
        "3. 生活用品：台灯、风扇、收纳箱、床上桌、水杯、插座、雨伞\n"
        "4. 服饰鞋包：T恤、卫衣、运动鞋、书包、配饰\n"
        "5. 运动户外：瑜伽垫、哑铃、篮球、羽毛球拍、自行车\n"
        "6. 数码配件：充电宝、数据线、手机壳、支架、U盘、鼠标键盘、屏幕膜\n"
        "7. 家具家电：电饭煲、热水壶、加湿器、小桌子、置物架\n\n"
        "你必须仔细查看图片中的每一个细节：\n"
        "- 产品的品牌Logo（可能在机身、标签、包装盒上）\n"
        "- 型号标识（通常在机身背面、底部或包装盒侧面）\n"
        "- 使用痕迹（屏幕划痕、边框磕碰、按键磨损、污渍、折痕）\n"
        "- 配件情况（是否有充电器、数据线、包装盒、说明书等）\n"
        "- 颜色和材质\n"
        "你的输出必须精准、详细，因为会被用于商品搜索匹配和买家购买决策。"
        "特别要注意识别国产品牌（华为、小米、OPPO、vivo、联想、安踏、李宁等），"
        "这些在校园中非常常见。不要遗漏任何关键信息。"
    )

    GOODS_REFINEMENT_PROMPT = (
        "这是之前对同一商品拍摄的其他角度的分析结果：\n"
        "{previous_result}\n\n"
        "请结合上面的已有信息和下面这张新角度的照片，给出更新后的综合分析。\n"
        "重点检查以下内容：\n"
        "1. 之前是否遗漏了品牌Logo或型号标识？新角度是否能看到机身背面/底部的型号标签？\n"
        "2. 成色判断是否一致？新角度是否暴露了之前未看到的划痕、磕碰或污渍？\n"
        "3. 颜色判断是否需要修正？不同光线下颜色可能不同\n"
        "4. 配件是否可见（充电器、包装盒、说明书等）？\n"
        "5. 补充更丰富的keywords，融合两张图片的所有信息\n\n"
        "仍然严格按照之前的 JSON 格式输出，修正/补充/细化各字段。"
        "确保输出是纯 JSON，不要带```json```标记。"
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

    # ---------- 失物图片合法性校验 ----------

    @staticmethod
    def _get_lost_ai_strictness() -> int:
        """获取失物 AI 严格程度 (0:宽松, 1:默认, 2:严格)"""
        try:
            val = int(os.environ.get("LOST_AI_STRICTNESS", "1"))
            return max(0, min(val, 2))
        except ValueError:
            return 1

    @staticmethod
    def validate_lost_ai_result(result: dict) -> tuple:
        """验证 AI 分析结果是否为真实失物照片
        返回 (is_valid, reason)
        """
        if not result:
            return False, "AI 分析失败，请重试"
        strictness = AITool._get_lost_ai_strictness()
        if strictness == 0:
            return True, None
        is_item = result.get("is_item")
        not_item_reason = result.get("not_item_reason") or "照片内容似乎不是真实物品"
        if strictness >= 1 and is_item is False:
            return False, f"照片未识别为真实物品：{not_item_reason}，请重新拍摄上传"
        if strictness >= 2:
            if is_item is None:
                return False, "AI 无法确定照片是否为真实物品，请重新拍摄上传"
            if result.get("category") is None:
                return False, "无法识别物品类别，请上传更清晰的照片"
        return True, None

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
        """分析单张图片，返回结构化的 JSON 字典。
        如果 AI 调用本身失败（网络、鉴权等），向上抛出异常以保留真实错误信息。
        如果 AI 返回了内容但无法解析为 JSON，返回 None 由上层处理。"""
        if llm is None:
            llm = AITool._get_llm()
        try:
            response = llm.image_resp(str(image_path), prompt=AITool.STRUCTURED_PROMPT)
            content = response.choices[0].message.content.strip()
            result = AITool._parse_json_response(content)
            if not result:
                print(f"[ai_tool] AI 返回内容无法解析为 JSON: {content[:200]}...")
            return result
        except Exception as e:
            # 向上抛出，让上层获取真实错误信息（如 API 密钥无效、网络不通等）
            print(f"[ai_tool] AI 结构化分析失败 ({image_path}): {e}")
            raise

    @staticmethod
    def analyze_images_structured(image_paths, llm=None):
        """逐张分析多张图片并迭代优化，返回最终的结构化 JSON 字典。
        首张图片的 AI 调用异常会向上传播，以便上层获取真实错误信息；
        后续图片（迭代优化）的异常则记录日志后继续。"""
        if not image_paths:
            return None
        if llm is None:
            llm = AITool._get_llm()

        result = None
        errors = []
        for i, path in enumerate(image_paths):
            if i == 0:
                try:
                    result = AITool.analyze_image_structured(path, llm)
                except Exception as e:
                    # 首张图片失败：记录错误并向上传播
                    errors.append(f"第{i+1}张图片分析失败: {e}")
                    print(f"[ai_tool] {errors[-1]}")
                    raise
            else:
                if not result:
                    # 如果前序图片都没有成功解析，跳过迭代优化
                    continue
                prev_json = json.dumps(result, ensure_ascii=False, indent=2) if result else "无"
                refinement_prompt = AITool.REFINEMENT_PROMPT.replace("{previous_result}", prev_json)
                try:
                    response = llm.image_resp(str(path), prompt=refinement_prompt)
                    content = response.choices[0].message.content.strip()
                    refined = AITool._parse_json_response(content)
                    if refined:
                        result = refined
                except Exception as e:
                    errors.append(f"第{i+1}张图片优化失败: {e}")
                    print(f"[ai_tool] {errors[-1]}")
            if result:
                print(f"[ai_tool] AI 分析第 {i+1}/{len(image_paths)} 张: {result.get('category', '未知')}")
        return result

    # ---------- 二手商品分析 ----------

    @staticmethod
    def analyze_goods_image(image_path, llm=None):
        """分析单张二手商品图片，返回结构化 dict"""
        if llm is None:
            llm = AITool._get_llm()
        try:
            response = llm.image_resp(str(image_path), prompt=AITool.GOODS_STRUCTURED_PROMPT,
                                     system_prompt=AITool.GOODS_SYSTEM_PROMPT)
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
            models = ["MacBook Pro 2023", "iPhone 15", None, "AirPods Pro", "Galaxy S24"]
            cond_details = ["屏幕有轻微划痕", "功能完好", "仅拆封未使用", "边缘有磨损", None]
            return {
                "is_goods": True,
                "category": random.choice(categories),
                "brand": random.choice(brands),
                "model": random.choice(models),
                "condition_grade": random.choice(conditions),
                "condition_detail": random.choice(cond_details),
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
                    response = llm.image_resp(str(path), prompt=refinement_prompt,
                                             system_prompt=AITool.GOODS_SYSTEM_PROMPT)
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
