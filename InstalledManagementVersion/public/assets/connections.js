'use strict';

let connectionAdminEnabled = false;
let connectionRefreshPending = false;

function setConnectionAdmin(enabled) {
    connectionAdminEnabled = enabled === true;
    document.querySelector('#connectionAdmin').hidden = !connectionAdminEnabled;
    if (!connectionAdminEnabled) document.querySelector('#connectionRows').replaceChildren();
    else void refreshConnections();
}

async function connectionAction(payload) {
    const response = await authenticatedFetch('api.php', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || '접속 관리 요청에 실패했습니다.');
}

async function refreshConnections() {
    if (!connectionAdminEnabled || connectionRefreshPending) return;
    connectionRefreshPending = true;
    const message = document.querySelector('#connectionMessage');
    try {
        const response = await authenticatedFetch('api.php?action=connections', { cache: 'no-store' });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || '접속 목록을 불러오지 못했습니다.');
        if (!connectionAdminEnabled) return;
        document.querySelector('#connectionCounts').textContent = `로그인 ${result.login_count} / ${result.login_limit} · 활동 중 ${result.active_count} / ${result.active_limit}`;
        const body = document.querySelector('#connectionRows');
        body.replaceChildren();
        const ownIp = result.connections.find(row => row.current)?.ip;
        const entries = [...result.connections, ...result.blocked_ips.map(row => ({ ...row, blocked: true }))];
        for (const entry of entries) {
            const row = document.createElement('tr');
            for (const value of [entry.ip, entry.blocked ? '접속 금지' : `${entry.active ? '활동 중' : '대기'}${entry.is_admin ? ' · 관리자' : ''}${entry.current ? ' · 현재 세션' : ''}`,
                entry.last_active ? new Date(entry.last_active * 1000).toLocaleString('ko-KR') : '—']) {
                const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
            }
            const disconnectCell = document.createElement('td');
            if (!entry.blocked) {
                const button = document.createElement('button');
                button.type = 'button'; button.className = 'secondary-button'; button.textContent = '강제 해제';
                button.addEventListener('click', async () => {
                    if (!window.confirm(`${entry.ip}${entry.current ? ' (현재 세션)' : ''}의 이 세션을 해제할까요? 다시 로그인할 수 있습니다.`)) return;
                    button.disabled = true;
                    try {
                        await connectionAction({ action: 'disconnect_session', id: entry.id });
                        if (entry.current) showLogin('현재 접속을 해제했습니다.');
                        else await refreshConnections();
                    } catch (error) { message.textContent = error.message; button.disabled = false; }
                });
                disconnectCell.append(button);
            }
            row.append(disconnectCell);
            const blockCell = document.createElement('td');
            const checkbox = document.createElement('input'); checkbox.type = 'checkbox'; checkbox.checked = Boolean(entry.blocked);
            checkbox.setAttribute('aria-label', `${entry.ip} 접속 금지`);
            checkbox.disabled = entry.ip === ownIp;
            if (checkbox.disabled) checkbox.title = '현재 관리자와 같은 IP는 차단할 수 없습니다.';
            checkbox.addEventListener('change', async () => {
                const blocked = checkbox.checked;
                if (blocked && !window.confirm(`${entry.ip}의 모든 접속을 해제하고 재접속을 금지할까요? 같은 공유기 사용자가 모두 차단될 수 있습니다.`)) { checkbox.checked = false; return; }
                checkbox.disabled = true;
                try { await connectionAction({ action: 'block_ip', ip: entry.ip, blocked }); await refreshConnections(); }
                catch (error) { message.textContent = error.message; checkbox.checked = !blocked; checkbox.disabled = false; }
            });
            blockCell.append(checkbox); row.append(blockCell); body.append(row);
        }
        message.textContent = '';
    } catch (error) { message.textContent = error.message; }
    finally { connectionRefreshPending = false; }
}

document.querySelector('#refreshConnections').addEventListener('click', refreshConnections);
let connectionCheckPending = false;
setInterval(async () => {
    if (loginPanel.hidden === false || connectionCheckPending) return;
    connectionCheckPending = true;
    try {
        // Passive polling never reserves an activity slot or extends a login.
        const response = await authenticatedFetch('api.php?action=session', { cache: 'no-store' });
        const result = await response.json();
        if (response.ok && !result.authenticated) showLogin('접속이 해제되었거나 세션이 만료되었습니다.', true);
        else if (response.ok && connectionAdminEnabled) await refreshConnections();
    } catch (_) { /* Temporary network failures do not discard the form. */ }
    finally { connectionCheckPending = false; }
}, 15000);
