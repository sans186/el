#!/usr/bin/env python
"""
开发者工具 - 常用操作脚本集合

使用方法：
    python scripts/dev_tools.py --help

    python scripts/dev_tools.py --delete-all-goods
    python scripts/dev_tools.py --reset-recommend
    python scripts/dev_tools.py --fix-status
    python scripts/dev_tools.py --stats
    python scripts/dev_tools.py --add-behaviors --uid 3
    python scripts/dev_tools.py --backup-embeddings
    python scripts/dev_tools.py --restore-embeddings
"""

import os
import sys
import json
import random
import argparse
import shutil
from datetime import datetime
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 设置测试模式
os.environ["TESTING"] = "1"

from src.app import app
from SQL.Goods_SQL import Goods
from SQL.Account_SQL import Account
from SQL.User_SQL import User


class DeveloperTools:
    """开发者工具类 - 提供常用数据库操作"""

    def __init__(self):
        self.goods_db = Goods()
        self.account_db = Account()
        self.user_db = User()
        self.base_dir = Path(__file__).resolve().parent.parent

    # ==================== 商品管理 ====================

    def delete_all_goods(self, confirm=True):
        """
        删除所有商品数据（包括图片文件）

        Args:
            confirm: 是否需要确认
        """
        if confirm:
            print("⚠️  警告：此操作将删除所有商品数据和图片文件！")
            response = input("请输入 'yes' 确认删除: ")
            if response.lower() != 'yes':
                print("❌ 操作已取消")
                return False

        # 获取所有商品
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT goods_id, seller_uid FROM goods")
                goods_list = cur.fetchall()

        print(f"📦 找到 {len(goods_list)} 件商品")

        # 删除图片文件
        print("🗑️  删除图片文件...")
        deleted_images = 0
        for goods_id, seller_uid in goods_list:
            image_dir = self.base_dir / "static" / "users" / str(seller_uid) / "upload" / "goods" / str(goods_id)
            if image_dir.exists():
                shutil.rmtree(image_dir)
                deleted_images += 1

        print(f"   ✅ 删除了 {deleted_images} 个图片目录")

        # 删除数据库记录
        print("🗄️  删除数据库记录...")
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM goods_similarity")
                cur.execute("DELETE FROM user_wanted_goods")
                cur.execute("DELETE FROM user_goods_log")
                cur.execute("DELETE FROM recommend_log")
                cur.execute("DELETE FROM goods")

        # 重置用户统计
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE user SET 
                        goods_on_sale_count = 0, 
                        goods_sold_count = 0 
                """)

        print(f"✅ 成功删除所有商品")
        return True

    def fix_goods_status(self):
        """修复商品状态：将所有非已售商品设为在售"""
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE goods 
                    SET status = 'on_sale' 
                    WHERE status != 'sold'
                """)
                affected = cur.rowcount

                # 重新统计用户的商品数量
                cur.execute("""
                    UPDATE user u
                    SET goods_on_sale_count = (
                        SELECT COUNT(*) FROM goods g 
                        WHERE g.seller_uid = u.uid AND g.status = 'on_sale'
                    ),
                    goods_sold_count = (
                        SELECT COUNT(*) FROM goods g 
                        WHERE g.seller_uid = u.uid AND g.status = 'sold'
                    )
                """)

        print(f"✅ 已将 {affected} 件商品设为在售状态")
        return affected

    # ==================== 推荐数据管理 ====================

    def reset_recommend_data(self, confirm=True):
        """
        重置推荐数据：清空想要记录、推荐日志、相似度表

        Args:
            confirm: 是否需要确认
        """
        if confirm:
            print("⚠️  警告：此操作将清空所有用户想要记录和推荐日志！")
            response = input("请输入 'yes' 确认重置: ")
            if response.lower() != 'yes':
                print("❌ 操作已取消")
                return False

        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE user_wanted_goods")
                cur.execute("TRUNCATE TABLE user_goods_log")
                cur.execute("TRUNCATE TABLE recommend_log")

                # 重置商品点赞数
                cur.execute("UPDATE goods SET likes_count = 0")

        print("✅ 推荐数据已重置")
        return True

    def add_test_behaviors(self, uid, num_wants=10):
        """
        为测试用户添加想要记录

        Args:
            uid: 用户ID
            num_wants: 想要商品数量
        """
        print(f"👤 为用户 {uid} 添加 {num_wants} 个想要记录...")

        # 获取在售商品（排除用户自己的）
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT goods_id, category, title 
                    FROM goods 
                    WHERE status = 'on_sale' AND seller_uid != %s
                    LIMIT %s
                """, (uid, num_wants))
                goods = cur.fetchall()

        if not goods:
            print("❌ 没有找到可添加的商品")
            return 0

        added = 0
        for goods_id, category, title in goods:
            if not self.goods_db.check_user_wanted(uid, goods_id):
                self.goods_db.add_wanted_goods(uid, goods_id)
                self.goods_db.increment_likes(goods_id)
                self.goods_db.log_user_goods_action(uid, goods_id, 'want')
                added += 1
                print(f"   ✅ 商品 {goods_id}: {title[:40]}... ({category})")

        print(f"🎉 成功添加 {added} 个想要记录")
        return added

    def precompute_similarity(self):
        """预计算商品-商品相似度表"""
        from src.tools.recommend import RecommendEngine

        print("🔄 开始预计算商品相似度...")
        engine = RecommendEngine(self.goods_db)

        # 获取所有有 embedding 的商品
        all_goods = self.goods_db.get_all_on_sale_embeddings(exclude_uid=None)
        goods_with_emb = [g for g in all_goods if g.get('embedding')]

        if not goods_with_emb:
            print("❌ 没有找到有 embedding 的商品")
            return 0

        print(f"📦 找到 {len(goods_with_emb)} 个有 embedding 的商品")

        # 清空旧表
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("TRUNCATE TABLE goods_similarity")

        count = 0
        total_pairs = len(goods_with_emb) * (len(goods_with_emb) - 1) // 2
        print(f"📊 总共需要计算 {total_pairs} 对商品")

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
                    with self.goods_db.txn() as conn:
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
                        print(f"   📈 已计算 {count} 对相似度")

            if (i + 1) % 10 == 0:
                print(f"   📍 进度: {i + 1}/{len(goods_with_emb)} 个商品")

        print(f"✅ 计算完成，共生成了 {count} 条相似记录")
        return count

    # ==================== 数据备份与恢复 ====================

    def backup_embeddings(self, backup_file=None):
        """
        备份所有商品的 embedding

        Args:
            backup_file: 备份文件路径（默认自动生成）
        """
        if backup_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_file = self.base_dir / f"data/embeddings_backup_{timestamp}.json"

        backup_file = Path(backup_file)
        backup_file.parent.mkdir(parents=True, exist_ok=True)

        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT goods_id, title, category, brand, embedding 
                    FROM goods 
                    WHERE embedding IS NOT NULL
                """)
                rows = cur.fetchall()

        backup_data = []
        for row in rows:
            goods_id, title, category, brand, emb_json = row
            backup_data.append({
                'goods_id': goods_id,
                'title': title,
                'category': category,
                'brand': brand,
                'embedding': json.loads(emb_json) if isinstance(emb_json, str) else emb_json
            })

        with open(backup_file, 'w', encoding='utf-8') as f:
            json.dump(backup_data, f, ensure_ascii=False, indent=2)

        print(f"✅ 已备份 {len(backup_data)} 个商品的 embedding")
        print(f"📁 备份文件: {backup_file}")
        return backup_file

    def restore_embeddings(self, backup_file):
        """
        从备份文件恢复 embedding

        Args:
            backup_file: 备份文件路径
        """
        backup_file = Path(backup_file)
        if not backup_file.exists():
            print(f"❌ 备份文件不存在: {backup_file}")
            return False

        with open(backup_file, 'r', encoding='utf-8') as f:
            backup_data = json.load(f)

        restored = 0
        for item in backup_data:
            goods_id = item['goods_id']
            embedding = item['embedding']
            embedding_json = json.dumps(embedding)

            with self.goods_db.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE goods SET embedding = %s WHERE goods_id = %s",
                        (embedding_json, goods_id)
                    )
                    if cur.rowcount > 0:
                        restored += 1

        print(f"✅ 已恢复 {restored}/{len(backup_data)} 个商品的 embedding")
        return True

    # ==================== 数据统计 ====================

    def show_stats(self):
        """显示数据库统计信息"""
        print("\n" + "=" * 60)
        print("📊 数据库统计信息")
        print("=" * 60)

        # 商品统计
        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT 
                        COUNT(*) as total,
                        SUM(CASE WHEN status = 'on_sale' THEN 1 ELSE 0 END) as on_sale,
                        SUM(CASE WHEN status = 'sold' THEN 1 ELSE 0 END) as sold,
                        SUM(CASE WHEN status = 'off_shelf' THEN 1 ELSE 0 END) as off_shelf,
                        SUM(CASE WHEN embedding IS NOT NULL THEN 1 ELSE 0 END) as has_emb
                    FROM goods
                """)
                row = cur.fetchone()
                print(f"\n📦 商品统计:")
                print(f"   总数: {row[0]}")
                print(f"   在售: {row[1]}")
                print(f"   已售: {row[2]}")
                print(f"   下架: {row[3]}")
                print(f"   有embedding: {row[4]}")

                # 按品类统计
                cur.execute("""
                    SELECT category, COUNT(*) 
                    FROM goods 
                    WHERE category IS NOT NULL AND category != ''
                    GROUP BY category
                    ORDER BY COUNT(*) DESC
                """)
                categories = cur.fetchall()
                if categories:
                    print(f"\n🏷️  品类分布:")
                    for cat, count in categories:
                        print(f"   {cat}: {count}")

                # 用户统计
                cur.execute("""
                    SELECT COUNT(*) FROM user
                """)
                user_count = cur.fetchone()[0]
                print(f"\n👤 用户统计:")
                print(f"   总用户数: {user_count}")

                # 想要记录统计
                cur.execute("""
                    SELECT COUNT(*) FROM user_wanted_goods
                """)
                want_count = cur.fetchone()[0]
                print(f"\n❤️  行为统计:")
                print(f"   想要记录: {want_count}")

                cur.execute("SELECT COUNT(*) FROM user_goods_log")
                log_count = cur.fetchone()[0]
                print(f"   行为日志: {log_count}")

                cur.execute("SELECT COUNT(*) FROM recommend_log")
                rec_log_count = cur.fetchone()[0]
                print(f"   推荐日志: {rec_log_count}")

        print("=" * 60)

    def check_embedding_quality(self):
        """检查 embedding 质量"""
        print("\n🔍 检查 Embedding 质量...")

        from src.tools.recommend import RecommendEngine
        engine = RecommendEngine(self.goods_db)

        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT goods_id, category, embedding 
                    FROM goods 
                    WHERE embedding IS NOT NULL AND category IS NOT NULL
                    LIMIT 20
                """)
                goods = cur.fetchall()

        if len(goods) < 2:
            print("❌ 数据不足，无法检查")
            return

        print(f"📊 抽样检查 {len(goods)} 个商品")

        # 计算同品类和不同品类的平均相似度
        same_category_sims = []
        diff_category_sims = []

        for i, (gid1, cat1, emb1_json) in enumerate(goods):
            emb1 = json.loads(emb1_json) if isinstance(emb1_json, str) else emb1_json
            for j, (gid2, cat2, emb2_json) in enumerate(goods[i + 1:]):
                emb2 = json.loads(emb2_json) if isinstance(emb2_json, str) else emb2_json
                sim = engine.cosine_similarity(emb1, emb2)

                if cat1 == cat2:
                    same_category_sims.append(sim)
                else:
                    diff_category_sims.append(sim)

        if same_category_sims:
            avg_same = sum(same_category_sims) / len(same_category_sims)
            print(f"   同品类平均相似度: {avg_same:.4f} (样本数: {len(same_category_sims)})")

        if diff_category_sims:
            avg_diff = sum(diff_category_sims) / len(diff_category_sims)
            print(f"   不同品类平均相似度: {avg_diff:.4f} (样本数: {len(diff_category_sims)})")

        if same_category_sims and diff_category_sims and avg_same > avg_diff:
            print("   ✅ Embedding 质量良好，同品类相似度高于不同品类")
        else:
            print("   ⚠️  Embedding 质量需要改进")

    # ==================== 批量操作 ====================

    def batch_update_embeddings(self):
        """为所有缺少 embedding 的商品批量补充 embedding"""
        print("🔄 为缺少 embedding 的商品补充向量...")

        # 定义品类基准向量
        category_vectors = {
            "电子产品": 0.9,
            "图书教材": 0.3,
            "生活用品": 0.5,
            "服饰鞋包": 0.7,
            "运动户外": 0.6,
            "数码配件": 0.8,
        }

        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT goods_id, category FROM goods 
                    WHERE status = 'on_sale' AND embedding IS NULL
                """)
                missing = cur.fetchall()

                if not missing:
                    print("✅ 所有商品都有 embedding")
                    return 0

                print(f"📦 找到 {len(missing)} 件缺少 embedding 的商品")

                for goods_id, category in missing:
                    base_val = category_vectors.get(category, 0.5)
                    embedding = []
                    for _ in range(128):
                        val = base_val + random.uniform(-0.2, 0.2)
                        val = max(-1.0, min(1.0, val))
                        embedding.append(val)

                    cur.execute(
                        "UPDATE goods SET embedding = %s WHERE goods_id = %s",
                        (json.dumps(embedding), goods_id)
                    )

                print(f"✅ 已为 {len(missing)} 件商品补充 embedding")
                return len(missing)

    def export_goods_data(self, output_file=None):
        """导出商品数据为 JSON"""
        if output_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = self.base_dir / f"data/goods_export_{timestamp}.json"

        output_file = Path(output_file)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with self.goods_db.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT g.goods_id, g.seller_uid, g.title, g.description, 
                           g.price, g.status, g.likes_count, g.create_time,
                           g.category, g.brand, g.condition_grade, g.colors,
                           u.username as seller_name
                    FROM goods g
                    JOIN user u ON g.seller_uid = u.uid
                """)
                rows = cur.fetchall()

        goods_list = []
        for row in rows:
            goods_list.append({
                'goods_id': row[0],
                'seller_uid': row[1],
                'seller_name': row[11],
                'title': row[2],
                'description': row[3],
                'price': float(row[4]) if row[4] else 0,
                'status': row[5],
                'likes_count': row[6],
                'create_time': str(row[7]) if row[7] else None,
                'category': row[8],
                'brand': row[9],
                'condition_grade': row[10],
                'colors': row[11] if len(row) > 11 else None,
            })

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(goods_list, f, ensure_ascii=False, indent=2)

        print(f"✅ 已导出 {len(goods_list)} 件商品")
        print(f"📁 导出文件: {output_file}")
        return output_file


# ==================== 命令行接口 ====================

def main():
    parser = argparse.ArgumentParser(description='开发者工具 - 常用数据库操作')
    parser.add_argument('--delete-all-goods', action='store_true', help='删除所有商品')
    parser.add_argument('--reset-recommend', action='store_true', help='重置推荐数据')
    parser.add_argument('--fix-status', action='store_true', help='修复商品状态')
    parser.add_argument('--stats', action='store_true', help='显示统计信息')
    parser.add_argument('--check-emb', action='store_true', help='检查 embedding 质量')
    parser.add_argument('--add-behaviors', action='store_true', help='添加测试行为')
    parser.add_argument('--uid', type=int, default=3, help='用户ID（配合 --add-behaviors 使用）')
    parser.add_argument('--num-wants', type=int, default=10, help='想要商品数量（配合 --add-behaviors 使用）')
    parser.add_argument('--precompute-sim', action='store_true', help='预计算相似度')
    parser.add_argument('--backup-emb', action='store_true', help='备份 embedding')
    parser.add_argument('--restore-emb', type=str, help='恢复 embedding（需提供备份文件路径）')
    parser.add_argument('--batch-emb', action='store_true', help='批量补充缺失的 embedding')
    parser.add_argument('--export', action='store_true', help='导出商品数据')
    parser.add_argument('--force', action='store_true', help='跳过确认（危险操作）')

    args = parser.parse_args()

    tools = DeveloperTools()

    with app.app_context():
        if args.delete_all_goods:
            tools.delete_all_goods(confirm=not args.force)

        elif args.reset_recommend:
            tools.reset_recommend_data(confirm=not args.force)

        elif args.fix_status:
            tools.fix_goods_status()

        elif args.stats:
            tools.show_stats()

        elif args.check_emb:
            tools.check_embedding_quality()

        elif args.add_behaviors:
            tools.add_test_behaviors(args.uid, args.num_wants)

        elif args.precompute_sim:
            tools.precompute_similarity()

        elif args.backup_emb:
            tools.backup_embeddings()

        elif args.restore_emb:
            tools.restore_embeddings(args.restore_emb)

        elif args.batch_emb:
            tools.batch_update_embeddings()

        elif args.export:
            tools.export_goods_data()

        else:
            parser.print_help()


if __name__ == "__main__":
    main()