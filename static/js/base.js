/* ========================================
   404 Has Found — Base Logic
   路由 · 数据 · 工具函数 · 认证状态
   ======================================== */

// ─── Mock Data ───────────────────────────────────
const Store = {
  lostItems: [],
  seekingItems: [],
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

// ─── Data Loader: 从 localStorage 加载动态数据 ─────
// 如需对接真实后端 API，将此函数改为 fetch('/api/seeking-items') 即可
function loadItemsFromStorage() {
  try {
    var seekingStored = localStorage.getItem('seekingItems');
    if (seekingStored) {
      Store.seekingItems = JSON.parse(seekingStored);
    }
  } catch (e) {
    console.warn('读取 seekingItems 缓存失败:', e);
  }
}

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
    showToast('登录成功！欢迎，' + name, 'success');
  },
  logout() {
    this.isLoggedIn = false; this.user = null;
    localStorage.removeItem('404hf_user');
    updateTopbarForAuth();
    showToast('已安全退出');
  },
  loadSession() {
    // 优先检查服务端会话（由 base.html 设置的 CURRENT_UID）
    if (typeof CURRENT_UID !== 'undefined' && CURRENT_UID) {
      this.isLoggedIn = true;
      this.user = { uid: CURRENT_UID };
    } else {
      try {
        var d = JSON.parse(localStorage.getItem('404hf_user'));
        if (d && d.sid) { this.isLoggedIn = true; this.user = d; }
      } catch(e) {}
    }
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
    if (topbarUsername) {
      topbarUsername.textContent = MAuth.user.name || MAuth.user.email || '同学';
    }
    // 更新头像文字回退（不破坏 img 结构）
    if (topbarAvatar) {
      var avatarText = topbarAvatar.querySelector('.topbar-avatar-text');
      if (avatarText) {
        var name = MAuth.user.name || MAuth.user.email || '';
        avatarText.textContent = name ? name[0] : '用';
      }
    }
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
    // Load dynamic items from localStorage
    loadItemsFromStorage();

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
    } else if (route === 'detail' && typeof renderDetail === 'function') {
      renderDetail();
    } else if (route === 'camera') {
      if (typeof renderCamera === 'function') {
        renderCamera();
      }
      if (typeof bindHomeEvents === 'function') {
        bindHomeEvents();
      }
    } else if (route === 'personal' && typeof renderProfile === 'function') {
      renderProfile();
    } else if (route === 'settings') {
      const fbForm = document.getElementById('feedbackFormCard');
      if (fbForm) fbForm.style.display = 'none';
      if (typeof bindSettingsEvents === 'function') {
        bindSettingsEvents();
      }
    }

    // 渲染完成后再恢复滚动位置
    if (mainContent) {
      const savedScroll = this.scrollPositions[route];
      setTimeout(() => {
        mainContent.scrollTop = savedScroll !== undefined ? savedScroll : 0;
      }, 0);
    }
  },
  goTo(route, params) {
    // 必须在 navigate() 之前设置 params，因为 navigate() 会同步调用
    // renderDetail() 等渲染函数，这些函数依赖 Router.params
    if (params) {
      this.params = params;
    }
    this.navigate(route);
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

var TOAST_ICONS = { info: '💬', success: '✅', error: '❌', warning: '⚠️' };

function showToast(msg, type) {
  type = type || 'info';
  var toast = document.getElementById('toast');
  var icon = document.getElementById('toastIcon');
  var msgEl = document.getElementById('toastMsg');
  if (!toast || !msgEl) return;
  // 清除之前的类型
  toast.classList.remove('toast--info', 'toast--success', 'toast--error', 'toast--warning');
  toast.classList.add('toast--' + type);
  if (icon) icon.textContent = TOAST_ICONS[type] || '';
  msgEl.textContent = msg;
  toast.classList.add('show');
  clearTimeout(toast._tid);
  var duration = (type === 'error') ? 3500 : 2500;
  toast._tid = setTimeout(function() { toast.classList.remove('show'); }, duration);
}

function showConfirm(msg, opts) {
  opts = opts || {};
  return new Promise(function(resolve) {
    var mask = document.getElementById('confirmMask');
    var iconEl = document.getElementById('confirmIcon');
    var titleEl = document.getElementById('confirmTitle');
    var msgEl = document.getElementById('confirmMsg');
    var cancelBtn = document.getElementById('confirmCancel');
    var okBtn = document.getElementById('confirmOk');

    if (!mask) { resolve(confirm(msg)); return; }

    // 清理旧事件（cloneNode 替换）
    var newCancel = cancelBtn.cloneNode(true);
    var newOk = okBtn.cloneNode(true);
    cancelBtn.parentNode.replaceChild(newCancel, cancelBtn);
    okBtn.parentNode.replaceChild(newOk, okBtn);

    iconEl.textContent = opts.icon || '⚠️';
    titleEl.textContent = opts.title || '确认操作';
    msgEl.textContent = msg;

    // 按钮样式
    newOk.className = 'confirm-btn confirm-btn-ok';
    var danger = opts.danger !== undefined ? opts.danger : true;
    if (danger) {
      newOk.classList.add('confirm-btn-ok--danger');
    } else {
      newOk.classList.add('confirm-btn-ok--primary');
    }
    newOk.textContent = opts.okText || '确认';
    newCancel.textContent = opts.cancelText || '取消';

    function cleanup() {
      mask.classList.remove('open');
      newCancel.removeEventListener('click', onCancel);
      newOk.removeEventListener('click', onOk);
      mask.removeEventListener('click', onMask);
    }

    function onCancel() { cleanup(); resolve(false); }
    function onOk() { cleanup(); resolve(true); }
    function onMask(e) { if (e.target === mask) { cleanup(); resolve(false); } }

    newCancel.addEventListener('click', onCancel);
    newOk.addEventListener('click', onOk);
    mask.addEventListener('click', onMask);
    mask.classList.add('open');
  });
}

// 挂到全局方便所有页面使用
window.showToast = showToast;
window.showConfirm = showConfirm;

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
  loadItemsFromStorage();
  bindEvents();
  Router.init();
});
