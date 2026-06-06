/* ========================================
   404 Has Found — Camera Module
   摄像头状态管理、拍照、退出
   依赖: base.js (showToast), photo-gallery.js (updatePhotoGallery)
   ======================================== */

// ─── Camera State ─────────────────────────────────
var camState = {
  step: 0,
  mode: 'safe',
  stream: null,
  photos: [],      // 存储多张照片的base64数据
  aiResult: null   // 存储AI识别结果
};

// ─── Step Indicator ──────────────────────────────
function updateSteps() {
  var steps = $$('.pub-step');
  if (!steps) return;
  steps.forEach(function(s, i) {
    s.classList.toggle('active', i === camState.step);
    s.classList.toggle('done', i < camState.step);
  });
}

// ─── Render Camera Page ──────────────────────────
function renderCamera() {
  updateCamUI();
}

function updateCamUI() {
  var steps = $$('.cam-step');
  if (steps) {
    steps.forEach(function(s, i) {
      s.classList.toggle('active', i === camState.step);
      s.classList.toggle('done', i < camState.step);
    });
  }

  var pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    if (camState.photos.length > 0) {
      pubBtn.textContent = '发 布';
      pubBtn.disabled = false;
    } else {
      pubBtn.textContent = '拍 照';
      pubBtn.disabled = true;
    }
  }
}

// ─── Camera Click Handler ────────────────────────
function handleCamClick() {
  if (camState.photos.length >= 3) {
    showToast('已达到3张上限，请先删除照片再拍摄');
    return;
  }
  if (!camState.stream) {
    initCamera();
  } else {
    showToast('请点击下方的拍照按钮');
  }
}

// ─── Publish Button Handler ──────────────────────
function handlePubClick() {
  if (camState.photos.length > 0 && camState.aiResult) {
    publishFoundItem();
  } else if (camState.photos.length > 0) {
    showToast('请先点击"AI 智能识别"按钮');
  } else {
    handleCamClick();
  }
}

// ─── Reset Camera Page ───────────────────────────
function resetCameraPage() {
  if (camState.stream) {
    camState.stream.getTracks().forEach(function(track) { track.stop(); });
    camState.stream = null;
  }

  camState.photos = [];
  camState.aiResult = null;
  camState.step = 0;

  var video = document.getElementById('cameraVideo');
  var canvas = document.getElementById('cameraCanvas');
  var captureBtn = document.getElementById('captureBtn');
  var exitCameraBtn = document.getElementById('exitCameraBtn');
  var cameraFrame = document.getElementById('cameraFrame');
  var aiBadge = document.getElementById('aiBadge');
  var pubForm = document.getElementById('pubForm');
  var photoGallery = document.getElementById('photoGallery');
  var aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');

  if (video) video.style.display = 'none';
  if (canvas) canvas.style.display = 'none';
  if (captureBtn) captureBtn.style.display = 'none';
  if (exitCameraBtn) exitCameraBtn.style.display = 'none';
  if (cameraFrame) cameraFrame.style.display = 'block';
  if (aiBadge) aiBadge.style.display = 'none';
  if (pubForm) {
    pubForm.style.display = 'none';
    pubForm.innerHTML = '';
  }
  if (photoGallery) photoGallery.style.display = 'none';
  if (aiAnalyzeBtn) aiAnalyzeBtn.style.display = 'none';

  // 移除导航按钮（如果存在）
  removeNavigationButton();

  updateSteps();

  var pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = '拍 照';
    pubBtn.disabled = true;
  }
}

// ─── Initialize Camera ───────────────────────────
async function initCamera() {
  var video = document.getElementById('cameraVideo');
  var cameraFrame = document.getElementById('cameraFrame');
  var captureBtn = document.getElementById('captureBtn');
  var exitCameraBtn = document.getElementById('exitCameraBtn');

  if (!video) return;

  try {
    var stream = await navigator.mediaDevices.getUserMedia({
      video: {
        facingMode: 'environment',
        width: { ideal: 1280 },
        height: { ideal: 720 }
      }
    });

    camState.stream = stream;
    video.srcObject = stream;
    video.style.display = 'block';
    if (cameraFrame) cameraFrame.style.display = 'none';
    if (captureBtn) captureBtn.style.display = 'flex';
    if (exitCameraBtn) exitCameraBtn.style.display = 'flex';

    showToast('摄像头已开启');
  } catch (err) {
    console.error('摄像头访问失败:', err);
    showToast('无法访问摄像头，请检查权限设置', 'error');
  }
}

// ─── Exit Camera ─────────────────────────────────
function exitCamera() {
  var video = document.getElementById('cameraVideo');
  var cameraFrame = document.getElementById('cameraFrame');
  var captureBtn = document.getElementById('captureBtn');
  var exitCameraBtn = document.getElementById('exitCameraBtn');
  var canvas = document.getElementById('cameraCanvas');

  if (camState.stream) {
    camState.stream.getTracks().forEach(function(track) { track.stop(); });
    camState.stream = null;
  }

  if (video) video.style.display = 'none';
  if (canvas) canvas.style.display = 'none';
  if (captureBtn) captureBtn.style.display = 'none';
  if (exitCameraBtn) exitCameraBtn.style.display = 'none';
  if (cameraFrame) cameraFrame.style.display = 'block';

  showToast('摄像头已关闭，可点击相机区域重新开启');
}

// ─── Capture Photo ───────────────────────────────
function capturePhoto() {
  var video = document.getElementById('cameraVideo');
  var canvas = document.getElementById('cameraCanvas');
  var captureBtn = document.getElementById('captureBtn');
  var aiBadge = document.getElementById('aiBadge');

  if (!video || !canvas) return;

  if (camState.photos.length >= 3) {
    showToast('最多拍摄3张照片', 'error');
    return;
  }

  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;

  var ctx = canvas.getContext('2d');
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

  var photoData = canvas.toDataURL('image/jpeg', 0.85);
  camState.photos.push({
    id: Date.now(),
    data: photoData,
    timestamp: new Date().toLocaleTimeString()
  });

  updatePhotoGallery();

  if (camState.photos.length >= 3) {
    if (camState.stream) {
      camState.stream.getTracks().forEach(function(track) { track.stop(); });
      camState.stream = null;
    }
    video.style.display = 'none';
    if (captureBtn) captureBtn.style.display = 'none';
    var exitBtn = document.getElementById('exitCameraBtn');
    if (exitBtn) exitBtn.style.display = 'none';
    var cFrame = document.getElementById('cameraFrame');
    if (cFrame) cFrame.style.display = 'block';
    showToast('已拍摄3张照片，可点击AI识别');
  } else {
    canvas.style.display = 'none';
    video.style.display = 'block';
    if (captureBtn) captureBtn.style.display = 'flex';
  }
  if (aiBadge) aiBadge.style.display = 'none';

  showToast('已拍摄 ' + camState.photos.length + '/3 张照片');
}

// ─── Retake Photo ────────────────────────────────
function retakePhoto() {
  var video = document.getElementById('cameraVideo');
  var canvas = document.getElementById('cameraCanvas');
  var captureBtn = document.getElementById('captureBtn');
  var cameraFrame = document.getElementById('cameraFrame');
  var aiBadge = document.getElementById('aiBadge');
  var pubForm = document.getElementById('pubForm');
  var aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');

  if (!video) return;

  if (canvas) canvas.style.display = 'none';
  video.style.display = 'block';
  if (captureBtn) captureBtn.style.display = 'flex';
  if (cameraFrame) cameraFrame.style.display = 'none';
  if (aiBadge) aiBadge.style.display = 'none';
  if (pubForm) {
    pubForm.style.display = 'none';
    pubForm.innerHTML = '';
  }
  if (aiAnalyzeBtn) aiAnalyzeBtn.style.display = 'none';

  camState.photos = [];
  camState.aiResult = null;
  updatePhotoGallery();

  // 移除导航按钮（如果存在）
  removeNavigationButton();

  camState.step = 0;
  updateSteps();

  var pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.textContent = '拍 照';
    pubBtn.disabled = true;
  }
}