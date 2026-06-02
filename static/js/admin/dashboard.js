/**
 * dashboard.js — 管理员仪表盘交互
 */
(function() {
  // 每30秒刷新统计数据
  setInterval(async function() {
    try {
      var resp = await fetch('/admin/api/stats');
      var result = await resp.json();
      if (result.code === 0) {
        var d = result.data;
        document.getElementById('statUsers').textContent = d.total_users;
        document.getElementById('statGoods').textContent = d.total_goods;
        document.getElementById('statFound').textContent = d.total_found;
        document.getElementById('statLost').textContent = d.total_lost;
        document.getElementById('statHandovers').textContent = d.total_handovers;
        var fbEl = document.getElementById('statFeedbacks');
        fbEl.textContent = d.pending_feedbacks;
        fbEl.style.color = d.pending_feedbacks > 0 ? '#DC2626' : '#2563EB';
      }
    } catch (e) {
      // 静默失败
    }
  }, 30000);
})();
