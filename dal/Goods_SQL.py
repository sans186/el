import json

from .main import MySQL

class Goods(MySQL):
    """商品交易业务"""
    _upgraded = False

    def __init__(self):
        super().__init__()
        if not Goods._upgraded:
            Goods._upgraded = True
            try:
                self.upgrade_db()
            except Exception as e:
                print(f"[upgrade] 自动升级失败（非致命）: {e}")

    def add_goods(self, seller_uid, title, description, price, purchase_price=None):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO goods (seller_uid, title, description, price, purchase_price) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (seller_uid, title, description, price, purchase_price)
                )
                inserted_id = cur.lastrowid
            self._change_user_stat(seller_uid, "goods_on_sale_count", 1, conn)
            print(f"商品 {inserted_id} 发布成功")
            return inserted_id

    def update_goods_status(self, goods_id, new_status):
        """更新商品状态并维护卖家计数。使用 FOR UPDATE 行锁防止并发。"""
        if new_status not in ("on_sale", "sold", "off_shelf"):
            raise ValueError("状态值必须为: on_sale / sold / off_shelf")
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT seller_uid, status FROM goods WHERE goods_id = %s FOR UPDATE",
                    (goods_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"商品 {goods_id} 不存在")
                seller_uid, old_status = row
                if old_status == new_status:
                    return

                cur.execute(
                    "UPDATE goods SET status = %s WHERE goods_id = %s",
                    (new_status, goods_id)
                )

                if old_status == "on_sale":
                    self._change_user_stat(seller_uid, "goods_on_sale_count", -1, conn)
                if new_status == "sold":
                    self._change_user_stat(seller_uid, "goods_sold_count", 1, conn)
                elif new_status == "on_sale":
                    self._change_user_stat(seller_uid, "goods_on_sale_count", 1, conn)

                print(f"商品 {goods_id} 状态更新为 {new_status}")

    # -------------------- 查询方法 --------------------

    @staticmethod
    def _row_to_dict(row, cursor=None):
        """将查询结果行转换为字典（兼容 pymysql tuple 和 remote_mysql Row）"""
        if row is None:
            return None
        if hasattr(row, 'keys'):
            return dict(zip(row.keys(), row.values()))
        if cursor is not None and cursor.description:
            cols = [desc[0] for desc in cursor.description]
            return dict(zip(cols, row))
        return None

    # SQL 查询中统一使用的列
    _SELECT_COLS = (
        "g.goods_id, g.seller_uid, u.username AS seller_name, u.campus, "
        "g.title, g.description, g.price, g.purchase_price, "
        "g.status, g.likes_count, g.create_time "
    )

    def get_goods_by_id(self, goods_id):
        """根据 goods_id 查询单条商品记录，JOIN user 表获取卖家姓名和校区"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {self._SELECT_COLS} "
                    "FROM goods g "
                    "JOIN user u ON g.seller_uid = u.uid "
                    "WHERE g.goods_id = %s",
                    (goods_id,)
                )
                row = cur.fetchone()
                return self._row_to_dict(row, cur)

    def get_goods_list(self, status='on_sale', campus=None, limit=20, offset=0):
        """分页查询商品列表，关联 user 表获取卖家昵称和校区，按发布时间倒序"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                if campus is not None:
                    cur.execute(
                        f"SELECT {self._SELECT_COLS} "
                        "FROM goods g "
                        "JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = %s AND u.campus = %s "
                        "ORDER BY g.create_time DESC "
                        "LIMIT %s OFFSET %s",
                        (status, campus, limit, offset)
                    )
                else:
                    cur.execute(
                        f"SELECT {self._SELECT_COLS} "
                        "FROM goods g "
                        "JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = %s "
                        "ORDER BY g.create_time DESC "
                        "LIMIT %s OFFSET %s",
                        (status, limit, offset)
                    )
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]

    def get_goods_count(self, status='on_sale', campus=None):
        """查询指定状态的商品总数，支持按校区筛选"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                if campus is not None:
                    cur.execute(
                        "SELECT COUNT(*) FROM goods g "
                        "JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = %s AND u.campus = %s",
                        (status, campus)
                    )
                else:
                    cur.execute(
                        "SELECT COUNT(*) FROM goods WHERE status = %s",
                        (status,)
                    )
                row = cur.fetchone()
                return row[0] if row else 0

    def get_user_goods(self, uid, status=None, limit=20, offset=0):
        """获取指定用户的商品列表，可按状态筛选"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                if status is not None:
                    cur.execute(
                        f"SELECT {self._SELECT_COLS} "
                        "FROM goods g "
                        "JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.seller_uid = %s AND g.status = %s "
                        "ORDER BY g.create_time DESC "
                        "LIMIT %s OFFSET %s",
                        (uid, status, limit, offset)
                    )
                else:
                    cur.execute(
                        f"SELECT {self._SELECT_COLS} "
                        "FROM goods g "
                        "JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.seller_uid = %s "
                        "ORDER BY g.create_time DESC "
                        "LIMIT %s OFFSET %s",
                        (uid, limit, offset)
                    )
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]

    def update_goods_info(self, goods_id, title, description, price, purchase_price=None):
        """更新商品基本信息（非状态字段），权限校验由蓝图负责"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET title = %s, description = %s, price = %s, "
                    "purchase_price = %s WHERE goods_id = %s",
                    (title, description, price, purchase_price, goods_id)
                )
                print(f"商品 {goods_id} 信息已更新")

    # -------------------- 想要 / 喜欢数 --------------------

    def increment_likes(self, goods_id):
        """想要数 +1"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET likes_count = likes_count + 1 WHERE goods_id = %s",
                    (goods_id,)
                )
                print(f"商品 {goods_id} 想要数 +1")

    def add_wanted_goods(self, uid, goods_id):
        """用户添加想要商品，已存在则忽略（幂等）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT IGNORE INTO user_wanted_goods (uid, goods_id) VALUES (%s, %s)",
                    (uid, goods_id)
                )
                return cur.rowcount > 0

    def check_user_wanted(self, uid, goods_id):
        """检查用户是否已标记想要该商品"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM user_wanted_goods WHERE uid = %s AND goods_id = %s",
                    (uid, goods_id)
                )
                return cur.fetchone() is not None

    def get_user_wanted_goods(self, uid, limit=20, offset=0):
        """获取用户想要的商品列表"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {self._SELECT_COLS} "
                    "FROM user_wanted_goods w "
                    "JOIN goods g ON w.goods_id = g.goods_id "
                    "JOIN user u ON g.seller_uid = u.uid "
                    "WHERE w.uid = %s "
                    "ORDER BY w.created_at DESC "
                    "LIMIT %s OFFSET %s",
                    (uid, limit, offset)
                )
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]

    # -------------------- AI 标签与 Embedding --------------------

    def update_goods_ai_tags(self, goods_id, category, brand, condition_grade,
                             colors, keywords, ai_summary, embedding):
        """更新商品的 AI 分析标签和向量"""
        embedding_json = json.dumps(embedding) if embedding is not None else None
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET category=%s, brand=%s, condition_grade=%s, "
                    "colors=%s, keywords=%s, ai_summary=%s, embedding=%s "
                    "WHERE goods_id=%s",
                    (category, brand, condition_grade, colors, keywords,
                     ai_summary, embedding_json, goods_id)
                )

    def save_goods_embedding(self, goods_id, embedding_list):
        """仅更新向量字段"""
        embedding_json = json.dumps(embedding_list)
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET embedding = %s WHERE goods_id = %s",
                    (embedding_json, goods_id)
                )

    def get_goods_embedding(self, goods_id):
        """获取单个商品的向量，返回 list 或 None"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT embedding FROM goods WHERE goods_id = %s",
                    (goods_id,)
                )
                row = cur.fetchone()
                if not row:
                    return None
                emb = row[0] if isinstance(row, (tuple, list)) else row.get('embedding') if hasattr(row, 'get') else None
                if emb is None:
                    return None
                if isinstance(emb, str):
                    return json.loads(emb)
                return emb

    def get_all_on_sale_embeddings(self, exclude_uid=None):
        """获取所有在售商品的基本信息+向量，用于推荐计算。排除 exclude_uid 自己的商品。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                if exclude_uid is not None:
                    cur.execute(
                        "SELECT g.goods_id, g.seller_uid, g.title, g.price, "
                        "g.likes_count, g.create_time, g.embedding, g.category, "
                        "g.brand, g.condition_grade, g.colors, g.keywords, g.ai_summary, "
                        "u.username AS seller_name, u.campus "
                        "FROM goods g JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = 'on_sale' AND g.seller_uid != %s",
                        (exclude_uid,)
                    )
                else:
                    cur.execute(
                        "SELECT g.goods_id, g.seller_uid, g.title, g.price, "
                        "g.likes_count, g.create_time, g.embedding, g.category, "
                        "g.brand, g.condition_grade, g.colors, g.keywords, g.ai_summary, "
                        "u.username AS seller_name, u.campus "
                        "FROM goods g JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = 'on_sale'"
                    )
                rows = cur.fetchall()
                result = []
                for row in rows:
                    d = self._row_to_dict(row, cur)
                    if d is None:
                        continue
                    emb = d.get('embedding')
                    if isinstance(emb, str):
                        try:
                            d['embedding'] = json.loads(emb)
                        except (json.JSONDecodeError, TypeError):
                            d['embedding'] = None
                    result.append(d)
                return result

    def get_user_wanted_goods_ids(self, uid):
        """获取用户标记想要的商品 goods_id 列表"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT goods_id FROM user_wanted_goods WHERE uid = %s",
                    (uid,)
                )
                return [row[0] if isinstance(row, (tuple, list)) else row['goods_id']
                        for row in cur.fetchall()]

    def log_user_goods_action(self, uid, goods_id, action):
        """写入用户行为日志（view/click/want），失败不抛异常"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO user_goods_log (uid, goods_id, action) VALUES (%s, %s, %s)",
                        (uid, goods_id, action)
                    )
        except Exception:
            pass  # 行为日志写入失败不影响主流程

    def delete_goods(self, goods_id):
        """硬删除商品记录（需先下架）。CASCADE 自动清理 user_wanted_goods 和 user_goods_log。
        若商品仍为 on_sale 状态（补偿删除场景），同步还原 goods_on_sale_count。"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT seller_uid, status FROM goods WHERE goods_id = %s FOR UPDATE",
                    (goods_id,)
                )
                row = cur.fetchone()
                if not row:
                    raise ValueError(f"商品 {goods_id} 不存在")
                seller_uid, status = row

                cur.execute("DELETE FROM goods WHERE goods_id = %s", (goods_id,))

                # 补偿删除场景：商品可能仍为 on_sale（如 create_goods 中图片保存失败 / AI 校验不通过）
                if status == "on_sale":
                    self._change_user_stat(seller_uid, "goods_on_sale_count", -1, conn)

                print(f"商品 {goods_id} 已永久删除")

    def log_recommend(self, uid, goods_id, position, score):
        """记录推荐展示"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO recommend_log (uid, goods_id, position, score) VALUES (%s, %s, %s, %s)",
                        (uid, goods_id, position, score)
                    )
        except Exception as e:
            print(f"记录推荐日志失败: {e}")

    def log_click(self, uid, goods_id):
        """记录用户点击推荐商品（可由前端调用）"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE recommend_log SET is_clicked = TRUE, clicked_at = NOW() "
                        "WHERE uid = %s AND goods_id = %s AND is_clicked = FALSE ORDER BY created_at DESC LIMIT 1",
                        (uid, goods_id)
                    )
        except Exception:
            pass

    def get_user_public_goods(self, uid, limit=20):
        """获取某用户正在出售的商品（公开，供他人主页查看）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT g.goods_id, g.title, g.price, g.likes_count, "
                    "g.create_time "
                    "FROM goods g "
                    "WHERE g.seller_uid = %s AND g.status = 'on_sale' "
                    "ORDER BY g.create_time DESC "
                    "LIMIT %s",
                    (uid, limit))
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]

    # -------------------- 搜索历史 --------------------

    def save_search_history(self, uid, keyword):
        """保存用户搜索记录"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO search_history (uid, keyword) VALUES (%s, %s)",
                    (uid, keyword)
                )

    def get_user_search_history(self, uid, limit=10):
        """获取用户最近的搜索历史（去重）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT keyword FROM search_history "
                    "WHERE uid = %s "
                    "GROUP BY keyword "
                    "ORDER BY MAX(created_at) DESC "
                    "LIMIT %s",
                    (uid, limit)
                )
                return [row[0] if isinstance(row, (tuple, list)) else row['keyword']
                        for row in cur.fetchall()]

    def clear_user_search_history(self, uid):
        """清空用户的搜索历史"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM search_history WHERE uid = %s", (uid,))

    def get_hot_keywords(self, limit=10, days=7):
        """获取最近N天的热门搜索关键词（按搜索次数排序）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT keyword, COUNT(*) AS cnt FROM search_history "
                    "WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s DAY) "
                    "GROUP BY keyword "
                    "ORDER BY cnt DESC "
                    "LIMIT %s",
                    (days, limit)
                )
                return [{"keyword": row[0] if isinstance(row, (tuple, list)) else row['keyword'],
                         "count": row[1] if isinstance(row, (tuple, list)) else row['cnt']}
                        for row in cur.fetchall()]

    def get_hot_goods(self, limit=20, campus=None):
        """获取热门商品（按点赞数排序）"""
        with self.txn() as conn:
            with conn.cursor() as cur:
                if campus is not None:
                    cur.execute("""
                        SELECT g.*, u.username as seller_name
                        FROM goods g
                        JOIN user u ON g.seller_uid = u.uid
                        WHERE g.status = 'on_sale' AND u.campus = %s
                        ORDER BY g.likes_count DESC, g.create_time DESC
                        LIMIT %s
                    """, (campus, limit))
                else:
                    cur.execute("""
                        SELECT g.*, u.username as seller_name
                        FROM goods g
                        JOIN user u ON g.seller_uid = u.uid
                        WHERE g.status = 'on_sale'
                        ORDER BY g.likes_count DESC, g.create_time DESC
                        LIMIT %s
                    """, (limit,))
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]