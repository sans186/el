/* ========================================
   404 Has Found — Logout Handler
   ======================================== */

// ─── Mobile Logout Handler ────────────────────────
async function mHandleLogout() {
  var ok = await showConfirm('确定要退出登录吗？', {title: '退出登录', icon: '👋', danger: false, okText: '退出'});
  if (ok) {
    window.location.href = '/auth/logout';
  }
}
