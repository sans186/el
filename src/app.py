import sys
import os
import logging
from flask import Flask, render_template, get_flashed_messages, request, session, jsonify, redirect, url_for
from dotenv import load_dotenv

# 添加项目根目录到 Python 路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

# 加载 .env 文件中的环境变量
load_dotenv(os.path.join(BASE_DIR, '.env'))


def create_app():
    """应用工厂模式"""
    app = Flask(__name__,
                template_folder=os.path.join(BASE_DIR, 'templates'),
                static_folder=os.path.join(BASE_DIR, 'static'))

    # 配置
    configure_app(app)
    # 注册蓝图
    register_blueprints(app)
    # 注册错误处理
    register_error_handlers(app)
    # 注册上下文处理器
    register_context_processors(app)
    # 注册请求钩子
    register_request_hooks(app)
    # 注册响应钩子
    register_response_hooks(app)
    # 注册路由
    register_routes(app)
    return app


def configure_app(app):
    """配置应用"""
    # Secret key
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

    # 高德地图 API 配置
    app.config['GAODE_API_KEY'] = os.environ.get('GAODE_API_KEY', '')

    # 会话配置
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

    # 文件上传限制（从环境变量读取）
    max_size_mb = os.environ.get('MAX_CONTENT_LENGTH_MB', '20')
    try:
        app.config['MAX_CONTENT_LENGTH'] = int(max_size_mb) * 1024 * 1024
    except ValueError:
        app.config['MAX_CONTENT_LENGTH'] = 20 * 1024 * 1024

    # 调试模式
    app.config['DEBUG'] = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'

    # 日志配置
    configure_logging(app)


def configure_logging(app):
    """配置日志"""
    if not app.debug:
        # 生产环境配置
        log_level = os.environ.get('LOG_LEVEL', 'INFO')

        # 创建日志目录
        logs_dir = os.path.join(BASE_DIR, 'logs')
        os.makedirs(logs_dir, exist_ok=True)

        logging.basicConfig(
            level=getattr(logging, log_level, logging.INFO),
            format='%(asctime)s [%(levelname)s] %(message)s',
            handlers=[
                logging.FileHandler(os.path.join(logs_dir, 'app.log')),
                logging.StreamHandler()
            ]
        )
    else:
        # 开发环境简化日志
        logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')


def register_blueprints(app):
    """注册所有蓝图"""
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
    blueprints = [
        (auth_bp, '/auth'),
        (user_bp, '/user'),
        (lost_bp, '/lost'),
        (find_bp, '/find'),
        (goods_bp, '/goods'),
        (feedback_bp, '/feedback'),
        (chat_bp, '/chat'),
        (match_bp, '/match'),
        (station_bp, '/station'),
        (admin_bp, '/admin'),
        (gaode_bp, '/gaode'),
        (home_bp, '/api/home'),
    ]

    for blueprint, url_prefix in blueprints:
        app.register_blueprint(blueprint, url_prefix=url_prefix)
        app.logger.debug(f"Registered blueprint: {blueprint.name} -> {url_prefix}")


def register_error_handlers(app):
    """注册错误处理器 — API 路由返回 JSON，页面路由返回 HTML。"""

    def _is_api_request():
        """判断当前请求是否为 API 请求（根据路径前缀）。"""
        path = request.path or ''
        return path.startswith('/api/') or path.startswith('/lost/api/')

    @app.errorhandler(404)
    def page_not_found(e):
        if _is_api_request():
            return jsonify({'code': -1, 'message': '接口不存在'}), 404
        return render_template('errors/404.html'), 404

    @app.errorhandler(403)
    def forbidden(e):
        if _is_api_request():
            return jsonify({'code': -1, 'message': '没有权限'}), 403
        return render_template('errors/403.html'), 403

    @app.errorhandler(500)
    def internal_server_error(e):
        app.logger.error(f"Internal Server Error: {e}")
        if _is_api_request():
            return jsonify({'code': -1, 'message': '服务器内部错误'}), 500
        return render_template('errors/500.html'), 500

    @app.errorhandler(413)
    def request_entity_too_large(e):
        return jsonify({'code': -1, 'message': '文件大小超过限制'}), 413


def register_context_processors(app):
    """注册上下文处理器"""

    @app.context_processor
    def inject_user():
        """注入当前用户信息到所有模板"""
        return {
            'current_user': {
                'uid': session.get('uid'),
                'is_login': session.get('login', False),
                'is_admin': session.get('is_admin', False),
                'is_station_manager': session.get('is_station_manager', False)
            }
        }

    @app.context_processor
    def inject_global_vars():
        """注入全局变量"""
        return {
            'app_name': '404 Has Found',
            'gaode_api_key': app.config.get('GAODE_API_KEY', '')
        }


def register_request_hooks(app):
    """注册请求钩子"""

    @app.before_request
    def handle_flash_messages():
        """将 Flask flash 消息转换为 session['_flash'] 格式"""
        # 安全校验：确保 session uid 为合法整数
        uid = session.get("uid")
        if uid is not None:
            if not isinstance(uid, int):
                try:
                    session["uid"] = int(uid)
                except (ValueError, TypeError):
                    session.clear()
                    return

        # 处理 flash 消息（只保留最新一条，避免过多消息）
        messages = get_flashed_messages(with_categories=True)
        if messages:
            last = messages[-1]
            if len(last) == 2:
                category, message = last
            else:
                category, message = 'info', last[0]
            session['_flash'] = {'message': message, 'category': category}


def register_response_hooks(app):
    """注册响应钩子"""

    @app.after_request
    def add_security_headers(response):
        """添加安全响应头"""
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['X-XSS-Protection'] = '1; mode=block'
        return response


def register_routes(app):
    """注册应用路由"""

    @app.route('/')
    def index():
        """首页路由 - 根据登录状态显示不同页面"""
        if session.get('login'):
            return render_template('home/index.html', active_tab='home', default_route='home')
        return render_template('home/landing.html')

    @app.route('/home')
    def home():
        """主页路由 - 首页（需要登录）"""
        if session.get('login'):
            return render_template('home/index.html', active_tab='home', default_route='home')
        return redirect(url_for('index'))

    @app.route('/publish-lost')
    def publish_lost():
        """发布寻物启事页面"""
        if not session.get('login'):
            return redirect(url_for('auth.login'))
        return render_template('lost/upload.html')

    @app.route('/clear_flash', methods=['POST'])
    def clear_flash():
        """清除 session 中的 flash 消息"""
        if '_flash' in session:
            session.pop('_flash', None)
        return '', 204
# 创建应用实例
app = create_app()

if __name__ == "__main__":
    # 获取运行配置
    host = os.environ.get('FLASK_HOST', '0.0.0.0')
    port = int(os.environ.get('FLASK_PORT', 8080))
    debug = os.environ.get('FLASK_DEBUG', 'True').lower() == 'true'

    app.run(host=host, port=port, debug=debug)