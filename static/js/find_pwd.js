/**
 * 找回密码页面 JavaScript
 * CampusTrust 校园信赖圈
 */

document.addEventListener('DOMContentLoaded', function() {
    // 表单验证
    const findPwdForm = document.getElementById('findPwdForm');
    if (findPwdForm) {
        findPwdForm.addEventListener('submit', function(e) {
            const phoneNumber = document.getElementById('phone_number').value;
            
            // 手机号格式验证
            const phoneRegex = /^1[3-9]\d{8}$/;
            if (!phoneRegex.test(phoneNumber)) {
                e.preventDefault();
                showToast('请输入正确的手机号格式', 'error');
                return false;
            }
        });
    }
});
