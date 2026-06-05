/* ========================================
   404 Has Found — Register Page Logic
   ======================================== */

var _regCountdown = 0;

function sendRegCode() {
  const email = document.getElementById('mRegEmail')?.value.trim();
  if (!email) { showToast('请先输入邮箱'); return; }
  if (!/^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(email)) { showToast('邮箱格式错误'); return; }

  var btn = document.getElementById('mRegSendCode');
  var formData = new FormData();
  formData.append('email', email);
  btn.disabled = true;
  btn.textContent = '发送中...';

  fetch('/auth/send_email_code', { method: 'POST', body: formData })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.success) {
        showToast('验证码已发送');
        _regCountdown = 60;
        btn.textContent = _regCountdown + '秒后重试';
        var timer = setInterval(function() {
          _regCountdown--;
          if (_regCountdown <= 0) {
            clearInterval(timer);
            btn.disabled = false;
            btn.textContent = '发送验证码';
          } else {
            btn.textContent = _regCountdown + '秒后重试';
          }
        }, 1000);
      } else {
        showToast(data.message);
        btn.disabled = false;
        btn.textContent = '发送验证码';
      }
    })
    .catch(function() {
      showToast('发送失败，请重试');
      btn.disabled = false;
      btn.textContent = '发送验证码';
    });
}

function mHandleRegister() {
  const email = document.getElementById('mRegEmail')?.value.trim();
  const code = document.getElementById('mRegCode')?.value.trim();
  const pwd = document.getElementById('mRegPwd')?.value.trim();
  const pwd2 = document.getElementById('mRegPwd2')?.value.trim();
  const agree = document.getElementById('mAgree')?.checked;
  doRegister(email, code, pwd, pwd2, agree);
}

function doRegister(email, code, pwd, pwd2, agree) {
  if (!email) { showToast('请输入邮箱'); return; }
  if (!/^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/.test(email)) { showToast('邮箱格式错误'); return; }
  if (!code) { showToast('请输入验证码'); return; }
  if (!/^\d{6}$/.test(code)) { showToast('验证码为6位数字'); return; }
  if (!pwd) { showToast('请输入密码'); return; }
  if (!/^[a-zA-Z0-9]{6,20}$/.test(pwd)) { showToast('密码格式错误（6-20位字母或数字）'); return; }
  if (pwd !== pwd2) { showToast('两次密码不一致'); return; }
  if (!agree) { showToast('请同意用户协议'); return; }

  const formData = new FormData();
  formData.append('email', email);
  formData.append('code', code);
  formData.append('password', pwd);
  formData.append('password_again', pwd2);

  fetch('/auth/register', { method: 'POST', body: formData })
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
            showToast('注册失败，请检查填写信息', 'error');
          }
        });
      }
    })
    .catch(error => {
      console.error('Register error:', error);
      showToast('网络错误，请重试');
    });
}
