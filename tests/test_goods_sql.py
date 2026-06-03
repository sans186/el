# tests/test_goods_sql.py
import unittest
from dal.Goods_SQL import save_goods_embedding, get_goods_embedding
from dal.main import txn

class TestGoodsSQL(unittest.TestCase):

    def test_save_and_get_embedding(self):
        test_goods_id = 99999
        test_embedding = [0.1] * 128

        with txn() as cursor:
            cursor.execute("DELETE FROM goods WHERE goods_id = %s", (test_goods_id,))
            cursor.execute("""
                INSERT INTO goods (goods_id, title, price, uid, status)
                VALUES (%s, %s, %s, %s, 'on_sale')
            """, (test_goods_id, "测试商品", 100, 1))

        save_goods_embedding(test_goods_id, test_embedding)
        emb = get_goods_embedding(test_goods_id)
        self.assertEqual(emb, test_embedding)

        with txn() as cursor:
            cursor.execute("DELETE FROM goods WHERE goods_id = %s", (test_goods_id,))

if __name__ == '__main__':
    unittest.main()
