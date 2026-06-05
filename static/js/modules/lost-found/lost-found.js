/* ========================================
   404 Has Found — Lost & Found Page Module
   失物招领主页面：标签切换 / API 数据加载 / 卡片点击跳转 / 筛选
   依赖: base.js (Store, Router, $$, showToast, tagHTML, getItemImage)
   ======================================== */

// ─── 页面状态 ──────────────────────────────
var lostFoundState = {
  tab: 'found',          // 'found' | 'seeking'
  category: 'all',       // 'all' | 'card' | 'digital' | 'daily' | 'book' | 'other'
  status: 'all',         // 'all' | '原地' | '已移交' | '已领取'
  items: [],             // 当前缓存的列表数据
  loading: false
};

// ─── 类别图标映射 ──────────────────────────
var categoryIconMap = {
  '证件': '🪪', '数码': '🎧', '书籍': '📚',
  '服饰': '👕', '生活用品': '🧴', '运动器材': '🏀',
  '其他': '📦', '手机': '📱', '电脑': '💻',
  '平板': '📱', '耳机': '🎧', '充电宝': '🔋',
  '水杯': '🥤', '雨伞': '☂️', '钥匙': '🔑',
  '衣物': '👕', '箱包': '🎒', '银行卡': '💳',
  '身份证': '🪪', '学生证': '🪪', '校园卡': '🪪'
};

function getCategoryIcon(desc) {
  if (!desc) return '📦';
  for (var key in categoryIconMap) {
    if (desc.indexOf(key) !== -1) return categoryIconMap[key];
  }
  return '📦';
}

// ─── 状态标签 HTML ─────────────────────────
function statusTagHTML(status) {
  var map = {
    'pending': '<span class="tag tag-orange">待认领</span>',
    'claimed': '<span class="tag tag-green">已领取</span>',
    'expired': '<span class="tag tag-gray">已过期</span>',
    'searching': '<span class="tag tag-red">寻找中</span>',
    'found': '<span class="tag tag-green">已找到</span>',
    '原地': '<span class="tag tag-orange">原地</span>',
    '已移交': '<span class="tag tag-green">已移交</span>',
    '已领取': '<span class="tag tag-blue">已领取</span>'
  };
  return map[status] || '<span class="tag">' + status + '</span>';
}

// ─── 从 API 加载列表数据 ──────────────────
function loadLostFoundItems(tab, category, status) {
  if (lostFoundState.loading) return;
  lostFoundState.loading = true;

  var lostFeedList = document.getElementById('lostFeedList');
  if (lostFeedList) {
    lostFeedList.innerHTML = '<div class="feed-card" style="text-align:center;color:#999;padding:32px;">加载中...</div>';
  }

  var params = 'tab=' + encodeURIComponent(tab)
    + '&category=' + encodeURIComponent(category)
    + '&status=' + encodeURIComponent(status);

  fetch('/lost/api/list?' + params)
    .then(function(resp) { return resp.json(); })
    .then(function(data) {
      if (data.code !== 0) {
        console.warn('[lost-found] API 返回错误:', data.message);
        lostFoundState.items = [];
      } else {
        lostFoundState.items = data.data || [];
      }
      renderCards(lostFoundState.items);
      lostFoundState.loading = false;
    })
    .catch(function(err) {
      console.error('[lost-found] API 请求失败:', err);
      lostFoundState.items = [];
      renderCards([]);
      lostFoundState.loading = false;
    });
}

// ─── 渲染卡片列表 ──────────────────────────
function renderCards(items) {
  var lostFeedList = document.getElementById('lostFeedList');
  var empty = document.getElementById('lostEmpty');

  if (!lostFeedList) return;

  if (!items || items.length === 0) {
    lostFeedList.innerHTML = '';
    if (empty) empty.style.display = 'block';
    return;
  }

  if (empty) empty.style.display = 'none';

  lostFeedList.innerHTML = items.map(function(item) {
    var desc = item.description || '';
    // title 优先使用 item.title，其次取描述前 30 字
    var title = item.title || desc.substring(0, 30) || '无标题';
    var location = item.location || '未知地点';
    var time = item.lost_time || item.found_time || item.create_time || '';
    // 格式化时间显示
    if (time && time.length > 16) {
      time = time.substring(0, 16);
    }
    var status = item.status || '';
    var icon = getCategoryIcon(desc || title);

    // 用 emoji 包裹中文标签，确保语义清晰
    var imgHtml = item.image
      ? '<img src="' + item.image + '" alt="' + title + '" style="width:100%;height:100%;object-fit:cover;border-radius:10px;">'
      : '<span class="card-emoji">' + icon + '</span>';

    var typeLabel = (item.type === 'seeking') ? '寻物' : '招领';

    return '<div class="feed-card" data-item-id="' + item.id + '" data-item-type="' + (item.type || lostFoundState.tab) + '" style="cursor:pointer;">'
      + '<div class="feed-card-img">'
        + imgHtml
        + '<span class="card-type-badge">' + typeLabel + '</span>'
      + '</div>'
      + '<div class="feed-card-body">'
        + '<div class="feed-card-title">' + title + '</div>'
        + '<div class="feed-card-meta">📍 ' + location + (time ? ' · 🕐 ' + time : '') + '</div>'
        + '<div class="feed-card-footer">' + statusTagHTML(status) + '</div>'
      + '</div>'
    + '</div>';
  }).join('');
}

// ─── 渲染失物列表（覆盖 home.js 版本）────
function renderLostList(filters) {
  if (!filters) filters = {};
  var tab = lostFoundState.tab;
  var cat = filters.cat || lostFoundState.category;
  var status = filters.status || lostFoundState.status;

  lostFoundState.category = cat;
  lostFoundState.status = status;

  loadLostFoundItems(tab, cat, status);
}

// ─── 渲染详情（覆盖 home.js 版本）─────────
function renderDetail() {
  var id = Router.params ? Router.params.id : null;
  var type = Router.params ? Router.params.type : null;

  // 向后兼容：如果 Router.params 中没有 type，尝试从上一个已知状态推断
  if (!id) {
    var detailContent = document.getElementById('detailContent');
    if (detailContent) {
      detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">物品信息缺失，请返回列表重试</div>';
    }
    console.warn('[lost-found] renderDetail: 缺少物品 ID，Router.params=', Router.params);
    return;
  }

  // 如果 type 未设置，从 lostFoundState.tab 推断
  if (!type) {
    type = lostFoundState.tab || 'found';
    console.warn('[lost-found] renderDetail: type 未指定，推断为', type);
  }

  var detailContent = document.getElementById('detailContent');
  if (detailContent) {
    detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">加载中...</div>';
  }

  fetch('/lost/api/detail/' + id + '?type=' + encodeURIComponent(type))
    .then(function(resp) { return resp.json(); })
    .then(function(data) {
      if (data.code !== 0 || !data.data) {
        if (detailContent) {
          detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">' + (data.message || '物品不存在或已被删除') + '</div>';
        }
        return;
      }

      var item = data.data;
      var icon = getCategoryIcon(item.description || item.title || '');
      var title = item.title || (item.description || '').substring(0, 30) || '无标题';
      var location = item.location || '未知地点';
      var time = item.lost_time || item.found_time || item.create_time || '';
      if (time && time.length > 16) {
        time = time.substring(0, 16);
      }
      var status = item.status || '';
      var desc = item.description || '暂无详细描述';
      var username = item.username || '匿名';
      var campus = item.campus || '';
      var itemType = item.type || type;
      var typeLabel = (itemType === 'seeking') ? '寻物启事' : '招领启事';

      if (detailContent) {
        detailContent.innerHTML =
          '<div class="detail-hero">' +
            '<div class="detail-icon">' + icon + '</div>' +
            '<h2>' + title + '</h2>' +
            '<div style="margin-top:8px">' + statusTagHTML(status) + '</div>' +
          '</div>' +
          '<div class="detail-info">' +
            '<div class="detail-row"><span class="detail-label">物品类型</span><span>' + typeLabel + '</span></div>' +
            '<div class="detail-row"><span class="detail-label">发布者</span><span>👤 ' + username + '</span></div>' +
            '<div class="detail-row"><span class="detail-label">地点</span><span>📍 ' + location + '</span></div>' +
            '<div class="detail-row"><span class="detail-label">时间</span><span>🕐 ' + (time || '未知') + '</span></div>' +
            (campus ? '<div class="detail-row"><span class="detail-label">校区</span><span>' + campus + '</span></div>' : '') +
          '</div>' +
          '<div class="detail-desc">' +
            '<h3>详情描述</h3>' +
            '<p>' + desc + '</p>' +
          '</div>' +
          '<button class="btn-primary-full" style="margin-top:16px" onclick="handleContactClick(' + item.id + ',\'' + itemType + '\')">💬 联系发布者</button>';
      }
    })
    .catch(function(err) {
      console.error('[lost-found] 加载详情失败:', err);
      if (detailContent) {
        detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">加载失败，请重试</div>';
      }
    });
}

// ─── 联系发布者 ────────────────────────────
function handleContactClick(itemId, itemType) {
  // 优先使用聊天 Widget，否则跳转聊天页面
  if (typeof ChatWidget !== 'undefined' && ChatWidget.openWithItem) {
    ChatWidget.openWithItem(itemId, '对方');
  } else {
    var chatUrl = '/chat/start/' + itemId + '?type=' + itemType;
    location.href = chatUrl;
  }
}

// ─── 更新标签按钮激活状态 ────────────────
function updateTabActive(tab) {
  var tabs = document.querySelectorAll('#lostTabs .lost-tab');
  for (var i = 0; i < tabs.length; i++) {
    var t = tabs[i];
    if (t.dataset.lostTab === tab) {
      t.classList.add('active');
    } else {
      t.classList.remove('active');
    }
  }
}

// ─── 绑定事件 ──────────────────────────────
function bindLostFoundEvents() {
  // ─── Tab 切换（克隆节点以移除 home.js 绑定的旧监听器）──
  var lostTabs = document.getElementById('lostTabs');
  if (lostTabs && !lostTabs._lf_bound) {
    var newTabs = lostTabs.cloneNode(true);
    lostTabs.parentNode.replaceChild(newTabs, lostTabs);
    newTabs._lf_bound = true;

    newTabs.addEventListener('click', function(e) {
      var tab = e.target.closest('.lost-tab');
      if (!tab) return;

      var newTab = tab.dataset.lostTab; // 'found' | 'seeking'
      if (newTab === lostFoundState.tab) return; // 已经是当前标签

      lostFoundState.tab = newTab;
      lostFoundState.category = 'all';
      lostFoundState.status = 'all';

      // 更新标签激活样式
      updateTabActive(newTab);

      // 重置分类筛选芯片
      var catChips = document.querySelectorAll('#lostChips .chip');
      for (var i = 0; i < catChips.length; i++) {
        catChips[i].classList.toggle('active', catChips[i].dataset.filter === 'all');
      }

      // 重置状态筛选芯片
      var statusChips = document.querySelectorAll('#lostStatusChips .chip-sm');
      for (var j = 0; j < statusChips.length; j++) {
        statusChips[j].classList.toggle('active', statusChips[j].dataset.status === 'all');
      }

      // 加载新数据
      loadLostFoundItems(newTab, 'all', 'all');
    });
  }

  // ─── 卡片点击 → 详情（事件委托）─────────────
  var lostFeedList = document.getElementById('lostFeedList');
  if (lostFeedList && !lostFeedList._lf_bound) {
    lostFeedList._lf_bound = true;
    lostFeedList.addEventListener('click', function(e) {
      var card = e.target.closest('.feed-card');
      if (!card) return;

      var itemId = card.dataset.itemId;
      var itemType = card.dataset.itemType;
      if (!itemId) return;

      Router.goTo('detail', { id: parseInt(itemId), type: itemType });
    });
  }

  // ─── 分类筛选芯片（克隆节点以移除旧监听器）───
  var lostChips = document.getElementById('lostChips');
  if (lostChips && !lostChips._lf_bound) {
    var newChips = lostChips.cloneNode(true);
    lostChips.parentNode.replaceChild(newChips, lostChips);
    newChips._lf_bound = true;

    newChips.addEventListener('click', function(e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;

      var cat = chip.dataset.filter;
      lostFoundState.category = cat;

      // 更新芯片激活样式
      var chips = newChips.querySelectorAll('.chip');
      for (var i = 0; i < chips.length; i++) {
        chips[i].classList.toggle('active', chips[i] === chip);
      }

      loadLostFoundItems(lostFoundState.tab, cat, lostFoundState.status);
    });
  }

  // ─── 状态筛选芯片（克隆节点以移除旧监听器）───
  var lostStatusChips = document.getElementById('lostStatusChips');
  if (lostStatusChips && !lostStatusChips._lf_bound) {
    var newStatusChips = lostStatusChips.cloneNode(true);
    lostStatusChips.parentNode.replaceChild(newStatusChips, lostStatusChips);
    newStatusChips._lf_bound = true;

    newStatusChips.addEventListener('click', function(e) {
      var chip = e.target.closest('.chip-sm');
      if (!chip) return;

      var st = chip.dataset.status;
      lostFoundState.status = st;

      // 更新芯片激活样式
      var chips = newStatusChips.querySelectorAll('.chip-sm');
      for (var i = 0; i < chips.length; i++) {
        chips[i].classList.toggle('active', chips[i] === chip);
      }

      loadLostFoundItems(lostFoundState.tab, lostFoundState.category, st);
    });
  }
}

// ─── 页面初始化 ────────────────────────────
function initLostFoundPage() {
  // 绑定事件
  bindLostFoundEvents();

  // 设置初始标签状态
  updateTabActive(lostFoundState.tab);

  // 如果当前路由是 lost，加载列表数据
  if (Router.currentRoute === 'lost') {
    loadLostFoundItems(lostFoundState.tab, lostFoundState.category, lostFoundState.status);
  }
}

// ─── 路由钩子：当路由切换到 lost 时自动重载 ──
// 拦截 Router.navigate，在进入 lost 时初始化
(function() {
  var originalNavigate = Router.navigate;
  Router.navigate = function(route) {
    // 先调用原始导航
    var result = originalNavigate.apply(this, arguments);

    // 如果进入 lost 页面，确保数据已加载
    if (route === 'lost') {
      // 延迟执行以确保 DOM 已更新
      setTimeout(function() {
        updateTabActive(lostFoundState.tab);
        loadLostFoundItems(lostFoundState.tab, lostFoundState.category, lostFoundState.status);
      }, 50);
    }

    return result;
  };
})();

// ─── DOMContentLoaded ───────────────────────
document.addEventListener('DOMContentLoaded', function() {
  // 仅在失物列表页初始化
  if (document.getElementById('screen-lost')) {
    initLostFoundPage();
  }
});
