"""
定时任务脚本：定期将超过 7 天的 pending found_item 标记为 expired。

部署方式（任选其一）：

1. 系统 cron / Windows 任务计划程序：
   - Linux:  crontab -e 添加  */10 * * * * cd /path/to/jfoot && python -m SQL.expire_found_items
   - Windows: 创建计划任务，每天运行 python SQL\expire_found_items.py

2. Supervisor + 循环（适合无 cron 权限）：
   将此脚本作为长期运行的守护进程，启动参数 --daemon --interval 600

3. MySQL Event Scheduler（纯数据库方案，无需 Python）：
   CREATE EVENT IF NOT EXISTS expire_found_items_event
   ON SCHEDULE EVERY 1 HOUR
   DO
   BEGIN
       UPDATE found_item SET status = 'expired'
       WHERE status = 'pending' AND create_time <= NOW() - INTERVAL 7 DAY;

       UPDATE claim_request SET status = 'expired'
       WHERE status = 'pending'
       AND found_id IN (SELECT found_id FROM found_item WHERE status = 'expired');
   END;

   推荐方案 1（运维简单）或方案 3（不依赖外部进程）。
"""

import sys
import time
import argparse
import os

# 确保项目根目录在 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dal.Find_SQL import Find_SQL

find_db = Find_SQL()


def run_once():
    """执行一次过期检查"""
    try:
        expired_items, expired_requests = find_db.expire_found_items(days=7)
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
              f"expired items: {expired_items}, expired requests: {expired_requests}")
    except Exception as e:
        print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] 过期检查失败: {e}")


def run_daemon(interval=600):
    """守护进程模式，每隔 interval 秒执行一次"""
    print(f"过期检查守护进程启动，间隔 {interval}s")
    while True:
        run_once()
        time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="found_item 过期处理")
    parser.add_argument("--daemon", action="store_true", help="守护进程模式")
    parser.add_argument("--interval", type=int, default=600,
                        help="守护进程检查间隔（秒），默认 600（10分钟）")
    args = parser.parse_args()

    if args.daemon:
        run_daemon(args.interval)
    else:
        run_once()
