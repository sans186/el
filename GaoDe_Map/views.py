import os
import hashlib
import requests
from flask import Blueprint, render_template, current_app, request, jsonify

gaode_bp = Blueprint('gaode', __name__, template_folder='../templates')

# 预设目的地列表（北京地标，真实坐标）
DESTINATIONS = [
    {
        "name": "天安门广场",
        "longitude": 116.397128,
        "latitude": 39.908722,
        "address": "北京市东城区长安街"
    },
    {
        "name": "故宫博物院",
        "longitude": 116.403963,
        "latitude": 39.915119,
        "address": "北京市东城区景山前街4号"
    },
    {
        "name": "颐和园",
        "longitude": 116.281227,
        "latitude": 39.998152,
        "address": "北京市海淀区新建宫门路19号"
    },
    {
        "name": "鸟巢（国家体育场）",
        "longitude": 116.396737,
        "latitude": 39.993287,
        "address": "北京市朝阳区国家体育场南路1号"
    },
    {
        "name": "三里屯太古里",
        "longitude": 116.461187,
        "latitude": 39.936545,
        "address": "北京市朝阳区三里屯路19号"
    },
    {
        "name": "清华大学",
        "longitude": 116.331398,
        "latitude": 39.997814,
        "address": "北京市海淀区双清路30号"
    },
    {
        "name": "北京大学",
        "longitude": 116.310653,
        "latitude": 39.993112,
        "address": "北京市海淀区颐和园路5号"
    },
]


@gaode_bp.route('/')
def index():
    """渲染高德地图主页面"""
    return render_template('gaode_map.html', destinations=DESTINATIONS)


@gaode_bp.route('/proxy', methods=['POST'])
def proxy():
    """
    安全代理接口：在后端计算高德 Web API 签名并转发请求。
    前端调用此接口而非直接请求高德 API，避免 GAODE_SECRET_KEY 泄露。
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    path = data.get('path', '')
    params = data.get('params', {})

    # 添加 key 参数
    params['key'] = current_app.config['GAODE_API_KEY']

    # 按参数名升序排列，拼接成参数字符串
    sorted_keys = sorted(params.keys())
    param_str = "&".join(f"{k}={params[k]}" for k in sorted_keys)

    # 计算数字签名：MD5(参数字符串 + secret_key)
    secret_key = os.environ.get('GAODE_SECRET_KEY', '')
    raw = param_str + secret_key
    sig = hashlib.md5(raw.encode('utf-8')).hexdigest()

    # 构造完整 URL
    base_url = f"https://restapi.amap.com{path}"
    full_url = f"{base_url}?{param_str}&sig={sig}"

    try:
        resp = requests.get(full_url, timeout=10)
        resp.raise_for_status()
        return jsonify(resp.json())
    except requests.RequestException as e:
        return jsonify({"error": f"高德 API 请求失败: {str(e)}"}), 502
