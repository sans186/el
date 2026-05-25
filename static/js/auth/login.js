/* ========================================
   404 Has Found — Login Page Logic
   ======================================== */

// ─── Mobile Login Handler (SPA inline form) ──────
function mHandleLogin() {
  const phone = document.getElementById('mLoginId')?.value.trim();
  const pwd = document.getElementById('mLoginPwd')?.value.trim();
  doLogin(phone, pwd);
}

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
        window.location.href = response.url;
      } else {
        return response.text().then(html => {
          const parser = new DOMParser();
          const doc = parser.parseFromString(html, 'text/html');
          const flashEl = doc.querySelector('.flash-message, .alert');
          if (flashEl) {
            showToast(flashEl.textContent.trim(), 'error');
          } else {
            showToast('登录失败，请检查手机号和密码', 'error');
          }
        });
      }
    })
    .catch(error => {
      console.error('Login error:', error);
      showToast('网络错误，请重试');
    });
}
