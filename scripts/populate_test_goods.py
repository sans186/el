#!/usr/bin/env python
"""
批量生成测试商品数据，用于验证推荐系统。
设置环境变量 TESTING=1 以禁用真实 AI 调用。
使用方法：
    cd /path/to/your/project
    export TESTING=1
    python scripts/populate_test_goods.py
"""

import os
import sys
import random
import io
from datetime import datetime

# 将项目根目录加入 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 设置测试模式
os.environ["TESTING"] = "1"

from flask import Flask
from src.app import create_app  # 假设你的 app 工厂函数在这里
from blueprints.goods import goods_bp
from SQL.Goods_SQL import Goods
from src.tools.user_tool import User_tool

# 商品配置
TOTAL_GOODS = 100
CATEGORIES = ["电子产品", "图书教材", "生活用品", "服饰鞋包", "运动户外", "数码配件"]
BRANDS = ["Apple", "小米", "华为", "Sony", "Nike", "Adidas", "无品牌", "其他"]
CAMPUS_LIST = [1, 2, 3, 4]  # 1鼓楼 2仙林 3苏州 4浦口
PRICE_RANGE = (10, 2000)

# 用于生成有差异的 embedding：根据品类生成不同的向量基准，使推荐有意义
# 定义每类商品的原型向量（128维，值域 -1~1）
PROTOTYPE_VECTORS = {
    "电子产品": [0.9] * 128,
    "图书教材": [0.3] * 128,
    "生活用品": [0.5] * 128,
    "服饰鞋包": [0.7] * 128,
    "运动户外": [0.6] * 128,
    "数码配件": [0.8] * 128,
}
for k in PROTOTYPE_VECTORS:
    # 随机扰动，使同类商品也有差异
    PROTOTYPE_VECTORS[k] = [v + random.uniform(-0.2, 0.2) for v in PROTOTYPE_VECTORS[k]]

def random_embedding(category):
    """根据品类生成带偏好的随机向量，使同类相似，异类可区分"""
    base = PROTOTYPE_VECTORS.get(category, [0.5] * 128)
    noise = [random.uniform(-0.3, 0.3) for _ in range(128)]
    vec = [(b + n) for b, n in zip(base, noise)]
    # 归一化到 -1~1
    maxv = max(abs(v) for v in vec)
    if maxv > 1:
        vec = [v / maxv for v in vec]
    return vec

def get_test_user_uid(app):
    """获取一个可用的测试用户 uid，如果没有则创建一个"""
    with app.app_context():
        goods_db = Goods()
        # 尝试使用 uid=1 的用户，如果不存在则从 account 表取第一个
        with goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT uid FROM user LIMIT 1")
                row = cur.fetchone()
                if row:
                    return row[0]
                else:
                    # 没有用户，需要先创建 account 和 user（这里简单创建一个）
                    print("未找到任何用户，请先通过前端注册一个测试账号，或手动插入。")
                    sys.exit(1)

def create_test_image():
    """生成一张内存中的假图片（1x1 像素的 PNG）"""
    from PIL import Image
    img = Image.new('RGB', (100, 100), color=(random.randint(0,255), random.randint(0,255), random.randint(0,255)))
    img_io = io.BytesIO()
    img.save(img_io, format='PNG')
    img_io.seek(0)
    return img_io

def populate_goods(app, uid, total=100):
    """批量发布商品"""
    goods_db = Goods()
    count = 0
    with app.app_context():
        for i in range(1, total + 1):
            category = random.choice(CATEGORIES)
            brand = random.choice(BRANDS)
            condition = random.choice(["全新", "9成新", "8成新", "7成新"])
            price = round(random.uniform(*PRICE_RANGE), 2)
            title = f"[测试]{category}商品{i}号 - {brand}"
            desc = f"这是一条测试商品，品类：{category}，品牌：{brand}，成色：{condition}。用于推荐算法验证。"

            # 直接调用数据库插入（绕过图片上传和AI调用，速度更快）
            goods_id = goods_db.add_goods(uid, title, desc, price, purchase_price=None)
            # 生成并保存 embedding
            embedding = random_embedding(category)
            goods_db.save_goods_embedding(goods_id, embedding)
            # 可选：更新其他 AI 标签字段（category,brand,condition_grade...）
            goods_db.update_goods_ai_tags(
                goods_id,
                category=category,
                brand=brand,
                condition_grade=condition,
                colors=",".join(random.sample(["黑色","白色","红色","蓝色","黄色"], k=random.randint(1,3))),
                keywords="测试,推荐,商品",
                ai_summary=f"测试商品{i}号，{category}，{condition}",
                embedding=embedding
            )
            # 随机修改创建时间，使列表排序更自然
            with goods_db.txn() as conn:
                with conn.cursor() as cur:
                    random_days = random.randint(-30, 0)
                    random_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    cur.execute(
                        "UPDATE goods SET create_time = DATE_SUB(NOW(), INTERVAL %s DAY) WHERE goods_id = %s",
                        (random_days, goods_id)
                    )
            count += 1
            if count % 10 == 0:
                print(f"已生成 {count} 件商品...")
        print(f"成功生成 {count} 件测试商品，并已写入 embedding。")

if __name__ == "__main__":
    app = create_app()
    uid = get_test_user_uid(app)
    print(f"使用测试用户 uid={uid} 填充数据")
    populate_goods(app, uid, TOTAL_GOODS)
    print("数据填充完成！现在可以调用 /goods/recommend 或 /goods/list 观察推荐效果。")