/* ========================================
   404 Has Found — Feedback Module
   反馈表单：显示、提交、关闭
   依赖: base.js (MAuth, Router, showToast), core/api.js (apiSubmitFeedback)
   ======================================== */

var fbCurrentType = 'bug';
var settingsEventsBound = false;

// ─── Bind Settings Events ────────────────────────
function bindSettingsEvents() {
  if (settingsEventsBound) return;
  settingsEventsBound = true;

  var fbTypeRow = document.getElementById('fbTypeRow');
  if (fbTypeRow) {
    fbTypeRow.addEventListener('click', function(e) {
      var btn = e.target.closest('.fb-type-btn');
      if (!btn) return;
      $$('.fb-type-btn').forEach(function(b) { b.classList.remove('active'); });
      btn.classList.add('active');
      fbCurrentType = btn.dataset.fbType;
    });
  }
}

// ─── Show Feedback Form ──────────────────────────
function showFeedbackForm() {
  var fbTitle = document.getElementById('fbTitle');
  var fbContent = document.getElementById('fbContent');
  if (fbTitle) fbTitle.value = '';
  if (fbContent) fbContent.value = '';

  $$('.fb-type-btn').forEach(function(b) { b.classList.remove('active'); });
  var defaultTypeBtn = document.querySelector('.fb-type-btn[data-fb-type="bug"]');
  if (defaultTypeBtn) defaultTypeBtn.classList.add('active');
  fbCurrentType = 'bug';

  var formCard = document.getElementById('feedbackFormCard');
  if (formCard) formCard.style.display = 'block';

  setTimeout(function() {
    if (formCard) formCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, 100);
}

// ─── Close Feedback Form ─────────────────────────
function closeFeedbackForm() {
  var formCard = document.getElementById('feedbackFormCard');
  if (formCard) formCard.style.display = 'none';
}

// ─── Submit Feedback ─────────────────────────────
async function submitFeedback() {
  if (!MAuth.isLoggedIn) {
    showToast('请先登录', 'error');
    Router.navigate('login');
    return;
  }

  var fbTitle = document.getElementById('fbTitle');
  var fbContent = document.getElementById('fbContent');
  var submitBtn = document.getElementById('fbSubmitBtn');

  var title = fbTitle ? (fbTitle.value || '').trim() : '';
  var content = fbContent ? (fbContent.value || '').trim() : '';

  if (!title) {
    showToast('请输入反馈标题');
    return;
  }
  if (!content) {
    showToast('请输入反馈内容');
    return;
  }

  if (submitBtn) {
    submitBtn.disabled = true;
    submitBtn.textContent = '提交中...';
  }

  try {
    var data = await apiSubmitFeedback(title, content, fbCurrentType);

    if (!data.success) {
      throw new Error(data.message || '提交失败');
    }

    showToast('反馈提交成功，感谢你的反馈！');

    if (fbTitle) fbTitle.value = '';
    if (fbContent) fbContent.value = '';
    closeFeedbackForm();

  } catch (error) {
    console.error('提交反馈失败:', error);
    showToast('提交失败：' + error.message);
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = '提交反馈';
    }
  }
}