/**
 * 404 Has Found — 用户聊天 Widget
 *
 * 提供失主↔拾到者、买家↔卖家之间的即时通讯功能。
 * 基于 jfoot/blueprints/chat.py 后端API，纯前端实现。
 *
 * 后端 API：
 *   GET  /chat/start/<item_id>  → 302 重定向到 /chat/<conv_id>
 *   GET  /chat/<conv_id>/messages → JSON 消息列表
 *   POST /chat/<conv_id>/send     → 发送消息 (JSON: {content})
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

    // ─── DOM 缓存 ───
    var $panel, $entry, $badge, $messages, $contacts, $input, $sendBtn;
    var $headerTitle, $headerBack, $itemBar, $itemLink;
    var $inputArea, $listActions;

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
            '    <button class="chat-list-btn" onclick="location.href=\'/lost/page\'">🔍 去失物页面找人聊聊</button>' +
            '  </div>' +
            '  <div class="chat-toast" id="chatWidgetToast"></div>' +
            '</div>';

        document.body.insertAdjacentHTML('beforeend', entryHTML + panelHTML);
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

        // ESC 关闭面板
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' && $panel.classList.contains('open')) {
                closePanel();
            }
        });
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
        stopPolling();
        renderContactList();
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

    function renderContactList() {
        var all = getStoredConversations();
        var ids = Object.keys(all);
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

        // 按最近时间排序
        ids.sort(function (a, b) {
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
            return (
                '<div class="chat-contact-item" data-conv-id="' + id + '">' +
                '  <div class="chat-contact-avatar">' + _esc(initial) + '</div>' +
                '  <div class="chat-contact-info">' +
                '    <div class="chat-contact-name">' + _esc(c.other_name || '对方') + '</div>' +
                '    <div class="chat-contact-preview">' + _esc(preview || '点击开始聊天') + '</div>' +
                '  </div>' +
                '  <div class="chat-contact-meta">' +
                '    <div class="chat-contact-time">' + _esc(timeStr) + '</div>' +
                '    ' + badgeHTML +
                '  </div>' +
                '</div>'
            );
        }).join('');

        // 绑定点击事件
        $contacts.querySelectorAll('.chat-contact-item').forEach(function (el) {
            el.addEventListener('click', function () {
                var convId = parseInt(this.dataset.convId);
                var stored = getStoredConversations()[convId];
                openConversation(convId, stored ? stored.other_name : '对方', stored ? stored.item_id : null);
            });
        });

        updateBadgeFromStorage();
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

    function appendMessages(newMsgs) {
        newMsgs.forEach(function (m) {
            if (m.id > lastMsgId) {
                $messages.appendChild(_createBubble(m));
                lastMsgId = m.id;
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
                appendMessages([{
                    id: Date.now(),
                    sender_uid: _myUid(),
                    content: content,
                    created_at: timeStr
                }]);
                // 更新存储
                saveConversation(activeConvId, {
                    other_name: activeOtherName,
                    last_msg: content,
                    last_time: timeStr
                });
                $input.focus();
            })
            .catch(function () {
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
                    var newMsgs = msgs.filter(function (m) { return m.id > lastMsgId; });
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
        var toast = _sel('chatWidgetToast');
        if (!toast) return;
        toast.textContent = msg;
        toast.classList.add('show');
        setTimeout(function () { toast.classList.remove('show'); }, 2000);
    }

    // ─── 公开 API ───
    return {
        /** 页面初始化时调用，创建浮动聊天入口 */
        init: function () {
            if (_myUid() > 0) init();
        },

        /**
         * 通过物品 ID 发起聊天（创建/获取会话并打开）
         * @param {number} itemId   - lost_id 或 found_id 或 goods_id
         * @param {string} otherName - 对方用户名（用于显示）
         */
        openWithItem: function (itemId, otherName) {
            if (!itemId) return;
            if (!$panel) init();

            fetch('/chat/start/' + itemId, { redirect: 'manual' })
                .then(function (resp) {
                    if (resp.status === 302 || resp.status === 301) {
                        var location = resp.headers.get('Location') || '';
                        var match = location.match(/\/chat\/(\d+)/);
                        if (match) {
                            var convId = parseInt(match[1]);
                            saveConversation(convId, {
                                other_name: otherName || '对方',
                                item_id: itemId,
                                last_time: new Date().toISOString().replace('T', ' ').substring(0, 19)
                            });
                            openConversation(convId, otherName, itemId);
                            if (!$panel.classList.contains('open')) {
                                openPanel();
                            }
                            return;
                        }
                    }
                    // 未登录或其他错误 → 跳转到登录
                    if (resp.status === 302 || resp.redirected) {
                        window.location.href = '/auth/login';
                    } else {
                        _showPanelToast('发起聊天失败');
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
