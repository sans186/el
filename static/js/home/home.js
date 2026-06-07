/* ========================================
   404 Has Found — Home Page Init
   初始化入口（各模块已拆分到 core/ 和 modules/ 中）
   ======================================== */

// ─── Render: Profile ──────────────────────────────
function renderProfile() {
  // 从 API 获取真实积分变动记录
  var creditList = document.getElementById('creditTimeline') || document.getElementById('creditTimeline2');
  if (creditList) {
    creditList.innerHTML = '<div class="log-item" style="justify-content:center;color:#999;">加载中...</div>';
    var profileUid = (window.profileUserId) || (typeof MAuth !== 'undefined' && MAuth.user && MAuth.user.uid);
    if (profileUid) {
      fetch('/user/' + profileUid + '/credit-log?limit=30', { credentials: 'same-origin' })
        .then(function(resp) { return resp.json(); })
        .then(function(data) {
          if (data.code === 0 && data.data && data.data.length > 0) {
            creditList.innerHTML = data.data.map(function(log) {
              var type = log.points >= 0 ? 'plus' : 'minus';
              var prefix = log.points >= 0 ? '+' : '';
              var timeStr = log.created_at ? log.created_at.replace('T', ' ').substring(0, 16) : '';
              return '<div class="log-item">' +
                '<div class="log-dot ' + type + '">' + (type === 'plus' ? '+' : '-') + '</div>' +
                '<div class="log-info">' +
                  '<div class="log-title">' + log.title + '</div>' +
                  '<div class="log-time">' + timeStr + '</div>' +
                '</div>' +
                '<div class="log-pts ' + type + '">' + prefix + log.points + '</div>' +
              '</div>';
            }).join('');
          } else {
            creditList.innerHTML = '<div class="log-item" style="justify-content:center;color:#999;">暂无积分记录</div>';
          }
        })
        .catch(function() {
          creditList.innerHTML = '<div class="log-item" style="justify-content:center;color:#999;">加载失败</div>';
        });
    }
  }

  // 勋章墙：根据积分生成真实勋章
  var medalScroll = document.getElementById('medalScroll') || document.getElementById('medalScroll2');
  if (medalScroll) {
    var profileUid = (window.profileUserId) || (typeof MAuth !== 'undefined' && MAuth.user && MAuth.user.uid);
    if (profileUid) {
      fetch('/user/' + profileUid + '/credit-log?limit=1', { credentials: 'same-origin' })
        .then(function() {
          // 勋章从 profile 页面的 credit_score 数据中推断
          var scoreEl = document.getElementById('profileCreditScore');
          var score = scoreEl ? parseInt(scoreEl.textContent) || 0 : 0;
          var medals = [];
          if (score >= 100) medals.push({ name: '诚信铜章', desc: '累计积分 100', earned: true, icon: '🥉' });
          if (score >= 500) medals.push({ name: '诚信银章', desc: '累计积分 500', earned: true, icon: '🥈' });
          if (score >= 1000) medals.push({ name: '诚信金章', desc: '累计积分 1000', earned: true, icon: '🥇' });
          if (score >= 2000) medals.push({ name: '诚信钻章', desc: '累计积分 2000', earned: true, icon: '💎' });
          if (score < 100) medals.push({ name: '诚信铜章', desc: '累计积分 100', earned: false, icon: '🥉' });

          if (medals.length > 0) {
            medalScroll.innerHTML = medals.map(function(medal) {
              return '<div class="medal-item ' + (medal.earned ? 'earned' : '') + '">' +
                '<div class="medal-item-icon">' + medal.icon + '</div>' +
                '<div class="medal-item-name">' + medal.name + '</div>' +
                '<div class="medal-item-desc">' + medal.desc + '</div>' +
              '</div>';
            }).join('');
          } else {
            medalScroll.innerHTML = '<div class="medal-item"><div class="medal-item-desc">暂无勋章</div></div>';
          }
        });
    }
  }
}

// ─── Init ─────────────────────────────────────────
document.addEventListener('DOMContentLoaded', function() {
  if (document.getElementById('screen-home') ||
      document.getElementById('screen-lost') ||
      document.getElementById('screen-camera') ||
      document.getElementById('screen-market') ||
      document.getElementById('screen-profile')) {
    bindHomeEvents();
  }
});

// 页面离开时关闭摄像头
window.addEventListener('beforeunload', function() {
  if (typeof camState !== 'undefined' && camState.stream) {
    camState.stream.getTracks().forEach(function(track) { track.stop(); });
    camState.stream = null;
  }
});
