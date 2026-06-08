/**
 * AI 智能匹配助手 — 前端交互逻辑
 *
 * 功能：
 *   1. 动态获取当前登录用户的 UID（通过 /match/api/me 接口）
 *   2. 选项卡切换：已匹配 / 未匹配
 *   3. 调用 /match/api/paired 和 /match/api/unmatched 获取数据
 *   4. 渲染匹配卡片对（左右两列）和未匹配网格卡片
 *   5. 点击卡片跳转到对应详情页
 *   6. 刷新按钮手动重新获取数据
 *   7. 事件委托处理动态渲染的卡片点击
 *   8. 页面加载时调用 mark-as-read 清除红点 + 卡片红点渲染
 *
 * 注意事项：
 *   - UID 通过 API 动态获取，绝不硬编码
 *   - 未登录时显示登录提示页面
 *   - 所有 API 地址集中在顶部配置，方便修改
 */

(function () {
  'use strict';

  // ==================== 配置 ====================
  /** API 基础路径配置（集中管理，方便后续修改） */
  var API = {
    ME: '/match/api/me',
    PAIRED: '/match/api/paired',
    UNMATCHED: '/match/api/unmatched',
    MARK_READ: '/match/api/mark-as-read',        // 全局标记已读（进入页面时清除所有红点）
    MARK_CARD_READ: '/match/api/mark-card-read',  // 单卡片标记已读（独立红点消失）
  };

  /** 详情页路由（注意：命名与实际模板功能交叉）
   *   /find/detail?id= → find_detail.html → 查询 ?type=seeking → 用于查看寻物(lost)详情
   *   /lost/detail?id= → lost_detail.html → 查询 ?type=found   → 用于查看招领(found)详情
   */
  var ROUTES = {
    LOST_DETAIL: '/find/detail',   // 寻物卡片 → /find/detail?id={lost_id}
    FOUND_DETAIL: '/lost/detail',  // 招领卡片 → /lost/detail?id={found_id}
  };

  // ==================== DOM 引用缓存 ====================
  var els = {};

  /**
   * 安全获取 DOM 元素，缺失时打印警告
   * @param {string} id - 元素 ID
   * @returns {Element|null}
   */
  function safeGetEl(id) {
    var el = document.getElementById(id);
    if (!el) {
      console.warn('[AiMatch] ⚠️ DOM 元素未找到: #' + id);
    }
    return el;
  }

  function cacheDom() {
    els.tabSwitch = safeGetEl('tabSwitch');
    els.pairedList = safeGetEl('pairedList');
    els.unmatchedList = safeGetEl('unmatchedList');
    els.pairedLoading = safeGetEl('pairedLoading');
    els.unmatchedLoading = safeGetEl('unmatchedLoading');
    els.pairedEmpty = safeGetEl('pairedEmpty');
    els.unmatchedEmpty = safeGetEl('unmatchedEmpty');
    els.pairedCount = safeGetEl('pairedCount');
    els.unmatchedCount = safeGetEl('unmatchedCount');
    els.btnRefresh = safeGetEl('btnRefresh');
    els.loginRequired = safeGetEl('loginRequired');
    els.aiToast = safeGetEl('aiToast');
    els.panelPaired = safeGetEl('panelPaired');
    els.panelUnmatched = safeGetEl('panelUnmatched');
  }

  /** 安全设置元素 display 属性，元素缺失时静默跳过 */
  function safeSetDisplay(el, value) {
    if (el) { el.style.display = value; }
  }

  /** 安全设置元素 textContent，元素缺失时静默跳过 */
  function safeSetText(el, value) {
    if (el) { el.textContent = value; }
  }

  // ==================== 状态管理 ====================
  var state = {
    uid: null,         // 当前用户 UID（动态获取）
    username: '',      // 当前用户名
    isLoggedIn: false, // 是否已登录
    pairedData: [],    // 已匹配数据缓存
    unmatchedData: [], // 未匹配数据缓存
    activeTab: 'paired', // 当前激活的选项卡
  };

  // ==================== Toast 消息 ====================
  var toastTimer = null;

  /**
   * 显示 Toast 提示消息
   * @param {string} msg - 消息文本
   * @param {string} type - 'success' | 'error'
   */
  function showToast(msg, type) {
    var toast = els.aiToast;
    if (!toast) return;
    if (toastTimer) clearTimeout(toastTimer);
    toast.textContent = msg;
    toast.className = 'ai-toast show ' + (type || '');
    toastTimer = setTimeout(function () {
      toast.className = 'ai-toast';
    }, 2500);
  }

  // ==================== 用户身份获取 ====================

  /**
   * 获取当前登录用户信息。
   * 优先通过 API 获取，降级方案：尝试从页面全局变量 CURRENT_UID 读取。
   * 注意：CURRENT_UID 由 base.html 在用户已登录时注入，仅在已登录时可用。
   */
  function fetchCurrentUser() {
    return fetch(API.ME, { method: 'GET', credentials: 'same-origin' })
      .then(function (resp) {
        if (resp.status === 401) {
          // 未登录
          return { success: false, needLogin: true };
        }
        return resp.json();
      })
      .then(function (data) {
        if (data.success) {
          state.uid = data.uid;
          state.username = data.username || '';
          state.isLoggedIn = true;
        } else {
          // 降级方案：尝试从全局变量读取
          if (typeof CURRENT_UID !== 'undefined' && CURRENT_UID) {
            state.uid = CURRENT_UID;
            state.isLoggedIn = true;
          } else {
            state.isLoggedIn = false;
          }
        }
        return state.isLoggedIn;
      })
      .catch(function () {
        // 网络错误时尝试降级方案
        if (typeof CURRENT_UID !== 'undefined' && CURRENT_UID) {
          state.uid = CURRENT_UID;
          state.isLoggedIn = true;
        } else {
          state.isLoggedIn = false;
        }
        return state.isLoggedIn;
      });
  }

  // ==================== 数据获取 ====================

  /**
   * 获取已匹配数据（当前用户的寻物启事 + 匹配到的招领启事）
   */
  function fetchPaired() {
    return fetch(API.PAIRED, { method: 'GET', credentials: 'same-origin' })
      .then(function (resp) {
        if (!resp.ok) throw new Error('请求失败 HTTP ' + resp.status);
        return resp.json();
      })
      .then(function (data) {
        console.log('[AiMatch] /api/paired 原始响应:', data);
        if (data.success) {
          state.pairedData = data.paired || [];
          console.log('[AiMatch] ✅ 已匹配数据加载成功, 共', state.pairedData.length, '条');
          if (state.pairedData.length > 0) {
            console.log('[AiMatch] 第一条数据样本:', JSON.stringify(state.pairedData[0]).substring(0, 300));
          }
        } else {
          console.warn('[AiMatch] ⚠️ /api/paired 返回 success=false:', data.message);
          state.pairedData = [];
        }
        return state.pairedData;
      })
      .catch(function (err) {
        console.error('[AiMatch] ❌ 获取已匹配数据失败:', err);
        state.pairedData = [];
        return [];
      });
  }

  /**
   * 获取未匹配数据（当前用户尚未匹配到招领启事的寻物启事）
   */
  function fetchUnmatched() {
    return fetch(API.UNMATCHED, { method: 'GET', credentials: 'same-origin' })
      .then(function (resp) {
        if (!resp.ok) throw new Error('请求失败: ' + resp.status);
        return resp.json();
      })
      .then(function (data) {
        if (data.success) {
          state.unmatchedData = data.unmatched || [];
        } else {
          state.unmatchedData = [];
        }
        return state.unmatchedData;
      })
      .catch(function (err) {
        console.error('[AiMatch] 获取未匹配数据失败:', err);
        state.unmatchedData = [];
        return [];
      });
  }

  // ==================== 渲染函数 ====================

  /**
   * 生成物品卡片的 HTML（用于匹配卡片对中的一侧）
   * @param {object} item - { title, location, time, image, id }
   * @param {string} labelType - 'lost' | 'found'
   * @param {string} labelText - 标签文本（"寻物启事" / "招领启事"）
   */
  function renderItemCard(item, labelType, labelText) {
    var imageHtml = '';
    if (item.image) {
      imageHtml = '<img class="card-image" src="' + escapeHtml(item.image) + '" alt="' + escapeHtml(item.title) + '" loading="lazy" onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'flex\';">' +
                  '<div class="card-image-placeholder" style="display:none;">📦</div>';
    } else {
      imageHtml = '<div class="card-image-placeholder">📦</div>';
    }

    // 新匹配红点（is_new_match 由后端根据 last_match_view_time 判定）
    var redDot = item.is_new_match ? '<span class="card-new-dot" title="新匹配"></span>' : '';

    return (
      '<div class="item-card" data-type="' + labelType + '" data-id="' + (item.lost_id || item.found_id || '') + '">' +
        redDot +
        '<span class="card-label ' + labelType + '">' + labelText + '</span>' +
        imageHtml +
        '<div class="card-title">' + escapeHtml(item.title) + '</div>' +
        '<div class="card-meta">' +
          '<span>' +
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>' +
            escapeHtml(item.location) +
          '</span>' +
          '<span>' +
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>' +
            escapeHtml(item.time) +
          '</span>' +
        '</div>' +
        '<span class="card-arrow">›</span>' +
      '</div>'
    );
  }

  /**
   * 根据相似度分数返回 CSS 类名
   * @param {number} similarity - 0~1 之间的相似度值
   * @returns {string} 'high' | 'mid' | 'low'
   */
  function getSimilarityClass(similarity) {
    if (similarity >= 0.7) return 'high';
    if (similarity >= 0.3) return 'mid';
    return 'low';
  }

  /**
   * 将后端返回的扁平配对数据聚合为"一对多"结构（前端降级兼容）。
   * 如果后端已按一对多格式返回（有 matches 字段），直接透传。
   *
   * 输入（扁平格式）: [{ lost: {...}, found: {...}, similarity: 0.9 }, ...]
   * 输出（一对多格式）: [{ lost: {...}, matches: [{...}, ...], top_similarity: 0.9 }, ...]
   */
  function groupByLost(flatData) {
    if (!flatData || !Array.isArray(flatData) || flatData.length === 0) {
      console.log('[AiMatch] groupByLost: 输入为空或非数组, 返回 []');
      return [];
    }

    // 如果已经是新格式（第一个元素有 matches 字段），直接透传
    if (flatData[0] && flatData[0].matches) {
      console.log('[AiMatch] groupByLost: 数据已是一对多格式, 直接透传, 共', flatData.length, '条');
      return flatData;
    }

    console.log('[AiMatch] groupByLost: 检测到扁平格式, 执行聚合转换, 共', flatData.length, '条');
    var map = {};
    flatData.forEach(function (pair, idx) {
      if (!pair || !pair.lost) {
        console.warn('[AiMatch] groupByLost: 跳过无效条目 #' + idx, pair);
        return;
      }
      var lid = pair.lost.lost_id;
      if (!map[lid]) {
        map[lid] = { lost: pair.lost, matches: [], top_similarity: 0 };
      }
      if (pair.found) {
        var entry = pair.found;
        entry.similarity = pair.similarity;
        entry.found_id = entry.found_id;
        map[lid].matches.push(entry);
        if (pair.similarity > map[lid].top_similarity) {
          map[lid].top_similarity = pair.similarity;
        }
      }
    });

    var result = Object.values(map);
    // 每个 lost 下按相似度降序
    result.forEach(function (r) {
      r.matches.sort(function (a, b) { return b.similarity - a.similarity; });
    });
    // 整体按最高相似度降序
    result.sort(function (a, b) { return b.top_similarity - a.top_similarity; });
    return result;
  }

  /**
   * 生成招领卡片的 HTML（用于横向滚动区域）
   * @param {object} match - { found_id, title, location, time, image, similarity, is_new_match }
   */
  function renderFoundCard(match) {
    if (!match) {
      console.warn('[AiMatch] renderFoundCard: match 为空, 跳过');
      return '';
    }
    // 防御性取值，避免后端字段缺失时出现 NaN/undefined
    var simPercent = (typeof match.similarity === 'number') ? Math.round(match.similarity * 100) : 0;
    var foundId = match.found_id || match.id || '';
    var title = match.title || '未命名物品';
    var location = match.location || '未知';
    var time = match.time || '未知';
    var image = match.image || '';
    var isNew = match.is_new_match;

    var imageHtml = '';
    if (image) {
      imageHtml = '<img class="found-card-img" src="' + escapeHtml(image) + '" alt="' + escapeHtml(title) + '" loading="lazy" onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'flex\';">' +
                  '<div class="found-card-img-placeholder" style="display:none;">📦</div>';
    } else {
      imageHtml = '<div class="found-card-img-placeholder">📦</div>';
    }

    var redDot = isNew ? '<span class="card-new-dot" title="新匹配"></span>' : '';

    return (
      '<div class="found-card" data-type="found" data-id="' + foundId + '">' +
        redDot +
        '<div class="found-card-image-wrap">' +
          imageHtml +
          '<div class="found-card-sim-badge" style="' +
            'background:' + (simPercent >= 70 ? '#e8f5e9' : simPercent >= 30 ? '#fff3e0' : '#f5f5f5') + ';' +
            'color:' + (simPercent >= 70 ? '#2e7d32' : simPercent >= 30 ? '#e65100' : '#999') +
          '">' + simPercent + '%</div>' +
        '</div>' +
        '<div class="found-card-title">' + escapeHtml(title) + '</div>' +
        '<div class="found-card-meta">' +
          '<span>📍 ' + escapeHtml(location) + '</span>' +
          '<span>🕐 ' + escapeHtml(time) + '</span>' +
        '</div>' +
      '</div>'
    );
  }

  /**
   * 渲染已匹配面板（一对多布局）
   *
   * 布局结构：
   *   .match-group
   *     .lost-card-frame    ← 寻物卡片（大框，可点击跳转详情）
   *     .similarity-badge   ← 最高匹配度
   *     .found-scroll-area  ← 招领卡片横向滚动区域
   *       .found-card       ← 每个匹配到的招领卡片
   */
  function renderPaired() {
    console.log('[AiMatch] renderPaired 开始, state.pairedData 类型:', Array.isArray(state.pairedData) ? 'array' : typeof state.pairedData, '长度:', state.pairedData ? state.pairedData.length : 'N/A');

    // 隐藏加载动画
    safeSetDisplay(els.pairedLoading, 'none');

    // 前端降级：如果后端仍返回扁平格式，自动聚合为一对多
    var data = groupByLost(state.pairedData);

    // 更新计数徽章（显示寻物启事数量）
    safeSetText(els.pairedCount, data.length);

    if (!data || data.length === 0) {
      if (els.pairedList) { els.pairedList.innerHTML = ''; }
      safeSetDisplay(els.pairedEmpty, '');
      console.log('[AiMatch] renderPaired: 无数据, 显示空状态');
      return;
    }

    console.log('[AiMatch] renderPaired: 开始渲染', data.length, '个匹配组');
    safeSetDisplay(els.pairedEmpty, 'none');

    try {
      var html = data.map(function (group, groupIdx) {
        if (!group || !group.lost) {
          console.warn('[AiMatch] renderPaired: 跳过无效 group #' + groupIdx, group);
          return '';
        }
      var lost = group.lost;
      var lostId = lost.lost_id || lost.id || '';
      var lostTitle = lost.title || '未命名物品';
      var lostLocation = lost.location || '未知';
      var lostTime = lost.time || '未知';
      var lostImage = lost.image || '';
      var lostIsNew = lost.is_new_match;
      var topSim = (typeof group.top_similarity === 'number') ? Math.round(group.top_similarity * 100) : 0;
      var simClass = topSim >= 70 ? 'high' : (topSim >= 30 ? 'mid' : 'low');
      var matchEmoji = topSim >= 70 ? '🎯' : (topSim >= 30 ? '🔗' : '🔍');
      var matchesArray = Array.isArray(group.matches) ? group.matches : [];
      var matchCount = matchesArray.length;

      // 寻物卡片（主卡片，点击跳转）
      var lostImageHtml = '';
      if (lostImage) {
        lostImageHtml = '<img class="lost-card-img" src="' + escapeHtml(lostImage) + '" alt="' + escapeHtml(lostTitle) + '" loading="lazy" onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'flex\';">' +
                        '<div class="lost-card-img-placeholder" style="display:none;">📦</div>';
      } else {
        lostImageHtml = '<div class="lost-card-img-placeholder">📦</div>';
      }

      var lostRedDot = lostIsNew ? '<span class="card-new-dot" title="新匹配"></span>' : '';

      return (
        '<div class="match-group">' +
          // ── 寻物卡片（大框） ──
          '<div class="lost-card-frame" data-type="lost" data-id="' + lostId + '">' +
            lostRedDot +
            '<div class="lost-card-top">' +
              '<div class="lost-card-image-wrap">' +
                lostImageHtml +
              '</div>' +
              '<div class="lost-card-info">' +
                '<div class="lost-card-title">' + escapeHtml(lostTitle) + '</div>' +
                '<div class="lost-card-meta">' +
                  '<span>📍 ' + escapeHtml(lostLocation) + '</span>' +
                  '<span>🕐 ' + escapeHtml(lostTime) + '</span>' +
                '</div>' +
              '</div>' +
            '</div>' +
            '<span class="card-arrow">›</span>' +
          '</div>' +

          // ── 匹配度 + 匹配数量 ──
          '<div class="match-info-bar">' +
            '<span class="similarity-badge ' + simClass + '">' +
              '<span class="match-icon">' + matchEmoji + '</span>' +
              '最佳匹配度 ' + topSim + '%' +
            '</span>' +
            '<span class="match-count-label">共匹配到 <strong>' + matchCount + '</strong> 件招领物品</span>' +
          '</div>' +

          // ── 招领卡片横向滚动区域 ──
          '<div class="found-scroll-area">' +
            matchesArray.map(function (m) {
              return renderFoundCard(m);
            }).join('') +
          '</div>' +
        '</div>'
      );
    }).join('');

      if (els.pairedList) {
        els.pairedList.innerHTML = html;
        console.log('[AiMatch] renderPaired: ✅ 渲染完成, HTML 长度:', html.length);
      } else {
        console.error('[AiMatch] renderPaired: ❌ #pairedList DOM 元素不存在');
      }
    } catch (renderErr) {
      console.error('[AiMatch] renderPaired: ❌ 渲染过程出错:', renderErr);
      if (els.pairedList) { els.pairedList.innerHTML = ''; }
      safeSetDisplay(els.pairedEmpty, '');
      showToast('渲染匹配结果时出错，请刷新页面重试', 'error');
    }
  }

  /**
   * 渲染未匹配面板
   */
  function renderUnmatched() {
    console.log('[AiMatch] renderUnmatched 开始, 数据条数:', state.unmatchedData ? state.unmatchedData.length : 0);

    // 隐藏加载动画
    safeSetDisplay(els.unmatchedLoading, 'none');

    var data = state.unmatchedData;
    // 更新计数徽章
    safeSetText(els.unmatchedCount, data ? data.length : 0);

    if (!data || !Array.isArray(data) || data.length === 0) {
      if (els.unmatchedList) { els.unmatchedList.innerHTML = ''; }
      safeSetDisplay(els.unmatchedEmpty, '');
      console.log('[AiMatch] renderUnmatched: 无数据, 显示空状态');
      return;
    }

    safeSetDisplay(els.unmatchedEmpty, 'none');

    try {
      var unmatchedHtml = '<div class="unmatched-grid">' +
        data.map(function (item, idx) {
          if (!item) {
            console.warn('[AiMatch] renderUnmatched: 跳过无效 item #' + idx);
            return '';
          }
        var itemId = item.lost_id || item.id || '';
        var itemTitle = item.title || '未命名物品';
        var itemLocation = item.location || '未知';
        var itemTime = item.time || '未知';
        var itemImage = item.image || '';
        var itemIsNew = item.is_new_match;

        var imageHtml = '';
        if (itemImage) {
          imageHtml = '<img class="card-image" src="' + escapeHtml(itemImage) + '" alt="' + escapeHtml(itemTitle) + '" loading="lazy" onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'flex\';">' +
                      '<div class="card-image-placeholder" style="display:none;">📦</div>';
        } else {
          imageHtml = '<div class="card-image-placeholder">📦</div>';
        }

        // 新失物红点（is_new_match 由后端根据 last_match_view_time 判定）
        var redDot = itemIsNew ? '<span class="card-new-dot" title="新发布"></span>' : '';

        return (
          '<div class="unmatched-card" data-type="lost" data-id="' + itemId + '">' +
            redDot +
            imageHtml +
            '<div class="card-title">' + escapeHtml(itemTitle) + '</div>' +
            '<div class="card-meta">' +
              '<span>📍 ' + escapeHtml(itemLocation) + '</span>' +
              '<span>🕐 ' + escapeHtml(itemTime) + '</span>' +
            '</div>' +
            '<div class="card-status">⏳ 等待匹配中</div>' +
          '</div>'
        );
      }).join('') +
      '</div>';
      if (els.unmatchedList) {
        els.unmatchedList.innerHTML = unmatchedHtml;
      }
      console.log('[AiMatch] renderUnmatched: ✅ 渲染完成');
    } catch (renderErr) {
      console.error('[AiMatch] renderUnmatched: ❌ 渲染过程出错:', renderErr);
      if (els.unmatchedList) { els.unmatchedList.innerHTML = ''; }
      safeSetDisplay(els.unmatchedEmpty, '');
      showToast('渲染未匹配列表时出错，请刷新页面重试', 'error');
    }
  }

  // ==================== HTML 转义 ====================

  /**
   * 简易 HTML 转义，防止 XSS
   * @param {string} str - 原始字符串
   * @returns {string} 转义后的字符串
   */
  function escapeHtml(str) {
    if (str == null || str === '') return '';
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(String(str)));
    return div.innerHTML;
  }

  // ==================== 选项卡切换 ====================

  /**
   * 切换到指定选项卡
   * @param {string} tabName - 'paired' | 'unmatched'
   */
  function switchTab(tabName) {
    state.activeTab = tabName;

    // 更新选项卡按钮状态
    if (els.tabSwitch) {
      var buttons = els.tabSwitch.querySelectorAll('.tab-switch-btn');
      buttons.forEach(function (btn) {
        if (btn.getAttribute('data-tab') === tabName) {
          btn.classList.add('active');
        } else {
          btn.classList.remove('active');
        }
      });
    }

    // 切换面板显示
    if (tabName === 'paired') {
      if (els.panelPaired) els.panelPaired.classList.add('active');
      if (els.panelUnmatched) els.panelUnmatched.classList.remove('active');
    } else {
      if (els.panelPaired) els.panelPaired.classList.remove('active');
      if (els.panelUnmatched) els.panelUnmatched.classList.add('active');
    }
  }

  // ==================== 事件委托 ====================

  /**
   * 处理卡片点击（事件委托）
   * 根据 data-type 跳转到对应的详情页
   */
  function handleCardClick(e) {
    // 向上查找最近的卡片元素（支持新旧两种卡片类型）
    var card = e.target.closest('.item-card') || e.target.closest('.unmatched-card') || e.target.closest('.found-card') || e.target.closest('.lost-card-frame');
    if (!card) return;

    var type = card.getAttribute('data-type');
    var id = card.getAttribute('data-id');
    if (!type || !id) return;

    // 只清除当前被点击卡片的红点（独立红点逻辑）
    var dot = card.querySelector('.card-new-dot');
    if (dot) dot.remove();
    markCardRead(type, id);

    if (type === 'lost') {
      window.location.href = ROUTES.LOST_DETAIL + '?id=' + id;
    } else if (type === 'found') {
      window.location.href = ROUTES.FOUND_DETAIL + '?id=' + id;
    }
  }

  /**
   * 立即清除页面中所有红点 DOM（即时视觉反馈）
   */
  function clearAllRedDots() {
    var dots = document.querySelectorAll('.card-new-dot');
    for (var i = 0; i < dots.length; i++) {
      dots[i].remove();
    }
  }

  /**
   * 处理选项卡切换点击
   */
  function handleTabClick(e) {
    var btn = e.target.closest('.tab-switch-btn');
    if (!btn) return;
    var tabName = btn.getAttribute('data-tab');
    if (tabName) {
      switchTab(tabName);
    }
  }

  /**
   * 绑定所有事件监听器
   */
  function bindEvents() {
    // 选项卡点击
    if (els.tabSwitch) {
      els.tabSwitch.addEventListener('click', handleTabClick);
    }

    // 已匹配列表：事件委托处理卡片点击
    if (els.pairedList) {
      els.pairedList.addEventListener('click', handleCardClick);
    }

    // 未匹配列表：事件委托处理卡片点击
    if (els.unmatchedList) {
      els.unmatchedList.addEventListener('click', handleCardClick);
    }
  }

  // ==================== 主流程 ====================

  /**
   * 加载所有数据并渲染
   */
  function loadAllData() {
    console.log('[AiMatch] loadAllData 开始');
    // 显示加载动画
    safeSetDisplay(els.pairedLoading, '');
    safeSetDisplay(els.unmatchedLoading, '');
    if (els.pairedList) { els.pairedList.innerHTML = ''; }
    if (els.unmatchedList) { els.unmatchedList.innerHTML = ''; }
    safeSetDisplay(els.pairedEmpty, 'none');
    safeSetDisplay(els.unmatchedEmpty, 'none');

    // 并行请求两个 API
    return Promise.all([fetchPaired(), fetchUnmatched()])
      .then(function () {
        console.log('[AiMatch] 数据加载完成, 开始渲染');
        renderPaired();
        renderUnmatched();
        console.log('[AiMatch] 渲染流程结束');
      })
      .catch(function (err) {
        console.error('[AiMatch] 加载数据失败:', err);
        showToast('加载数据失败，请重试', 'error');
        safeSetDisplay(els.pairedLoading, 'none');
        safeSetDisplay(els.unmatchedLoading, 'none');
      });
  }

  /**
   * 刷新数据（手动触发）
   */
  function refresh() {
    var btn = els.btnRefresh;
    if (!btn) return;

    console.log('[AiMatch] refresh 手动刷新');
    // 按钮 loading 状态
    btn.classList.add('loading');
    btn.disabled = true;

    // 重置状态
    safeSetDisplay(els.pairedLoading, '');
    safeSetDisplay(els.unmatchedLoading, '');
    if (els.pairedList) { els.pairedList.innerHTML = ''; }
    if (els.unmatchedList) { els.unmatchedList.innerHTML = ''; }
    safeSetDisplay(els.pairedEmpty, 'none');
    safeSetDisplay(els.unmatchedEmpty, 'none');

    return Promise.all([fetchPaired(), fetchUnmatched()])
      .then(function () {
        renderPaired();
        renderUnmatched();
        showToast('数据已刷新', 'success');
      })
      .catch(function (err) {
        console.error('[AiMatch] 刷新失败:', err);
        showToast('刷新失败，请重试', 'error');
      })
      .finally(function () {
        btn.classList.remove('loading');
        btn.disabled = false;
      });
  }

  /**
   * 显示未登录界面
   */
  function showLoginRequired() {
    console.log('[AiMatch] 显示未登录界面');
    safeSetDisplay(els.loginRequired, '');
    safeSetDisplay(els.panelPaired, 'none');
    safeSetDisplay(els.panelUnmatched, 'none');
    safeSetDisplay(els.tabSwitch, 'none');
    var refreshBar = document.querySelector('.refresh-bar');
    if (refreshBar) refreshBar.style.display = 'none';
  }

  /**
   * 标记已读（清除后端红点记录）。
   * 页面加载时先调用此接口，后端更新 last_match_view_time = NOW()，
   * 之后 API 返回的 is_new_match 字段根据此时间判定。
   */
  function markAsRead() {
    return fetch(API.MARK_READ, { method: 'POST', credentials: 'same-origin' })
      .catch(function (err) {
        console.warn('[AiMatch] 标记已读失败:', err);
      });
  }

  /**
   * 标记单张卡片为已读（独立红点消失）。
   * @param {string} type - 'lost' | 'found'
   * @param {string|number} id - 物品 ID
   */
  function markCardRead(type, id) {
    return fetch(API.MARK_CARD_READ, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ type: type, id: id })
    }).catch(function (err) {
      console.warn('[AiMatch] 标记卡片已读失败:', err);
    });
  }

  /**
   * 初始化页面
   */
  function init() {
    cacheDom();
    bindEvents();

    // 首先检查用户登录状态
    fetchCurrentUser().then(function (loggedIn) {
      if (!loggedIn) {
        showLoginRequired();
        return;
      }
      // 已登录 → 加载数据（is_new_match 基于旧的 last_match_view_time）→ 标记已读
      loadAllData().then(function () {
        // 数据渲染完成后才标记已读，确保下次进入时红点消失
        markAsRead();
      });
    });
  }

  // ==================== 暴露到全局 ====================
  // 供 HTML 中 onclick 使用（如刷新按钮）
  window.AiMatch = {
    refresh: refresh,
    init: init,
  };

  // 页面 DOM 加载完成后自动初始化
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
