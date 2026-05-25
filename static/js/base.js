/* ========================================
   404 Has Found — Base Logic
   路由 · 数据 · 工具函数 · 认证状态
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
  currentRoute: 'home',
  lostTab: 'found',
  scrollPositions: {}, // 存储各页面的滚动位置
  init() {
    // Load session
    MAuth.loadSession();
    
    // Handle hash navigation
    window.addEventListener('hashchange', () => this.handleHash());
    this.handleHash();
  },
  handleHash() {
    const defaultRoute = document.body.dataset.defaultRoute || 'home';
    const hash = window.location.hash.slice(1) || defaultRoute;
    this.navigate(hash);
  },
  navigate(route) {
    // 保存当前页面的滚动位置
    const mainContent = document.getElementById('mainContent');
    if (mainContent && this.currentRoute) {
      this.scrollPositions[this.currentRoute] = mainContent.scrollTop;
    }
    
    this.currentRoute = route;
    
    // Hide all screens
    $$('.screen').forEach(s => s.classList.remove('active'));
    
    // Show target screen
    const targetScreen = $(`#screen-${route}`);
    if (targetScreen) {
      targetScreen.classList.add('active');
    }
    
    // Update tabbar
    $$('.tab').forEach(t => t.classList.remove('active'));
    const activeTab = $(`.tab[data-route="${route}"]`);
    if (activeTab) activeTab.classList.add('active');
    
    // 先渲染内容（确保DOM已更新）
    if (route === 'home' && typeof renderHome === 'function') {
      renderHome();
    } else if (route === 'lost' && typeof renderLostList === 'function') {
      renderLostList();
    } else if (route === 'camera') {
      // camera页面需要先渲染UI，再绑定事件
      if (typeof renderCamera === 'function') {
        renderCamera();
      }
      if (typeof bindHomeEvents === 'function') {
        bindHomeEvents();
      }
    } else if (route === 'personal' && typeof renderProfile === 'function') {
      renderProfile();
    } else if (route === 'settings') {
      // 隐藏反馈表单（每次进入设置页重置）
      const fbForm = document.getElementById('feedbackFormCard');
      if (fbForm) fbForm.style.display = 'none';
      if (typeof bindSettingsEvents === 'function') {
        bindSettingsEvents();
      }
    }
    
    // 渲染完成后再恢复滚动位置（避免DOM重建导致位置失效）
    if (mainContent) {
      const savedScroll = this.scrollPositions[route];
      // 使用 setTimeout 确保 DOM 完全渲染后再设置滚动位置
      setTimeout(() => {
        mainContent.scrollTop = savedScroll !== undefined ? savedScroll : 0;
      }, 0);
    }
  },
  goTo(route, params) {
    this.navigate(route);
    if (params) {
      // Store params for later use
      this.params = params;
    }
  }
};

// ─── Helpers ──────────────────────────────────────
function tagHTML(status) {
  const map = {
    '已移交': '<span class="tag tag-green">已移交</span>',
    '原地': '<span class="tag tag-orange">原地</span>',
    '已领取': '<span class="tag tag-blue">已领取</span>',
    '寻找中': '<span class="tag tag-red">寻找中</span>'
  };
  return map[status] || `<span class="tag">${status}</span>`;
}

function closeModal() {
  const modalMask = document.getElementById('modalMask');
  if (modalMask) modalMask.classList.remove('show');
}

function showToast(msg) {
  const toast = document.getElementById('toast');
  if (!toast) return;
  toast.textContent = msg;
  toast.classList.add('show');
  clearTimeout(toast._tid);
  toast._tid = setTimeout(() => toast.classList.remove('show'), 2000);
}

// ─── Event Bindings ───────────────────────────────
function bindEvents() {
  // Route links — only intercept hash-based intra-page navigation
  document.addEventListener('click', e => {
    const routeEl = e.target.closest('[data-route]');
    if (routeEl) {
      // If it's an <a> link to another page (non-hash href), let browser navigate
      const href = routeEl.getAttribute('href');
      if (routeEl.tagName === 'A' && href && !href.startsWith('#')) {
        return;
      }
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
