/**
 * Toast 消息提示系统
 * 用于显示后端 Flash 消息
 */

// 显示Toast消息
function showToast(message, category = 'info') {
    const toastEl = document.getElementById('liveToast');
    const toastTitle = document.getElementById('toastTitle');
    const toastMessage = document.getElementById('toastMessage');
    const toastIcon = document.getElementById('toastIcon');
    
    // 设置消息内容
    toastMessage.textContent = message;
    
    // 根据类别设置样式
    if (category === 'success') {
        toastTitle.textContent = '成功';
        toastIcon.className = 'bi bi-check-circle-fill me-2 text-success';
    } else if (category === 'error') {
        toastTitle.textContent = '错误';
        toastIcon.className = 'bi bi-exclamation-triangle-fill me-2 text-danger';
    } else if (category === 'warning') {
        toastTitle.textContent = '警告';
        toastIcon.className = 'bi bi-exclamation-circle-fill me-2 text-warning';
    } else {
        toastTitle.textContent = '提示';
        toastIcon.className = 'bi bi-info-circle-fill me-2 text-primary';
    }
    
    // 显示Toast
    const toast = new bootstrap.Toast(toastEl, {
        delay: 3000,
        autohide: true
    });
    toast.show();
}

// 清除session中的flash消息
function clearFlash() {
    fetch('/clear_flash', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        }
    }).catch(err => console.error('清除flash消息失败:', err));
}

// 页面加载完成后处理Flash消息
document.addEventListener('DOMContentLoaded', function() {
    // 从全局变量中获取flash数据（由Jinja2注入）
    if (typeof flashData !== 'undefined' && flashData) {
        if (flashData.message) {
            showToast(flashData.message, flashData.category || 'info');
            clearFlash();
        }
    }
});
