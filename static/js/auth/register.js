/* ========================================
   404 Has Found — Register Page Logic
   ======================================== */

// ─── Mobile Register Handler ──────────────────────
function mHandleRegister() {
  const phone = document.getElementById('mRegPhone')?.value.trim();
  const pwd = document.getElementById('mRegPwd')?.value.trim();
  const pwd2 = document.getElementById('mRegPwd2')?.value.trim();
  const answer = document.querySelector('input[name="answer"]')?.value.trim();
  const agree = document.getElementById('mAgree')?.checked;
  
  // 验证手机号格式（11位，以1开头，第二位3-9）
  if (!phone) { showToast('请输入手机号'); return; }
  if (!/^1[3-9]\d{9}$/.test(phone)) { showToast('手机号格式错误（应为11位）'); return; }
  
  // 验证密码格式（6-20位字母或数字）
  if (!pwd) { showToast('请输入密码'); return; }
  if (!/^[a-zA-Z0-9]{6,20}$/.test(pwd)) { showToast('密码格式错误（6-20位字母或数字）'); return; }
  
  // 验证确认密码
  if (pwd !== pwd2) { showToast('两次密码不一致'); return; }
  
  // 验证密保答案
  if (!answer) { showToast('请填写密保问题答案'); return; }
  
  // 验证用户协议
  if (!agree) { showToast('请同意用户协议'); return; }
  
  // 创建表单数据以匹配后端期望的字段
  const formData = new FormData();
  formData.append('phone_number', phone);
  formData.append('password', pwd);
  formData.append('password_again', pwd2);
  formData.append('answer', answer);
  
  // 提交到 /auth/register
  fetch('/auth/register', {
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
    console.error('Register error:', error);
    showToast('网络错误，请重试');
  });
}
