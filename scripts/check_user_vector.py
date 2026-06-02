# scripts/check_user_vector.py
import os
import sys
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TESTING"] = "1"

from src.app import app
from SQL.Goods_SQL import Goods
from src.tools.recommend import RecommendEngine


def check_user_interest_vector():
    uid = 3
    goods_db = Goods()
    engine = RecommendEngine(goods_db)

    print(f"=== 检查用户 {uid} 的兴趣向量 ===\n")

    # 1. 检查用户想要的商品
    wanted_ids = goods_db.get_user_wanted_goods_ids(uid)
    print(f"1. 用户想要的商品 ID: {wanted_ids}")
    print(f"   数量: {len(wanted_ids)}")

    # 2. 检查这些商品的 embedding
    print("\n2. 检查想要商品的 embedding:")
    for gid in wanted_ids:
        emb = goods_db.get_goods_embedding(gid)
        if emb:
            print(f"   ✅ 商品 {gid}: embedding 存在，维度 {len(emb)}")
        else:
            print(f"   ❌ 商品 {gid}: embedding 为 None")

    # 3. 计算用户兴趣向量
    user_vec = engine.user_interest_vector(uid)
    print(f"\n3. 用户兴趣向量: {type(user_vec)}")
    if user_vec:
        print(f"   ✅ 向量存在，维度: {len(user_vec)}")
        print(f"   前5个值: {user_vec[:5]}")
    else:
        print("   ❌ 用户兴趣向量为 None")

    # 4. 测试推荐
    print("\n4. 测试推荐接口返回的数据结构:")
    all_goods = engine._get_all_on_sale(uid)
    print(f"   在售商品总数: {len(all_goods)}")

    if user_vec:
        # 手动计算几个商品的相似度
        print("\n   计算前5个商品的相似度:")
        for i, g in enumerate(all_goods[:5]):
            emb = g.get('embedding')
            if emb:
                sim = engine.cosine_similarity(user_vec, emb)
                print(f"   商品 {g['goods_id']} ({g.get('category', '未知')}): 相似度 = {sim:.4f}")
            else:
                print(f"   商品 {g['goods_id']}: 无 embedding")


if __name__ == "__main__":
    with app.app_context():
        check_user_interest_vector()