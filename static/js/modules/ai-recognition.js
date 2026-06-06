/* ========================================
   404 Has Found — AI Recognition Module
   AI 识别照片、展示结果、创建发布表单
   依赖: base.js (showToast), core/utils.js (base64ToBlob),
         camera.js (camState, updateSteps), core/api.js (apiAnalyzeImage)
   ======================================== */

// ─── AI 识别照片（调用后端真实API）───────────────
async function analyzePhotosWithAI() {
  if (camState.photos.length === 0) {
    showToast('请先拍摄照片', 'error');
    return;
  }

  var aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');
  if (aiAnalyzeBtn) {
    aiAnalyzeBtn.disabled = true;
    aiAnalyzeBtn.textContent = 'AI 识别中...';
  }
  showToast('AI正在识别中...');

  try {
    var data = await apiAnalyzeImage(camState.photos);

    if (!data.success) {
      throw new Error(data.detail || 'AI识别失败');
    }

    camState.aiResult = data.result;
    showAIResult(data.result);
    showToast('AI识别完成！');
  } catch (error) {
    console.error('AI识别失败:', error);
    showToast('AI识别失败：' + error.message, 'error');
  } finally {
    if (aiAnalyzeBtn) {
      aiAnalyzeBtn.disabled = false;
      aiAnalyzeBtn.textContent = 'AI 智能识别';
    }
  }
}

// ─── 显示AI识别结果 ──────────────────────────────
function showAIResult(data) {
  var aiBadge = document.getElementById('aiBadge');
  var pubForm = document.getElementById('pubForm');

  if (!data || !data.category) {
    showToast('AI识别结果不完整，请重试', 'error');
    return;
  }

  if (aiBadge) {
    var colorsText = Array.isArray(data.colors) ? data.colors.join('、') : (data.colors || '');
    aiBadge.innerHTML =
      '<span class="ai-dot"></span>' +
      '<span>AI 已识别：' + (data.category || '') + ' · ' + colorsText + '</span>';
    aiBadge.style.display = 'flex';
  }

  createOrUpdatePublishForm(data);

  camState.step = 1;
  updateSteps();

  var pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = '发 布';
    pubBtn.disabled = false;
  }

  // AI 识别成功后，添加"导航去附近的寄存点"按钮
  addNavigationButton();
}

// ─── 添加"导航去附近的寄存点"按钮 ──────────────────
function addNavigationButton() {
  // 去重：避免多次识别重复添加按钮
  if (document.getElementById('navToStationBtn')) return;

  var pubActions = document.getElementById('pubActions');
  var pubBtn = document.getElementById('pubBtn');
  if (!pubActions || !pubBtn) return;

  var navBtn = document.createElement('button');
  navBtn.id = 'navToStationBtn';
  navBtn.textContent = '🗺️ 导航去附近的寄存点';
  navBtn.className = 'btn-nav-station';
  navBtn.setAttribute('type', 'button');
  navBtn.style.cssText =
    'display:block;width:100%;padding:14px 10px;margin-bottom:10px;' +
    'background:linear-gradient(135deg,#4A90D9,#357ABD);' +
    'color:#fff;border:none;border-radius:12px;font-size:16px;font-weight:600;' +
    'cursor:pointer;transition:opacity 0.2s;box-shadow:0 2px 8px rgba(74,144,217,0.3);';

  navBtn.addEventListener('mouseenter', function() {
    this.style.opacity = '0.9';
  });
  navBtn.addEventListener('mouseleave', function() {
    this.style.opacity = '1';
  });
  navBtn.addEventListener('click', function() {
    window.location.href = '/find/navigate';
  });

  // 在"发布"按钮之前插入
  pubActions.insertBefore(navBtn, pubBtn);
}

// ─── 移除"导航去附近的寄存点"按钮（供外部调用）──────
function removeNavigationButton() {
  var navBtn = document.getElementById('navToStationBtn');
  if (navBtn) {
    navBtn.parentNode.removeChild(navBtn);
  }
}

// ─── 创建或更新发布表单 ──────────────────────────
function createOrUpdatePublishForm(aiData) {
  var pubForm = document.getElementById('pubForm');
  if (!pubForm) return;

  var category = aiData.category || '';
  var colors = aiData.colors ? (Array.isArray(aiData.colors) ? aiData.colors.join('、') : aiData.colors) : '';
  var brand = aiData.brand_or_text || '';
  var material = aiData.material || '';
  var size = aiData.size_estimate || '';
  var details = aiData.unique_details || '';
  var condition = aiData.condition || '';

  pubForm.innerHTML =
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">物品类别</label>' +
      '<input type="text" id="itemCategory" value="' + escHtml(category) + '" ' +
             'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">颜色</label>' +
      '<input type="text" id="itemColors" value="' + escHtml(colors) + '" ' +
             'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">品牌/文字</label>' +
      '<input type="text" id="itemBrand" value="' + escHtml(brand) + '" ' +
             'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">材质</label>' +
      '<input type="text" id="itemMaterial" value="' + escHtml(material) + '" ' +
             'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">尺寸估计</label>' +
      '<input type="text" id="itemSize" value="' + escHtml(size) + '" ' +
             'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">独特特征</label>' +
      '<textarea id="itemDetails" rows="2" ' +
                'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; resize: vertical;">' + escHtml(details) + '</textarea>' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">成色</label>' +
      '<select id="itemCondition" style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
        '<option value="全新"' + (condition === '全新' ? ' selected' : '') + '>全新</option>' +
        '<option value="轻度使用"' + (condition === '轻度使用' ? ' selected' : '') + '>轻度使用</option>' +
        '<option value="明显磨损"' + (condition === '明显磨损' ? ' selected' : '') + '>明显磨损</option>' +
        '<option value="破损"' + (condition === '破损' ? ' selected' : '') + '>破损</option>' +
      '</select>' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">发现地点</label>' +
      '<input type="text" id="foundPlace" placeholder="请输入发现地点" ' +
             'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">' +
    '</div>' +
    '<div style="margin-bottom: 12px;">' +
      '<label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">备注说明</label>' +
      '<textarea id="itemNote" rows="2" placeholder="其他补充说明..." ' +
                'style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; resize: vertical;"></textarea>' +
    '</div>';

  pubForm.style.display = 'block';
}