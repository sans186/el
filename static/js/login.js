/**
 * 登录页面 JavaScript
 * CampusTrust 校园信赖圈
 */

document.addEventListener('DOMContentLoaded', function() {
    // 密码可见性切换
    const togglePasswordBtn = document.getElementById('togglePassword');
    if (togglePasswordBtn) {
        togglePasswordBtn.addEventListener('click', function() {
            const passwordInput = document.getElementById('password');
            const icon = this.querySelector('i');
            
            if (passwordInput.type === 'password') {
                passwordInput.type = 'text';
                icon.className = 'bi bi-eye-slash';
            } else {
                passwordInput.type = 'password';
                icon.className = 'bi bi-eye';
            }
        });
    }

    // 表单验证
    const loginForm = document.getElementById('loginForm');
    if (loginForm) {
        loginForm.addEventListener('submit', function(e) {
            const phoneNumber = document.getElementById('phone_number').value;
            const password = document.getElementById('password').value;
            
            // 手机号格式验证
            const phoneRegex = /^1[3-9]\d{8}$/;
            if (!phoneRegex.test(phoneNumber)) {
                e.preventDefault();
                showToast('请输入正确的手机号格式', 'error');
                return false;
            }
            
            // 密码格式验证
            const passwordRegex = /^[a-zA-Z0-9]{6,20}$/;
            if (!passwordRegex.test(password)) {
                e.preventDefault();
                showToast('密码必须为6-20位字母或数字', 'error');
                return false;
            }
        });
    }
});
