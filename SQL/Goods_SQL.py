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
