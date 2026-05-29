/* ========================================
   404 Has Found — Core Utilities
   通用工具函数
   ======================================== */

/**
 * HTML 转义，防止 XSS
 * @param {string} str
 * @returns {string}
 */
function escHtml(str) {
  var div = document.createElement('div');
  div.appendChild(document.createTextNode(str));
  return div.innerHTML;
}

/**
 * Base64 Data URL 转 Blob 对象
 * @param {string} base64Data - data:image/jpeg;base64,... 格式
 * @returns {Blob}
 */
function base64ToBlob(base64Data) {
  var parts = base64Data.split(';base64,');
  var contentType = parts[0].split(':')[1];
  var raw = window.atob(parts[1]);
  var rawLength = raw.length;
  var uInt8Array = new Uint8Array(rawLength);

  for (var i = 0; i < rawLength; ++i) {
    uInt8Array[i] = raw.charCodeAt(i);
  }

  return new Blob([uInt8Array], { type: contentType });
}