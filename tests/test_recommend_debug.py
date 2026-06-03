# tests/test_recommend_debug.py
import os
import sys
import json

os.environ["TESTING"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.app import app
from dal.Goods_SQL import Goods


def check_recommend_response():
    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess['login'] = True
            sess['uid'] = 3

        response = client.get('/goods/recommend?page=1&per_page=5')
        data = response.get_json()

        print("=== 推荐接口响应 ===")
        print(f"code: {data['code']}")

        if data['code'] == 0:
            items = data['data']
            print(f"返回 {len(items)} 件商品\n")

            for i, item in enumerate(items, 1):
                print(f"{i}. {item['title'][:50]}")
                print(f"   category: {item.get('category', 'N/A')}")
                print(f"   score: {item.get('score', 'N/A')}")
                print(f"   similarity: {item.get('similarity', 'N/A')}")
                print(f"   likes_count: {item.get('likes_count', 0)}")
                print(f"   create_time: {item.get('create_time', 'N/A')}")
                print()


if __name__ == "__main__":
    check_recommend_response()