# Data Access Layer - SQL operations (migrated from SQL/)
import os
from pathlib import Path
from dotenv import load_dotenv

# ========== 新增：加载 .env 文件（支持多路径）==========
possible_env_paths = [
    Path(__file__).parent.parent / '.env',  # 项目根目录 (开发)
    Path('/var/www/jfoot/.env'),            # 生产环境绝对路径
]
for env_path in possible_env_paths:
    if env_path.exists():
        load_dotenv(env_path)
        break
else:
    load_dotenv()  # 兜底：从当前工作目录查找
# ====================================================

# ============================================================
# 数据库访问模式
#   'api'    : 通过 API 网关（开发阶段多人共享）
#   'direct' : 直连 MySQL（本地调试 / 生产部署）
# ============================================================
DATABASE_MODE = os.getenv('DATABASE_MODE', 'api')  # 默认 api

# ========== 新增：自动检测生产环境并切换模式 ==========
if DATABASE_MODE == 'api' and Path('/var/www/jfoot').exists():
    DATABASE_MODE = 'direct'
    os.environ['DATABASE_MODE'] = 'direct'
    print("[DAL] 自动检测到生产环境，已切换为直连模式")
# ====================================================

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
from dal.Both_find_and_lost import Both_find_and_lost
from dal.Chat_SQL import Chat_SQL
from dal.Feedback_SQL import Feedback_SQL
from dal.Station_SQL import Station_SQL
from dal.Admin_SQL import Admin_SQL

# 连接池状态函数（仅在 direct 模式下有效，api 模式返回占位信息）
def pool_status():
    return MySQL.pool_status()

def close_pool():
    MySQL.close_pool()

__all__ = [
    "MySQL", "mysql_db", "pool_status", "close_pool",
    "Account_SQL", "Account",
    "User_SQL",
    "Lost_SQL",
    "Find_SQL",
    "Goods",
    "Both_find_and_lost",
    "Feedback_SQL",
    "Chat_SQL",
    "Station_SQL",
    "Admin_SQL",
]