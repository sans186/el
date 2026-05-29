from .main import MySQL


class Goods(MySQL):
    """商品交易业务"""

    def __init__(self):
        super().__init__()

    def add_goods(self, seller_uid, title, description, price):
        """发布商品，同时 +1 在售计数。"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO goods (seller_uid, title, description, price) "
                    "VALUES (%s, %s, %s, %s)",
                    (seller_uid, title, description, price)
                )
                goods_id = cur.lastrowid
                self._change_user_stat(seller_uid, "goods_on_sale_count", 1, conn)
                conn.commit()
                print(f"商品 {goods_id} 发布成功")
                return goods_id
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"商品发布失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def update_goods_status(self, goods_id, new_status):
        """更新商品状态并维护卖家计数。使用 FOR UPDATE 行锁防止并发。"""
        if new_status not in ("on_sale", "sold", "off_shelf"):
            raise ValueError("状态值必须为: on_sale / sold / off_shelf")
        conn = None
        try:
            conn = self.connect()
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

                conn.commit()
                print(f"商品 {goods_id} 状态更新为 {new_status}")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"商品状态更新失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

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

    def get_goods_by_id(self, goods_id):
        """根据 goods_id 查询单条商品记录，返回字典"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT goods_id, seller_uid, title, description, price, status, create_time "
                    "FROM goods WHERE goods_id = %s",
                    (goods_id,)
                )
                row = cur.fetchone()
                return self._row_to_dict(row, cur)
        except Exception as e:
            print(f"查询商品失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_goods_detail(self, goods_id):
        """查询商品详情，关联 user 表获取卖家昵称"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT g.goods_id, g.seller_uid, u.username AS seller_name, "
                    "g.title, g.description, g.price, g.status, g.create_time "
                    "FROM goods g "
                    "JOIN user u ON g.seller_uid = u.uid "
                    "WHERE g.goods_id = %s",
                    (goods_id,)
                )
                row = cur.fetchone()
                return self._row_to_dict(row, cur)
        except Exception as e:
            print(f"查询商品详情失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def get_goods_list(self, status, limit, offset):
        """分页查询商品列表，关联 user 表获取卖家昵称，按发布时间倒序"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT g.goods_id, g.seller_uid, u.username AS seller_name, "
                    "g.title, g.description, g.price, g.create_time "
                    "FROM goods g "
                    "JOIN user u ON g.seller_uid = u.uid "
                    "WHERE g.status = %s "
                    "ORDER BY g.create_time DESC "
                    "LIMIT %s OFFSET %s",
                    (status, limit, offset)
                )
                rows = cur.fetchall()
                return [self._row_to_dict(row, cur) for row in rows]
        except Exception as e:
            print(f"查询商品列表失败: {e}")
            raise
        finally:
            if conn:
                conn.close()

    def update_goods_info(self, goods_id, title, description, price):
        """更新商品基本信息（非状态字段）"""
        conn = None
        try:
            conn = self.connect()
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE goods SET title = %s, description = %s, price = %s "
                    "WHERE goods_id = %s",
                    (title, description, price, goods_id)
                )
                conn.commit()
                print(f"商品 {goods_id} 信息已更新")
        except Exception as e:
            if conn:
                conn.rollback()
            print(f"商品信息更新失败: {e}")
            raise
        finally:
            if conn:
                conn.close()
