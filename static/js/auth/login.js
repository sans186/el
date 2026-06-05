/* ========================================
   404 Has Found — Login Page Logic
   ======================================== */

function mHandleLogin() {
  const loginId = document.getElementById('mLoginId')?.value.trim();
  const pwd = document.getElementById('mLoginPwd')?.value.trim();
  doLogin(loginId, pwd);
}

function doLogin(loginId, pwd) {
  if (!loginId) { showToast('请输入邮箱或手机号'); return; }
  // 验证邮箱或手机号格式
  var isEmail = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(loginId);
  var isPhone = /^1[3-9]\d{9}$/.test(loginId);
  if (!isEmail && !isPhone) { showToast('请输入有效的邮箱或11位手机号'); return; }
  if (!pwd) { showToast('请输入密码'); return; }
  if (!/^[a-zA-Z0-9]{6,20}$/.test(pwd)) { showToast('密码格式错误（6-20位字母或数字）'); return; }

  const formData = new FormData();
  formData.append('login_id', loginId);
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
            showToast('登录失败，请检查账号和密码', 'error');
          }
        });
      }
    })
    .catch(error => {
      console.error('Login error:', error);
      showToast('网络错误，请重试');
    });
}
