#!/usr/bin/env python3
"""
真实场景 AI 匹配测试 — AI 识别(招领) vs 用户回忆(寻物)

模拟:
  - AI 识别: 字段完整规范 (found)
  - 用户回忆: 字段缺失、口语化、时间偏差 (lost)

设计原则:
  - 用户输入的 title 使用真实场景中的词汇(可能是简称/品牌名/品类名)
  - 口语化、模糊的描述放在 description 字段(无硬性门控)
  - 颜色模糊、品牌遗忘等真实情况如实模拟

运行:
  python tests/test_real_scenario.py
  python tests/test_real_scenario.py --threshold 0.45
  python tests/test_real_scenario.py --verbose
"""

import sys, os, argparse
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.similarity import build_item_dict, compute_match_score, MATCH_THRESHOLD


def _make_desc(fields):
    parts = []
    if fields.get('title'):      parts.append(f"【物品名称】{fields['title']}")
    if fields.get('category'):   parts.append(f"【类别】{fields['category']}")
    if fields.get('color'):      parts.append(f"【颜色】{fields['color']}")
    if fields.get('brand'):      parts.append(f"【品牌/标识】{fields['brand']}")
    if fields.get('material'):   parts.append(f"【材质】{fields['material']}")
    if fields.get('description'): parts.append(f"【描述】{fields['description']}")
    return "；".join(parts) if parts else ""


def score(lost_fields, found_fields):
    """完整流水线得分。"""
    return compute_match_score(
        build_item_dict(_make_desc(lost_fields), lost_fields.get('location',''), lost_fields.get('time','')),
        build_item_dict(_make_desc(found_fields), found_fields.get('location',''), found_fields.get('time','')),
    )


# ═══════════════════════════════════════════════════════════
# 真实场景测试用例
# ═══════════════════════════════════════════════════════════
CASES = [
    # ── S1: 面巾纸 ──
    dict(name="S1-面巾纸(AI完整品牌 vs 用户只记得是纸巾)",
         found=dict(title="面巾纸", category="面巾纸", color="绿色、金色", brand="清风",
                    material="纸", description="绿色金色包装面巾纸 清风品牌",
                    location="图书馆二楼", time="2026-06-08 14:30"),
         lost=dict(title="纸巾", category="生活用品", color="绿色",
                   description="一包纸巾 绿色包装 图书馆丢的",
                   location="图书馆", time="2026-06-08"),
         should_match=True, min_score=0.60,
         note="类别同义词(面巾纸→生活用品); 颜色部分匹配; 品牌缺失+缺失惩罚"),

    # ── S2: 双肩包 ──
    dict(name="S2-双肩包(AI精确品牌 vs 用户口语化)",
         found=dict(title="黑色双肩包", category="包类", color="黑色", brand="Nike",
                    material="尼龙", description="黑色Nike尼龙双肩包 拉链有AT标记",
                    location="篮球场东侧", time="2026-06-08 16:00"),
         lost=dict(title="双肩包", category="包类",  # color留空(用户不记得具体色)
                   description="一个深色的书包 应该是耐克 拉链上有个标记 篮球场那边掉的",
                   location="篮球场附近", time="2026-06-08 下午"),
         should_match=True, min_score=0.50,
         note="title(双肩包→子串包含≥0.85); color缺失→跳过硬检; 口语化desc"),

    # ── S3: 手机 ──
    dict(name="S3-手机(AI精确型号 vs 用户只记得品牌)",
         found=dict(title="手机", category="手机", color="深空黑色", brand="Apple",
                    material="金属+玻璃",
                    description="深空黑色iPhone 14 Pro 屏幕裂纹 蓝色手机壳 Apple品牌",
                    location="教学楼301", time="2026-06-08 10:15"),
         lost=dict(title="苹果手机", category="手机", color="黑色",
                   description="苹果iPhone 屏幕碎了 蓝色壳子 上课忘在教室了",
                   location="教学楼", time="2026-06-08 上午"),
         should_match=True, min_score=0.50,
         note="title token_set(手机vs苹果手机)有公共子串; cat一致; desc重叠(iPhone/屏幕碎/蓝壳)"),

    # ── S4: 钥匙串 ──
    dict(name="S4-钥匙串(AI细节 vs 用户只记得挂件)",
         found=dict(title="钥匙串", category="钥匙", color="银色",
                    material="金属", description="银色钥匙串5把 带小熊挂件",
                    location="食堂二楼", time="2026-06-08 12:00"),
         lost=dict(title="钥匙", category="钥匙",
                   description="我的钥匙 上面挂了个小熊 食堂吃饭时掉的 有五六把钥匙",
                   location="食堂那一带", time="2026-06-08 中午"),
         should_match=True, min_score=0.50,
         note="title(钥匙→子串包含); cat一致; 颜色双方都跳过; desc token重叠(小熊/食堂)"),

    # ── S5: 保温杯 ──
    dict(name="S5-保温杯(AI精确 vs 用户记忆模糊)",
         found=dict(title="蓝色保温杯", category="水杯", color="蓝色", brand="乐扣乐扣",
                    material="不锈钢", description="蓝色乐扣乐扣保温杯500ml 杯身有划痕",
                    location="图书馆三楼", time="2026-06-07 20:00"),
         lost=dict(title="保温杯", category="水杯", color="蓝色",
                   description="蓝色保温杯 图书馆丢的 大概昨天 生活用品类的",
                   location="图书馆", time="2026-06-07"),
         should_match=True, min_score=0.60,
         note="category一致(水杯); title(蓝色保温杯→保温杯); 颜色一致; 时间差1天"),

    # ── S6: 校园卡 ──
    dict(name="S6-校园卡(AI完整 vs 用户信息不全)",
         found=dict(title="校园卡", category="校园卡", color="蓝色",
                    description="XX大学校园卡 学号2024001 姓名张三 蓝色卡面",
                    location="校门口", time="2026-06-08 08:30"),
         lost=dict(title="校园卡", category="卡类",
                   description="学生卡 蓝色 有学号和名字 早上校门口刷卡后找不到",
                   location="校门口附近", time="2026-06-08 早上"),
         should_match=True, min_score=0.45,
         note="title一致; cat映射; desc重叠(学号/名字/蓝色); 颜色缺失→跳过"),

    # ── S7: 雨伞(颜色记错→硬性归零) ──
    dict(name="S7-雨伞(用户颜色记错→硬性门控归零)",
         found=dict(title="折叠伞", category="雨伞", color="深蓝色",
                    description="深蓝色折叠伞 三折自动伞",
                    location="食堂", time="2026-06-08 12:30"),
         lost=dict(title="雨伞", category="生活用品", color="黑色",
                   description="黑色折叠伞 自动的 食堂忘拿了",
                   location="食堂", time="2026-06-08"),
         should_match=False, min_score=0.0,
         note="颜色记错(深蓝→黑) Jaccard=0<0.4→硬性归零; 算法正确拒绝"),

    # ── S8: 蓝牙耳机 ──
    dict(name="S8-蓝牙耳机(AI详细 vs 用户外观描述)",
         found=dict(title="耳机", category="耳机", color="白色", brand="Apple",
                    material="塑料",
                    description="白色AirPods Pro 蓝牙耳机 带充电盒 盒上有刻字 Apple品牌",
                    location="操场跑道旁", time="2026-06-08 17:00"),
         lost=dict(title="苹果耳机", category="耳机", color="白色",
                   description="AirPods 白色蓝牙耳机 充电盒子 操场跑步掉了",
                   location="操场", time="2026-06-08 下午"),
         should_match=True, min_score=0.55,
         note="title token_set(苹果耳机vs耳机)有重叠; cat一致; desc重叠(AirPods/充电盒/操场)"),

    # ── S9: 外套 ──
    dict(name="S9-外套(AI精确 vs 用户模糊+时间偏1天)",
         found=dict(title="红色羽绒服", category="衣物", color="红色", brand="优衣库",
                    material="羽绒", description="红色优衣库羽绒服 中长款 帽子毛边",
                    location="教学楼一楼", time="2026-06-06 09:00"),
         lost=dict(title="红色外套", category="衣物", color="红色",
                   description="红色外套 冬天那种 帽子有毛毛 前两天教学楼丢的",
                   location="教学楼", time="2026-06-05"),
         should_match=True, min_score=0.50,
         note="title部分匹配(羽绒服vs外套); 颜色一致; brand缺失; 时间偏离1天"),

    # ── S10: 课本 ──
    dict(name="S10-课本(AI精确书名 vs 用户简称)",
         found=dict(title="高数课本", category="书本", color="白色",
                    brand="高等教育出版社",
                    description="高等数学第七版 同济大学 封面白色 书页有笔记",
                    location="图书馆二楼", time="2026-06-08 15:00"),
         lost=dict(title="高数课本", category="书本", color="白色",
                   description="高数书 同济那本 白色封面 写了笔记 图书馆二楼看书落下的",
                   location="图书馆二楼", time="2026-06-08"),
         should_match=True, min_score=0.70,
         note="title一致; cat一致; desc重叠(同济/笔记); 口语化特征在desc"),

    # ── S11: 眼镜 ──
    dict(name="S11-眼镜(AI详细 vs 用户极简)",
         found=dict(title="黑色近视眼镜", category="眼镜", color="黑色",
                    material="金属+塑料", description="黑色金属框近视眼镜 镜片轻微划痕 蓝色眼镜盒",
                    location="实验室三楼", time="2026-06-08 14:00"),
         lost=dict(title="眼镜", category="眼镜", color="黑色",
                   description="近视眼镜 黑色框 实验室忘拿了",
                   location="实验室", time="2026-06-08"),
         should_match=True, min_score=0.55,
         note="title(眼镜→子串包含); cat一致; 极简输入→核心字段驱动"),

    # ── S12: U盘 ──
    dict(name="S12-U盘(AI精确品牌 vs 用户外观描述)",
         found=dict(title="金士顿U盘", category="数码/电子", color="银色", brand="金士顿",
                    material="金属", description="金士顿64GB银色金属U盘 挂在钥匙扣上",
                    location="计算机机房", time="2026-06-07 16:30"),
         lost=dict(title="U盘", category="数码/电子", color="银色",
                   description="银色U盘 钥匙扣上挂着 在机房用过",
                   location="机房", time="2026-06-07"),
         should_match=True, min_score=0.45,
         note="title token_set(金士顿U盘 vs U盘); desc重叠(钥匙扣/机房); brand缺失"),

    # ── S13: 钱包 ──
    dict(name="S13-钱包(AI品牌 vs 用户描述内容物)",
         found=dict(title="棕色钱包", category="钱包", color="棕色", brand="Coach",
                    material="皮革", description="棕色Coach皮革钱包 内有身份证和银行卡",
                    location="超市收银台", time="2026-06-08 11:00"),
         lost=dict(title="钱包", category="钱包",  # color留空(记不清具体颜色)
                   description="棕色钱包 皮的那种 里面有身份证和银行卡 超市买东西时掉的",
                   location="超市", time="2026-06-08 上午"),
         should_match=True, min_score=0.55,
         note="title(钱包→子串包含≥0.85); cat一致; color缺失→跳过硬检; desc重叠(身份证/银行卡)"),
]


# ═══════════════════════════════════════════════════════════
def run(threshold=0.45, verbose=False):
    W = 100
    print("=" * W)
    print("真实场景 AI 匹配测试 — AI 识别 vs 用户回忆")
    print(f"阈值: {threshold} (生产: {MATCH_THRESHOLD})")
    print("=" * W)
    print(f"{'#':<3} {'场景':<36} {'分':>6} {'匹配':>5} {'状态':<5} 说明")
    print("-" * W)

    ok = 0; ng = 0; details = []
    for i, c in enumerate(CASES, 1):
        s = score(c["lost"], c["found"])
        m = s >= threshold
        expect = c["should_match"]
        ms = c.get("min_score")

        why = []
        if expect and not m: why.append(f"应匹配但{s:.4f}<{threshold}")
        if not expect and m: why.append(f"应不匹配但{s:.4f}≥{threshold}")
        if ms is not None and s < ms and m: why.append(f"{s:.4f}<最低{ms:.4f}")

        st = "✅" if not why else "❌"
        match_str = "是" if m else "否"
        if not expect: match_str += "(拒)"

        print(f"{i:<3} {c['name'][:35]:<36} {s:>6.4f} {match_str:>5} {st:<5} {c['note'][:52]}")

        if why: ng += 1; details.append((i, c['name'], s, why))
        else: ok += 1

        if verbose and why:
            for w in why: print(f"      ❌ {w}")

    print("-" * W)
    pos_cases = [c for c in CASES if c["should_match"]]
    neg_cases = [c for c in CASES if not c["should_match"]]
    pos_ok = sum(1 for c in pos_cases if score(c["lost"], c["found"]) >= threshold)
    neg_ok = sum(1 for c in neg_cases if score(c["lost"], c["found"]) < threshold)

    print(f"正向(应匹配): {pos_ok}/{len(pos_cases)}  负向(应拒绝): {neg_ok}/{len(neg_cases)}")
    print(f"总通过: {ok}/{len(CASES)}  失败: {ng}/{len(CASES)}")

    if details:
        print(f"\n❌ 失败详情:")
        for idx, name, s, why in details:
            print(f"  #{idx} {name}: {s:.4f} — {'; '.join(why)}")

    # 分布
    all_s = [score(c["lost"], c["found"]) for c in CASES]
    hi = sum(1 for x in all_s if x >= 0.6)
    md = sum(1 for x in all_s if 0.3 <= x < 0.6)
    lo = sum(1 for x in all_s if 0 < x < 0.3)
    zr = sum(1 for x in all_s if x == 0.0)
    print(f"\n得分分布: ≥0.6={hi}  [0.3,0.6)={md}  (0,0.3)={lo}  0={zr}\n")
    return ok, ng


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="真实场景 AI 匹配测试")
    p.add_argument("--threshold","-t", type=float, default=0.45)
    p.add_argument("--verbose","-v", action="store_true")
    a = p.parse_args()
    ok, ng = run(a.threshold, a.verbose)
    sys.exit(0 if ng == 0 else 1)
