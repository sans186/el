/* ========================================
   404 Has Found — Home/Lost/Market Render Module
   首页、失物列表、详情、二手市场渲染
   依赖: base.js (Store, getItemImage, tagHTML),
         match-modals.js (checkPendingMatches)
   ======================================== */

// ─── 失物列表标签状态 ─────────────────────────────
var currentLostTab = (function() {
  try {
    var stored = localStorage.getItem('seekingItems');
    if (stored && JSON.parse(stored).length > 0) return 'seeking';
  } catch(e) {}
  return 'found';
})();

// ─── 时间格式化（中文可读格式） ─────────
function formatDisplayTime(timeStr) {
  if (!timeStr) return '';
  var t = Date.parse(timeStr);
  if (!isNaN(t)) {
    var d = new Date(t);
    return d.getFullYear() + '年' + (d.getMonth() + 1) + '月' + d.getDate() + '日 ' +
           String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  }
  var m = timeStr.match(/(\d{4})-(\d{1,2})-(\d{1,2})[\sT](\d{1,2}):(\d{2})/);
  if (m) {
    var d2 = new Date(parseInt(m[1]), parseInt(m[2]) - 1, parseInt(m[3]),
                      parseInt(m[4]), parseInt(m[5]));
    if (!isNaN(d2.getTime())) {
      return d2.getFullYear() + '年' + (d2.getMonth() + 1) + '月' + d2.getDate() + '日 ' +
             String(d2.getHours()).padStart(2, '0') + ':' + String(d2.getMinutes()).padStart(2, '0');
    }
  }
  return timeStr;
}

// ─── ID 安全校验 ──────────────────────────
function safeId(id) {
  return (typeof id === 'number' || (typeof id === 'string' && /^\d+$/.test(id))) ? id : '';
}

// ─── Render: Home ─────────────────────────────────
function renderHome() {
  try {
    var stored = localStorage.getItem('newLostItem');
    if (stored) {
      var newItem = JSON.parse(stored);
      var categoryIconMap = {
        '证件': '🪪', '数码': '🎧', '书籍': '📚',
        '服饰': '👕', '生活用品': '🧴', '运动器材': '🏀',
        '其他': '📦'
      };
      newItem.icon = categoryIconMap[newItem.category] || '📦';
      Store.lostItems.unshift(newItem);
      localStorage.removeItem('newLostItem');
    }
  } catch (e) {
    console.warn('[主页] 读取新物品缓存失败:', e);
  }

  var homeFeedList = document.getElementById('homeFeedList');
  if (homeFeedList) {
    homeFeedList.innerHTML = Store.lostItems.slice(0, 3).map(function(item) {
      var sid = safeId(item.id);
      return '<div class="feed-card"' + (sid ? ' onclick="Router.goTo(\'detail\',{id:' + sid + '})"' : '') + '>' +
        '<div class="feed-card-img">' + getItemImage(item) + '</div>' +
        '<div class="feed-card-body">' +
          '<div class="feed-card-title">' + item.title + '</div>' +
          '<div class="feed-card-meta">📍 ' + item.place + ' · 🕐 ' + formatDisplayTime(item.time) + '</div>' +
          '<div class="feed-card-footer">' + tagHTML(item.status) + '</div>' +
        '</div>' +
      '</div>';
    }).join('');
  }

  var homeMarketList = document.getElementById('homeMarketList');
  if (homeMarketList) {
    homeMarketList.innerHTML = Store.secondhandItems.slice(0, 2).map(function(item) {
      return '<div class="market-card" onclick="showToast(\'已联系 ' + (item.isTrusted ? '诚信用户' : '卖家') + '\')">' +
        '<div class="market-card-img">' + getItemImage(item) + '</div>' +
        '<div class="market-card-body">' +
          '<div style="font-size:13px;font-weight:700;">' + item.title + '</div>' +
          '<div class="market-price">¥' + item.price + '</div>' +
          '<div class="market-meta">' + item.condition + ' ' + (item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : '') + '</div>' +
        '</div>' +
      '</div>';
    }).join('');
  }

  if (typeof checkPendingMatches === 'function') {
    checkPendingMatches();
  }
}

// ─── Render: Lost List ────────────────────────────
function renderLostList(filters) {
  if (!filters) filters = {};
  var cat = filters.cat || 'all';
  var status = filters.status || 'all';

  var items = currentLostTab === 'found' ? Store.lostItems.slice() : Store.seekingItems.slice();

  items.sort(function(a, b) {
    var ta = a.publishedAt || '';
    var tb = b.publishedAt || '';
    if (ta > tb) return -1;
    if (ta < tb) return 1;
    return 0;
  });

  if (cat !== 'all') {
    var catMap = { cert: '证件', digital: '数码', book: '书籍', daily: '生活用品', other: '其他' };
    items = items.filter(function(i) { return i.category === (catMap[cat] || cat); });
  }

  if (status !== 'all') {
    items = items.filter(function(i) { return i.status === status; });
  }

  var lostFeedList = document.getElementById('lostFeedList');
  if (lostFeedList) {
    lostFeedList.innerHTML = items.map(function(item) {
      var sid = safeId(item.id);
      var imgHtml = item.coverImage
        ? '<img src="' + item.coverImage + '" alt="' + item.title + '" style="width:100%;height:100%;object-fit:cover;border-radius:10px;">'
        : getItemImage(item);
      return '<div class="feed-card"' + (sid ? ' onclick="Router.goTo(\'detail\',{id:' + sid + '})"' : '') + '>' +
        '<div class="feed-card-img">' + imgHtml + '</div>' +
        '<div class="feed-card-body">' +
          '<div class="feed-card-title">' + item.title + '</div>' +
          '<div class="feed-card-meta">📍 ' + item.place + ' · 🕐 ' + formatDisplayTime(item.time) + '</div>' +
          '<div class="feed-card-footer">' + tagHTML(item.status) + '</div>' +
        '</div>' +
      '</div>';
    }).join('');

    var empty = document.getElementById('lostEmpty');
    if (empty) empty.style.display = items.length === 0 ? 'block' : 'none';
  }
}

// ─── Render: Detail ───────────────────────────────
function renderDetail() {
  var id = Router.params ? Router.params.id : null;
  if (!id) return;

  var allItems = Store.lostItems.concat(Store.seekingItems);
  var item = allItems.find(function(i) { return i.id === id; });
  if (!item) return;

  var detailContent = document.getElementById('detailContent');
  if (detailContent) {
    detailContent.innerHTML =
      '<div class="detail-hero">' +
        '<div class="detail-icon">' + getItemImage(item) + '</div>' +
        '<h2>' + item.title + '</h2>' +
        '<div style="margin-top:8px">' + tagHTML(item.status) + '</div>' +
      '</div>' +
      '<div class="detail-info">' +
        '<div class="detail-row"><span class="detail-label">分类</span><span>' + item.category + '</span></div>' +
        '<div class="detail-row"><span class="detail-label">地点</span><span>📍 ' + item.place + '</span></div>' +
        '<div class="detail-row"><span class="detail-label">时间</span><span>🕐 ' + item.time + '</span></div>' +
        (item.finder ? '<div class="detail-row"><span class="detail-label">拾取人</span><span>' + item.finder + '</span></div>' : '') +
        (item.confirmer ? '<div class="detail-row"><span class="detail-label">确认人</span><span>' + item.confirmer + '</span></div>' : '') +
        (item.reward ? '<div class="detail-row"><span class="detail-label">奖励积分</span><span style="color:#E8734A;font-weight:700">+' + item.reward + '</span></div>' : '') +
      '</div>' +
      '<div class="detail-desc">' +
        '<h3>详情描述</h3>' +
        '<p>' + (item.detail || '暂无详细描述') + '</p>' +
      '</div>' +
      '<button class="btn-primary-full" style="margin-top:16px" onclick="showToast(\'已联系发布者\')">联系发布者</button>';
  }
}

// ─── Render: Market ───────────────────────────────
function renderMarket(filters) {
  if (!filters) filters = {};
  var cat = filters.cat || 'all';
  var items = Store.secondhandItems.slice();

  if (cat !== 'all') {
    var catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
    items = items.filter(function(i) { return i.category === (catMap[cat] || cat); });
  }

  var marketGrid = document.getElementById('marketGrid');
  if (marketGrid) {
    marketGrid.innerHTML = items.map(function(item) {
      return '<div class="market-card" onclick="showToast(\'已联系 ' + (item.isTrusted ? '诚信用户' : '卖家') + '\')">' +
        '<div class="market-card-img">' + getItemImage(item) + '</div>' +
        '<div class="market-card-body">' +
          '<div style="font-size:13px;font-weight:700;">' + item.title + '</div>' +
          '<div class="market-price">¥' + item.price + '</div>' +
          '<div class="market-meta">' + item.condition + ' ' + (item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : '') + '</div>' +
        '</div>' +
      '</div>';
    }).join('');
  }
}