/* ========================================
   404 Has Found — Logout Handler
   ======================================== */

// ─── Mobile Logout Handler ────────────────────────
function mHandleLogout() {
  if (confirm('确定要退出登录吗？')) {
    // 直接跳转到登出路由
    window.location.href = '/auth/logout';
  }
}
