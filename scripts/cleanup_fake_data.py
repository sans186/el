#!/usr/bin/env python
"""
清理数据库中的脚本生成假数据，保留开发者发布的真实数据。

使用方法：
    python scripts/cleanup_fake_data.py          # 只查看统计，不删除
    python scripts/cleanup_fake_data.py --do-it  # 执行清理
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dal import MySQL

db = MySQL()

# 假数据识别规则
FAKE_RULES = {
    'goods': {
        'where': "title LIKE '[测试]%' OR description LIKE '%测试商品%'",
    },
}

# 需要统计/清理的表（按依赖顺序排列，先子表后主表）
ALL_TABLES = [
    # 商品相关
    'user_goods_log', 'recommend_log', 'user_wanted_goods',
    'goods_similarity', 'goods',
    # 认领相关
    'user_claim_found', 'user_claim_lost',
    'match_result',
    # 聊天相关
    'messages', 'conversation_participants', 'conversations',
    # 失物/招领
    'claim_request',
    'station_item_log',
    'lost_item', 'found_item',
    # 系统
    'feedback_replies', 'feedback',
    'search_history', 'credit_log',
    # 用户
    'station_managers', 'user_roles',
    'user', 'account',
]


def query(sql, args=None):
    """执行 SELECT 查询"""
    with db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.fetchall()


def execute(sql, args=None):
    """执行非查询 SQL"""
    with db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, args)
            return cur.rowcount


def show_diagnostics():
    """显示所有表的记录数和关键信息"""
    print("\n" + "=" * 70)
    print("[STATS] Database Current State")
    print("=" * 70)

    for table in ALL_TABLES:
        try:
            count = query(f"SELECT COUNT(*) FROM {table}")[0][0]
            print(f"  {table:<30} {count:>6} rows")
        except Exception as e:
            print(f"  {table:<30} {'(table not found or query failed)':>16}")

    # 详细诊断
    print("\n" + "-" * 70)
    print("[ANALYSIS] Fake Data Detail")
    print("-" * 70)

    # goods 中的假数据
    try:
        fake_goods = query(
            "SELECT goods_id, seller_uid, title FROM goods "
            "WHERE title LIKE '[%]%' OR description LIKE '%test%' OR description LIKE '%fake%'"
        )
        print(f"\n[FAKE] Suspicious goods: {len(fake_goods)}")
        for g in fake_goods[:10]:
            print(f"   goods_id={g[0]} seller={g[1]} title={g[2][:60]}")
    except Exception as e:
        print(f"   Query failed: {e}")

    # 真实商品
    try:
        real_goods = query(
            "SELECT goods_id, seller_uid, title FROM goods "
            "WHERE title NOT LIKE '[%]%' AND (description NOT LIKE '%test%' OR description IS NULL)"
        )
        print(f"\n[REAL] Real goods: {len(real_goods)}")
        for g in real_goods[:20]:
            print(f"   goods_id={g[0]} seller={g[1]} title={g[2][:60]}")
    except Exception as e:
        print(f"   Query failed: {e}")

    # 各表用户分布
    print("\n" + "-" * 70)
    print("[USERS] User/Account Data")
    print("-" * 70)
    try:
        users = query("SELECT uid, username, campus, credit_score FROM user")
        print(f"\n  user table: {len(users)} people")
        for u in users:
            print(f"    uid={u[0]} name={u[1]} campus={u[2]} credit={u[3]}")
    except Exception as e:
        print(f"  Query failed: {e}")

    try:
        accounts = query("SELECT uid, email, phone_number FROM account")
        print(f"\n  account table: {len(accounts)} people")
        for a in accounts:
            print(f"    uid={a[0]} email={a[1]} phone={a[2]}")
    except Exception as e:
        print(f"  Query failed: {e}")

    # found_item / lost_item
    print("\n" + "-" * 70)
    print("[ITEMS] Found/Lost Data")
    print("-" * 70)
    try:
        found = query(
            "SELECT found_id, finder_uid, description, status FROM found_item"
        )
        print(f"\n  found_item: {len(found)} rows")
        for f in found:
            print(f"    found_id={f[0]} finder={f[1]} status={f[3]} desc={str(f[2])[:50]}")
    except Exception as e:
        print(f"  Query failed: {e}")

    try:
        lost = query(
            "SELECT lost_id, owner_uid, description, status FROM lost_item"
        )
        print(f"\n  lost_item: {len(lost)} rows")
        for l in lost:
            print(f"    lost_id={l[0]} owner={l[1]} status={l[3]} desc={str(l[2])[:50]}")
    except Exception as e:
        print(f"  Query failed: {e}")

    # chat / conversations
    print("\n" + "-" * 70)
    print("[CHAT] Conversation Data")
    print("-" * 70)
    try:
        convs = query("SELECT COUNT(*) FROM conversations")[0][0]
        msgs = query("SELECT COUNT(*) FROM messages")[0][0]
        print(f"  conversations: {convs}, messages: {msgs}")
    except Exception as e:
        print(f"  Query failed: {e}")


def do_cleanup(dry_run=True):
    """执行清理操作"""

    def safe_execute(sql, args=None):
        try:
            return execute(sql, args)
        except Exception as e:
            print(f"  ⚠️  执行失败: {e}")
            return 0

    total_deleted = 0

    # 1. 识别假商品 ID
    fake_goods = query(
        "SELECT goods_id FROM goods "
        "WHERE title LIKE '[测试]%' OR description LIKE '%测试商品%'"
    )
    fake_goods_ids = [row[0] for row in fake_goods]
    print(f"\nFound {len(fake_goods_ids)} fake goods: {fake_goods_ids}")

    if dry_run:
        print("\n[DRY RUN] -- Preview only, no actual deletion.")
    else:
        print("\n[DELETE] Starting deletion...")

    # 2. 按依赖顺序删除相关表数据
    cleanup_steps = []

    if fake_goods_ids:
        # 商品相关的子表
        for table, id_col in [
            ('user_goods_log', 'goods_id'),
            ('recommend_log', 'goods_id'),
            ('user_wanted_goods', 'goods_id'),
            ('goods_similarity', 'goods_id'),
        ]:
            for gid in fake_goods_ids:
                cleanup_steps.append((table, f"DELETE FROM {table} WHERE {id_col} = %s", (gid,)))

        # goods_similarity 还需要清 similar_goods_id 方向
        for gid in fake_goods_ids:
            cleanup_steps.append(('goods_similarity', f"DELETE FROM goods_similarity WHERE similar_goods_id = %s", (gid,)))

    # 3. 清空所有纯日志/相似度/行为表（这些全是脚本生成的，开发者不会产生这些数据）
    for table in ['user_goods_log', 'recommend_log', 'user_wanted_goods', 'goods_similarity']:
        count = query(f"SELECT COUNT(*) FROM {table}")[0][0]
        if count > 0:
            if not dry_run:
                n = safe_execute(f"DELETE FROM {table}")
                print(f"  Cleared {table}: deleted {n} rows")
                total_deleted += n
            else:
                print(f"  [DRY RUN] Would clear {table}: {count} rows")

    # 4. 删除假商品本身
    if fake_goods_ids and not dry_run:
        # 先删除关联图片文件
        for gid in fake_goods_ids:
            import shutil
            from pathlib import Path
            # 查找所有用户的商品图片目录
            base = Path(__file__).resolve().parent.parent / "static" / "users"
            if base.exists():
                for user_dir in base.iterdir():
                    if user_dir.is_dir():
                        img_dir = user_dir / "upload" / "goods" / str(gid)
                        if img_dir.exists():
                            shutil.rmtree(img_dir, ignore_errors=True)
                            print(f"  删除图片目录: {img_dir}")

        n = safe_execute(
            "DELETE FROM goods WHERE title LIKE '[%]%' OR description LIKE '%test%' OR description LIKE '%fake%'"
        )
        print(f"  Deleted fake goods: {n} rows")
        total_deleted += n
    elif fake_goods_ids:
        print(f"  [DRY RUN] Would delete {len(fake_goods_ids)} fake goods (goods_id: {fake_goods_ids})")

    # 5. 清理其他可能残留的脚本生成数据
    # 清空 search_history (搜索历史也是测试数据)
    count = query("SELECT COUNT(*) FROM search_history")[0][0]
    if count > 0:
        if not dry_run:
            n = safe_execute("DELETE FROM search_history")
            print(f"  Cleared search_history: {n} rows")
            total_deleted += n
        else:
            print(f"  [DRY RUN] Would clear search_history: {count} rows")

    # 6. 重置所有用户的商品相关统计（重新计算）
    if not dry_run:
        safe_execute(
            "UPDATE user SET goods_on_sale_count = 0, goods_sold_count = 0"
        )
        safe_execute(
            "UPDATE user u SET goods_on_sale_count = ("
            "  SELECT COUNT(*) FROM goods g WHERE g.seller_uid = u.uid AND g.status = 'on_sale'"
            ")"
        )
        safe_execute(
            "UPDATE user u SET goods_sold_count = ("
            "  SELECT COUNT(*) FROM goods g WHERE g.seller_uid = u.uid AND g.status = 'sold'"
            ")"
        )
        print("  Recalculated user goods stats")
    else:
        print("  [DRY RUN] Would recalculate user goods stats")

    print(f"\n{'[DRY RUN] Done' if dry_run else '[DONE] Cleanup complete'}，{'would delete' if dry_run else 'deleted'} {total_deleted} rows total")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Clean up fake database data')
    parser.add_argument('--do-it', action='store_true', help='Actually execute deletion (default: preview only)')
    args = parser.parse_args()

    show_diagnostics()

    if args.do_it:
        confirm = input("\n[WARNING] Type 'yes' to confirm cleanup: ")
        if confirm.lower() == 'yes':
            do_cleanup(dry_run=False)
            print("\nAfter cleanup:")
            show_diagnostics()
        else:
            print("[CANCEL] Aborted")
    else:
        do_cleanup(dry_run=True)
        print("\n[HINT] Use --do-it to actually execute cleanup")
