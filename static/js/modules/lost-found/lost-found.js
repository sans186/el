/* ========================================
   404 Has Found — Lost & Found Page Module
   失物招领主页面：标签切换 / API 数据加载 / 卡片点击跳转 / 筛选 / 搜索
   招领启事与寻物启事各自独立的状态筛选词条和搜索池
   依赖: base.js (Store, Router, $$, showToast, tagHTML, getItemImage)
   ======================================== */

// ─── 状态筛选词条定义 ──────────────────────
// 招领启事（found）：原地 / 已移交 / 已领取
var FOUND_STATUS_CHIPS = [
  { label: '全部状态', value: 'all' },
  { label: '原地', value: '原地' },
  { label: '已移交', value: '已移交' },
  { label: '已领取', value: '已领取' }
];

// 寻物启事（seeking）：已找到 / 未找到 / 已归还
// 注意："已归还"对应数据库 status='returned'，若数据库尚无此值，查询将返回空
var SEEKING_STATUS_CHIPS = [
  { label: '全部状态', value: 'all' },
  { label: '已找到', value: '已找到' },
  { label: '未找到', value: '未找到' },
  { label: '已归还', value: '已归还' }
];

// ─── 认领状态筛选词条（仅招领启事） ──────────
var CLAIM_STATUS_CHIPS = [
  { label: '全部认领状态', value: 'all' },
  { label: '已认领', value: 'claimed' },
  { label: '未认领', value: 'unclaimed' }
];

// ─── 页面状态 ──────────────────────────────
var lostFoundState = {
  tab: 'found',          // 'found' | 'seeking'
  category: 'all',       // 'all' | 'card' | 'digital' | 'daily' | 'book' | 'other'
  status: 'all',         // 当前选中的处理状态标签值
  claimStatus: 'all',    // 当前选中的认领状态: 'all' | 'claimed' | 'unclaimed'
  keyword: '',           // 搜索关键词
  items: [],             // 当前缓存的列表数据
  loading: false,
  searchTimer: null      // 防抖定时器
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

// ─── 时间格式化（中文可读格式） ─────────
/**
 * 将后端返回的时间字符串转为中文可读格式。
 * 支持输入: "2026-06-06 14:00:00", "2026-06-06T14:00:00", "Sat, 06 Jun 2026 14:00:00 GMT"
 * 输出: "2026年6月6日 14:00"
 */
function formatTimeChinese(timeStr) {
  if (!timeStr) return '';
  // 尝试解析各种格式
  var d = null;
  // 先尝试直接解析（兼容 ISO 和中文环境）
  var t = Date.parse(timeStr);
  if (!isNaN(t)) {
    d = new Date(t);
  }
  // 如果解析失败，尝试提取 2026-06-06 14:00 模式
  if (!d || isNaN(d.getTime())) {
    var m = timeStr.match(/(\d{4})-(\d{1,2})-(\d{1,2})[\sT](\d{1,2}):(\d{2})/);
    if (m) {
      d = new Date(parseInt(m[1]), parseInt(m[2]) - 1, parseInt(m[3]),
                   parseInt(m[4]), parseInt(m[5]));
    }
  }
  if (!d || isNaN(d.getTime())) return timeStr;
  return d.getFullYear() + '年' + (d.getMonth() + 1) + '月' + d.getDate() + '日 ' +
         String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
}

// ─── 状态标签 HTML ─────────────────────────
function statusTagHTML(status) {
  var map = {
    'pending': '<span class="tag tag-orange">待认领</span>',
    'claimed': '<span class="tag tag-green">已领取</span>',
    'expired': '<span class="tag tag-gray">已过期</span>',
    'searching': '<span class="tag tag-red">寻找中</span>',
    'found': '<span class="tag tag-green">已找到</span>',
    'returned': '<span class="tag tag-blue">已归还</span>',
    '原地': '<span class="tag tag-orange">原地</span>',
    '已移交': '<span class="tag tag-green">已移交</span>',
    '已领取': '<span class="tag tag-blue">已领取</span>'
  };
  return map[status] || '<span class="tag">' + status + '</span>';
}

// ─── 获取当前标签页的状态词条列表 ────────
function getStatusChipsForTab(tab) {
  return tab === 'seeking' ? SEEKING_STATUS_CHIPS : FOUND_STATUS_CHIPS;
}

// ─── 动态渲染状态筛选芯片 ────────────────
function renderStatusChips(tab) {
  var container = document.getElementById('lostStatusChips');
  if (!container) return;

  var chips = getStatusChipsForTab(tab);
  var currentStatus = lostFoundState.status;

  // 如果当前选中的状态不在新标签页的词条列表中，重置为 'all'
  var foundInList = false;
  for (var i = 0; i < chips.length; i++) {
    if (chips[i].value === currentStatus) { foundInList = true; break; }
  }
  if (!foundInList) {
    lostFoundState.status = 'all';
    currentStatus = 'all';
  }

  container.innerHTML = chips.map(function(chip) {
    var activeClass = (chip.value === currentStatus) ? ' active' : '';
    return '<button class="chip-sm' + activeClass + '" data-status="' + chip.value + '">' + chip.label + '</button>';
  }).join('');
}

// ─── 动态渲染认领状态筛选芯片（仅招领启事可见） ──
function renderClaimStatusChips() {
  var container = document.getElementById('lostClaimStatusChips');
  if (!container) return;
  var cur = lostFoundState.claimStatus;
  if (lostFoundState.tab === 'seeking') { container.style.display = 'none'; return; }
  container.style.display = '';
  container.innerHTML = CLAIM_STATUS_CHIPS.map(function(chip) {
    var cls = (chip.value === cur) ? ' active' : '';
    return '<button class="chip-sm' + cls + '" data-claim-status="' + chip.value + '">' + chip.label + '</button>';
  }).join('');
  bindClaimStatusChipEvents();
}

// ─── 绑定认领状态芯片事件 ──────────────
function bindClaimStatusChipEvents() {
  var container = document.getElementById('lostClaimStatusChips');
  if (!container || container._claim_bound) return;
  container._claim_bound = true;
  container.addEventListener('click', function(e) {
    var chip = e.target.closest('.chip-sm');
    if (!chip) return;
    lostFoundState.claimStatus = chip.dataset.claimStatus;
    // 更新激活样式
    var chips = container.querySelectorAll('.chip-sm');
    for (var i = 0; i < chips.length; i++) chips[i].classList.toggle('active', chips[i] === chip);
    loadLostFoundItems(lostFoundState.tab, lostFoundState.category, lostFoundState.status, lostFoundState.keyword);
  });
}

// ─── 从 API 加载列表数据 ──────────────────
function loadLostFoundItems(tab, category, status, keyword) {
  if (lostFoundState.loading) return;
  lostFoundState.loading = true;

  var lostFeedList = document.getElementById('lostFeedList');
  if (lostFeedList) {
    lostFeedList.innerHTML = '<div class="feed-card" style="text-align:center;color:#999;padding:32px;">加载中...</div>';
  }

  var params = 'tab=' + encodeURIComponent(tab)
    + '&category=' + encodeURIComponent(category)
    + '&status=' + encodeURIComponent(status)
    + '&claim_status=' + encodeURIComponent(lostFoundState.claimStatus);

  if (keyword) {
    params += '&keyword=' + encodeURIComponent(keyword);
  }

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
    if (empty) {
      if (lostFoundState.keyword) {
        empty.innerHTML = '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg><p>没有找到匹配 "<strong>' + lostFoundState.keyword + '</strong>" 的物品</p>';
      } else {
        empty.innerHTML = '<svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg><p>没有找到匹配的物品</p>';
      }
      empty.style.display = 'block';
    }
    return;
  }

  if (empty) empty.style.display = 'none';

  lostFeedList.innerHTML = items.map(function(item) {
    var desc = item.description || '';
    var title = item.title || desc.substring(0, 30) || '无标题';
    var location = item.location || '未知地点';
    // 使用 formatTimeChinese 格式化时间，确保中文可读格式
    var rawTime = item.lost_time || item.found_time || item.create_time || '';
    var time = formatTimeChinese(rawTime);
    var status = item.status || '';
    var icon = getCategoryIcon(desc || title);

    // 卡片图片：优先真实图片，加载失败或不存在时回退到 emoji 图标
    var imgHtml;
    if (item.image) {
      imgHtml = '<img src="' + item.image + '" alt="' + title + '"'
        + ' style="width:100%;height:100%;object-fit:cover;border-radius:10px;"'
        + ' onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'flex\';"'
        + '>';
      imgHtml += '<span class="card-emoji" style="display:none;">' + icon + '</span>';
    } else {
      imgHtml = '<span class="card-emoji">' + icon + '</span>';
    }

    var typeLabel = (item.type === 'seeking') ? '寻物' : '招领';

    // 确保 id 是有效数字，防止非数字值进入 data-item-id 导致跳转错误
    var safeId = (typeof item.id === 'number' || (typeof item.id === 'string' && /^\d+$/.test(item.id))) ? item.id : '';

    // 认领徽章（仅招领启事）
    var claimBadge = '';
    if (item.type === 'found' && item.is_claimed) {
      claimBadge = item.claimed_by_me
        ? '<span class="tag tag-blue" style="margin-left:6px;">我认领的</span>'
        : '<span class="tag tag-green" style="margin-left:6px;">已认领</span>';
    }

    return '<div class="feed-card" data-item-id="' + safeId + '" data-item-type="' + (item.type || lostFoundState.tab) + '" style="cursor:pointer;">'
      + '<div class="feed-card-img">'
        + imgHtml
        + '<span class="card-type-badge">' + typeLabel + '</span>'
      + '</div>'
      + '<div class="feed-card-body">'
        + '<div class="feed-card-title">' + title + '</div>'
        + '<div class="feed-card-meta">📍 ' + location + (time ? ' · 🕐 ' + time : '') + '</div>'
        + '<div class="feed-card-footer">' + statusTagHTML(status) + claimBadge + '</div>'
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
  var keyword = filters.keyword !== undefined ? filters.keyword : lostFoundState.keyword;

  lostFoundState.category = cat;
  lostFoundState.status = status;
  lostFoundState.keyword = keyword;

  renderStatusChips(tab);
  renderClaimStatusChips();
  loadLostFoundItems(tab, cat, status, keyword);
}

// ─── 渲染详情（覆盖 home.js 版本）─────────
function renderDetail() {
  var id = Router.params ? Router.params.id : null;
  var type = Router.params ? Router.params.type : null;

  if (!id) {
    var detailContent = document.getElementById('detailContent');
    if (detailContent) {
      detailContent.innerHTML = '<div style="text-align:center;padding:40px;color:#999;">物品信息缺失，请返回列表重试</div>';
    }
    console.warn('[lost-found] renderDetail: 缺少物品 ID，Router.params=', Router.params);
    return;
  }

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
      var time = formatTimeChinese(item.time || item.lost_time || item.found_time || item.create_time || '');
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

      var newTab = tab.dataset.lostTab;
      if (newTab === lostFoundState.tab) return;

      lostFoundState.tab = newTab;
      lostFoundState.category = 'all';
      lostFoundState.status = 'all';
      lostFoundState.claimStatus = 'all';

      updateTabActive(newTab);

      // 重置分类筛选芯片
      var catChips = document.querySelectorAll('#lostChips .chip');
      for (var i = 0; i < catChips.length; i++) {
        catChips[i].classList.toggle('active', catChips[i].dataset.filter === 'all');
      }

      // 动态渲染新标签页的状态筛选词条
      renderStatusChips(newTab);
      renderClaimStatusChips();  // 认领状态筛选仅对招领启事显示

      // 重新绑定状态芯片事件（因为 HTML 已刷新）
      bindStatusChipEvents();

      loadLostFoundItems(newTab, 'all', 'all', lostFoundState.keyword);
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

      // 验证 ID 必须为数字，防止中文或其他非数字值进入 URL
      if (!/^\d+$/.test(itemId)) {
        console.warn('[lost-found] 卡片 itemId 不是有效数字，跳过跳转:', itemId);
        return;
      }

      // 根据物品类型跳转到对应的独立详情页面
      // 招领启事（found_item）→ /lost/detail?id={found_id}
      // 寻物启事（lost_item）→ /find/detail?id={lost_id}
      if (itemType === 'found') {
        window.location.href = '/lost/detail?id=' + encodeURIComponent(itemId);
      } else {
        window.location.href = '/find/detail?id=' + encodeURIComponent(itemId);
      }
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

      var chips = newChips.querySelectorAll('.chip');
      for (var i = 0; i < chips.length; i++) {
        chips[i].classList.toggle('active', chips[i] === chip);
      }

      loadLostFoundItems(lostFoundState.tab, cat, lostFoundState.status, lostFoundState.keyword);
    });
  }

  // ─── 状态筛选芯片（事件委托，每次 renderStatusChips 后需重新绑定）──
  bindStatusChipEvents();

  // ─── 搜索框输入（防抖 300ms）─────────────
  var searchInput = document.getElementById('lostSearchInput');
  if (searchInput && !searchInput._lf_bound) {
    searchInput._lf_bound = true;
    searchInput.addEventListener('input', function() {
      var keyword = this.value.trim();
      lostFoundState.keyword = keyword;

      if (lostFoundState.searchTimer) {
        clearTimeout(lostFoundState.searchTimer);
      }

      lostFoundState.searchTimer = setTimeout(function() {
        loadLostFoundItems(
          lostFoundState.tab,
          lostFoundState.category,
          lostFoundState.status,
          keyword
        );
      }, 300);
    });

    searchInput.addEventListener('keydown', function(e) {
      if (e.key === 'Enter') {
        if (lostFoundState.searchTimer) {
          clearTimeout(lostFoundState.searchTimer);
        }
        var keyword = this.value.trim();
        lostFoundState.keyword = keyword;
        loadLostFoundItems(
          lostFoundState.tab,
          lostFoundState.category,
          lostFoundState.status,
          keyword
        );
      }
    });
  }
}

// ─── 绑定状态筛选芯片点击事件 ────────────
function bindStatusChipEvents() {
  var container = document.getElementById('lostStatusChips');
  if (!container) return;

  // 克隆节点以清除旧监听器
  var newContainer = container.cloneNode(true);
  container.parentNode.replaceChild(newContainer, container);

  newContainer.addEventListener('click', function(e) {
    var chip = e.target.closest('.chip-sm');
    if (!chip) return;

    var st = chip.dataset.status;
    lostFoundState.status = st;

    // 更新激活样式
    var chips = newContainer.querySelectorAll('.chip-sm');
    for (var i = 0; i < chips.length; i++) {
      chips[i].classList.toggle('active', chips[i].dataset.status === st);
    }

    loadLostFoundItems(lostFoundState.tab, lostFoundState.category, st, lostFoundState.keyword);
  });
}

// ─── 页面初始化 ────────────────────────────
function initLostFoundPage() {
  // 检查是否有来自首页搜索的关键词（通过 sessionStorage 传递）
  var storedKeyword = sessionStorage.getItem('lostSearchKeyword');
  if (storedKeyword) {
    lostFoundState.keyword = storedKeyword;
    sessionStorage.removeItem('lostSearchKeyword');
    var searchInput = document.getElementById('lostSearchInput');
    if (searchInput) {
      searchInput.value = storedKeyword;
    }
  }

  // 动态渲染当前标签页的状态筛选词条
  renderStatusChips(lostFoundState.tab);
  renderClaimStatusChips();

  bindLostFoundEvents();
  updateTabActive(lostFoundState.tab);

  if (Router.currentRoute === 'lost') {
    loadLostFoundItems(lostFoundState.tab, lostFoundState.category, lostFoundState.status, lostFoundState.keyword);
  }
}

// ─── 路由钩子：当路由切换到 lost 时自动重载 ──
(function() {
  var originalNavigate = Router.navigate;
  Router.navigate = function(route) {
    var result = originalNavigate.apply(this, arguments);

    if (route === 'lost') {
      setTimeout(function() {
        updateTabActive(lostFoundState.tab);
      }, 50);
    }

    return result;
  };
})();

// ─── 监听 pageshow 事件：从浏览器缓存（前进/后退）恢复时刷新数据 ──
window.addEventListener('pageshow', function(event) {
  if (event.persisted && Router.currentRoute === 'lost') {
    console.log('[lost-found] bfcache 恢复，刷新列表数据');
    loadLostFoundItems(lostFoundState.tab, lostFoundState.category, lostFoundState.status, lostFoundState.keyword);
  }
});

// ─── DOMContentLoaded ───────────────────────
document.addEventListener('DOMContentLoaded', function() {
  if (document.getElementById('screen-lost')) {
    initLostFoundPage();
  }
});
