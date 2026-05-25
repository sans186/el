from flask import render_template
from flask.blueprints import Blueprint

goods_bp = Blueprint("goods", __name__)


@goods_bp.route("/page")
def goods_page():
    """二手市场页面"""
    return render_template('goods.html', active_tab='goods', default_route='market')