"""
Data Access Layer - SQL operations
根据 DATABASE_MODE 环境变量选择使用 API 网关还是直连 MySQL
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# ========== 加载 .env 文件 ==========
possible_env_paths = [
    Path(__file__).parent.parent / '.env',  # 项目根目录（开发）
    Path('/var/www/jfoot/.env'),            # 生产环境绝对路径
]
for env_path in possible_env_paths:
    if env_path.exists():
        load_dotenv(env_path)
        break
else:
    load_dotenv()  # 兜底：从当前工作目录查找
# ===================================

# ============================================================
# 数据库访问模式
#   'api'    : 通过 API 网关（开发阶段多人共享）
#   'direct' : 直连 MySQL（本地调试 / 生产部署）
# ============================================================
DATABASE_MODE = os.getenv('DATABASE_MODE', 'api')  # 默认 api

# 根据模式选择正确的 MySQL 类
if DATABASE_MODE == 'api':
    from dal.remote_mysql import MySQL
    print("[DAL] 当前模式: API 网关 (远程共享数据库)")
else:
    from dal.main import MySQL
    print("[DAL] 当前模式: 直连 MySQL (本地/生产)")

# 创建全局数据库实例
mysql_db = MySQL()

# 导入业务子类（这些子类继承自上面的 MySQL，自动适配模式）
from dal.Account_SQL import Account_SQL, Account
from dal.User_SQL import User_SQL
from dal.Lost_SQL import Lost_SQL
from dal.Find_SQL import Find_SQL
from dal.Goods_SQL import Goods
from dal.Feedback_SQL import Feedback_SQL
from dal.Chat_SQL import Chat_SQL
from dal.Admin_SQL import Admin_SQL
from dal.Station_SQL import Station_SQL
from dal.Both_find_and_lost import Both_find_and_lost

__all__ = [
    'MySQL',
    'mysql_db',
    'Account_SQL',
    'Account',
    'User_SQL',
    'Lost_SQL',
    'Find_SQL',
    'Goods',
    'Feedback_SQL',
    'Chat_SQL',
    'Admin_SQL',
    'Station_SQL',
    'Both_find_and_lost'
]
