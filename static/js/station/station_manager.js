/* ========================================
   Station Manager — Shared Logic
   线下点管理员共用脚本
   ======================================== */
(function () {
  'use strict';

  // ── State ────────────────────────────
  var state = {
    currentFilter: '',
    currentPage: 1,
    totalPages: 1,
    searchKeyword: '',
    modalCb: null
  };

  // ── Toast ────────────────────────────
  function toast(msg, type) {
    var el = document.getElementById('stToast');
    if (!el) return;
    el.textContent = msg;
    el.className = 'st-toast show ' + (type || 'info');
    clearTimeout(el._tid);
    el._tid = setTimeout(function () { el.classList.remove('show'); }, 3000);
  }

  // ── Modal ────────────────────────────
  function openModal(title, msg, needInput, inputPlaceholder, cb) {
    document.getElementById('stModalTitle').textContent = title;
    document.getElementById('stModalMsg').textContent = msg;
    var input = document.getElementById('stModalInput');
    input.style.display = needInput ? 'block' : 'none';
    input.value = '';
    if (inputPlaceholder) input.placeholder = inputPlaceholder;
    document.getElementById('stModal').classList.add('open');
    state.modalCb = cb;
    if (needInput) input.focus();
  }

  function closeModal() {
    document.getElementById('stModal').classList.remove('open');
    state.modalCb = null;
  }

  document.getElementById('stModalConfirm').addEventListener('click', function () {
    var input = document.getElementById('stModalInput');
    var val = input.style.display !== 'none' ? input.value.trim() : null;
    closeModal();
    if (state.modalCb) state.modalCb(val || '');
  });

  // ── API Helpers ──────────────────────
  async function apiCall(url, method, body) {
    var opts = { method: method, headers: { 'Content-Type': 'application/json' } };
    if (body) opts.body = JSON.stringify(body);
    var resp = await fetch(url, opts);
    return await resp.json();
  }

  // ── Item Actions ─────────────────────
  async function handleReceive(foundId, btnEl) {
    openModal('确认接收', '确认接收此物品？接收后状态变为"可领取"。', false, '', async function () {
      if (btnEl) btnEl.disabled = true;
      var data = await apiCall(API_BASE + '/items/' + foundId + '/receive', 'POST');
      if (data.code === 0) { toast('已确认接收', 'success'); setTimeout(function () { location.reload(); }, 800); }
      else { toast(data.message, 'error'); if (btnEl) btnEl.disabled = false; }
    });
  }

  function showRejectDialog(foundId) {
    document.getElementById('rejectForm').style.display = 'block';
  }

  async function handleRejectSubmit(foundId) {
    var reason = document.getElementById('rejectReason').value.trim();
    if (!reason) { toast('请填写退回原因', 'error'); return; }
    var data = await apiCall(API_BASE + '/items/' + foundId + '/reject', 'POST', { reason: reason });
    if (data.code === 0) { toast('已退回', 'success'); setTimeout(function () { location.reload(); }, 800); }
    else toast(data.message, 'error');
  }

  async function handleReject(foundId, btnEl) {
    openModal('退回物品', '填写退回原因后确认退回。', true, '请填写退回原因...', async function (reason) {
      if (!reason) { toast('请填写退回原因', 'error'); return; }
      if (btnEl) btnEl.disabled = true;
      var data = await apiCall(API_BASE + '/items/' + foundId + '/reject', 'POST', { reason: reason });
      if (data.code === 0) { toast('已退回', 'success'); setTimeout(function () { location.reload(); }, 800); }
      else { toast(data.message, 'error'); if (btnEl) btnEl.disabled = false; }
    });
  }

  async function handleRelease(foundId) {
    openModal('确认领取', '确认此物品已被失主领取？领取后状态变为"已领取"。', false, '', async function () {
      var data = await apiCall(API_BASE + '/items/' + foundId + '/release', 'POST', { detail: '确认领取' });
      if (data.code === 0) { toast('已确认领取', 'success'); setTimeout(function () { location.reload(); }, 800); }
      else toast(data.message, 'error');
    });
  }

  async function handleRemark(foundId, inputId) {
    var detail = document.getElementById(inputId).value.trim();
    if (!detail) { toast('请输入备注内容', 'error'); return; }
    var data = await apiCall(API_BASE + '/items/' + foundId + '/remark', 'POST', { detail: detail });
    if (data.code === 0) { toast('备注已添加', 'success'); location.reload(); }
    else toast(data.message, 'error');
  }

  // ── Items Page: Load & Filter ────────
  function filterItems(tabEl, status) {
    state.currentFilter = status;
    state.currentPage = 1;
    state.searchKeyword = '';
    document.getElementById('searchInput').value = '';
    document.getElementById('searchClear').style.display = 'none';
    document.querySelectorAll('.st-filter-tab').forEach(function (t) { t.classList.remove('active'); });
    tabEl.classList.add('active');
    loadItems();
  }

  function searchItems() {
    var q = document.getElementById('searchInput').value.trim();
    state.searchKeyword = q;
    state.currentPage = 1;
    document.getElementById('searchClear').style.display = q ? 'block' : 'none';
    loadItems();
  }

  function clearSearch() {
    document.getElementById('searchInput').value = '';
    document.getElementById('searchClear').style.display = 'none';
    state.searchKeyword = '';
    state.currentPage = 1;
    loadItems();
  }

  async function loadItems() {
    var container = document.getElementById('itemsContainer');
    if (!container) return;
    container.innerHTML = '<div class="st-empty"><p>加载中...</p></div>';

    var url = API_BASE + '/search?q=' + encodeURIComponent(state.searchKeyword) +
              '&status=' + (state.currentFilter || '') +
              '&page=' + state.currentPage + '&limit=20';

    try {
      var resp = await fetch(url);
      var data = await resp.json();
      if (data.code !== 0) { container.innerHTML = '<div class="st-empty"><p>加载失败</p></div>'; return; }
      var d = data.data;
      state.totalPages = Math.ceil(d.total / d.limit) || 1;
      document.getElementById('itemCount').textContent = '共 ' + d.total + ' 件物品';

      if (d.items.length === 0) {
        container.innerHTML = '<div class="st-empty"><p>暂无物品</p></div>';
      } else {
        container.innerHTML = d.items.map(function (item) {
          return '<div class="st-item-card">' +
            '<div style="display:flex;gap:10px;align-items:flex-start;">' +
              '<div class="st-checkbox" data-fid="' + item.found_id + '" ' +
                (item.station_status === 'pending_review' ? 'onclick="event.stopPropagation();ST.toggleCheckbox(this)"' : 'style="visibility:hidden;"') +
              '></div>' +
              '<a href="/station/' + STATION_ID + '/items/' + item.found_id + '" style="flex:1;text-decoration:none;color:inherit;">' +
                '<div class="st-item-header">' +
                  '<span class="st-item-desc">' + escapeHtml(item.description) + '</span>' +
                  '<span class="st-badge ' + (item.station_status || '') + '">' + statusLabel(item.station_status) + '</span>' +
                '</div>' +
                '<div class="st-item-meta">' +
                  '<span>📍 ' + escapeHtml(item.found_location || '未知') + '</span>' +
                  '<span>👤 ' + escapeHtml(item.finder_name || '?') + '</span>' +
                  '<span>🕐 ' + (item.create_time || '').substring(0, 16) + '</span>' +
                '</div>' +
              '</a>' +
            '</div>' +
          '</div>';
        }).join('');
      }
      renderPagination();
      updateBatchBar();
    } catch (e) {
      container.innerHTML = '<div class="st-empty"><p>网络错误</p></div>';
    }
  }

  function renderPagination() {
    var pg = document.getElementById('pagination');
    if (!pg || state.totalPages <= 1) { if (pg) pg.innerHTML = ''; return; }
    var html = '';
    for (var i = 1; i <= Math.min(state.totalPages, 15); i++) {
      html += '<button class="' + (i === state.currentPage ? 'active' : '') + '" ' +
        (i === state.currentPage ? 'disabled' : '') + ' onclick="ST.goPage(' + i + ')">' + i + '</button>';
    }
    if (state.totalPages > 15) html += '<span style="padding:4px 8px;font-size:12px;color:#9C8E84;">...共 ' + state.totalPages + ' 页</span>';
    pg.innerHTML = html;
  }

  function goPage(page) {
    state.currentPage = page;
    loadItems();
    document.querySelector('.st-main-body').scrollTop = 0;
  }

  // ── Batch Operations ──────────────────
  function toggleCheckbox(el) {
    el.classList.toggle('checked');
    updateBatchBar();
  }

  function updateBatchBar() {
    var bar = document.getElementById('batchBar');
    if (!bar) return;
    var checked = document.querySelectorAll('.st-checkbox.checked');
    var count = checked.length;
    document.getElementById('batchCount').textContent = '已选 ' + count + ' 项';
    bar.classList.toggle('show', count > 0);
  }

  function clearBatch() {
    document.querySelectorAll('.st-checkbox.checked').forEach(function (el) { el.classList.remove('checked'); });
    updateBatchBar();
  }

  async function batchReceive() {
    var ids = [];
    document.querySelectorAll('.st-checkbox.checked').forEach(function (el) {
      ids.push(parseInt(el.dataset.fid));
    });
    if (ids.length === 0) { toast('请先选择物品', 'error'); return; }
    openModal('批量接收', '确认接收选中的 ' + ids.length + ' 件物品？', false, '', async function () {
      var data = await apiCall(API_BASE + '/batch-receive', 'POST', { found_ids: ids });
      if (data.code === 0) { toast(data.message, 'success'); clearBatch(); loadItems(); }
      else toast(data.message, 'error');
    });
  }

  // ── Helpers ──────────────────────────
  function statusLabel(st) {
    if (st === 'pending_review') return '待审核';
    if (st === 'available') return '可领取';
    if (st === 'claimed') return '已领取';
    return st || '?';
  }

  function escapeHtml(str) {
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(str || ''));
    return div.innerHTML;
  }

  // ── Exports ───────────────────────────
  window.ST = {
    toast: toast, closeModal: closeModal,
    handleReceive: handleReceive, handleReject: handleReject,
    handleRejectSubmit: handleRejectSubmit,
    handleRelease: handleRelease, handleRemark: handleRemark,
    showRejectDialog: showRejectDialog,
    filterItems: filterItems, searchItems: searchItems, clearSearch: clearSearch,
    loadItems: loadItems, goPage: goPage,
    toggleCheckbox: toggleCheckbox, clearBatch: clearBatch, batchReceive: batchReceive,
    updateBatchBar: updateBatchBar
  };

  // ── Init ──────────────────────────────
  // Dashboard auto-refresh
  if (document.getElementById('statsRow')) {
    setInterval(async function () {
      try {
        var resp = await fetch(API_BASE + '/stats');
        var data = await resp.json();
        if (data.code === 0) {
          document.getElementById('statPending').textContent = data.data.pending_review || 0;
          document.getElementById('statAvailable').textContent = data.data.available || 0;
          document.getElementById('statClaimed').textContent = data.data.claimed || 0;
          var now = new Date();
          document.getElementById('lastUpdate').textContent =
            '更新于 ' + now.getHours().toString().padStart(2, '0') + ':' +
            now.getMinutes().toString().padStart(2, '0') + ':' +
            now.getSeconds().toString().padStart(2, '0');
        }
      } catch (e) {}
      // Sidebar pending count
      try {
        var presp = await fetch(API_BASE + '/search?status=pending_review&limit=1');
        var pdata = await presp.json();
        if (pdata.code === 0) {
          var pendingEl = document.getElementById('sidebarPendingCount');
          if (pendingEl) pendingEl.textContent = pdata.data.total;
        }
      } catch (e) {}
    }, 60000);
  }

  // Items page: initial load
  if (document.getElementById('itemsContainer')) {
    // Read URL params
    var urlParams = new URLSearchParams(window.location.search);
    var initStatus = urlParams.get('status') || '';
    if (initStatus) {
      state.currentFilter = initStatus;
      document.querySelectorAll('.st-filter-tab').forEach(function (t) {
        t.classList.toggle('active', t.dataset.status === initStatus);
      });
    }
    loadItems();
  }

})();
