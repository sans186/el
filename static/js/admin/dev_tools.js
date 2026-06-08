/* ========================================
   Developer Tools — Interactive Logic
   ======================================== */
(function () {
  'use strict';

  // ── State ────────────────────────────
  var state = {
    activeTab: 'dashboard',
    logTimer: null,
    logAutoRefresh: false,
    allRoutes: [],
    routeSortKey: 'path',
    routeSortAsc: true,
    dbTable: null,
    dbPage: 1,
    sysInfoData: null,
    modalCallback: null,
    rawLogLines: [],
    apiHistory: []
  };

  // Load API history from localStorage
  try {
    state.apiHistory = JSON.parse(localStorage.getItem('devToolsApiHistory') || '[]');
  } catch (e) { state.apiHistory = []; }

  var panelTitles = {
    'dashboard': 'Dashboard',
    'api-console': 'API 控制台',
    'log-viewer': '日志查看',
    'system-info': '系统信息',
    'routes': '路由列表',
    'config': '配置查看',
    'db-browser': '数据库浏览'
  };

  // ── Toast ────────────────────────────
  function toast(msg, type) {
    type = type || 'info';
    var el = document.getElementById('devToast');
    el.textContent = msg;
    el.className = 'dev-toast show ' + type;
    clearTimeout(el._tid);
    el._tid = setTimeout(function () { el.classList.remove('show'); }, 3000);
  }

  // ── Modal ────────────────────────────
  function openModal(title, msg, needInput, cb, danger) {
    document.getElementById('devModalTitle').textContent = title;
    document.getElementById('devModalMsg').textContent = msg;
    var input = document.getElementById('devModalInput');
    input.style.display = needInput ? 'block' : 'none';
    input.value = '';
    input.placeholder = '输入 "yes" 确认';
    var confirmBtn = document.getElementById('devModalConfirm');
    confirmBtn.className = 'dev-btn ' + (danger ? 'danger' : 'primary');
    confirmBtn.textContent = danger ? '确认执行' : '确认';
    document.getElementById('devModal').classList.add('open');
    state.modalCallback = cb;
    if (needInput) input.focus();
  }

  function closeModal() {
    document.getElementById('devModal').classList.remove('open');
    state.modalCallback = null;
  }

  document.getElementById('devModalConfirm').addEventListener('click', function () {
    var input = document.getElementById('devModalInput');
    var value = input.style.display !== 'none' ? input.value.trim() : null;
    closeModal();
    if (state.modalCallback) state.modalCallback(value);
  });

  // ── Tab Switching ────────────────────
  function switchTab(name) {
    state.activeTab = name;
    document.querySelectorAll('.dev-nav-item').forEach(function (el) {
      el.classList.toggle('active', el.dataset.tab === name);
    });
    document.querySelectorAll('.dev-tab-panel').forEach(function (el) {
      el.classList.toggle('active', el.id === 'panel-' + name);
    });
    document.getElementById('panelTitle').textContent = panelTitles[name] || name;
    document.getElementById('headerInfo').textContent = '';

    if (name === 'log-viewer' && !document.getElementById('logOutput').textContent.match(/^\d{4}/)) {
      loadLogs();
    }
    if (name === 'routes' && state.allRoutes.length === 0) {
      loadRoutes();
    }
  }

  document.querySelectorAll('.dev-nav-item').forEach(function (el) {
    el.addEventListener('click', function () { switchTab(this.dataset.tab); });
  });

  // ── Stats ────────────────────────────
  function loadStats() {
    fetch('/admin/api/dev-tools/stats')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code === 0) {
          var s = data.data;
          document.getElementById('statUsers').textContent = s.total_users || 0;
          document.getElementById('statGoods').textContent = s.total_goods || 0;
          document.getElementById('statEmb').textContent = s.goods_with_emb || 0;
          document.getElementById('statNoEmb').textContent = s.goods_without_emb || 0;
          document.getElementById('statWants').textContent = s.total_wants || 0;
          document.getElementById('statSupport').textContent = s.total_support_convs || 0;
        }
      })
      .catch(function (e) { console.error(e); });
  }

  // ── Dev Action (Dashboard tools) ─────
  function showResult(id, msg, ok) {
    var el = document.getElementById('result-' + id);
    if (!el) return;
    el.textContent = msg;
    el.className = 'tool-result show ' + (ok ? 'ok' : 'err');
  }

  // Action metadata: title, message, need type
  var actionMeta = {
    'delete-all-goods':    { title: '删除所有商品', msg: '⚠️ 这将永久清除所有商品数据、图片、推荐日志，并重置用户统计。此操作不可恢复！', type: 'yes' },
    'reset-recommend':     { title: '重置推荐数据', msg: '⚠️ 清空所有用户想要记录、推荐日志、相似度表，重置点赞数。此操作不可恢复！', type: 'yes' },
    'fix-goods-status':    { title: '修复商品状态', msg: '将所有非已售商品设为"在售"，并重新统计用户商品数量。确定要继续吗？', type: 'confirm' },
    'restore-embeddings':  { title: '恢复 Embedding', msg: '从备份文件覆盖当前嵌入向量。如果备份文件与当前数据不一致，可能导致推荐异常。确定要继续吗？', type: 'confirm' },
    'batch-embeddings':    { title: '批量补充 Embedding', msg: '为所有缺少嵌入向量的商品生成合成向量。数据量大时可能耗时较长。确定要继续吗？', type: 'confirm' },
    'precompute-similarity': { title: '预计算相似度', msg: '计算所有在售商品之间的余弦相似度。商品数量多时可能耗时数分钟。确定要继续吗？', type: 'confirm' }
  };

  function devAction(action, needConfirm) {
    function doAction() {
      var resultId = 'result-' + action;
      var el = document.getElementById(resultId);
      if (el) { el.textContent = '执行中...'; el.className = 'tool-result show'; }

      var body = {};
      if (needConfirm) body.confirm = true;
      if (action === 'add-test-behaviors') {
        body.uid = parseInt(document.getElementById('testUid').value) || 3;
        body.num_wants = parseInt(document.getElementById('testNum').value) || 10;
      }
      if (action === 'restore-embeddings') {
        body.backup_file = document.getElementById('restoreFile').value.trim();
        if (!body.backup_file) { showResult(action, '请输入备份文件路径', false); return; }
      }

      fetch('/admin/api/dev-tools/' + action, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (data.code === 0) {
            var out = data.message;
            if (data.data && data.data.output) out += '\n\n' + data.data.output;
            if (data.data && data.data.path) out += '\n文件: ' + data.data.path;
            showResult(action, out, true);
          } else {
            showResult(action, data.message, false);
          }
          if (action === 'delete-all-goods' || action === 'fix-goods-status' ||
              action === 'reset-recommend' || action === 'batch-embeddings') {
            loadStats();
          }
        })
        .catch(function (e) {
          showResult(action, '网络错误: ' + e.message, false);
        });
    }

    var meta = actionMeta[action];
    if (needConfirm && meta) {
      if (meta.type === 'yes') {
        // 危险操作：需要输入 "yes" 确认，红色按钮
        openModal(meta.title, meta.msg, true, function (input) {
          if (input !== 'yes') { showResult(action, '操作已取消', false); return; }
          doAction();
        }, true);
      } else {
        // 普通操作：点击确认即可，蓝色按钮
        openModal(meta.title, meta.msg, false, function () {
          doAction();
        }, false);
      }
    } else if (needConfirm) {
      // 兼容旧调用
      openModal('⚠️ 危险操作', '此操作不可恢复，请确认。', true, function (input) {
        if (input !== 'yes') { showResult(action, '操作已取消', false); return; }
        doAction();
      }, true);
    } else {
      doAction();
    }
  }

  // ── API Console ──────────────────────
  function runApiConsole() {
    var method = document.getElementById('apiMethod').value;
    var url = document.getElementById('apiUrl').value.trim();
    var respArea = document.getElementById('apiResponse');
    var meta = document.getElementById('respMeta');

    if (!url) { respArea.textContent = '请输入 URL'; return; }

    addApiHistory(method, url, document.getElementById('apiBody').value.trim());
    respArea.textContent = '请求中...';
    meta.style.display = 'none';

    var headers = {};
    try {
      var h = document.getElementById('apiHeaders').value.trim();
      if (h) headers = JSON.parse(h);
    } catch (e) { respArea.textContent = 'Headers JSON 解析错误: ' + e.message; return; }

    var body = null;
    if (method !== 'GET' && method !== 'HEAD') {
      var b = document.getElementById('apiBody').value.trim();
      if (b) {
        try { body = JSON.parse(b); } catch (e) { /* send as-is if not JSON */ }
        if (!body) body = b;
      }
    }

    var startTime = performance.now();
    var opts = {
      method: method,
      headers: headers
    };
    if (body) {
      if (typeof body === 'object') {
        opts.body = JSON.stringify(body);
      } else {
        opts.body = body;
      }
    }

    fetch(url, opts)
      .then(function (resp) {
        var elapsed = Math.round(performance.now() - startTime);
        var contentType = resp.headers.get('content-type') || '';
        return resp.text().then(function (text) {
          return { status: resp.status, headers: resp.headers, body: text, time: elapsed, contentType: contentType };
        });
      })
      .then(function (result) {
        var formatted;
        if (result.contentType.includes('json')) {
          try {
            formatted = JSON.stringify(JSON.parse(result.body), null, 2);
          } catch (e) { formatted = result.body; }
        } else {
          formatted = result.body.substring(0, 5000);
        }
        respArea.textContent = formatted;
        document.getElementById('respStatus').textContent = result.status;
        document.getElementById('respStatus').className = 'resp-status ' + (result.status < 400 ? 'ok' : 'err');
        document.getElementById('respTime').textContent = result.time + 'ms';
        document.getElementById('respSize').textContent = (result.body.length / 1024).toFixed(1) + ' KB';
        meta.style.display = 'flex';
      })
      .catch(function (e) {
        respArea.textContent = '请求失败: ' + e.message;
        meta.style.display = 'none';
      });
  }

  // Preset buttons
  document.getElementById('apiPresets').addEventListener('click', function (e) {
    var preset = e.target.closest('.api-preset');
    if (!preset) return;
    document.getElementById('apiMethod').value = preset.dataset.method;
    document.getElementById('apiUrl').value = preset.dataset.url;
    document.getElementById('apiBody').value = '';
  });

  // ── Log Viewer ───────────────────────
  function loadLogs() {
    var lines = document.getElementById('logLines').value || 200;
    var outputEl = document.getElementById('logOutput');
    outputEl.textContent = '加载中...';
    fetch('/admin/api/dev-tools/logs?lines=' + lines)
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code === 0) {
          var d = data.data;
          state.rawLogLines = d.lines;
          document.getElementById('logInfo').textContent =
            '共 ' + d.total_lines + ' 行 | ' + d.file_size;
          filterLogs();
        } else {
          outputEl.textContent = '错误: ' + data.message;
        }
      })
      .catch(function (e) { outputEl.textContent = '加载失败: ' + e.message; });
  }

  function toggleLogAutoRefresh() {
    state.logAutoRefresh = document.getElementById('logAutoRefresh').checked;
    if (state.logAutoRefresh) {
      loadLogs();
      state.logTimer = setInterval(loadLogs, 5000);
    } else {
      clearInterval(state.logTimer);
      state.logTimer = null;
    }
  }

  // ── System Info ──────────────────────
  function loadSystemInfo() {
    var container = document.getElementById('sysInfoContent');
    container.innerHTML = '<div class="terminal">加载中...</div>';
    fetch('/admin/api/dev-tools/system-info')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code !== 0) { container.innerHTML = '<div class="terminal">错误: ' + data.message + '</div>'; return; }
        state.sysInfoData = data.data;
        container.innerHTML = '';
        renderSysSection(container, 'Python', state.sysInfoData.python);
        renderSysSection(container, 'Platform', state.sysInfoData.platform);
        renderSysSection(container, 'Flask', state.sysInfoData.flask);
        renderSysSection(container, 'Database', state.sysInfoData.database);
        renderSysSection(container, 'Process', state.sysInfoData.process);
        renderSysSection(container, 'Environment Variables', state.sysInfoData.env_vars);
        renderSysSection(container, 'Key Packages', state.sysInfoData.packages);
      })
      .catch(function (e) { container.innerHTML = '<div class="terminal">加载失败: ' + e.message + '</div>'; });
  }

  function renderSysSection(container, title, obj) {
    var div = document.createElement('div');
    div.className = 'sys-section';
    var head = document.createElement('div');
    head.className = 'sys-section-header';
    head.innerHTML = title + ' <span style="font-weight:400;font-size:11px;color:#9CA3AF;">▼</span>';
    head.addEventListener('click', function () {
      var body = this.nextElementSibling;
      body.classList.toggle('open');
      this.querySelector('span').textContent = body.classList.contains('open') ? '▲' : '▼';
    });
    var body = document.createElement('div');
    body.className = 'sys-section-body';
    var table = document.createElement('table');
    table.className = 'sys-table';
    Object.keys(obj || {}).forEach(function (k) {
      var tr = document.createElement('tr');
      var td1 = document.createElement('td');
      td1.textContent = k;
      var td2 = document.createElement('td');
      td2.textContent = typeof obj[k] === 'boolean' ? (obj[k] ? 'true' : 'false') :
        (typeof obj[k] === 'object' ? JSON.stringify(obj[k], null, 2) : String(obj[k]));
      tr.appendChild(td1);
      tr.appendChild(td2);
      table.appendChild(tr);
    });
    body.appendChild(table);
    div.appendChild(head);
    div.appendChild(body);
    container.appendChild(div);
  }

  // ── Route List ────────────────────────
  function loadRoutes() {
    fetch('/admin/api/dev-tools/routes')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code === 0) {
          state.allRoutes = data.data.routes;
          document.getElementById('routeCount').textContent = '共 ' + data.data.total + ' 条路由';
          renderRouteTable(state.allRoutes);
        }
      })
      .catch(function (e) { console.error(e); });
  }

  function renderRouteTable(routes) {
    var tbody = document.querySelector('#routeTable tbody');
    tbody.innerHTML = routes.map(function (r) {
      var methodTags = r.methods.map(function (m) {
        return '<span class="method-tag ' + m + '">' + m + '</span>';
      }).join('');
      return '<tr>' +
        '<td>' + methodTags + '</td>' +
        '<td style="font-family:Consolas,monospace;font-size:12px;">' + escapeHtml(r.path) + '</td>' +
        '<td style="font-size:12px;">' + r.endpoint + '</td>' +
        '<td style="font-size:12px;color:#6B7280;">' + r.blueprint + '</td>' +
      '</tr>';
    }).join('');
  }

  function sortRoutes(key) {
    if (state.routeSortKey === key) {
      state.routeSortAsc = !state.routeSortAsc;
    } else {
      state.routeSortKey = key;
      state.routeSortAsc = true;
    }
    var sorted = state.allRoutes.slice().sort(function (a, b) {
      var va = a[key], vb = b[key];
      if (key === 'methods') { va = va.join(','); vb = vb.join(','); }
      return va < vb ? -1 : va > vb ? 1 : 0;
    });
    if (!state.routeSortAsc) sorted.reverse();
    renderRouteTable(sorted);
  }

  function filterRoutes() {
    var q = document.getElementById('routeSearch').value.toLowerCase();
    var filtered = state.allRoutes.filter(function (r) {
      return r.path.toLowerCase().includes(q) ||
             r.endpoint.toLowerCase().includes(q) ||
             r.blueprint.toLowerCase().includes(q);
    });
    document.getElementById('routeCount').textContent = '显示 ' + filtered.length + ' / ' + state.allRoutes.length + ' 条';
    renderRouteTable(filtered);
  }

  // ── Config Viewer ─────────────────────
  function loadConfig() {
    var container = document.getElementById('configContent');
    container.innerHTML = '<div class="terminal">加载中...</div>';
    fetch('/admin/api/config')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code !== 0) { container.innerHTML = '<div class="terminal">错误: ' + data.message + '</div>'; return; }
        var html = '';
        Object.keys(data.data || {}).forEach(function (cat) {
          html += '<div class="config-group"><h3>' + escapeHtml(cat) + '</h3>';
          Object.keys(data.data[cat]).forEach(function (k) {
            var v = data.data[cat][k];
            var cls = '';
            if (typeof v === 'boolean') cls = v ? 'bool-true' : 'bool-false';
            html += '<div class="config-row">' +
              '<span class="cfg-key">' + k + '</span>' +
              '<span class="cfg-val ' + cls + '" title="' + escapeHtml(String(v)) + '">' +
                escapeHtml(String(v)) +
              '</span>' +
            '</div>';
          });
          html += '</div>';
        });
        container.innerHTML = html || '(无配置数据)';
      })
      .catch(function (e) { container.innerHTML = '<div class="terminal">加载失败: ' + e.message + '</div>'; });
  }

  // ── DB Browser ────────────────────────
  function loadDbTables() {
    var list = document.getElementById('dbTableList');
    list.innerHTML = '<div style="padding:20px;color:#9CA3AF;text-align:center;">加载中...</div>';
    fetch('/admin/api/dev-tools/db-tables')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code !== 0) { list.innerHTML = '<div style="padding:20px;color:#DC2626;">错误</div>'; return; }
        list.innerHTML = data.data.tables.map(function (t) {
          return '<div class="db-table-list-item" data-table="' + t.name + '" onclick="DevTools.browseDbTable(\'' + t.name + '\')">' +
            '<span>' + t.name + '</span>' +
            '<span class="tbl-count">' + t.row_count.toLocaleString() + ' rows</span>' +
          '</div>';
        }).join('');
      })
      .catch(function (e) { list.innerHTML = '<div style="padding:20px;color:#DC2626;">' + e.message + '</div>'; });
  }

  function browseDbTable(name, page) {
    page = page || 1;
    state.dbTable = name;
    state.dbPage = page;
    var dataArea = document.getElementById('dbTableData');

    // Fill SQL console with template
    var sqlInput = document.getElementById('sqlInput');
    if (sqlInput && !sqlInput.value.trim()) {
      sqlInput.value = 'SELECT * FROM ' + name + ' LIMIT 50';
    }

    dataArea.innerHTML = '<div class="db-placeholder" style="padding:20px;">加载中...</div>';

    // Highlight in sidebar
    document.querySelectorAll('.db-table-list-item').forEach(function (el) {
      el.classList.toggle('active', el.dataset.table === name);
    });

    fetch('/admin/api/dev-tools/db-table/' + name + '?page=' + page + '&limit=50')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code !== 0) { dataArea.innerHTML = '<div class="db-placeholder" style="padding:20px;color:#DC2626;">错误: ' + data.message + '</div>'; return; }
        var d = data.data;
        var html = '<div class="db-info">' +
          '表: <strong>' + d.table + '</strong> | ' +
          '总行数: ' + d.total_rows.toLocaleString() + ' | ' +
          '列数: ' + d.columns.length +
        '</div>';
        html += '<div style="overflow-x:auto;"><table class="db-data-table"><thead><tr>';
        d.columns.forEach(function (c) {
          html += '<th title="' + c.type + (c.null === 'YES' ? ' NULL' : '') + '">' +
            c.field + '<br><span style="font-weight:400;font-size:10px;color:#9CA3AF;">' + c.type + '</span></th>';
        });
        html += '</tr></thead><tbody>';
        d.rows.forEach(function (row) {
          html += '<tr>';
          d.columns.forEach(function (c) {
            var val = row[c.field];
            if (val === null) val = '<span style="color:#D1D5DB;">NULL</span>';
            else val = escapeHtml(String(val));
            html += '<td title="' + escapeHtml(String(row[c.field] || '')) + '">' + val + '</td>';
          });
          html += '</tr>';
        });
        html += '</tbody></table></div>';

        // Pagination
        if (d.total_pages > 1) {
          html += '<div class="db-pagination">';
          for (var i = 1; i <= Math.min(d.total_pages, 20); i++) {
            html += '<button class="' + (i === page ? 'active' : '') + '" ' +
              (i === page ? 'disabled' : '') + ' onclick="DevTools.browseDbTable(\'' + name + '\',' + i + ')">' +
              i + '</button>';
          }
          if (d.total_pages > 20) html += '<span style="font-size:12px;color:#9CA3AF;padding:4px 8px;">...共 ' + d.total_pages + ' 页</span>';
          html += '</div>';
        }

        dataArea.innerHTML = html;
      })
      .catch(function (e) { dataArea.innerHTML = '<div class="db-placeholder" style="padding:20px;color:#DC2626;">' + e.message + '</div>'; });
  }

  // ── Health Check ──────────────────────
  function loadHealth() {
    var grid = document.getElementById('healthGrid');
    grid.innerHTML = '<div style="padding:12px;color:#9CA3AF;font-size:13px;">检查中...</div>';
    fetch('/admin/api/dev-tools/health')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.code !== 0) { grid.innerHTML = '<div class="health-card err">错误: ' + data.message + '</div>'; return; }
        var d = data.data;
        var html = '';
        d.checks.forEach(function (c) {
          html += '<div class="health-card ' + (c.ok ? '' : 'err') + '">' +
            '<div class="health-icon">' + (c.ok ? '✓' : '✗') + '</div>' +
            '<div class="health-info">' +
              '<div class="health-name">' + escapeHtml(c.name) + '</div>' +
              '<div class="health-detail">' + escapeHtml(c.detail || '') + '</div>' +
            '</div>' +
          '</div>';
        });
        grid.innerHTML = html;
      })
      .catch(function (e) { grid.innerHTML = '<div class="health-card err">网络错误: ' + e.message + '</div>'; });
  }

  // ── Log Filtering ─────────────────────
  function filterLogs() {
    var level = document.getElementById('logLevel').value.toUpperCase();
    var keyword = document.getElementById('logSearch').value.trim().toLowerCase();
    var outputEl = document.getElementById('logOutput');
    var filterInfo = document.getElementById('logFilterInfo');

    var filtered = state.rawLogLines;
    if (level) {
      filtered = filtered.filter(function (line) {
        return line.toUpperCase().indexOf('[' + level + ']') !== -1 || line.toUpperCase().indexOf(level) !== -1;
      });
    }
    if (keyword) {
      filtered = filtered.filter(function (line) {
        return line.toLowerCase().indexOf(keyword) !== -1;
      });
    }

    var html = '';
    filtered.forEach(function (line) {
      var cls = '';
      if (/\[ERROR\]|Error|Traceback|Exception/i.test(line)) cls = 'err';
      else if (/\[WARNING\]|WARNING/i.test(line)) cls = 'warn';
      else if (/\[INFO\]/i.test(line)) cls = 'info';
      html += '<span class="' + cls + '">' + escapeHtml(line) + '</span>\n';
    });
    outputEl.innerHTML = html || '(无匹配日志)';
    filterInfo.textContent = state.rawLogLines.length > 0 ?
      '显示 ' + filtered.length + ' / ' + state.rawLogLines.length + ' 行' : '';
  }

  // ── API History ───────────────────────
  function addApiHistory(method, url, body) {
    var entry = { method: method, url: url, body: body || '', time: new Date().toLocaleTimeString() };
    state.apiHistory.unshift(entry);
    if (state.apiHistory.length > 30) state.apiHistory = state.apiHistory.slice(0, 30);
    try { localStorage.setItem('devToolsApiHistory', JSON.stringify(state.apiHistory)); } catch (e) {}
    renderApiHistory();
  }

  function clearApiHistory() {
    state.apiHistory = [];
    try { localStorage.removeItem('devToolsApiHistory'); } catch (e) {}
    renderApiHistory();
  }

  function renderApiHistory() {
    var container = document.getElementById('apiHistory');
    if (!container) return;
    if (state.apiHistory.length === 0) {
      container.innerHTML = '<div style="padding:12px;color:#9CA3AF;font-size:11px;text-align:center;">暂无记录</div>';
      return;
    }
    container.innerHTML = state.apiHistory.map(function (h, i) {
      var cls = 'h-' + h.method;
      return '<div class="history-item" onclick="DevTools.restoreApiRequest(' + i + ')" title="' + escapeHtml(h.url) + '">' +
        '<span class="history-method ' + cls + '">' + h.method + '</span>' +
        '<span class="history-url">' + escapeHtml(h.url.substring(0, 60)) + (h.url.length > 60 ? '...' : '') + '</span>' +
        '<span class="history-time">' + h.time + '</span>' +
      '</div>';
    }).join('');
  }

  function restoreApiRequest(idx) {
    var h = state.apiHistory[idx];
    if (!h) return;
    document.getElementById('apiMethod').value = h.method;
    document.getElementById('apiUrl').value = h.url;
    document.getElementById('apiBody').value = h.body || '';
    document.getElementById('apiResponse').textContent = '点击"发送"执行请求...';
    document.getElementById('respMeta').style.display = 'none';
  }

  // ── SQL Console ───────────────────────
  function runSqlQuery() {
    var sql = document.getElementById('sqlInput').value.trim();
    var resultDiv = document.getElementById('sqlResult');
    var infoEl = document.getElementById('sqlResultInfo');

    if (!sql) { toast('请输入 SQL 语句', 'error'); return; }

    resultDiv.style.display = 'block';
    resultDiv.innerHTML = '<div style="padding:12px;color:#9CA3AF;">执行中...</div>';
    infoEl.textContent = '';

    var startTime = performance.now();
    fetch('/admin/api/dev-tools/sql-query', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sql: sql })
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        var elapsed = Math.round(performance.now() - startTime);
        if (data.code !== 0) {
          resultDiv.innerHTML = '<div style="padding:12px;color:#DC2626;font-family:Consolas,monospace;">错误: ' + escapeHtml(data.message) + '</div>';
          infoEl.textContent = '';
          return;
        }
        var d = data.data;
        infoEl.textContent = d.row_count + ' 行 | ' + elapsed + 'ms';

        var html = '<div style="overflow-x:auto;"><table class="db-data-table"><thead><tr>';
        d.columns.forEach(function (c) {
          html += '<th>' + c.field + '<br><span style="font-weight:400;font-size:10px;color:#9CA3AF;">' + c.type + '</span></th>';
        });
        html += '</tr></thead><tbody>';
        if (d.rows.length === 0) {
          html += '<tr><td colspan="' + d.columns.length + '" style="text-align:center;padding:20px;color:#9CA3AF;">(空结果)</td></tr>';
        } else {
          d.rows.forEach(function (row) {
            html += '<tr>';
            d.columns.forEach(function (c) {
              var val = row[c.field];
              if (val === null) val = '<span style="color:#D1D5DB;">NULL</span>';
              else val = escapeHtml(String(val));
              html += '<td title="' + escapeHtml(String(row[c.field] || '')) + '">' + val + '</td>';
            });
            html += '</tr>';
          });
        }
        html += '</tbody></table></div>';
        resultDiv.innerHTML = html;
      })
      .catch(function (e) {
        resultDiv.innerHTML = '<div style="padding:12px;color:#DC2626;">请求失败: ' + e.message + '</div>';
        infoEl.textContent = '';
      });
  }

  // ── Helpers ───────────────────────────
  function escapeHtml(str) {
    var div = document.createElement('div');
    div.appendChild(document.createTextNode(str));
    return div.innerHTML;
  }

  // ── Exports ───────────────────────────
  window.DevTools = {
    switchTab: switchTab,
    devAction: devAction,
    runApiConsole: runApiConsole,
    loadLogs: loadLogs,
    toggleLogAutoRefresh: toggleLogAutoRefresh,
    filterLogs: filterLogs,
    loadSystemInfo: loadSystemInfo,
    loadRoutes: loadRoutes,
    sortRoutes: sortRoutes,
    filterRoutes: filterRoutes,
    loadConfig: loadConfig,
    loadDbTables: loadDbTables,
    browseDbTable: browseDbTable,
    closeModal: closeModal,
    toast: toast,
    loadHealth: loadHealth,
    runSqlQuery: runSqlQuery,
    addApiHistory: addApiHistory,
    clearApiHistory: clearApiHistory,
    restoreApiRequest: restoreApiRequest,
    renderApiHistory: renderApiHistory
  };

  // ── Init ──────────────────────────────
  loadStats();
  renderApiHistory();

})();
