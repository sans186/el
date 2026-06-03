/**
 * config.js — 系统参数配置页交互
 */
(function() {
  // Category tab switching
  document.getElementById('configTabs').addEventListener('click', function(e) {
    var tab = e.target.closest('.admin-filter-tab');
    if (!tab) return;
    var cat = tab.dataset.cat;
    // Update active tab
    document.querySelectorAll('#configTabs .admin-filter-tab').forEach(function(t) { t.classList.remove('active'); });
    tab.classList.add('active');
    // Show matching section, hide others
    document.querySelectorAll('.config-category').forEach(function(s) {
      s.style.display = s.id === 'catSection' + cat ? 'block' : 'none';
    });
  });

  window.saveAllConfigs = async function() {
    // Collect all config inputs
    var configs = [];
    document.querySelectorAll('.config-control [data-key]').forEach(function(el) {
      var key = el.dataset.key;
      var value;
      if (el.type === 'checkbox') {
        value = el.checked ? 'true' : 'false';
      } else {
        value = el.value;
      }
      configs.push({key: key, value: value});
    });

    var btn = document.querySelector('.btn-save');
    var originalText = btn.textContent;
    btn.textContent = '保存中...';
    btn.disabled = true;

    try {
      var resp = await fetch('/admin/api/config', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({configs: configs})
      });
      var data = await resp.json();
      showToast(data.code === 0 ? '配置已保存，立即生效' : (data.message || '保存失败'));
    } catch (e) {
      showToast('网络错误');
    } finally {
      btn.textContent = originalText;
      btn.disabled = false;
    }
  };

  function showToast(msg) {
    var t = document.getElementById('globalToast');
    if (!t) { t = document.createElement('div'); t.id = 'globalToast'; t.style.cssText = 'position:fixed;bottom:80px;left:50%;transform:translateX(-50%);background:rgba(0,0,0,0.8);color:#fff;padding:8px 16px;border-radius:20px;font-size:14px;z-index:9999;'; document.body.appendChild(t); }
    t.textContent = msg; t.style.display = 'block';
    clearTimeout(t._tid); t._tid = setTimeout(function() { t.style.display = 'none'; }, 2500);
  }
})();
