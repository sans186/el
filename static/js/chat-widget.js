/**
 * 404 Has Found — 用户聊天 Widget
 *
 * 提供失主↔拾到者、买家↔卖家之间的即时通讯功能。
 * 基于 jfoot/blueprints/chat.py 后端API，纯前端实现。
 *
 * 后端 API：
 *   GET  /chat/api/start/<item_id> → JSON {conv_id} 创建/获取会话
 *   GET  /chat/<conv_id>/messages  → JSON 消息列表
 *   POST /chat/<conv_id>/send      → 发送消息 (JSON: {content})
 *
 * 用法：
 *   // 从商品详情页发起聊天
 *   ChatWidget.openWithItem(itemId, otherName);
 *   // 从失物详情页发起聊天（已知conv_id时直接打开）
 *   ChatWidget.openConversation(convId, otherName);
 */
var ChatWidget = (function () {
    'use strict';

    var POLL_INTERVAL = 4000;  // 消息轮询间隔 (ms)
    var STORAGE_KEY = 'jfoot_chat_convos';

    // ─── 状态 ───
    var activeConvId = null;       // 当前对话 ID
    var activeOtherName = '';      // 当前对话对方名称
    var lastMsgId = 0;            // 上次拉取的最后一条消息 ID
    var pollTimer = null;
    var unreadTotal = 0;          // 总未读数（来自所有会话）
    var currentWidgetType = 'lost_found';  // 当前聊天类型筛选: 'lost_found' | 'goods'
    var pendingOptimisticContent = null;  // 乐观发送中内容，用于轮询去重

    // ─── DOM 缓存 ───
    var $panel, $entry, $badge, $messages, $contacts, $input, $sendBtn;
    var $headerTitle, $headerBack, $itemBar, $itemLink;
    var $inputArea, $listActions;
    var $actionOverlay, $actionSheet, $actionTitle, $actionPinBtn, $actionPinText, $actionDelBtn, $actionCancelBtn;
    var $typeTabs;
    var longPressTimer = null;
    var longPressFired = false;
    var longPressTarget = null;
    var LONG_PRESS_MS = 500;
    var actionConvId = null;

    function _sel(id) { return document.getElementById(id); }

    function cacheDom() {
        $panel      = _sel('chatWidgetPanel');
        $entry      = _sel('chatWidgetEntry');
        $badge      = _sel('chatWidgetBadge');
        $messages   = _sel('chatWidgetMessages');
        $contacts   = _sel('chatWidgetContacts');
        $input      = _sel('chatWidgetInput');
        $sendBtn    = _sel('chatWidgetSendBtn');
        $headerTitle = _sel('chatWidgetTitle');
        $headerBack = _sel('chatWidgetBack');
        $itemBar    = _sel('chatWidgetItemBar');
        $itemLink   = _sel('chatWidgetItemLink');
        $inputArea  = _sel('chatWidgetInputArea');
        $listActions = _sel('chatWidgetListActions');
        $actionOverlay = _sel('chatWidgetActionOverlay');
        $actionSheet = _sel('chatWidgetActionSheet');
        $actionTitle = _sel('chatWidgetActionTitle');
        $actionPinBtn = _sel('chatWidgetActionPin');
        $actionPinText = _sel('chatWidgetActionPinText');
        $actionDelBtn = _sel('chatWidgetActionDelete');
        $actionCancelBtn = _sel('chatWidgetActionCancel');
        $typeTabs = _sel('chatWidgetTypeTabs');
    }

    // ─── 初始化 ───
    function init() {
        if (document.getElementById('chatWidgetEntry')) return;

        var entryHTML =
            '<button id="chatWidgetEntry" class="chat-entry-btn" title="消息">' +
            '  <span id="chatWidgetBadge" class="chat-entry-badge"></span>' +
            '  <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
            '    <path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/>' +
            '  </svg>' +
            '</button>';

        var panelHTML =
            '<div id="chatWidgetPanel" class="chat-panel">' +
            '  <div class="chat-panel-header">' +
            '    <button id="chatWidgetBack" class="chat-panel-back" title="返回联系人列表">' +
            '      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="15 18 9 12 15 6"/></svg>' +
            '    </button>' +
            '    <span class="chat-panel-title" id="chatWidgetTitle">消息</span>' +
            '    <button class="chat-panel-close" id="chatWidgetClose" title="关闭">&times;</button>' +
            '  </div>' +
            '  <div id="chatWidgetItemBar" class="chat-item-bar">' +
            '    <span>📌 关联：</span><a id="chatWidgetItemLink" href="#" target="_blank"></a>' +
            '  </div>' +
            '  <div id="chatWidgetTypeTabs" class="chat-widget-type-tabs">' +
            '    <button class="chat-widget-type-tab active" data-type="lost_found">失物招领</button>' +
            '    <button class="chat-widget-type-tab" data-type="goods">二手市场</button>' +
            '  </div>' +
            '  <div id="chatWidgetMessages" class="chat-messages"></div>' +
            '  <div id="chatWidgetContacts" class="chat-contact-list show"></div>' +
            '  <div id="chatWidgetInputArea" class="chat-input-area">' +
            '    <textarea id="chatWidgetInput" class="chat-input" rows="1" placeholder="输入消息..." disabled></textarea>' +
            '    <button id="chatWidgetSendBtn" class="chat-send-btn" disabled aria-label="发送">' +
            '      <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">' +
            '        <path d="M2 21l21-9L2 3v7l15 2-15 2v7z"/>' +
            '      </svg>' +
            '    </button>' +
            '  </div>' +
            '  <div id="chatWidgetListActions" class="chat-list-actions show">' +
            '    <button class="chat-list-btn" onclick="location.href=\'/chat/list\'">📋 查看全部消息</button>' +
            '  </div>' +
            '  <div id="chatWidgetActionOverlay" class="chat-widget-action-overlay"></div>' +
            '  <div id="chatWidgetActionSheet" class="chat-widget-action-sheet">' +
            '    <div class="chat-widget-action-header" id="chatWidgetActionTitle">操作</div>' +
            '    <button class="chat-widget-action-btn" id="chatWidgetActionPin">' +
            '      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="12" y1="17" x2="12" y2="22"/><path d="M5 17h14v-1.76a2 2 0 00-1.11-1.79l-1.78-.9A2 2 0 0115 10.76V6h1a2 2 0 000-4H8a2 2 0 000 4h1v4.76a2 2 0 01-1.11 1.79l-1.78.9A2 2 0 005 15.24V17z"/></svg>' +
            '      <span id="chatWidgetActionPinText">置顶聊天</span>' +
            '    </button>' +
            '    <button class="chat-widget-action-btn danger" id="chatWidgetActionDelete">' +
            '      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2"/></svg>' +
            '      <span>删除聊天</span>' +
            '    </button>' +
            '    <button class="chat-widget-action-cancel" id="chatWidgetActionCancel">取消</button>' +
            '  </div>' +
            '</div>';

        document.body.insertAdjacentHTML('beforeend', entryHTML + panelHTML);
        // 独立的 toast，不受面板开关影响
        if (!document.getElementById('chatToastStandalone')) {
            document.body.insertAdjacentHTML('beforeend',
                '<div id="chatToastStandalone" class="chat-toast-standalone"></div>');
        }
        cacheDom();
        bindEvents();
        updateBadgeFromStorage();
    }

    // ─── 事件绑定 ───
    function bindEvents() {
        // 浮动按钮：开关面板
        $entry.addEventListener('click', function () {
            if ($panel.classList.contains('open')) {
                closePanel();
            } else {
                openPanel();
            }
        });

        // 关闭按钮
        _sel('chatWidgetClose').addEventListener('click', closePanel);

        // 返回按钮：对话 → 联系人列表
        $headerBack.addEventListener('click', function () {
            activeConvId = null;
            showContactList();
        });

        // 发送按钮
        $sendBtn.addEventListener('click', sendMessage);

        // 回车发送（Shift+Enter 换行）
        $input.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
            }
        });

        // 自动调整输入框高度
        $input.addEventListener('input', function () {
            this.style.height = 'auto';
            this.style.height = Math.min(this.scrollHeight, 80) + 'px';
        });

        // 类型切换标签
        if ($typeTabs) {
            $typeTabs.querySelectorAll('.chat-widget-type-tab').forEach(function(tab) {
                tab.addEventListener('click', function() {
                    var type = this.dataset.type;
                    if (type === currentWidgetType) return;
                    currentWidgetType = type;
                    $typeTabs.querySelectorAll('.chat-widget-type-tab').forEach(function(t) {
                        t.classList.toggle('active', t.dataset.type === type);
                    });
                    renderContactList();
                });
            });
        }

        // ESC 关闭面板
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && $panel.classList.contains('open')) {
                closePanel();
            }
        });

        // ── 操作菜单事件 ──
        $actionOverlay.addEventListener('click', hideActionSheet);
        $actionCancelBtn.addEventListener('click', hideActionSheet);

        $actionPinBtn.addEventListener('click', function () {
            if (!actionConvId) return;
            var stored = getStoredConversations();
            var c = stored[actionConvId];
            var currentlyPinned = !!(c && c.is_pinned);
            var url = '/chat/' + actionConvId + '/' + (currentlyPinned ? 'unpin' : 'pin');
            fetch(url, { method: 'POST' })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.success) {
                        if (c) {
                            c.is_pinned = currentlyPinned ? 0 : 1;
                            saveConversation(actionConvId, c);
                        }
                        hideActionSheet();
                        renderContactList();
                    }
                })
                .catch(function () {});
        });

        $actionDelBtn.addEventListener('click', async function () {
            if (!actionConvId) return;
            if (!await showConfirm('确定删除该聊天？', {title: '删除聊天', icon: 'trash', danger: true})) return;
            fetch('/chat/' + actionConvId, { method: 'DELETE' })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.success) {
                        removeConversation(actionConvId);
                        hideActionSheet();
                        if (activeConvId === actionConvId) {
                            activeConvId = null;
                            showContactList();
                        } else {
                            renderContactList();
                        }
                    }
                })
                .catch(function () {});
        });
    }

    // ── 操作菜单 ──
    function showActionSheet(convId, otherName, isPinned) {
        actionConvId = convId;
        $actionTitle.textContent = otherName || '操作';
        $actionPinText.textContent = isPinned ? '取消置顶' : '置顶聊天';
        $actionOverlay.classList.add('show');
        $actionSheet.classList.add('show');
    }

    function hideActionSheet() {
        $actionOverlay.classList.remove('show');
        $actionSheet.classList.remove('show');
        actionConvId = null;
    }

    // ─── 面板开关 ───
    function openPanel() {
        $panel.classList.add('open');
        if (activeConvId) {
            showChatView();
            loadMessages();
            startPolling();
        } else {
            showContactList();
        }
    }

    function closePanel() {
        $panel.classList.remove('open');
        stopPolling();
    }

    // ─── 视图切换 ───
    function showContactList() {
        activeConvId = null;
        $messages.classList.remove('show');
        $messages.innerHTML = '';
        $contacts.classList.add('show');
        $inputArea.classList.remove('show');
        $listActions.classList.add('show');
        $input.disabled = true;
        $sendBtn.disabled = true;
        $headerTitle.textContent = '消息';
        $headerBack.classList.remove('show');
        $itemBar.classList.remove('show');
        if ($typeTabs) $typeTabs.classList.add('show');
        stopPolling();
        renderContactList();
        syncPinStates();
    }

    function showChatView() {
        $contacts.classList.remove('show');
        $listActions.classList.remove('show');
        $messages.classList.add('show');
        $inputArea.classList.add('show');
        $input.disabled = false;
        $sendBtn.disabled = false;
        $headerBack.classList.add('show');
        $headerTitle.textContent = activeOtherName || '聊天';
        if ($typeTabs) $typeTabs.classList.remove('show');
        setTimeout(function () { $input.focus(); }, 100);
    }

    // ─── 联系人列表 ───
    function getStoredConversations() {
        try {
            var raw = localStorage.getItem(STORAGE_KEY);
            return raw ? JSON.parse(raw) : {};
        } catch (e) {
            return {};
        }
    }

    function saveConversation(convId, data) {
        var all = getStoredConversations();
        all[convId] = Object.assign(all[convId] || {}, data);
        localStorage.setItem(STORAGE_KEY, JSON.stringify(all));
    }

    function removeConversation(convId) {
        var all = getStoredConversations();
        delete all[convId];
        localStorage.setItem(STORAGE_KEY, JSON.stringify(all));
    }

    function syncPinStates() {
        fetch('/chat/api/conversations')
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (!data || !data.length) return;
                var all = getStoredConversations();
                var changed = false;
                data.forEach(function (c) {
                    var st = c.source_type || 'direct';
                    if (all[c.id]) {
                        // 更新已有会话
                        var serverPinned = c.is_pinned ? 1 : 0;
                        if (all[c.id].is_pinned !== serverPinned) {
                            all[c.id].is_pinned = serverPinned;
                            changed = true;
                        }
                        if (all[c.id].source_type !== st) {
                            all[c.id].source_type = st;
                            changed = true;
                        }
                        if (c.last_msg && all[c.id].last_msg !== c.last_msg) {
                            all[c.id].last_msg = c.last_msg;
                            all[c.id].last_time = c.last_msg_time;
                            changed = true;
                        }
                    } else {
                        // 新增会话（通过页面跳转创建的，本地还没有记录）
                        all[c.id] = {
                            other_name: c.other_name || '对方',
                            source_type: st,
                            item_id: c.item_id,
                            last_msg: c.last_msg || '',
                            last_time: c.last_msg_time || c.created_at || '',
                            is_pinned: c.is_pinned ? 1 : 0,
                            unread: 0
                        };
                        changed = true;
                    }
                });
                if (changed) {
                    localStorage.setItem(STORAGE_KEY, JSON.stringify(all));
                    renderContactList();
                }
            })
            .catch(function () {});
    }

    function renderContactList() {
        var all = getStoredConversations();
        var ids = Object.keys(all).filter(function(id) {
            var st = all[id].source_type || 'direct';
            if (currentWidgetType === 'lost_found') return st === 'lost_found' || st === 'direct';
            if (currentWidgetType === 'goods') return st === 'goods';
            return true;
        });
        if (ids.length === 0) {
            $contacts.innerHTML =
                '<div class="chat-empty">' +
                '  <span class="chat-empty-icon">💬</span>' +
                '  <span class="chat-empty-title">暂无聊天记录</span>' +
                '  <span class="chat-empty-desc">在失物详情或商品详情页<br>点击"联系"按钮发起聊天</span>' +
                '</div>';
            updateBadgeFromStorage();
            return;
        }

        // 置顶优先，再按最近时间排序
        ids.sort(function (a, b) {
            var pa = all[a].is_pinned ? 1 : 0;
            var pb = all[b].is_pinned ? 1 : 0;
            if (pa !== pb) return pb - pa;
            var ta = all[a].last_time || '';
            var tb = all[b].last_time || '';
            return tb.localeCompare(ta);
        });

        $contacts.innerHTML = ids.map(function (id) {
            var c = all[id];
            var preview = (c.last_msg || '').substring(0, 30);
            if (c.last_msg && c.last_msg.length > 30) preview += '...';
            var timeStr = (c.last_time || '').substring(5, 16) || '';
            var badgeHTML = c.unread > 0
                ? '<span class="chat-contact-badge">' + (c.unread > 99 ? '99+' : c.unread) + '</span>'
                : '';
            var initial = (c.other_name || '对')[0];
            var pinClass = c.is_pinned ? ' pinned' : '';
            var pinIcon = c.is_pinned ? '<span class="chat-contact-pin">📌</span>' : '';
            var st = c.source_type || 'direct';
            var typeLabel = st === 'goods' ? '二手' : '失物';
            var typeClass = st === 'goods' ? 'type-goods' : '';
            return (
                '<div class="chat-contact-item' + pinClass + '" data-conv-id="' + id + '" data-pinned="' + (c.is_pinned ? '1' : '0') + '">' +
                '  <div class="chat-contact-avatar">' + _esc(initial) + '</div>' +
                '  <div class="chat-contact-info">' +
                '    <div class="chat-contact-name">' + pinIcon + _esc(c.other_name || '对方') + '<span class="chat-widget-type-tag ' + typeClass + '">' + typeLabel + '</span></div>' +
                '    <div class="chat-contact-preview">' + _esc(preview || '点击开始聊天') + '</div>' +
                '  </div>' +
                '  <div class="chat-contact-meta">' +
                '    <div class="chat-contact-time">' + _esc(timeStr) + '</div>' +
                '    ' + badgeHTML +
                '  </div>' +
                '</div>'
            );
        }).join('');

        // 绑定点击 + 长按事件
        $contacts.querySelectorAll('.chat-contact-item').forEach(function (el) {
            el.addEventListener('click', function () {
                if (longPressFired) return;
                var convId = parseInt(this.dataset.convId);
                var stored = getStoredConversations()[convId];
                openConversation(convId, stored ? stored.other_name : '对方', stored ? stored.item_id : null);
            });

            // 长按
            el.addEventListener('touchstart', function () {
                longPressFired = false;
                longPressTarget = this;
                longPressTimer = setTimeout(function () {
                    longPressFired = true;
                    if (longPressTarget) {
                        longPressTarget.classList.add('longpress-active');
                    }
                }, LONG_PRESS_MS);
            }, { passive: true });

            el.addEventListener('touchend', function () {
                clearTimeout(longPressTimer);
                if (longPressTarget) {
                    longPressTarget.classList.remove('longpress-active');
                }
                if (longPressFired && longPressTarget === this) {
                    _triggerWidgetAction(this);
                    longPressFired = false;
                }
                longPressTarget = null;
            });

            el.addEventListener('touchmove', function () {
                clearTimeout(longPressTimer);
                longPressFired = false;
                if (longPressTarget) {
                    longPressTarget.classList.remove('longpress-active');
                }
                longPressTarget = null;
            });

            el.addEventListener('mousedown', function (e) {
                if (e.button !== 0) return;
                longPressFired = false;
                longPressTarget = this;
                longPressTimer = setTimeout(function () {
                    longPressFired = true;
                    if (longPressTarget) {
                        longPressTarget.classList.add('longpress-active');
                    }
                }, LONG_PRESS_MS);
            });

            el.addEventListener('mouseup', function () {
                clearTimeout(longPressTimer);
                if (longPressTarget) {
                    longPressTarget.classList.remove('longpress-active');
                }
                if (longPressFired && longPressTarget === this) {
                    _triggerWidgetAction(this);
                    longPressFired = false;
                    longPressTarget = null;
                }
            });

            el.addEventListener('mouseleave', function () {
                clearTimeout(longPressTimer);
                longPressFired = false;
                if (longPressTarget) {
                    longPressTarget.classList.remove('longpress-active');
                }
                longPressTarget = null;
            });
        });

        updateBadgeFromStorage();
    }

    function _triggerWidgetAction(el) {
        var convId = parseInt(el.dataset.convId);
        var isPinned = el.dataset.pinned === '1';
        var stored = getStoredConversations()[convId];
        var otherName = stored ? stored.other_name : '对方';
        showActionSheet(convId, otherName, isPinned);
    }

    function updateBadgeFromStorage() {
        var all = getStoredConversations();
        var total = 0;
        Object.keys(all).forEach(function (id) {
            total += all[id].unread || 0;
        });
        unreadTotal = total;
        if (total > 0) {
            $badge.textContent = total > 99 ? '99+' : total;
            $badge.classList.add('show');
        } else {
            $badge.classList.remove('show');
        }
    }

    // ─── 对话操作 ───
    function openConversation(convId, otherName, itemId) {
        activeConvId = convId;
        activeOtherName = otherName;
        lastMsgId = 0;

        // 清除该会话的未读
        var stored = getStoredConversations();
        if (stored[convId]) {
            stored[convId].unread = 0;
            localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
        }

        showChatView();
        loadMessages();
        startPolling();

        // 显示关联物品条
        if (itemId) {
            $itemBar.classList.add('show');
            $itemLink.textContent = '物品 #' + itemId;
            $itemLink.href = '#';
        } else {
            $itemBar.classList.remove('show');
        }
    }

    function loadMessages() {
        if (!activeConvId) return;
        $messages.innerHTML = '<div class="chat-loading"><span class="chat-loading-dot"></span><span class="chat-loading-dot"></span><span class="chat-loading-dot"></span></div>';

        fetch('/chat/' + activeConvId + '/messages')
            .then(function (r) {
                if (!r.ok) throw new Error('加载失败');
                return r.json();
            })
            .then(function (msgs) {
                if (msgs && msgs.length > 0) {
                    lastMsgId = msgs[msgs.length - 1].id;
                }
                renderMessages(msgs || []);
            })
            .catch(function (err) {
                $messages.innerHTML = '<div class="chat-empty"><span class="chat-empty-icon">⚠️</span><span>加载消息失败</span></div>';
                console.error('ChatWidget: 加载消息失败', err);
            });
    }

    function renderMessages(msgs) {
        $messages.innerHTML = '';
        if (!msgs || msgs.length === 0) {
            $messages.innerHTML =
                '<div class="chat-empty">' +
                '  <span class="chat-empty-icon">💬</span>' +
                '  <span>发送第一条消息开始对话</span>' +
                '</div>';
            return;
        }

        var lastDate = '';
        msgs.forEach(function (m) {
            var d = (m.created_at || '').substring(0, 10);
            if (d && d !== lastDate) {
                $messages.appendChild(_createDivider(d));
                lastDate = d;
            }
            $messages.appendChild(_createBubble(m));
        });
        _scrollBottom();
    }

    function _createDivider(text) {
        var div = document.createElement('div');
        div.className = 'chat-divider';
        div.textContent = text;
        return div;
    }

    function _createBubble(m) {
        var isMine = (m.sender_uid === _myUid());
        var div = document.createElement('div');
        div.className = 'chat-bubble ' + (isMine ? 'self' : 'other');
        div.innerHTML =
            '<div>' + _esc(m.content) + '</div>' +
            '<div class="chat-msg-time">' + _esc((m.created_at || '').substring(11, 16)) + '</div>';
        return div;
    }

    function appendMessages(newMsgs, isOptimistic) {
        newMsgs.forEach(function (m) {
            if (isOptimistic || m.id > lastMsgId) {
                $messages.appendChild(_createBubble(m));
                // 只有服务端消息才更新 lastMsgId，避免乐观消息的 Date.now() ID 污染轮询判断
                if (!isOptimistic) {
                    lastMsgId = m.id;
                }
                // 更新本地存储
                var stored = getStoredConversations();
                if (stored[activeConvId]) {
                    stored[activeConvId].last_msg = m.content;
                    stored[activeConvId].last_time = m.created_at;
                    localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
                }
            }
        });
        if (newMsgs.length > 0) _scrollBottom();
    }

    function sendMessage() {
        var content = $input.value.trim();
        if (!content || !activeConvId) return;

        $sendBtn.disabled = true;

        fetch('/chat/' + activeConvId + '/send', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content: content })
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data.error) {
                    _showPanelToast(data.error);
                    pendingOptimisticContent = null;
                    return;
                }
                $input.value = '';
                $input.style.height = 'auto';
                // 乐观追加自己发送的消息
                var now = new Date();
                var timeStr = now.getFullYear() + '-' +
                    String(now.getMonth() + 1).padStart(2, '0') + '-' +
                    String(now.getDate()).padStart(2, '0') + ' ' +
                    String(now.getHours()).padStart(2, '0') + ':' +
                    String(now.getMinutes()).padStart(2, '0') + ':' +
                    String(now.getSeconds()).padStart(2, '0');
                pendingOptimisticContent = content;
                appendMessages([{
                    id: Date.now(),
                    sender_uid: _myUid(),
                    content: content,
                    created_at: timeStr
                }], true);
                // 用服务端返回的真实 message_id 更新 lastMsgId，防止轮询重复拉取
                if (data.message_id) {
                    lastMsgId = data.message_id;
                }
                setTimeout(function() { pendingOptimisticContent = null; }, 3000);
                // 更新存储
                saveConversation(activeConvId, {
                    other_name: activeOtherName,
                    last_msg: content,
                    last_time: timeStr
                });
                $input.focus();
            })
            .catch(function () {
                pendingOptimisticContent = null;
                _showPanelToast('发送失败，请重试');
            })
            .finally(function () {
                $sendBtn.disabled = false;
            });
    }

    // ─── 轮询 ───
    function startPolling() {
        stopPolling();
        pollTimer = setInterval(function () {
            if (!activeConvId || !$panel.classList.contains('open')) return;

            fetch('/chat/' + activeConvId + '/messages')
                .then(function (r) { return r.json(); })
                .then(function (msgs) {
                    if (!msgs || !msgs.length) return;
                    var myUid = _myUid();
                    var newMsgs = msgs.filter(function (m) {
                        if (m.id <= lastMsgId) return false;
                        // 去重：跳过与乐观发送内容相同且发送者是自己的消息
                        if (pendingOptimisticContent && m.sender_uid === myUid && m.content === pendingOptimisticContent) return false;
                        return true;
                    });
                    if (newMsgs.length > 0) {
                        appendMessages(newMsgs);
                    }
                })
                .catch(function () {});
        }, POLL_INTERVAL);
    }

    function stopPolling() {
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
    }

    // ─── 工具函数 ───
    function _scrollBottom() {
        setTimeout(function () {
            if ($messages) $messages.scrollTop = $messages.scrollHeight;
        }, 80);
    }

    function _myUid() {
        return typeof CURRENT_UID !== 'undefined' ? CURRENT_UID : 0;
    }

    function _esc(s) {
        if (!s && s !== 0) return '';
        var d = document.createElement('div');
        d.textContent = String(s);
        return d.innerHTML;
    }

    function _showPanelToast(msg) {
        var toast = document.getElementById('chatToastStandalone');
        if (!toast) {
            toast = _sel('chatWidgetToast');
        }
        if (!toast) {
            showToast(msg, 'error');
            return;
        }
        toast.textContent = msg;
        toast.classList.add('show');
        setTimeout(function () { toast.classList.remove('show'); }, 2500);
    }

    // ─── 公开 API ───
    return {
        /** 页面初始化时调用，创建浮动聊天入口 */
        init: function () {
            if (_myUid() > 0) init();
        },

        /**
         * 通过物品 ID 发起聊天（创建/获取会话并打开）
         * @param {number} itemId     - lost_id 或 found_id 或 goods_id
         * @param {string} otherName  - 对方用户名（用于显示）
         * @param {string} sourceType - 'lost_found' | 'goods'（用于分类筛选）
         */
        openWithItem: function (itemId, otherName, sourceType) {
            if (!itemId) return;
            if (!$panel) init();

            fetch('/chat/api/start/' + itemId)
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    if (data.success) {
                        var convId = data.conv_id;
                        saveConversation(convId, {
                            other_name: otherName || '对方',
                            item_id: itemId,
                            source_type: sourceType || 'direct',
                            last_time: new Date().toISOString().replace('T', ' ').substring(0, 19)
                        });
                        openConversation(convId, otherName, itemId);
                        if (!$panel.classList.contains('open')) {
                            openPanel();
                        }
                    } else {
                        _showPanelToast(data.message || '发起聊天失败');
                    }
                })
                .catch(function () {
                    _showPanelToast('网络错误，请重试');
                });
        },

        /**
         * 直接打开指定会话
         * @param {number} convId
         * @param {string} otherName
         */
        openConversation: function (convId, otherName) {
            if (!convId) return;
            if (!$panel) init();
            openConversation(convId, otherName || '对方');
            openPanel();
        },

        /** 打开联系人列表 */
        openList: function () {
            if (!$panel) init();
            showContactList();
            openPanel();
        },

        /** 关闭面板 */
        close: closePanel,

        /** 在外部代码中将新会话注册到本地存储 */
        registerConversation: function (convId, data) {
            saveConversation(convId, data);
            updateBadgeFromStorage();
        }
    };
})();
