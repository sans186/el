/**
 * feedbacks.js — 反馈管理交互
 */
(function() {
  var currentStatus = '';
  var currentPage = 1;
  var LIMIT = 20;

  var TYPE_LABELS = {bug: '问题反馈', suggestion: '建议', complaint: '投诉', other: '其他'};
  var STATUS_LABELS = {pending: '待处理', processing: '处理中', resolved: '已解决'};

  function escapeHtml(str) {
    var div = document.createElement('div');
    div.textContent = str || '';
    return div.innerHTML;
  }

  function renderFeedbacks(data) {
    var fbs = data.feedbacks;
    var total = data.total;
    var container = document.getElementById('feedbacksContainer');
    if (!fbs || fbs.length === 0) {
      container.innerHTML = '<div class="admin-empty"><p>暂无反馈</p></div>';
      document.getElementById('pagination').innerHTML = '';
      return;
    }
    var html = '';
    fbs.forEach(function(fb) {
      html += '<a href="/admin/feedbacks/' + fb.feedback_id + '" class="fb-admin-card">' +
        '<div class="fb-header">' +
          '<span class="fb-title">' + escapeHtml(fb.title) + '</span>' +
          '<span class="status-tag ' + fb.status + '">' + (STATUS_LABELS[fb.status] || fb.status) + '</span>' +
        '</div>' +
        '<div class="fb-meta">' + escapeHtml(fb.username) + ' · ' + (fb.created_at || '').slice(0, 10) + ' · ' + (TYPE_LABELS[fb.type] || fb.type) + '</div>' +
      '</a>';
    });
    container.innerHTML = html;

    var totalPages = Math.ceil(total / LIMIT);
    var pagHtml = '';
    if (totalPages > 1) {
      pagHtml += '<button ' + (currentPage <= 1 ? 'disabled' : '') + ' onclick="window._fbGotoPage(' + (currentPage - 1) + ')">‹</button>';
      for (var i = 1; i <= totalPages && i <= 10; i++) {
        pagHtml += '<button class="' + (i === currentPage ? 'active' : '') + '" onclick="window._fbGotoPage(' + i + ')">' + i + '</button>';
      }
      pagHtml += '<button ' + (currentPage >= totalPages ? 'disabled' : '') + ' onclick="window._fbGotoPage(' + (currentPage + 1) + ')">›</button>';
    }
    document.getElementById('pagination').innerHTML = pagHtml;
  }

  async function loadFeedbacks(status, page) {
    if (status === undefined) status = currentStatus;
    if (page === undefined) page = currentPage;
    currentStatus = status;
    currentPage = page;
    document.getElementById('feedbacksContainer').innerHTML = '<div class="admin-loading">加载中...</div>';
    try {
      var url = '/admin/api/feedbacks?page=' + page + '&limit=' + LIMIT;
      if (status) url += '&status=' + status;
      var resp = await fetch(url);
      var result = await resp.json();
      if (result.code === 0) renderFeedbacks(result.data);
    } catch (e) {
      document.getElementById('feedbacksContainer').innerHTML = '<div class="admin-empty"><p>加载失败</p></div>';
    }
  }

  window._fbGotoPage = function(page) {
    loadFeedbacks(currentStatus, page);
  };

  document.getElementById('filterTabs').addEventListener('click', function(e) {
    var tab = e.target.closest('.admin-filter-tab');
    if (!tab) return;
    var status = tab.dataset.status;
    if (status === currentStatus) return;
    this.querySelectorAll('.admin-filter-tab').forEach(function(t) { t.classList.remove('active'); });
    tab.classList.add('active');
    loadFeedbacks(status, 1);
  });

  loadFeedbacks('', 1);
})();
