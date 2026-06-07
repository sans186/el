/* ========================================
   404 Has Found — API Wrappers
   所有后端 API 请求封装
   依赖: base.js (showToast)
   ======================================== */

// ─── AI 图片分析 ───────────────────────────────
function apiAnalyzeImage(photos) {
  var formData = new FormData();
  for (var i = 0; i < photos.length; i++) {
    var blob = base64ToBlob(photos[i].data);
    // 跳过空 Blob（大小为 0 的无效数据）
    if (!blob || blob.size === 0) {
      console.warn('apiAnalyzeImage: 跳过空图片 photo_' + photos[i].id);
      continue;
    }
    formData.append('images', blob, 'photo_' + photos[i].id + '.jpg');
  }
  return fetch('/api/home/analyze-image', {
    method: 'POST',
    body: formData
  }).then(function(resp) {
    // 先检查 HTTP 状态码，非 2xx 响应尝试提取错误详情
    if (!resp.ok) {
      return resp.json().then(function(errData) {
        throw new Error(errData.detail || ('服务器错误 (HTTP ' + resp.status + ')'));
      }).catch(function(parseErr) {
        // 如果响应体不是 JSON，抛出通用网络错误
        if (parseErr instanceof SyntaxError) {
          throw new Error('服务器错误 (HTTP ' + resp.status + ')，请检查网络连接');
        }
        throw parseErr;  // 已经是 Error 对象，继续抛出
      });
    }
    return resp.json();
  });
}

// ─── 发布招领物品 ──────────────────────────────
function apiPublishFound(photos, formData, lat, lng) {
  var fd = new FormData();
  for (var i = 0; i < photos.length; i++) {
    var blob = base64ToBlob(photos[i].data);
    fd.append('images', blob, 'photo_' + photos[i].id + '.jpg');
  }
  // 收集所有表单字段（found_time 在服务端自动补全，found_place → location）
  fd.append('category', formData.category || '');
  fd.append('colors', formData.colors || '');
  fd.append('brand_or_text', formData.brand_or_text || '');
  fd.append('material', formData.material || '');
  fd.append('size_estimate', formData.size_estimate || '');
  fd.append('unique_details', formData.unique_details || '');
  fd.append('condition', formData.condition || '');
  fd.append('location', formData.found_place || '');
  fd.append('note', formData.note || '');
  if (lat !== undefined && lat !== null) fd.append('lat', String(lat));
  if (lng !== undefined && lng !== null) fd.append('lng', String(lng));

  return fetch('/api/home/publish-found', {
    method: 'POST',
    body: fd
  }).then(function(resp) {
    // 检查 HTTP 状态码，非 200 响应尝试提取错误信息
    if (!resp.ok) {
      return resp.text().then(function(text) {
        try {
          var errJson = JSON.parse(text);
          throw new Error(errJson.message || errJson.error || ('HTTP ' + resp.status));
        } catch (parseErr) {
          if (parseErr instanceof SyntaxError) {
            throw new Error('服务器错误 (HTTP ' + resp.status + '): ' + text.slice(0, 200));
          }
          throw parseErr;  // 已经是 Error 对象，继续抛出
        }
      });
    }
    return resp.json();
  });
}

// ─── 提交反馈 ──────────────────────────────────
function apiSubmitFeedback(title, content, type) {
  return fetch('/api/home/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: title, content: content, type: type })
  }).then(function(resp) { return resp.json(); });
}

// ─── 匹配决策 ──────────────────────────────────
function apiMatchDecision(action, sourceType, sourceId, matchId) {
  return fetch('/api/home/match-decision', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      action: action,
      source_type: sourceType,
      source_id: sourceId,
      match_id: matchId
    })
  }).then(function(resp) { return resp.json(); });
}

// ─── 获取待处理匹配 ────────────────────────────
function apiPendingMatches() {
  return fetch('/api/home/pending-matches').then(function(resp) { return resp.json(); });
}

// ─── 首页二手推荐 ──────────────────────────────
function apiHomeGoodsRecommend(topN) {
  var url = '/goods/list?per_page=' + (topN || 4);
  return fetch(url).then(function(resp) { return resp.json(); });
}