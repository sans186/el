#!/usr/bin/env python
"""预计算商品-商品协同相似度表（每日运行一次）"""
import os
import sys
import json
import math

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TESTING"] = "0"  # 使用真实数据

from src.app import app
from SQL.Goods_SQL import Goods
from src.tools.recommend import RecommendEngine


def compute_similarity_matrix():
    """计算所有在售商品之间的 embedding 相似度，存入 goods_similarity 表"""
    goods_db = Goods()
    engine = RecommendEngine(goods_db)

    # 获取所有在售商品及其 embedding
    all_goods = goods_db.get_all_on_sale_embeddings(exclude_uid=None)
    goods_with_emb = [g for g in all_goods if g.get('embedding')]
    print(f"找到 {len(goods_with_emb)} 个有 embedding 的商品")

    # 清空旧表（可选）
    with goods_db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute("TRUNCATE TABLE goods_similarity")

    # 计算两两相似度（仅存储相似度 > 0.5 的，减少存储）
    count = 0
    for i, g1 in enumerate(goods_with_emb):
        emb1 = g1['embedding']
        if isinstance(emb1, str):
            emb1 = json.loads(emb1)
        gid1 = g1['goods_id']

        for g2 in goods_with_emb[i + 1:]:
            gid2 = g2['goods_id']
            emb2 = g2['embedding']
            if isinstance(emb2, str):
                emb2 = json.loads(emb2)
            sim = engine.cosine_similarity(emb1, emb2)
            if sim > 0.5:
                with goods_db.txn() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO goods_similarity (goods_id, similar_goods_id, similarity) VALUES (%s, %s, %s)",
                            (gid1, gid2, sim)
                        )
                        cur.execute(
                            "INSERT INTO goods_similarity (goods_id, similar_goods_id, similarity) VALUES (%s, %s, %s)",
                            (gid2, gid1, sim)
                        )
                count += 2
                if count % 100 == 0:
                    print(f"已计算 {count} 对")

    print(f"计算完成，共生成了 {count} 条相似记录")


if __name__ == "__main__":
    with app.app_context():
        compute_similarity_matrix()