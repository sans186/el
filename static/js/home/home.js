/* ========================================
   404 Has Found — Home Page Init
   初始化入口（各模块已拆分到 core/ 和 modules/ 中）
   ======================================== */

// ─── Render: Profile ──────────────────────────────
function renderProfile() {
  var creditList = document.getElementById('creditTimeline') || document.getElementById('creditTimeline2');
  if (creditList) {
    creditList.innerHTML = Store.creditLog.map(function(log) {
      return '<div class="log-item">' +
        '<div class="log-dot ' + log.type + '">' + (log.type === 'plus' ? '+' : '-') + '</div>' +
        '<div class="log-info">' +
          '<div class="log-title">' + log.title + '</div>' +
          '<div class="log-time">' + log.time + '</div>' +
        '</div>' +
        '<div class="log-pts ' + log.type + '">' + (log.type === 'plus' ? '+' : '-') + log.points + '</div>' +
      '</div>';
    }).join('');
  }

  var medalScroll = document.getElementById('medalScroll') || document.getElementById('medalScroll2');
  if (medalScroll) {
    medalScroll.innerHTML = Store.medals.map(function(medal) {
      return '<div class="medal-item ' + (medal.earned ? 'earned' : '') + '">' +
        '<div class="medal-item-icon">' + medal.icon + '</div>' +
        '<div class="medal-item-name">' + medal.name + '</div>' +
        '<div class="medal-item-desc">' + medal.desc + '</div>' +
      '</div>';
    }).join('');
  }
}

// ─── Init ─────────────────────────────────────────
document.addEventListener('DOMContentLoaded', function() {
  if (document.getElementById('screen-home') ||
      document.getElementById('screen-lost') ||
      document.getElementById('screen-camera') ||
      document.getElementById('screen-market') ||
      document.getElementById('screen-profile')) {
    bindHomeEvents();
  }
});

// 页面离开时关闭摄像头
window.addEventListener('beforeunload', function() {
  if (typeof camState !== 'undefined' && camState.stream) {
    camState.stream.getTracks().forEach(function(track) { track.stop(); });
    camState.stream = null;
  }
});
