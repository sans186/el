/* ========================================
   404 Has Found — Login Page Logic
   ======================================== */

// ─── Mobile Login Handler ─────────────────────────
function mHandleLogin() {
  const phone = document.getElementById('mLoginId')?.value.trim();
  const pwd = document.getElementById('mLoginPwd')?.value.trim();
  
  // 验证手机号格式（11位，以1开头，第二位3-9）
  if (!phone) { showToast('请输入手机号'); return; }
  if (!/^1[3-9]\d{9}$/.test(phone)) { showToast('手机号格式错误（应为11位）'); return; }
  
  // 验证密码格式（6-20位字母或数字）
  if (!pwd) { showToast('请输入密码'); return; }
  if (!/^[a-zA-Z0-9]{6,20}$/.test(pwd)) { showToast('密码格式错误（6-20位字母或数字）'); return; }
  
  // 创建表单数据以匹配后端期望的字段
  const formData = new FormData();
  formData.append('phone_number', phone);
  formData.append('password', pwd);
  
  // 提交到 /auth/login
  fetch('/auth/login', {
    method: 'POST',
    body: formData
  })
  .then(response => {
    // 检查是否有重定向
    if (response.redirected) {
      window.location.href = response.url;
    } else {
      // 如果没有重定向，可能是错误，刷新页面显示 flash 消息
      window.location.reload();
    }
  })
  .catch(error => {
    console.error('Login error:', error);
    showToast('网络错误，请重试');
  });
}