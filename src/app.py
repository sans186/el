import sys
import os
from flask import Flask, render_template, get_flashed_messages, session
from dotenv import load_dotenv

# 添加项目根目录到 Python 路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# 加载 .env 文件中的环境变量
load_dotenv(os.path.join(BASE_DIR, '.env'))

app = Flask(__name__,
            template_folder=os.path.join(BASE_DIR, 'templates'),
            static_folder=os.path.join(BASE_DIR, 'static'))

# 配置 secret_key（用于 session）
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

# 高德地图 API 配置（仅 API Key 暴露给前端；Secret Key 仅在 proxy 路由中后端使用）
app.config['GAODE_API_KEY'] = os.environ.get('GAODE_API_KEY', '')


@app.before_request
def handle_flash_messages():
    """将 Flask flash 消息转换为 session['_flash'] 格式"""

    # 安全校验：确保 session uid 为合法整数（防止旧 cookie 残留错误数据）
    uid = session.get("uid")
    if uid is not None and not isinstance(uid, int):
        try:
            session["uid"] = int(uid)
        except (ValueError, TypeError):
            # uid 是非法值（如 bcrypt hash），清除登录态
            session.clear()

    # 获取所有 flash 消息（这会清除 Flask 内部的 flash 队列）
    messages = get_flashed_messages(with_categories=True)
    if messages:
        # 取最后一条消息（因为通常一次只显示一条）
        last_message = messages[-1]
        if len(last_message) == 2:
            category, message = last_message
        else:
            category, message = 'info', last_message[0]

        # 存储到 session 中供前端使用
        session['_flash'] = {
            'message': message,
            'category': category
        }


def register_blueprint(app):
    from blueprints.auth import auth_bp
    from blueprints.user import user_bp
    from blueprints.lost import lost_bp
    from blueprints.find import find_bp
    from blueprints.goods import goods_bp
    from blueprints.home import home_bp
    from GaoDe_Map.views import gaode_bp
    from blueprints.feedback import feedback_bp
    from blueprints.chat import chat_bp
    from blueprints.match import match_bp
    from blueprints.station import station_bp
    from blueprints.admin import admin_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(user_bp, url_prefix='/user')
    app.register_blueprint(lost_bp, url_prefix='/lost')
    app.register_blueprint(find_bp, url_prefix='/find')
    app.register_blueprint(goods_bp, url_prefix='/goods')
    app.register_blueprint(home_bp, url_prefix='/api/home')
    app.register_blueprint(gaode_bp, url_prefix='/gaode')
    app.register_blueprint(feedback_bp, url_prefix='/feedback')
    app.register_blueprint(chat_bp, url_prefix='/chat')
    app.register_blueprint(match_bp, url_prefix='/match')
    app.register_blueprint(station_bp, url_prefix='/station')
    app.register_blueprint(admin_bp, url_prefix='/admin')


# ⭐ 关键修改：在模块加载时就注册蓝图（移到外面）
register_blueprint(app)


@app.route('/')
def index():
    """首页路由 - 根据登录状态显示不同页面"""
    if session.get('login'):
        return render_template('home/index.html', active_tab='home', default_route='home')
    else:
        return render_template('home/landing.html')


@app.route('/home')
def home():
    """主页路由 - 首页（需要登录）"""
    from flask import session, redirect, url_for
    if session.get('login'):
        return render_template('home/index.html', active_tab='home', default_route='home')
    else:
        return redirect(url_for('index'))


@app.route('/publish-lost')
def publish_lost():
    """发布寻物启事页面"""
    return render_template('lost/publish.html')


@app.route('/clear_flash', methods=['POST'])
def clear_flash():
    """清除 session 中的 flash 消息"""
    from flask import session
    if '_flash' in session:
        session.pop('_flash', None)
    return '', 204


def upgrade_database():
    """应用启动时执行一次数据库升级（幂等安全）。"""
    try:
        from SQL.Goods_SQL import Goods
        goods_db = Goods()
        goods_db.upgrade_db()
    except Exception as e:
        print(f"[app] 数据库升级失败（非致命）: {e}")


def create_app():
    return app


if __name__ == "__main__":
    upgrade_database()
    app.run(host='0.0.0.0', port=8080, debug=True)