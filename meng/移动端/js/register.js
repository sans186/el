/**
 * 注册页面 JavaScript
 * CampusTrust 校园信赖圈
 */

document.addEventListener('DOMContentLoaded', function() {
    // 密码可见性切换 - 主密码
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

    // 密码可见性切换 - 确认密码
    const togglePasswordAgainBtn = document.getElementById('togglePasswordAgain');
    if (togglePasswordAgainBtn) {
        togglePasswordAgainBtn.addEventListener('click', function() {
            const passwordInput = document.getElementById('password_again');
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
    const registerForm = document.getElementById('registerForm');
    if (registerForm) {
        registerForm.addEventListener('submit', function(e) {
            const phoneNumber = document.getElementById('phone_number').value;
            const password = document.getElementById('password').value;
            const passwordAgain = document.getElementById('password_again').value;
            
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
            
            // 密码一致性验证
            if (password !== passwordAgain) {
                e.preventDefault();
                showToast('两次输入的密码不一致', 'error');
                return false;
            }
        });
    }
});
