# scripts/add_user_behaviors.py
import os
import sys
import random

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["TESTING"] = "1"

from src.app import app
from SQL.Goods_SQL import Goods


def add_wanted_for_user():
    """为用户添加想要记录，建立兴趣向量"""
    uid = 3
    goods_db = Goods()

    with app.app_context():
        # 先检查用户已有的想要记录
        existing_wanted = goods_db.get_user_wanted_goods_ids(uid)
        print(f"用户 {uid} 当前已有 {len(existing_wanted)} 个想要记录")

        # 获取所有在售商品（排除用户自己的）
        all_goods = goods_db.get_all_on_sale_embeddings(exclude_uid=uid)
        print(f"找到 {len(all_goods)} 件在售商品（排除自己的）")

        if not all_goods:
            print("未找到可添加的商品")
            return

        # 过滤掉已经想要的商品
        available_goods = [g for g in all_goods if g['goods_id'] not in existing_wanted]
        print(f"可添加的商品: {len(available_goods)} 件")

        if not available_goods:
            print("所有商品都已经想要过了")
            return

        # 选择前 8 件商品添加想要（选择不同品类的）
        wanted_count = 0
        categories_seen = set()

        for goods in available_goods[:15]:
            goods_id = goods['goods_id']
            category = goods.get('category', '未知')
            title = goods.get('title', '未知')

            # 尝试添加不同品类的商品，让兴趣更丰富
            if category in categories_seen and len(categories_seen) >= 3:
                continue

            try:
                goods_db.add_wanted_goods(uid, goods_id)
                goods_db.increment_likes(goods_id)
                goods_db.log_user_goods_action(uid, goods_id, 'want')
                wanted_count += 1
                categories_seen.add(category)
                print(f"✅ 用户 {uid} 想要商品 {goods_id}: {title[:40]}... ({category})")

                if wanted_count >= 8:
                    break
            except Exception as e:
                print(f"❌ 添加失败 {goods_id}: {e}")

        print(f"\n🎉 成功添加 {wanted_count} 个想要记录")
        print(f"   覆盖品类: {', '.join(categories_seen)}")

        # 验证兴趣向量
        user_vec = goods_db.user_interest_vector(uid) if hasattr(goods_db, 'user_interest_vector') else None
        if user_vec:
            print(f"✅ 用户兴趣向量已生成，维度: {len(user_vec)}")
        else:
            print("⚠️ 用户兴趣向量为空，可能商品缺少 embedding")


def check_embeddings():
    """检查商品的 embedding 是否正常"""
    goods_db = Goods()

    with goods_db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT COUNT(*), SUM(CASE WHEN embedding IS NOT NULL THEN 1 ELSE 0 END) 
                FROM goods WHERE status = 'on_sale'
            """)
            total, has_emb = cur.fetchone()
            print(f"\n商品统计: 总数 {total}, 有 embedding 的 {has_emb}")

            if has_emb < total:
                print("⚠️ 部分商品缺少 embedding，推荐效果会受影响")


if __name__ == "__main__":
    print("=== 检查当前状态 ===")
    check_embeddings()

    print("\n=== 为用户添加兴趣行为 ===")
    add_wanted_for_user()