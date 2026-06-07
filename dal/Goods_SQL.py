import json

from . import MySQL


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

    # ==================== 自动建表 / 升级 ====================
    def upgrade_db(self):
        """建表 + 创建必要的索引（幂等）"""
        super().upgrade_db()
        with self.txn() as conn:
            with conn.cursor() as cur:
                # 全文索引（用于搜索）
                try:
                    cur.execute("""
                        CREATE FULLTEXT INDEX IF NOT EXISTS ft_goods_title_desc
                        ON goods (title, description)
                    """)
                    print("[upgrade] 全文索引 ft_goods_title_desc 已创建或已存在")
                except Exception as e:
                    print(f"[upgrade] 全文索引创建失败（可忽略）: {e}")
                # 商品列表查询核心索引：覆盖 WHERE status + ORDER BY create_time
                try:
                    cur.execute("""
                        CREATE INDEX idx_goods_status_create_time
                        ON goods (status, create_time DESC)
                    """)
                    print("[upgrade] 复合索引 idx_goods_status_create_time 已创建或已存在")
                except Exception as e:
                    print(f"[upgrade] 复合索引创建失败（可忽略）: {e}")
                # user 表 campus 索引（用于 JOIN 时按校区筛选）
                try:
                    cur.execute("""
                        CREATE INDEX idx_user_campus ON user (campus)
                    """)
                    print("[upgrade] 索引 idx_user_campus 已创建或已存在")
                except Exception as e:
                    print(f"[upgrade] 索引创建失败（可忽略）: {e}")

    # ==================== CRUD ====================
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

    # ==================== 查询辅助 ====================
    @staticmethod
    def _row_to_dict(row, cursor=None):
        """将查询结果行转换为字典"""
        if row is None:
            return None
        if hasattr(row, 'keys'):
            return dict(zip(row.keys(), row.values()))
        if cursor is not None and cursor.description:
            cols = [desc[0] for desc in cursor.description]
            return dict(zip(cols, row))
        return None

    @staticmethod
    def _build_goods_where(status, campus=None, category=None):
        """构建商品列表查询的 WHERE 子句，返回 (where_clause, params)"""
        conditions = ["g.status = %s"]
        params = [status]
        if campus is not None:
            conditions.append("u.campus = %s")
            params.append(campus)
        if category is not None:
            conditions.append("g.category = %s")
            params.append(category)
        return " AND ".join(conditions), params

    @staticmethod
    def _parse_embedding(d):
        """将行字典中的 embedding 从 JSON 字符串解析为 Python 对象"""
        emb = d.get('embedding')
        if isinstance(emb, str):
            try:
                d['embedding'] = json.loads(emb)
            except (json.JSONDecodeError, TypeError):
                d['embedding'] = None
        return d

    _SELECT_COLS = (
        "g.goods_id, g.seller_uid, u.username AS seller_name, u.campus, u.credit_score, "
        "g.title, g.description, g.price, g.purchase_price, "
        "g.status, g.likes_count, g.create_time "
    )

    def get_goods_by_id(self, goods_id):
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

    def get_goods_list(self, status='on_sale', campus=None, category=None, limit=20, offset=0):
        with self.txn() as conn:
            with conn.cursor() as cur:
                where_clause, params = self._build_goods_where(status, campus, category)
                cur.execute(
                    f"SELECT {self._SELECT_COLS} "
                    "FROM goods g "
                    "JOIN user u ON g.seller_uid = u.uid "
                    f"WHERE {where_clause} "
                    "ORDER BY g.create_time DESC "
                    "LIMIT %s OFFSET %s",
                    (*params, limit, offset)
                )
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]

    def get_goods_count(self, status='on_sale', campus=None, category=None):
        with self.txn() as conn:
            with conn.cursor() as cur:
                where_clause, params = self._build_goods_where(status, campus, category)
                cur.execute(
                    "SELECT COUNT(*) FROM goods g "
                    "JOIN user u ON g.seller_uid = u.uid "
                    f"WHERE {where_clause}",
                    params
                )
                row = cur.fetchone()
                return row[0] if row else 0

    def get_user_goods(self, uid, status=None, limit=20, offset=0):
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
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET title = %s, description = %s, price = %s, "
                    "purchase_price = %s WHERE goods_id = %s",
                    (title, description, price, purchase_price, goods_id)
                )
                print(f"商品 {goods_id} 信息已更新")

    # ==================== 想要 / 喜欢数 ====================
    def increment_likes(self, goods_id):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET likes_count = likes_count + 1 WHERE goods_id = %s",
                    (goods_id,)
                )
                print(f"商品 {goods_id} 想要数 +1")

    def add_wanted_goods(self, uid, goods_id):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT IGNORE INTO user_wanted_goods (uid, goods_id) VALUES (%s, %s)",
                    (uid, goods_id)
                )
                return cur.rowcount > 0

    def check_user_wanted(self, uid, goods_id):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT 1 FROM user_wanted_goods WHERE uid = %s AND goods_id = %s",
                    (uid, goods_id)
                )
                return cur.fetchone() is not None

    def get_user_wanted_goods(self, uid, limit=20, offset=0):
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

    # ==================== AI 标签与 Embedding ====================
    def update_goods_ai_tags(self, goods_id, category, brand, condition_grade,
                             colors, keywords, ai_summary, embedding):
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

    def update_goods_first_image(self, goods_id, first_image):
        """更新商品首图路径（列不存在时静默跳过）"""
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "UPDATE goods SET first_image = %s WHERE goods_id = %s",
                        (first_image, goods_id)
                    )
        except Exception:
            pass  # first_image 列尚未创建时降级

    def save_goods_embedding(self, goods_id, embedding_list):
        embedding_json = json.dumps(embedding_list)
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET embedding = %s WHERE goods_id = %s",
                    (embedding_json, goods_id)
                )

    def get_goods_embedding(self, goods_id):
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

    def get_all_on_sale_embeddings(self, exclude_uid=None, limit=2000):
        with self.txn() as conn:
            with conn.cursor() as cur:
                if exclude_uid is not None:
                    cur.execute(
                        "SELECT g.goods_id, g.seller_uid, g.title, g.price, "
                        "g.likes_count, g.create_time, g.embedding, g.category, "
                        "g.brand, g.condition_grade, g.colors, g.keywords, g.ai_summary, "
                        "u.username AS seller_name, u.campus, u.credit_score "
                        "FROM goods g JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = 'on_sale' AND g.seller_uid != %s "
                        "ORDER BY g.create_time DESC "
                        "LIMIT %s",
                        (exclude_uid, limit)
                    )
                else:
                    cur.execute(
                        "SELECT g.goods_id, g.seller_uid, g.title, g.price, "
                        "g.likes_count, g.create_time, g.embedding, g.category, "
                        "g.brand, g.condition_grade, g.colors, g.keywords, g.ai_summary, "
                        "u.username AS seller_name, u.campus, u.credit_score "
                        "FROM goods g JOIN user u ON g.seller_uid = u.uid "
                        "WHERE g.status = 'on_sale' "
                        "ORDER BY g.create_time DESC "
                        "LIMIT %s",
                        (limit,)
                    )
                return [self._parse_embedding(self._row_to_dict(row, cur))
                        for row in cur.fetchall() if self._row_to_dict(row, cur) is not None]

    def get_user_wanted_goods_ids(self, uid):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT goods_id FROM user_wanted_goods WHERE uid = %s",
                    (uid,)
                )
                return [row[0] if isinstance(row, (tuple, list)) else row['goods_id']
                        for row in cur.fetchall()]

    def get_collaborative_similarities_batch(self, seed_id, candidate_ids):
        """批量获取协同相似度，一次查询替代 N 次单条查询。返回 {candidate_id: similarity}"""
        if not candidate_ids:
            return {}
        with self.txn() as conn:
            with conn.cursor() as cur:
                placeholders = ','.join(['%s'] * len(candidate_ids))
                cur.execute(
                    f"SELECT similar_goods_id, similarity FROM goods_similarity "
                    f"WHERE goods_id = %s AND similar_goods_id IN ({placeholders})",
                    (seed_id, *candidate_ids)
                )
                result = {}
                for row in cur.fetchall():
                    cid = row[0] if isinstance(row, (tuple, list)) else row['similar_goods_id']
                    sim = row[1] if isinstance(row, (tuple, list)) else row['similarity']
                    result[cid] = float(sim)
                return result

    def log_user_goods_action(self, uid, goods_id, action):
        try:
            with self.txn() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO user_goods_log (uid, goods_id, action) VALUES (%s, %s, %s)",
                        (uid, goods_id, action)
                    )
        except Exception:
            pass

    def delete_goods(self, goods_id):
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

                if status == "on_sale":
                    self._change_user_stat(seller_uid, "goods_on_sale_count", -1, conn)

                print(f"商品 {goods_id} 已永久删除")

    def log_recommend(self, uid, goods_id, position, score):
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

    # ==================== 搜索历史 ====================
    def save_search_history(self, uid, keyword):
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO search_history (uid, keyword) VALUES (%s, %s)",
                    (uid, keyword)
                )

    def get_user_search_history(self, uid, limit=10):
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
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM search_history WHERE uid = %s", (uid,))

    def get_hot_keywords(self, limit=10, days=7):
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

    # ==================== 新增：高性能关键词搜索 ====================
    _fulltext_available = None  # None=未探测, True=可用, False=不可用

    def search_goods_by_keyword(self, keyword, limit=500):
        """
        使用全文索引搜索在售商品，返回匹配列表（最多 limit 条），并带上 title_match 标记。
        优先 FULLTEXT，不可用时自动回退到 LIKE（首次探测后缓存结果）。
        """
        # 已探测过不可用，直接走 LIKE
        if Goods._fulltext_available is False:
            return self._search_by_like(keyword, limit)

        # 优先尝试 MATCH ... AGAINST
        if Goods._fulltext_available is None or Goods._fulltext_available:
            try:
                with self.txn() as conn:
                    with conn.cursor() as cur:
                        cur.execute("""
                            SELECT g.goods_id, g.seller_uid, g.title, g.description, g.price,
                                   g.purchase_price, g.status, g.likes_count, g.create_time,
                                   g.embedding, u.username, u.campus, u.credit_score,
                                   MATCH(g.title, g.description) AGAINST(%s IN NATURAL LANGUAGE MODE) AS relevance,
                                   IF(g.title LIKE CONCAT('%%', %s, '%%'), 1, 0) AS title_match
                            FROM goods g
                            JOIN user u ON g.seller_uid = u.uid
                            WHERE g.status = 'on_sale'
                              AND MATCH(g.title, g.description) AGAINST(%s IN NATURAL LANGUAGE MODE)
                            ORDER BY relevance DESC
                            LIMIT %s
                        """, (keyword, keyword, keyword, limit))
                        rows = cur.fetchall()
                        Goods._fulltext_available = True
                        result = []
                        for row in rows:
                            d = self._parse_embedding(self._row_to_dict(row, cur))
                            d['title_match'] = bool(d.get('title_match', 0))
                            result.append(d)
                        return result
            except Exception:
                Goods._fulltext_available = False

        # 回退到 LIKE
        return self._search_by_like(keyword, limit)

    def _search_by_like(self, keyword, limit):
        """LIKE 模糊匹配回退方案"""
        like = f"%{keyword}%"
        with self.txn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT g.goods_id, g.seller_uid, g.title, g.description, g.price,
                           g.purchase_price, g.status, g.likes_count, g.create_time,
                           g.embedding, u.username, u.campus, u.credit_score,
                           0 AS relevance,
                           IF(g.title LIKE %s, 1, 0) AS title_match
                    FROM goods g
                    JOIN user u ON g.seller_uid = u.uid
                    WHERE g.status = 'on_sale'
                      AND (g.title LIKE %s OR g.description LIKE %s)
                    ORDER BY g.create_time DESC
                    LIMIT %s
                """, (like, like, like, limit))
                rows = cur.fetchall()
                result = []
                for row in rows:
                    d = self._parse_embedding(self._row_to_dict(row, cur))
                    d['title_match'] = bool(d.get('title_match', 0))
                    result.append(d)
                return result