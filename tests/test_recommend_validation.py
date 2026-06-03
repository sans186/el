import os
import sys

# 设置测试模式
os.environ["TESTING"] = "1"

# 将项目根目录加入路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.app import create_app
from dal.Goods_SQL import Goods


def test_recommend_api():
    """测试推荐接口排序是否合理"""
    app = create_app()

    with app.test_client() as client:
        # 先登录（使用 uid=3 对应的账号）
        with client.session_transaction() as sess:
            sess['login'] = True
            sess['uid'] = 3

        # 调用推荐接口 - 注意加上 /goods 前缀
        response = client.get('/goods/recommend?page=1&per_page=20')

        print(f"\n响应状态码: {response.status_code}")

        if response.status_code != 200:
            print(f"响应内容: {response.get_data(as_text=True)}")
            return

        data = response.get_json()

        if data['code'] == 0:
            items = data['data']
            print(f"\n✅ 推荐接口返回 {len(items)} 件商品")

            if items:
                print("\n前5件推荐商品：")
                for i, item in enumerate(items[:5], 1):
                    title = item.get('title', '未知')
                    category = item.get('category', '未知')
                    score = item.get('score', 'N/A')
                    print(f"  {i}. {title[:50]} | 品类: {category} | 分数: {score}")

                # 检查是否按分数降序排列
                scores = [item.get('score', 0) for item in items if 'score' in item]
                if scores:
                    is_descending = all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1))
                    print(f"\n排序检查: {'✅ 降序排列' if is_descending else '❌ 不是降序排列'}")
            else:
                print("\n⚠️ 推荐接口返回空列表")
        else:
            print(f"推荐接口错误: {data.get('message')}")


def test_list_api():
    """测试普通商品列表接口"""
    app = create_app()

    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess['login'] = True
            sess['uid'] = 3

        # 注意加上 /goods 前缀
        response = client.get('/goods/list?page=1&per_page=10')
        print(f"\n列表接口状态码: {response.status_code}")

        if response.status_code == 200:
            data = response.get_json()
            if data['code'] == 0:
                items = data['data']
                total = data.get('total', 0)
                print(f"✅ 列表接口返回 {len(items)} 件商品，总数: {total}")

                if items:
                    print("\n前3件商品：")
                    for i, item in enumerate(items[:3], 1):
                        print(f"  {i}. {item['title'][:50]}")
            else:
                print(f"列表接口错误: {data.get('message')}")
        else:
            print(f"响应内容: {response.get_data(as_text=True)}")


def test_detail_api():
    """测试商品详情和相似推荐"""
    app = create_app()
    goods_db = Goods()

    # 获取一个测试商品
    with goods_db.txn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT goods_id, title FROM goods WHERE title LIKE '[测试]%' LIMIT 1")
            row = cur.fetchone()
            if not row:
                print("未找到测试商品")
                return
            goods_id = row[0]
            print(f"\n测试商品: {row[1][:60]} (ID: {goods_id})")

    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess['login'] = True
            sess['uid'] = 3

        # 注意加上 /goods 前缀
        response = client.get(f'/goods/{goods_id}')
        print(f"详情接口状态码: {response.status_code}")

        if response.status_code == 200:
            data = response.get_json()
            if data['code'] == 0:
                goods_data = data['data']
                similar = goods_data.get('similar_goods', [])
                print(f"✅ 商品: {goods_data.get('title', '未知')[:50]}")
                print(f"   品类: {goods_data.get('category', '未知')}")
                print(f"   品牌: {goods_data.get('brand', '未知')}")
                print(f"   相似推荐: {len(similar)} 件")

                if similar:
                    print("\n相似商品（前3件）：")
                    for i, item in enumerate(similar[:3], 1):
                        sim = item.get('similarity', 'N/A')
                        print(f"  {i}. {item['title'][:40]} | 相似度: {sim}")
            else:
                print(f"详情接口错误: {data.get('message')}")
        else:
            print(f"响应内容: {response.get_data(as_text=True)}")


if __name__ == '__main__':
    print("=== 测试商品列表接口 ===")
    test_list_api()

    print("\n=== 测试推荐接口 ===")
    test_recommend_api()

    print("\n=== 测试商品详情 + 相似推荐 ===")
    test_detail_api()