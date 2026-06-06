/**
 * stations.js — 站点管理交互
 */
(function() {
  function showToast(msg) {
    var t = document.getElementById('globalToast');
    if (!t) { t = document.createElement('div'); t.id = 'globalToast'; t.style.cssText = 'position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,0.8);color:#fff;padding:8px 16px;border-radius:20px;font-size:14px;z-index:9999;'; document.body.appendChild(t); }
    t.textContent = msg; t.style.display = 'block';
    clearTimeout(t._tid); t._tid = setTimeout(function() { t.style.display = 'none'; }, 2000);
  }

  window.toggleStation = function(stationId, active) {
    showToast(active ? '站点已启用' : '站点已禁用');
    // 可通过API实现持久化，目前前端切换
  };

  window.showAddManager = function(stationId) {
    var form = document.getElementById('addManagerForm' + stationId);
    form.style.display = form.style.display === 'none' ? 'flex' : 'none';
  };

  window.addManager = async function(stationId) {
    var input = document.getElementById('managerUid' + stationId);
    var uid = parseInt(input.value);
    if (!uid) { showToast('请输入有效的用户UID'); return; }
    try {
      var resp = await fetch('/admin/api/stations/' + stationId + '/managers', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({uid: uid, action: 'add'})
      });
      var data = await resp.json();
      showToast(data.message);
      if (data.code === 0) location.reload();
    } catch(e) { showToast('网络错误'); }
  };

  window.removeManager = async function(stationId, uid) {
    if (!await showConfirm('确认移除该管理者？', {title: '移除管理者', icon: 'warning', danger: true})) return;
    try {
      var resp = await fetch('/admin/api/stations/' + stationId + '/managers', {
        method: 'POST', headers: {'Content-Type':'application/json'},
        body: JSON.stringify({uid: uid, action: 'remove'})
      });
      var data = await resp.json();
      showToast(data.message);
      if (data.code === 0) location.reload();
    } catch(e) { showToast('网络错误'); }
  };
})();
