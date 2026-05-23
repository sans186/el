/* ========================================
   404 Has Found — App Logic
   路由 · 数据 · 渲染 · 樱花 · 交互动效
   ======================================== */

// ─── Mock Data ───────────────────────────────────
const Store = {
  lostItems: [
    { id: 1, title: '黑色校园卡', category: '证件', place: '图书馆二楼', time: '2小时前', status: '已移交', mode: '安全移交', finder: '张同学', confirmer: '李老师', reward: 30, icon: '🪪', detail: '图书馆二楼阅览室发现，已移交至管理处安全保管' },
    { id: 2, title: '白色无线耳机', category: '数码', place: '第一食堂', time: '5小时前', status: '原地', mode: '发现原地', finder: '王同学', confirmer: null, reward: 20, icon: '🎧', detail: '第一食堂3号桌旁发现，物品暂留原地，请失主尽快前往' },
    { id: 3, title: '蓝色保温水杯', category: '生活用品', place: '3号教学楼', time: '1天前', status: '已领取', mode: '安全移交', finder: '赵同学', confirmer: '李老师', reward: 30, icon: '🧴', detail: '3号教学楼301教室发现，失主已成功认领' },
    { id: 4, title: '学生证 - 计算机学院', category: '证件', place: '行政楼大厅', time: '2天前', status: '已移交', mode: '安全移交', finder: '刘同学', confirmer: '张老师', reward: 30, icon: '🪪', detail: '行政楼大厅前台处发现，已移交至管理处' },
    { id: 5, title: '考研英语真题集', category: '书籍', place: '图书馆四楼', time: '3小时前', status: '原地', mode: '发现原地', finder: '陈同学', confirmer: null, reward: 15, icon: '📚', detail: '图书馆四楼自习区桌面发现，暂留原地' },
    { id: 6, title: '黑色双肩包', category: '生活用品', place: '第二食堂', time: '1天前', status: '已移交', mode: '安全移交', finder: '林同学', confirmer: '李老师', reward: 40, icon: '🎒', detail: '第二食堂2楼角落发现，包内有课本和文具，已移交管理处' },
    { id: 7, title: '钥匙串 - 带U盘', category: '其他', place: '图书馆一楼', time: '30分钟前', status: '原地', mode: '发现原地', finder: '周同学', confirmer: null, reward: 10, icon: '🔑', detail: '图书馆一楼储物柜旁发现' },
  ],
  seekingItems: [
    { id: 201, title: '灰色笔记本电脑包', category: '数码', place: '第一食堂', time: '昨天', status: '寻找中', reward: 50, icon: '💻', detail: '在第一食堂二楼丢失，内有ThinkPad笔记本和充电器，非常重要！' },
    { id: 202, title: '银色保温杯', category: '生活用品', place: '图书馆三楼', time: '2天前', status: '寻找中', reward: 20, icon: '🧴', detail: '星巴克联名款银色保温杯，上面贴有猫咪贴纸' },
    { id: 203, title: '身份证 - 李明', category: '证件', place: '行政楼附近', time: '3天前', status: '寻找中', reward: 80, icon: '🪪', detail: '办理手续时不慎遗失，姓名李明，身份证号以320开头' },
    { id: 204, title: '高等数学下册课本', category: '书籍', place: '3号教学楼201', time: '1周前', status: '寻找中', reward: 15, icon: '📚', detail: '封面有蓝色笔记，内页夹有复习笔记，考试急需' },
    { id: 205, title: 'AirPods充电盒', category: '数码', place: '操场看台', time: '4天前', status: '寻找中', reward: 60, icon: '🎧', detail: '白色AirPods Pro充电盒，上面刻有"LJ"字样' },
  ],
  secondhandItems: [
    { id: 101, title: '机械键盘 Cherry轴', category: '数码', price: 128, condition: '九成新', place: '东区宿舍', isTrusted: true, icon: '⌨️' },
    { id: 102, title: '高等数学教材套装', category: '书籍', price: 35, condition: '七成新', place: '西区面交', isTrusted: true, icon: '📚' },
    { id: 103, title: '台灯 护眼LED', category: '生活', price: 48, condition: '九五新', place: '北区面交', isTrusted: false, icon: '💡' },
    { id: 104, title: '篮球 斯伯丁', category: '运动', price: 68, condition: '八成新', place: '体育馆', isTrusted: true, icon: '🏀' },
    { id: 105, title: '冬季棉服外套', category: '服饰', price: 89, condition: '九成新', place: '东区宿舍', isTrusted: false, icon: '🧥' },
    { id: 106, title: 'iPad支架 铝合金', category: '数码', price: 25, condition: '全新', place: '南门面交', isTrusted: true, icon: '📱' },
  ],
  creditLog: [
    { id: 1, type: 'plus', title: '成功归还物品', time: '2026-05-20 14:30', points: 30 },
    { id: 2, type: 'plus', title: '安全移交至管理处', time: '2026-05-18 09:15', points: 50 },
    { id: 3, type: 'plus', title: '连续活跃奖励', time: '2026-05-15 00:00', points: 20 },
    { id: 4, type: 'minus', title: '兑换二手置顶', time: '2026-05-10 16:00', points: 100 },
    { id: 5, type: 'plus', title: '帮助他人找回物品', time: '2026-05-08 11:20', points: 40 },
    { id: 6, type: 'plus', title: '首次发布物品', time: '2026-05-01 10:00', points: 10 },
  ],
  medals: [
    { id: 1, name: '首次发布', desc: '发布第一件失物', earned: true, icon: '🔰' },
    { id: 2, name: '诚信铜章', desc: '累计积分 100', earned: true, icon: '🥉' },
    { id: 3, name: '诚信银章', desc: '累计积分 500', earned: true, icon: '🥈' },
    { id: 4, name: '诚信金章', desc: '累计积分 1000', earned: true, icon: '🥇' },
    { id: 5, name: '移交达人', desc: '安全移交 10 次', earned: false, icon: '🤝' },
    { id: 6, name: '归还之星', desc: '帮助归还 20 件', earned: false, icon: '⭐' },
    { id: 7, name: '极速发布', desc: '10秒完成发布', earned: true, icon: '⚡' },
    { id: 8, name: '校园卫士', desc: '连续活跃12月', earned: false, icon: '🛡️' },
  ]
};

// ─── Shortcuts ────────────────────────────────────
const $ = (s, c) => (c || document).querySelector(s);
const $$ = (s, c) => Array.from((c || document).querySelectorAll(s));

const getItemImage = (item) => item.icon || '📦';

// ─── Auth State ───────────────────────────────────
const MAuth = {
  isLoggedIn: false,
  user: null,
  login(sid, name) {
    this.isLoggedIn = true; this.user = { sid, name };
    localStorage.setItem('404hf_user', JSON.stringify({sid:sid, name:name}));
    updateTopbarForAuth();
    showToast('登录成功！欢迎，' + name);
  },
  logout() {
    this.isLoggedIn = false; this.user = null;
    localStorage.removeItem('404hf_user');
    updateTopbarForAuth();
    showToast('已安全退出');
  },
  loadSession() {
    try {
      var d = JSON.parse(localStorage.getItem('404hf_user'));
      if (d && d.sid) { this.isLoggedIn = true; this.user = d; }
    } catch(e) {}
    updateTopbarForAuth();
  }
};

// ─── Topbar Auth Update ───────────────────────────
function updateTopbarForAuth() {
  const brandDefault = document.getElementById('brandDefault');
  const topbarUser = document.getElementById('topbarUser');
  const topbarAvatar = document.getElementById('topbarAvatar');
  const topbarUsername = document.getElementById('topbarUsername');

  if (!brandDefault || !topbarUser) return;

  if (MAuth.isLoggedIn && MAuth.user) {
    brandDefault.style.display = 'none';
    topbarUser.classList.add('show');
    if (topbarUsername) topbarUsername.textContent = MAuth.user.name || '同学';
    if (topbarAvatar) topbarAvatar.textContent = (MAuth.user.name || '同')[0];
  } else {
    brandDefault.style.display = 'flex';
    topbarUser.classList.remove('show');
  }
}

// ─── Router ──────────────────────────────────────
const Router = {
  current: 'home',
  screens: ['home', 'lost', 'camera', 'detail', 'market', 'profile', 'personal', 'login', 'register'],
  stack: [],
  lostTab: 'found', // 'found' or 'seeking'

  init() {
    const hash = location.hash.replace('#', '') || 'home';
    const route = hash.split('/')[0];
    this.navigate(this.screens.includes(route) ? route : 'home', true);

    window.addEventListener('hashchange', () => {
      const h = location.hash.replace('#', '') || 'home';
      const r = h.split('/')[0];
      this.navigate(this.screens.includes(r) ? r : 'home', true);
    });
  },

  navigate(route, silent) {
    if (route !== this.current) {
      if (this.current !== 'home') this.stack.push(this.current);
    }
    // Auth guard: personal requires login
    if (route === 'personal' && !MAuth.isLoggedIn) { route = 'login'; }
    this.current = route;
    if (!silent) { location.hash = route; return; }

    $$('.screen').forEach(s => s.classList.remove('active'));
    const el = document.getElementById('screen-' + route);
    if (el) el.classList.add('active');

    this.renderScreen(route);
    this.updateTabBar(route);
    this.updateFab(route);

    document.getElementById('mainContent').scrollTop = 0;
    window.scrollTo({ top: 0, behavior: 'smooth' });
  },

  goBack() {
    const prev = this.stack.pop() || 'home';
    this.navigate(prev);
  },

  goTo(route, params) {
    if (params) {
      location.hash = route + '/' + Object.values(params).join('/');
    } else {
      location.hash = route;
    }
  },

  renderScreen(route) {
    switch (route) {
      case 'home': renderHome(); break;
      case 'lost': renderLostList(); break;
      case 'camera': renderCamera(); break;
      case 'detail': renderDetail(); break;
      case 'market': renderMarket(); break;
      case 'profile': renderProfile(); break;
      case 'login': break;
      case 'register': break;
      case 'personal': renderProfile(); break;
    }
  },

  updateTabBar(route) {
    $$('#tabbar .tab').forEach(t => {
      if (t.dataset.route === 'profile') {
        if (!MAuth.isLoggedIn) {
          t.href = '#login';
        } else {
          t.href = '#personal';
        }
      }
      t.classList.toggle('active', t.dataset.route === route || (route === 'personal' && t.dataset.route === 'profile'));
    });
  },

  updateFab(route) {
    const fab = document.getElementById('fabPublish');
    if (!fab) return;
    fab.classList.toggle('hidden', route === 'camera' || route === 'detail' || route === 'login' || route === 'register');
    fab.onclick = () => this.goTo('camera');
  }
};

// ─── Helpers ──────────────────────────────────────
const tagHTML = (status) => {
  const m = {
    '已领取': 'tag-green', '已移交': 'tag-indigo', '原地': 'tag-amber',
    '已接收': 'tag-indigo', '待接收': 'tag-amber', '寻找中': 'tag-red'
  };
  return `<span class="tag ${m[status] || 'tag-gray'}">${status}</span>`;
};

// ─── Render: Home ─────────────────────────────────
function renderHome() {
  const feed = document.getElementById('homeFeedList');
  if (feed) {
    feed.innerHTML = Store.lostItems.slice(0, 4).map(item => `
      <div class="feed-card" onclick="Router.goTo('detail', {id:${item.id}})">
        <div class="feed-card-img">${getItemImage(item)}</div>
        <div class="feed-card-body">
          <div class="feed-card-title">${item.title}</div>
          <div class="feed-card-meta">${item.place} · ${item.time}</div>
          <div class="feed-card-footer">
            ${tagHTML(item.status)}
            ${item.reward ? `<span class="tag tag-amber">+${item.reward}分</span>` : ''}
          </div>
        </div>
      </div>
    `).join('');
  }

  const market = document.getElementById('homeMarketList');
  if (market) {
    market.innerHTML = Store.secondhandItems.slice(0, 3).map(item => `
      <div class="feed-card" onclick="Router.goTo('market')">
        <div class="feed-card-img">${getItemImage(item)}</div>
        <div class="feed-card-body">
          <div class="feed-card-title">${item.title}</div>
          <div class="feed-card-meta">${item.place}</div>
          <div class="feed-card-footer">
            <span style="font-family:'ZCOOL KuaiLe',sans-serif;font-weight:700;color:#EF4444;">¥${item.price}</span>
            ${item.isTrusted ? '<span class="tag tag-green">诚信</span>' : ''}
          </div>
        </div>
      </div>
    `).join('');
  }
}

// ─── Render: Lost List (Split: 招领 + 寻物) ────────
let lostFilters = { cat: 'all', status: 'all' };

function renderLostList(filters) {
  filters = filters || lostFilters;
  lostFilters = filters;

  const currentTab = Router.lostTab || 'found';
  let items = currentTab === 'found' ? [...Store.lostItems] : [...Store.seekingItems];

  if (filters.cat !== 'all') {
    const catMap = { card: '证件', digital: '数码', daily: '生活用品', book: '书籍', other: '其他' };
    items = items.filter(i => i.category === (catMap[filters.cat] || filters.cat));
  }
  if (filters.status !== 'all') items = items.filter(i => i.status === filters.status);

  const feed = document.getElementById('lostFeedList');
  const empty = document.getElementById('lostEmpty');
  if (!feed) return;

  if (items.length === 0) {
    feed.innerHTML = '';
    if (empty) empty.style.display = 'block';
    return;
  }
  if (empty) empty.style.display = 'none';

  const isFound = currentTab === 'found';
  feed.innerHTML = items.map(item => {
    if (isFound) {
      return `
        <div class="feed-card" onclick="Router.goTo('detail', {id:${item.id}})">
          <div class="feed-card-img" style="width:110px;height:110px;">${getItemImage(item)}</div>
          <div class="feed-card-body">
            <div class="feed-card-title">${item.title}</div>
            <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
            <div class="feed-card-footer">
              ${tagHTML(item.status)}
              <span class="tag tag-gray">${item.category}</span>
            </div>
          </div>
        </div>`;
    } else {
      return `
        <div class="feed-card" onclick="showToast('已通知失主，感谢你的关注！')">
          <div class="feed-card-img" style="width:110px;height:110px;">${getItemImage(item)}</div>
          <div class="feed-card-body">
            <div class="feed-card-title">${item.title}</div>
            <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
            <div class="feed-card-footer">
              ${tagHTML(item.status)}
              ${item.reward ? `<span class="tag tag-amber">悬赏:¥${item.reward}</span>` : ''}
              <span class="tag tag-gray">${item.category}</span>
            </div>
          </div>
        </div>`;
    }
  }).join('');

  // Update status chips visibility (only for found items)
  const statusChips = document.getElementById('lostStatusChips');
  if (statusChips) {
    statusChips.style.display = currentTab === 'found' ? 'flex' : 'none';
  }
}

// ─── Render: Camera ───────────────────────────────
let camState = { step: 0, mode: '原地', image: false };

function renderCamera() {
  camState = { step: 0, mode: '原地', image: false };
  updateCamUI();
  updateSteps();
}

function updateCamUI() {
  const zone = document.getElementById('cameraZone');
  const form = document.getElementById('pubForm');
  const badge = document.getElementById('aiBadge');
  const btn = document.getElementById('pubBtn');

  if (camState.step === 0) {
    if (zone) zone.style.display = 'block';
    if (form) form.style.display = 'none';
    if (badge) badge.style.display = camState.image ? 'flex' : 'none';
    if (btn) btn.textContent = camState.image ? '下一步：确认信息' : '拍照上传';
    if (btn) btn.disabled = false;
  } else if (camState.step === 1) {
    if (zone) zone.style.display = 'none';
    if (form) form.style.display = 'block';
    if (badge) badge.style.display = 'none';
    if (btn) btn.textContent = '下一步：选择模式';
    if (btn) btn.disabled = false;
  } else if (camState.step === 2) {
    if (zone) zone.style.display = 'none';
    if (form) {
      form.style.display = 'block';
      const groups = form.querySelectorAll('.input-group, .input-row');
      groups.forEach(g => g.style.display = 'none');
    }
    if (btn) btn.textContent = '立即发布';
    if (btn) btn.disabled = false;
  }
}

function updateSteps() {
  const steps = $$('.pub-step');
  steps.forEach((el, i) => {
    el.classList.remove('active', 'done');
    if (i < camState.step + 1) el.classList.add('done');
    if (i === camState.step + 1) el.classList.add('active');
  });
}

function handleCamClick() {
  if (camState.step === 0 && !camState.image) {
    camState.image = true;
    updateCamUI();
    return;
  }
  if (camState.step < 2) {
    camState.step++;
    updateCamUI();
    updateSteps();
  } else {
    showToast('发布成功！');
    setTimeout(() => Router.goTo('lost'), 600);
  }
}

// ─── Render: Detail ───────────────────────────────
function renderDetail() {
  const hash = location.hash;
  const match = hash.match(/detail\/(\d+)/);
  const id = match ? parseInt(match[1]) : 1;
  const item = Store.lostItems.find(i => i.id === id) || Store.lostItems[0];
  const container = document.getElementById('detailContent');
  if (!container) return;

  const tlSteps = ['已发现', '已发布', '已移交管理处', '管理处已确认', '失主已领取', '奖励已发放'];
  const si = item.status === '已领取' ? 4 : item.status === '已移交' ? 2 : item.status === '原地' ? 1 : 3;

  container.innerHTML = `
    <button class="icon-btn" onclick="Router.goBack()" style="margin-bottom:12px;" aria-label="返回">
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"><line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/></svg>
    </button>
    <div class="detail-image">${getItemImage(item)}</div>
    <div class="detail-header">
      <h1 class="detail-title">${item.title}</h1>
      ${tagHTML(item.status)}
      ${item.reward ? `<span class="detail-reward">+${item.reward} 积分</span>` : ''}
    </div>
    <div class="detail-meta-grid">
      <div class="detail-meta-item"><div class="detail-meta-label">类别</div><div class="detail-meta-value">${item.category}</div></div>
      <div class="detail-meta-item"><div class="detail-meta-label">地点</div><div class="detail-meta-value">${item.place}</div></div>
      <div class="detail-meta-item"><div class="detail-meta-label">时间</div><div class="detail-meta-value">${item.time}</div></div>
      <div class="detail-meta-item"><div class="detail-meta-label">模式</div><div class="detail-meta-value">${item.mode}</div></div>
      <div class="detail-meta-item"><div class="detail-meta-label">发现者</div><div class="detail-meta-value">${item.finder}</div></div>
      <div class="detail-meta-item"><div class="detail-meta-label">确认人</div><div class="detail-meta-value">${item.confirmer || '待确认'}</div></div>
    </div>
    <p style="font-size:14px;color:var(--text-secondary);margin-bottom:16px;">${item.detail}</p>
    <h3 style="font-family:'ZCOOL KuaiLe',sans-serif;font-size:16px;font-weight:700;margin-bottom:12px;">状态追踪</h3>
    <div class="status-timeline">
      ${tlSteps.map((label, i) => `
        <div class="tl-item">
          <div class="tl-dot ${i < si ? 'done' : i === si ? 'active' : ''}"></div>
          <span class="tl-label">${label}</span>
        </div>
        ${i < tlSteps.length - 1 ? `<div class="tl-line ${i < si ? 'done' : ''}"></div>` : ''}
      `).join('')}
    </div>
    <div class="detail-btns">
      <button class="btn-primary-full" onclick="showModal('contact')">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/></svg>
        联系管理处
      </button>
      <button class="btn-outline-full" onclick="showModal('claim')">我是失主，我要认领</button>
    </div>
  `;
}

// ─── Render: Market ───────────────────────────────
function renderMarket(filters) {
  filters = filters || { cat: 'all' };
  let items = [...Store.secondhandItems];
  if (filters.cat !== 'all') {
    const catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
    items = items.filter(i => i.category === (catMap[filters.cat] || filters.cat));
  }
  const grid = document.getElementById('marketGrid');
  if (!grid) return;
  grid.innerHTML = items.map(item => `
    <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
      <div class="market-card-img">${getItemImage(item)}</div>
      <div class="market-card-body">
        <div style="font-size:13px;font-weight:700;">${item.title}</div>
        <div class="market-price">¥${item.price}</div>
        <div class="market-meta">
          ${item.condition}
          ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}
        </div>
      </div>
    </div>
  `).join('');
}

// ─── Render: Profile ──────────────────────────────
function renderProfile() {
  const renderMedals = (id) => {
    const el = document.getElementById(id);
    if (el) {
      el.innerHTML = Store.medals.map(m => `
        <div class="medal-item ${m.earned ? 'earned' : 'locked'}">
          <span class="medal-item-icon">${m.icon}</span>
          <div class="medal-item-name">${m.name}</div>
          <div class="medal-item-desc">${m.desc}</div>
        </div>
      `).join('');
    }
  };

  const renderLog = (id) => {
    const el = document.getElementById(id);
    if (el) {
      el.innerHTML = Store.creditLog.map(l => `
        <div class="log-item">
          <div class="log-dot ${l.type}">${l.type === 'plus' ? '+' : '-'}</div>
          <div class="log-info">
            <div class="log-title">${l.title}</div>
            <div class="log-time">${l.time}</div>
          </div>
          <div class="log-pts ${l.type}">${l.type === 'plus' ? '+' : '-'}${l.points}</div>
        </div>
      `).join('');
    }
  };

  renderMedals('medalScroll');
  renderLog('creditTimeline');
  renderMedals('medalScroll2');
  renderLog('creditTimeline2');

  // Update personal center name
  const personalName = document.getElementById('personalName');
  if (personalName && MAuth.user) {
    personalName.textContent = MAuth.user.name || '张同学';
  }
}

// ─── Modal ────────────────────────────────────────
function showModal(type) {
  const mask = document.getElementById('modalMask');
  const body = document.getElementById('modalBody');
  const foot = document.getElementById('modalFoot');
  if (!mask) return;

  if (type === 'contact') {
    body.innerHTML = `
      <h3 style="font-family:'ZCOOL KuaiLe',sans-serif;font-size:18px;font-weight:700;margin-bottom:12px;">联系管理处</h3>
      <p style="margin-bottom:8px;">管理处电话：<strong style="color:var(--primary);">010-XXXX-XXXX</strong></p>
      <p style="margin-bottom:8px;">地址：行政楼 101 室</p>
      <p style="font-size:13px;color:var(--text-secondary);">工作时间：周一至周五 9:00-17:00</p>
    `;
    foot.innerHTML = '<button class="btn-primary-full" onclick="closeModal()">知道了</button>';
  } else if (type === 'claim') {
    body.innerHTML = `
      <h3 style="font-family:'ZCOOL KuaiLe',sans-serif;font-size:18px;font-weight:700;margin-bottom:12px;">认领失物</h3>
      <p>请携带<strong>本人学生证</strong>前往管理处认领。</p>
      <p style="font-size:13px;color:var(--text-secondary);margin-top:4px;">管理处会在确认身份后将物品交还给您，系统将自动发放奖励给发现者。</p>
    `;
    foot.innerHTML = `
      <button class="btn-outline-full" onclick="closeModal()" style="flex:1;">取消</button>
      <button class="btn-primary-full" onclick="closeModal();showToast('认领请求已提交')" style="flex:1;">确认认领</button>
    `;
  }
  mask.classList.add('open');
}

function closeModal() {
  const mask = document.getElementById('modalMask');
  if (mask) mask.classList.remove('open');
}

// ─── Toast ────────────────────────────────────────
function showToast(msg) {
  const toast = document.getElementById('toast');
  if (!toast) return;
  toast.textContent = msg;
  toast.classList.add('show');
  clearTimeout(toast._tid);
  toast._tid = setTimeout(() => toast.classList.remove('show'), 2000);
}

// ─── Mobile Auth Handlers ─────────────────────────
function mHandleLogin() {
  const id = document.getElementById('mLoginId')?.value.trim();
  const pwd = document.getElementById('mLoginPwd')?.value.trim();
  if (!id) { showToast('请输入学号'); return; }
  if (!pwd || pwd.length < 3) { showToast('密码错误'); return; }
  MAuth.login(id, '张同学');
  setTimeout(() => Router.navigate('home'), 400);
}

function mHandleRegister() {
  const sid = document.getElementById('mRegSid')?.value.trim();
  const name = document.getElementById('mRegName')?.value.trim();
  const phone = document.getElementById('mRegPhone')?.value.trim();
  const pwd = document.getElementById('mRegPwd')?.value.trim();
  const pwd2 = document.getElementById('mRegPwd2')?.value.trim();
  const agree = document.getElementById('mAgree')?.checked;
  if (!sid) { showToast('请输入学号'); return; }
  if (!name) { showToast('请输入姓名'); return; }
  if (!phone) { showToast('请输入手机号'); return; }
  if (!pwd || pwd.length < 6) { showToast('密码至少6位'); return; }
  if (pwd !== pwd2) { showToast('两次密码不一致'); return; }
  if (!agree) { showToast('请同意用户协议'); return; }
  MAuth.login(sid, name);
  setTimeout(() => Router.navigate('home'), 400);
}

function mHandleLogout() {
  if (confirm('确定要退出登录吗？')) { MAuth.logout(); Router.navigate('home'); }
}

// ─── Event Bindings ───────────────────────────────
function bindEvents() {
  // Route links
  document.addEventListener('click', e => {
    const routeEl = e.target.closest('[data-route]');
    if (routeEl) {
      e.preventDefault();
      Router.navigate(routeEl.dataset.route);
    }
  });

  // Topbar avatar click → personal center
  const topbarAvatar = document.getElementById('topbarAvatar');
  if (topbarAvatar) {
    topbarAvatar.addEventListener('click', (e) => {
      e.stopPropagation();
      if (MAuth.isLoggedIn) Router.navigate('personal');
    });
  }

  // Lost tabs (招领 / 寻物)
  const lostTabs = document.getElementById('lostTabs');
  if (lostTabs) {
    lostTabs.addEventListener('click', e => {
      const tab = e.target.closest('.lost-tab');
      if (!tab) return;
      $$('#lostTabs .lost-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      Router.lostTab = tab.dataset.lostTab;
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

  // Modal mask click to close
  const modalMask = document.getElementById('modalMask');
  if (modalMask) {
    modalMask.addEventListener('click', e => {
      if (e.target === modalMask) closeModal();
    });
  }

  // Scroll effect for topbar
  let scrollTicking = false;
  const mainContent = document.getElementById('mainContent');
  if (mainContent) {
    mainContent.addEventListener('scroll', () => {
      if (!scrollTicking) {
        requestAnimationFrame(() => {
          const topbar = document.getElementById('topbar');
          if (topbar) topbar.classList.toggle('scrolled', mainContent.scrollTop > 8);
          scrollTicking = false;
        });
        scrollTicking = true;
      }
    }, { passive: true });
  }

  window.addEventListener('scroll', () => {
    if (!scrollTicking) {
      requestAnimationFrame(() => {
        const topbar = document.getElementById('topbar');
        if (topbar) topbar.classList.toggle('scrolled', window.scrollY > 8);
        scrollTicking = false;
      });
      scrollTicking = true;
    }
  }, { passive: true });
}

// ─── Init ────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  MAuth.loadSession();
  bindEvents();
  Router.init();
});
