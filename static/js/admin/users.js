/**
 * users.js — 用户管理交互
 */
(function() {
  var currentPage = 1;
  var currentSearch = '';
  var LIMIT = 20;

  var CAMPUS_MAP = {'0':'未设置','1':'鼓楼','2':'仙林','3':'苏州','4':'浦口'};

  function escapeHtml(str) {
    var div = document.createElement('div');
    div.textContent = str || '';
    return div.innerHTML;
  }

  function renderUsers(data) {
    var users = data.users;
    var total = data.total;
    var container = document.getElementById('usersContainer');
    if (!users || users.length === 0) {
      container.innerHTML = '<div class="admin-empty"><p>暂无用户</p></div>';
      document.getElementById('pagination').innerHTML = '';
      return;
    }
    var html = '<div class="admin-table"><div class="admin-table-row header">' +
      '<div class="col-sm">UID</div><div class="col">用户名</div><div class="col-md">手机号</div>' +
      '<div class="col">校区</div><div class="col-sm">信用</div><div class="col">角色</div></div>';
    users.forEach(function(u) {
      var rolesHtml = (u.roles || []).map(function(r) {
        return '<span class="role-tag ' + r + '">' + r + '</span>';
      }).join('');
      html += '<a href="/admin/users/' + u.uid + '" class="admin-table-row">' +
        '<div class="col-sm">' + u.uid + '</div>' +
        '<div class="col">' + escapeHtml(u.username) + '</div>' +
        '<div class="col-md">' + escapeHtml(u.phone_number || '') + '</div>' +
        '<div class="col">' + (CAMPUS_MAP[String(u.campus)] || u.campus || '未设置') + '</div>' +
        '<div class="col-sm">' + (u.credit_score || 0) + '</div>' +
        '<div class="col">' + (rolesHtml || '-') + '</div></a>';
    });
    html += '</div>';
    container.innerHTML = html;

    // Pagination
    var totalPages = Math.ceil(total / LIMIT);
    var pagHtml = '';
    if (totalPages > 1) {
      pagHtml += '<button ' + (currentPage <= 1 ? 'disabled' : '') + ' onclick="window._gotoPage(' + (currentPage - 1) + ')">‹</button>';
      for (var i = 1; i <= totalPages && i <= 10; i++) {
        pagHtml += '<button class="' + (i === currentPage ? 'active' : '') + '" onclick="window._gotoPage(' + i + ')">' + i + '</button>';
      }
      pagHtml += '<button ' + (currentPage >= totalPages ? 'disabled' : '') + ' onclick="window._gotoPage(' + (currentPage + 1) + ')">›</button>';
    }
    document.getElementById('pagination').innerHTML = pagHtml;
  }

  async function loadUsers(page, search) {
    if (page === undefined) page = currentPage;
    if (search === undefined) search = currentSearch;
    currentPage = page;
    currentSearch = search;
    document.getElementById('usersContainer').innerHTML = '<div class="admin-loading">加载中...</div>';
    try {
      var url = '/admin/api/users?page=' + page + '&limit=' + LIMIT;
      if (search) url += '&search=' + encodeURIComponent(search);
      var resp = await fetch(url);
      var result = await resp.json();
      if (result.code === 0) {
        renderUsers(result.data);
      }
    } catch (e) {
      document.getElementById('usersContainer').innerHTML = '<div class="admin-empty"><p>加载失败</p></div>';
    }
  }

  window.searchUsers = function() {
    var q = document.getElementById('searchInput').value.trim();
    loadUsers(1, q);
  };

  window._gotoPage = function(page) {
    loadUsers(page, currentSearch);
  };

  // Enter key search
  document.getElementById('searchInput').addEventListener('keydown', function(e) {
    if (e.key === 'Enter') window.searchUsers();
  });

  // Initial load
  loadUsers(1, '');
})();
