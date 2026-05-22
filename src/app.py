import sys
import os
from flask import Flask, render_template

# 添加项目根目录到 Python 路径
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

app = Flask(__name__, 
            template_folder=os.path.join(BASE_DIR, 'templates'),
            static_folder=os.path.join(BASE_DIR, 'static'))

# 配置 secret_key（用于 session）
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')

def register_blueprint(app):
    from blueprints.auth import auth_bp
    # 暂时注释未实现的蓝图，防止启动失败
    # from blueprints.user import user_bp
    # from blueprints.lost_and_found import lost_and_found_bp
    # from blueprints.goods import goods_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    # app.register_blueprint(user_bp, url_prefix='/user')
    # app.register_blueprint(lost_and_found_bp, url_prefix='/lost_and_found')
    # app.register_blueprint(goods_bp, url_prefix='/goods')

@app.route('/')
def index():
    """首页路由"""
    return render_template('index.html')

@app.route('/clear_flash', methods=['POST'])
def clear_flash():
    """清除 session 中的 flash 消息"""
    from flask import session
    if '_flash' in session:
        session.pop('_flash', None)
    return '', 204

if __name__ == "__main__":
    register_blueprint(app)
    app.run(debug=True, use_reloader=False, port=8080)
