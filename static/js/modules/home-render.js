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

var categoryIconMap = {
  '证件': '🪪', '数码': '🎧', '书籍': '📚',
  '服饰': '👕', '生活用品': '🧴', '运动器材': '🏀',
  '其他': '📦'
};

// ─── 首页二手推荐无限滚动状态 ─────────────────
var homeMarketPage = 1;
var homeMarketHasMore = true;
var homeMarketLoading = false;
var homeMarketObserver = null;

// ─── Render: Home ─────────────────────────────────
function renderHome() {
  try {
    var stored = localStorage.getItem('newLostItem');
    if (stored) {
      var newItem = JSON.parse(stored);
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
      return '<div class="feed-card" onclick="Router.goTo(\'detail\',{id:' + item.id + '})">' +
        '<div class="feed-card-img">' + getItemImage(item) + '</div>' +
        '<div class="feed-card-body">' +
          '<div class="feed-card-title">' + item.title + '</div>' +
          '<div class="feed-card-meta">📍 ' + item.place + ' · 🕐 ' + item.time + '</div>' +
          '<div class="feed-card-footer">' + tagHTML(item.status) + '</div>' +
        '</div>' +
      '</div>';
    }).join('');
  }

  var homeMarketList = document.getElementById('homeMarketList');
  if (homeMarketList) {
    homeMarketPage = 1;
    homeMarketHasMore = true;
    homeMarketLoading = false;

    // 确保并清理 sentinel 元素
    var sentinel = document.getElementById('homeMarketSentinel');
    if (sentinel) sentinel.remove();

    sentinel = document.createElement('div');
    sentinel.id = 'homeMarketSentinel';
    sentinel.style.cssText = 'text-align:center;padding:16px;color:#999;font-size:13px;display:none;';
    sentinel.textContent = '加载更多...';
    homeMarketList.parentNode.insertBefore(sentinel, homeMarketList.nextSibling);

    // 设置无限滚动观察器
    if (homeMarketObserver) homeMarketObserver.disconnect();
    var scrollRoot = document.getElementById('mainContent') || null;
    homeMarketObserver = new IntersectionObserver(function(entries) {
      if (entries[0].isIntersecting && homeMarketHasMore && !homeMarketLoading) {
        homeMarketObserver.unobserve(sentinel);
        homeMarketPage++;
        loadHomeMarketGoods(homeMarketList, sentinel, false);
      }
    }, { root: scrollRoot, rootMargin: '300px' });

    loadHomeMarketGoods(homeMarketList, sentinel, true);
  }

  if (typeof checkPendingMatches === 'function') {
    checkPendingMatches();
  }
}

// ─── 首页二手推荐加载 ───────────────────────────
function loadHomeMarketGoods(listEl, sentinel, reset) {
  if (reset) {
    homeMarketHasMore = true;
    listEl.innerHTML = '<div class="feed-card" style="text-align:center;padding:20px;color:#999;">推荐加载中...</div>';
  } else {
    if (homeMarketLoading || !homeMarketHasMore) return;
  }

  homeMarketLoading = true;

  var url = '/goods/list?per_page=4&page=' + homeMarketPage;
  fetch(url).then(function(resp) { return resp.json(); }).then(function(resp) {
    if (resp.code === 0 && resp.data && resp.data.length > 0) {
      var html = resp.data.map(function(item) {
        var imgHtml = item.first_image
          ? '<img src="' + item.first_image + '" alt="' + item.title + '" style="width:100%;height:100%;object-fit:cover;border-radius:10px;" onerror="this.parentElement.innerHTML=\'<span style=font-size:32px>📦</span>\'">'
          : '<span style="font-size:32px;">📦</span>';
        var desc = item.description || '';
        var metaParts = [];
        if (desc) metaParts.push(desc);
        if (item.seller_name) metaParts.push(item.seller_name);
        return '<div class="market-card" onclick="window.location.href=\'/goods/page?goods_id=' + item.goods_id + '\'">' +
          '<div class="market-card-img">' + imgHtml + '</div>' +
          '<div class="market-card-body">' +
            '<div style="font-size:13px;font-weight:700;">' + item.title + '</div>' +
            '<div class="market-price">¥' + item.price + '</div>' +
            '<div class="market-meta">' + (metaParts.length ? metaParts.join(' · ') : '') + '</div>' +
          '</div>' +
        '</div>';
      }).join('');

      if (reset) {
        listEl.innerHTML = html;
      } else {
        listEl.insertAdjacentHTML('beforeend', html);
      }

      homeMarketHasMore = resp.data.length >= 4;
      sentinel.style.display = homeMarketHasMore ? '' : 'none';
      if (homeMarketHasMore && homeMarketObserver) {
        homeMarketObserver.observe(sentinel);
      }
    } else if (reset) {
      listEl.innerHTML = '<div class="feed-card" style="text-align:center;padding:20px;color:#999;">暂无商品</div>';
      sentinel.style.display = 'none';
    }
  }).catch(function(err) {
    console.warn('加载二手推荐失败:', err);
    if (reset) {
      listEl.innerHTML = Store.secondhandItems.slice(0, 2).map(function(item) {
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
  }).finally(function() {
    homeMarketLoading = false;
  });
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
      var imgHtml = item.coverImage
        ? '<img src="' + item.coverImage + '" alt="' + item.title + '" style="width:100%;height:100%;object-fit:cover;border-radius:10px;">'
        : getItemImage(item);
      return '<div class="feed-card" onclick="Router.goTo(\'detail\',{id:' + item.id + '})">' +
        '<div class="feed-card-img">' + imgHtml + '</div>' +
        '<div class="feed-card-body">' +
          '<div class="feed-card-title">' + item.title + '</div>' +
          '<div class="feed-card-meta">📍 ' + item.place + ' · 🕐 ' + item.time + '</div>' +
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