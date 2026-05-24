/* ========================================
   404 Has Found — Login Page Logic
   ======================================== */

// ─── Shared submit logic ─────────────────────────
function doLogin(phone, pwd) {
  if (!phone) { showToast('请输入手机号'); return; }
  if (!/^1[3-9]\d{9}$/.test(phone)) { showToast('手机号格式错误（应为11位）'); return; }
  if (!pwd) { showToast('请输入密码'); return; }
  if (!/^[a-zA-Z0-9]{6,20}$/.test(pwd)) { showToast('密码格式错误（6-20位字母或数字）'); return; }

  const formData = new FormData();
  formData.append('phone_number', phone);
  formData.append('password', pwd);

  fetch('/auth/login', { method: 'POST', body: formData })
    .then(response => {
      if (response.redirected) {
        triggerMeteorTransition(response.url);
      } else {
        window.location.reload();
      }
    })
    .catch(error => {
      console.error('Login error:', error);
      showToast('网络错误，请重试');
    });
}

// ─── Mobile Login Handler (SPA inline form) ──────
function mHandleLogin() {
  const phone = document.getElementById('mLoginId')?.value.trim();
  const pwd = document.getElementById('mLoginPwd')?.value.trim();
  doLogin(phone, pwd);
}

// ─── Standalone form interceptor ─────────────────
document.addEventListener('DOMContentLoaded', function () {
  const form = document.querySelector('form[action*="auth/login"]');
  if (!form) return;
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    const phone = form.querySelector('input[name="phone_number"]')?.value.trim();
    const pwd = form.querySelector('input[name="password"]')?.value.trim();
    doLogin(phone, pwd);
  });
});