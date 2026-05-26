/**
 * 线下失物招领点导航页面
 * 依赖：AMap JS API 2.0（通过模板中 GAODE_API_KEY 加载）
 */
(function () {
    'use strict';

    // ---- 状态 ----
    var map = null;
    var userMarker = null;
    var stationMarkers = [];
    var currentRoute = null;
    var currentMode = 'walking';
    var activeStationId = null;

    var userPos = [NAV_USER_LNG, NAV_USER_LAT];  // [lng, lat]

    // ---- DOM ----
    var mapContainer = document.getElementById('navMapContainer');
    var stationList = document.getElementById('stationList');
    var modeFloat = document.getElementById('modeFloat');
    var routeSummary = document.getElementById('routeSummary');
    var routeInfo = document.getElementById('routeInfo');
    var routeClose = document.getElementById('routeClose');

    // ---- 工具 ----
    function showToast(msg, cat) {
        if (typeof showToast === 'function') {
            showToast(msg, cat || 'info');
        }
    }

    // ---- 地图初始化 ----
    function initMap() {
        map = new AMap.Map('navMapContainer', {
            zoom: 14,
            center: userPos,
            resizeEnable: true
        });
        map.addControl(new AMap.Scale());
        map.addControl(new AMap.ToolBar({ position: 'RT' }));

        // 用户位置标记
        userMarker = new AMap.Marker({
            position: userPos,
            title: '我的位置',
            icon: new AMap.Icon({
                size: new AMap.Size(24, 24),
                image: 'https://webapi.amap.com/theme/v1.3/markers/n/mark_b.png',
                imageSize: new AMap.Size(24, 24)
            }),
            offset: new AMap.Pixel(-12, -12)
        });
        userMarker.setMap(map);

        // 招领点标记
        renderStationMarkers();

        // 自适应视野
        if (NAV_STATIONS.length > 0) {
            map.setFitView(null, false, [60, 60, 300, 60]);
        }
    }

    function renderStationMarkers() {
        NAV_STATIONS.forEach(function (s, idx) {
            var marker = new AMap.Marker({
                position: [s.longitude, s.latitude],
                title: s.name,
                label: {
                    content: '<span style="background:#E8734A;color:#fff;padding:2px 6px;border-radius:10px;font-size:11px;font-weight:700">' + (idx + 1) + '</span>',
                    offset: new AMap.Pixel(0, -30)
                },
                icon: new AMap.Icon({
                    size: new AMap.Size(26, 34),
                    image: 'https://webapi.amap.com/theme/v1.3/markers/n/mark_r.png',
                    imageSize: new AMap.Size(26, 34)
                }),
                offset: new AMap.Pixel(-13, -34)
            });
            marker.setMap(map);

            marker.on('click', function () {
                planRoute(s.longitude, s.latitude, s.name);
                highlightCard(s.id);
            });

            // 存储引用以便后续清理
            marker._stationId = s.id;
            stationMarkers.push(marker);
        });
    }

    // ---- 路径规划 ----
    function planRoute(destLng, destLat, destName) {
        if (currentRoute) {
            currentRoute.clear();
            currentRoute = null;
        }

        var opts = { map: map, panel: null };
        var dest = [destLng, destLat];

        function onComplete(status, result) {
            if (status === 'complete' && result.routes && result.routes.length > 0) {
                var route = result.routes[0];
                var timeText = Math.round(route.time / 60) + ' 分钟';
                var distText = route.distance < 1000
                    ? route.distance + ' 米'
                    : (route.distance / 1000).toFixed(1) + ' 公里';
                showRouteSummary(destName, timeText, distText);
            } else {
                showToast('未找到到"' + destName + '"的路线', 'warning');
            }
        }

        try {
            if (currentMode === 'driving') {
                var driving = new AMap.Driving(opts);
                driving.search(userPos, dest, onComplete);
                currentRoute = driving;
            } else if (currentMode === 'walking') {
                var walking = new AMap.Walking(opts);
                walking.search(userPos, dest, onComplete);
                currentRoute = walking;
            } else if (currentMode === 'riding') {
                var riding = new AMap.Riding(opts);
                riding.search(userPos, dest, onComplete);
                currentRoute = riding;
            }
        } catch (e) {
            showToast('路径规划失败: ' + e.message, 'error');
        }
    }

    function showRouteSummary(name, time, distance) {
        routeInfo.innerHTML =
            '至 <strong>' + name + '</strong>' +
            ' | 预计 <strong>' + time + '</strong>' +
            ' | 距离 <strong>' + distance + '</strong>';
        routeSummary.classList.add('show');
    }

    function hideRouteSummary() {
        routeSummary.classList.remove('show');
    }

    // ---- 卡片高亮 ----
    function highlightCard(stationId) {
        var cards = stationList.querySelectorAll('.station-card');
        cards.forEach(function (c) {
            c.classList.remove('active');
            if (parseInt(c.getAttribute('data-id')) === stationId) {
                c.classList.add('active');
                // 滚动到可见区域
                c.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }
        });
        activeStationId = stationId;
    }

    // ---- 事件绑定 ----
    function bindEvents() {
        // 出行方式切换
        modeFloat.addEventListener('click', function (e) {
            var btn = e.target.closest('.mode-btn');
            if (!btn) return;
            var mode = btn.getAttribute('data-mode');
            if (mode === currentMode) return;

            currentMode = mode;
            modeFloat.querySelectorAll('.mode-btn').forEach(function (b) {
                b.classList.remove('active');
            });
            btn.classList.add('active');

            // 如果有活跃的选中站点，重新规划
            if (activeStationId && currentRoute) {
                currentRoute.clear();
                currentRoute = null;
                var station = NAV_STATIONS.find(function (s) { return s.id === activeStationId; });
                if (station) {
                    planRoute(station.longitude, station.latitude, station.name);
                }
            }
            hideRouteSummary();
        });

        // 招领点卡片点击
        stationList.addEventListener('click', function (e) {
            var card = e.target.closest('.station-card');
            if (!card) return;

            var lng = parseFloat(card.getAttribute('data-lng'));
            var lat = parseFloat(card.getAttribute('data-lat'));
            var name = card.getAttribute('data-name');
            var id = parseInt(card.getAttribute('data-id'));

            if (isNaN(lng) || isNaN(lat)) return;

            map.setZoomAndCenter(15, [lng, lat]);
            planRoute(lng, lat, name);
            highlightCard(id);
        });

        // 关闭路线摘要
        if (routeClose) {
            routeClose.addEventListener('click', function () {
                hideRouteSummary();
                if (currentRoute) {
                    currentRoute.clear();
                    currentRoute = null;
                }
                activeStationId = null;
                var cards = stationList.querySelectorAll('.station-card');
                cards.forEach(function (c) { c.classList.remove('active'); });
            });
        }
    }

    // ---- 启动 ----
    function waitForAMap(callback, retriesLeft) {
        retriesLeft = (retriesLeft === undefined) ? 50 : retriesLeft;
        if (typeof AMap !== 'undefined') {
            AMap.plugin(
                ['AMap.Driving', 'AMap.Walking', 'AMap.Riding', 'AMap.Scale', 'AMap.ToolBar'],
                function () { callback(); }
            );
        } else if (retriesLeft > 0) {
            setTimeout(function () { waitForAMap(callback, retriesLeft - 1); }, 200);
        } else {
            showToast('高德地图 API 加载失败，请刷新页面重试', 'error');
        }
    }

    waitForAMap(function () {
        initMap();
        bindEvents();
        // 默认选中最近的一个招领点并规划路线
        if (NAV_STATIONS.length > 0) {
            var nearest = NAV_STATIONS[0];
            highlightCard(nearest.id);
            planRoute(nearest.longitude, nearest.latitude, nearest.name);
        }
    });

})();
