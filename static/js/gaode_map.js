/**
 * 高德地图目的地选择与导航模块
 * 依赖：AMap JS API 2.0（通过模板中 GAODE_API_KEY 加载）
 */
(function () {
    'use strict';

    // ---- 全局状态 ----
    var map = null;
    var currentPosition = null;          // { lng, lat }
    var currentMarkers = [];             // 当前地图上的 marker 数组
    var currentRoute = null;             // 当前路径规划结果
    var currentTravelMode = 'driving';  // driving | walking | riding
    var currentFilterMode = 'all';       // all | nearby
    var currentRadius = 10;              // 附近范围（公里）
    var startMarker = null;              // 用户位置标记

    // ---- DOM 引用 ----
    var panelEl = document.getElementById('panel');
    var toggleBtn = document.getElementById('panel-toggle');
    var radiusSlider = document.getElementById('radius-slider');
    var rangeValueEl = document.getElementById('range-value');
    var searchInput = document.getElementById('search-input');
    var destListEl = document.getElementById('destination-list');
    var routeResultEl = null;

    // ---- 工具函数 ----

    /** Haversine 公式计算两点距离（公里） */
    function haversineDistance(lng1, lat1, lng2, lat2) {
        var R = 6371;
        var dLat = (lat2 - lat1) * Math.PI / 180;
        var dLng = (lng2 - lng1) * Math.PI / 180;
        var a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
                Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
                Math.sin(dLng / 2) * Math.sin(dLng / 2);
        return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
    }

    /** 使用 Toast 系统显示提示 */
    function showNotification(message, category) {
        if (typeof showToast === 'function') {
            showToast(message, category || 'info');
        } else {
            alert(message);
        }
    }

    // ---- 地图初始化 ----

    function initMap(center) {
        map = new AMap.Map('map-container', {
            zoom: 13,
            center: center || [116.397428, 39.90923],  // 默认北京天安门
            resizeEnable: true
        });

        map.addControl(new AMap.Scale());
        map.addControl(new AMap.ToolBar({ position: 'RT' }));
    }

    /** 获取浏览器定位 */
    function getGeolocation() {
        return new Promise(function (resolve, reject) {
            if (!navigator.geolocation) {
                return reject(new Error('浏览器不支持地理定位'));
            }
            navigator.geolocation.getCurrentPosition(
                function (pos) {
                    resolve({
                        lng: pos.coords.longitude,
                        lat: pos.coords.latitude
                    });
                },
                function (err) {
                    reject(err);
                },
                { enableHighAccuracy: true, timeout: 10000, maximumAge: 600000 }
            );
        });
    }

    // ---- 标记与信息窗 ----

    /** 清除所有标记 */
    function clearMarkers() {
        if (map) {
            map.clearMap();
            // 重新添加用户位置标记
            if (startMarker) {
                startMarker.setMap(map);
            }
        }
        currentMarkers = [];
    }

    /** 为一批目的地创建标记 */
    function renderMarkers(destinations) {
        clearMarkers();
        if (!map) return;

        destinations.forEach(function (dest) {
            var marker = new AMap.Marker({
                position: [dest.longitude, dest.latitude],
                title: dest.name,
                icon: new AMap.Icon({
                    size: new AMap.Size(26, 34),
                    image: 'https://webapi.amap.com/theme/v1.3/markers/n/mark_b.png',
                    imageSize: new AMap.Size(26, 34)
                }),
                offset: new AMap.Pixel(-13, -34)
            });

            marker.setMap(map);

            marker.on('click', function () {
                showInfoWindow(dest);
            });

            currentMarkers.push(marker);
        });

        // 自适应视野（包含用户位置标记）
        if (currentMarkers.length > 0 || startMarker) {
            map.setFitView(null, false, [60, 60, 300, 60]);
        }
    }

    /** 显示信息窗 */
    function showInfoWindow(dest) {
        var distText = '-- km';
        if (currentPosition) {
            var dist = haversineDistance(
                currentPosition.lng, currentPosition.lat,
                dest.longitude, dest.latitude
            );
            distText = dist < 1 ? (dist * 1000).toFixed(0) + ' m' : dist.toFixed(1) + ' km';
        }

        var content = [
            '<div class="info-window-content">',
            '<h6>', dest.name, '</h6>',
            '<div>地址：', dest.address, '</div>',
            '<div>距离：', distText, '</div>',
            '<button class="btn btn-primary btn-sm btn-goto" onclick="window._gaodeNavigate(',
            dest.longitude, ',', dest.latitude, ',\'', dest.name.replace(/'/g, "\\'"), '\')">去这里</button>',
            '</div>'
        ].join('');

        var infoWindow = new AMap.InfoWindow({
            content: content,
            offset: new AMap.Pixel(0, -34)
        });

        infoWindow.open(map, [dest.longitude, dest.latitude]);
    }

    // ---- 路径规划 ----

    /** 导航到目的地 */
    window._gaodeNavigate = function (lng, lat, name) {
        if (!currentPosition) {
            showNotification('请先允许浏览器定位以进行导航', 'warning');
            return;
        }

        var origin = [currentPosition.lng, currentPosition.lat];
        var destination = [lng, lat];

        // 清除旧路线
        if (currentRoute) {
            currentRoute.clear();
            currentRoute = null;
        }

        var opts = {
            map: map,
            panel: null
        };

        try {
            if (currentTravelMode === 'driving') {
                var driving = new AMap.Driving(opts);
                driving.search(origin, destination, function (status, result) {
                    handleRouteResult(status, result, name);
                });
                currentRoute = driving;
            } else if (currentTravelMode === 'walking') {
                var walking = new AMap.Walking(opts);
                walking.search(origin, destination, function (status, result) {
                    handleRouteResult(status, result, name);
                });
                currentRoute = walking;
            } else if (currentTravelMode === 'riding') {
                var riding = new AMap.Riding(opts);
                riding.search(origin, destination, function (status, result) {
                    handleRouteResult(status, result, name);
                });
                currentRoute = riding;
            }
        } catch (e) {
            showNotification('路径规划失败: ' + e.message, 'error');
        }
    };

    /** 处理路径规划结果 */
    function handleRouteResult(status, result, destName) {
        hideRouteResult();
        if (status === 'complete' && result.routes && result.routes.length > 0) {
            var route = result.routes[0];
            var timeText = Math.round(route.time / 60) + ' 分钟';
            var distText = route.distance < 1000
                ? route.distance + ' 米'
                : (route.distance / 1000).toFixed(1) + ' 公里';

            showRouteResult(destName, timeText, distText);
        } else {
            showNotification('未找到到"' + destName + '"的路线', 'warning');
        }
    }

    function showRouteResult(name, time, distance) {
        if (!routeResultEl) {
            var el = document.createElement('div');
            el.id = 'route-result';
            el.className = 'route-result show';
            el.innerHTML =
                '<button class="route-close">&times;</button>' +
                '<div class="route-info">至 <strong>' + name + '</strong></div>' +
                '<div class="route-info">预计时间: <strong>' + time + '</strong></div>' +
                '<div class="route-info">距离: <strong>' + distance + '</strong></div>';
            document.getElementById('map-container').appendChild(el);
            el.querySelector('.route-close').addEventListener('click', function () {
                el.classList.remove('show');
            });
            routeResultEl = el;
        } else {
            routeResultEl.innerHTML =
                '<button class="route-close">&times;</button>' +
                '<div class="route-info">至 <strong>' + name + '</strong></div>' +
                '<div class="route-info">预计时间: <strong>' + time + '</strong></div>' +
                '<div class="route-info">距离: <strong>' + distance + '</strong></div>';
            routeResultEl.classList.add('show');
            routeResultEl.querySelector('.route-close').addEventListener('click', function () {
                routeResultEl.classList.remove('show');
            });
        }
    }

    function hideRouteResult() {
        if (routeResultEl) {
            routeResultEl.classList.remove('show');
        }
    }

    // ---- 目的地筛选 ----

    /** 获取过滤后的目的地列表 */
    function getFilteredDestinations() {
        var keyword = (searchInput.value || '').trim().toLowerCase();
        var filtered = GAODE_DESTINATIONS;

        if (keyword) {
            filtered = filtered.filter(function (d) {
                return d.name.toLowerCase().indexOf(keyword) !== -1 ||
                       d.address.toLowerCase().indexOf(keyword) !== -1;
            });
        }

        if (currentFilterMode === 'nearby' && currentPosition) {
            filtered = filtered.filter(function (d) {
                var dist = haversineDistance(
                    currentPosition.lng, currentPosition.lat,
                    d.longitude, d.latitude
                );
                return dist <= currentRadius;
            });
        }

        return filtered;
    }

    /** 刷新地图标记和列表 */
    function refreshDisplay() {
        var filtered = getFilteredDestinations();
        renderMarkers(filtered);
        updateDistanceLabels();
        highlightListItems(filtered);
    }

    /** 更新目的地列表中的距离 */
    function updateDistanceLabels() {
        var items = document.querySelectorAll('.destination-item');
        items.forEach(function (item) {
            var lng = parseFloat(item.getAttribute('data-lng'));
            var lat = parseFloat(item.getAttribute('data-lat'));
            var distEl = item.querySelector('.dest-distance');
            if (!distEl) return;

            if (currentPosition && !isNaN(lng) && !isNaN(lat)) {
                var dist = haversineDistance(currentPosition.lng, currentPosition.lat, lng, lat);
                var text = dist < 1 ? (dist * 1000).toFixed(0) + ' m' : dist.toFixed(1) + ' km';
                distEl.textContent = text;
            } else {
                distEl.textContent = '-- km';
            }
        });
    }

    /** 高亮列表中被筛选出的项 */
    function highlightListItems(filtered) {
        var names = {};
        filtered.forEach(function (d) { names[d.name] = true; });
        var items = document.querySelectorAll('.destination-item');
        items.forEach(function (item) {
            if (names[item.getAttribute('data-name')]) {
                item.style.display = '';
            } else {
                item.style.display = 'none';
            }
        });
    }

    // ---- 事件绑定 ----

    function bindEvents() {
        if (toggleBtn) {
            toggleBtn.addEventListener('click', function () {
                panelEl.classList.toggle('panel-collapsed');
            });
        }

        // 出行方式切换
        var modeRadios = document.querySelectorAll('input[name="travelMode"]');
        modeRadios.forEach(function (radio) {
            radio.addEventListener('change', function () {
                currentTravelMode = this.value;
                if (currentRoute) {
                    currentRoute.clear();
                    currentRoute = null;
                }
                hideRouteResult();
            });
        });

        // 全部/附近切换
        var filterRadios = document.querySelectorAll('input[name="filterMode"]');
        filterRadios.forEach(function (radio) {
            radio.addEventListener('change', function () {
                currentFilterMode = this.value;
                if (currentFilterMode === 'nearby' && !currentPosition) {
                    showNotification('正在获取您的位置...', 'info');
                }
                refreshDisplay();
            });
        });

        // 范围滑块
        if (radiusSlider) {
            radiusSlider.addEventListener('input', function () {
                currentRadius = parseInt(this.value, 10);
                if (rangeValueEl) {
                    rangeValueEl.textContent = currentRadius + ' km';
                }
                if (currentFilterMode === 'nearby') {
                    refreshDisplay();
                }
            });
        }

        // 搜索输入
        if (searchInput) {
            searchInput.addEventListener('input', function () {
                refreshDisplay();
            });
        }

        // 目的地列表点击
        if (destListEl) {
            destListEl.addEventListener('click', function (e) {
                var item = e.target.closest('.destination-item');
                if (!item) return;

                var lng = parseFloat(item.getAttribute('data-lng'));
                var lat = parseFloat(item.getAttribute('data-lat'));
                var name = item.getAttribute('data-name');

                if (isNaN(lng) || isNaN(lat)) return;

                map.setZoomAndCenter(15, [lng, lat]);
                window._gaodeNavigate(lng, lat, name);
            });
        }
    }

    // ---- 主流程 ----

    function main() {
        initMap();

        // 异步获取定位
        getGeolocation()
            .then(function (pos) {
                currentPosition = pos;
                // 在地图上标记当前位置
                startMarker = new AMap.Marker({
                    position: [pos.lng, pos.lat],
                    title: '我的位置',
                    icon: new AMap.Icon({
                        size: new AMap.Size(20, 20),
                        image: 'https://webapi.amap.com/theme/v1.3/markers/n/mark_b.png',
                        imageSize: new AMap.Size(20, 20)
                    }),
                    offset: new AMap.Pixel(-10, -10)
                });
                startMarker.setMap(map);

                map.setZoomAndCenter(14, [pos.lng, pos.lat]);
                refreshDisplay();
                showNotification('已定位到您的位置', 'success');
            })
            .catch(function (err) {
                console.warn('定位失败:', err.message);
                currentPosition = null;
                renderMarkers(GAODE_DESTINATIONS);
                updateDistanceLabels();
                showNotification('无法获取位置，已显示默认视图。请手动搜索目的地。', 'warning');
            });

        bindEvents();

        // 初始渲染
        renderMarkers(GAODE_DESTINATIONS);
        updateDistanceLabels();
    }

    // ---- 启动：等待 AMap 加载，然后加载所需插件 ----

    function waitForAMap(callback, retriesLeft) {
        retriesLeft = (retriesLeft === undefined) ? 50 : retriesLeft;
        if (typeof AMap !== 'undefined') {
            // 加载路径规划相关插件（AMap JS API 2.0 按需加载）
            AMap.plugin(
                ['AMap.Driving', 'AMap.Walking', 'AMap.Riding', 'AMap.Scale', 'AMap.ToolBar'],
                function () {
                    callback();
                }
            );
        } else if (retriesLeft > 0) {
            setTimeout(function () {
                waitForAMap(callback, retriesLeft - 1);
            }, 200);
        } else {
            showNotification('高德地图 API 加载失败，请刷新页面重试', 'error');
        }
    }

    waitForAMap(main);

})();
