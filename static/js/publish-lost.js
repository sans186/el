/* ========================================
   发布寻物启事 — 页面交互逻辑
   功能：图片上传预览/删除、表单验证、模拟提交、localStorage 跨页通信
   ======================================== */

(function () {
    'use strict';

    // ─── 全局状态管理 ───────────────────────────
    /**
     * pageState 统一管理页面所有状态数据：
     * - images: 存储待上传图片的 File 对象数组（最多 9 个）
     * - imagePreviews: 存储对应图片的 Base64 Data URL（用于预览显示）
     * - isSubmitting: 提交防重锁，true 表示正在提交中
     */
    const pageState = {
        images: [],           // File[] — 用户选择的原始图片文件
        imagePreviews: [],    // string[] — Base64 预览 URL
        isSubmitting: false   // boolean — 提交防重复点击锁
    };

    // ─── 最大图片数量 ───────────────────────────
    const MAX_IMAGES = 9;

    // ─── DOM 元素缓存（页面加载时一次性获取） ────
    const DOM = {
        uploadZone: null,
        imageInput: null,
        photoPreviewGrid: null,
        photoCountHint: null,
        publishForm: null,
        btnSubmit: null,
        btnBack: null,
        toast: null,
        modalMask: null,
        modalBody: null,
        modalFoot: null,
        // 表单字段
        itemName: null,
        itemCategory: null,
        lostTime: null,
        lostPlace: null,
        itemDesc: null,
        contactInfo: null,
        reward: null,
        descCharCount: null
    };

    // ─── 可配置项 ──────────────────────────────
    /**
     * 主页路径：发布成功后跳转到寻物启事列表页
     */
    const HOME_PAGE_URL = '/lost/page';

    // ============================================================
    //  初始化入口
    // ============================================================

    /**
     * 页面 DOMContentLoaded 后执行初始化：
     * 1. 缓存所有 DOM 元素引用
     * 2. 绑定事件监听器
     * 3. 设置默认值
     */
    function init() {
        cacheDomElements();
        bindEvents();
        setDefaultValues();
    }

    /**
     * 一次性缓存所有需要操作的 DOM 元素，避免重复查询
     */
    function cacheDomElements() {
        DOM.uploadZone = document.getElementById('uploadZone');
        DOM.imageInput = document.getElementById('imageInput');
        DOM.photoPreviewGrid = document.getElementById('photoPreviewGrid');
        DOM.photoCountHint = document.getElementById('photoCountHint');
        DOM.publishForm = document.getElementById('publishForm');
        DOM.btnSubmit = document.getElementById('btnSubmit');
        DOM.btnBack = document.getElementById('btnBack');
        DOM.toast = document.getElementById('toast');
        DOM.modalMask = document.getElementById('modalMask');
        DOM.modalBody = document.getElementById('modalBody');
        DOM.modalFoot = document.getElementById('modalFoot');

        // 表单字段
        DOM.itemName = document.getElementById('itemName');
        DOM.itemCategory = document.getElementById('itemCategory');
        DOM.lostTime = document.getElementById('lostTime');
        DOM.lostPlace = document.getElementById('lostPlace');
        DOM.itemDesc = document.getElementById('itemDesc');
        DOM.contactInfo = document.getElementById('contactInfo');
        DOM.reward = document.getElementById('reward');
        DOM.descCharCount = document.getElementById('descCharCount');
    }

    /**
     * 绑定所有事件监听器
     */
    function bindEvents() {
        // 图片上传区域：点击触发文件选择
        if (DOM.uploadZone) {
            DOM.uploadZone.addEventListener('click', function () {
                // 如果图片已满，提示用户
                if (pageState.images.length >= MAX_IMAGES) {
                    showToast('最多上传 ' + MAX_IMAGES + ' 张图片，请先删除已有图片');
                    return;
                }
                DOM.imageInput.click();
            });
        }

        // 文件输入框：选择文件后生成预览
        if (DOM.imageInput) {
            DOM.imageInput.addEventListener('change', handleImageSelect);
        }

        // 表单提交按钮
        if (DOM.btnSubmit) {
            DOM.btnSubmit.addEventListener('click', handleSubmit);
        }

        // 返回按钮：跳转回主页
        if (DOM.btnBack) {
            DOM.btnBack.addEventListener('click', function () {
                window.location.href = HOME_PAGE_URL;
            });
        }

        // 物品描述字数统计
        if (DOM.itemDesc) {
            DOM.itemDesc.addEventListener('input', updateCharCount);
        }
    }

    /**
     * 设置表单默认值（丢失时间默认当前时间）
     */
    function setDefaultValues() {
        if (DOM.lostTime) {
            // 设置为当前的本地日期时间字符串（格式 yyyy-MM-ddTHH:mm）
            const now = new Date();
            const offset = now.getTimezoneOffset();
            const local = new Date(now.getTime() - offset * 60000);
            DOM.lostTime.value = local.toISOString().slice(0, 16);
        }
    }

    // ============================================================
    //  图片上传 & 预览 & 删除
    // ============================================================

    /**
     * 处理用户选择的图片文件：
     * 1. 过滤非图片类型
     * 2. 检查总数量不超过上限
     * 3. 读取为 Base64 生成预览
     * 4. 更新预览网格 UI
     *
     * @param {Event} e - input[type=file] 的 change 事件
     */
    function handleImageSelect(e) {
        const files = Array.from(e.target.files);

        if (files.length === 0) return;

        // 过滤出真正的图片文件
        const imageFiles = files.filter(function (f) {
            return f.type.startsWith('image/');
        });

        if (imageFiles.length === 0) {
            showToast('请选择有效的图片文件（JPG / PNG / WebP）');
            resetImageInput();
            return;
        }

        // 检查是否会超出上限
        const remainingSlots = MAX_IMAGES - pageState.images.length;
        if (imageFiles.length > remainingSlots) {
            showToast('最多还能上传 ' + remainingSlots + ' 张，已自动截取前 ' + remainingSlots + ' 张');
        }
        const filesToAdd = imageFiles.slice(0, remainingSlots);

        // 逐个读取文件为 Base64 Data URL
        const readPromises = filesToAdd.map(function (file) {
            return new Promise(function (resolve) {
                const reader = new FileReader();
                reader.onload = function (ev) {
                    resolve({
                        file: file,
                        preview: ev.target.result // Base64 字符串
                    });
                };
                reader.onerror = function () {
                    resolve(null); // 读取失败返回 null
                };
                reader.readAsDataURL(file);
            });
        });

        // 所有文件读取完成后统一更新状态和 UI
        Promise.all(readPromises).then(function (results) {
            results.forEach(function (r) {
                if (r) {
                    pageState.images.push(r.file);
                    pageState.imagePreviews.push(r.preview);
                }
            });
            updatePhotoPreview();
        });

        // 重置 input 的 value，确保重复选择同一文件时仍能触发 change
        resetImageInput();
    }

    /**
     * 重置文件输入框值（允许重复选择同一文件）
     */
    function resetImageInput() {
        if (DOM.imageInput) {
            DOM.imageInput.value = '';
        }
    }

    /**
     * 更新图片预览网格 UI：
     * - 渲染所有缩略图（带删除按钮）
     * - 第一张图片标记为"封面"
     * - 更新图片计数提示
     */
    function updatePhotoPreview() {
        if (!DOM.photoPreviewGrid) return;

        const grid = DOM.photoPreviewGrid;
        grid.innerHTML = '';

        // 遍历所有预览，生成缩略图卡片
        pageState.imagePreviews.forEach(function (previewUrl, index) {
            const item = createPhotoPreviewItem(previewUrl, index);
            grid.appendChild(item);
        });

        // 更新图片计数文字
        if (DOM.photoCountHint) {
            DOM.photoCountHint.innerHTML =
                '已选择 <strong>' + pageState.images.length + '</strong> / ' + MAX_IMAGES + ' 张';
        }
    }

    /**
     * 创建单个图片预览 DOM 元素
     * 结构参考拍照功能的照片栏设计：图片 + 右上角删除按钮
     *
     * @param {string} previewUrl - Base64 Data URL
     * @param {number} index - 图片在数组中的索引
     * @returns {HTMLElement}
     */
    function createPhotoPreviewItem(previewUrl, index) {
        const container = document.createElement('div');
        container.className = 'photo-preview-item';
        container.setAttribute('data-index', index);

        // 缩略图
        const img = document.createElement('img');
        img.src = previewUrl;
        img.alt = '物品照片 ' + (index + 1);
        img.loading = 'lazy';
        container.appendChild(img);

        // 封面标记（第一张）
        if (index === 0) {
            const badge = document.createElement('span');
            badge.className = 'photo-cover-badge';
            badge.textContent = '封面';
            container.appendChild(badge);
        }

        // 删除按钮（右上角叉号）
        const deleteBtn = document.createElement('button');
        deleteBtn.className = 'photo-delete-btn';
        deleteBtn.type = 'button';
        deleteBtn.title = '删除此照片';
        deleteBtn.setAttribute('aria-label', '删除第 ' + (index + 1) + ' 张照片');
        // SVG 叉号图标
        deleteBtn.innerHTML =
            '<svg viewBox="0 0 24 24" fill="none" stroke-linecap="round" stroke-linejoin="round">' +
            '<line x1="18" y1="6" x2="6" y2="18"></line>' +
            '<line x1="6" y1="6" x2="18" y2="18"></line>' +
            '</svg>';

        // 绑定删除事件（使用闭包保存 index）
        deleteBtn.addEventListener('click', function (e) {
            e.stopPropagation(); // 阻止冒泡到上传区域
            removeImage(index);
        });

        container.appendChild(deleteBtn);

        return container;
    }

    /**
     * 删除指定索引的图片：
     * - 从 images 和 imagePreviews 数组中移除
     * - 刷新预览 UI
     *
     * @param {number} index - 要删除的图片索引
     */
    function removeImage(index) {
        if (index < 0 || index >= pageState.images.length) return;

        // 从两个数组中同步删除
        pageState.images.splice(index, 1);
        pageState.imagePreviews.splice(index, 1);

        // 重新渲染预览网格（封面标记会自动更新）
        updatePhotoPreview();

        showToast('已删除第 ' + (index + 1) + ' 张照片');
    }

    // ============================================================
    //  表单验证
    // ============================================================

    /**
     * 执行完整的前端表单验证
     * 验证项：
     * - 图片至少 1 张
     * - 物品名称非空
     * - 物品类别已选择
     * - 丢失时间已设置
     * - 丢失地点非空
     * - 联系方式非空
     *
     * @returns {boolean} 验证是否通过
     */
    function validateForm() {
        // 清除所有旧的错误状态
        clearAllErrors();

        let isValid = true;

        // 图片不再强制要求，允许无图发布

        // 1. 验证物品名称
        if (!DOM.itemName.value.trim()) {
            showFieldError(DOM.itemName, '请输入物品名称');
            isValid = false;
        }

        // 2. 验证物品类别
        if (!DOM.itemCategory.value) {
            showFieldError(DOM.itemCategory, '请选择物品类别');
            isValid = false;
        }

        // 3. 验证丢失时间
        if (!DOM.lostTime.value) {
            showFieldError(DOM.lostTime, '请选择丢失时间');
            isValid = false;
        }

        // 4. 验证丢失地点
        if (!DOM.lostPlace.value.trim()) {
            showFieldError(DOM.lostPlace, '请输入丢失地点');
            isValid = false;
        }

        // 6. 验证联系方式（字段已从页面移除，跳过校验）
        // contactInfo 字段已注释，不再强制校验
        

        return isValid;
    }

    /**
     * 在指定字段上显示错误样式和提示
     *
     * @param {HTMLElement} field - 出错的表单字段元素
     * @param {string} message - 错误提示文案
     */
    function showFieldError(field, message) {
        if (!field) return;

        // 为表单输入框添加 error class
        if (field.classList.contains('form-input') || field.tagName === 'SELECT' || field.tagName === 'TEXTAREA') {
            field.classList.add('error');
        }
        // 图片上传区域特殊处理：改变边框颜色
        if (field.id === 'uploadZone' || field.classList.contains('upload-zone')) {
            field.style.borderColor = 'var(--pub-danger, #ef4444)';
            field.style.backgroundColor = 'var(--pub-danger-light, #fef2f2)';
        }

        // 在字段下方插入错误提示
        const parent = field.closest('.form-group') || field.parentElement;
        if (parent) {
            let errorEl = parent.querySelector('.error-message');
            if (!errorEl) {
                errorEl = document.createElement('span');
                errorEl.className = 'error-message visible';
                parent.appendChild(errorEl);
            }
            errorEl.textContent = message;
            errorEl.classList.add('visible');
        } else if (field.id === 'uploadZone') {
            // 上传区域的错误提示直接 Toast
            showToast(message);
        }
    }

    /**
     * 清除所有表单字段的错误状态
     */
    function clearAllErrors() {
        // 移除所有 input/select/textarea 的 error class
        const errorFields = document.querySelectorAll('.form-input.error');
        errorFields.forEach(function (f) {
            f.classList.remove('error');
        });

        // 隐藏所有 error-message
        const errorMessages = document.querySelectorAll('.error-message');
        errorMessages.forEach(function (el) {
            el.classList.remove('visible');
            el.textContent = '';
        });

        // 恢复上传区域的默认样式
        if (DOM.uploadZone) {
            DOM.uploadZone.style.borderColor = '';
            DOM.uploadZone.style.backgroundColor = '';
        }
    }

    // ============================================================
    //  提交处理
    // ============================================================

    /**
     * 处理表单提交：
     * 1. 执行前端验证
     * 2. 禁用按钮（防重复点击）
     * 3. 收集表单数据 + 图片 Base64
     * 4. 模拟异步请求（setTimeout）
     * 5. 成功后存 localStorage，弹窗提示，跳转主页
     * 6. 失败后恢复按钮状态
     */
    function handleSubmit() {
        // 防重复点击锁
        if (pageState.isSubmitting) {
            return;
        }

        try {
            // 前端验证
            if (!validateForm()) {
                scrollToFirstError();
                return;
            }

            // 收集表单数据（放在 try 内防御 DOM 异常）
            const formData = collectFormData();

            // 加锁 + UI 反馈
            pageState.isSubmitting = true;
            setSubmitLoading(true);

            apiPublishLost(formData)
                .then(function (response) {
                    if (!response.success) {
                        throw new Error(response.message || '发布失败');
                    }
                    onPublishSuccess(formData, response);
                })
                .catch(function (error) {
                    onPublishError(error);
                })
                .finally(function () {
                    pageState.isSubmitting = false;
                    setSubmitLoading(false);
                });
        } catch (e) {
            // 防御性兜底：任何同步异常都不会静默吞掉
            console.error('[发布] 同步异常:', e);
            showToast('操作失败：' + (e.message || '未知错误'));
            pageState.isSubmitting = false;
            setSubmitLoading(false);
        }
    }

    /**
     * 收集所有表单字段值
     *
     * @returns {Object} 包含所有表单数据的对象
     */
    function collectFormData() {
        return {
            // 物品名称
            itemName: DOM.itemName.value.trim(),
            // 物品类别
            itemCategory: DOM.itemCategory.value,
            // 丢失时间（ISO 字符串）
            lostTime: DOM.lostTime.value,
            // 丢失地点
            lostPlace: DOM.lostPlace.value.trim(),
            // 物品描述
            itemDesc: DOM.itemDesc.value.trim(),
            // 联系方式（字段已从页面移除，使用空字符串）
            contactInfo: '',
            // 酬谢金额（可能为空）
            reward: DOM.reward.value ? parseFloat(DOM.reward.value) : 0,
            // 图片 Base64 数组（至少第一张）
            images: pageState.imagePreviews.slice()
        };
    }

    /**
     * 真实后端发布接口 — 提交寻物启事到服务器
     *
     * @param {Object} formData - 收集的表单数据
     * @returns {Promise<Object>} 后端响应 JSON
     */
    /**
     * 将各种日期格式统一转换为 MySQL DATETIME 格式: YYYY-MM-DD HH:MM:SS
     *
     * 支持的输入格式：
     *   - Date 对象
     *   - ISO 8601: "2026-06-06T17:01" / "2026-06-06T17:01:00.000Z"
     *   - RFC 1123: "Sat, 06 Jun 2026 17:01:00 GMT"
     *   - datetime-local input value: "2026-06-06T17:01"
     *   - 已经正确的 MySQL 格式: "2026-06-06 17:01:00"
     *
     * @param {Date|string} value - 日期值
     * @returns {string} YYYY-MM-DD HH:MM:SS 格式的日期字符串
     */
    function formatDateTime(value) {
        if (!value) return '';

        // 已经是 Date 对象
        if (value instanceof Date && !isNaN(value.getTime())) {
            return value.getFullYear() + '-' +
                String(value.getMonth() + 1).padStart(2, '0') + '-' +
                String(value.getDate()).padStart(2, '0') + ' ' +
                String(value.getHours()).padStart(2, '0') + ':' +
                String(value.getMinutes()).padStart(2, '0') + ':' +
                String(value.getSeconds()).padStart(2, '0');
        }

        var s = String(value).trim();
        if (!s) return '';

        // 已经是 MySQL DATETIME 格式: YYYY-MM-DD HH:MM:SS
        if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(s)) {
            return s;
        }

        // RFC 1123: "Sat, 06 Jun 2026 17:01:00 GMT"
        var rfc1123Match = s.match(/^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun),\s*(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})\s+(\d{2}):(\d{2}):(\d{2})\s+GMT$/);
        if (rfc1123Match) {
            var months = {Jan:'01',Feb:'02',Mar:'03',Apr:'04',May:'05',Jun:'06',
                          Jul:'07',Aug:'08',Sep:'09',Oct:'10',Nov:'11',Dec:'12'};
            return rfc1123Match[3] + '-' + months[rfc1123Match[2]] + '-' +
                String(rfc1123Match[1]).padStart(2, '0') + ' ' +
                rfc1123Match[4] + ':' + rfc1123Match[5] + ':' + rfc1123Match[6];
        }

        // 通用 Date 解析兜底
        try {
            var d = new Date(s);
            if (!isNaN(d.getTime())) {
                return d.getFullYear() + '-' +
                    String(d.getMonth() + 1).padStart(2, '0') + '-' +
                    String(d.getDate()).padStart(2, '0') + ' ' +
                    String(d.getHours()).padStart(2, '0') + ':' +
                    String(d.getMinutes()).padStart(2, '0') + ':' +
                    String(d.getSeconds()).padStart(2, '0');
            }
        } catch (e) {
            // 解析失败，返回原始值
        }

        return s;
    }

    function apiPublishLost(formData) {
        var fd = new FormData();

        // 添加表单字段（日期统一转为 MySQL DATETIME 格式，防止 JS Date.toString() 进入后端）
        var safeLostTime = formatDateTime(formData.lostTime);
        fd.append('itemName', formData.itemName);
        fd.append('itemCategory', formData.itemCategory);
        fd.append('lostTime', safeLostTime);
        fd.append('lostPlace', formData.lostPlace);
        fd.append('itemDesc', formData.itemDesc);

        // 将 Base64 图片转为 Blob 并添加到 FormData
        if (formData.images && formData.images.length > 0) {
            for (var i = 0; i < formData.images.length; i++) {
                var base64 = formData.images[i];
                if (!base64) continue;
                // 解析 Base64 Data URL → Blob
                var parts = base64.split(',');
                var mime = parts[0].match(/:(.*?);/)[1] || 'image/jpeg';
                var byteStr = atob(parts[1]);
                var ab = new ArrayBuffer(byteStr.length);
                var ia = new Uint8Array(ab);
                for (var j = 0; j < byteStr.length; j++) {
                    ia[j] = byteStr.charCodeAt(j);
                }
                var blob = new Blob([ab], { type: mime });
                fd.append('images', blob, 'photo_' + i + '.jpg');
            }
        }

        return fetch('/api/home/publish-lost', {
            method: 'POST',
            body: fd
        }).then(function (resp) {
            // 检查 HTTP 状态码，非 2xx 响应尝试提取错误信息
            if (!resp.ok) {
                return resp.text().then(function (text) {
                    try {
                        var errJson = JSON.parse(text);
                        throw new Error(errJson.message || errJson.error || ('HTTP ' + resp.status));
                    } catch (parseErr) {
                        if (parseErr instanceof SyntaxError) {
                            throw new Error('服务器错误 (HTTP ' + resp.status + '): ' + text.slice(0, 200));
                        }
                        throw parseErr;
                    }
                });
            }
            return resp.json();
        });
    }

    /**
     * 发布成功后的回调：
     * - 显示成功弹窗
     * - 弹窗关闭后跳转到寻物启事列表页
     *
     * @param {Object} formData - 提交的表单数据
     * @param {Object} response - 后端响应 { success, lost_id, matches, match_count }
     */
    function onPublishSuccess(formData, response) {
        console.log('[发布成功]', response);

        // ─── 显示成功弹窗 ───
        var matchCount = response.match_count || 0;
        var msg = '发布成功！';
        if (matchCount > 0) {
            msg += ' 已匹配到 ' + matchCount + ' 条可能的招领信息。';
        }
        showSuccessModal(msg, function () {
            // 跳转到寻物启事列表页，使用 hash 路由刷新数据
            window.location.href = HOME_PAGE_URL + '#lost';
        });
    }

    /**
     * 发布失败后的回调：
     * - 显示错误 Toast 提示
     *
     * @param {Error} error - 错误对象
     */
    function onPublishError(error) {
        console.error('[发布失败]', error);
        showToast(error.message || '发布失败，请稍后重试');
    }

    /**
     * 格式化丢失时间为可读字符串
     *
     * @param {string} datetimeLocal - input[type=datetime-local] 的值
     * @returns {string} 格式化后的时间字符串
     */
    function formatLostTime(datetimeLocal) {
        if (!datetimeLocal) return '未知';
        // datetime-local 格式: "2026-05-27T14:30"
        const d = new Date(datetimeLocal);
        const month = d.getMonth() + 1;
        const day = d.getDate();
        const hours = String(d.getHours()).padStart(2, '0');
        const minutes = String(d.getMinutes()).padStart(2, '0');
        return month + '月' + day + '日 ' + hours + ':' + minutes;
    }

    /**
     * 设置提交按钮的加载/正常状态
     *
     * @param {boolean} loading - 是否处于加载中
     */
    function setSubmitLoading(loading) {
        if (!DOM.btnSubmit) return;

        if (loading) {
            DOM.btnSubmit.disabled = true;
            DOM.btnSubmit.classList.add('loading');
            // 将按钮文字替换为加载动画
            DOM.btnSubmit.innerHTML =
                '<span class="spinner"></span>' +
                '<span>发布中...</span>';
        } else {
            DOM.btnSubmit.disabled = false;
            DOM.btnSubmit.classList.remove('loading');
            // 恢复原始按钮内容
            DOM.btnSubmit.innerHTML =
                '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">' +
                '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>' +
                '<polyline points="22 4 12 14.01 9 11.01"></polyline>' +
                '</svg>' +
                '<span>发布寻物启事</span>';
        }
    }

    /**
     * 滚动到第一个验证错误的字段位置
     */
    function scrollToFirstError() {
        const firstError = document.querySelector('.form-input.error');
        if (firstError) {
            firstError.scrollIntoView({
                behavior: 'smooth',
                block: 'center'
            });
            firstError.focus();
        }
    }

    // ============================================================
    //  字数统计
    // ============================================================

    /**
     * 更新物品描述的字数统计显示
     */
    function updateCharCount() {
        if (!DOM.itemDesc || !DOM.descCharCount) return;
        const current = DOM.itemDesc.value.length;
        const max = parseInt(DOM.itemDesc.getAttribute('maxlength')) || 500;
        DOM.descCharCount.textContent = current + ' / ' + max;

        // 接近上限时变红提示
        if (current > max * 0.9) {
            DOM.descCharCount.style.color = 'var(--pub-danger, #ef4444)';
        } else {
            DOM.descCharCount.style.color = '';
        }
    }

    // ============================================================
    //  Toast 提示
    // ============================================================

    /**
     * 在页面中央显示短暂的 Toast 提示消息
     *
     * @param {string} message - 提示文案
     * @param {number} [duration=2000] - 显示时长（毫秒）
     */
    function showToast(message, duration) {
        if (!DOM.toast) return;

        duration = duration || 2000;

        // 清除之前的定时器
        if (showToast._timer) {
            clearTimeout(showToast._timer);
        }

        DOM.toast.textContent = message;
        DOM.toast.classList.add('show');

        showToast._timer = setTimeout(function () {
            DOM.toast.classList.remove('show');
        }, duration);
    }

    // ============================================================
    //  成功弹窗
    // ============================================================

    /**
     * 显示"发布成功"弹窗
     * 弹窗关闭后执行回调（跳转主页）
     *
     * @param {string} message - 成功提示文案
     * @param {Function} onClose - 关闭后的回调函数
     */
    function showSuccessModal(message, onClose) {
        if (!DOM.modalMask || !DOM.modalBody || !DOM.modalFoot) return;

        // 填充弹窗内容
        DOM.modalBody.innerHTML =
            '<div class="modal-success-icon">' +
            '<svg viewBox="0 0 24 24" fill="none" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">' +
            '<polyline points="20 6 9 17 4 12"></polyline>' +
            '</svg>' +
            '</div>' +
            '<h3 class="modal-title">' + message + '</h3>' +
            '<p class="modal-desc">您的寻物启事已成功发布，即将返回主页</p>';

        DOM.modalFoot.innerHTML =
            '<button class="modal-btn" id="modalConfirmBtn">返回主页</button>';

        // 显示弹窗
        DOM.modalMask.style.display = 'flex';

        // 绑定确认按钮事件
        var confirmBtn = document.getElementById('modalConfirmBtn');
        if (confirmBtn) {
            confirmBtn.addEventListener('click', function () {
                hideModal();
                if (typeof onClose === 'function') {
                    onClose();
                }
            });
        }

        // 点击遮罩层也可关闭（但不触发跳转，避免误操作）
        DOM.modalMask.addEventListener('click', function (e) {
            if (e.target === DOM.modalMask) {
                hideModal();
                if (typeof onClose === 'function') {
                    onClose();
                }
            }
        });
    }

    /**
     * 隐藏弹窗
     */
    function hideModal() {
        if (DOM.modalMask) {
            DOM.modalMask.style.display = 'none';
        }
    }

    // ─── 页面初始化 ─────────────────────────────
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

})();
