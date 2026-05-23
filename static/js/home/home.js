/* ========================================
   404 Has Found — Home Page Logic
   渲染 · 交互 · 事件绑定
   ======================================== */

// ─── Render: Home ─────────────────────────────────
function renderHome() {
  // Render home feed
  const homeFeedList = document.getElementById('homeFeedList');
  if (homeFeedList) {
    homeFeedList.innerHTML = Store.lostItems.slice(0, 3).map(item => `
      <div class="feed-card" onclick="Router.goTo('detail',{id:${item.id}})">
        <div class="feed-card-img">${getItemImage(item)}</div>
        <div class="feed-card-body">
          <div class="feed-card-title">${item.title}</div>
          <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
          <div class="feed-card-footer">${tagHTML(item.status)}</div>
        </div>
      </div>
    `).join('');
  }

  // Render market preview
  const homeMarketList = document.getElementById('homeMarketList');
  if (homeMarketList) {
    homeMarketList.innerHTML = Store.secondhandItems.slice(0, 2).map(item => `
      <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
        <div class="market-card-img">${getItemImage(item)}</div>
        <div class="market-card-body">
          <div style="font-size:13px;font-weight:700;">${item.title}</div>
          <div class="market-price">¥${item.price}</div>
          <div class="market-meta">${item.condition} ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}</div>
        </div>
      </div>
    `).join('');
  }
}

// ─── Render: Lost List (Split: 招领 + 寻物) ────────
let currentLostTab = 'found';

function renderLostList(filters = {}) {
  const cat = filters.cat || 'all';
  const status = filters.status || 'all';
  
  let items = currentLostTab === 'found' ? [...Store.lostItems] : [...Store.seekingItems];
  
  // Filter by category
  if (cat !== 'all') {
    const catMap = { cert: '证件', digital: '数码', book: '书籍', daily: '生活用品', other: '其他' };
    items = items.filter(i => i.category === (catMap[cat] || cat));
  }
  
  // Filter by status
  if (status !== 'all') {
    items = items.filter(i => i.status === status);
  }
  
  const lostFeedList = document.getElementById('lostFeedList');
  if (lostFeedList) {
    lostFeedList.innerHTML = items.map(item => `
      <div class="feed-card" onclick="Router.goTo('detail',{id:${item.id}})">
        <div class="feed-card-img">${getItemImage(item)}</div>
        <div class="feed-card-body">
          <div class="feed-card-title">${item.title}</div>
          <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
          <div class="feed-card-footer">${tagHTML(item.status)}</div>
        </div>
      </div>
    `).join('');
    
    const empty = document.getElementById('lostEmpty');
    if (empty) empty.style.display = items.length === 0 ? 'block' : 'none';
  }
}

// ─── Render: Camera ───────────────────────────────
const camState = { step: 0, mode: 'safe' };

function renderCamera() {
  updateCamUI();
}

function updateCamUI() {
  const steps = $$('.cam-step');
  steps.forEach((s, i) => {
    s.classList.toggle('active', i === camState.step);
    s.classList.toggle('done', i < camState.step);
  });
  
  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = camState.step === 0 ? '拍 照' : '发 布';
    pubBtn.disabled = camState.step === 0;
  }
}

function updateSteps() {
  const steps = $$('.cam-step');
  steps.forEach((s, i) => {
    s.classList.toggle('active', i === camState.step);
    s.classList.toggle('done', i < camState.step);
  });
}

function handleCamClick() {
  if (camState.step === 0) {
    camState.step = 1;
    updateSteps();
    showToast('拍照成功！请填写信息');
  } else {
    showToast('发布成功！积分 +30');
    setTimeout(() => Router.navigate('home'), 1500);
  }
}

// ─── Render: Detail ───────────────────────────────
function renderDetail() {
  const id = Router.params?.id;
  if (!id) return;
  
  const item = [...Store.lostItems, ...Store.seekingItems].find(i => i.id === id);
  if (!item) return;
  
  const detailContent = document.getElementById('detailContent');
  if (detailContent) {
    detailContent.innerHTML = `
      <div class="detail-hero">
        <div class="detail-icon">${getItemImage(item)}</div>
        <h2>${item.title}</h2>
        <div style="margin-top:8px">${tagHTML(item.status)}</div>
      </div>
      <div class="detail-info">
        <div class="detail-row"><span class="detail-label">分类</span><span>${item.category}</span></div>
        <div class="detail-row"><span class="detail-label">地点</span><span>📍 ${item.place}</span></div>
        <div class="detail-row"><span class="detail-label">时间</span><span>🕐 ${item.time}</span></div>
        ${item.finder ? `<div class="detail-row"><span class="detail-label">拾取人</span><span>${item.finder}</span></div>` : ''}
        ${item.confirmer ? `<div class="detail-row"><span class="detail-label">确认人</span><span>${item.confirmer}</span></div>` : ''}
        ${item.reward ? `<div class="detail-row"><span class="detail-label">奖励积分</span><span style="color:#E8734A;font-weight:700">+${item.reward}</span></div>` : ''}
      </div>
      <div class="detail-desc">
        <h3>详情描述</h3>
        <p>${item.detail || '暂无详细描述'}</p>
      </div>
      <button class="btn-primary-full" style="margin-top:16px" onclick="showToast('已联系发布者')">联系发布者</button>
    `;
  }
}

// ─── Render: Market ───────────────────────────────
function renderMarket(filters = {}) {
  const cat = filters.cat || 'all';
  let items = [...Store.secondhandItems];
  
  if (cat !== 'all') {
    const catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
    items = items.filter(i => i.category === (catMap[cat] || cat));
  }
  
  const marketGrid = document.getElementById('marketGrid');
  if (marketGrid) {
    marketGrid.innerHTML = items.map(item => `
      <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
        <div class="market-card-img">${getItemImage(item)}</div>
        <div class="market-card-body">
          <div style="font-size:13px;font-weight:700;">${item.title}</div>
          <div class="market-price">¥${item.price}</div>
          <div class="market-meta">${item.condition} ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}</div>
        </div>
      </div>
    `).join('');
  }
}

// ─── Render: Profile ──────────────────────────────
function renderProfile() {
  if (!MAuth.isLoggedIn) {
    Router.navigate('login');
    return;
  }
  
  // Render credit log
  const creditList = document.getElementById('creditTimeline') || document.getElementById('creditTimeline2');
  if (creditList) {
    creditList.innerHTML = Store.creditLog.map(log => `
      <div class="log-item">
        <div class="log-dot ${log.type}">${log.type === 'plus' ? '+' : '-'}</div>
        <div class="log-info">
          <div class="log-title">${log.title}</div>
          <div class="log-time">${log.time}</div>
        </div>
        <div class="log-pts ${log.type}">${log.type === 'plus' ? '+' : '-'}${log.points}</div>
      </div>
    `).join('');
  }
  
  // Render medals
  const medalScroll = document.getElementById('medalScroll');
  if (medalScroll) {
    medalScroll.innerHTML = Store.medals.map(medal => `
      <div class="medal-item ${medal.earned ? 'earned' : ''}">
        <div class="medal-item-icon">${medal.icon}</div>
        <div class="medal-item-name">${medal.name}</div>
        <div class="medal-item-desc">${medal.desc}</div>
      </div>
    `).join('');
  }
}

// ─── Home Page Event Bindings ─────────────────────
function bindHomeEvents() {
  // Lost tabs (招领 / 寻物)
  const lostTabs = document.getElementById('lostTabs');
  if (lostTabs) {
    lostTabs.addEventListener('click', e => {
      const tab = e.target.closest('.lost-tab');
      if (!tab) return;
      $$('#lostTabs .lost-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      currentLostTab = tab.dataset.lostTab;
      // Reset filters
      $$('#lostChips .chip').forEach(c => c.classList.remove('active'));
      const allChip = document.querySelector('#lostChips .chip[data-filter="all"]');
      if (allChip) allChip.classList.add('active');
      $$('#lostStatusChips .chip-sm').forEach(c => c.classList.remove('active'));
      const allStatus = document.querySelector('#lostStatusChips .chip-sm[data-status="all"]');
      if (allStatus) allStatus.classList.add('active');
      renderLostList({ cat: 'all', status: 'all' });
    });
  }

  // Filter chips: Lost
  const lostChips = document.getElementById('lostChips');
  if (lostChips) {
    lostChips.addEventListener('click', e => {
      const chip = e.target.closest('.chip');
      if (!chip) return;
      $$('#lostChips .chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const statusActive = document.querySelector('#lostStatusChips .chip-sm.active');
      renderLostList({ cat: chip.dataset.filter, status: statusActive ? statusActive.dataset.status : 'all' });
    });
  }

  // Status chips
  const lostStatusChips = document.getElementById('lostStatusChips');
  if (lostStatusChips) {
    lostStatusChips.addEventListener('click', e => {
      const chip = e.target.closest('.chip-sm');
      if (!chip) return;
      $$('#lostStatusChips .chip-sm').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const catActive = document.querySelector('#lostChips .chip.active');
      renderLostList({ cat: catActive ? catActive.dataset.filter : 'all', status: chip.dataset.status });
    });
  }

  // Market filter chips
  const marketChips = document.getElementById('marketChips');
  if (marketChips) {
    marketChips.addEventListener('click', e => {
      const chip = e.target.closest('.chip');
      if (!chip) return;
      $$('#marketChips .chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      renderMarket({ cat: chip.dataset.filter });
    });
  }

  // Market search
  const marketSearch = document.getElementById('marketSearch');
  if (marketSearch) {
    marketSearch.addEventListener('input', (e) => {
      const q = e.target.value.toLowerCase();
      const activeChip = document.querySelector('#marketChips .chip.active');
      const cat = activeChip ? activeChip.dataset.filter : 'all';
      let items = [...Store.secondhandItems];
      const catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
      if (cat !== 'all') items = items.filter(i => i.category === (catMap[cat] || cat));
      if (q) items = items.filter(i => i.title.toLowerCase().includes(q));
      const grid = document.getElementById('marketGrid');
      if (grid) {
        grid.innerHTML = items.map(item => `
          <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
            <div class="market-card-img">${getItemImage(item)}</div>
            <div class="market-card-body">
              <div style="font-size:13px;font-weight:700;">${item.title}</div>
              <div class="market-price">¥${item.price}</div>
              <div class="market-meta">${item.condition} ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}</div>
            </div>
          </div>
        `).join('');
      }
    });
  }

  // Home search -> navigate to lost
  const homeSearch = document.getElementById('homeSearch');
  if (homeSearch) {
    homeSearch.addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        Router.navigate('lost');
        const q = e.target.value.toLowerCase();
        if (q) {
          setTimeout(() => {
            const items = Store.lostItems.filter(i =>
              i.title.toLowerCase().includes(q) || i.place.includes(q) || i.category.includes(q)
            );
            const feed = document.getElementById('lostFeedList');
            if (feed) {
              feed.innerHTML = items.map(item => `
                <div class="feed-card" onclick="Router.goTo('detail',{id:${item.id}})">
                  <div class="feed-card-img" style="width:110px;height:110px;">${getItemImage(item)}</div>
                  <div class="feed-card-body">
                    <div class="feed-card-title">${item.title}</div>
                    <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
                    <div class="feed-card-footer">${tagHTML(item.status)}</div>
                  </div>
                </div>
              `).join('');
              const empty = document.getElementById('lostEmpty');
              if (empty) empty.style.display = items.length === 0 ? 'block' : 'none';
            }
          }, 100);
        }
      }
    });
  }

  // Camera zone click
  const cameraZone = document.getElementById('cameraZone');
  if (cameraZone) {
    cameraZone.addEventListener('click', () => { if (camState.step === 0) handleCamClick(); });
  }

  // Publish button
  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.addEventListener('click', handleCamClick);
  }

  // Mode selection
  document.addEventListener('click', e => {
    const modeCard = e.target.closest('.mode-card');
    if (!modeCard) return;
    $$('.mode-card').forEach(m => m.classList.remove('selected'));
    modeCard.classList.add('selected');
    camState.mode = modeCard.dataset.mode;
  });
}

// ─── Init Home Page ───────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  // Only run on pages that have home content
  if (document.getElementById('screen-home') || 
      document.getElementById('screen-lost') ||
      document.getElementById('screen-camera') ||
      document.getElementById('screen-market') ||
      document.getElementById('screen-profile')) {
    bindHomeEvents();
  }
});
