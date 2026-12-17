let ws = null;
let reconnectAttempts = 0;
let reconnectTimer = null;

// A fragment never belongs to the HTTP request. Discard it before connecting.
let invitation = window.location.hash.slice(1);
const sessionKey = "voxgo.mobile.session";
let credential = "";
if (invitation) {
    history.replaceState(null, "", window.location.pathname);
} else {
    try { credential = sessionStorage.getItem(sessionKey) || ""; } catch {}
}

function storeSession(value) {
    credential = value;
    try {
        if (value) sessionStorage.setItem(sessionKey, value);
        else sessionStorage.removeItem(sessionKey);
    } catch {} // Private browsing can restrict storage. Reconnect in memory.
}

function showPairingHelp() {
    invitation = "";
    storeSession("");
    clearTranslations();
    updateStatus("disconnected", "等待配对");
    document.querySelector(".controls").hidden = true;
    document.getElementById("emptyState").textContent = "在电脑浮窗中开启手机字幕\n用手机扫描一次性二维码";
    document.getElementById("lastUpdate").textContent = "—";
    updateConnectionInfo("二维码失效时，请在电脑上重新生成。");
}

const maxReconnectAttempts = 10;
const reconnectDelay = 3000;

function connect() {
    clearTimeout(reconnectTimer);
    if (!invitation && !credential) {
        showPairingHelp();
        return;
    }
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const host = window.location.host;
    const wsUrl = `${protocol}//${host}/ws`;

    document.querySelector(".controls").hidden = false;
    updateStatus("disconnected", "连接中");
    ws = new WebSocket(wsUrl);

    ws.onopen = function () {
        updateConnectionInfo("正在验证配对…");
        ws.send(JSON.stringify(invitation
            ? { type: "pair", token: invitation }
            : { type: "resume", token: credential }));
    };

    ws.onmessage = function (event) {
        let data;
        try {
            data = JSON.parse(event.data);
        } catch (error) {
            console.error("无法解析 WebSocket 消息:", error);
            return;
        }

        if (data.type === "translation") {
            addTranslation(data);
            updateLastUpdate();
        } else if (data.type === "connected") {
            invitation = "";
            storeSession(data.session);
            reconnectAttempts = 0;
            updateStatus("connected", "已连接");
            updateConnectionInfo("已配对，可在电脑端关闭");
        }
    };

    ws.onerror = function (event) {
        console.error("WebSocket 错误:", event);
        updateStatus("disconnected", "连接错误");
    };

    ws.onclose = function (event) {
        if (event.code === 4403 || event.code === 1012) {
            showPairingHelp();
            return;
        }
        console.log("WebSocket 连接关闭");
        updateStatus("disconnected", "连接断开");

        if (reconnectAttempts < maxReconnectAttempts) {
            reconnectAttempts += 1;
            const delay = reconnectDelay * Math.min(reconnectAttempts, 5);
            console.log(`将在 ${delay}ms 后重连... (尝试 ${reconnectAttempts}/${maxReconnectAttempts})`);
            updateConnectionInfo("连接断开，正在重连…");
            reconnectTimer = setTimeout(connect, delay);
        } else {
            updateConnectionInfo("连接断开，可手动重新连接");
        }
    };
}

function addTranslation(data) {
    const container = document.getElementById("translationContainer");
    const emptyState = document.getElementById("emptyState");

    if (emptyState) {
        emptyState.remove();
    }

    const item = document.createElement("div");
    item.className = "translation-item";
    item.innerHTML = `
        <div class="translated">${escapeHtml(data.translated || "")}</div>
        <div class="original">${escapeHtml(data.original || "")}</div>
        <div class="timestamp">${formatTime(data.timestamp || Date.now() / 1000)}</div>
    `;

    // A slower provider response belongs below any newer caption already shown.
    let before = container.firstChild;
    if (Number.isSafeInteger(data.sequence)) {
        item.dataset.sequence = String(data.sequence);
        before = Array.from(container.children).find(
            node => !node.dataset.sequence || Number(node.dataset.sequence) < data.sequence
        ) || null;
    }
    container.insertBefore(item, before);

    const items = container.querySelectorAll(".translation-item");
    if (items.length > 20) {
        container.removeChild(items[items.length - 1]);
    }

    if (item === container.firstChild) container.scrollTop = 0;
}

function clearTranslations() {
    const container = document.getElementById("translationContainer");
    container.innerHTML = '<p class="empty-state" id="emptyState">等待翻译结果…</p>';
}

function reconnect() {
    if (ws) {
        ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null;
        ws.close();
        ws = null;
    }
    reconnectAttempts = 0;
    connect();
}

function updateStatus(status, text) {
    const statusEl = document.getElementById("status");
    statusEl.className = `status ${status}`;
    statusEl.textContent = text;
}

function updateConnectionInfo(text) {
    document.getElementById("connectionInfo").textContent = text;
}

function updateLastUpdate() {
    const now = new Date();
    document.getElementById("lastUpdate").textContent = now.toLocaleTimeString("zh-CN");
}

function formatTime(timestamp) {
    const date = new Date(timestamp * 1000);
    return date.toLocaleTimeString("zh-CN");
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
}

window.addEventListener("load", function () {
    document.getElementById("clearButton").addEventListener("click", () => {
        if (credential) clearTranslations();
        else showPairingHelp();
    });
    document.getElementById("reconnectButton").addEventListener("click", reconnect);
    connect();
});

window.addEventListener("hashchange", function () {
    if (!window.location.hash) return;
    invitation = window.location.hash.slice(1);
    history.replaceState(null, "", window.location.pathname);
    storeSession("");
    clearTranslations();
    reconnect();
});

window.addEventListener("beforeunload", function () {
    clearTimeout(reconnectTimer);
    if (ws) {
        ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null;
        ws.close();
    }
});
