/* ========================================
   404 Has Found — Register Page Logic
   ======================================== */

// ─── Shared submit logic ─────────────────────────
function doRegister(phone, pwd, pwd2, answer, agree) {
  if (!phone) { showToast('请输入手机号'); return; }
  if (!/^1[3-9]\d{9}$/.test(phone)) { showToast('手机号格式错误（应为11位）'); return; }
  if (!pwd) { showToast('请输入密码'); return; }
  if (!/^[a-zA-Z0-9]{6,20}$/.test(pwd)) { showToast('密码格式错误（6-20位字母或数字）'); return; }
  if (pwd !== pwd2) { showToast('两次密码不一致'); return; }
  if (!answer) { showToast('请填写密保问题答案'); return; }
  if (!agree) { showToast('请同意用户协议'); return; }

  const formData = new FormData();
  formData.append('phone_number', phone);
  formData.append('password', pwd);
  formData.append('password_again', pwd2);
  formData.append('answer', answer);

  fetch('/auth/register', { method: 'POST', body: formData })
    .then(response => {
      if (response.redirected) {
        triggerMeteorTransition(response.url);
      } else {
        window.location.reload();
      }
    })
    .catch(error => {
      console.error('Register error:', error);
      showToast('网络错误，请重试');
    });
}

// ─── Mobile Register Handler (SPA inline form) ────
function mHandleRegister() {
  const phone = document.getElementById('mRegPhone')?.value.trim();
  const pwd = document.getElementById('mRegPwd')?.value.trim();
  const pwd2 = document.getElementById('mRegPwd2')?.value.trim();
  const answer = document.querySelector('input[name="answer"]')?.value.trim();
  const agree = document.getElementById('mAgree')?.checked;
  doRegister(phone, pwd, pwd2, answer, agree);
}

// ─── Standalone form interceptor ─────────────────
document.addEventListener('DOMContentLoaded', function () {
  const form = document.querySelector('form[action*="auth/register"]');
  if (!form) return;
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    const phone = form.querySelector('input[name="phone_number"]')?.value.trim();
    const pwd = form.querySelector('input[name="password"]')?.value.trim();
    const pwd2 = form.querySelector('input[name="password_again"]')?.value.trim();
    const answer = form.querySelector('input[name="answer"]')?.value.trim();
    const agree = form.querySelector('#mAgree')?.checked;
    doRegister(phone, pwd, pwd2, answer, agree);
  });
});
