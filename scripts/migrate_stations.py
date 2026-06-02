"""
将 data/offline_stations.json 中的站点数据迁移到数据库 stations 表
同时插入默认角色数据

用法: python scripts/migrate_stations.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from SQL.main import MySQL


def migrate():
    db = MySQL()

    # 读取 JSON 数据
    json_path = os.path.join(os.path.dirname(__file__), '..', 'data', 'offline_stations.json')
    if not os.path.exists(json_path):
        print(f"[跳过] JSON 文件不存在: {json_path}")
        return

    with open(json_path, 'r', encoding='utf-8') as f:
        stations_data = json.load(f)

    CAMPUS_MAP = {
        '仙林': 2, '鼓楼': 1, '浦口': 4, '苏州': 3,
    }

    imported = 0
    with db.txn() as conn:
        with conn.cursor() as cur:
            # 检查是否已有数据（幂等）
            cur.execute("SELECT COUNT(*) FROM stations")
            count = cur.fetchone()[0]
            if count > 0:
                print(f"[跳过] stations 表已有 {count} 条数据，不再导入")
                return

            for s in stations_data:
                # 根据名称推断校区
                campus = 0
                for name_key, campus_id in CAMPUS_MAP.items():
                    if name_key in s.get('name', ''):
                        campus = campus_id
                        break

                cur.execute(
                    "INSERT INTO stations (name, campus, address, longitude, latitude, phone) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (s['name'], campus, s.get('address', ''), s['longitude'],
                     s['latitude'], s.get('phone', ''))
                )
                imported += 1

    print(f"[完成] 导入了 {imported} 个站点到数据库")
    print("提示: 使用 SQL 手动为管理者分配角色和站点:")
    print("  -- 将 uid=1 设为 station_manager 角色")
    print("  INSERT IGNORE INTO user_roles (uid, role_id) SELECT 1, id FROM roles WHERE name='station_manager';")
    print("  -- 将 uid=1 设为 station_id=1 的管理者")
    print("  INSERT IGNORE INTO station_managers (station_id, uid) VALUES (1, 1);")


if __name__ == '__main__':
    migrate()
