import os
import json
import hashlib
import requests
from math import radians, cos, sin, asin, sqrt
from flask import Blueprint, render_template, current_app, request, jsonify

gaode_bp = Blueprint('gaode', __name__, template_folder='../templates')

# ---------------------------------------------------------------------------
# 预设目的地列表（保留原有地图展示页面使用）
# ---------------------------------------------------------------------------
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

# 出行方式 → 高德 API 路径映射
MODE_PATH_MAP = {
    'walking': '/v3/direction/walking',
    'driving': '/v4/direction/driving',
    'riding': '/v4/direction/bicycling',
    'transit': '/v3/direction/transit/integrated',
}


# ===================================================================
# 内部工具函数（可被其他蓝图导入复用）
# ===================================================================

def _sign_gaode_request(path, params):
    """对高德 API 请求参数排序、签名，返回完整 URL。"""
    params = dict(params)
    params['key'] = current_app.config.get('GAODE_API_KEY', '')
    if not params['key']:
        raise ValueError("GAODE_API_KEY 未配置")

    sorted_keys = sorted(params.keys())
    param_str = "&".join(f"{k}={params[k]}" for k in sorted_keys)

    secret_key = os.environ.get('GAODE_SECRET_KEY', '')
    raw = param_str + secret_key
    sig = hashlib.md5(raw.encode('utf-8')).hexdigest()

    return f"https://restapi.amap.com{path}?{param_str}&sig={sig}"


def load_stations():
    """从 data/offline_stations.json 读取线下失物招领点列表。"""
    data_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data'
    )
    filepath = os.path.join(data_dir, 'offline_stations.json')
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def haversine_distance(lng1, lat1, lng2, lat2):
    """Haversine 公式计算两点间距离（单位：米）。"""
    lng1, lat1, lng2, lat2 = map(radians, [lng1, lat1, lng2, lat2])
    dlon = lng2 - lng1
    dlat = lat2 - lat1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    return c * 6371000  # 地球半径 6371km → 米


def get_nearby_stations(lat, lng, radius=5000):
    """
    获取指定坐标附近 radius 米内的线下招领点，按距离升序排列。
    返回 list[dict]，每个 dict 包含原始字段 + distance（米）。
    此函数不依赖 Flask 请求上下文，可被任意蓝图直接导入调用。
    """
    stations = load_stations()
    results = []
    for s in stations:
        dist = haversine_distance(lng, lat, s['longitude'], s['latitude'])
        if dist <= radius:
            item = dict(s)
            item['distance'] = round(dist, 1)
            results.append(item)
    results.sort(key=lambda x: x['distance'])
    return results


# ===================================================================
# 路由
# ===================================================================

@gaode_bp.route('/')
def index():
    """渲染高德地图主页面（保留原有功能）。"""
    return render_template('gaode/index.html', destinations=DESTINATIONS)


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

    try:
        full_url = _sign_gaode_request(path, params)
    except ValueError as e:
        return jsonify({"error": str(e)}), 500

    try:
        resp = requests.get(full_url, timeout=10)
        resp.raise_for_status()
        return jsonify(resp.json())
    except requests.RequestException as e:
        return jsonify({"error": f"高德 API 请求失败: {str(e)}"}), 502


@gaode_bp.route('/nearby_stations', methods=['GET'])
def nearby_stations():
    """
    获取附近线下失物招领点。
    参数：lat（纬度）、lng（经度），可选 radius（默认 5000 米）。
    返回按距离升序排列的 JSON 数组，每项含 distance 字段（米）。
    """
    try:
        lat = float(request.args.get('lat', ''))
        lng = float(request.args.get('lng', ''))
    except (TypeError, ValueError):
        return jsonify({"error": "参数 lat、lng 必须为有效数字"}), 400

    try:
        radius = float(request.args.get('radius', 5000))
    except (TypeError, ValueError):
        radius = 5000

    stations = get_nearby_stations(lat, lng, radius)
    return jsonify(stations)


@gaode_bp.route('/direction', methods=['POST'])
def direction():
    """
    路径规划代理接口。
    接收 JSON：origin（lng,lat）、destination（lng,lat）、mode（默认 walking）。
    根据 mode 选择对应的高德路径规划 API，签名后转发并返回结果。
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "请求数据为空"}), 400

    origin = data.get('origin', '')
    destination = data.get('destination', '')
    mode = data.get('mode', 'walking')

    if not origin or not destination:
        return jsonify({"error": "参数 origin、destination 不能为空"}), 400

    if mode not in MODE_PATH_MAP:
        return jsonify({
            "error": f"不支持的出行方式: {mode}，可选值: {list(MODE_PATH_MAP.keys())}"
        }), 400

    api_path = MODE_PATH_MAP[mode]
    params = {
        'origin': origin,
        'destination': destination,
    }

    # 公交模式额外参数
    if mode == 'transit':
        params['city'] = data.get('city', '')
        params['cityd'] = data.get('cityd', '')

    try:
        full_url = _sign_gaode_request(api_path, params)
    except ValueError as e:
        return jsonify({"error": str(e)}), 500

    try:
        resp = requests.get(full_url, timeout=10)
        resp.raise_for_status()
        return jsonify(resp.json())
    except requests.RequestException as e:
        return jsonify({"error": f"高德路径规划请求失败: {str(e)}"}), 502
