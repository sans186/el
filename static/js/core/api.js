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
    formData.append('images', blob, 'photo_' + photos[i].id + '.jpg');
  }
  return fetch('/api/home/analyze-image', {
    method: 'POST',
    body: formData
  }).then(function(resp) { return resp.json(); });
}

// ─── 发布招领物品 ──────────────────────────────
function apiPublishFound(photos, formData, lat, lng) {
  var fd = new FormData();
  for (var i = 0; i < photos.length; i++) {
    var blob = base64ToBlob(photos[i].data);
    fd.append('images', blob, 'photo_' + photos[i].id + '.jpg');
  }
  fd.append('category', formData.category);
  fd.append('colors', formData.colors);
  fd.append('brand_or_text', formData.brand_or_text);
  fd.append('material', formData.material);
  fd.append('size_estimate', formData.size_estimate);
  fd.append('unique_details', formData.unique_details);
  fd.append('condition', formData.condition);
  fd.append('location', formData.found_place);
  fd.append('note', formData.note);
  if (lat !== undefined) fd.append('lat', lat);
  if (lng !== undefined) fd.append('lng', lng);

  return fetch('/api/home/publish-found', {
    method: 'POST',
    body: fd
  }).then(function(resp) { return resp.json(); });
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