// ============================================================
// 全局状态
// ============================================================
// CURRENT_UID 已在 HTML 内联定义
const MAX_IMAGES = 3;
let currentView = 'list';
let currentPage = 1;
let hasMore = true;
let loading = false;
let selectedFiles = [];
let editingGoodsId = null;
let carouselIndex = 0;
let carouselTotal = 0;
let myTab = 'published';       // 'published' | 'wanted'
let myStatus = '';             // 发布状态筛选
let myPage = 1;
let myHasMore = true;
let myLoading = false;

const STATUS_MAP = { on_sale: '在售', sold: '已售', off_shelf: '已下架' };
const STATUS_COLOR = { on_sale: '#16a34a', sold: '#d97706', off_shelf: '#6b7280' };
const CAMPUS_MAP = { 0: '未设置', 1: '鼓楼', 2: '仙林', 3: '苏州', 4: '浦口' };

// ============================================================
// 初始化
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    if (!CURRENT_UID) { showToast('请先登录', 'warning'); }

    window.addEventListener('hashchange', handleHash);
    handleHash();

    // 列表
    document.getElementById('loadMore').addEventListener('click', loadMoreGoods);

    // 返回按钮
    document.getElementById('btnBackFromDetail').addEventListener('click', () => { window.location.hash = '#list'; });
    document.getElementById('btnBackFromPublish').addEventListener('click', () => { window.location.hash = '#list'; });
    document.getElementById('btnBackFromMy').addEventListener('click', () => { window.location.hash = '#list'; });

    // 发布表单
    bindPublishEvents();
    // 我的商品 tabs
    bindMyTabs();
});

// ============================================================
// Hash 路由
// ============================================================
function handleHash() {
    // 切换视图时关闭相机
    if (document.getElementById('cameraOverlay').classList.contains('active')) {
        closeCamera();
    }

    const hash = window.location.hash.slice(1) || 'list';
    const parts = hash.split('/');
    const view = parts[0];
    const id = parts[1] || null;

    document.querySelectorAll('.goods-view').forEach(v => v.style.display = 'none');

    if (view === 'list') {
        document.getElementById('view-list').style.display = '';
        if (!document.getElementById('goodsGrid').hasChildNodes()) loadGoods(true);
        currentView = 'list';
    } else if (view === 'detail' && id) {
        document.getElementById('view-detail').style.display = '';
        loadDetail(parseInt(id));
        currentView = 'detail';
    } else if (view === 'publish') {
        document.getElementById('view-publish').style.display = '';
        editingGoodsId = null;
        resetPublishForm();
        document.getElementById('publishTitle').textContent = '发布商品';
        document.getElementById('btnPublishSubmit').textContent = '发布';
        currentView = 'publish';
    } else if (view === 'edit' && id) {
        document.getElementById('view-publish').style.display = '';
        document.getElementById('publishTitle').textContent = '编辑商品';
        document.getElementById('btnPublishSubmit').textContent = '保存';
        editingGoodsId = parseInt(id);
        loadEditData(editingGoodsId);
        currentView = 'publish';
    } else if (view === 'my') {
        document.getElementById('view-my').style.display = '';
        // 默认加载
        document.querySelectorAll('#myTabs .my-tab').forEach(t => t.classList.remove('active'));
        document.querySelector('#myTabs .my-tab[data-tab="published"]').classList.add('active');
        myTab = 'published';
        myStatus = '';
        document.querySelectorAll('#myStatusTabs .my-tab').forEach(t => t.classList.remove('active'));
        document.querySelector('#myStatusTabs .my-tab[data-status=""]').classList.add('active');
        document.getElementById('myStatusTabs').style.display = '';
        loadMyGoods(true);
        currentView = 'my';
    } else {
        window.location.hash = '#list';
    }
}

// ============================================================
// 列表加载
// ============================================================
async function loadGoods(reset) {
    if (loading) return;
    if (!hasMore && !reset) return;
    loading = true;
    if (reset) { currentPage = 1; document.getElementById('goodsGrid').innerHTML = ''; hasMore = true; }

    try {
        const resp = await fetch(`/goods/list?status=on_sale&page=${currentPage}&per_page=20`);
        const json = await resp.json();
        if (json.code !== 0) throw new Error(json.message || '加载失败');
        const items = json.data || [];
        renderGoods(items);
        hasMore = items.length >= 20;
        document.getElementById('loadMore').style.display = hasMore ? '' : 'none';
        document.getElementById('emptyState').style.display = (currentPage === 1 && items.length === 0) ? '' : 'none';
    } catch (err) {
        console.error(err);
        showToast('加载失败', 'error');
    } finally { loading = false; }
}

function loadMoreGoods() { if (!hasMore || loading) return; currentPage++; loadGoods(false); }

function renderGoods(items) {
    const grid = document.getElementById('goodsGrid');
    const frag = document.createDocumentFragment();
    items.forEach(item => {
        const card = document.createElement('div');
        card.className = 'goods-card';
        card.addEventListener('click', () => { window.location.hash = `#detail/${item.goods_id}`; });

        const imgContent = item.first_image
            ? `<img src="${escHtml(item.first_image)}" alt="" loading="lazy" onerror="this.style.display='none';this.parentElement.innerHTML='<div class=\\'goods-card-img-placeholder\\'>📦</div>'">`
            : '<div class="goods-card-img-placeholder">📦</div>';

        const timeStr = item.create_time ? item.create_time.slice(0, 10) : '';
        const likesHtml = (item.likes_count && item.likes_count > 0)
            ? `<span class="goods-card-likes">❤️ ${item.likes_count}</span>` : '';

        card.innerHTML = `<div class="goods-card-img-wrap">${imgContent}</div>
            <div class="goods-card-body">
                <div class="goods-card-title" title="${escHtml(item.title)}">${escHtml(item.title)}</div>
                <div class="goods-card-price">¥${escHtml(String(item.price))}</div>
                <div class="goods-card-meta">
                    <span>${escHtml(item.seller_name || '匿名')} · ${timeStr}</span>
                    ${likesHtml}
                </div>
            </div>`;
        frag.appendChild(card);
    });
    grid.appendChild(frag);
}

// ============================================================
// 详情加载
// ============================================================
async function loadDetail(goodsId) {
    document.getElementById('carouselTrack').innerHTML = '<div class="detail-carousel-slide"><div class="detail-carousel-placeholder">📦</div></div>';
    document.getElementById('detailContent').innerHTML = '<div class="loading-spinner">加载中...</div>';
    carouselIndex = 0; carouselTotal = 0;

    try {
        const resp = await fetch(`/goods/${goodsId}`);
        const json = await resp.json();
        if (json.code !== 0) throw new Error(json.message || '加载失败');
        renderCarousel(json.data.images || []);
        renderDetailInfo(json.data);
    } catch (err) {
        document.getElementById('detailContent').innerHTML = `<div class="empty-state"><p>${escHtml(err.message)}</p></div>`;
    }
}

function renderCarousel(images) {
    const track = document.getElementById('carouselTrack');
    const dots = document.getElementById('carouselDots');
    const prev = document.getElementById('carouselPrev');
    const next = document.getElementById('carouselNext');
    carouselTotal = images.length; carouselIndex = 0;

    if (images.length === 0) {
        track.innerHTML = '<div class="detail-carousel-slide"><div class="detail-carousel-placeholder">📦</div></div>';
        dots.innerHTML = ''; prev.style.display = 'none'; next.style.display = 'none'; return;
    }
    track.innerHTML = images.map(s => `<div class="detail-carousel-slide"><img src="${escHtml(s)}" alt="" onerror="this.parentElement.innerHTML='<div class=\\'detail-carousel-placeholder\\'>📦</div>'"></div>`).join('');
    dots.innerHTML = images.map((_, i) => `<span class="detail-carousel-dot${i===0?' active':''}" data-idx="${i}"></span>`).join('');
    prev.style.display = images.length > 1 ? '' : 'none';
    next.style.display = images.length > 1 ? '' : 'none';
    updateCarousel();

    prev.onclick = () => { carouselIndex = (carouselIndex - 1 + carouselTotal) % carouselTotal; updateCarousel(); };
    next.onclick = () => { carouselIndex = (carouselIndex + 1) % carouselTotal; updateCarousel(); };
    dots.querySelectorAll('.detail-carousel-dot').forEach(d => d.addEventListener('click', function() { carouselIndex = parseInt(this.dataset.idx); updateCarousel(); }));
}

function updateCarousel() {
    document.getElementById('carouselTrack').style.transform = `translateX(-${carouselIndex * 100}%)`;
    document.querySelectorAll('#carouselDots .detail-carousel-dot').forEach((d, i) => d.classList.toggle('active', i === carouselIndex));
}

function renderDetailInfo(g) {
    const container = document.getElementById('detailContent');
    const statusLabel = STATUS_MAP[g.status] || g.status;
    const badgeClass = `badge-${g.status}`;
    const purchaseHtml = g.purchase_price
        ? `<span class="detail-purchase">买入价 <span>¥${escHtml(String(g.purchase_price))}</span></span>` : '';

    // 想要按钮状态
    let wantBtnHtml = '';
    if (g.is_owner) {
        wantBtnHtml = '<button class="btn-want" disabled>这是你的商品</button>';
    } else if (g.is_wanted) {
        wantBtnHtml = '<button class="btn-want wanted" disabled>❤️ 已想要</button>';
    } else if (g.status === 'on_sale') {
        wantBtnHtml = `<button class="btn-want" id="btnWant" data-id="${g.goods_id}">🤍 想要</button>`;
    } else {
        wantBtnHtml = '<button class="btn-want" disabled>已失效</button>';
    }

    container.innerHTML = `
        <div class="detail-info">
            <div class="detail-price-row">
                <span class="detail-price">¥${escHtml(String(g.price))}</span>
                ${purchaseHtml}
            </div>
            <div class="detail-title">${escHtml(g.title)} <span class="detail-status-badge ${badgeClass}">${statusLabel}</span></div>
            <div class="detail-likes">❤️ ${g.likes_count || 0} 人想要</div>
            <div class="detail-desc">${escHtml(g.description || '暂无描述')}</div>
            <div class="detail-meta">
                <div class="detail-meta-row"><span class="detail-meta-label">卖家</span><span class="detail-meta-value">${escHtml(g.seller_name || '匿名')}</span></div>
                <div class="detail-meta-row"><span class="detail-meta-label">校区</span><span class="detail-meta-value">${CAMPUS_MAP[g.campus] || '未知'}</span></div>
                <div class="detail-meta-row"><span class="detail-meta-label">发布时间</span><span class="detail-meta-value">${g.create_time ? g.create_time.slice(0, 16) : '未知'}</span></div>
            </div>
        </div>
        <div class="detail-actions">
            ${wantBtnHtml}
            <button class="btn-contact" disabled title="功能开发中">💬 联系商家</button>
        </div>`;

    // 绑定想要按钮
    const btnWant = document.getElementById('btnWant');
    if (btnWant) {
        btnWant.addEventListener('click', async function() {
            const id = this.dataset.id;
            this.disabled = true;
            this.textContent = '处理中...';
            try {
                const resp = await fetch(`/goods/${id}/want`, { method: 'POST' });
                const json = await resp.json();
                if (json.code !== 0) throw new Error(json.message);
                this.classList.add('wanted');
                this.innerHTML = '❤️ 已想要';
                this.disabled = true;
                showWantToast();
            } catch (err) {
                showToast('操作失败: ' + err.message, 'error');
                this.disabled = false;
                this.textContent = '🤍 想要';
            }
        });
    }
}

function showWantToast() {
    const toast = document.getElementById('wantToast');
    toast.style.display = '';
    requestAnimationFrame(() => { toast.style.transform = 'translate(-50%,-50%) scale(1)'; });
    setTimeout(() => {
        toast.style.transform = 'translate(-50%,-50%) scale(0)';
        setTimeout(() => { toast.style.display = 'none'; }, 200);
    }, 1800);
}

// ============================================================
// 发布/编辑
// ============================================================
let cameraStream = null;
let cameraFacing = 'environment';
let cameraPhotos = [];

async function openCamera() {
    if (selectedFiles.length + cameraPhotos.length >= MAX_IMAGES) {
        showToast(`最多 ${MAX_IMAGES} 张图片`, 'warning');
        return;
    }
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: cameraFacing, width: { ideal: 1280 }, height: { ideal: 720 } },
            audio: false
        });
        cameraStream = stream;
        const video = document.getElementById('cameraVideo');
        video.srcObject = stream;
        document.getElementById('cameraOverlay').classList.add('active');
        updateCameraCount();
    } catch (err) {
        console.warn('getUserMedia 失败，降级到文件选择:', err.message);
        // 降级：使用 capture 属性的文件选择器
        document.getElementById('goodsCamera').click();
    }
}

function closeCamera() {
    if (cameraStream) {
        cameraStream.getTracks().forEach(t => t.stop());
        cameraStream = null;
    }
    document.getElementById('cameraOverlay').classList.remove('active');
    document.getElementById('cameraVideo').srcObject = null;
    // 将 camera 拍摄的照片合并到 selectedFiles
    if (cameraPhotos.length > 0) {
        selectedFiles = selectedFiles.concat(cameraPhotos);
        cameraPhotos = [];
        renderImagePreviews(selectedFiles);
        document.getElementById('btnAiAnalyze').style.display = selectedFiles.length > 0 ? '' : 'none';
    }
}

function flipCamera() {
    cameraFacing = cameraFacing === 'environment' ? 'user' : 'environment';
    if (cameraStream) {
        cameraStream.getTracks().forEach(t => t.stop());
    }
    navigator.mediaDevices.getUserMedia({
        video: { facingMode: cameraFacing, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false
    }).then(stream => {
        cameraStream = stream;
        document.getElementById('cameraVideo').srcObject = stream;
    }).catch(() => {});
}

function capturePhoto() {
    if (cameraPhotos.length + selectedFiles.length >= MAX_IMAGES) {
        showToast(`最多 ${MAX_IMAGES} 张图片`, 'warning');
        return;
    }
    const video = document.getElementById('cameraVideo');
    const canvas = document.getElementById('cameraCanvas');
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    // 闪光效果
    const flash = document.getElementById('cameraFlash');
    flash.style.opacity = '1';
    setTimeout(() => { flash.style.opacity = '0'; }, 80);

    canvas.toBlob(blob => {
        const file = new File([blob], `camera_${Date.now()}.jpg`, { type: 'image/jpeg' });
        cameraPhotos.push(file);
        updateCameraCount();
        renderCameraMiniPreviews();
        if (cameraPhotos.length + selectedFiles.length >= MAX_IMAGES) {
            closeCamera();
        }
    }, 'image/jpeg', 0.9);
}

function updateCameraCount() {
    const total = cameraPhotos.length + selectedFiles.length;
    document.getElementById('cameraPhotoCount').textContent = `${total}/${MAX_IMAGES} 张`;
}

function renderCameraMiniPreviews() {
    const container = document.getElementById('cameraMiniPreviews');
    container.innerHTML = '';
    cameraPhotos.slice(-3).forEach((file, i) => {
        const reader = new FileReader();
        reader.onload = function(e) {
            const img = document.createElement('img');
            img.className = 'camera-mini-thumb';
            img.src = e.target.result;
            container.appendChild(img);
        };
        reader.readAsDataURL(file);
    });
}

function bindPublishEvents() {
    // 相册选择
    document.getElementById('btnSelectImages').addEventListener('click', () => document.getElementById('goodsImages').click());
    // 拍照 → 打开取景框
    document.getElementById('btnTakePhoto').addEventListener('click', openCamera);

    // 文件选择（仅相册 + 隐藏的相机 input 作为 fallback）
    document.getElementById('goodsImages').addEventListener('change', function() { handleFileSelect(this.files); });
    // 保留 goodsCamera 作为 fallback（部分桌面浏览器不支持 getUserMedia）
    document.getElementById('goodsCamera').addEventListener('change', function() { handleFileSelect(this.files); });

    // 取景框事件
    document.getElementById('btnCloseCamera').addEventListener('click', closeCamera);
    document.getElementById('btnCapture').addEventListener('click', capturePhoto);
    document.getElementById('btnFlipCamera').addEventListener('click', flipCamera);

    // 删除图片委托
    document.getElementById('imagePreviewContainer').addEventListener('click', function(e) {
        if (e.target.classList.contains('image-pick-remove')) {
            selectedFiles.splice(parseInt(e.target.dataset.index), 1);
            renderImagePreviews(selectedFiles);
            document.getElementById('btnAiAnalyze').style.display = selectedFiles.length > 0 ? '' : 'none';
        }
    });

    // AI 分析
    document.getElementById('btnAiAnalyze').addEventListener('click', async function() {
        if (selectedFiles.length === 0) return;
        const fd = new FormData(); selectedFiles.forEach(f => fd.append('images', f));
        this.disabled = true; this.textContent = 'AI 识别中...';
        try {
            const resp = await fetch('/goods/ai_analyze', { method: 'POST', body: fd });
            const json = await resp.json();
            if (json.code !== 0) throw new Error(json.message);
            const ai = json.data;
            var titleParts = [];
            if (ai.brand && ai.brand !== '无品牌') titleParts.push(ai.brand);
            if (ai.model) titleParts.push(ai.model);
            if (ai.category) titleParts.push(ai.category);
            if (titleParts.length > 0) {
                document.getElementById('goodsTitle').value = titleParts.join(' ');
            } else if (ai.category) {
                document.getElementById('goodsTitle').value = ai.category;
            }
            var descParts = [];
            if (ai.condition_grade && ai.condition_grade !== '无法判断') descParts.push('【成色】' + ai.condition_grade);
            if (ai.condition_detail) descParts.push('【细节】' + ai.condition_detail);
            if (ai.colors && ai.colors.length > 0) descParts.push('【颜色】' + ai.colors.join('、'));
            if (ai.keywords && ai.keywords.length > 0) descParts.push('【标签】' + ai.keywords.join('、'));
            if (ai.ai_summary) descParts.push('【简介】' + ai.ai_summary);
            document.getElementById('goodsDesc').value = descParts.join('\n');
            document.getElementById('aiResultHint').textContent = '✅ AI 识别完成，请核对并修改';
        } catch (err) {
            showToast('AI 识别失败: ' + err.message, 'error');
        } finally { this.disabled = false; this.textContent = 'AI 智能识别'; }
    });

    // 提交
    document.getElementById('publishForm').addEventListener('submit', async function(e) {
        e.preventDefault();
        const title = document.getElementById('goodsTitle').value.trim();
        const desc = document.getElementById('goodsDesc').value.trim();
        const price = parseFloat(document.getElementById('goodsPrice').value);
        const ppVal = document.getElementById('goodsPurchasePrice').value.trim();
        const purchasePrice = ppVal ? parseFloat(ppVal) : '';

        if (!title || isNaN(price) || price < 0) { showToast('请填写标题和有效价格', 'warning'); return; }

        const fd = new FormData();
        fd.append('title', title);
        fd.append('description', desc);
        fd.append('price', price);
        if (purchasePrice !== '') fd.append('purchase_price', purchasePrice);
        selectedFiles.forEach(f => fd.append('images', f));

        const btn = document.getElementById('btnPublishSubmit');
        btn.disabled = true; btn.textContent = editingGoodsId ? '保存中...' : '发布中...';
        try {
            const url = editingGoodsId ? `/goods/${editingGoodsId}` : '/goods/create';
            const resp = await fetch(url, { method: editingGoodsId ? 'PUT' : 'POST', body: fd });
            const json = await resp.json();
            if (json.code !== 0) throw new Error(json.message);
            showToast(editingGoodsId ? '编辑成功' : '发布成功', 'success');
            editingGoodsId = null; resetPublishForm();
            window.location.hash = '#list'; loadGoods(true);
        } catch (err) {
            showToast((editingGoodsId ? '编辑' : '发布') + '失败: ' + err.message, 'error');
        } finally { btn.disabled = false; btn.textContent = editingGoodsId ? '保存' : '发布'; }
    });
}

function handleFileSelect(fileList) {
    const files = Array.from(fileList);
    const currentCount = selectedFiles.length;
    const available = MAX_IMAGES - currentCount;
    if (files.length > available) { showToast(`最多还能添加 ${available} 张`, 'warning'); return; }
    selectedFiles = selectedFiles.concat(files);
    if (selectedFiles.length > MAX_IMAGES) selectedFiles = selectedFiles.slice(0, MAX_IMAGES);
    renderImagePreviews(selectedFiles);
    document.getElementById('btnAiAnalyze').style.display = selectedFiles.length > 0 ? '' : 'none';
    // 清空 input 以支持重复选择同一文件
    document.getElementById('goodsImages').value = '';
    document.getElementById('goodsCamera').value = '';
}

function renderImagePreviews(files) {
    const container = document.getElementById('imagePreviewContainer');
    container.innerHTML = '';
    files.forEach((file, idx) => {
        const reader = new FileReader();
        reader.onload = function(e) {
            const wrapper = document.createElement('div');
            wrapper.className = 'image-pick-wrapper';
            wrapper.innerHTML = `<img class="image-pick-thumb" src="${e.target.result}" alt=""><button type="button" class="image-pick-remove" data-index="${idx}">×</button>`;
            container.appendChild(wrapper);
        };
        reader.readAsDataURL(file);
    });
}

function resetPublishForm() {
    document.getElementById('goodsTitle').value = '';
    document.getElementById('goodsDesc').value = '';
    document.getElementById('goodsPrice').value = '';
    document.getElementById('goodsPurchasePrice').value = '';
    selectedFiles = [];
    cameraPhotos = [];
    document.getElementById('goodsImages').value = '';
    document.getElementById('goodsCamera').value = '';
    document.getElementById('imagePreviewContainer').innerHTML = '';
    document.getElementById('btnAiAnalyze').style.display = 'none';
    document.getElementById('aiResultHint').textContent = '';
}

async function loadEditData(goodsId) {
    try {
        const resp = await fetch(`/goods/${goodsId}`);
        const json = await resp.json();
        if (json.code !== 0) throw new Error(json.message);
        const g = json.data;
        document.getElementById('goodsTitle').value = g.title || '';
        document.getElementById('goodsDesc').value = g.description || '';
        document.getElementById('goodsPrice').value = g.price || '';
        document.getElementById('goodsPurchasePrice').value = g.purchase_price || '';
        document.getElementById('aiResultHint').textContent = '可重新上传图片替换现有图片';
        selectedFiles = [];
        renderImagePreviews([]);
        document.getElementById('btnAiAnalyze').style.display = 'none';
    } catch (err) {
        showToast('加载失败: ' + err.message, 'error');
        window.location.hash = '#list';
    }
}

// ============================================================
// 我的商品
// ============================================================
function bindMyTabs() {
    // 主 tab: 发布 / 想要
    document.getElementById('myTabs').addEventListener('click', function(e) {
        if (!e.target.classList.contains('my-tab')) return;
        this.querySelectorAll('.my-tab').forEach(t => t.classList.remove('active'));
        e.target.classList.add('active');
        myTab = e.target.dataset.tab;
        myPage = 1; myHasMore = true;
        document.getElementById('myStatusTabs').style.display = myTab === 'published' ? '' : 'none';
        if (myTab === 'wanted') {
            document.getElementById('myEmptyText').textContent = '暂无想要的商品';
        } else {
            document.getElementById('myEmptyText').textContent = '暂无商品';
        }
        loadMyGoods(true);
    });

    // 状态筛选 tab
    document.getElementById('myStatusTabs').addEventListener('click', function(e) {
        if (!e.target.classList.contains('my-tab')) return;
        this.querySelectorAll('.my-tab').forEach(t => t.classList.remove('active'));
        e.target.classList.add('active');
        myStatus = e.target.dataset.status;
        myPage = 1; myHasMore = true;
        loadMyGoods(true);
    });
}

async function loadMyGoods(reset) {
    if (myLoading) return;
    if (!myHasMore && !reset) return;
    myLoading = true;
    if (reset) { myPage = 1; document.getElementById('myGoodsList').innerHTML = ''; myHasMore = true; }

    try {
        let url;
        if (myTab === 'wanted') {
            url = `/goods/my/wanted?page=${myPage}&per_page=30`;
        } else {
            url = `/goods/my?page=${myPage}&per_page=30`;
            if (myStatus) url += `&status=${encodeURIComponent(myStatus)}`;
        }
        const resp = await fetch(url);
        const json = await resp.json();
        if (json.code !== 0) throw new Error(json.message);
        const items = json.data || [];
        renderMyGoods(items, reset);
        myHasMore = items.length >= 30;
        document.getElementById('myEmptyState').style.display = (myPage === 1 && items.length === 0) ? '' : 'none';
        if (!reset) myPage++;
    } catch (err) {
        console.error(err);
        document.getElementById('myGoodsList').innerHTML = `<div class="empty-state"><p>加载失败</p></div>`;
    } finally { myLoading = false; }
}

function renderMyGoods(items, reset) {
    const list = document.getElementById('myGoodsList');
    if (reset) list.innerHTML = '';

    items.forEach(item => {
        const div = document.createElement('div');
        div.className = 'my-goods-item';
        div.dataset.id = item.goods_id;   // 修复：为每个列表项添加 goods_id，用于点击跳转

        const imgContent = item.first_image
            ? `<img class="my-goods-img" src="${escHtml(item.first_image)}" alt="" loading="lazy" onerror="this.style.display='none';this.parentElement.querySelector('.my-goods-img-placeholder').style.display=''">`
            : '';
        const placeholder = item.first_image ? `<div class="my-goods-img-placeholder" style="display:none">📦</div>` : `<div class="my-goods-img-placeholder">📦</div>`;

        const statusLabel = myTab === 'wanted'
            ? `<span style="font-size:12px;color:${STATUS_COLOR[item.status] || '#6b7280'};">${STATUS_MAP[item.status] || item.status}</span>`
            : '';

        let actionsHtml = '';
        if (myTab === 'published') {
            if (item.status === 'on_sale') {
                actionsHtml = `<button class="my-btn-edit" data-action="edit" data-id="${item.goods_id}">编辑</button>
                    <button class="my-btn-off" data-action="off_shelf" data-id="${item.goods_id}">下架</button>`;
            } else if (item.status === 'off_shelf') {
                actionsHtml = `<button class="my-btn-relist" data-action="relist" data-id="${item.goods_id}">上架</button>
                    <button class="my-btn-off" data-action="delete" data-id="${item.goods_id}" style="background:#dc2626;">删除</button>`;
            } else if (item.status === 'sold') {
                actionsHtml = `<span style="font-size:12px;color:var(--text-muted);">已售出</span>`;
            }
        } else {
            actionsHtml = `<span class="my-btn-wanted" style="font-size:11px;padding:4px 8px;border-radius:6px;background:#fecdd3;color:#be123c;">❤️ 想要</span>`;
        }

        div.innerHTML = `${imgContent}${placeholder}
            <div class="my-goods-info">
                <div class="title" title="${escHtml(item.title)}">${escHtml(item.title)}</div>
                <div class="sub">
                    <span class="price">¥${escHtml(String(item.price))}</span>
                    ${statusLabel}
                    ${item.likes_count ? `<span style="font-size:12px;color:#f43f5e;">❤️${item.likes_count}</span>` : ''}
                </div>
            </div>
            <div class="my-goods-actions">${actionsHtml}</div>`;
        list.appendChild(div);
    });

    // 绑定操作按钮
    list.querySelectorAll('[data-action]').forEach(btn => {
        btn.addEventListener('click', async function(e) {
            e.stopPropagation();
            const action = this.dataset.action;
            const id = this.dataset.id;
            if (action === 'edit') {
                window.location.hash = `#edit/${id}`;
            } else if (action === 'off_shelf') {
                var confirmed1 = await showConfirm('确定下架该商品？', {title: '下架确认', icon: '📦'});
                if (!confirmed1) return;
                try {
                    const resp = await fetch(`/goods/${id}/off_shelf`, { method: 'POST' });
                    const json = await resp.json();
                    if (json.code !== 0) throw new Error(json.message);
                    showToast('下架成功', 'success');
                    loadMyGoods(true);
                } catch (err) { showToast('失败: ' + err.message, 'error'); }
            } else if (action === 'relist') {
                try {
                    const resp = await fetch(`/goods/${id}/relist`, { method: 'POST' });
                    const json = await resp.json();
                    if (json.code !== 0) throw new Error(json.message);
                    showToast('上架成功', 'success');
                    loadMyGoods(true);
                } catch (err) { showToast('失败: ' + err.message, 'error'); }
            } else if (action === 'delete') {
                var confirmed2 = await showConfirm('确定永久删除该商品？此操作不可恢复！', {title: '删除确认', icon: '🗑️'});
                if (!confirmed2) return;
                try {
                    const resp = await fetch(`/goods/${id}/delete`, { method: 'POST' });
                    const json = await resp.json();
                    if (json.code !== 0) throw new Error(json.message);
                    showToast('删除成功', 'success');
                    loadMyGoods(true);
                } catch (err) { showToast('失败: ' + err.message, 'error'); }
            }
        });
    });

    // 点击商品跳详情（修复：直接使用 div.dataset.id）
    list.querySelectorAll('.my-goods-item').forEach(el => {
        el.style.cursor = 'pointer';
        el.addEventListener('click', function(e) {
            if (e.target.closest('button')) return; // 不拦截按钮点击
            const id = this.dataset.id;
            if (id) window.location.hash = `#detail/${id}`;
        });
    });
}

// ============================================================
// 工具
// ============================================================
function escHtml(s) {
    if (!s && s !== 0) return '';
    const d = document.createElement('div');
    d.textContent = String(s);
    return d.innerHTML;
}