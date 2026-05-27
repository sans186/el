/* ========================================
   404 Has Found — Home Page Logic
   渲染 · 交互 · 事件绑定
   ======================================== */

// ─── Render: Home ─────────────────────────────────
function renderHome() {
  // ─── 检查 localStorage 中是否有新发布的寻物启事 ───
  // publish_lost.html 发布成功后会将新物品存入 localStorage.newLostItem
  // 主页加载时读取该数据，插入到列表最顶部，其余物品下移
  try {
    const stored = localStorage.getItem('newLostItem');
    if (stored) {
      const newItem = JSON.parse(stored);
      const categoryIconMap = {
        '证件': '🪪', '数码': '🎧', '书籍': '📚',
        '服饰': '👕', '生活用品': '🧴', '运动器材': '🏀',
        '其他': '📦'
      };
      newItem.icon = categoryIconMap[newItem.category] || '📦';
      Store.lostItems.unshift(newItem);
      localStorage.removeItem('newLostItem');
      console.log('[主页] 检测到新寻物启事，已插入列表顶部:', newItem.title);
    }
  } catch (e) {
    console.warn('[主页] 读取新物品缓存失败:', e);
  }

  // Render home feed
  const homeFeedList = document.getElementById('homeFeedList');
  if (homeFeedList) {
    homeFeedList.innerHTML = Store.lostItems.slice(0, 3).map(item => `
      <div class="feed-card" onclick="Router.goTo('detail',{id:${item.id}})">
        <div class="feed-card-img">${getItemImage(item)}</div>
        <div class="feed-card-body">
          <div class="feed-card-title">${item.title}</div>
          <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
          <div class="feed-card-footer">${tagHTML(item.status)}</div>
        </div>
      </div>
    `).join('');
  }

  // Render market preview
  const homeMarketList = document.getElementById('homeMarketList');
  if (homeMarketList) {
    homeMarketList.innerHTML = Store.secondhandItems.slice(0, 2).map(item => `
      <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
        <div class="market-card-img">${getItemImage(item)}</div>
        <div class="market-card-body">
          <div style="font-size:13px;font-weight:700;">${item.title}</div>
          <div class="market-price">¥${item.price}</div>
          <div class="market-meta">${item.condition} ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}</div>
        </div>
      </div>
    `).join('');
  }

  // 检查传统表单流程中暂存的匹配结果
  if (typeof checkPendingMatches === 'function') {
    checkPendingMatches();
  }
}

// ─── Render: Lost List (Split: 招领 + 寻物) ────────
// 默认标签：优先显示有数据的列表
let currentLostTab = (function() {
  try {
    var stored = localStorage.getItem('seekingItems');
    if (stored && JSON.parse(stored).length > 0) return 'seeking';
  } catch(e) {}
  return 'found';
})();

// ─── Camera State ─────────────────────────────────
const camState = { 
  step: 0, 
  mode: 'safe', 
  stream: null,
  photos: [], // 存储多张照片的base64数据
  aiResult: null // 存储AI识别结果
};

// 标记是否已经绑定过camera相关事件
let cameraEventsBound = false;

function renderLostList(filters = {}) {
  const cat = filters.cat || 'all';
  const status = filters.status || 'all';

  let items = currentLostTab === 'found' ? [...Store.lostItems] : [...Store.seekingItems];

  // 按发布时间倒序排列（最新在最前面）
  items.sort(function(a, b) {
    var ta = a.publishedAt || '';
    var tb = b.publishedAt || '';
    if (ta > tb) return -1;
    if (ta < tb) return 1;
    return 0;
  });

  // Filter by category
  if (cat !== 'all') {
    const catMap = { cert: '证件', digital: '数码', book: '书籍', daily: '生活用品', other: '其他' };
    items = items.filter(i => i.category === (catMap[cat] || cat));
  }

  // Filter by status
  if (status !== 'all') {
    items = items.filter(i => i.status === status);
  }

  const lostFeedList = document.getElementById('lostFeedList');
  if (lostFeedList) {
    lostFeedList.innerHTML = items.map(item => {
      // 有图片显示图片，无图片显示默认图标
      var imgHtml = item.coverImage
        ? '<img src="' + item.coverImage + '" alt="' + item.title + '" style="width:100%;height:100%;object-fit:cover;border-radius:10px;">'
        : getItemImage(item);
      return '<div class="feed-card" onclick="Router.goTo(\'detail\',{id:' + item.id + '})">' +
        '<div class="feed-card-img">' + imgHtml + '</div>' +
        '<div class="feed-card-body">' +
          '<div class="feed-card-title">' + item.title + '</div>' +
          '<div class="feed-card-meta">📍 ' + item.place + ' · 🕐 ' + item.time + '</div>' +
          '<div class="feed-card-footer">' + tagHTML(item.status) + '</div>' +
        '</div>' +
      '</div>';
    }).join('');

    const empty = document.getElementById('lostEmpty');
    if (empty) empty.style.display = items.length === 0 ? 'block' : 'none';
  }
}

// ─── Render: Camera ───────────────────────────────
function renderCamera() {
  // 每次进入拍照页面时，确保UI状态与数据状态一致
  updateCamUI();
}

function updateCamUI() {
  const steps = $$('.cam-step');
  steps.forEach((s, i) => {
    s.classList.toggle('active', i === camState.step);
    s.classList.toggle('done', i < camState.step);
  });
  
  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    // 如果有照片，显示"发布"并启用按钮；否则显示"拍照"并禁用
    if (camState.photos.length > 0) {
      pubBtn.textContent = '发 布';
      pubBtn.disabled = false;
    } else {
      pubBtn.textContent = '拍 照';
      pubBtn.disabled = true;
    }
  }
}

function updateSteps() {
  const steps = $$('.cam-step');
  steps.forEach((s, i) => {
    s.classList.toggle('active', i === camState.step);
    s.classList.toggle('done', i < camState.step);
  });
}

function handleCamClick() {
  // 最多3张照片
  if (camState.photos.length >= 3) {
    showToast('已达到3张上限，请先删除照片再拍摄');
    return;
  }
  // ✅ 任何时候点击相机区域都可以重新开启摄像头（无论是否有照片、是否已AI识别）
  if (!camState.stream) {
    // 摄像头未开启，开启摄像头
    initCamera();
  } else {
    // 摄像头已开启但未拍照，提示用户点击拍照按钮
    showToast('请点击下方的拍照按钮');
  }
}

function handlePubClick() {
  // 如果已有照片和AI结果 → 执行发布
  if (camState.photos.length > 0 && camState.aiResult) {
    publishFoundItem();
  } else if (camState.photos.length > 0) {
    // 有照片但还没AI识别 → 提示先识别
    showToast('请先点击"AI 智能识别"按钮');
  } else {
    // 没有照片 → 开启摄像头
    handleCamClick();
  }
}

function resetCameraPage() {
  // 关闭摄像头流
  if (camState.stream) {
    camState.stream.getTracks().forEach(track => track.stop());
    camState.stream = null;
  }
  
  // 清空所有状态
  camState.photos = [];
  camState.aiResult = null;
  camState.step = 0;
  
  // 重置UI元素
  const video = document.getElementById('cameraVideo');
  const canvas = document.getElementById('cameraCanvas');
  const captureBtn = document.getElementById('captureBtn');
  const exitCameraBtn = document.getElementById('exitCameraBtn');
  const cameraFrame = document.getElementById('cameraFrame');
  const aiBadge = document.getElementById('aiBadge');
  const pubForm = document.getElementById('pubForm');
  const photoGallery = document.getElementById('photoGallery');
  const aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');
  
  if (video) video.style.display = 'none';
  if (canvas) canvas.style.display = 'none';
  if (captureBtn) captureBtn.style.display = 'none';
  if (exitCameraBtn) exitCameraBtn.style.display = 'none';
  if (cameraFrame) cameraFrame.style.display = 'block';
  if (aiBadge) aiBadge.style.display = 'none';
  if (pubForm) {
    pubForm.style.display = 'none';
    pubForm.innerHTML = ''; // 清空表单内容
  }
  if (photoGallery) photoGallery.style.display = 'none';
  if (aiAnalyzeBtn) aiAnalyzeBtn.style.display = 'none';
  
  // 更新步骤指示器
  updateSteps();
  
  // 更新按钮文本
  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = '拍 照';
    pubBtn.disabled = true;
  }
  
  console.log('拍照页面已重置到初始状态');
}

// 初始化摄像头
async function initCamera() {
  const video = document.getElementById('cameraVideo');
  const cameraFrame = document.getElementById('cameraFrame');
  const captureBtn = document.getElementById('captureBtn');
  const exitCameraBtn = document.getElementById('exitCameraBtn');
  
  if (!video) return;
  
  try {
    // 请求摄像头权限
    const stream = await navigator.mediaDevices.getUserMedia({ 
      video: { 
        facingMode: 'environment', // 后置摄像头(移动端)
        width: { ideal: 1280 },
        height: { ideal: 720 }
      } 
    });
    
    camState.stream = stream;
    video.srcObject = stream;
    video.style.display = 'block';
    cameraFrame.style.display = 'none';
    captureBtn.style.display = 'flex';
    exitCameraBtn.style.display = 'flex'; // 显示退出按钮
    
    showToast('摄像头已开启');
  } catch (err) {
    console.error('摄像头访问失败:', err);
    showToast('无法访问摄像头，请检查权限设置', 'error');
  }
}

// 退出摄像头功能
function exitCamera() {
  const video = document.getElementById('cameraVideo');
  const cameraFrame = document.getElementById('cameraFrame');
  const captureBtn = document.getElementById('captureBtn');
  const exitCameraBtn = document.getElementById('exitCameraBtn');
  const canvas = document.getElementById('cameraCanvas');
  
  // 关闭摄像头流
  if (camState.stream) {
    camState.stream.getTracks().forEach(track => track.stop());
    camState.stream = null;
  }
  
  // 只重置摄像头相关显示状态，不影响照片栏和AI结果
  if (video) video.style.display = 'none';
  if (canvas) canvas.style.display = 'none';
  if (captureBtn) captureBtn.style.display = 'none';
  if (exitCameraBtn) exitCameraBtn.style.display = 'none';
  if (cameraFrame) cameraFrame.style.display = 'block';
  
  // ✅ 完全保留：照片数组、AI结果、表单、按钮等所有其他元素状态不变
  
  showToast('摄像头已关闭，可点击相机区域重新开启');
}

// 拍照功能
function capturePhoto() {
  const video = document.getElementById('cameraVideo');
  const canvas = document.getElementById('cameraCanvas');
  const captureBtn = document.getElementById('captureBtn');
  const aiBadge = document.getElementById('aiBadge');

  if (!video || !canvas) return;

  // 限制最多3张照片
  if (camState.photos.length >= 3) {
    showToast('最多拍摄3张照片', 'error');
    return;
  }

  // 设置canvas尺寸与视频一致
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;

  // 将视频帧绘制到canvas
  const ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  // 转换为base64并添加到照片数组
  const photoData = canvas.toDataURL('image/jpeg', 0.85);
  camState.photos.push({
    id: Date.now(),
    data: photoData,
    timestamp: new Date().toLocaleTimeString()
  });

  // 更新照片栏显示
  updatePhotoGallery();

  // 如果已满3张，自动关闭摄像头
  if (camState.photos.length >= 3) {
    if (camState.stream) {
      camState.stream.getTracks().forEach(track => track.stop());
      camState.stream = null;
    }
    video.style.display = 'none';
    captureBtn.style.display = 'none';
    const exitCameraBtn = document.getElementById('exitCameraBtn');
    if (exitCameraBtn) exitCameraBtn.style.display = 'none';
    const cameraFrame = document.getElementById('cameraFrame');
    if (cameraFrame) cameraFrame.style.display = 'block';
    showToast('已拍摄3张照片，可点击AI识别');
  } else {
    // 重置为可以继续拍照的状态
    canvas.style.display = 'none';
    video.style.display = 'block';
    captureBtn.style.display = 'flex';
  }
  aiBadge.style.display = 'none';

  showToast(`已拍摄 ${camState.photos.length}/3 张照片`);
}

// AI识别照片（调用后端真实API）
async function analyzePhotosWithAI() {
  if (camState.photos.length === 0) {
    showToast('请先拍摄照片', 'error');
    return;
  }

  const aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');
  if (aiAnalyzeBtn) {
    aiAnalyzeBtn.disabled = true;
    aiAnalyzeBtn.textContent = 'AI 识别中...';
  }
  showToast('AI正在识别中...');

  try {
    const formData = new FormData();
    for (const photo of camState.photos) {
      const blob = base64ToBlob(photo.data);
      formData.append('images', blob, `photo_${photo.id}.jpg`);
    }

    const resp = await fetch('/api/home/analyze-image', {
      method: 'POST',
      body: formData
    });

    const data = await resp.json();

    if (!data.success) {
      throw new Error(data.detail || 'AI识别失败');
    }

    camState.aiResult = data.result;
    showAIResult(data.result);
    showToast('AI识别完成！');
  } catch (error) {
    console.error('AI识别失败:', error);
    showToast(`AI识别失败：${error.message}`, 'error');
  } finally {
    if (aiAnalyzeBtn) {
      aiAnalyzeBtn.disabled = false;
      aiAnalyzeBtn.textContent = 'AI 智能识别';
    }
  }
}

// 辅助函数：base64转Blob
function base64ToBlob(base64Data) {
  const parts = base64Data.split(';base64,');
  const contentType = parts[0].split(':')[1];
  const raw = window.atob(parts[1]);
  const rawLength = raw.length;
  const uInt8Array = new Uint8Array(rawLength);
  
  for (let i = 0; i < rawLength; ++i) {
    uInt8Array[i] = raw.charCodeAt(i);
  }
  
  return new Blob([uInt8Array], { type: contentType });
}

// 显示AI识别结果
function showAIResult(data) {
  const aiBadge = document.getElementById('aiBadge');
  const pubForm = document.getElementById('pubForm');

  if (!data || !data.category) {
    showToast('AI识别结果不完整，请重试', 'error');
    return;
  }

  // 更新AI徽章显示
  if (aiBadge) {
    const colorsText = Array.isArray(data.colors) ? data.colors.join('、') : (data.colors || '');
    aiBadge.innerHTML = `
      <span class="ai-dot"></span>
      <span>AI 已识别：${data.category || ''} · ${colorsText}</span>
    `;
    aiBadge.style.display = 'flex';
  }

  // 创建或更新发布表单
  createOrUpdatePublishForm(data);

  // 进入第二步：确认信息
  camState.step = 1;
  updateSteps();

  // 更新按钮文本
  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = '发 布';
    pubBtn.disabled = false;
  }
}

// 创建或更新发布表单
function createOrUpdatePublishForm(aiData) {
  const pubForm = document.getElementById('pubForm');
  
  if (!pubForm) {
    return;
  }
  
  // 填充表单内容 - AI识别的数据自动填充
  pubForm.innerHTML = `
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">物品类别</label>
      <input type="text" id="itemCategory" value="${aiData.category || ''}" 
             style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">颜色</label>
      <input type="text" id="itemColors" value="${aiData.colors?.join('、') || ''}" 
             style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">品牌/文字</label>
      <input type="text" id="itemBrand" value="${aiData.brand_or_text || ''}" 
             style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">材质</label>
      <input type="text" id="itemMaterial" value="${aiData.material || ''}" 
             style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">尺寸估计</label>
      <input type="text" id="itemSize" value="${aiData.size_estimate || ''}" 
             style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">独特特征</label>
      <textarea id="itemDetails" rows="2" 
                style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; resize: vertical;">${aiData.unique_details || ''}</textarea>
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">成色</label>
      <select id="itemCondition" style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
        <option value="全新" ${aiData.condition === '全新' ? 'selected' : ''}>全新</option>
        <option value="轻度使用" ${aiData.condition === '轻度使用' ? 'selected' : ''}>轻度使用</option>
        <option value="明显磨损" ${aiData.condition === '明显磨损' ? 'selected' : ''}>明显磨损</option>
        <option value="破损" ${aiData.condition === '破损' ? 'selected' : ''}>破损</option>
      </select>
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">发现地点</label>
      <input type="text" id="foundPlace" placeholder="请输入发现地点" 
             style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px;">
    </div>
    <div style="margin-bottom: 12px;">
      <label style="display: block; font-size: 13px; color: #666; margin-bottom: 4px;">备注说明</label>
      <textarea id="itemNote" rows="2" placeholder="其他补充说明..." 
                style="width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; resize: vertical;"></textarea>
    </div>
  `;
  
  // 显示表单
  pubForm.style.display = 'block';
}

// 更新照片栏显示
function updatePhotoGallery() {
  const photoGallery = document.getElementById('photoGallery');
  const photoList = document.getElementById('photoList');
  const photoCount = document.getElementById('photoCount');
  const aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');
  
  if (!photoGallery || !photoList || !photoCount) return;
  
  // 如果有照片，显示照片栏和AI识别按钮
  if (camState.photos.length > 0) {
    photoGallery.style.display = 'block';
    photoCount.textContent = camState.photos.length;
    
    // ✅ 只要有照片，就显示"AI智能识别"按钮（无论是否已识别过）
    if (aiAnalyzeBtn) {
      aiAnalyzeBtn.style.display = 'block';
    }
    
    // 渲染照片列表
    photoList.innerHTML = camState.photos.map(photo => `
      <div class="photo-item" data-photo-id="${photo.id}">
        <img src="${photo.data}" alt="拍摄的照片">
        <button class="photo-delete" onclick="deletePhoto(${photo.id})" title="删除此照片">
          <svg viewBox="0 0 24 24" fill="none" stroke-linecap="round" stroke-linejoin="round">
            <line x1="18" y1="6" x2="6" y2="18"></line>
            <line x1="6" y1="6" x2="18" y2="18"></line>
          </svg>
        </button>
      </div>
    `).join('');
  } else {
    photoGallery.style.display = 'none';
    // 隐藏AI识别按钮
    if (aiAnalyzeBtn) {
      aiAnalyzeBtn.style.display = 'none';
    }
  }
}

// 删除照片
function deletePhoto(photoId) {
  const index = camState.photos.findIndex(p => p.id === photoId);
  if (index !== -1) {
    camState.photos.splice(index, 1);
    
    // ✅ 删除照片不影响AI识别结果，只更新照片栏显示
    updatePhotoGallery();
    showToast('照片已删除');
    
    // 如果所有照片都被删除，重置所有状态
    if (camState.photos.length === 0) {
      // 清空AI结果
      camState.aiResult = null;
      
      // 隐藏AI相关元素
      const aiBadge = document.getElementById('aiBadge');
      const pubForm = document.getElementById('pubForm');
      const aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');
      
      if (aiBadge) aiBadge.style.display = 'none';
      if (pubForm) {
        pubForm.style.display = 'none';
        pubForm.innerHTML = '';
      }
      if (aiAnalyzeBtn) aiAnalyzeBtn.style.display = 'none';
      
      // 重置步骤和按钮
      camState.step = 0;
      updateSteps();
      
      const pubBtn = document.getElementById('pubBtn');
      if (pubBtn) {
        pubBtn.textContent = '拍 照';
        pubBtn.disabled = true;
      }
    } else {
      // ✅ 还有照片时，保持AI识别结果不变，用户可以选择重新识别
      updatePhotoGallery();
    }
  }
}

// 重新拍照
function retakePhoto() {
  const video = document.getElementById('cameraVideo');
  const canvas = document.getElementById('cameraCanvas');
  const captureBtn = document.getElementById('captureBtn');
  const cameraFrame = document.getElementById('cameraFrame');
  const aiBadge = document.getElementById('aiBadge');
  const pubForm = document.getElementById('pubForm');
  const aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');
  
  if (!video) return;
  
  // 重置显示
  canvas.style.display = 'none';
  video.style.display = 'block';
  captureBtn.style.display = 'flex';
  cameraFrame.style.display = 'none';
  aiBadge.style.display = 'none';
  if (pubForm) {
    pubForm.style.display = 'none';
    pubForm.innerHTML = '';
  }
  if (aiAnalyzeBtn) aiAnalyzeBtn.style.display = 'none';
  
  // 清空照片数组和AI结果
  camState.photos = [];
  camState.aiResult = null;
  updatePhotoGallery();
  
  // 重置步骤
  camState.step = 0;
  updateSteps();
  
  // 更新按钮
  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = '拍 照';
    pubBtn.disabled = true;
  }
}

// 收集表单数据
function collectFormData() {
  const data = {
    category: document.getElementById('itemCategory')?.value || '',
    colors: document.getElementById('itemColors')?.value || '',
    brand_or_text: document.getElementById('itemBrand')?.value || '',
    material: document.getElementById('itemMaterial')?.value || '',
    size_estimate: document.getElementById('itemSize')?.value || '',
    unique_details: document.getElementById('itemDetails')?.value || '',
    condition: document.getElementById('itemCondition')?.value || '',
    found_place: document.getElementById('foundPlace')?.value || '',
    note: document.getElementById('itemNote')?.value || ''
  };

  return data;
}

// 发布失物
async function publishFoundItem() {
  if (camState.photos.length === 0) {
    showToast('请先拍摄照片', 'error');
    return;
  }

  const formData = collectFormData();

  const pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.disabled = true;
    pubBtn.textContent = '发布中...';
  }

  try {
    const fd = new FormData();
    // 添加图片
    for (const photo of camState.photos) {
      const blob = base64ToBlob(photo.data);
      fd.append('images', blob, `photo_${photo.id}.jpg`);
    }
    // 添加表单字段
    fd.append('category', formData.category);
    fd.append('colors', formData.colors);
    fd.append('brand_or_text', formData.brand_or_text);
    fd.append('material', formData.material);
    fd.append('size_estimate', formData.size_estimate);
    fd.append('unique_details', formData.unique_details);
    fd.append('condition', formData.condition);
    fd.append('location', formData.found_place);
    fd.append('note', formData.note);

    // 获取用户位置坐标（如果有）
    if (navigator.geolocation) {
      try {
        const pos = await new Promise((resolve, reject) => {
          navigator.geolocation.getCurrentPosition(resolve, reject, {
            enableHighAccuracy: true, timeout: 5000, maximumAge: 600000
          });
        });
        fd.append('lat', pos.coords.latitude);
        fd.append('lng', pos.coords.longitude);
      } catch (geoErr) {
        // 定位失败不阻塞发布流程
        console.warn('获取位置失败:', geoErr.message);
      }
    }

    const resp = await fetch('/api/home/publish-found', {
      method: 'POST',
      body: fd
    });

    const data = await resp.json();

    if (!data.success) {
      throw new Error(data.message || '发布失败');
    }

    // 重置相机页面状态
    resetCameraPage();

    // 存储本次发布结果供弹窗使用
    window._publishResult = {
      foundId: data.found_id,
      matches: data.matches || [],
      matchCount: data.match_count || 0,
      hasLocation: data.has_location || false
    };

    if (data.match_count > 0) {
      // 有匹配结果 → 弹出匹配列表弹窗
      showMatchModal(data.matches, data.found_id);
    } else {
      // 无匹配结果 → 直接弹出处理方式选择
      showActionModal(data.has_location);
    }

    // 返回首页（弹窗在首页上显示）
    Router.navigate('home');

  } catch (error) {
    console.error('发布失败:', error);
    showToast('发布失败：' + error.message, 'error');
    if (pubBtn) {
      pubBtn.disabled = false;
      pubBtn.textContent = '发 布';
    }
  }
}

// ─── Render: Detail ───────────────────────────────
function renderDetail() {
  const id = Router.params?.id;
  if (!id) return;
  
  const item = [...Store.lostItems, ...Store.seekingItems].find(i => i.id === id);
  if (!item) return;
  
  const detailContent = document.getElementById('detailContent');
  if (detailContent) {
    detailContent.innerHTML = `
      <div class="detail-hero">
        <div class="detail-icon">${getItemImage(item)}</div>
        <h2>${item.title}</h2>
        <div style="margin-top:8px">${tagHTML(item.status)}</div>
      </div>
      <div class="detail-info">
        <div class="detail-row"><span class="detail-label">分类</span><span>${item.category}</span></div>
        <div class="detail-row"><span class="detail-label">地点</span><span>📍 ${item.place}</span></div>
        <div class="detail-row"><span class="detail-label">时间</span><span>🕐 ${item.time}</span></div>
        ${item.finder ? `<div class="detail-row"><span class="detail-label">拾取人</span><span>${item.finder}</span></div>` : ''}
        ${item.confirmer ? `<div class="detail-row"><span class="detail-label">确认人</span><span>${item.confirmer}</span></div>` : ''}
        ${item.reward ? `<div class="detail-row"><span class="detail-label">奖励积分</span><span style="color:#E8734A;font-weight:700">+${item.reward}</span></div>` : ''}
      </div>
      <div class="detail-desc">
        <h3>详情描述</h3>
        <p>${item.detail || '暂无详细描述'}</p>
      </div>
      <button class="btn-primary-full" style="margin-top:16px" onclick="showToast('已联系发布者')">联系发布者</button>
    `;
  }
}

// ─── Render: Market ───────────────────────────────
function renderMarket(filters = {}) {
  const cat = filters.cat || 'all';
  let items = [...Store.secondhandItems];
  
  if (cat !== 'all') {
    const catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
    items = items.filter(i => i.category === (catMap[cat] || cat));
  }
  
  const marketGrid = document.getElementById('marketGrid');
  if (marketGrid) {
    marketGrid.innerHTML = items.map(item => `
      <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
        <div class="market-card-img">${getItemImage(item)}</div>
        <div class="market-card-body">
          <div style="font-size:13px;font-weight:700;">${item.title}</div>
          <div class="market-price">¥${item.price}</div>
          <div class="market-meta">${item.condition} ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}</div>
        </div>
      </div>
    `).join('');
  }
}

// ─── Render: Profile ──────────────────────────────
// function renderProfile() {
//   if (!MAuth.isLoggedIn) {
//      Router.navigate('login');
//     // window.location.href = '/';
//     return;
//   }
  
  // Render credit log
  const creditList = document.getElementById('creditTimeline') || document.getElementById('creditTimeline2');
  if (creditList) {
    creditList.innerHTML = Store.creditLog.map(log => `
      <div class="log-item">
        <div class="log-dot ${log.type}">${log.type === 'plus' ? '+' : '-'}</div>
        <div class="log-info">
          <div class="log-title">${log.title}</div>
          <div class="log-time">${log.time}</div>
        </div>
        <div class="log-pts ${log.type}">${log.type === 'plus' ? '+' : '-'}${log.points}</div>
      </div>
    `).join('');
  }
  
  // Render medals
  const medalScroll = document.getElementById('medalScroll');
  if (medalScroll) {
    medalScroll.innerHTML = Store.medals.map(medal => `
      <div class="medal-item ${medal.earned ? 'earned' : ''}">
        <div class="medal-item-icon">${medal.icon}</div>
        <div class="medal-item-name">${medal.name}</div>
        <div class="medal-item-desc">${medal.desc}</div>
      </div>
    `).join('');
  }
}

// ─── Home Page Event Bindings ─────────────────────

function bindHomeEvents() {
  // 同步 lost tabs UI 与 currentLostTab 初始状态
  const lostTabs = document.getElementById('lostTabs');
  if (lostTabs) {
    // 初始化选中状态
    $$('#lostTabs .lost-tab').forEach(function(t) {
      t.classList.toggle('active', t.dataset.lostTab === currentLostTab);
    });

    lostTabs.addEventListener('click', e => {
      const tab = e.target.closest('.lost-tab');
      if (!tab) return;
      $$('#lostTabs .lost-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      currentLostTab = tab.dataset.lostTab;
      // Reset filters
      $$('#lostChips .chip').forEach(c => c.classList.remove('active'));
      const allChip = document.querySelector('#lostChips .chip[data-filter="all"]');
      if (allChip) allChip.classList.add('active');
      $$('#lostStatusChips .chip-sm').forEach(c => c.classList.remove('active'));
      const allStatus = document.querySelector('#lostStatusChips .chip-sm[data-status="all"]');
      if (allStatus) allStatus.classList.add('active');
      renderLostList({ cat: 'all', status: 'all' });
    });
  }

  // Filter chips: Lost
  const lostChips = document.getElementById('lostChips');
  if (lostChips) {
    lostChips.addEventListener('click', e => {
      const chip = e.target.closest('.chip');
      if (!chip) return;
      $$('#lostChips .chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const statusActive = document.querySelector('#lostStatusChips .chip-sm.active');
      renderLostList({ cat: chip.dataset.filter, status: statusActive ? statusActive.dataset.status : 'all' });
    });
  }

  // Status chips
  const lostStatusChips = document.getElementById('lostStatusChips');
  if (lostStatusChips) {
    lostStatusChips.addEventListener('click', e => {
      const chip = e.target.closest('.chip-sm');
      if (!chip) return;
      $$('#lostStatusChips .chip-sm').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      const catActive = document.querySelector('#lostChips .chip.active');
      renderLostList({ cat: catActive ? catActive.dataset.filter : 'all', status: chip.dataset.status });
    });
  }

  // Market filter chips
  const marketChips = document.getElementById('marketChips');
  if (marketChips) {
    marketChips.addEventListener('click', e => {
      const chip = e.target.closest('.chip');
      if (!chip) return;
      $$('#marketChips .chip').forEach(c => c.classList.remove('active'));
      chip.classList.add('active');
      renderMarket({ cat: chip.dataset.filter });
    });
  }

  // Market search
  const marketSearch = document.getElementById('marketSearch');
  if (marketSearch) {
    marketSearch.addEventListener('input', (e) => {
      const q = e.target.value.toLowerCase();
      const activeChip = document.querySelector('#marketChips .chip.active');
      const cat = activeChip ? activeChip.dataset.filter : 'all';
      let items = [...Store.secondhandItems];
      const catMap = { digital: '数码', book: '书籍', daily: '生活', cloth: '服饰', sport: '运动' };
      if (cat !== 'all') items = items.filter(i => i.category === (catMap[cat] || cat));
      if (q) items = items.filter(i => i.title.toLowerCase().includes(q));
      const grid = document.getElementById('marketGrid');
      if (grid) {
        grid.innerHTML = items.map(item => `
          <div class="market-card" onclick="showToast('已联系 ${item.isTrusted ? '诚信用户' : '卖家'}')">
            <div class="market-card-img">${getItemImage(item)}</div>
            <div class="market-card-body">
              <div style="font-size:13px;font-weight:700;">${item.title}</div>
              <div class="market-price">¥${item.price}</div>
              <div class="market-meta">${item.condition} ${item.isTrusted ? '<span class="tag tag-green" style="font-size:10px;">诚信</span>' : ''}</div>
            </div>
          </div>
        `).join('');
      }
    });
  }

  // Home search -> navigate to lost page
  const homeSearch = document.getElementById('homeSearch');
  if (homeSearch) {
    homeSearch.addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        location.href = '/lost/page';
        const q = e.target.value.toLowerCase();
        if (q) {
          setTimeout(() => {
            const items = Store.lostItems.filter(i =>
              i.title.toLowerCase().includes(q) || i.place.includes(q) || i.category.includes(q)
            );
            const feed = document.getElementById('lostFeedList');
            if (feed) {
              feed.innerHTML = items.map(item => `
                <div class="feed-card" onclick="Router.goTo('detail',{id:${item.id}})">
                  <div class="feed-card-img" style="width:110px;height:110px;">${getItemImage(item)}</div>
                  <div class="feed-card-body">
                    <div class="feed-card-title">${item.title}</div>
                    <div class="feed-card-meta">📍 ${item.place} · 🕐 ${item.time}</div>
                    <div class="feed-card-footer">${tagHTML(item.status)}</div>
                  </div>
                </div>
              `).join('');
              const empty = document.getElementById('lostEmpty');
              if (empty) empty.style.display = items.length === 0 ? 'block' : 'none';
            }
          }, 100);
        }
      }
    });
  }

  // Camera zone click - 点击区域开启摄像头（只绑定一次）
  if (!cameraEventsBound) {
    const cameraZone = document.getElementById('cameraZone');
    if (cameraZone) {
      cameraZone.addEventListener('click', (e) => { 
        // 如果点击的是拍照按钮、退出按钮或canvas，不触发
        if (e.target.id === 'captureBtn' || e.target.id === 'exitCameraBtn' || e.target.tagName === 'CANVAS') return;
        // ✅ 任何时候都可以点击相机区域开启摄像头（移除step限制）
        handleCamClick(); 
      });
    }

    // Exit camera button - 退出摄像头按钮
    const exitCameraBtn = document.getElementById('exitCameraBtn');
    if (exitCameraBtn) {
      exitCameraBtn.addEventListener('click', (e) => {
        e.stopPropagation(); // 阻止事件冒泡
        exitCamera();
      });
    }

    // Capture button - 拍照按钮
    const captureBtn = document.getElementById('captureBtn');
    if (captureBtn) {
      captureBtn.addEventListener('click', (e) => {
        e.stopPropagation(); // 阻止事件冒泡
        capturePhoto();
      });
    }

    // Canvas click - 点击预览图重新拍照
    const canvas = document.getElementById('cameraCanvas');
    if (canvas) {
      canvas.addEventListener('click', () => {
        if (camState.step === 1) {
          retakePhoto();
        }
      });
    }

    // Publish button
    const pubBtn = document.getElementById('pubBtn');
    if (pubBtn) {
      pubBtn.addEventListener('click', handlePubClick);
    }

    cameraEventsBound = true; // 标记已绑定
  }

  // Mode selection
  document.addEventListener('click', e => {
    const modeCard = e.target.closest('.mode-card');
    if (!modeCard) return;
    $$('.mode-card').forEach(m => m.classList.remove('selected'));
    modeCard.classList.add('selected');
    camState.mode = modeCard.dataset.mode;
  });
}

// ─── Init Home Page ───────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  // Only run on pages that have home content
  if (document.getElementById('screen-home') || 
      document.getElementById('screen-lost') ||
      document.getElementById('screen-camera') ||
      document.getElementById('screen-market') ||
      document.getElementById('screen-profile')) {
    bindHomeEvents();
  }
});

// 页面离开时关闭摄像头
window.addEventListener('beforeunload', () => {
  if (camState.stream) {
    camState.stream.getTracks().forEach(track => track.stop());
    camState.stream = null;
  }
});

// ─── Settings & Feedback ──────────────────────────────
let fbCurrentType = 'bug';
let settingsEventsBound = false;

function bindSettingsEvents() {
  if (settingsEventsBound) return;
  settingsEventsBound = true;

  // Feedback type selector
  const fbTypeRow = document.getElementById('fbTypeRow');
  if (fbTypeRow) {
    fbTypeRow.addEventListener('click', (e) => {
      const btn = e.target.closest('.fb-type-btn');
      if (!btn) return;
      $$('.fb-type-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      fbCurrentType = btn.dataset.fbType;
    });
  }
}

function showFeedbackForm() {
  // Reset form
  const fbTitle = document.getElementById('fbTitle');
  const fbContent = document.getElementById('fbContent');
  if (fbTitle) fbTitle.value = '';
  if (fbContent) fbContent.value = '';

  // Reset type buttons
  $$('.fb-type-btn').forEach(b => b.classList.remove('active'));
  const defaultTypeBtn = document.querySelector('.fb-type-btn[data-fb-type="bug"]');
  if (defaultTypeBtn) defaultTypeBtn.classList.add('active');
  fbCurrentType = 'bug';

  // Show form
  const formCard = document.getElementById('feedbackFormCard');
  if (formCard) formCard.style.display = 'block';

  // Scroll to form
  setTimeout(() => {
    if (formCard) formCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, 100);
}

function closeFeedbackForm() {
  const formCard = document.getElementById('feedbackFormCard');
  if (formCard) formCard.style.display = 'none';
}

async function submitFeedback() {
  // Check login
  if (!MAuth.isLoggedIn) {
    showToast('请先登录', 'error');
    Router.navigate('login');
    return;
  }

  const fbTitle = document.getElementById('fbTitle');
  const fbContent = document.getElementById('fbContent');
  const submitBtn = document.getElementById('fbSubmitBtn');

  const title = (fbTitle?.value || '').trim();
  const content = (fbContent?.value || '').trim();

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
    const resp = await fetch('/api/home/feedback', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, content, type: fbCurrentType })
    });
    const data = await resp.json();

    if (!data.success) {
      throw new Error(data.message || '提交失败');
    }

    showToast('反馈提交成功，感谢你的反馈！');

    // Clear and hide form
    if (fbTitle) fbTitle.value = '';
    if (fbContent) fbContent.value = '';
    closeFeedbackForm();

  } catch (error) {
    console.error('提交反馈失败:', error);
    showToast(`提交失败：${error.message}`);
  } finally {
    if (submitBtn) {
      submitBtn.disabled = false;
      submitBtn.textContent = '提交反馈';
    }
  }
}

// ─── Match Result & Action Modals ──────────────────────────

/** 存储当前匹配弹窗状态 */
var _matchState = {
  foundId: null,
  matches: [],
  remaining: 0  // 尚未处理的匹配卡片数量
};

/**
 * 弹出匹配列表弹窗 —— "以下失物可能是您捡到的物品吗？"
 * @param {Array} matches  匹配到的失物列表
 * @param {number} foundId 当前发现物的 ID
 */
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
    modalBody.innerHTML = '' +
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

  // 绑定卡片按钮事件
  if (modalBody) {
    modalBody.addEventListener('click', function(e) {
      var confirmBtn = e.target.closest('.match-btn-confirm');
      var dismissBtn = e.target.closest('.match-btn-dismiss');

      if (confirmBtn) {
        var matchId = parseInt(confirmBtn.getAttribute('data-match-id'));
        handleMatchConfirm(foundId, matchId, confirmBtn);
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

/**
 * 用户确认匹配 —— "就是这件"
 * 调用后端关联接口，成功后关闭弹窗并提示
 */
async function handleMatchConfirm(foundId, matchId, btnEl) {
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.textContent = '处理中...';
  }

  try {
    var resp = await fetch('/api/home/match-decision', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        action: 'confirm',
        source_type: 'found',
        source_id: foundId,
        match_id: matchId
      })
    });

    var data = await resp.json();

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

/**
 * 用户否决一张匹配卡片 —— "不是这件"
 * 移除卡片；如果所有卡片都被否决，关闭匹配弹窗并弹出处理方式选择
 */
function dismissMatchCard(cardEl) {
  // 动画移除卡片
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

    // 检查是否还有剩余卡片
    var remainingCards = document.querySelectorAll('.match-card');
    if (remainingCards.length === 0) {
      closeModal();
      // 弹出处理方式选择
      var hasLocation = window._publishResult ? window._publishResult.hasLocation : false;
      showActionModal(hasLocation);
    }
  }, 300);
}

/**
 * 弹出处理方式选择弹窗
 * @param {boolean} hasLocation 用户是否提供了位置坐标
 */
function showActionModal(hasLocation) {
  var modalBody = document.getElementById('modalBody');
  var modalFoot = document.getElementById('modalFoot');
  var modalMask = document.getElementById('modalMask');

  if (modalBody) {
    modalBody.innerHTML = '' +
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

/** 处理方式：送去附近招领点 */
function handleActionTakeToStation(hasLocation) {
  closeModal();
  if (hasLocation) {
    window.location.href = '/find/navigate';
  } else {
    showToast('请允许浏览器获取位置后重试', 'error');
  }
}

/** 处理方式：留在原地 */
function handleActionKeepInPlace() {
  closeModal();
  showToast('物品信息已记录，感谢您的善举！');
}

// ─── Utility ─────────────────────────────────────────────

/** HTML 转义，防止 XSS */
function escHtml(str) {
  var div = document.createElement('div');
  div.appendChild(document.createTextNode(str));
  return div.innerHTML;
}

// ─── Legacy: 传统表单流程匹配结果检查 ─────────────────

/**
 * 检查传统表单流程中暂存在 session 的匹配结果
 * 在首页加载时调用
 */
async function checkPendingMatches() {
  try {
    var resp = await fetch('/api/home/pending-matches');
    var data = await resp.json();

    if (data.success && data.matches && data.matches.length > 0) {
      setTimeout(function() {
        showMatchModal(data.matches, data.source_id);
      }, 500);
    }
  } catch (e) {
    console.error('检查待处理匹配失败:', e);
  }
}