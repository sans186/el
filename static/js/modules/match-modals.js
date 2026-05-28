/* ========================================
   404 Has Found — Match & Action Modals
   匹配列表弹窗、处理方式选择弹窗、匹配检查
   依赖: base.js (showToast, closeModal), core/utils.js (escHtml),
         core/api.js (apiMatchDecision, apiPendingMatches)
   ======================================== */

// ─── 匹配弹窗状态 ────────────────────────────────
var _matchState = {
  foundId: null,
  matches: [],
  remaining: 0
};

// ─── 显示匹配列表弹窗 ────────────────────────────
function showMatchModal(matches, foundId) {
  _matchState.foundId = foundId;
  _matchState.matches = matches;
  _matchState.remaining = matches.length;

  var cardsHtml = matches.map(function(m) {
    var matchId = m.lost_id || m.found_id;
    var desc = (m.description || '').substring(0, 50);
    var scorePercent = Math.round((m.similarity_score || m.score || 0) * 100);
    var location = m.last_seen_location || m.found_location || '未知';
    var time = m.last_seen_time || m.found_time || '未知';
    var username = m.username || '匿名用户';

    return '<div class="match-card" data-match-id="' + matchId + '" style="' +
      'background:#fff;border:1px solid #e5e7eb;border-radius:14px;padding:14px;margin-bottom:10px;' +
      'transition:all 0.3s;position:relative;' +
    '">' +
      '<div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px;">' +
        '<div style="flex:1;min-width:0;">' +
          '<div style="font-weight:700;font-size:15px;color:#1a1a1a;margin-bottom:4px;' +
            'overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">' + escHtml(desc) + '</div>' +
          '<div style="font-size:12px;color:#999;display:flex;flex-wrap:wrap;gap:8px;">' +
            '<span>👤 ' + escHtml(username) + '</span>' +
            '<span>📍 ' + escHtml(location) + '</span>' +
            '<span>🕐 ' + escHtml(time) + '</span>' +
          '</div>' +
        '</div>' +
        '<span style="font-size:13px;font-weight:700;color:#E8734A;background:#FFF5F0;' +
          'padding:4px 10px;border-radius:12px;flex-shrink:0;margin-left:8px;">' + scorePercent + '%</span>' +
      '</div>' +
      '<div style="display:flex;gap:8px;">' +
        '<button class="match-btn-confirm" data-match-id="' + matchId + '" ' +
          'style="flex:1;padding:10px;background:#E8734A;color:#fff;border:none;border-radius:10px;' +
          'font-size:14px;font-weight:700;cursor:pointer;">就是这件 ✓</button>' +
        '<button class="match-btn-dismiss" data-match-id="' + matchId + '" ' +
          'style="flex:1;padding:10px;background:#f5f5f5;color:#666;border:none;border-radius:10px;' +
          'font-size:14px;font-weight:600;cursor:pointer;">不是这件</button>' +
      '</div>' +
    '</div>';
  }).join('');

  var modalBody = document.getElementById('modalBody');
  var modalFoot = document.getElementById('modalFoot');
  var modalMask = document.getElementById('modalMask');

  if (modalBody) {
    modalBody.innerHTML =
      '<div style="text-align:center;margin-bottom:16px;">' +
        '<div style="width:56px;height:56px;background:linear-gradient(135deg,#FFF0EB,#FFE0D5);border-radius:50%;' +
          'display:flex;align-items:center;justify-content:center;margin:0 auto 8px;">' +
          '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#E8734A" stroke-width="2">' +
            '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>' +
          '</svg>' +
        '</div>' +
        '<h2 style="font-size:18px;font-weight:700;color:#1a1a1a;margin:0 0 4px;">以下失物可能是您捡到的物品吗？</h2>' +
        '<p style="font-size:13px;color:#999;margin:0;">找到 <b style="color:#E8734A">' + matches.length + '</b> 个可能的匹配，请逐一确认</p>' +
      '</div>' +
      '<div style="max-height:55vh;overflow-y:auto;padding-right:2px;" id="matchCardList">' + cardsHtml + '</div>';
  }

  if (modalFoot) {
    modalFoot.innerHTML = '';
  }

  if (modalBody) {
    modalBody.addEventListener('click', function(e) {
      var confirmBtn = e.target.closest('.match-btn-confirm');
      var dismissBtn = e.target.closest('.match-btn-dismiss');

      if (confirmBtn) {
        var mId = parseInt(confirmBtn.getAttribute('data-match-id'));
        handleMatchConfirm(foundId, mId, confirmBtn);
      }

      if (dismissBtn) {
        var card = dismissBtn.closest('.match-card');
        if (card) {
          dismissMatchCard(card);
        }
      }
    });
  }

  if (modalMask) {
    modalMask.classList.add('show');
  }
}

// ─── 确认匹配 ────────────────────────────────────
async function handleMatchConfirm(foundId, matchId, btnEl) {
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = '处理中...';
  }

  try {
    var data = await apiMatchDecision('confirm', 'found', foundId, matchId);

    if (!data.success) {
      throw new Error(data.message || '操作失败');
    }

    showToast('已关联成功，等待失主确认');
    closeModal();

  } catch (error) {
    console.error('匹配确认失败:', error);
    showToast('操作失败：' + error.message, 'error');
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.textContent = '就是这件 ✓';
    }
  }
}

// ─── 否决匹配卡片 ────────────────────────────────
function dismissMatchCard(cardEl) {
  cardEl.style.opacity = '0';
  cardEl.style.transform = 'translateX(-20px)';
  cardEl.style.maxHeight = '0';
  cardEl.style.marginBottom = '0';
  cardEl.style.padding = '0';
  cardEl.style.border = 'none';
  cardEl.style.overflow = 'hidden';

  setTimeout(function() {
    if (cardEl.parentNode) {
      cardEl.parentNode.removeChild(cardEl);
    }

    _matchState.remaining--;

    var remainingCards = document.querySelectorAll('.match-card');
    if (remainingCards.length === 0) {
      closeModal();
      var hasLocation = window._publishResult ? window._publishResult.hasLocation : false;
      showActionModal(hasLocation);
    }
  }, 300);
}

// ─── 显示处理方式选择弹窗 ────────────────────────
function showActionModal(hasLocation) {
  var modalBody = document.getElementById('modalBody');
  var modalFoot = document.getElementById('modalFoot');
  var modalMask = document.getElementById('modalMask');

  if (modalBody) {
    modalBody.innerHTML =
      '<div style="text-align:center;margin-bottom:20px;">' +
        '<div style="width:56px;height:56px;background:linear-gradient(135deg,#ECFDF5,#D1FAE5);border-radius:50%;' +
          'display:flex;align-items:center;justify-content:center;margin:0 auto 8px;">' +
          '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#059669" stroke-width="2">' +
            '<path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/>' +
          '</svg>' +
        '</div>' +
        '<h2 style="font-size:18px;font-weight:700;color:#1a1a1a;margin:0 0 4px;">请选择处理方式</h2>' +
        '<p style="font-size:13px;color:#999;margin:0;">物品已入库，接下来您打算如何处理？</p>' +
      '</div>' +
      '<div style="display:flex;flex-direction:column;gap:10px;">' +
        '<button onclick="handleActionTakeToStation(' + (hasLocation ? 'true' : 'false') + ')" ' +
          'style="width:100%;padding:14px;background:#E8734A;color:#fff;border:none;border-radius:14px;' +
          'font-size:16px;font-weight:700;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:8px;">' +
          '📍 送去附近招领点</button>' +
        '<button onclick="handleActionKeepInPlace()" ' +
          'style="width:100%;padding:14px;background:#f5f5f5;color:#333;border:none;border-radius:14px;' +
          'font-size:16px;font-weight:700;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:8px;">' +
          '📌 留在原地</button>' +
      '</div>';
  }

  if (modalFoot) {
    modalFoot.innerHTML = '';
  }

  if (modalMask) {
    modalMask.classList.add('show');
  }
}

// ─── 处理方式：送去招领点 ────────────────────────
function handleActionTakeToStation(hasLocation) {
  closeModal();
  if (hasLocation) {
    window.location.href = '/find/navigate';
  } else {
    showToast('请允许浏览器获取位置后重试', 'error');
  }
}

// ─── 处理方式：留在原地 ──────────────────────────
function handleActionKeepInPlace() {
  closeModal();
  showToast('物品信息已记录，感谢您的善举！');
}

// ─── 检查传统表单流程的待处理匹配 ────────────────
async function checkPendingMatches() {
  try {
    var data = await apiPendingMatches();

    if (data.success && data.matches && data.matches.length > 0) {
      setTimeout(function() {
        showMatchModal(data.matches, data.source_id);
      }, 500);
    }
  } catch (e) {
    console.error('检查待处理匹配失败:', e);
  }
}