/**
 * dashboard.js — 站点管理者仪表盘交互
 */
(function() {
  var stationId = window.location.pathname.split('/').filter(Boolean).pop();
  // 确保 stationId 是数字
  stationId = parseInt(stationId) || null;
  if (!stationId) return;

  var API_BASE = '/station/api/' + stationId;

  function showToast(msg) {
    var toast = document.getElementById('globalToast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'globalToast';
      toast.style.cssText = 'position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,0.8);color:#fff;padding:8px 16px;border-radius:20px;font-size:14px;z-index:9999;';
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.style.display = 'block';
    clearTimeout(toast._tid);
    toast._tid = setTimeout(function() { toast.style.display = 'none'; }, 2500);
  }

  async function apiCall(url, method, body) {
    var opts = { method: method, headers: { 'Content-Type': 'application/json' } };
    if (body) opts.body = JSON.stringify(body);
    var resp = await fetch(url, opts);
    return await resp.json();
  }

  window.handleReceive = async function(foundId, btn) {
    if (!await showConfirm('确认接收此物品？', {title: '接收物品', icon: 'info', danger: false})) return;
    if (btn) { btn.disabled = true; btn.textContent = '处理中...'; }
    try {
      var data = await apiCall(API_BASE + '/items/' + foundId + '/receive', 'POST');
      if (data.code === 0) {
        showToast('已确认接收');
        setTimeout(function() { location.reload(); }, 800);
      } else {
        showToast(data.message);
        if (btn) { btn.disabled = false; btn.textContent = '确认接收'; }
      }
    } catch (e) {
      showToast('网络错误');
      if (btn) { btn.disabled = false; btn.textContent = '确认接收'; }
    }
  };

  window.handleReject = async function(foundId, btn) {
    var reason = prompt('请填写退回原因：');
    if (!reason || !reason.trim()) return;
    if (btn) { btn.disabled = true; btn.textContent = '处理中...'; }
    try {
      var data = await apiCall(API_BASE + '/items/' + foundId + '/reject', 'POST', { reason: reason.trim() });
      if (data.code === 0) {
        showToast('已退回');
        setTimeout(function() { location.reload(); }, 800);
      } else {
        showToast(data.message);
        if (btn) { btn.disabled = false; btn.textContent = '退回'; }
      }
    } catch (e) {
      showToast('网络错误');
      if (btn) { btn.disabled = false; btn.textContent = '退回'; }
    }
  };

  // 定时刷新仪表盘数据（每60秒）
  setInterval(async function() {
    try {
      var resp = await fetch(API_BASE + '/dashboard');
      var result = await resp.json();
      if (result.code === 0) {
        var d = result.data;
        document.getElementById('statPending').textContent = d.stats.pending_review;
        document.getElementById('statAvailable').textContent = d.stats.available;
        document.getElementById('statClaimed').textContent = d.stats.claimed;
      }
    } catch (e) {
      // 静默失败
    }
  }, 60000);
})();
