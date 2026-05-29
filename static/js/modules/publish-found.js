/* ========================================
   404 Has Found — Publish Found Module
   收集表单数据、发布招领物品
   依赖: base.js (Router, showToast), camera.js (camState, resetCameraPage),
         match-modals.js (showMatchModal, showActionModal),
         core/api.js (apiPublishFound), core/utils.js (base64ToBlob)
   ======================================== */

// ─── 收集表单数据 ────────────────────────────────
function collectFormData() {
  var data = {
    category: document.getElementById('itemCategory') ? document.getElementById('itemCategory').value : '',
    colors: document.getElementById('itemColors') ? document.getElementById('itemColors').value : '',
    brand_or_text: document.getElementById('itemBrand') ? document.getElementById('itemBrand').value : '',
    material: document.getElementById('itemMaterial') ? document.getElementById('itemMaterial').value : '',
    size_estimate: document.getElementById('itemSize') ? document.getElementById('itemSize').value : '',
    unique_details: document.getElementById('itemDetails') ? document.getElementById('itemDetails').value : '',
    condition: document.getElementById('itemCondition') ? document.getElementById('itemCondition').value : '',
    found_place: document.getElementById('foundPlace') ? document.getElementById('foundPlace').value : '',
    note: document.getElementById('itemNote') ? document.getElementById('itemNote').value : ''
  };
  return data;
}

// ─── 发布招领物品 ────────────────────────────────
async function publishFoundItem() {
  if (camState.photos.length === 0) {
    showToast('请先拍摄照片', 'error');
    return;
  }

  var formData = collectFormData();

  var pubBtn = document.getElementById('pubBtn');
  if (pubBtn) {
    pubBtn.disabled = true;
    pubBtn.textContent = '发布中...';
  }

  try {
    var lat, lng;
    if (navigator.geolocation) {
      try {
        var pos = await new Promise(function(resolve, reject) {
          navigator.geolocation.getCurrentPosition(resolve, reject, {
            enableHighAccuracy: true, timeout: 5000, maximumAge: 600000
          });
        });
        lat = pos.coords.latitude;
        lng = pos.coords.longitude;
      } catch (geoErr) {
        console.warn('获取位置失败:', geoErr.message);
      }
    }

    var data = await apiPublishFound(camState.photos, formData, lat, lng);

    if (!data.success) {
      throw new Error(data.message || '发布失败');
    }

    resetCameraPage();

    window._publishResult = {
      foundId: data.found_id,
      matches: data.matches || [],
      matchCount: data.match_count || 0,
      hasLocation: data.has_location || false
    };

    if (data.match_count > 0) {
      showMatchModal(data.matches, data.found_id);
    } else {
      showActionModal(data.has_location);
    }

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