// Regional anchors are schematic. Address counts are grouped by province, not geocoded.
const moduleMapRegions = [
    ['서울', ['서울', '서울시', '서울특별시'], 126.98, 37.57, 0, 16],
    ['인천', ['인천', '인천시', '인천광역시'], 126.70, 37.46, 0, 62],
    ['경기', ['경기', '경기도'], 127.25, 37.30, 0, 108],
    ['충남', ['충남', '충청남도'], 126.80, 36.60, 0, 154],
    ['세종', ['세종', '세종시', '세종특별자치시'], 127.29, 36.48, 0, 200],
    ['대전', ['대전', '대전시', '대전광역시'], 127.38, 36.35, 0, 246],
    ['전북', ['전북', '전라북도', '전북특별자치도'], 127.10, 35.72, 0, 292],
    ['광주', ['광주', '광주시', '광주광역시'], 126.85, 35.16, 0, 338],
    ['전남', ['전남', '전라남도'], 126.90, 34.75, 0, 384],
    ['강원', ['강원', '강원도', '강원특별자치도'], 128.25, 37.75, 325, 16],
    ['충북', ['충북', '충청북도'], 127.75, 36.80, 325, 62],
    ['경북', ['경북', '경상북도'], 128.75, 36.35, 325, 108],
    ['대구', ['대구', '대구시', '대구광역시'], 128.60, 35.87, 325, 154],
    ['울산', ['울산', '울산시', '울산광역시'], 129.31, 35.54, 325, 200],
    ['부산', ['부산', '부산시', '부산광역시'], 129.07, 35.18, 325, 246],
    ['경남', ['경남', '경상남도'], 128.10, 35.30, 325, 292],
    ['제주', ['제주', '제주도', '제주시', '제주특별자치도'], 126.53, 33.38, 325, 384],
];

function moduleMapRegion(address) {
    const first = String(address || '').trim().replace(/^대한민국\s+/, '').split(/\s+/)[0];
    return moduleMapRegions.find(region => region[1].includes(first))?.[0] || '주소 미분류';
}

const moduleMapStatuses = [
    ['작업중', 'in-progress'], ['방문예정', 'planned'], ['작업완료', 'complete'],
    ['작업보류', 'on-hold'], ['작업실패', 'failed'], ['기타', 'other'],
];

function moduleMapData(records) {
    const groups = new Map([...moduleMapRegions.map(region => region[0]), '주소 미분류']
        .map(name => [name, { name, installed: 0, stored: 0, total: 0, records: 0, completed: 0, inProgress: 0, addresses: new Map() }]));
    for (const record of records) {
        const address = String(record.address || '').trim() || '주소 미입력';
        const group = groups.get(moduleMapRegion(address));
        const installed = Math.max(0, Number(record.installed) || 0);
        const stored = Math.max(0, Number(record.stored) || 0);
        group.installed += installed;
        group.stored += stored;
        group.total += installed + stored;
        group.records += 1;
        const rawStatus = String(record.work_status || '방문예정').replace(/\s+/g, '');
        const status = moduleMapStatuses.some(([name]) => name === rawStatus) ? rawStatus : '기타';
        if (status === '작업완료') group.completed += 1;
        if (status === '작업중') group.inProgress += 1;
        const siteName = String(record.site_name || '').trim() || '국소명 미입력';
        const key = JSON.stringify([address, siteName]);
        const item = group.addresses.get(key) || { address, siteName, racks: new Map(), statuses: new Map(), installed: 0, stored: 0, total: 0, records: 0 };
        item.statuses.set(status, (item.statuses.get(status) || 0) + 1);
        item.recordIds ??= [];
        item.recordIds.push(Number(record.id));
        (record.module_counts || []).forEach((count, index) => {
            const rackName = record.rack_names?.[index] || `Rack ${String(index + 1).padStart(2, '0')}`;
            item.racks.set(rackName, (item.racks.get(rackName) || 0) + Math.max(0, Number(count) || 0));
        });
        item.installed += installed;
        item.stored += stored;
        item.total += installed + stored;
        item.records += 1;
        group.addresses.set(key, item);
    }
    return groups;
}

function moduleMapItemSummary(item) {
    const format = value => value.toLocaleString('ko-KR');
    const racks = [...item.racks].map(([name, count]) => `${name} ${format(count)}대`);
    return `총 ${format(item.total)}개 (${[...racks, `Rack 외 보관 모듈 수: ${format(item.stored)}대`].join(', ')})`;
}

function renderModuleMap(records, devices) {
    const get = id => document.getElementById(id);
    const device = get('moduleMapDevice');
    if (Array.isArray(devices) && Array.isArray(records)) {
        const selected = device.value;
        const names = new Set(['Door LCD', ...devices, ...records.map(record => record.device_name)]);
        device.replaceChildren(new Option('전체', ''), ...[...names].filter(Boolean).map(name => new Option(name, name)));
        device.value = selected === '' || names.has(selected) ? selected : 'Door LCD';
    }
    device.onchange = () => renderModuleMap(records);
    const canvas = get('moduleMapCanvas');
    const details = get('moduleMapDetails');
    const previous = details.dataset.region;
    const hideZeroControl = get('moduleMapHideZero');
    const hideZero = hideZeroControl.checked !== false;
    hideZeroControl.onchange = () => renderModuleMap(records);
    canvas.replaceChildren();
    details.hidden = true;
    get('moduleMapUnknown').hidden = true;
    get('moduleMapUnknown').className = 'module-map-unknown';
    get('moduleMapAddresses').replaceChildren();
    if (!Array.isArray(records)) {
        get('moduleMapTotal').textContent = '— 개';
        get('moduleMapMessage').textContent = '현황을 불러오지 못했습니다. 새로고침해 주세요.';
        return;
    }
    const filtered = device.value ? records.filter(record => record.device_name === device.value) : records;
    const groups = moduleMapData(filtered);
    const isVisible = group => !hideZero || group.total > 0;
    const format = value => value.toLocaleString('ko-KR');
    get('moduleMapTotal').textContent = `${format([...groups.values()].reduce((sum, group) => sum + group.total, 0))}개`;
    get('moduleMapMessage').textContent = filtered.length ? '지역을 누르면 설치장소별 수량과 작업상태를 볼 수 있습니다. 오렌지색 점멸은 작업중인 기록이 있는 지역입니다.' : '선택한 장비의 설치 기록이 없습니다.';
    const show = (name, open = true) => {
        const group = groups.get(name);
        details.dataset.region = name;
        details.hidden = false;
        details.open = open;
        get('moduleMapSelection').textContent = `${name} · ${format(group.total)}개 · ${format(group.records)}건`;
        const list = get('moduleMapAddresses');
        list.replaceChildren();
        for (const item of [...group.addresses.values()].sort((a, b) => b.total - a.total || a.address.localeCompare(b.address, 'ko'))) {
            const row = document.createElement('p');
            const heading = document.createElement('span');
            heading.className = 'module-map-site-heading';
            const site = document.createElement('strong');
            site.textContent = item.siteName;
            heading.append(site);
            for (const [status, className] of moduleMapStatuses) {
                const statusCount = item.statuses.get(status);
                if (!statusCount) continue;
                const badge = document.createElement('span');
                badge.className = `module-status-badge is-${className}`;
                badge.textContent = `${status}${item.statuses.size > 1 ? ` ${statusCount}건` : ''}`;
                badge.title = `${status} ${statusCount}건`;
                heading.append(badge);
            }
            const edit = document.createElement('button');
            edit.type = 'button';
            edit.className = 'module-map-edit';
            edit.textContent = '수정';
            edit.setAttribute('aria-label', `${item.siteName} 설치 기록 수정`);
            edit.addEventListener('click', () => editModuleMapSite(item, edit));
            heading.append(edit);
            const address = document.createElement('span');
            address.textContent = item.address;
            const count = document.createElement('span');
            count.textContent = moduleMapItemSummary(item);
            row.append(heading, address, count);
            list.append(row);
        }
        if (!group.records) list.textContent = '이 지역에 등록된 기록이 없습니다.';
        canvas.querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.region === name)));
    };
    const ns = 'http://www.w3.org/2000/svg';
    const lines = document.createElementNS(ns, 'svg');
    lines.setAttribute('viewBox', '0 0 420 450');
    lines.setAttribute('aria-hidden', 'true');
    canvas.append(lines);
    const max = Math.max(1, ...[...groups.values()].map(group => group.total));
    for (const [name, , lon, lat, x, y] of moduleMapRegions) {
        const group = groups.get(name);
        if (!isVisible(group)) continue;
        const completionRate = group.records ? Math.round(group.completed / group.records * 100) : 0;
        const px = 110 + (lon - 125) * 48;
        const py = 25 + (38.7 - lat) * 68;
        const line = document.createElementNS(ns, 'path');
        line.setAttribute('d', `M${x ? x : 95},${y + 19} L${x ? 310 : 105},${y + 19} L${px},${py}`);
        lines.append(line);
        const dot = document.createElementNS(ns, 'circle');
        dot.setAttribute('cx', px);
        dot.setAttribute('cy', py);
        dot.setAttribute('r', group.total ? 3 + Math.sqrt(group.total / max) * 6 : 2);
        dot.setAttribute('class', `${group.total ? 'has-modules' : 'no-modules'}${group.inProgress ? ' is-in-progress' : ''}`);
        lines.append(dot);
        const button = document.createElement('button');
        button.type = 'button';
        button.className = `module-map-region${group.total ? ' has-modules' : ''}${group.inProgress ? ' is-in-progress' : ''}`;
        button.style.left = `${x / 420 * 100}%`;
        button.style.top = `${y / 450 * 100}%`;
        button.dataset.region = name;
        button.setAttribute('aria-pressed', 'false');
        button.setAttribute('aria-controls', 'moduleMapDetails');
        button.setAttribute('aria-label', `${name} 완료율 ${completionRate}%, 총 ${format(group.total)}개, 설치 ${format(group.installed)}개, 보관 ${format(group.stored)}개${group.inProgress ? `, 작업중 ${group.inProgress}건` : ''}. 주소별 상세 보기`);
        button.title = `설치 완료율: ${completionRate}%${group.inProgress ? ` · 작업중 ${group.inProgress}건` : ''} · 설치장소별 상세 보기`;
        const heading = document.createElement('span');
        heading.className = 'module-map-region-heading';
        const label = document.createElement('span');
        label.className = 'module-map-region-label';
        label.textContent = name;
        const completion = document.createElement('span');
        completion.className = 'module-map-completion-rate';
        completion.textContent = `${completionRate}%`;
        completion.setAttribute('aria-label', `설치 완료율 ${completionRate}%`);
        heading.append(label, completion);
        const count = document.createElement('strong');
        count.textContent = `${format(group.total)}개`;
        button.append(heading, count);
        button.addEventListener('click', () => show(name));
        canvas.append(button);
    }
    const unknown = groups.get('주소 미분류');
    if (unknown.records && isVisible(unknown)) {
        const button = get('moduleMapUnknown');
        button.hidden = false;
        button.className = `module-map-unknown${unknown.inProgress ? ' is-in-progress' : ''}`;
        button.textContent = `주소 미분류 ${format(unknown.total)}개 · ${unknown.records}건${unknown.inProgress ? ` · 작업중 ${unknown.inProgress}건` : ''} ›`;
        button.onclick = () => show('주소 미분류');
    }
    if (previous && groups.has(previous) && isVisible(groups.get(previous))) show(previous, details.open);
}
