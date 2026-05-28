/* ========================================
   404 Has Found — Home Page Init
   初始化入口（各模块已拆分到 core/ 和 modules/ 中）
   ======================================== */

// ─── Init Home Page ───────────────────────────────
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
  if (camState && camState.stream) {
    camState.stream.getTracks().forEach(function(track) { track.stop(); });
    camState.stream = null;
  }
});