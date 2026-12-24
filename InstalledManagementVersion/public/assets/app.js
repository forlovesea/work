document.querySelectorAll('.page-reload').forEach(link => {
    link.addEventListener('click', event => {
        event.preventDefault();
        window.location.reload();
    });
});

const siteCategoryInput = document.querySelector('#siteCategory');
const siteRegionInput = document.querySelector('#siteRegion');
const recordForm = document.querySelector('#recordForm');
const siteNameInput = document.querySelector('#siteName');
const siteAddressInput = document.querySelector('#siteAddress');
const workStatusInput = document.querySelector('#workStatus');
const workStatusOtherInput = document.querySelector('#workStatusOther');
const workStatusOtherField = document.querySelector('#workStatusOtherField');
const notesInput = document.querySelector('#installationNotes');
const contactList = document.querySelector('#contactList');
const addContactButton = document.querySelector('#addContactButton');

function updateWorkStatusField() {
    const isOther = workStatusInput.value === '기타';
    workStatusOtherField.hidden = !isOther;
    workStatusOtherInput.disabled = !isOther;
    workStatusOtherInput.required = isOther;
    updateVisitSchedule();
}

function addContact(contact = {}) {
    if (contactList.children.length >= 20) return;
    const row = document.createElement('div');
    row.className = 'contact-row';
    if (contact.original_contact) row.originalContact = contact.original_contact;
    for (const [key, label, maxLength] of [['name', '이름', 100], ['phone', '연락처', 50]]) {
        const field = document.createElement('label');
        field.className = 'field';
        const caption = document.createElement('span');
        caption.textContent = label;
        const input = document.createElement('input');
        input.type = key === 'phone' ? 'tel' : 'text';
        input.dataset.contactField = key;
        input.maxLength = maxLength;
        input.value = contact[key] || '';
        field.append(caption, input);
        row.append(field);
    }
    const inputs = [...row.querySelectorAll('input')];
    const validatePair = () => {
        const hasValue = inputs.some((input) => input.value.trim());
        inputs.forEach((input) => {
            input.required = hasValue;
            input.setCustomValidity(hasValue && !input.value.trim() ? '담당자 이름과 연락처를 함께 입력해 주세요.' : '');
        });
    };
    inputs.forEach((input) => input.addEventListener('input', validatePair));
    validatePair();
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'secondary-button';
    remove.textContent = '삭제';
    remove.setAttribute('aria-label', '담당자 삭제');
    remove.addEventListener('click', () => {
        row.remove();
        if (!contactList.children.length) addContact();
        addContactButton.disabled = false;
    });
    row.append(remove);
    contactList.append(row);
    addContactButton.disabled = contactList.children.length >= 20;
}

function fillAdditionalFields(record = {}) {
    document.querySelector('#storedModuleCount').value = String(record.stored_module_count ?? 0);
    document.querySelector('#doorExistingVersion').value = record.door_existing_version || '';
    document.querySelector('#doorUpgradeVersion').value = record.door_upgrade_version || '';
    siteCategoryInput.value = record.category || '';
    siteRegionInput.value = record.region || '';
    siteNameInput.value = record.site_name || '';
    siteAddressInput.value = record.address || '';
    notesInput.value = record.notes || '';
    workStatusInput.value = record.work_status || '방문예정';
    workStatusOtherInput.value = record.work_status_other || '';
    fillVisitSchedule(record);
    updateWorkStatusField();
    contactList.replaceChildren();
    addContactButton.disabled = false;
    const contacts = record.contacts_masked && editingRecordId === null ? [] : (record.contacts || []);
    (contacts.length ? contacts : [{}]).forEach((contact, index) => addContact(
        record.contacts_masked && editingRecordId !== null && contacts.length
            ? { ...contact, original_contact: { index, name: contact.name, phone: contact.phone } }
            : contact,
    ));
    addContactButton.disabled = contactList.children.length >= 20;
}

function versionDisplay(record, key) {
    if (record.device_name !== 'SMU02C + Door LCD') return record[key];
    return `SMU02C: ${record[key]} / Door LCD: ${record[`door_${key}`] || ''}`;
}

function additionalRecordDetails(record, includeStoredModules = true) {
    return [
        ['SMU02C 기존 설치 버전', record.device_name === 'SMU02C + Door LCD' ? record.existing_version : ''],
        ['SMU02C 업그레이드 버전', record.device_name === 'SMU02C + Door LCD' ? record.upgrade_version : ''],
        ['Door LCD 기존 설치 버전', record.door_existing_version],
        ['Door LCD 업그레이드 버전', record.door_upgrade_version],
        ['구분', record.category],
        ['지역', record.region],
        ['설치장소(국소)', record.site_name],
        ['주소', record.address],
        ['담당자 정보', (record.contacts || []).map((contact) => `${contact.name} (${contact.phone})`).join(', ')],
        ['작업상태', record.work_status === '기타' ? `기타: ${record.work_status_other || ''}` : record.work_status],
        ['방문 일정', visitScheduleDisplay(record)],
        ['Rack 외 보관 모듈 수', includeStoredModules ? `${record.stored_module_count ?? 0}대` : ''],
        ['비고', record.notes],
    ].filter(([, value]) => value);
}

for (const id of ['visitStartHour', 'visitEndHour']) {
    const select = document.getElementById(id);
    for (let hour = 0; hour < 24; hour++) select.add(new Option(`${String(hour).padStart(2, '0')}시`, hour));
}
document.querySelector('#visitSchedule').addEventListener('change', updateVisitSchedule);
workStatusInput.addEventListener('change', updateWorkStatusField);
addContactButton.addEventListener('click', () => {
    addContact();
    contactList.lastElementChild.querySelector('input').focus();
});
const loginPanel = document.querySelector('#loginPanel');
const loginForm = document.querySelector('#loginForm');
const loginPasswordInput = document.querySelector('#loginPassword');
const loginButton = document.querySelector('#loginButton');
const loginMessage = document.querySelector('#loginMessage');
const appShell = document.querySelector('#appShell');
const logoutButton = document.querySelector('#logoutButton');
const extendSessionButton = document.querySelector('#extendSessionButton');
const sessionRemaining = document.querySelector('#sessionRemaining');
const sessionMessage = document.querySelector('#sessionMessage');
let sessionTimer = null;
let sessionDeadline = 0;

function updateSessionTimer(seconds) {
    clearInterval(sessionTimer);
    sessionDeadline = Date.now() + Math.max(0, Number(seconds) || 0) * 1000;
    const render = () => {
        const remaining = Math.max(0, Math.ceil((sessionDeadline - Date.now()) / 1000));
        sessionRemaining.textContent = `${String(Math.floor(remaining / 60)).padStart(2, '0')}:${String(remaining % 60).padStart(2, '0')}`;
        if (remaining === 0) {
            clearInterval(sessionTimer);
            // 다른 탭에서 연장했을 수 있으므로 서버 상태를 다시 확인합니다.
            bootstrapSession();
        }
    };
    sessionTimer = setInterval(render, 1000);
    render();
}

let sessionExtensionPending = false;
let lastSessionActivityRequest = 0;

async function extendSession(automatic = false) {
    if (sessionExtensionPending || !loginPanel.hidden) return;
    sessionExtensionPending = true;
    extendSessionButton.disabled = true;
    if (!automatic) sessionMessage.textContent = '';
    try {
        const response = await authenticatedFetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({ action: 'extend_session' }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || '세션을 연장하지 못했습니다.');
        if (!loginPanel.hidden) return;
        updateSessionTimer(result.session_remaining);
        if (!automatic) sessionMessage.textContent = '세션이 연장되었습니다.';
    } catch (error) {
        sessionMessage.textContent = error.message;
    } finally {
        sessionExtensionPending = false;
        extendSessionButton.disabled = false;
    }
}

extendSessionButton.addEventListener('click', () => extendSession());

function handleSessionActivity(event) {
    if (!event.isTrusted || document.hidden || !loginPanel.hidden || sessionExtensionPending) return;
    if (event.target instanceof Element && event.target.closest('#logoutButton, #extendSessionButton')) return;
    const now = Date.now();
    if (now - lastSessionActivityRequest < 30000) return;
    lastSessionActivityRequest = now;
    void extendSession(true);
}

for (const eventName of ['pointerdown', 'pointermove', 'keydown', 'wheel', 'touchstart', 'scroll']) {
    document.addEventListener(eventName, handleSessionActivity, { passive: true, capture: true });
}
window.addEventListener('focus', handleSessionActivity);
document.addEventListener('visibilitychange', handleSessionActivity);
const visitDateInput = document.querySelector('#visitDate');
const deviceSelect = document.querySelector('#deviceSelect');
const customDeviceField = document.querySelector('#customDeviceField');
const customDeviceName = document.querySelector('#customDeviceName');
const existingVersionInput = document.querySelector('#existingVersion');
const upgradeVersionInput = document.querySelector('#upgradeVersion');
const rackCountInput = document.querySelector('#rackCount');
const rackModules = document.querySelector('#rackModules');
const formMessage = document.querySelector('#formMessage');
const saveButton = document.querySelector('#saveButton');
const previousRecordSelect = document.querySelector('#previousRecordSelect');
const downloadTemplateButton = document.querySelector('#downloadTemplateButton');
const importFile = document.querySelector('#importFile');
const importPreview = document.querySelector('#importPreview');
const importSummary = document.querySelector('#importSummary');
const importMessage = document.querySelector('#importMessage');
const importErrors = document.querySelector('#importErrors');
const importRows = document.querySelector('#importRows');
const applyImportButton = document.querySelector('#applyImportButton');
const entryTab = document.querySelector('#entryTab');
const queryTab = document.querySelector('#queryTab');
const activityTab = document.querySelector('#activityTab');
const entryPanel = document.querySelector('#entryPanel');
const queryPanel = document.querySelector('#queryPanel');
const activityPanel = document.querySelector('#activityPanel');
const activityCount = document.querySelector('#activityCount');
const refreshActivityButton = document.querySelector('#refreshActivityButton');
const activityMessage = document.querySelector('#activityMessage');
const activityList = document.querySelector('#activityList');
const dateModeInputs = [...document.querySelectorAll('input[name="dateMode"]')];
const singleDateFields = document.querySelector('#singleDateFields');
const dateRangeFields = document.querySelector('#dateRangeFields');
const filterDate = document.querySelector('#filterDate');
const filterStartDate = document.querySelector('#filterStartDate');
const filterEndDate = document.querySelector('#filterEndDate');
const deviceFilter = document.querySelector('#deviceFilter');
const versionFilter = document.querySelector('#versionFilter');
const workStatusFilter = document.querySelector('#workStatusFilter');
const filterMessage = document.querySelector('#filterMessage');
const refreshButton = document.querySelector('#refreshButton');
const historyList = document.querySelector('#historyList');
const recordCount = document.querySelector('#recordCount');
const selectAllRecords = document.querySelector('#selectAllRecords');
const selectedCount = document.querySelector('#selectedCount');
const deleteSelectedButton = document.querySelector('#deleteSelectedButton');
const deleteFilteredButton = document.querySelector('#deleteFilteredButton');
const recordActionMessage = document.querySelector('#recordActionMessage');
const cancelEditButton = document.querySelector('#cancelEditButton');
const formTitle = document.querySelector('#form-title');
const exportFormat = document.querySelector('#exportFormat');
const reportOption = document.querySelector('#reportOption');
const reportFormat = document.querySelector('#reportFormat');
const exportButton = document.querySelector('#exportButton');
const exportMessage = document.querySelector('#exportMessage');
const printReport = document.querySelector('#printReport');

let savedRecords = [];
let displayedRecords = [];
let filterTimer;
let requestSequence = 0;
let activityRequestSequence = 0;
let importReadSequence = 0;
let pendingImportRecords = [];
let importValidationErrors = [];
let selectedRecordIds = new Set();
let displayedFilterParams = {};
let isLoadingRecords = false;
let isMutatingRecords = false;
let editingRecordId = null;
let editingRevision = null;
let editReturnPosition = null;
let csrfToken = '';
let canDeleteActivity = false;
let canDeleteRecords = false;
let deletingActivity = false;
let activityIds = [];
const selectedActivityIds = new Set();

function setActivityPermission(allowed) {
    canDeleteActivity = allowed === true;
    selectedActivityIds.clear();
    document.querySelector('#activityDeleteControls').hidden = !canDeleteActivity;
    updateActivityDeleteControls();
}

function updateActivityDeleteControls() {
    const all = document.querySelector('#selectAllActivity');
    all.disabled = !canDeleteActivity || deletingActivity || !activityIds.length;
    all.checked = activityIds.length > 0 && selectedActivityIds.size === activityIds.length;
    all.indeterminate = selectedActivityIds.size > 0 && !all.checked;
    document.querySelector('#deleteSelectedActivity').disabled = !canDeleteActivity || deletingActivity || !selectedActivityIds.size;
    document.querySelector('#deleteAllActivity').disabled = !canDeleteActivity || deletingActivity || !activityIds.length;
    activityList.querySelectorAll('.activity-selection').forEach(input => { input.disabled = deletingActivity; });
}

async function deleteActivityLog(all = false) {
    if (!canDeleteActivity || deletingActivity) return;
    const ids = [...selectedActivityIds];
    if (!all && !ids.length) return;
    if (!all && ids.length > 500) { activityMessage.textContent = '선택 삭제는 한 번에 500개까지 가능합니다.'; return; }
    if (!window.confirm(`${all ? '전체' : ids.length + '건의'} 작업이력을 삭제하시겠습니까? 복구할 수 없습니다. 설치 정보 원본은 유지됩니다.`)) return;
    deletingActivity = true;
    updateActivityDeleteControls();
    refreshActivityButton.disabled = true;
    try {
        const response = await authenticatedFetch('api.php', {
            method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({ action: all ? 'delete_activity_all' : 'delete_activity_selected', ids, confirmed: true }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || '작업이력을 삭제하지 못했습니다.');
        await loadActivityLog();
        activityMessage.textContent = `${result.deleted_count}건의 작업이력을 삭제했습니다.`;
    } catch (error) { activityMessage.textContent = error.message; }
    finally { deletingActivity = false; updateActivityDeleteControls(); refreshActivityButton.disabled = false; }
}

function showLogin(message = '', isError = false) {
    setConnectionAdmin(false);
    lastSessionActivityRequest = 0;
    setRecordDeletePermission(false);
    clearInterval(sessionTimer);
    sessionRemaining.textContent = '--:--';
    sessionMessage.textContent = '';
    setContactPrivacy(true);
    requestSequence++;
    displayedRecords = [];
    savedRecords = [];
    pendingImportRecords = [];
    importValidationErrors = [];
    importReadSequence++;
    importFile.value = '';
    importPreview.hidden = true;
    importRows.replaceChildren();
    historyList.replaceChildren();
    printReport.replaceChildren();
    resetEntryForm();
    closeInstallationPopup();
    activityRequestSequence += 1;
    activityIds = [];
    setActivityPermission(false);
    activityList.replaceChildren();
    csrfToken = '';
    appShell.hidden = true;
    loginPanel.hidden = false;
    loginMessage.textContent = message;
    loginMessage.classList.toggle('is-error', isError);
    loginPasswordInput.value = '';
    loginPasswordInput.focus();
}

async function authenticatedFetch(url, options = {}) {
    const response = await fetch(url, {
        ...options,
        headers: {
            ...options.headers,
            'X-CSRF-Token': csrfToken,
        },
    });
    if (response.status === 403) {
        const denied = await response.clone().json().catch(() => ({}));
        if (denied.access_blocked) showLogin(denied.error, true);
    }
    if (response.status === 401) {
        showLogin('로그인 세션이 만료되었습니다. 다시 로그인해 주세요.', true);
    }
    return response;
}

async function bootstrapSession() {
    try {
        const response = await fetch('api.php?action=session', {
            headers: { Accept: 'application/json' },
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || '로그인 상태를 확인하지 못했습니다.');
        }
        if (!result.authenticated) {
            showLogin(csrfToken ? '로그인 세션이 만료되었습니다. 다시 로그인해 주세요.' : '', Boolean(csrfToken));
            return;
        }
        csrfToken = result.csrf_token;
        setConnectionAdmin(result.can_manage_connections);
        setActivityPermission(result.can_delete_activity);
        setRecordDeletePermission(result.can_delete_records);
        setContactPrivacy(result.contacts_restricted);
        loginPanel.hidden = true;
        appShell.hidden = false;
        updateSessionTimer(result.session_remaining);
        loadData();
    } catch (error) {
        showLogin(error.message, true);
    }
}

function today() {
    const now = new Date();
    const localDate = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
    return localDate.toISOString().slice(0, 10);
}

function setFormMessage(message, isError = false) {
    formMessage.textContent = message;
    formMessage.classList.toggle('is-error', isError);
}

function currentModuleCounts() {
    return [...rackModules.querySelectorAll('select')].map((select) => Number(select.value));
}

function defaultRackName(index) {
    return `Rack ${String(index + 1).padStart(2, '0')}`;
}

function currentRackNames() {
    return [...rackModules.querySelectorAll('.rack-name')].map((input, index) =>
        input.value.trim() || defaultRackName(index));
}

function recordRackName(record, index) {
    return record.rack_names?.[index] || defaultRackName(index);
}

function renderRackModules(count, selectedCounts = [], selectedNames = []) {
    rackModules.replaceChildren();

    for (let index = 0; index < count; index += 1) {
        const label = document.createElement('div');
        label.className = 'rack-card';

        const rackName = document.createElement('input');
        rackName.className = 'rack-name';
        rackName.type = 'text';
        rackName.maxLength = 100;
        rackName.value = selectedNames[index] ?? defaultRackName(index);
        rackName.placeholder = defaultRackName(index);
        rackName.setAttribute('aria-label', `${index + 1}번째 Rack 이름`);

        const select = document.createElement('select');
        select.className = 'module-select';
        select.setAttribute('aria-label', `Rack ${index + 1} 모듈 수`);
        rackName.addEventListener('input', () => {
            select.setAttribute('aria-label', `${rackName.value.trim() || defaultRackName(index)} 모듈 수`);
        });
        select.setAttribute('aria-label', `${rackName.value.trim() || defaultRackName(index)} 모듈 수`);
        for (let modules = 1; modules <= 10; modules += 1) {
            const option = document.createElement('option');
            option.value = String(modules);
            option.textContent = `${modules}대`;
            select.append(option);
        }
        select.value = String(selectedCounts[index] ?? 1);

        label.append(rackName, select);
        rackModules.append(label);
    }
}

function fillSelect(select, values, emptyLabel, previousValue = select.value) {
    select.replaceChildren();

    const emptyOption = document.createElement('option');
    emptyOption.value = '';
    emptyOption.textContent = emptyLabel;
    select.append(emptyOption);

    for (const value of values) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value;
        select.append(option);
    }

    select.value = values.includes(previousValue) ? previousValue : '';
}

function renderDevices(devices) {
    const defaults = ['SMU02C + Door LCD', 'Door LCD', 'iIoT Gateway', 'SMU02C'];
    devices = [...defaults, ...devices.filter((name) => !defaults.includes(name))];
    const selected = deviceSelect.value;
    deviceSelect.replaceChildren();

    for (const name of devices) {
        const option = document.createElement('option');
        option.value = name;
        option.textContent = name;
        deviceSelect.append(option);
    }

    const newOption = document.createElement('option');
    newOption.value = '__new__';
    newOption.textContent = '+ 새 장치 추가';
    deviceSelect.append(newOption);

    deviceSelect.value = devices.includes(selected) || selected === '__new__'
        ? selected
        : devices[0];
    updateCustomDeviceField();
}

function applyDeviceVersionDefault() {
    const defaults = {
        'SMU02C + Door LCD': 'V100R024C10SPC235',
        SMU02C: 'V100R024C10SPC235',
        'iIoT Gateway': 'V100R024C10SPC265',
    };
    existingVersionInput.value = defaults[deviceSelect.value] || '';
}

function updateCustomDeviceField() {
    const combined = deviceSelect.value === 'SMU02C + Door LCD';
    document.querySelector('#existingVersionLabel').textContent = combined ? 'SMU02C 기존 설치 버전' : '기존 설치 버전';
    document.querySelector('#upgradeVersionLabel').textContent = combined ? 'SMU02C 업그레이드 버전' : '업그레이드 버전';
    for (const id of ['doorExistingVersion', 'doorUpgradeVersion']) {
        document.querySelector(`#${id}Field`).hidden = !combined;
        document.querySelector(`#${id}`).disabled = !combined;
        document.querySelector(`#${id}`).required = combined;
    }
    const isCustom = deviceSelect.value === '__new__';
    customDeviceField.hidden = !isCustom;
    customDeviceName.required = isCustom;
    if (!isCustom) {
        customDeviceName.value = '';
    }
}

function renderInputHistory(records, existingVersions, upgradeVersions) {
    savedRecords = records;
    const selectedId = previousRecordSelect.value;
    previousRecordSelect.replaceChildren();

    const placeholder = document.createElement('option');
    placeholder.value = '';
    placeholder.textContent = '최근 입력한 기록을 선택하면 항목을 자동으로 채웁니다';
    previousRecordSelect.append(placeholder);

    for (const record of records) {
        const option = document.createElement('option');
        option.value = String(record.id);
        option.textContent = `${record.visit_date} · ${record.device_name} · ${versionDisplay(record, 'existing_version')} → ${versionDisplay(record, 'upgrade_version')}`;
        previousRecordSelect.append(option);
    }
    previousRecordSelect.value = records.some((record) => String(record.id) === selectedId)
        ? selectedId
        : '';

    document.querySelector('#existingVersionOptions').replaceChildren(
        ...existingVersions.map((version) => {
            const option = document.createElement('option');
            option.value = version;
            return option;
        }),
    );
    document.querySelector('#upgradeVersionOptions').replaceChildren(
        ...upgradeVersions.map((version) => {
            const option = document.createElement('option');
            option.value = version;
            return option;
        }),
    );
}

function applyPreviousRecord() {
    const record = savedRecords.find((item) => String(item.id) === previousRecordSelect.value);
    if (!record) {
        return;
    }

    if ([...deviceSelect.options].some((option) => option.value === record.device_name)) {
        deviceSelect.value = record.device_name;
    } else {
        deviceSelect.value = '__new__';
        customDeviceName.value = record.device_name;
    }
    updateCustomDeviceField();
    existingVersionInput.value = record.existing_version;
    upgradeVersionInput.value = record.upgrade_version;
    rackCountInput.value = String(record.rack_count);
    renderRackModules(record.rack_count, record.module_counts, record.rack_names);
    fillAdditionalFields(record);
    visitDateInput.value = today();
    setFormMessage('이전 입력값을 불러왔습니다. 방문 날짜와 내용을 확인해 주세요.');
}

function formatDate(dateString) {
    const [year, month, day] = dateString.split('-');
    return `${year}.${month}.${day}`;
}

function formatExportDate(dateString) {
    return dateString ? formatDate(dateString) : '';
}

function currentFilterSummary() {
    const mode = currentDateMode();
    let dateLabel = '전체 기간';
    if (mode === 'day') {
        dateLabel = formatExportDate(filterDate.value);
    } else if (mode === 'range') {
        dateLabel = `${formatExportDate(filterStartDate.value)} ~ ${formatExportDate(filterEndDate.value)}`;
    }

    return {
        date: dateLabel,
        device: deviceFilter.value || '전체 장비',
        version: versionFilter.value || '전체 버전',
        workStatus: workStatusFilter.value || '전체 상태',
    };
}

function moduleSummary(record) {
    return record.module_counts
        .map((count, index) => `${recordRackName(record, index)} ${count}대`)
        .join(', ');
}

function safeFileName(value) {
    return value.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '-').replace(/\s+/g, '_');
}

function exportBaseName() {
    const filters = currentFilterSummary();
    const parts = ['설치정보'];
    if (currentDateMode() === 'day' && filterDate.value) {
        parts.push(filterDate.value);
    } else if (currentDateMode() === 'range' && filterStartDate.value && filterEndDate.value) {
        parts.push(`${filterStartDate.value}_${filterEndDate.value}`);
    } else {
        parts.push(today());
    }
    if (deviceFilter.value) {
        parts.push(filters.device);
    }
    if (versionFilter.value) {
        parts.push(filters.version);
    }
    if (workStatusFilter.value) parts.push(filters.workStatus);
    return safeFileName(parts.join('_'));
}

function csvCell(value) {
    let text = String(value ?? '');
    if (/^[\t\r ]*[=+\-@]/.test(text)) {
        text = `'${text}`;
    }
    return `"${text.replace(/"/g, '""')}"`;
}

function exportRows() {
    return [
        ['현장방문날짜', '장비명', '기존 설치 버전', '현재 설치 버전', '축전지 Rack 수', 'Rack별 모듈 수',
            '구분', '지역', '설치장소(국소)', '주소', '담당자 정보', '작업상태', '비고', 'Rack 외 보관 모듈 수'],
        ...displayedRecords.map((record) => [
            record.visit_date,
            record.device_name,
            versionDisplay(record, 'existing_version'),
            versionDisplay(record, 'upgrade_version'),
            record.rack_count,
            moduleSummary(record),
            record.category || '',
            record.region || '',
            record.site_name || '',
            record.address || '',
            (record.contacts || []).map((contact) => `${contact.name} (${contact.phone})`).join(', '),
            record.work_status === '기타' ? `기타: ${record.work_status_other || ''}` : record.work_status || '',
            record.notes || '',
            record.stored_module_count ?? 0,
        ]),
    ];
}

function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.hidden = true;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function exportCsv() {
    const csv = exportRows()
        .map((row) => row.map(csvCell).join(','))
        .join('\r\n');
    downloadBlob(
        new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' }),
        `${exportBaseName()}.csv`,
    );
}

function xmlEscape(value) {
    return String(value ?? '')
        .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&apos;');
}

function columnName(index) {
    let name = '';
    let number = index + 1;
    while (number > 0) {
        const remainder = (number - 1) % 26;
        name = String.fromCharCode(65 + remainder) + name;
        number = Math.floor((number - 1) / 26);
    }
    return name;
}

function crc32(bytes) {
    let crc = 0xffffffff;
    for (const byte of bytes) {
        crc ^= byte;
        for (let bit = 0; bit < 8; bit += 1) {
            crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
        }
    }
    return (crc ^ 0xffffffff) >>> 0;
}

function createZip(files, type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet') {
    const encoder = new TextEncoder();
    const localParts = [];
    const centralParts = [];
    let offset = 0;

    for (const file of files) {
        const name = encoder.encode(file.name);
        const data = encoder.encode(file.content);
        const checksum = crc32(data);
        const localHeader = new Uint8Array(30 + name.length);
        const localView = new DataView(localHeader.buffer);
        localView.setUint32(0, 0x04034b50, true);
        localView.setUint16(4, 20, true);
        localView.setUint16(6, 0x0800, true);
        localView.setUint16(8, 0, true);
        localView.setUint32(14, checksum, true);
        localView.setUint32(18, data.length, true);
        localView.setUint32(22, data.length, true);
        localView.setUint16(26, name.length, true);
        localHeader.set(name, 30);
        localParts.push(localHeader, data);

        const centralHeader = new Uint8Array(46 + name.length);
        const centralView = new DataView(centralHeader.buffer);
        centralView.setUint32(0, 0x02014b50, true);
        centralView.setUint16(4, 20, true);
        centralView.setUint16(6, 20, true);
        centralView.setUint16(8, 0x0800, true);
        centralView.setUint16(10, 0, true);
        centralView.setUint32(16, checksum, true);
        centralView.setUint32(20, data.length, true);
        centralView.setUint32(24, data.length, true);
        centralView.setUint16(28, name.length, true);
        centralView.setUint32(42, offset, true);
        centralHeader.set(name, 46);
        centralParts.push(centralHeader);
        offset += localHeader.length + data.length;
    }

    const centralSize = centralParts.reduce((size, part) => size + part.length, 0);
    const end = new Uint8Array(22);
    const endView = new DataView(end.buffer);
    endView.setUint32(0, 0x06054b50, true);
    endView.setUint16(8, files.length, true);
    endView.setUint16(10, files.length, true);
    endView.setUint32(12, centralSize, true);
    endView.setUint32(16, offset, true);

    return new Blob([...localParts, ...centralParts, end], {
        type,
    });
}

function createTemplateCell(reference, value, style = '') {
    const styleAttribute = style ? ` s="${style}"` : '';
    if (value === '') {
        return `<c r="${reference}"${styleAttribute}/>`;
    }
    return `<c r="${reference}" t="inlineStr"${styleAttribute}><is><t xml:space="preserve">${xmlEscape(value)}</t></is></c>`;
}

function importTemplateHeaders(contactCount = 1, rackCount = 1, includeOtherStatus = false, includeLocation = true) {
    return [
        ...(includeLocation ? ['구분', '지역'] : []),
        '설치장소(국소)', '주소', '작업상태', ...(includeOtherStatus ? ['기타 작업상태'] : []),
        ...Array.from({ length: contactCount }, (_, i) => [`담당자 ${i + 1} 이름`, `담당자 ${i + 1} 연락처`]).flat(),
        '현장방문날짜', '장비명', '새 장치명', '기존 설치 버전', '업그레이드 버전',
        'Door LCD 기존 설치 버전', 'Door LCD 업그레이드 버전', 'Rack 수',
        ...Array.from({ length: rackCount }, (_, i) => [`Rack ${i + 1} 이름`, `Rack ${i + 1} 모듈 수`]).flat(),
        '비고',
    ];
}

function legacyImportTemplateHeaders(contactCount = 2, rackCount = 3, componentVersions = true) {
    return [
        '현장방문날짜',
        '장비명',
        '기존 설치 버전',
        '업그레이드 버전',
        '축전지 Rack 수',
        'Rack별 모듈 수 (쉼표 구분)',
        '설치장소(국소)', '주소', '작업상태', '기타 작업상태', '비고',
        ...Array.from({ length: contactCount }, (_, i) => [`담당자 ${i + 1} 이름`, `담당자 ${i + 1} 연락처`]).flat(),
        ...Array.from({ length: rackCount }, (_, i) => [`Rack ${i + 1} 이름`, `Rack ${i + 1} 모듈 수`]).flat(),
        ...(componentVersions ? ['Door LCD 기존 설치 버전', 'Door LCD 업그레이드 버전'] : []),
    ];
}

function basicImportHeaders(includeLocation = true) {
    return [...(includeLocation ? ['구분', '지역'] : []), '설치장소(국소)', '주소', '작업상태', '담당자 이름', '담당자 연락처', '현장방문날짜', '장비명'];
}

function downloadImportTemplate(extended = false) {
    extended = extended === true;
    const headers = extended ? importTemplateHeaders() : basicImportHeaders();
    const choiceLists = [
        [...deviceSelect.options].map((option) => option.value === '__new__' ? (extended ? '+ 새 장치 추가' : '') : option.value).filter(Boolean),
        [...document.querySelector('#existingVersionOptions').options].map((option) => option.value),
        [...document.querySelector('#upgradeVersionOptions').options].map((option) => option.value),
        [...workStatusInput.options].map((option) => option.value),
    ];
    const validations = [];
    const columnFor = header => columnName(headers.indexOf(header));
    const listValidation = (range, formula, strict = true) => {
        validations.push(`<dataValidation type="list" allowBlank="1" showDropDown="0" showErrorMessage="${strict ? 1 : 0}" errorTitle="선택값 확인" error="목록에서 값을 선택하세요." sqref="${range}"><formula1>${xmlEscape(formula)}</formula1></dataValidation>`);
    };
    choiceLists.forEach((choices, i) => {
        const header = ['장비명', '기존 설치 버전', '업그레이드 버전', '작업상태'][i];
        if (!headers.includes(header)) return;
        const col = columnFor(header);
        if (choices.length) listValidation(`${col}2:${col}101`, `TemplateChoices${i}`, i === 3);
    });
    if (extended) validations.push(`<dataValidation type="whole" operator="between" allowBlank="1" showErrorMessage="1" error="1~100 사이 정수를 입력하세요." sqref="${columnFor('Rack 수')}2:${columnFor('Rack 수')}101"><formula1>1</formula1><formula2>100</formula2></dataValidation>`);
    for (let i = 0; i < (extended ? 1 : 0); i += 1) {
        const col = columnFor(`Rack ${i + 1} 모듈 수`);
        listValidation(`${col}2:${col}101`, '"1,2,3,4,5,6,7,8,9,10"');
    }
    const dataRows = [
        `<row r="1" ht="44" customHeight="1">${headers.map((value, index) => (
            createTemplateCell(`${columnName(index)}1`, value, '1')
        )).join('')}</row>`,
        ...Array.from({ length: 100 }, (_, rowIndex) => {
            const rowNumber = rowIndex + 2;
            const cells = headers.map((header, columnIndex) => {
                const reference = `${columnName(columnIndex)}${rowNumber}`;
                if (header === '기존 설치 버전') {
                    const device = `${columnFor('장비명')}${rowNumber}`;
                    const formula = `IF(OR(${device}="SMU02C + Door LCD",${device}="SMU02C"),"V100R024C10SPC235",IF(${device}="iIoT Gateway","V100R024C10SPC265",""))`;
                    return `<c r="${reference}" t="str"><f>${xmlEscape(formula)}</f><v></v></c>`;
                }
                return createTemplateCell(reference, header === 'Rack 수' ? '1' : (/^Rack \d+ 모듈 수$/.test(header) ? '10' : ''), '2');
            }).join('');
            return `<row r="${rowNumber}" ht="24" customHeight="1">${cells}</row>`;
        }),
    ].join('');
    const instructionRows = !extended ? [
        ['작성 안내', '내용'],
        ['입력 방법', '설치 정보 시트의 2행부터 현장별로 한 줄씩 입력하세요. 구분·지역을 포함한 기본 항목 9개를 사용합니다.'],
        ['작업상태', '목록에서 선택하세요. 빈 값은 방문예정으로 등록합니다.'],
        ['담당자', '담당자 이름과 연락처를 함께 입력하세요. 연락처는 앞자리 0을 유지합니다.'],
        ['현장방문날짜', 'YYYY-MM-DD 형식의 실제 날짜를 입력하세요.'],
        ['장비명', '목록에서 선택하거나 새 장비명을 직접 입력하세요.'],
        ['추가 정보', 'Rack 1개·모듈 10개로 등록합니다. 기존 버전은 장비별 기본값을 사용하며 업그레이드 버전은 빈칸입니다. 등록 후 웹에서 수정하세요.'],
        ['등록 제한', '최대 100개 현장을 등록합니다. 빈 행은 무시합니다. 열 제목은 변경하지 마세요.'],
    ] : [
        ['작성 안내', '내용'],
        ['입력 방법', '화면과 같은 항목 순서입니다. 첫 번째 시트 "설치 정보"의 2행부터 현장별로 한 줄씩 입력하세요.'],
        ['현장방문날짜', 'YYYY-MM-DD 형식으로 입력하세요. 예: 2026-10-20'],
        ['장비명', 'SMU02C + Door LCD, Door LCD, iIoT Gateway, SMU02C 또는 등록할 장비명을 입력하세요.'],
        ['새 장치명', '장비명에서 + 새 장치 추가를 선택한 경우에만 입력하세요.'],
        ['버전', '기존 설치 버전과 업그레이드 버전을 입력하세요. 통합 장비의 앞 두 버전은 SMU02C용이며 바로 옆의 Door LCD 버전 두 열도 필수입니다. 단일 장비는 Door LCD 전용 열을 비워 두세요.'],
        ['Rack 수', '기본 1개입니다. 필요하면 1~100 사이의 정수로 수정하세요.'],
        ['Rack별 모듈 수', '각 Rack의 모듈 수는 기본 10개입니다. 필요하면 1~10을 선택하세요. Rack 수를 줄이면 사용하지 않는 Rack의 이름과 모듈 수를 비워 주세요.'],
        ['빈칸 처리', '선택 항목은 비워 둡니다. 빈 필수값은 장비명·버전: 미입력, 날짜: 업로드 당일(한국 시간), Rack: 1개, 모듈: 10개로 보완합니다. 비고는 사용자가 입력한 내용만 저장하고, 입력하지 않으면 공란으로 둡니다.'],
        ['설치 정보', '구분, 지역, 설치장소(국소), 주소, 비고를 입력하세요. 작업상태가 비어 있으면 방문예정으로 등록합니다.'],
        ['작업상태', '목록에서 선택하세요. 기타 작업상태 열은 사용하지 않습니다. 필요한 설명은 비고에 적어 주세요.'],
        ['담당자', '기본 1인입니다. 추가 시 현장방문날짜 열 앞에 번호 순서대로 이름/연락처 열을 삽입하세요(최대 20명). 연락처는 앞자리 0을 유지합니다.'],
        ['버전 기본값', '장비 선택 시 SMU02C(통합 포함)는 V100R024C10SPC235, iIoT Gateway는 V100R024C10SPC265로 자동 표시합니다. 직접 덮어써서 수정할 수 있습니다. 업그레이드 버전은 직접 입력하세요.'],
        ['조건부 입력', '통합 장비일 때만 Door LCD 버전 두 열을 입력하세요. 단일 장비일 때는 회색으로 표시됩니다. 일반 xlsx에서는 행마다 열을 숨길 수 없어 회색 표시로 구분합니다.'],
        ['Rack 이름', 'Rack 수만큼 입력하세요. 빈 이름은 Rack 01 등의 기본 이름을 사용합니다. 추가 시 비고 열 앞에 번호 순서대로 이름/모듈 수 열을 삽입하세요(최대 100개).'],
        ['비고', '입력하지 않으면 공란으로 저장합니다. 엑셀 임시값 안내는 자동으로 추가하지 않습니다.'],
        ['선택 항목', '장비명과 버전은 목록에서 선택하거나 새 값을 직접 입력할 수 있습니다.'],
        ['등록 제한', '한 번 업로드할 때 최대 100개 현장을 등록합니다. 빈 행과 Rack 기본값만 남은 행은 무시합니다.'],
        ['주의', '열 제목을 수정하거나 삭제하지 마세요. 업로드 전에 화면에서 모든 행의 검증 결과를 확인합니다.'],
    ];
    instructionRows.push(
        ['국소 참고표', '아래 15개 국소의 구분·지역·국소명을 참고하세요. 국소명은 설치 정보 시트의 설치장소(국소) 열에 입력합니다.'],
        ['구분·지역 표기', '구분은 통합국, 사옥, 기지국 등으로 입력합니다. 동부(부산), 동부(대구), 중부(강원)는 괄호까지 그대로 입력하고, 중부는 중부(강원)와 구분합니다.'],
    );
    const siteReference = [
        ['구분', '지역', '국소명'],
        ['통합국', '수도권', '강남선릉통합국'],
        ['통합국', '수도권', '용인외사통합국'],
        ['통합국', '동부(부산)', '부산덕천2통합국'],
        ['통합국', '동부(부산)', '부산안락통합국'],
        ['사옥', '수도권', '보라매사옥'],
        ['통합국', '중부(강원)', '춘천후평통합국'],
        ['통합국', '동부(대구)', '구미오태통합국'],
        ['통합국', '동부(대구)', '예천호명통합국'],
        ['통합국', '동부(대구)', '청도고수통합국'],
        ['통합국', '서부', '광주상무통합국'],
        ['통합국', '서부', '광주첨단3통합국'],
        ['통합국', '서부', '순창남계통합국'],
        ['통합국', '중부', '세종조치원통합국'],
        ['통합국', '중부', '계룡엄사2통합국'],
        ['기지국 등', '동부(부산)', '부산생곡 2층'],
    ];
    const referenceRows = siteReference.map((row, index) => {
        const rowNumber = instructionRows.length + 2 + index;
        return `<row r="${rowNumber}" ht="26" customHeight="1">${row.map((value, column) => createTemplateCell(`${columnName(column)}${rowNumber}`, value, index === 0 ? '1' : '2')).join('')}</row>`;
    }).join('');
    const guidanceMerges = instructionRows.map((_, index) => `<mergeCell ref="B${index + 1}:C${index + 1}"/>`).join('');
    const guidanceRows = instructionRows.map((row, rowIndex) => (
        `<row r="${rowIndex + 1}" ht="${rowIndex === 0 ? 28 : 34}" customHeight="1">${
            row.map((value, columnIndex) => createTemplateCell(
                `${columnName(columnIndex)}${rowIndex + 1}`,
                value,
                rowIndex === 0 ? '1' : (columnIndex === 0 ? '3' : '2'),
            )).join('')
        }</row>`
    )).join('');
    const files = [
        {
            name: '[Content_Types].xml',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/><Override PartName="/xl/worksheets/sheet3.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        },
        {
            name: '_rels/.rels',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        },
        {
            name: 'xl/workbook.xml',
            content: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="12000" activeTab="0"/></bookViews><sheets><sheet name="설치 정보" sheetId="1" r:id="rId1"/><sheet name="작성 안내" sheetId="2" r:id="rId2"/><sheet name="선택 목록" sheetId="3" state="hidden" r:id="rId4"/></sheets><definedNames>${choiceLists.map((choices, i) => choices.length ? `<definedName name="TemplateChoices${i}">'선택 목록'!$${columnName(i)}$1:$${columnName(i)}$${choices.length}</definedName>` : "").join("")}</definedNames></workbook>`,
        },
        {
            name: 'xl/_rels/workbook.xml.rels',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/><Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/><Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet3.xml"/></Relationships>',
        },
        {
            name: 'xl/styles.xml',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="@"/></numFmts><fonts count="2"><font><sz val="11"/><name val="맑은 고딕"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="맑은 고딕"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF3157B7"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf><xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        },
        {
            name: 'xl/worksheets/sheet1.xml',
            content: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="18" customWidth="1"/><col min="2" max="4" width="22" customWidth="1"/><col min="5" max="5" width="16" customWidth="1"/><col min="6" max="6" width="34" customWidth="1"/><col min="7" max="23" width="22" customWidth="1"/></cols><sheetData>${dataRows}</sheetData><autoFilter ref="A1:${columnName(headers.length - 1)}101"/><dataValidations count="${validations.length}">${validations.join('')}</dataValidations></worksheet>`,
        },
        {
            name: 'xl/worksheets/sheet2.xml',
            content: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cols><col min="1" max="2" width="22" customWidth="1"/><col min="3" max="3" width="60" customWidth="1"/></cols><sheetData>${guidanceRows}${referenceRows}</sheetData><mergeCells count="${instructionRows.length}">${guidanceMerges}</mergeCells></worksheet>`,
        },
    ];
    files.push({
        name: 'xl/worksheets/sheet3.xml',
        content: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>${Array.from({ length: Math.max(...choiceLists.map((list) => list.length)) }, (_, r) => `<row r="${r + 1}">${choiceLists.map((list, c) => createTemplateCell(`${columnName(c)}${r + 1}`, list[r] || '')).join('')}</row>`).join('')}</sheetData></worksheet>`,
    });
    const workbookFile = files.find(file => file.name === 'xl/workbook.xml');
    workbookFile.content = workbookFile.content.replace('</workbook>', '<calcPr calcId="191029" fullCalcOnLoad="1" forceFullCalc="1" calcMode="auto"/></workbook>');
    const stylesFile = files.find(file => file.name === 'xl/styles.xml');
    stylesFile.content = stylesFile.content.replace('</styleSheet>', '<dxfs count="1"><dxf><font><color rgb="FF929AA6"/></font><fill><patternFill patternType="solid"><fgColor rgb="FFE9EDF2"/><bgColor indexed="64"/></patternFill></fill></dxf></dxfs></styleSheet>');
    const inputFile = files.find(file => file.name === 'xl/worksheets/sheet1.xml');
    inputFile.content = inputFile.content.replace(/<cols>.*?<\/cols>/, `<cols><col min="1" max="${headers.length}" width="28" customWidth="1"/></cols>`);
    const deviceColumn = columnFor('장비명');
    const doorRange = `${columnFor('Door LCD 기존 설치 버전')}2:${columnFor('Door LCD 업그레이드 버전')}101`;
    const customRange = `${columnFor('새 장치명')}2:${columnFor('새 장치명')}101`;
    const conditions = `<conditionalFormatting sqref="${doorRange}"><cfRule type="expression" dxfId="0" priority="1"><formula>${xmlEscape(`$${deviceColumn}2<>"SMU02C + Door LCD"`)}</formula></cfRule></conditionalFormatting>`
        + `<conditionalFormatting sqref="${customRange}"><cfRule type="expression" dxfId="0" priority="2"><formula>${xmlEscape(`$${deviceColumn}2<>"+ 새 장치 추가"`)}</formula></cfRule></conditionalFormatting>`;
    if (extended) inputFile.content = inputFile.content.replace('<dataValidations ', `${conditions}<dataValidations `);
    downloadBlob(createZip(files), '설치정보_일괄등록_템플릿.xlsx');
}

function parseXml(bytes, label) {
    const xml = new DOMParser().parseFromString(new TextDecoder('utf-8').decode(bytes), 'application/xml');
    if (xml.getElementsByTagName('parsererror').length > 0) {
        throw new Error(`${label} XML을 읽을 수 없습니다.`);
    }
    return xml;
}

function packagePath(basePath, target) {
    const path = target.startsWith('/')
        ? target.slice(1)
        : `${basePath.slice(0, basePath.lastIndexOf('/') + 1)}${target}`;
    const parts = [];
    for (const part of path.split('/')) {
        if (part === '..') {
            parts.pop();
        } else if (part && part !== '.') {
            parts.push(part);
        }
    }
    return parts.join('/');
}

async function inflateRaw(data) {
    let reader;
    try {
        const stream = new Blob([data]).stream()
            .pipeThrough(new DecompressionStream('deflate-raw'));
        reader = stream.getReader();
    } catch {
        throw new Error('Excel 파일 압축을 해제할 수 없습니다. 최신 브라우저에서 다시 시도해 주세요.');
    }

    const chunks = [];
    let size = 0;
    try {
        while (true) {
            const result = await reader.read();
            if (result.done) {
                break;
            }
            size += result.value.length;
            if (size > 20 * 1024 * 1024) {
                await reader.cancel();
                throw new Error('압축 해제 후 파일 크기가 제한(20MB)을 초과합니다.');
            }
            chunks.push(result.value);
        }
    } catch (error) {
        if (error.message === '압축 해제 후 파일 크기가 제한(20MB)을 초과합니다.') {
            throw error;
        }
        throw new Error('Excel 파일 압축을 해제할 수 없습니다. 최신 브라우저에서 다시 시도해 주세요.');
    }

    const output = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
        output.set(chunk, offset);
        offset += chunk.length;
    }
    return output;
}

async function readXlsxEntries(file) {
    if (file.size > 5 * 1024 * 1024) {
        throw new Error('Excel 파일은 5MB 이하만 업로드할 수 있습니다.');
    }
    const bytes = new Uint8Array(await file.arrayBuffer());
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const minimumEndOffset = Math.max(0, bytes.length - 22 - 65535);
    let endOffset = -1;
    for (let offset = bytes.length - 22; offset >= minimumEndOffset; offset -= 1) {
        if (view.getUint32(offset, true) === 0x06054b50) {
            endOffset = offset;
            break;
        }
    }
    if (endOffset < 0) {
        throw new Error('올바른 XLSX 파일이 아닙니다. Excel 통합 문서(.xlsx)를 선택해 주세요.');
    }

    const diskNumber = view.getUint16(endOffset + 4, true);
    const centralDisk = view.getUint16(endOffset + 6, true);
    const entryCount = view.getUint16(endOffset + 10, true);
    const centralSize = view.getUint32(endOffset + 12, true);
    let offset = view.getUint32(endOffset + 16, true);
    if (diskNumber !== 0 || centralDisk !== 0 || entryCount > 1000 ||
        offset + centralSize > endOffset) {
        throw new Error('분할되었거나 지원하지 않는 XLSX 파일입니다.');
    }

    const entries = new Map();
    let totalUncompressedSize = 0;
    for (let index = 0; index < entryCount; index += 1) {
        const entryOffset = offset;
        if (offset + 46 > bytes.length || view.getUint32(offset, true) !== 0x02014b50) {
            throw new Error('Excel 파일의 ZIP 구성이 올바르지 않습니다.');
        }
        const flags = view.getUint16(offset + 8, true);
        const method = view.getUint16(offset + 10, true);
        const compressedSize = view.getUint32(offset + 20, true);
        const uncompressedSize = view.getUint32(offset + 24, true);
        const nameLength = view.getUint16(offset + 28, true);
        const extraLength = view.getUint16(offset + 30, true);
        const commentLength = view.getUint16(offset + 32, true);
        const localOffset = view.getUint32(offset + 42, true);
        const name = new TextDecoder('utf-8').decode(bytes.subarray(offset + 46, offset + 46 + nameLength));
        offset += 46 + nameLength + extraLength + commentLength;

        if ((flags & 1) !== 0 || (method !== 0 && method !== 8) ||
            compressedSize === 0xffffffff || uncompressedSize === 0xffffffff ||
            localOffset + 30 > bytes.length) {
            throw new Error('암호화되었거나 지원하지 않는 압축 형식의 Excel 파일입니다.');
        }
        totalUncompressedSize += uncompressedSize;
        if (totalUncompressedSize > 20 * 1024 * 1024) {
            throw new Error('압축 해제 후 파일 크기가 제한(20MB)을 초과합니다.');
        }
        if (view.getUint32(localOffset, true) !== 0x04034b50) {
            throw new Error('Excel 파일의 ZIP 항목이 손상되었습니다.');
        }
        const localNameLength = view.getUint16(localOffset + 26, true);
        const localExtraLength = view.getUint16(localOffset + 28, true);
        const dataOffset = localOffset + 30 + localNameLength + localExtraLength;
        if (dataOffset + compressedSize > bytes.length) {
            throw new Error('Excel 파일의 ZIP 데이터가 손상되었습니다.');
        }
        const compressedData = bytes.subarray(dataOffset, dataOffset + compressedSize);
        let content;
        if (method === 0) {
            content = compressedData;
        } else {
            if (typeof DecompressionStream !== 'function') {
                throw new Error('이 브라우저는 XLSX 압축 해제를 지원하지 않습니다. 최신 Chrome, Edge 또는 Safari를 사용해 주세요.');
            }
            content = await inflateRaw(compressedData);
        }
        if (content.length !== uncompressedSize || crc32(content) !== view.getUint32(entryOffset + 16, true)) {
            throw new Error('Excel 파일이 손상되었거나 올바르지 않습니다.');
        }
        if (entries.has(name)) {
            throw new Error('Excel 파일에 중복된 ZIP 항목이 있습니다.');
        }
        entries.set(name, content);
    }
    return entries;
}

function parseSharedStrings(xml) {
    return [...xml.getElementsByTagNameNS('*', 'si')].map((item) => (
        [...item.getElementsByTagNameNS('*', 't')].map((text) => text.textContent || '').join('')
    ));
}

function getCellValue(cell, sharedStrings) {
    const type = cell.getAttribute('t');
    if (type === 'inlineStr') {
        return [...cell.getElementsByTagNameNS('*', 't')]
            .map((text) => text.textContent || '')
            .join('');
    }
    const valueNode = cell.getElementsByTagNameNS('*', 'v')[0];
    const value = valueNode?.textContent ?? '';
    if (type === 's') {
        const index = Number(value);
        if (!Number.isInteger(index) || index < 0 || index >= sharedStrings.length) {
            throw new Error('Excel 공유 문자열 인덱스가 올바르지 않습니다.');
        }
        return sharedStrings[index];
    }
    return value;
}

function columnIndexFromReference(reference) {
    const letters = reference.match(/^[A-Z]+/i)?.[0];
    if (!letters) {
        return -1;
    }
    let index = 0;
    for (const letter of letters.toUpperCase()) {
        index = index * 26 + letter.charCodeAt(0) - 64;
    }
    return index - 1;
}

function importToday() {
    return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
}

function importFallback(value, label, defaults, fallback = '미입력') {
    if (value) return value;
    defaults.push(`${label}: ${fallback}`);
    return fallback;
}

function importNotes(notes, defaults) {
    return (notes || '').split(/\r\n|\r|\n/).filter(line => !/^\s*\[엑셀 임시값\]/.test(line)).join('\n').trim();
}

function parseBasicImportRows(rows, sharedStrings, includeLocation = false) {
    const records = [];
    const errors = [];
    for (const [index, row] of rows.slice(1).entries()) {
        const sourceRow = Number(row.getAttribute('r')) || index + 2;
        const values = [];
        for (const cell of row.getElementsByTagNameNS('*', 'c')) {
            const col = columnIndexFromReference(cell.getAttribute('r') || '');
            const value = getCellValue(cell, sharedStrings).trim();
            if (col >= (includeLocation ? 9 : 7) && value) errors.push({ row: sourceRow, message: '기본 템플릿에 없는 열에 값이 있습니다.' });
            else if (col >= 0) values[col] = value;
        }
        if (!values.some(Boolean)) continue;
        const fail = message => errors.push({ row: sourceRow, message });
        if (records.length >= 100) { fail('한 번에 최대 100개 현장까지만 등록할 수 있습니다.'); continue; }
        const [category = '', region = ''] = includeLocation ? values.splice(0, 2) : [];
        const defaults = [];
        let [site = '', address = '', status = '', name = '', phone = '', date = '', device = ''] = values;
        date = importFallback(date, '현장방문날짜', defaults, importToday());
        device = importFallback(device, '장비명', defaults);
        if (name || phone) {
            name = importFallback(name, '담당자 이름', defaults);
            phone = importFallback(phone, '담당자 연락처', defaults);
        }
        for (const [value, label, limit] of [[category, '구분', 100], [region, '지역', 100], [site, '설치장소(국소)', 100], [address, '주소', 300], [name, '담당자 이름', 100], [phone, '담당자 연락처', 50], [device, '장비명', 100]]) {
            if ([...value].length > limit) fail(`${label}은(는) ${limit}자 이내로 입력하세요.`);
        }
        if (Boolean(name) !== Boolean(phone)) fail('담당자 이름과 연락처를 함께 입력하세요.');
        if (!device || ['__new__', '+ 새 장치 추가'].includes(device)) fail('실제 장비명을 입력하세요.');
        if (!['', '방문예정', '작업중', '작업완료', '작업실패', '작업보류', '기타'].includes(status)) fail('작업상태를 목록에서 선택하세요.');
        const parsed = /^\d{4}-\d{2}-\d{2}$/.test(date) ? new Date(`${date}T00:00:00Z`) : null;
        if (!parsed || Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== date) fail('현장방문날짜는 YYYY-MM-DD 형식의 실제 날짜여야 합니다.');
        records.push({
            import_layout: 'basic', source_row: sourceRow, category, region, site_name: site, address,
            work_status: status || '방문예정', work_status_other: '',
            contacts: name || phone ? [{ name, phone }] : [], visit_date: date, device_name: device,
            existing_version: device === 'iIoT Gateway' ? 'V100R024C10SPC265' : (['SMU02C', 'SMU02C + Door LCD'].includes(device) ? 'V100R024C10SPC235' : ''),
            upgrade_version: '', door_existing_version: '', door_upgrade_version: '',
            rack_count: 1, module_counts: [10], rack_names: [defaultRackName(0)], notes: importNotes('', defaults),
        });
    }
    if (!records.length && !errors.length) errors.push({ row: null, message: '등록할 현장 정보가 없습니다. 두 번째 행부터 값을 입력하세요.' });
    return { records, errors };
}

function parseImportRows(sheetXml, sharedStrings) {
    const rows = [...sheetXml.getElementsByTagNameNS('*', 'row')];
    if (rows.length === 0 || Number(rows[0].getAttribute('r') || 1) !== 1) {
        throw new Error('첫 번째 행에는 템플릿의 열 제목이 있어야 합니다.');
    }
    let headerValues = [];
    for (const cell of rows[0].getElementsByTagNameNS('*', 'c')) {
        const column = columnIndexFromReference(cell.getAttribute('r') || '');
        if (column >= 0) {
            headerValues[column] = getCellValue(cell, sharedStrings).trim().replaceAll('랙', 'Rack');
        }
    }
    const includeLocation = headerValues[0] === '구분';
    if (headerValues.length === (includeLocation ? 9 : 7) && basicImportHeaders(includeLocation).every((header, index) => headerValues[index] === header)) {
        return parseBasicImportRows(rows, sharedStrings, includeLocation);
    }
    const screenLayout = includeLocation || headerValues[0] === '설치장소(국소)';
    const fileHeaders = [...headerValues];
    const legacy = headerValues.filter(Boolean).length === 6;
    const contactCount = headerValues.filter((header) => /^담당자 \d+ 이름$/.test(header)).length;
    const templateRackCount = headerValues.filter((header) => /^Rack \d+ 이름$/.test(header)).length;
    const rackStart = 11 + contactCount * 2;
    const expectedHeaders = screenLayout ? importTemplateHeaders(contactCount, templateRackCount, headerValues.includes('기타 작업상태'), includeLocation)
        : (legacy ? legacyImportTemplateHeaders().slice(0, 6) : legacyImportTemplateHeaders(contactCount, templateRackCount, headerValues.includes('Door LCD 기존 설치 버전')));
    if (!legacy && (contactCount < 1 || contactCount > 20 || templateRackCount < 1 || templateRackCount > 100)) {
        throw new Error('담당자는 1~20명, Rack은 1~100개의 열을 사용하세요.');
    }
    const missingHeaders = expectedHeaders.filter((header) => !headerValues.includes(header));
    if (missingHeaders.length > 0 || expectedHeaders.some((header, index) => headerValues[index] !== header)) {
        throw new Error('열 제목이 템플릿과 다릅니다. 열 제목을 바꾸지 말고 새 템플릿을 내려받아 주세요.');
    }
    if (screenLayout) headerValues = legacyImportTemplateHeaders(contactCount, templateRackCount);

    const records = [];
    const errors = [];
    for (const [rowIndex, row] of rows.slice(1).entries()) {
        const rowNumber = Number(row.getAttribute('r')) || rowIndex + 2;
        let values = [];
        for (const cell of row.getElementsByTagNameNS('*', 'c')) {
            const column = columnIndexFromReference(cell.getAttribute('r') || '');
            if (column >= expectedHeaders.length) {
                if (getCellValue(cell, sharedStrings).trim() !== '') {
                    errors.push({ row: rowNumber, message: '템플릿에 없는 열에 값이 있습니다.' });
                }
            } else if (column >= 0) {
                values[column] = getCellValue(cell, sharedStrings).trim();
            }
        }
        const category = includeLocation ? (values[0] || '') : '';
        const region = includeLocation ? (values[1] || '') : '';
        const customDevice = screenLayout ? (values[fileHeaders.indexOf('새 장치명')] || '') : '';
        if (screenLayout) {
            const original = values;
            values = headerValues.map(header => original[fileHeaders.indexOf(header === '축전지 Rack 수' ? 'Rack 수' : header)] || '');
        }
        const onlyDefaults = !category && !region && !customDevice && !legacy && values.every((value, index) => !value ||
            (index === 4 && value === (screenLayout && !fileHeaders.includes('기타 작업상태') ? '1' : '3')) ||
            (index >= rackStart && (index - rackStart) % 2 === 1 && index < rackStart + 6 && value === '10'));
        if ((!category && !region && !customDevice && !values.some((value) => value)) || onlyDefaults) {
            continue;
        }
        if (records.length >= 100) {
            errors.push({ row: rowNumber, message: '한 번에 최대 100개 현장까지만 등록할 수 있습니다.' });
            continue;
        }

        let [visitDate, deviceName, existingVersion, upgradeVersion, rackCountText, moduleCountsText] = values;
        // Excel may omit a cached formula result; recover this template's default only.
        if (screenLayout && !existingVersion) {
            const versionIndex = fileHeaders.indexOf('기존 설치 버전');
            const versionCell = [...row.getElementsByTagNameNS('*', 'c')].find(cell => columnIndexFromReference(cell.getAttribute('r') || '') === versionIndex);
            const formula = versionCell?.getElementsByTagNameNS?.('*', 'f')?.[0]?.textContent;
            const deviceRef = `${columnName(fileHeaders.indexOf('장비명'))}${rowNumber}`;
            const expectedFormula = `IF(OR(${deviceRef}="SMU02C + Door LCD",${deviceRef}="SMU02C"),"V100R024C10SPC235",IF(${deviceRef}="iIoT Gateway","V100R024C10SPC265",""))`;
            if (formula === expectedFormula) existingVersion = deviceName === 'iIoT Gateway' ? 'V100R024C10SPC265' : (['SMU02C', 'SMU02C + Door LCD'].includes(deviceName) ? 'V100R024C10SPC235' : '');
        }
        const defaults = [];
        visitDate = importFallback(visitDate, '현장방문날짜', defaults, importToday());
        rackCountText = importFallback(rackCountText, 'Rack 수', defaults, '1');
        const rackCount = /^\d+$/.test(rackCountText) ? Number(rackCountText) : NaN;
        const extra = { category, region, site_name: values[6] || '', address: values[7] || '', work_status: values[8] || '방문예정', work_status_other: values[9] || '', notes: values[10] || '', contacts: [] };
        const fail = (message) => errors.push({ row: rowNumber, message });
        if (screenLayout && deviceName === '+ 새 장치 추가') {
            deviceName = customDevice;

        } else if (customDevice) {
            fail('새 장치명은 장비명에서 + 새 장치 추가를 선택한 경우에만 입력하세요.');
        }
        deviceName = importFallback(deviceName, '장비명', defaults);
        existingVersion = importFallback(existingVersion, '기존 설치 버전', defaults);
        upgradeVersion = importFallback(upgradeVersion, '업그레이드 버전', defaults);
        const doorColumn = headerValues.indexOf('Door LCD 기존 설치 버전');
        extra.door_existing_version = doorColumn >= 0 ? (values[doorColumn] || '') : '';
        extra.door_upgrade_version = doorColumn >= 0 ? (values[doorColumn + 1] || '') : '';
        if (deviceName === 'SMU02C + Door LCD') {
            for (const [key, label] of [['door_existing_version', 'Door LCD 기존 설치 버전'], ['door_upgrade_version', 'Door LCD 업그레이드 버전']]) {
                extra[key] = importFallback(extra[key], label, defaults);
                if ([...extra[key]].length > 50) fail(`${label}을(를) 50자 이내로 입력하세요.`);
            }
        } else {
            if (extra.door_existing_version || extra.door_upgrade_version) fail('Door LCD 전용 버전 열은 SMU02C + Door LCD 선택 시에만 입력하세요.');
        }
        for (const [key, label, limit] of [['category', '구분', 100], ['region', '지역', 100], ['site_name', '설치장소', 100], ['address', '주소', 300], ['work_status_other', '기타 작업상태', 100], ['notes', '비고', 2000]]) {
            if ([...extra[key]].length > limit) fail(`${label}은(는) ${limit}자 이내로 입력하세요.`);
        }
        if (!['방문예정', '작업중', '작업완료', '작업실패', '작업보류', '기타'].includes(extra.work_status)) fail('작업상태를 목록에서 선택하세요.');
        if (extra.work_status === '기타') extra.work_status_other = importFallback(extra.work_status_other, '기타 작업상태', defaults);
        if (extra.work_status !== '기타') extra.work_status_other = '';
        for (let i = 0; i < contactCount; i += 1) {
            let name = values[11 + i * 2] || '';
            let phone = values[12 + i * 2] || '';
            if (!name && !phone) continue;
            name = importFallback(name, `담당자 ${i + 1} 이름`, defaults);
            phone = importFallback(phone, `담당자 ${i + 1} 연락처`, defaults);
            if (!name || !phone || [...name].length > 100 || [...phone].length > 50) fail(`담당자 ${i + 1}: 이름(100자 이내)과 연락처(50자 이내)를 함께 입력하세요.`);
            extra.contacts.push({ name, phone });
        }
        if (!legacy) {
            extra.rack_names = [];
            const selectedModules = [];
            for (let i = 0; i < Math.max(Math.min(rackCount || 0, 100), templateRackCount); i += 1) {
                const name = i < templateRackCount ? (values[rackStart + i * 2] || '') : '';
                const count = i < templateRackCount ? (values[rackStart + 1 + i * 2] || '') : '';
                if (i < rackCount) {
                    extra.rack_names.push(name || defaultRackName(i));
                    selectedModules.push(count);
                    if ([...name].length > 100) fail(`Rack ${i + 1} 이름은 100자 이내로 입력하세요.`);
                } else if (name || count) fail(`Rack ${i + 1}: 입력한 Rack 수를 초과한 값이 있습니다.`);
            }
            if (selectedModules.some(Boolean)) {
                if (moduleCountsText) fail('쉼표 구분 모듈 수와 개별 Rack 모듈 수 중 한 방식만 입력하세요.');
                moduleCountsText = selectedModules.map((value, i) => importFallback(value, `Rack ${i + 1} 모듈 수`, defaults, '10')).join(',');
            }
        }
        if (!moduleCountsText && Number.isInteger(rackCount) && rackCount >= 1 && rackCount <= 100) {
            moduleCountsText = Array.from({ length: rackCount }, (_, i) => importFallback('', `Rack ${i + 1} 모듈 수`, defaults, '10')).join(',');
        }
        extra.notes = importNotes(extra.notes, defaults);
        const moduleCounts = (moduleCountsText || '').split(',').map((value) => (
            /^\d+$/.test(value.trim()) ? Number(value.trim()) : NaN
        ));
        const parsedDate = /^\d{4}-\d{2}-\d{2}$/.test(visitDate || '')
            ? new Date(`${visitDate}T00:00:00Z`)
            : null;
        if (!parsedDate || Number.isNaN(parsedDate.getTime()) ||
            parsedDate.toISOString().slice(0, 10) !== visitDate) {
            errors.push({ row: rowNumber, message: '현장방문날짜는 실제 날짜인 YYYY-MM-DD 형식이어야 합니다.' });
        }
        for (const [value, label, maxLength] of [
            [deviceName, '장비명', 100],
            [existingVersion, '기존 설치 버전', 50],
            [upgradeVersion, '업그레이드 버전', 50],
        ]) {
            if (!value || [...value].length > maxLength) {
                errors.push({ row: rowNumber, message: `${label}을(를) 입력하고 ${maxLength}자 이내로 작성하세요.` });
            }
        }
        if (!Number.isInteger(rackCount) || rackCount < 1 || rackCount > 100) {
            errors.push({ row: rowNumber, message: '축전지 Rack 수는 1~100 사이의 정수여야 합니다.' });
        }
        if (!moduleCountsText || !moduleCounts.every((count) => Number.isInteger(count) && count >= 1 && count <= 10)) {
            errors.push({ row: rowNumber, message: 'Rack별 모듈 수는 쉼표로 구분한 1~10 사이의 정수여야 합니다.' });
        } else if (moduleCounts.length !== rackCount) {
            errors.push({ row: rowNumber, message: 'Rack 수와 쉼표로 구분한 모듈 수의 개수가 일치해야 합니다.' });
        }
        records.push({
            visit_date: visitDate || '',
            device_name: deviceName || '',
            existing_version: existingVersion || '',
            upgrade_version: upgradeVersion || '',
            rack_count: rackCount,
            module_counts: moduleCounts,
            ...extra,
            source_row: rowNumber,
        });
    }

    if (records.length === 0 && errors.length === 0) {
        errors.push({ row: null, message: '등록할 현장 정보가 없습니다. 두 번째 행부터 값을 입력하세요.' });
    }
    return { records, errors };
}

async function readImportWorkbook(file) {
    const entries = await readXlsxEntries(file);
    const workbookBytes = entries.get('xl/workbook.xml');
    const relationshipsBytes = entries.get('xl/_rels/workbook.xml.rels');
    if (!workbookBytes || !relationshipsBytes) {
        throw new Error('Excel 통합 문서 구조가 올바르지 않습니다.');
    }
    const workbook = parseXml(workbookBytes, '통합 문서');
    const relationships = parseXml(relationshipsBytes, '통합 문서 관계');
    const sheet = [...workbook.getElementsByTagNameNS('*', 'sheet')]
        .find((item) => item.getAttribute('name') === '설치 정보');
    if (!sheet) {
        throw new Error('"설치 정보" 시트를 찾을 수 없습니다. 제공된 템플릿을 사용해 주세요.');
    }
    const relationshipId = sheet.getAttributeNS(
        'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
        'id',
    );
    const relation = [...relationships.getElementsByTagNameNS('*', 'Relationship')]
        .find((item) => item.getAttribute('Id') === relationshipId);
    if (!relation) {
        throw new Error('설치 정보 시트 연결을 찾을 수 없습니다.');
    }
    const sheetPath = packagePath('xl/workbook.xml', relation.getAttribute('Target'));
    const sheetBytes = entries.get(sheetPath);
    if (!sheetBytes) {
        throw new Error('설치 정보 시트 데이터를 찾을 수 없습니다.');
    }
    const sharedStringsBytes = entries.get('xl/sharedStrings.xml');
    const sharedStrings = sharedStringsBytes
        ? parseSharedStrings(parseXml(sharedStringsBytes, '공유 문자열'))
        : [];
    return parseImportRows(parseXml(sheetBytes, '설치 정보 시트'), sharedStrings);
}

function renderImportPreview(records, errors) {
    pendingImportRecords = records;
    importValidationErrors = errors;
    importPreview.hidden = false;
    importSummary.textContent = `${records.length}개 현장 · ${errors.length}개 오류`;
    importMessage.textContent = errors.length > 0
        ? '오류가 하나라도 있으면 등록할 수 없습니다. Excel의 해당 행을 수정한 뒤 다시 업로드하세요.'
        : '아래 내용을 확인하세요. 등록을 누르면 모든 현장이 한 번에 저장됩니다.';
    importMessage.classList.toggle('is-error', errors.length > 0);
    applyImportButton.disabled = records.length === 0 || errors.length > 0;
    importErrors.replaceChildren();
    for (const error of errors) {
        const item = document.createElement('li');
        item.textContent = `${error.row ? `${error.row}행: ` : ''}${error.message}`;
        importErrors.append(item);
    }
    importRows.replaceChildren();
    for (const record of records) {
        const row = document.createElement('article');
        row.className = 'import-row';
        const heading = document.createElement('strong');
        heading.textContent = `${record.source_row}행 · ${record.visit_date} · ${record.device_name}`;
        const detail = document.createElement('span');
        detail.textContent = `${versionDisplay(record, 'existing_version')} → ${versionDisplay(record, 'upgrade_version')} · Rack ${record.rack_count}개 · 모듈 ${moduleSummary(record)}`;
        row.append(heading, detail);
        importRows.append(row);
    }
}

async function handleImportFileChange() {
    const requestId = ++importReadSequence;
    const file = importFile.files?.[0];
    pendingImportRecords = [];
    importValidationErrors = [];
    importPreview.hidden = !file;
    if (!file) {
        return;
    }

    applyImportButton.disabled = true;
    importSummary.textContent = 'Excel 파일을 확인하고 있습니다.';
    importMessage.textContent = '';
    importErrors.replaceChildren();
    importRows.replaceChildren();
    try {
        const result = await readImportWorkbook(file);
        if (requestId !== importReadSequence) {
            return;
        }
        renderImportPreview(result.records, result.errors);
    } catch (error) {
        if (requestId !== importReadSequence) {
            return;
        }
        renderImportPreview([], [{ row: null, message: error.message }]);
    }
}

async function applyImport() {
    if (pendingImportRecords.length === 0 || importValidationErrors.length > 0) {
        return;
    }
    applyImportButton.disabled = true;
    importMessage.classList.remove('is-error');
    importMessage.textContent = '일괄 등록 중입니다. 창을 닫지 마세요.';
    try {
        const response = await authenticatedFetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({
                action: 'bulk_create',
                records: pendingImportRecords,
            }),
        });
        const result = await response.json();
        if (!response.ok) {
            if (Array.isArray(result.row_errors)) {
                const errors = result.row_errors.flatMap((rowError) => (
                    rowError.messages.map((message) => ({
                        row: rowError.row,
                        message,
                    }))
                ));
                renderImportPreview(pendingImportRecords, errors);
            }
            throw new Error(result.error || '일괄 등록을 완료하지 못했습니다.');
        }

        importFile.value = '';
        importPreview.hidden = true;
        importRows.replaceChildren();
        pendingImportRecords = [];
        importValidationErrors = [];
        setFormMessage(`${result.created_count}개 현장 기록을 모두 등록했습니다.`);
        await loadData();
    } catch (error) {
        importMessage.textContent = error.message;
        importMessage.classList.add('is-error');
        applyImportButton.disabled = pendingImportRecords.length === 0 || importValidationErrors.length > 0;
    }
}

function exportExcel(filename = exportBaseName()) {
    const rows = exportRows();
    const sheetRows = rows.map((row, rowIndex) => {
        const cells = row.map((value, columnIndex) => {
            const reference = `${columnName(columnIndex)}${rowIndex + 1}`;
            const style = rowIndex === 0 ? ' s="1"' : '';
            if (rowIndex > 0 && columnIndex === 4) {
                return `<c r="${reference}" t="n"><v>${Number(value)}</v></c>`;
            }
            return `<c r="${reference}" t="inlineStr"${style}><is><t xml:space="preserve">${xmlEscape(value)}</t></is></c>`;
        }).join('');
        return `<row r="${rowIndex + 1}">${cells}</row>`;
    }).join('');
    const files = [
        {
            name: '[Content_Types].xml',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>',
        },
        {
            name: '_rels/.rels',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        },
        {
            name: 'xl/workbook.xml',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="12000" activeTab="0"/></bookViews><sheets><sheet name="설치 정보" sheetId="1" r:id="rId1"/></sheets></workbook>',
        },
        {
            name: 'xl/_rels/workbook.xml.rels',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        },
        {
            name: 'xl/styles.xml',
            content: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="맑은 고딕"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="맑은 고딕"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF3157B7"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>',
        },
        {
            name: 'xl/worksheets/sheet1.xml',
            content: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="15" customWidth="1"/><col min="2" max="4" width="22" customWidth="1"/><col min="5" max="5" width="14" customWidth="1"/><col min="6" max="6" width="48" customWidth="1"/></cols><sheetData>${sheetRows}</sheetData><autoFilter ref="A1:K${rows.length}"/></worksheet>`,
        },
    ];
    downloadBlob(createZip(files), `${filename}.xlsx`);
}

function addReportElement(parent, tagName, className, text) {
    const element = document.createElement(tagName);
    if (className) {
        element.className = className;
    }
    if (text !== undefined) {
        element.textContent = text;
    }
    parent.append(element);
    return element;
}

function buildPrintableReport(isCustomerReport) {
    const reportDate = new Intl.DateTimeFormat('ko-KR', { dateStyle: 'long' }).format(new Date());
    const devices = [...new Set(displayedRecords.map((record) => record.device_name))];
    const rackCount = displayedRecords.reduce((sum, record) => sum + record.rack_count, 0);
    const moduleCount = displayedRecords.reduce(
        (sum, record) => sum + record.module_counts.reduce((rackSum, count) => rackSum + count, 0),
        0,
    );

    printReport.replaceChildren();
    printReport.className = `print-report${isCustomerReport ? ' is-customer-report' : ''}`;
    addReportElement(printReport, 'p', 'print-kicker', 'INSTALLED MANAGEMENT VERSION');
    addReportElement(
        printReport,
        'h1',
        'print-title',
        isCustomerReport ? '축전지 시스템 설치 버전 변경 보고서' : '설치 정보 조회 결과',
    );
    appendInstallationReportChart(printReport, displayedFilterParams.device || '');
    addReportElement(
        printReport,
        'p',
        'print-subtitle',
        isCustomerReport
            ? '현장 설치 및 버전 변경 내역을 아래와 같이 보고드립니다.'
            : '설치 정보 조회 화면의 현재 필터 결과',
    );

    const completedCount = displayedRecords.filter((record) => record.work_status === '작업완료').length;
    const pendingStatuses = ['방문예정', '작업중', '작업실패', '작업보류'];
    const pendingCounts = pendingStatuses.map((status) => (
        displayedRecords.filter((record) => (record.work_status || '방문예정') === status).length
    ));
    const incompleteCount = displayedRecords.length - completedCount;
    addReportElement(printReport, 'h2', 'print-section-title', '작업 진행 현황');
    const meta = addReportElement(printReport, 'div', 'print-meta');
    addReportElement(meta, 'h3', 'print-meta-heading', '전체 작업 요약');
    for (const [label, value] of [
        ['전체 작업', `${displayedRecords.length}건`],
        ['작업 완료', `${completedCount}건`],
        ['미완료', `${incompleteCount}건`],
        ['완료율', `${displayedRecords.length ? (completedCount / displayedRecords.length * 100).toFixed(1) : '0.0'}%`],
        ...pendingStatuses.map((status, index) => [status, `${pendingCounts[index]}건`]),
        ['기타', `${incompleteCount - pendingCounts.reduce((sum, count) => sum + count, 0)}건`],
    ]) {
        if (label === pendingStatuses[0]) {
            addReportElement(meta, 'h3', 'print-meta-heading print-meta-divider', '미완료 작업 상세');
        }
        const item = addReportElement(meta, 'div', 'print-meta-item');
        addReportElement(item, 'span', 'print-meta-label', label);
        addReportElement(item, 'strong', '', value);
    }
    addReportElement(printReport, 'p', 'print-status-caption',
        '현재 조회·내보내기 대상 기록 기준입니다. 미완료는 방문예정·작업중·작업실패·작업보류·기타를 포함합니다.');

    if (isCustomerReport) {
        addReportElement(printReport, 'h2', 'print-section-title', '작업 요약');
        const summary = addReportElement(printReport, 'div', 'print-summary-grid');
        for (const [value, label] of [
            [displayedRecords.length, '조회된 설치 기록'],
            [devices.length, '대상 장비 종류'],
            [rackCount, '대상 Rack 합계'],
            [moduleCount, '모듈 합계'],
        ]) {
            const card = addReportElement(summary, 'div', 'print-summary-card');
            addReportElement(card, 'strong', '', String(value));
            addReportElement(card, 'span', '', label);
        }

        const versions = [...new Set(
            displayedRecords.map((record) => `${versionDisplay(record, 'existing_version')} → ${versionDisplay(record, 'upgrade_version')}`),
        )];
        addReportElement(
            printReport,
            'p',
            'print-overview',
            displayedRecords.length === 0
                ? '선택한 조회 조건에 해당하는 설치 기록이 없습니다.'
                : `조회 조건에 해당하는 ${displayedRecords.length}건의 현장 설치 기록을 정리했습니다. ` +
                  `장비 ${devices.join(', ')}에 대해 확인된 버전 변경 내역은 ${versions.join(' / ')}입니다.`,
        );
        addReportElement(printReport, 'h2', 'print-section-title', '현장별 설치 상세');
    }

    if (displayedRecords.length === 0) {
        addReportElement(printReport, 'p', 'print-no-records', '조회 조건에 해당하는 설치 기록이 없습니다.');
    } else {
        const table = addReportElement(printReport, 'table', 'print-record-table');
        const thead = addReportElement(table, 'thead');
        const header = addReportElement(thead, 'tr');
        for (const heading of ['방문 날짜', '장비명', '기존 버전', '업그레이드 버전', 'Rack 수', 'Rack별 모듈 수']) {
            addReportElement(header, 'th', '', heading);
        }
        const fills = ['EAF3FF', 'E6F6EF', 'FFF1DF', 'F2EDFF'];
        for (const [index, record] of displayedRecords.entries()) {
            const tbody = addReportElement(table, 'tbody');
            if (isCustomerReport) {
                tbody.dataset.fill = fills[index % fills.length];
                tbody.style.setProperty('--site-fill', '#' + tbody.dataset.fill);
            }
            const row = addReportElement(tbody, 'tr');
            for (const value of [
                record.visit_date,
                record.device_name,
                versionDisplay(record, 'existing_version'),
                versionDisplay(record, 'upgrade_version'),
                `${record.rack_count}개`,
                moduleSummary(record),
            ]) {
                addReportElement(row, 'td', '', String(value));
            }
            const details = additionalRecordDetails(record);
            if (details.length) {
                const detailRow = addReportElement(tbody, 'tr');
                const detailCell = addReportElement(detailRow, 'td', 'record-site-detail');
                for (const [label, value] of details) {
                    const style = label === '설치장소(국소)' ? 'site-name' : label === '작업상태' ? 'site-status' : '';
                    const field = addReportElement(detailCell, 'div', style, `${label}: ${value}`);
                    if (style === 'site-status' && record.work_status === '작업완료') {
                        field.classList.add('is-complete');
                    }
                }
                detailCell.colSpan = 6;
            }
        }
    }

    if (isCustomerReport) {
        const notes = addReportElement(printReport, 'section', 'print-notes');
        addReportElement(notes, 'h2', 'print-section-title', '참고 사항');
        addReportElement(
            notes,
            'p',
            '',
            '본 문서는 설치 정보 관리 시스템에 등록된 현장 방문 기록을 기준으로 작성되었습니다. ' +
            '설치 버전 및 Rack별 모듈 구성은 현장에서 확인·입력된 기록을 나타냅니다.',
        );
    }

    addReportElement(printReport, 'p', 'print-footer', `Installed Management Version · ${reportDate}`);
}

﻿function buildWordDocument(report) {
    const mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
    const schema = 'http://schemas.openxmlformats.org';
    const customer = report.classList.contains('is-customer-report');
    const body = [];
    function paragraph(value, size = 19, color = '24364B', bold = false, keep = false) {
        const text = xmlEscape(value).split(/\r?\n/).map(line =>
            `<w:t xml:space="preserve">${line}</w:t>`).join('<w:br/>');
        return `<w:p><w:pPr>${keep ? '<w:keepNext/>' : ''}<w:spacing w:before="${keep ? 140 : 0}" w:after="65"/></w:pPr>` +
            `<w:r><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="맑은 고딕"/>${bold ? '<w:b/>' : ''}` +
            `<w:color w:val="${color}"/><w:sz w:val="${size}"/></w:rPr>${text}</w:r></w:p>`;
    }

    function siteTable(table) {
        const headings = Array.from(table.tHead.rows[0].cells, cell => cell.textContent);
        for (const group of table.tBodies) {
            const values = Array.from(group.rows[0].cells, cell => cell.textContent);
            const lines = [paragraph(`${values[0]}   ·   ${values[1]}`, 21, '244B64', true)];
            for (let i = 2; i < values.length; i += 2) {
                lines.push(paragraph(`${headings[i]}: ${values[i]}    |    ${headings[i + 1]}: ${values[i + 1]}`));
            }
            for (const field of group.querySelectorAll('.record-site-detail > div')) {
                const highlight = customer && field.matches('.site-name, .site-status');
                const ink = field.matches('.site-status.is-complete') ? '863654' : '163E69';
                lines.push(highlight ? paragraph(field.textContent, 24, ink, true) : paragraph(field.textContent));
            }
            const margins = ['top', 'left', 'bottom', 'right'].map(side =>
                `<w:${side} w:w="125" w:type="dxa"/>`).join('');
            body.push(`<w:tbl><w:tblPr><w:tblW w:w="9900" w:type="dxa"/><w:tblCellMar>${margins}</w:tblCellMar></w:tblPr>` +
                '<w:tblGrid><w:gridCol w:w="9900"/></w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>' +
                `<w:tc><w:tcPr><w:tcW w:w="9900" w:type="dxa"/><w:shd w:val="clear" w:fill="${group.dataset.fill || 'F5F7FA'}"/>` +
                `</w:tcPr>${lines.join('')}</w:tc></w:tr></w:tbl>`, paragraph('', 6));
        }
    }

    // Read only the printable view, including its filtered and masked field values.
    function append(node) {
        if (node.matches('table')) {
            siteTable(node);
        } else if (node.matches('.print-status-dashboard')) {
            append(node.querySelector('h2'));
            append(node.querySelector('.print-status-caption'));
            const stacks = node.querySelectorAll('.device-stack');
            for (const stack of stacks) body.push(paragraph(stack.getAttribute('aria-label'), 17));
            if (!stacks.length) body.push(paragraph('표시할 작업 현황이 없습니다.'));
        } else if (node.matches('.print-meta, .print-summary-grid')) {
            let items = [];
            for (const item of node.children) {
                if (item.matches('h3')) {
                    if (items.length) body.push(paragraph(items.join('   ·   ')));
                    items = [];
                    append(item);
                } else {
                    items.push(item.querySelector('span').textContent + ' ' + item.querySelector('strong').textContent);
                }
            }
            body.push(paragraph(items.join('   ·   ')));
        } else if (node.matches('h1,h2,h3')) {
            body.push(paragraph(node.textContent, { H1: 34, H2: 26, H3: 21 }[node.tagName], '184C62', true, true));
        } else if (node.matches('p')) {
            const small = node.matches('.print-kicker, .print-footer, .print-status-caption');
            body.push(small ? paragraph(node.textContent, 17, '526679') : paragraph(node.textContent));
        } else {
            for (const child of node.children) append(child);
        }
    }
    append(report);
    const section = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="950" w:right="990" w:bottom="950" w:left="990" w:header="450" w:footer="450" w:gutter="0"/></w:sectPr>';
    return createZip([
        { name: '[Content_Types].xml', content: `<Types xmlns="${schema}/package/2006/content-types">` +
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
            `<Override PartName="/word/document.xml" ContentType="${mime}.main+xml"/></Types>` },
        { name: '_rels/.rels', content: `<Relationships xmlns="${schema}/package/2006/relationships">` +
            `<Relationship Id="rId1" Type="${schema}/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>` },
        { name: 'word/document.xml', content: `<w:document xmlns:w="${schema}/wordprocessingml/2006/main"><w:body>${body.join('')}${section}</w:body></w:document>` },
    ], mime);
}

function showExportMessage(message, isError = false) {
    exportMessage.textContent = message;
    exportMessage.classList.toggle('is-error', isError);
}

function exportResults() {
    if (displayedRecords.length === 0) {
        showExportMessage('내보낼 설치 정보가 없습니다. 조회 조건을 확인해 주세요.', true);
        return;
    }

    if (exportFormat.value === 'csv') {
        exportCsv();
        showExportMessage(`${displayedRecords.length}건의 조회 결과를 CSV 파일로 내보냈습니다.`);
        return;
    }

    if (exportFormat.value === 'excel') {
        exportExcel();
        showExportMessage(`${displayedRecords.length}건의 조회 결과를 Excel 통합 문서로 내보냈습니다.`);
        return;
    }

    buildPrintableReport(reportFormat.checked);
    if (exportFormat.value === 'word') {
        try {
            const filename = exportBaseName() + (reportFormat.checked ? '_보고서' : '');
            downloadBlob(buildWordDocument(printReport), filename + '.docx');
            showExportMessage('워드 문서를 다운로드했습니다.');
        } catch (error) {
            console.error(error);
            showExportMessage('워드 문서를 만들지 못했습니다.', true);
        } finally {
            printReport.replaceChildren();
            printReport.className = 'print-report';
        }
        return;
    }
    exportCsv();
    const originalTitle = document.title;
    document.title = `${exportBaseName()}${reportFormat.checked ? '_보고서' : ''}`;
    showExportMessage('CSV 파일을 다운로드했습니다. 인쇄 창에서 PDF로 저장해 주세요.');
    window.addEventListener('afterprint', () => {
        printReport.replaceChildren();
        printReport.className = 'print-report';
        document.title = originalTitle;
    }, { once: true });
    window.print();
}

function navigationLinks(address, destination) {
    const name = encodeURIComponent(address);
    const app = encodeURIComponent(location.origin);
    if (!destination) return [
        ['T맵', `tmap://search?name=${name}`],
        ['카카오맵', `kakaomap://search?q=${name}`],
        ['네이버지도', `nmap://search?query=${name}&appname=${app}`],
    ];
    const { lat, lng } = destination;
    return [
        ['T맵', `tmap://route?goalx=${lng}&goaly=${lat}&goalname=${name}`],
        ['카카오맵', `kakaomap://route?ep=${lat},${lng}&by=car`],
        ['네이버지도', `nmap://navigation?dlat=${lat}&dlng=${lng}&dname=${name}&appname=${app}`],
    ];
}

async function openNavigation(record) {
    const address = record.address.trim();
    const dialog = document.createElement('dialog');
    dialog.className = 'navigation-dialog';
    dialog.setAttribute('aria-label', '네비게이션 연결');
    dialog.innerHTML = `<strong>네비게이션 연결</strong><p></p>
        <p role="status">도착지를 확인하고 있습니다.</p><div></div>
        <button type="button">닫기</button>`;
    dialog.querySelector('p').textContent = address;
    dialog.querySelector('button').onclick = () => dialog.close();
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    const status = dialog.querySelector('[role="status"]');
    try {
        const response = await authenticatedFetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: 'navigation', record_id: record.id, address }),
        });
        const data = await response.json();
        if (!response.ok) {
            status.textContent = data.error || '주소를 확인할 수 없습니다.';
            return;
        }
        status.textContent = data.destination
            ? '휴대폰에 설치된 앱을 선택하면 이 주소가 도착지로 설정됩니다.'
            : '좌표를 확인하지 못했습니다. 설치된 앱에서 주소를 검색한 뒤 도착지를 선택해 주세요.';
        for (const [label, href] of navigationLinks(address, data.destination)) {
            const link = document.createElement('a');
            link.href = href;
            link.textContent = label + (data.destination ? ' 길찾기' : ' 주소 검색');
            dialog.querySelector('div').append(link);
        }
    } catch {
        status.textContent = '주소 조회에 실패했습니다. 연결 상태를 확인한 뒤 다시 시도해 주세요.';
    }
}

function createRecordCard(record, index = 0) {
    const article = document.createElement('article');
    article.className = 'record-card';
    article.dataset.recordId = String(record.id);

    const main = document.createElement('div');
    main.className = 'record-main';
    const titleRow = document.createElement('div');
    titleRow.className = 'record-title-row';
    const selection = document.createElement('input');
    selection.className = 'record-selection';
    selection.type = 'checkbox';
    selection.setAttribute('aria-label', `${record.visit_date} ${record.device_name} 기록 선택`);
    selection.checked = selectedRecordIds.has(record.id);
    const title = document.createElement('h3');
    title.textContent = `${index + 1}. ${record.device_name}`;
    const date = document.createElement('time');
    date.dateTime = record.visit_date;
    date.textContent = formatDate(record.visit_date);
    titleRow.append(selection, title, date);

    const versions = document.createElement('p');
    versions.className = 'record-versions';
    versions.append(
        document.createTextNode(versionDisplay(record, 'existing_version')),
        document.createTextNode('  →  '),
        document.createTextNode(versionDisplay(record, 'upgrade_version')),
    );
    main.append(titleRow, versions);
    for (const [label, value] of additionalRecordDetails(record, false)) {
        const detail = document.createElement('p');
        detail.className = 'record-site-detail';
        detail.textContent = `${label}: ${value}`;
        main.append(detail);
        if (label === '주소' && value.trim()) {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'navigation-button';
            button.textContent = '네비게이션 연결';
            button.setAttribute('aria-haspopup', 'dialog');
            button.addEventListener('click', () => openNavigation(record));
            main.append(button);
        }
    }

    if (record.photos?.length) installationPhotos.show(main, record.photos);
    const rackSummary = document.createElement('div');
    rackSummary.className = 'record-racks';
    const rackLabel = document.createElement('span');
    rackLabel.className = 'rack-total';
    const totalModuleCount = record.module_counts.reduce((sum, count) => sum + Number(count), 0)
        + Number(record.stored_module_count ?? 0);
    rackLabel.textContent = `Rack ${record.rack_count}개, 총 모듈 수: ${totalModuleCount}개`;
    const moduleSummary = document.createElement('span');
    moduleSummary.className = 'module-summary';
    moduleSummary.textContent = record.module_counts
        .map((count, index) => `${recordRackName(record, index)} ${count}대`)
        .join(' · ') + `, Rack 외 보관 모듈 수: ${record.stored_module_count ?? 0}대`;
    const editButton = document.createElement('button');
    editButton.className = 'record-edit-button';
    editButton.type = 'button';
    editButton.dataset.action = 'edit';
    editButton.textContent = '수정';
    editButton.setAttribute('aria-label', `${record.visit_date} ${record.device_name} 설치 기록 수정`);
    rackSummary.append(rackLabel, moduleSummary, editButton);
    article.append(main, rackSummary);
    return article;
}

function setRecordDeletePermission(allowed) {
    canDeleteRecords = allowed === true;
    for (const button of [selectAllRecords, deleteSelectedButton, deleteFilteredButton]) {
        button.title = canDeleteRecords ? '' : '설치 정보를 삭제할 권한이 없습니다.';
    }
    updateRecordActionControls();
}

function updateRecordActionControls() {
    const visibleIds = displayedRecords.map((record) => record.id);
    const selectedVisibleCount = visibleIds.filter((id) => selectedRecordIds.has(id)).length;
    selectedCount.textContent = `(${selectedVisibleCount})`;
    selectAllRecords.checked = visibleIds.length > 0 && selectedVisibleCount === visibleIds.length;
    selectAllRecords.indeterminate = selectedVisibleCount > 0 && selectedVisibleCount < visibleIds.length;
    selectAllRecords.disabled = !canDeleteRecords || isLoadingRecords || isMutatingRecords || visibleIds.length === 0;
    deleteSelectedButton.disabled = !canDeleteRecords || isLoadingRecords || isMutatingRecords || selectedVisibleCount === 0;
    deleteFilteredButton.disabled = !canDeleteRecords || isLoadingRecords || isMutatingRecords || visibleIds.length === 0;
}

function setRecordActionMessage(message, isError = false) {
    recordActionMessage.textContent = message;
    recordActionMessage.classList.toggle('is-error', isError);
}

function setEditMode(recordId = null) {
    editingRecordId = recordId;
    const isEditing = recordId !== null;
    entryPanel.classList.toggle('is-editing', isEditing);
    formTitle.textContent = isEditing ? '설치 정보 수정' : '설치 정보 입력';
    saveButton.textContent = isEditing ? '수정 내용 저장' : '＋ 방문 기록 저장';
    cancelEditButton.hidden = !isEditing;
}

function startEditingRecord(record, returnToQuery = false) {
    const card = returnToQuery ? historyList.querySelector(`[data-record-id="${record.id}"]`) : null;
    editReturnPosition = returnToQuery ? { id: record.id, scrollY: window.scrollY, offset: card?.getBoundingClientRect().top ?? 0 } : null;
    if (![...deviceSelect.options].some((option) => option.value === record.device_name)) {
        const option = document.createElement('option');
        option.value = record.device_name;
        option.textContent = record.device_name;
        deviceSelect.insertBefore(option, deviceSelect.lastElementChild);
    }
    deviceSelect.value = record.device_name;
    updateCustomDeviceField();
    visitDateInput.value = record.visit_date;
    existingVersionInput.value = record.existing_version;
    upgradeVersionInput.value = record.upgrade_version;
    rackCountInput.value = String(record.rack_count);
    renderRackModules(record.rack_count, record.module_counts, record.rack_names);
    previousRecordSelect.value = '';
    setEditMode(record.id);
    editingRevision = Number(record.revision);
    installationPhotos.reset(record.photos);
    fillAdditionalFields(record);
    setFormMessage(`${record.visit_date} ${record.device_name} 기록을 수정 중입니다.`);
    setActiveTab('entry');
    requestAnimationFrame(() => entryPanel.scrollIntoView({ block: 'start', behavior: 'smooth' }));
}

function restoreEditedRecordPosition(position) {
    setActiveTab('query', false);
    requestAnimationFrame(() => {
        const card = historyList.querySelector(`[data-record-id="${position.id}"]`);
        const top = card ? window.scrollY + card.getBoundingClientRect().top - position.offset : position.scrollY;
        window.scrollTo({ top: Math.max(0, top), behavior: 'instant' });
        card?.querySelector('[data-action="edit"]')?.focus({ preventScroll: true });
        setRecordActionMessage(card ? '수정 내용을 저장했습니다.' : '수정 내용을 저장했습니다. 해당 기록은 현재 조회 조건에 포함되지 않습니다.');
    });
}

function resetEntryForm() {
    editReturnPosition = null;
    recordForm.reset();
    installationPhotos.reset();
    fillAdditionalFields();
    visitDateInput.value = today();
    deviceSelect.value = [...deviceSelect.options].some((option) => option.value === 'SMU02C + Door LCD')
        ? 'SMU02C + Door LCD'
        : deviceSelect.options[0].value;
    rackCountInput.value = '1';
    updateCustomDeviceField();
    applyDeviceVersionDefault();
    renderRackModules(1);
    previousRecordSelect.value = '';
    setEditMode();
}

function currentDateMode() {
    return dateModeInputs.find((input) => input.checked)?.value ?? 'all';
}

function updateDateFields() {
    const mode = currentDateMode();
    singleDateFields.hidden = mode !== 'day';
    dateRangeFields.hidden = mode !== 'range';
    filterDate.required = mode === 'day';
    filterStartDate.required = mode === 'range';
    filterEndDate.required = mode === 'range';
}

function buildQueryString() {
    const params = new URLSearchParams();
    const mode = currentDateMode();
    params.set('date_mode', mode);

    if (mode === 'day') {
        params.set('date', filterDate.value);
    } else if (mode === 'range') {
        params.set('start_date', filterStartDate.value);
        params.set('end_date', filterEndDate.value);
    }
    if (deviceFilter.value) {
        params.set('device', deviceFilter.value);
    }
    if (versionFilter.value) {
        params.set('version', versionFilter.value);
    }
    if (workStatusFilter.value) {
        params.set('work_status', workStatusFilter.value);
    }
    return params;
}

async function loadData() {
    closeContactReveal();
    const requestId = ++requestSequence;
    const queryParams = buildQueryString();
    isLoadingRecords = true;
    updateRecordActionControls();
    refreshButton.disabled = true;
    exportButton.disabled = true;
    filterMessage.textContent = '';

    try {
        const response = await authenticatedFetch(`api.php?${queryParams.toString()}`, {
            headers: { Accept: 'application/json' },
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || '기록을 불러오지 못했습니다.');
        }
        if (requestId !== requestSequence) {
            return;
        }

        renderDevices(data.devices);
        renderInstallationDashboard(data.installation_summary, data.devices);
        renderModuleMap(data.module_map_records, data.devices);
        renderInputHistory(data.input_history, data.existing_versions, data.upgrade_versions);
        fillSelect(deviceFilter, data.devices, '전체 장비');
        fillSelect(versionFilter, data.current_versions, '전체 버전');

        displayedRecords = data.records;
        displayedFilterParams = Object.fromEntries(queryParams.entries());
        const visibleIds = new Set(displayedRecords.map((record) => record.id));
        selectedRecordIds = new Set([...selectedRecordIds].filter((id) => visibleIds.has(id)));
        exportButton.disabled = displayedRecords.length === 0;
        historyList.replaceChildren();
        recordCount.textContent = `총 ${data.records.length}건`;
        if (data.records.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'empty-state';
            empty.textContent = '조건에 맞는 설치 정보가 없습니다.';
            historyList.append(empty);
        } else {
            for (const [index, record] of data.records.entries()) {
                historyList.append(createRecordCard(record, index));
            }
        }
        updateRecordActionControls();
    } catch (error) {
        if (requestId !== requestSequence) {
            return;
        }
        recordCount.textContent = '기록을 불러오지 못했습니다.';
        renderInstallationDashboard(null);
        renderModuleMap(null);
        displayedRecords = [];
        selectedRecordIds.clear();
        exportButton.disabled = true;
        historyList.replaceChildren();
        const errorMessage = document.createElement('p');
        errorMessage.className = 'empty-state is-error';
        errorMessage.textContent = error.message;
        historyList.append(errorMessage);
        filterMessage.textContent = error.message;
        updateRecordActionControls();
    } finally {
        if (requestId === requestSequence) {
            refreshButton.disabled = false;
            isLoadingRecords = false;
            updateRecordActionControls();
        }
    }
}

function scheduleFilterLoad() {
    window.clearTimeout(filterTimer);
    filterTimer = window.setTimeout(loadData, 180);
}

function formatActivityTime(value) {
    const timestamp = new Date(`${value.replace(' ', 'T')}Z`);
    if (Number.isNaN(timestamp.getTime())) {
        return value;
    }
    return new Intl.DateTimeFormat('ko-KR', {
        dateStyle: 'medium',
        timeStyle: 'medium',
        timeZone: 'Asia/Seoul',
    }).format(timestamp);
}

function createActivityCard(activity) {
    const details = activity.details ?? {};
    const siteName = details.record?.site_name?.trim() || '설치장소 미입력';
    const deviceName = details.record?.device_name?.trim() || '장비명 미입력';
    const displaySummary = `[${siteName} > ${deviceName}] ${activity.summary}`;
    const labels = {
        create: '등록',
        update: '수정',
        delete: '삭제',
    };
    const article = document.createElement('article');
    article.className = 'activity-item';

    const time = document.createElement('time');
    time.className = 'activity-time';
    time.dateTime = `${activity.occurred_at.replace(' ', 'T')}Z`;
    time.textContent = formatActivityTime(activity.occurred_at);

    const metadata = document.createElement('div');
    metadata.className = 'activity-metadata';
    const ip = document.createElement('div');
    ip.className = 'activity-ip';
    ip.textContent = `IP: ${details.ip_address || '기록 없음'}`;
    metadata.append(time, ip);

    const content = document.createElement('div');
    content.className = 'activity-content';
    const titleRow = document.createElement('div');
    titleRow.className = 'activity-title-row';
    const badge = document.createElement('span');
    badge.className = `activity-badge is-${activity.action}`;
    badge.textContent = labels[activity.action] ?? '작업';
    const summary = document.createElement('strong');
    summary.className = 'activity-summary';
    summary.textContent = displaySummary;
    titleRow.append(badge, summary);
    if (canDeleteActivity) {
        const select = document.createElement('input');
        select.type = 'checkbox';
        select.className = 'activity-selection record-selection';
        select.setAttribute('aria-label', `${displaySummary} 작업이력 선택`);
        select.addEventListener('change', () => {
            if (select.checked) selectedActivityIds.add(activity.id);
            else selectedActivityIds.delete(activity.id);
            updateActivityDeleteControls();
        });
        titleRow.prepend(select);
    }
    content.append(titleRow);

    const detailLines = [];
    if (activity.action === 'update' && details.changes) {
        for (const [field, change] of Object.entries(details.changes)) {
            detailLines.push(`${field}: ${change.before} → ${change.after}`);
        }
    } else if (details.record) {
        const record = details.record;
        detailLines.push(`Rack ${record.rack_count}개 · 모듈 ${moduleSummary(record)}`);
    }
    if (detailLines.length > 0) {
        const detailList = document.createElement('div');
        detailList.className = 'activity-details';
        for (const line of detailLines) {
            const detail = document.createElement('p');
            detail.className = 'activity-detail-line';
            detail.textContent = line;
            detailList.append(detail);
        }
        content.append(detailList);
    }
    article.append(metadata, content);
    return article;
}

async function loadActivityLog() {
    activityIds = [];
    selectedActivityIds.clear();
    updateActivityDeleteControls();
    const requestId = ++activityRequestSequence;
    refreshActivityButton.disabled = true;
    activityMessage.textContent = '';
    try {
        const response = await authenticatedFetch('api.php?action=activity', {
            headers: { Accept: 'application/json' },
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || '작업 이력을 불러오지 못했습니다.');
        }
        if (requestId !== activityRequestSequence) {
            return;
        }
        const activities = data.activities;
        setActivityPermission(data.can_delete_activity);
        if (!Array.isArray(activities)) {
            throw new Error('작업 이력 응답 형식이 올바르지 않습니다.');
        }
        activityCount.textContent = `최근 1년 · 총 ${activities.length}건`;
        activityIds = activities.map(activity => activity.id);
        activityList.replaceChildren();
        if (activities.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'empty-state';
            empty.textContent = '최근 1년간 등록·수정·삭제된 작업이 없습니다.';
            activityList.append(empty);
        } else {
            for (const activity of activities) {
                activityList.append(createActivityCard(activity));
            }
        }
    } catch (error) {
        if (requestId !== activityRequestSequence) {
            return;
        }
        activityCount.textContent = '작업 이력을 불러오지 못했습니다.';
        activityList.replaceChildren();
        const errorMessage = document.createElement('p');
        errorMessage.className = 'empty-state is-error';
        errorMessage.textContent = error.message;
        activityList.append(errorMessage);
        activityMessage.textContent = error.message;
    } finally {
        if (requestId === activityRequestSequence) {
            refreshActivityButton.disabled = deletingActivity;
            updateActivityDeleteControls();
        }
    }
}

function setActiveTab(tab, refresh = true) {
    const showQuery = tab === 'query';
    const showActivity = tab === 'activity';
    entryTab.classList.toggle('is-active', !showQuery && !showActivity);
    queryTab.classList.toggle('is-active', showQuery);
    activityTab.classList.toggle('is-active', showActivity);
    entryTab.setAttribute('aria-selected', String(!showQuery && !showActivity));
    queryTab.setAttribute('aria-selected', String(showQuery));
    activityTab.setAttribute('aria-selected', String(showActivity));
    entryTab.tabIndex = showQuery || showActivity ? -1 : 0;
    queryTab.tabIndex = showQuery ? 0 : -1;
    activityTab.tabIndex = showActivity ? 0 : -1;
    entryPanel.hidden = showQuery || showActivity;
    queryPanel.hidden = !showQuery;
    activityPanel.hidden = !showActivity;
    if (showQuery && refresh) {
        loadData();
    } else if (showActivity && refresh) {
        loadActivityLog();
    }
}

async function deleteRecords(payload, confirmation, progressMessage) {
    if (!canDeleteRecords) {
        setRecordActionMessage('설치 정보를 삭제할 권한이 없습니다.', true);
        return;
    }
    if (!window.confirm(confirmation)) {
        return;
    }
    isMutatingRecords = true;
    updateRecordActionControls();
    setRecordActionMessage(progressMessage);
    try {
        const response = await authenticatedFetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify(payload),
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || '설치 기록을 삭제하지 못했습니다.');
        }
        selectedRecordIds.clear();
        setRecordActionMessage(`${result.deleted_count}건의 설치 기록을 삭제했습니다.`);
        await loadData();
    } catch (error) {
        setRecordActionMessage(error.message, true);
    } finally {
        isMutatingRecords = false;
        updateRecordActionControls();
    }
}

function deleteSelectedRecords() {
    const recordIds = displayedRecords
        .filter((record) => selectedRecordIds.has(record.id))
        .map((record) => record.id);
    if (recordIds.length === 0) {
        setRecordActionMessage('삭제할 기록을 먼저 선택해 주세요.', true);
        return;
    }
    void deleteRecords(
        { action: 'delete_selected', record_ids: recordIds },
        `선택한 ${recordIds.length}건의 설치 기록을 삭제할까요? 삭제한 기록은 복구할 수 없습니다.`,
        `${recordIds.length}건의 선택 기록을 삭제하고 있습니다.`,
    );
}

function deleteFilteredRecords() {
    const count = displayedRecords.length;
    if (count === 0) {
        return;
    }
    void deleteRecords(
        { action: 'delete_filtered', filters: displayedFilterParams },
        `현재 조회 결과 ${count}건을 모두 삭제할까요?\n다른 조회 조건의 기록은 삭제되지 않습니다. 삭제한 기록은 복구할 수 없습니다.`,
        `현재 조회 조건에 맞는 ${count}건을 삭제하고 있습니다.`,
    );
}

rackCountInput.addEventListener('input', () => {
    const count = Number(rackCountInput.value);
    if (!Number.isInteger(count) || count < 1 || count > 100) {
        return;
    }
    renderRackModules(count, currentModuleCounts(), currentRackNames());
});

loginForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!loginForm.reportValidity()) {
        return;
    }
    loginButton.disabled = true;
    loginMessage.classList.remove('is-error');
    loginMessage.textContent = '로그인 중입니다.';
    try {
        const response = await fetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({
                action: 'login',
                password: loginPasswordInput.value,
            }),
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || '로그인하지 못했습니다.');
        }
        csrfToken = result.csrf_token;
        setConnectionAdmin(result.can_manage_connections);
        setActivityPermission(result.can_delete_activity);
        setRecordDeletePermission(result.can_delete_records);
        setContactPrivacy(result.contacts_restricted);
        loginPasswordInput.value = '';
        loginMessage.textContent = '';
        loginPanel.hidden = true;
        appShell.hidden = false;
        updateSessionTimer(result.session_remaining);
        loadData();
    } catch (error) {
        loginMessage.textContent = error.message;
        loginMessage.classList.add('is-error');
        loginPasswordInput.select();
    } finally {
        loginButton.disabled = false;
    }
});

logoutButton.addEventListener('click', async () => {
    logoutButton.disabled = true;
    try {
        const response = await authenticatedFetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({ action: 'logout' }),
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || '로그아웃하지 못했습니다.');
        }
        showLogin('로그아웃했습니다.');
    } catch (error) {
        if (loginPanel.hidden) {
            window.alert(error.message);
        } else {
            loginMessage.textContent = error.message;
            loginMessage.classList.add('is-error');
        }
    } finally {
        logoutButton.disabled = false;
    }
});

deviceSelect.addEventListener('change', () => {
    updateCustomDeviceField();
    applyDeviceVersionDefault();
});
previousRecordSelect.addEventListener('change', applyPreviousRecord);
downloadTemplateButton.addEventListener('click', downloadImportTemplate);
importFile.addEventListener('change', handleImportFileChange);
applyImportButton.addEventListener('click', applyImport);
entryTab.addEventListener('click', () => setActiveTab('entry'));
queryTab.addEventListener('click', () => setActiveTab('query'));
activityTab.addEventListener('click', () => setActiveTab('activity'));
document.querySelector('#deleteSelectedActivity').addEventListener('click', () => deleteActivityLog(false));
document.querySelector('#deleteAllActivity').addEventListener('click', () => deleteActivityLog(true));
document.querySelector('#selectAllActivity').addEventListener('change', event => {
    selectedActivityIds.clear();
    if (event.target.checked) activityIds.forEach(id => selectedActivityIds.add(id));
    activityList.querySelectorAll('.activity-selection').forEach(input => { input.checked = event.target.checked; });
    updateActivityDeleteControls();
});
refreshButton.addEventListener('click', loadData);
refreshActivityButton.addEventListener('click', loadActivityLog);
selectAllRecords.addEventListener('change', () => {
    for (const record of displayedRecords) {
        if (selectAllRecords.checked) {
            selectedRecordIds.add(record.id);
        } else {
            selectedRecordIds.delete(record.id);
        }
    }
    for (const checkbox of historyList.querySelectorAll('.record-selection')) {
        checkbox.checked = selectAllRecords.checked;
    }
    updateRecordActionControls();
});
deleteSelectedButton.addEventListener('click', deleteSelectedRecords);
deleteFilteredButton.addEventListener('click', deleteFilteredRecords);
historyList.addEventListener('change', (event) => {
    if (!(event.target instanceof HTMLInputElement) || !event.target.matches('.record-selection')) {
        return;
    }
    const recordId = Number(event.target.closest('.record-card')?.dataset.recordId);
    if (!Number.isInteger(recordId)) {
        return;
    }
    if (event.target.checked) {
        selectedRecordIds.add(recordId);
    } else {
        selectedRecordIds.delete(recordId);
    }
    updateRecordActionControls();
});
historyList.addEventListener('click', (event) => {
    if (!(event.target instanceof Element) || !event.target.matches('[data-action="edit"]')) {
        return;
    }
    const recordId = Number(event.target.closest('.record-card')?.dataset.recordId);
    const record = displayedRecords.find((item) => item.id === recordId);
    if (record) {
        startEditingRecord(record, true);
    }
});
function updateExportOptions() {
    reportOption.hidden = !['pdf', 'word'].includes(exportFormat.value);
    showExportMessage(exportFormat.value === 'pdf'
        ? 'PDF 저장을 선택하면 CSV 파일도 함께 다운로드됩니다.'
        : '현재 조회된 목록을 선택한 파일 형식으로 내보냅니다.');
}
exportFormat.addEventListener('change', updateExportOptions);
exportButton.addEventListener('click', exportResults);
cancelEditButton.addEventListener('click', () => {
    resetEntryForm();
    setFormMessage('설치 정보 수정을 취소했습니다.');
});

for (const input of dateModeInputs) {
    input.addEventListener('change', () => {
        updateDateFields();
        scheduleFilterLoad();
    });
}
for (const input of [filterDate, filterStartDate, filterEndDate, deviceFilter, versionFilter, workStatusFilter]) {
    input.addEventListener('change', scheduleFilterLoad);
}

// Ignore formatting differences, then allow containment and small spelling differences.
function locationMatch(left, right) {
    const normalize = (value) => String(value || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
    const a = normalize(left);
    const b = normalize(right);
    if (!a || !b) return '';
    if (a === b) return '중복';
    const shorter = Math.min(a.length, b.length);
    const longer = Math.max(a.length, b.length);
    if (shorter < 3) return '';
    if ((a.includes(b) || b.includes(a)) && shorter / longer >= 0.6) return '유사';
    let previous = Array.from({ length: b.length + 1 }, (_, index) => index);
    for (let i = 1; i <= a.length; i++) {
        const current = [i];
        for (let j = 1; j <= b.length; j++) {
            current[j] = Math.min(current[j - 1] + 1, previous[j] + 1,
                previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        }
        previous = current;
    }
    return 1 - previous[b.length] / longer >= 0.8 ? '유사' : '';
}

function findLocationMatches(records, payload) {
    return records.map((record) => ({
        record,
        siteMatch: locationMatch(payload.site_name, record.site_name),
        addressMatch: locationMatch(payload.address, record.address),
    })).filter((item) => item.siteMatch || item.addressMatch)
        .sort((a, b) => Number(b.siteMatch === '중복') + Number(b.addressMatch === '중복')
            - Number(a.siteMatch === '중복') - Number(a.addressMatch === '중복'));
}

async function editModuleMapSite(item, button) {
    button.disabled = true;
    try {
        const response = await authenticatedFetch('api.php?date_mode=all', {
            headers: { Accept: 'application/json' }, cache: 'no-store',
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || '설치 기록을 불러오지 못했습니다.');
        const records = result.records.filter(record => item.recordIds.includes(Number(record.id)));
        if (!records.length) throw new Error('해당 기록이 삭제되었거나 변경되었습니다. 새로고침해 주세요.');
        if (records.length === 1) {
            startEditingRecord(records[0]);
        } else {
            const choice = await chooseLocationMatch(records.map(record => ({ record })), true);
            if (choice.action === 'edit') startEditingRecord(choice.record);
        }
    } catch (error) {
        window.alert(error.message);
    } finally {
        button.disabled = false;
    }
}

function chooseLocationMatch(matches, editOnly = false) {
    const dialog = document.querySelector('#locationMatchDialog');
    const list = document.querySelector('#locationMatchList');
    const ignoreButton = document.querySelector('#ignoreLocationMatches');
    const closeButton = document.querySelector('#closeLocationMatches');
    list.replaceChildren();
    document.querySelector('#locationMatchTitle').textContent = editOnly ? '설치장소 기록 수정' : '중복·유사 설치장소 확인';
    ignoreButton.hidden = editOnly;
    document.querySelector('#locationMatchCount').textContent = editOnly
        ? `이 설치장소에 ${matches.length}개의 기록이 있습니다. 수정할 기록을 선택하세요.`
        : `${matches.length}개의 중복·유사 기록이 있습니다. 기존 기록을 수정하거나 신규 저장을 선택하세요.`;
    return new Promise((resolve) => {
        let selection = { action: 'cancel' };
        const finish = (choice) => { selection = choice; dialog.close(); };
        for (const { record, siteMatch, addressMatch } of matches) {
            const row = document.createElement('div');
            row.className = 'location-match-row';
            const details = document.createElement('div');
            for (const text of [
                `설치장소: ${record.site_name || '(미입력)'}${siteMatch ? ` · ${siteMatch}` : ''}`,
                `주소: ${record.address || '(미입력)'}${addressMatch ? ` · ${addressMatch}` : ''}`,
                `${record.visit_date} · ${record.device_name} · 기록 #${record.id}`,
            ]) {
                const line = document.createElement('p');
                line.textContent = text;
                details.append(line);
            }
            const edit = document.createElement('button');
            edit.type = 'button';
            edit.className = 'secondary-button';
            edit.textContent = '수정';
            edit.setAttribute('aria-label', `${record.site_name || record.address} ${record.visit_date} 기록 수정`);
            edit.addEventListener('click', () => finish({ action: 'edit', record }));
            row.append(details, edit);
            list.append(row);
        }
        ignoreButton.onclick = () => finish({ action: 'create' });
        closeButton.onclick = () => finish({ action: 'cancel' });
        dialog.addEventListener('close', () => {
            ignoreButton.onclick = null;
            closeButton.onclick = null;
            resolve(selection);
        }, { once: true });
        dialog.showModal();
    });
}

let isSubmittingRecord = false;
recordForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (installationPhotos.busy) return setFormMessage('사진 처리 후 저장해 주세요.', true);
    if (isSubmittingRecord) return;
    if (!recordForm.reportValidity()) {
        return;
    }

    const deviceName = deviceSelect.value === '__new__'
        ? customDeviceName.value.trim()
        : deviceSelect.value;
    if (!deviceName) {
        setFormMessage('새 장치명을 입력해 주세요.', true);
        customDeviceName.focus();
        return;
    }

    const isEditing = editingRecordId !== null;
    isSubmittingRecord = true;
    saveButton.disabled = true;
    setFormMessage(isEditing ? '수정 내용을 저장하고 있습니다.' : '기록을 저장하고 있습니다.');

    try {
        const payload = {
            visit_date: visitDateInput.value,
            device_name: deviceName,
            existing_version: existingVersionInput.value,
            upgrade_version: upgradeVersionInput.value,
            door_existing_version: deviceName === 'SMU02C + Door LCD' ? document.querySelector('#doorExistingVersion').value : '',
            door_upgrade_version: deviceName === 'SMU02C + Door LCD' ? document.querySelector('#doorUpgradeVersion').value : '',
            rack_count: Number(rackCountInput.value),
            stored_module_count: Number(document.querySelector('#storedModuleCount').value),
            module_counts: currentModuleCounts(),
            rack_names: currentRackNames(),
            category: siteCategoryInput.value.trim(),
            region: siteRegionInput.value.trim(),
            site_name: siteNameInput.value.trim(),
            address: siteAddressInput.value.trim(),
            contacts: [...contactList.children].map((row) => ({
                ...(row.originalContact ? { original_contact: row.originalContact } : {}),
                name: row.querySelector('[data-contact-field="name"]').value.trim(),
                phone: row.querySelector('[data-contact-field="phone"]').value.trim(),
            })).filter((contact) => contact.name || contact.phone),
            notes: notesInput.value.trim(),
            photos: installationPhotos.payload(),
            work_status: workStatusInput.value,
            visit_schedule: visitScheduleValue(),
            work_status_other: workStatusInput.value === '기타' ? workStatusOtherInput.value.trim() : '',
        };
        if (isEditing) {
            payload.action = 'update_record';
            payload.id = editingRecordId;
            payload.revision = editingRevision;
        } else if (payload.site_name || payload.address) {
            setFormMessage('기존 기록의 설치장소와 주소를 확인하고 있습니다.');
            const checkResponse = await authenticatedFetch('api.php?date_mode=all', {
                headers: { Accept: 'application/json' }, cache: 'no-store',
            });
            const checkResult = await checkResponse.json();
            if (!checkResponse.ok || !Array.isArray(checkResult.records)) {
                throw new Error(checkResult.error || '기존 기록을 확인하지 못했습니다. 다시 시도해 주세요.');
            }
            const matches = findLocationMatches(checkResult.records, payload);
            if (matches.length) {
                const choice = await chooseLocationMatch(matches);
                if (choice.action === 'edit') {
                    startEditingRecord(choice.record);
                    return;
                }
                if (choice.action !== 'create') {
                    setFormMessage('신규 저장을 취소했습니다. 입력 내용을 확인해 주세요.');
                    return;
                }
            }
        }
        setFormMessage(isEditing ? '수정 내용을 저장하고 있습니다.' : '기록을 저장하고 있습니다.');
        const response = await authenticatedFetch('api.php', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify(payload),
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || (isEditing
                ? '수정 내용을 저장하지 못했습니다.'
                : '기록을 저장하지 못했습니다.'));
        }

        const returnPosition = isEditing ? editReturnPosition : null;
        resetEntryForm();
        setFormMessage(isEditing ? '설치 기록을 수정했습니다.' : '방문 기록을 저장했습니다.');
        await loadData();
        if (returnPosition) restoreEditedRecordPosition(returnPosition);
    } catch (error) {
        setFormMessage(error.message, true);
    } finally {
        isSubmittingRecord = false;
        saveButton.disabled = false;
    }
});

visitDateInput.value = today();
filterDate.value = today();
filterStartDate.value = today();
filterEndDate.value = today();
updateExportOptions();
updateDateFields();
renderRackModules(1);
fillAdditionalFields();
bootstrapSession();
