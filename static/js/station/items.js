/**
 * items.js — 站点物品列表交互
 */
(function() {
  var currentStatus = '';
  var currentPage = 1;
  var ITEMS_PER_PAGE = 20;
  var loading = false;

  function showToast(msg) {
    var toast = document.getElementById('globalToast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'globalToast';
      toast.style.cssText = 'position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,0.8);color:#fff;padding:8px 16px;border-radius:20px;font-size:14px;z-index:9999;';
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.style.display = 'block';
    clearTimeout(toast._tid);
    toast._tid = setTimeout(function() { toast.style.display = 'none'; }, 2500);
  }

  var statusLabels = {
    'pending_review': '待审核',
    'available': '可领取',
    'claimed': '已领取'
  };

  function statusClass(s) {
    return 'status-' + (s || 'pending');
  }

  function escapeHtml(str) {
    var div = document.createElement('div');
    div.textContent = str || '';
    return div.innerHTML;
  }

  function renderItems(items) {
    var container = document.getElementById('itemsContainer');
    if (!items || items.length === 0) {
      container.innerHTML = '<div class="station-empty"><p>暂无物品</p></div>';
      return;
    }
    var html = '';
    items.forEach(function(item) {
      var timeStr = (item.create_time || '').slice(0, 16);
      html += '<a href="/station/' + STATION_ID + '/items/' + item.found_id + '" class="station-item-card">' +
        '<div class="sic-header">' +
          '<span class="sic-desc">' + escapeHtml(item.description) + '</span>' +
          '<span class="sic-status ' + statusClass(item.station_status) + '">' +
            (statusLabels[item.station_status] || item.station_status || '未知') +
          '</span>' +
        '</div>' +
        '<div class="sic-meta">' +
          '<span>📍 ' + escapeHtml(item.found_location) + '</span>' +
          '<span>👤 ' + escapeHtml(item.finder_name) + '</span>' +
          '<span>🕐 ' + timeStr + '</span>' +
        '</div>' +
      '</a>';
    });
    container.innerHTML = html;
  }

  async function loadItems(status, page) {
    if (loading) return;
    loading = true;
    var container = document.getElementById('itemsContainer');
    container.innerHTML = '<div class="station-empty"><p>加载中...</p></div>';

    try {
      var url = '/station/api/' + STATION_ID + '/items?status=' + (status || '') +
                '&page=' + page + '&limit=' + ITEMS_PER_PAGE;
      var resp = await fetch(url);
      var result = await resp.json();
      if (result.code === 0) {
        renderItems(result.data.items);
      } else {
        container.innerHTML = '<div class="station-empty"><p>加载失败</p></div>';
      }
    } catch (e) {
      container.innerHTML = '<div class="station-empty"><p>网络错误</p></div>';
    } finally {
      loading = false;
    }
  }

  // Filter tab clicks
  document.getElementById('filterTabs').addEventListener('click', function(e) {
    var tab = e.target.closest('.filter-tab');
    if (!tab) return;
    var status = tab.dataset.status;
    if (status === currentStatus) return;

    // Update active tab
    this.querySelectorAll('.filter-tab').forEach(function(t) { t.classList.remove('active'); });
    tab.classList.add('active');

    currentStatus = status;
    currentPage = 1;
    loadItems(currentStatus, currentPage);
  });

  // Initial load
  loadItems('', 1);
})();
