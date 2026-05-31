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

    def add_goods(self, seller_uid, title, description, price, purchase_price=None, goods_id=None):
        with self.txn() as conn:
            with conn.cursor() as cur:
                if goods_id is not None:
                    cur.execute(
                        "INSERT INTO goods (goods_id, seller_uid, title, description, price, purchase_price) "
                        "VALUES (%s, %s, %s, %s, %s, %s)",
                        (goods_id, seller_uid, title, description, price, purchase_price)
                    )
                    inserted_id = goods_id
                else:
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