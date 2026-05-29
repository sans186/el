/* ========================================
   404 Has Found — Home Page Event Bindings
   绑定失物列表、相机、搜索、筛选等事件
   依赖: base.js ($$, showToast, Store, getItemImage, tagHTML),
         camera.js (handleCamClick, exitCamera, capturePhoto, retakePhoto, handlePubClick),
         home-render.js (renderLostList, renderMarket)
   ======================================== */

// 标记是否已经绑定过camera相关事件
var cameraEventsBound = false;

function bindHomeEvents() {
  // ─── Lost Tabs ──────────────────────────────────
  var lostTabs = document.getElementById('lostTabs');
  if (lostTabs) {
    $$('#lostTabs .lost-tab').forEach(function(t) {
      t.classList.toggle('active', t.dataset.lostTab === currentLostTab);
    });

    lostTabs.addEventListener('click', function(e) {
      var tab = e.target.closest('.lost-tab');
      if (!tab) return;
      $$('#lostTabs .lost-tab').forEach(function(t) { t.classList.remove('active'); });
      tab.classList.add('active');
      currentLostTab = tab.dataset.lostTab;
      $$('#lostChips .chip').forEach(function(c) { c.classList.remove('active'); });
      var allChip = document.querySelector('#lostChips .chip[data-filter="all"]');
      if (allChip) allChip.classList.add('active');
      $$('#lostStatusChips .chip-sm').forEach(function(c) { c.classList.remove('active'); });
      var allStatus = document.querySelector('#lostStatusChips .chip-sm[data-status="all"]');
      if (allStatus) allStatus.classList.add('active');
      renderLostList({ cat: 'all', status: 'all' });
    });
  }

  // ─── Lost Category Chips ────────────────────────
  var lostChips = document.getElementById('lostChips');
  if (lostChips) {
    lostChips.addEventListener('click', function(e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      $$('#lostChips .chip').forEach(function(c) { c.classList.remove('active'); });
      chip.classList.add('active');
      var statusActive = document.querySelector('#lostStatusChips .chip-sm.active');
      renderLostList({ cat: chip.dataset.filter, status: statusActive ? statusActive.dataset.status : 'all' });
    });
  }

  // ─── Lost Status Chips ──────────────────────────
  var lostStatusChips = document.getElementById('lostStatusChips');
  if (lostStatusChips) {
    lostStatusChips.addEventListener('click', function(e) {
      var chip = e.target.closest('.chip-sm');
      if (!chip) return;
      $$('#lostStatusChips .chip-sm').forEach(function(c) { c.classList.remove('active'); });
      chip.classList.add('active');
      var catActive = document.querySelector('#lostChips .chip.active');
      renderLostList({ cat: catActive ? catActive.dataset.filter : 'all', status: chip.dataset.status });
    });
  }

  // ─── Market Filter Chips ────────────────────────
  var marketChips = document.getElementById('marketChips');
  if (marketChips) {
    marketChips.addEventListener('click', function(e) {
      var chip = e.target.closest('.chip');
      if (!chip) return;
      $$('#marketChips .chip').forEach(function(c) { c.classList.remove('active'); });
      chip.classList.add('active');
      renderMarket({ cat: chip.dataset.filter });
    });
  }

  // ─── Market Search ──────────────────────────────
  var marketSearch = document.getElementById('marketSearch');
  if (marketSearch) {
    marketSearch.addEventListener('input', function(e) {
      var q = e.target.value.toLowerCase();
      var activeChip = document.querySelector('#marketChips .chip.active');
      var cat = activeChip ? activeChip.dataset.filter : 'all';
      var items = Store.secondhandItems.slice();
      var catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
      if (cat !== 'all') items = items.filter(function(i) { return i.category === (catMap[cat] || cat); });
      if (q) items = items.filter(function(i) { return i.title.toLowerCase().includes(q); });
      var grid = document.getElementById('marketGrid');
      if (grid) {
        grid.innerHTML = items.map(function(item) {
          return '<div class="market-card" onclick="showToast(\'已联系 ' + (item.isTrusted ? '诚信用户' : '卖家') + '\')">' +
            '<div class="market-card-img">' + getItemImage(item) + '</div>' +
            '<div class="market-card-body">' +
              '<div style="font-size:13px;font-weight:700;">' + item.title + '</div>' +
              '<div class="market-price">¥' + item.price + '</div>' +
              '<div class="market-meta">' + item.condition + ' ' + (item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : '') + '</div>' +
            '</div>' +
          '</div>';
        }).join('');
      }
    });
  }

  // ─── Home Search ────────────────────────────────
  var homeSearch = document.getElementById('homeSearch');
  if (homeSearch) {
    homeSearch.addEventListener('keydown', function(e) {
      if (e.key === 'Enter') {
        location.href = '/lost/page';
        var q = e.target.value.toLowerCase();
        if (q) {
          setTimeout(function() {
            var items = Store.lostItems.filter(function(i) {
              return i.title.toLowerCase().includes(q) || i.place.includes(q) || i.category.includes(q);
            });
            var feed = document.getElementById('lostFeedList');
            if (feed) {
              feed.innerHTML = items.map(function(item) {
                return '<div class="feed-card" onclick="Router.goTo(\'detail\',{id:' + item.id + '})">' +
                  '<div class="feed-card-img" style="width:110px;height:110px;">' + getItemImage(item) + '</div>' +
                  '<div class="feed-card-body">' +
                    '<div class="feed-card-title">' + item.title + '</div>' +
                    '<div class="feed-card-meta">📍 ' + item.place + ' · 🕐 ' + item.time + '</div>' +
                    '<div class="feed-card-footer">' + tagHTML(item.status) + '</div>' +
                  '</div>' +
                '</div>';
              }).join('');
              var empty = document.getElementById('lostEmpty');
              if (empty) empty.style.display = items.length === 0 ? 'block' : 'none';
            }
          }, 100);
        }
      }
    });
  }

  // ─── Camera Events (bind once) ──────────────────
  if (!cameraEventsBound) {
    var cameraZone = document.getElementById('cameraZone');
    if (cameraZone) {
      cameraZone.addEventListener('click', function(e) {
        if (e.target.id === 'captureBtn' || e.target.id === 'exitCameraBtn' || e.target.tagName === 'CANVAS') return;
        handleCamClick();
      });
    }

    var exitCameraBtn = document.getElementById('exitCameraBtn');
    if (exitCameraBtn) {
      exitCameraBtn.addEventListener('click', function(e) {
        e.stopPropagation();
        exitCamera();
      });
    }

    var captureBtn = document.getElementById('captureBtn');
    if (captureBtn) {
      captureBtn.addEventListener('click', function(e) {
        e.stopPropagation();
        capturePhoto();
      });
    }

    var canvas = document.getElementById('cameraCanvas');
    if (canvas) {
      canvas.addEventListener('click', function() {
        if (camState.step === 1) {
          retakePhoto();
        }
      });
    }

    var pubBtn = document.getElementById('pubBtn');
    if (pubBtn) {
      pubBtn.addEventListener('click', handlePubClick);
    }

    cameraEventsBound = true;
  }

  // ─── Mode Selection ─────────────────────────────
  document.addEventListener('click', function(e) {
    var modeCard = e.target.closest('.mode-card');
    if (!modeCard) return;
    $$('.mode-card').forEach(function(m) { m.classList.remove('selected'); });
    modeCard.classList.add('selected');
    camState.mode = modeCard.dataset.mode;
  });
}