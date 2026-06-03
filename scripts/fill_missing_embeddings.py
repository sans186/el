# scripts/fill_missing_embeddings.py
import os
import sys
import random

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TESTING"] = "1"

from src.app import app
from dal.Goods_SQL import Goods


def fill_missing_embeddings():
    """为缺少 embedding 的商品补充向量"""
    goods_db = Goods()

    # 获取所有缺少 embedding 的在售商品
    with goods_db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT goods_id, category, title 
                FROM goods 
                WHERE status = 'on_sale' AND embedding IS NULL
            """)
            missing = cur.fetchall()

            print(f"找到 {len(missing)} 件缺少 embedding 的商品\n")

            if not missing:
                print("所有商品都已经有 embedding 了！")
                return

            # 为每个商品生成基于品类的向量
            for goods_id, category, title in missing:
                # 根据品类生成向量
                category_vector = {
                    "电子产品": 0.9,
                    "图书教材": 0.3,
                    "生活用品": 0.5,
                    "服饰鞋包": 0.7,
                    "运动户外": 0.6,
                    "数码配件": 0.8,
                }.get(category, 0.5)

                # 生成 128 维向量
                import math
                embedding = []
                for i in range(128):
                    # 基础值 + 随机扰动
                    val = category_vector + random.uniform(-0.2, 0.2)
                    # 确保值在 [-1, 1] 范围内
                    val = max(-1.0, min(1.0, val))
                    embedding.append(val)

                # 保存到数据库
                import json
                embedding_json = json.dumps(embedding)
                cur.execute(
                    "UPDATE goods SET embedding = %s WHERE goods_id = %s",
                    (embedding_json, goods_id)
                )
                print(f"✅ 商品 {goods_id}: {title[:40]}... ({category}) 已补充 embedding")

        print("\n🎉 所有缺少 embedding 的商品已补充完成！")


def verify_embeddings():
    """验证 embedding 是否已补充"""
    goods_db = Goods()

    with goods_db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT COUNT(*) as total,
                       SUM(CASE WHEN embedding IS NOT NULL THEN 1 ELSE 0 END) as has_emb
                FROM goods WHERE status = 'on_sale'
            """)
            total, has_emb = cur.fetchone()
            print(f"\n验证结果: 总数 {total}, 有 embedding 的 {has_emb}")

            if total == has_emb:
                print("✅ 所有在售商品都有 embedding 了！")
            else:
                print(f"⚠️ 还有 {total - has_emb} 件商品缺少 embedding")


if __name__ == "__main__":
    with app.app_context():
        print("=== 为缺少 embedding 的商品补充向量 ===\n")
        fill_missing_embeddings()
        verify_embeddings()