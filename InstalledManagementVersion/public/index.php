<?php
require_once dirname(__DIR__) . '/lib/auth.php';
startAppSession();
header('Cache-Control: no-store, private');
header('Pragma: no-cache');

$isAuthenticated = false;
$authSetupError = '';
try {
    if (connectionBlocked()) {
        http_response_code(403);
        exit('관리자가 접속을 금지한 IP입니다.');
    }
    $isAuthenticated = isAppAuthenticated();
    ensurePasswordHash();
} catch (Throwable $exception) {
    error_log('Installed Management Version authentication setup error: ' . $exception->getMessage());
    $authSetupError = '로그인 설정을 준비하지 못했습니다. 서버 관리자에게 문의해 주세요.';
}
?>
<!doctype html>
<html lang="ko">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
    <meta name="theme-color" content="#f4f7fb">
    <title>현장 설치 버전관리</title>
    <link rel="stylesheet" href="assets/styles.css?v=<?php echo filemtime(__DIR__ . '/assets/styles.css'); ?>">
    <script src="assets/visit-schedule.js?v=<?php echo filemtime(__DIR__ . '/assets/visit-schedule.js'); ?>" defer></script>
    <script src="assets/dashboard.js?v=<?php echo filemtime(__DIR__ . '/assets/dashboard.js'); ?>" defer></script>
    <script src="assets/module-map.js?v=<?php echo filemtime(__DIR__ . '/assets/module-map.js'); ?>" defer></script>
    <script src="assets/contact-privacy.js?v=<?php echo filemtime(__DIR__ . '/assets/contact-privacy.js'); ?>" defer></script>
    <script src="assets/connections.js?v=<?php echo filemtime(__DIR__ . '/assets/connections.js'); ?>" defer></script>
    <script src="assets/photos.js?v=<?php echo filemtime(__DIR__ . '/assets/photos.js'); ?>" defer></script>
    <script src="assets/app.js?v=<?php echo filemtime(__DIR__ . '/assets/app.js'); ?>" defer></script>
</head>
<body>
    <main id="loginPanel" class="login-shell"<?php echo $isAuthenticated && $authSetupError === '' ? ' hidden' : ''; ?>>
        <section class="login-panel panel" aria-labelledby="loginTitle">
            <a class="brand-mark page-reload" href="" aria-label="PANTECH C&amp;I Engineering · 페이지 새로고침"><img src="assets/pantech.png" alt="PANTECH C&amp;I Engineering"></a>
            <p class="eyebrow">SECURE FIELD SERVICE</p>
            <h1 id="loginTitle"><a class="page-reload" href="" aria-label="현장 설치 버전관리 · 페이지 새로고침">현장 설치 버전관리</a></h1>
            <p class="login-description">계속하려면 암호를 입력하세요.</p>
            <form id="loginForm">
                <label class="field" for="loginPassword">
                    <span>암호</span>
                    <input id="loginPassword" name="password" type="password" autocomplete="current-password"
                           required autofocus>
                </label>
                <button id="loginButton" class="primary-button" type="submit">로그인</button>
                <p id="loginMessage" class="login-message" role="status" aria-live="polite"><?php
                    echo htmlspecialchars($authSetupError, ENT_QUOTES, 'UTF-8');
                ?></p>
            </form>
        </section>
    </main>

    <main id="appShell" class="page-shell"<?php echo $isAuthenticated && $authSetupError === '' ? '' : ' hidden'; ?>>
        <header class="page-header">
            <a class="brand-mark page-reload" href="" aria-label="PANTECH C&amp;I Engineering · 페이지 새로고침"><img src="assets/pantech.png" alt="PANTECH C&amp;I Engineering"></a>
            <div>
                <p class="eyebrow">FIELD SERVICE · VERSION LOG</p>
                <h1><a class="page-reload" href="" aria-label="현장 설치 버전관리 · 페이지 새로고침">현장 설치 버전관리</a></h1>
                <p class="subtitle">현장 장비의 설치 버전과 Rack 구성을 기록합니다.</p>
            </div>
            <section class="completion-summary" aria-label="전체 설치 완료율">
                <div id="completionRing" class="completion-ring" role="img" aria-label="설치 현황을 불러오는 중">
                    <div class="completion-ring-face" aria-hidden="true"></div>
                    <div class="completion-ring-label"><strong id="completionPercent">—</strong><span>설치 완료</span></div>
                </div>
                <div class="completion-copy"><strong>전체 설치 현황</strong><p id="completionCounts">불러오는 중…</p><span>작업완료 기준 · 전체 기간</span></div>
            </section>
            <div class="session-controls">
                <button id="logoutButton" class="secondary-button logout-button" type="button">로그아웃</button>
                <p class="session-remaining">세션남은 시간: <span id="sessionRemaining" role="timer">--:--</span></p>
                <button id="extendSessionButton" class="secondary-button" type="button">세션 연장</button>
                <button class="secondary-button page-reload mobile-refresh-button" type="button">새로고침</button>
                <p id="sessionMessage" class="session-message" role="status"></p>
            </div>
            <section class="module-map-panel" aria-labelledby="moduleMapTitle">
                <div class="module-map-heading">
                    <h2 id="moduleMapTitle">전국 모듈 현황</h2>
                    <select id="moduleMapDevice" aria-label="장비명">
                        <option value="">전체</option>
                        <option selected>Door LCD</option>
                    </select>
                    <strong id="moduleMapTotal">— 개</strong>
                </div>
                <p class="module-map-caption">설치 + 보관 · 전체 등록 기록 · 주소의 시·도 기준</p>
                <label class="module-map-option"><input id="moduleMapHideZero" type="checkbox" checked> 모듈 0개 지역 숨기기</label>
                <div id="moduleMapCanvas" class="module-map-canvas" role="group" aria-label="남한 지역별 모듈 수, 지역을 선택하면 주소별 수량 표시"></div>
                <p id="moduleMapMessage" class="module-map-message" role="status">불러오는 중…</p>
                <button id="moduleMapUnknown" class="module-map-unknown" type="button" hidden></button>
                <details id="moduleMapDetails" class="module-map-details" hidden><summary id="moduleMapSelection">지역별 상세</summary><div id="moduleMapAddresses"></div></details>
            </section>
        </header>

        <section id="connectionAdmin" class="panel connection-admin" hidden aria-labelledby="connectionTitle">
            <details class="connection-details">
            <summary class="connection-heading">
                <div><p class="eyebrow">LOGIN MANAGEMENT</p><h2 id="connectionTitle">로그인 관리</h2></div>
                <span class="connection-toggle" aria-hidden="true"><span class="connection-expand">펼치기 ▾</span><span class="connection-collapse">접기 ▴</span></span>
            </summary>
            <p id="connectionCounts" class="connection-counts" role="status"></p>
            <button id="refreshConnections" class="secondary-button" type="button">새로고침</button>
            <p class="connection-description">최근 5분 활동 기준 · 같은 IP라도 브라우저 세션별로 집계합니다.<br>접속 금지는 해당 IP의 모든 세션에 적용됩니다.</p>
            <p id="connectionMessage" role="status"></p>
            <div class="connection-table-scroll"><table><thead><tr><th>IP</th><th>상태</th><th>최근 활동</th><th>강제 해제</th><th>접속 금지</th></tr></thead><tbody id="connectionRows"></tbody></table></div>
            </details>
        </section>

        <section class="panel status-dashboard" aria-labelledby="statusDashboardTitle">
            <div class="status-dashboard-heading">
                <div><p class="eyebrow">INSTALLATION STATUS</p><h2 id="statusDashboardTitle">장치별 작업 현황</h2><p>전체 등록 기록 기준 · 장치별 작업상태 비율</p></div>
                <span id="dashboardTotal" class="dashboard-total">— 건</span>
            </div>
            <div id="statusLegend" class="status-legend" aria-label="작업상태 범례"></div>
            <p id="dashboardMessage" class="dashboard-message" role="status">설치 현황을 불러오는 중입니다.</p>
            <div id="deviceStatusChart" class="device-chart-scroll" tabindex="0" role="region" aria-label="장치별 작업상태 그래프, 좌우로 스크롤하여 확인" hidden></div>
            <details id="statusDetails" class="status-details" hidden><summary>장치별 수치 상세 보기</summary><div id="statusTable" class="status-table-scroll"></div></details>
        </section>

        <nav class="main-tabs" role="tablist" aria-label="설치 정보 메뉴">
            <button id="entryTab" class="main-tab is-active" type="button" role="tab"
                    aria-selected="true" aria-controls="entryPanel">
                <span class="tab-icon" aria-hidden="true">＋</span>
                설치 정보 입력
            </button>
            <button id="queryTab" class="main-tab" type="button" role="tab"
                    aria-selected="false" aria-controls="queryPanel" tabindex="-1">
                <span class="tab-icon" aria-hidden="true">⌕</span>
                설치 정보 조회
            </button>
            <button id="activityTab" class="main-tab" type="button" role="tab"
                    aria-selected="false" aria-controls="activityPanel" tabindex="-1">
                <span class="tab-icon" aria-hidden="true">↻</span>
                작업이력
            </button>
        </nav>

        <section id="entryPanel" class="tab-panel panel form-panel" role="tabpanel"
                 aria-labelledby="entryTab">
            <div class="section-heading">
                <div>
                    <p class="eyebrow">NEW FIELD RECORD</p>
                    <h2 id="form-title">설치 정보 입력</h2>
                </div>
                <span class="required-note"><span aria-hidden="true">*</span> 필수 입력</span>
            </div>

            <label class="field previous-record-field">
                <span>이전 입력 불러오기</span>
                <select id="previousRecordSelect">
                    <option value="">최근 입력한 기록을 선택하면 항목을 자동으로 채웁니다</option>
                </select>
            </label>

            <section class="bulk-import-panel" aria-labelledby="bulk-import-title">
                <div class="bulk-import-heading">
                    <div>
                        <p class="eyebrow">MULTIPLE FIELD RECORDS</p>
                        <h3 id="bulk-import-title">Excel로 여러 현장 등록</h3>
                        <p>템플릿을 내려받아 아는 항목만 현장별 한 줄씩 작성하세요. 빈 필수값은 임시값으로 보완하며 비고에 표시합니다. 날짜가 비어 있으면 업로드 당일(한국 시간)로 등록됩니다.</p>
                    </div>
                    <button id="downloadTemplateButton" class="secondary-button template-button" type="button">
                        <span aria-hidden="true">↓</span> Excel 템플릿
                    </button>
                </div>

                <div class="bulk-import-controls">
                    <label class="field upload-field">
                        <span>작성한 Excel 파일 (.xlsx)</span>
                        <input id="importFile" type="file"
                               accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet">
                    </label>
                    <p class="bulk-import-hint">
                        구분, 지역, 설치장소(국소), 주소, 작업상태, 담당자 이름, 담당자 연락처, 현장방문날짜, 장비명을 입력하세요.
                        날짜는 YYYY-MM-DD 형식이며, 버전과 Rack 구성은 등록 후 웹에서 수정할 수 있습니다.
                        한 번에 최대 100개 현장을 등록할 수 있습니다.
                    </p>
                </div>

                <div id="importPreview" class="import-preview" hidden>
                    <div class="import-preview-heading">
                        <strong id="importSummary"></strong>
                        <button id="applyImportButton" class="primary-button import-apply-button"
                                type="button" disabled>검증 후 일괄 등록</button>
                    </div>
                    <p id="importMessage" class="import-message" role="status" aria-live="polite"></p>
                    <ul id="importErrors" class="import-errors"></ul>
                    <div id="importRows" class="import-rows"></div>
                </div>
            </section>

            <form id="recordForm">
                <div class="form-grid site-fields">
                    <label class="field">
                        <span>구분</span>
                        <input id="siteCategory" name="category" type="text" maxlength="100" placeholder="입력하세요">
                    </label>
                    <label class="field">
                        <span>지역</span>
                        <input id="siteRegion" name="region" type="text" maxlength="100" placeholder="입력하세요">
                    </label>
                    <label class="field">
                        <span>설치장소(국소)</span>
                        <input id="siteName" name="site_name" type="text" maxlength="100" placeholder="설치 국소명을 입력하세요">
                    </label>
                    <label class="field">
                        <span>주소</span>
                        <input id="siteAddress" name="address" type="text" maxlength="300" autocomplete="street-address">
                    </label>
                    <label class="field">
                        <span>작업상태</span>
                        <select id="workStatus" name="work_status">
                            <option>방문예정</option>
                            <option>작업중</option>
                            <option>작업완료</option>
                            <option>작업실패</option>
                            <option>작업보류</option>
                            <option>기타</option>
                        </select>
                    </label>
                    <section id="visitSchedule" class="visit-schedule" aria-label="방문 일정">
                        <label class="field"><span>일정</span><select id="visitScheduleMode"><option value="undecided">미정</option><option value="single">하루 (1day)</option><option value="range">기간</option></select></label>
                        <div id="visitScheduleDates" class="visit-schedule-grid" hidden>
                            <label class="field"><span>방문일 / 시작일</span><input id="visitScheduleStart" type="date"></label>
                            <label class="field" hidden><span>종료일</span><input id="visitScheduleEnd" type="date"></label>
                            <label class="field"><span>방문 시작 시간 (24시간)</span><select id="visitStartHour"><option value="">시간 미정</option></select></label>
                            <label class="field"><span>방문 종료 시간 (24시간)</span><select id="visitEndHour"><option value="">시간 미정</option></select></label>
                            <small>기간 선택 시 매일 방문 가능한 시간입니다.</small>
                        </div>
                        <p id="visitSchedulePreview" aria-live="polite">일정 미정</p>
                    </section>
                    <label id="workStatusOtherField" class="field" hidden>
                        <span>기타 작업상태 <span class="required" aria-hidden="true">*</span></span>
                        <input id="workStatusOther" name="work_status_other" type="text" maxlength="100" disabled
                               placeholder="작업상태를 직접 입력하세요">
                    </label>
                </div>
                <section class="contacts-section" aria-labelledby="contacts-title">
                    <div class="rack-heading">
                        <h3 id="contacts-title">담당자 정보</h3>
                        <button id="addContactButton" class="secondary-button" type="button">+추가</button>
                    </div>
                    <p class="contacts-hint">담당자는 최대 20명까지 추가할 수 있습니다. 입력 시 이름과 연락처를 함께 작성해 주세요. 수정 화면의 가려진 값은 그대로 두면 유지됩니다. 변경할 항목은 * 없이 전체 값을 입력해 주세요.</p>
                    <div id="contactList"></div>
                </section>
                <div class="form-grid">
                    <label class="field">
                        <span>현장방문날짜 <span class="required" aria-hidden="true">*</span></span>
                        <input id="visitDate" name="visit_date" type="date" required>
                    </label>

                    <label class="field">
                        <span>장비명 <span class="required" aria-hidden="true">*</span></span>
                        <select id="deviceSelect" name="device_name" required>
                            <option value="SMU02C + Door LCD">SMU02C + Door LCD</option>
                            <option value="Door LCD">Door LCD</option>
                            <option value="iIoT Gateway">iIoT Gateway</option>
                            <option value="SMU02C">SMU02C</option>
                            <option value="__new__">+ 새 장치 추가</option>
                        </select>
                    </label>

                    <label class="field custom-device-field" id="customDeviceField" hidden>
                        <span>새 장치명 <span class="required" aria-hidden="true">*</span></span>
                        <input id="customDeviceName" type="text" maxlength="100" autocomplete="off"
                               placeholder="예: Battery Controller">
                    </label>

                    <label class="field">
                        <span><span id="existingVersionLabel">기존 설치 버전</span> <span class="required" aria-hidden="true">*</span></span>
                        <input id="existingVersion" name="existing_version" type="text" maxlength="50"
                               list="existingVersionOptions" value="V100R024C10SPC235" placeholder="예: v0.0.0.8" required>
                        <datalist id="existingVersionOptions"></datalist>
                    </label>

                    <label class="field">
                        <span><span id="upgradeVersionLabel">업그레이드 버전</span> <span class="required" aria-hidden="true">*</span></span>
                        <input id="upgradeVersion" name="upgrade_version" type="text" maxlength="50"
                               list="upgradeVersionOptions" placeholder="업그레이드 버전을 입력하세요" required>
                        <datalist id="upgradeVersionOptions"></datalist>
                    </label>
                    <label class="field" id="doorExistingVersionField" hidden>
                        <span>Door LCD 기존 설치 버전 <span class="required" aria-hidden="true">*</span></span>
                        <input id="doorExistingVersion" name="door_existing_version" type="text" maxlength="50" placeholder="예: v0.0.0.8" disabled>
                    </label>
                    <label class="field" id="doorUpgradeVersionField" hidden>
                        <span>Door LCD 업그레이드 버전 <span class="required" aria-hidden="true">*</span></span>
                        <input id="doorUpgradeVersion" name="door_upgrade_version" type="text" maxlength="50" placeholder="업그레이드 버전을 입력하세요" disabled>
                    </label>
                </div>

                <section class="rack-section" aria-labelledby="rack-title">
                    <div class="rack-heading">
                        <div>
                            <h3 id="rack-title">Rack 축전지 모듈 구성</h3>
                            <p>Rack 이름을 수정하고 설치 모듈 수를 선택하세요. 이름을 비우면 기본 이름이 사용됩니다. 모듈은 Rack마다 1~10대입니다.</p>
                        </div>
                        <label class="rack-count-field">
                            <span>Rack 수</span>
                            <input id="rackCount" name="rack_count" type="number" min="1" max="100"
                                   step="1" value="1" required>
                        </label>
                    </div>
                    <div id="rackModules" class="rack-list"></div>
                    <label class="field stored-module-field">
                        <span>Rack 외 보관 모듈 수</span>
                        <select id="storedModuleCount" name="stored_module_count" required>
                            <?php for ($count = 0; $count <= 50; $count++): ?>
                                <option value="<?php echo $count; ?>"><?php echo $count; ?>대</option>
                            <?php endfor; ?>
                        </select>
                        <small>Rack에 설치하지 않고 현장에 별도로 보관 중인 모듈입니다.</small>
                    </label>
                </section>

                <label class="field notes-field">
                    <span>비고</span>
                    <textarea id="installationNotes" name="notes" rows="4" maxlength="2000"
                              placeholder="설치 시 특이사항을 기록하세요"></textarea>
                </label>
                <section id="photoField" aria-label="설치 사진">
                    <strong>설치 사진 <span id="photoCount">0 / 10</span></strong>
                    <button type="button" class="secondary-button" id="photoAdd">등록</button>
                    <input type="file" id="photoFiles" accept="image/jpeg,image/png" multiple hidden>
                    <p class="contacts-hint">JPEG·PNG 최대 10장 · 더블클릭하거나 두 번 터치하면 크게 볼 수 있습니다. 큰 사진은 자동으로 축소됩니다.</p>
                    <div id="photoStatus" role="status"></div>
                    <div id="photoList" class="photo-list"></div>
                </section>
                <div class="form-footer">
                    <p id="formMessage" class="form-message" role="status" aria-live="polite"></p>
                    <div class="form-actions">
                        <button id="cancelEditButton" class="secondary-button" type="button" hidden>수정 취소</button>
                        <button id="saveButton" class="primary-button" type="submit">
                            <span aria-hidden="true">＋</span> 방문 기록 저장
                        </button>
                    </div>
                </div>
            </form>
        </section>

        <section id="queryPanel" class="tab-panel panel query-panel" role="tabpanel"
                 aria-labelledby="queryTab" hidden>
            <div class="section-heading query-heading">
                <div>
                    <p class="eyebrow">SEARCH FIELD RECORDS</p>
                    <h2 id="history-title">설치 정보 조회</h2>
                    <p id="recordCount" class="record-count">기록을 불러오는 중...</p>
                </div>
                <button id="refreshButton" class="secondary-button" type="button">
                    <span aria-hidden="true">↻</span> 새로고침
                </button>
            </div>

            <div class="record-actions" aria-label="설치 정보 관리">
                <label class="select-all-field">
                    <input id="selectAllRecords" type="checkbox" disabled>
                    <span>현재 목록 전체 선택</span>
                </label>
                <div class="record-action-buttons">
                    <button id="deleteSelectedButton" class="danger-button" type="button" disabled>
                        선택 삭제 <span id="selectedCount">(0)</span>
                    </button>
                    <button id="deleteFilteredButton" class="danger-button" type="button" disabled>
                        현재 조회 결과 전체 삭제
                    </button>
                </div>
            </div>
            <p id="recordActionMessage" class="record-action-message" role="status" aria-live="polite"></p>

            <div class="filter-panel" aria-label="설치 정보 조회 조건">
                <fieldset class="date-mode-fieldset">
                    <legend>조회 기간</legend>
                    <div class="date-mode-options">
                        <label class="date-mode-option">
                            <input type="radio" name="dateMode" value="day">
                            <span>1일</span>
                        </label>
                        <label class="date-mode-option">
                            <input type="radio" name="dateMode" value="range">
                            <span>기간 (시작~끝)</span>
                        </label>
                        <label class="date-mode-option">
                            <input type="radio" name="dateMode" value="all" checked>
                            <span>전체</span>
                        </label>
                    </div>
                </fieldset>

                <div id="singleDateFields" class="date-input-row" hidden>
                    <label class="field">
                        <span>조회 날짜</span>
                        <input id="filterDate" type="date">
                    </label>
                </div>
                <div id="dateRangeFields" class="date-input-row date-range-row" hidden>
                    <label class="field">
                        <span>시작 날짜</span>
                        <input id="filterStartDate" type="date">
                    </label>
                    <span class="range-separator" aria-hidden="true">~</span>
                    <label class="field">
                        <span>끝 날짜</span>
                        <input id="filterEndDate" type="date">
                    </label>
                </div>

                <div class="filter-grid">
                    <label class="field">
                        <span>장비명</span>
                        <select id="deviceFilter">
                            <option value="">전체 장비</option>
                            <option value="Door LCD" selected>Door LCD</option>
                        </select>
                    </label>
                    <label class="field">
                        <span>현재 설치된 버전</span>
                        <select id="versionFilter">
                            <option value="">전체 버전</option>
                        </select>
                    </label>
                    <label class="field">
                        <span>작업 상태</span>
                        <select id="workStatusFilter">
                            <option value="">전체 상태</option>
                            <option>방문예정</option>
                            <option>작업중</option>
                            <option>작업완료</option>
                            <option>작업실패</option>
                            <option>작업보류</option>
                            <option>기타</option>
                        </select>
                    </label>
                </div>
                <p id="filterMessage" class="filter-message" role="status" aria-live="polite"></p>
            </div>

            <details id="contactPrivacyPanel" class="visit-schedule contact-privacy-panel" hidden>
                <summary>담당자 정보 열람 승인</summary>
                <p>담당자 이름과 연락처는 기본적으로 가려집니다. 현재 조회 목록(최대 500건)을 원문으로 확인하려면 관리자의 이메일 승인이 필요합니다.</p>
                <div class="export-controls">
                    <label class="field"><span>1회 공개 용도</span><select id="contactApprovalPurpose"><option value="view">웹 조회 1회</option><option value="excel">Excel 추출 1회</option></select></label>
                    <button id="requestContactApproval" type="button" class="secondary-button">이메일 승인 요청</button>
                    <button id="consumeContactApproval" type="button" class="secondary-button" disabled>승인 후 1회 공개</button>
                </div>
                <p id="contactApprovalMessage" role="status" aria-live="polite">승인은 요청한 로그인 세션에서 15분 이내에 1회만 사용할 수 있습니다. 웹 공개 창은 60초 후 닫힙니다.</p>
            </details>
            <div class="export-panel" aria-label="설치 정보 내보내기">
                <div class="export-controls">
                    <label class="field export-format-field">
                        <span>내보내기 형식</span>
                        <select id="exportFormat">
                            <option value="pdf">PDF 문서</option>
                            <option value="word">워드 문서 (.docx)</option>
                            <option value="csv">CSV 파일</option>
                            <option value="excel">Excel 통합 문서 (.xlsx)</option>
                        </select>
                    </label>
                    <label id="reportOption" class="report-option">
                        <input id="reportFormat" type="checkbox">
                        <span class="report-check" aria-hidden="true"></span>
                        <span class="report-copy">
                            <strong>보고서 형식</strong>
                            <small>작업 집계·버전 변경 요약·참고 사항을 추가합니다</small>
                        </span>
                    </label>
                    <button id="exportButton" class="primary-button export-button" type="button" disabled>
                        <span aria-hidden="true">↓</span> 내보내기
                    </button>
                </div>
                <p id="exportMessage" class="export-message" role="status" aria-live="polite">
                    PDF 저장을 선택하면 CSV 파일도 함께 다운로드됩니다.
                </p>
            </div>

            <div id="historyList" class="history-list" aria-live="polite">
                <p class="empty-state">기록을 불러오는 중입니다.</p>
            </div>
        </section>
        <section id="activityPanel" class="tab-panel panel activity-panel" role="tabpanel"
                 aria-labelledby="activityTab" hidden>
            <div class="section-heading activity-heading">
                <div>
                    <p class="eyebrow">CHANGE HISTORY · LAST 12 MONTHS</p>
                    <h2>작업이력</h2>
                    <p id="activityCount" class="record-count">작업 이력을 불러오는 중...</p>
                </div>
                <button id="refreshActivityButton" class="secondary-button" type="button">
                    <span aria-hidden="true">↻</span> 새로고침
                </button>
            </div>
            <p class="activity-description">최근 1년간 등록·수정·삭제된 설치 정보와 작업 시간을 확인할 수 있습니다.</p>
            <div id="activityDeleteControls" class="record-actions" hidden>
                <label class="select-all-field"><input id="selectAllActivity" type="checkbox"> 전체 선택</label>
                <div class="record-action-buttons">
                    <button id="deleteSelectedActivity" class="danger-button" type="button" disabled>선택 삭제</button>
                    <button id="deleteAllActivity" class="danger-button" type="button" disabled>전체 삭제</button>
                </div>
            </div>
            <p id="activityMessage" class="activity-message" role="status" aria-live="polite"></p>
            <div id="activityList" class="activity-list" aria-live="polite">
                <p class="empty-state">작업 이력을 불러오는 중입니다.</p>
            </div>
        </section>
        <footer class="page-footer">Installed Management Version</footer>
    </main>
    <dialog id="photoDialog" aria-label="설치 사진">
        <img alt="설치 사진 확대">
        <canvas hidden></canvas>
        <div id="photoTools" hidden>
            <button type="button" id="photoRotate">90° 회전</button>
            <label>자르기 <input type="range" min="1" max="4" step=".05" value="1"></label>
            <span>사진을 끌어 위치 조정</span>
            <button type="button" id="photoApply">적용</button>
        </div>
        <div class="photo-actions"><a download>다운로드</a><button type="button" id="photoClose">닫기</button></div>
    </dialog>
    <dialog id="locationMatchDialog" class="location-match-dialog" aria-labelledby="locationMatchTitle" aria-describedby="locationMatchCount">
        <div class="location-match-heading">
            <h2 id="locationMatchTitle">중복·유사 설치장소 확인</h2>
            <button id="closeLocationMatches" type="button" class="secondary-button" autofocus>닫기</button>
        </div>
        <p id="locationMatchCount"></p>
        <div id="locationMatchList" class="location-match-list"></div>
        <div class="location-match-footer">
            <button id="ignoreLocationMatches" type="button" class="primary-button">무시하고 신규방문기록 저장</button>
        </div>
    </dialog>
    <section id="printReport" class="print-report" aria-label="설치 버전 내보내기 보고서"></section>
</body>
</html>
