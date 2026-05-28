/* ========================================
   404 Has Found — Photo Gallery Module
   照片栏管理：渲染、删除
   依赖: base.js (showToast), camera.js (camState, updateSteps)
   ======================================== */

// ─── Update Photo Gallery UI ─────────────────────
function updatePhotoGallery() {
  var photoGallery = document.getElementById('photoGallery');
  var photoList = document.getElementById('photoList');
  var photoCount = document.getElementById('photoCount');
  var aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');

  if (!photoGallery || !photoList || !photoCount) return;

  if (camState.photos.length > 0) {
    photoGallery.style.display = 'block';
    photoCount.textContent = camState.photos.length;

    if (aiAnalyzeBtn) {
      aiAnalyzeBtn.style.display = 'block';
    }

    photoList.innerHTML = camState.photos.map(function(photo) {
      return '<div class="photo-item" data-photo-id="' + photo.id + '">' +
        '<img src="' + photo.data + '" alt="拍摄的照片">' +
        '<button class="photo-delete" onclick="deletePhoto(' + photo.id + ')" title="删除此照片">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke-linecap="round" stroke-linejoin="round">' +
            '<line x1="18" y1="6" x2="6" y2="18"></line>' +
            '<line x1="6" y1="6" x2="18" y2="18"></line>' +
          '</svg>' +
        '</button>' +
      '</div>';
    }).join('');
  } else {
    photoGallery.style.display = 'none';
    if (aiAnalyzeBtn) {
      aiAnalyzeBtn.style.display = 'none';
    }
  }
}

// ─── Delete Photo ────────────────────────────────
function deletePhoto(photoId) {
  var index = camState.photos.findIndex(function(p) { return p.id === photoId; });
  if (index !== -1) {
    camState.photos.splice(index, 1);

    updatePhotoGallery();
    showToast('照片已删除');

    if (camState.photos.length === 0) {
      camState.aiResult = null;

      var aiBadge = document.getElementById('aiBadge');
      var pubForm = document.getElementById('pubForm');
      var aiAnalyzeBtn = document.getElementById('aiAnalyzeBtn');

      if (aiBadge) aiBadge.style.display = 'none';
      if (pubForm) {
        pubForm.style.display = 'none';
        pubForm.innerHTML = '';
      }
      if (aiAnalyzeBtn) aiAnalyzeBtn.style.display = 'none';

      camState.step = 0;
      updateSteps();

      var pubBtn = document.getElementById('pubBtn');
      if (pubBtn) {
        pubBtn.textContent = '拍 照';
        pubBtn.disabled = true;
      }
    }
  }
}