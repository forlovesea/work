<?php
declare(strict_types=1);

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

function respond(int $status, array $payload): void
{
    if (function_exists('contactsRestricted') && contactsRestricted() && empty($GLOBALS['approved_contact_response'])) {
        $payload = maskContactPayload($payload);
    }
    http_response_code($status);
    echo json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

require_once dirname(__DIR__) . '/lib/auth.php';
require_once dirname(__DIR__) . '/lib/contact-privacy.php';
require_once dirname(__DIR__) . '/lib/visit-schedule.php';
require_once dirname(__DIR__) . '/lib/photos.php';

function readJsonRequest(): array
{
    if (strpos($_SERVER['CONTENT_TYPE'] ?? '', 'application/json') !== 0) {
        respond(415, ['error' => 'JSON 형식의 요청만 처리할 수 있습니다.']);
    }
    $limit = isAppAuthenticated() ? 7800000 : 2000000;
    $rawInput = file_get_contents('php://input', false, null, 0, $limit + 1);
    if ($rawInput === false) {
        respond(400, ['error' => '요청 데이터를 읽을 수 없습니다.']);
    }
    if (strlen($rawInput) > $limit) {
        respond(413, ['error' => '요청 데이터가 너무 큽니다.']);
    }
    try {
        $input = json_decode($rawInput, true, 512, JSON_THROW_ON_ERROR);
    } catch (JsonException $exception) {
        respond(400, ['error' => '요청 데이터를 읽을 수 없습니다.']);
    }
    if (!is_array($input)) {
        respond(400, ['error' => '요청 데이터 형식이 올바르지 않습니다.']);
    }
    return $input;
}

function connectDatabase(): PDO
{
    $dataDirectory = dirname(__DIR__) . '/data';
    if (!is_dir($dataDirectory) && !@mkdir($dataDirectory, 0770, true) && !is_dir($dataDirectory)) {
        throw new RuntimeException('데이터 저장 디렉터리를 만들 수 없습니다.');
    }

    $database = new PDO('sqlite:' . $dataDirectory . '/installed-management.sqlite');
    $database->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $database->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
    $database->exec('PRAGMA busy_timeout = 10000');
    if (strtolower((string) $database->query('PRAGMA journal_mode')->fetchColumn()) !== 'wal') {
        $database->exec('PRAGMA journal_mode = WAL');
    }
    // Schema/seed writes run only on migration, not on every read request.
    if ((int) $database->query('PRAGMA user_version')->fetchColumn() >= 1) return $database;
    $database->beginTransaction();
    $database->exec(
        'CREATE TABLE IF NOT EXISTS devices (
            name TEXT PRIMARY KEY,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )'
    );
    $database->exec(
        'CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            visit_date TEXT NOT NULL,
            device_name TEXT NOT NULL,
            existing_version TEXT NOT NULL,
            upgrade_version TEXT NOT NULL,
            rack_count INTEGER NOT NULL CHECK (rack_count BETWEEN 1 AND 100),
            module_counts TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )'
    );
    $database->exec('UPDATE devices SET name = name WHERE 0');
    $recordColumns = $database->query('PRAGMA table_info(records)')->fetchAll();
    $existingColumns = array_column($recordColumns, 'name');
    $additionalColumns = [
        'revision' => 'INTEGER NOT NULL DEFAULT 1',
        'door_existing_version' => "TEXT NOT NULL DEFAULT ''",
        'door_upgrade_version' => "TEXT NOT NULL DEFAULT ''",
        'rack_names' => "TEXT NOT NULL DEFAULT '[]'",
        'category' => "TEXT NOT NULL DEFAULT ''",
        'region' => "TEXT NOT NULL DEFAULT ''",
        'site_name' => "TEXT NOT NULL DEFAULT ''",
        'address' => "TEXT NOT NULL DEFAULT ''",
        'contacts_json' => "TEXT NOT NULL DEFAULT '[]'",
        'notes' => "TEXT NOT NULL DEFAULT ''",
        'work_status' => "TEXT NOT NULL DEFAULT '방문예정'",
        'work_status_other' => "TEXT NOT NULL DEFAULT ''",
        'visit_schedule' => "TEXT NOT NULL DEFAULT '{}'",
        'stored_module_count' => 'INTEGER NOT NULL DEFAULT 0 CHECK (stored_module_count BETWEEN 0 AND 50)',
    ];
    foreach ($additionalColumns as $column => $definition) {
        if (!in_array($column, $existingColumns, true)) {
            $database->exec("ALTER TABLE records ADD COLUMN {$column} {$definition}");
        }
    }
    $database->exec(
        'CREATE TABLE IF NOT EXISTS activity_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL,
            action TEXT NOT NULL CHECK (action IN (\'create\', \'update\', \'delete\')),
            summary TEXT NOT NULL,
            details TEXT NOT NULL,
            occurred_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )'
    );
    $database->exec(
        'CREATE INDEX IF NOT EXISTS idx_activity_log_occurred_at ON activity_log (occurred_at)'
    );
    $database->exec("DELETE FROM activity_log WHERE occurred_at < datetime('now', '-1 year')");

    $seedDevice = $database->prepare('INSERT OR IGNORE INTO devices (name) VALUES (?)');
    foreach (['SMU02C + Door LCD', 'Door LCD', 'iIoT Gateway', 'SMU02C'] as $deviceName) {
        $seedDevice->execute([$deviceName]);
    }

    $database->exec('CREATE TRIGGER IF NOT EXISTS records_revision AFTER UPDATE ON records WHEN NEW.revision = OLD.revision
        BEGIN UPDATE records SET revision = OLD.revision + 1 WHERE id = NEW.id; END');
    $database->exec('PRAGMA user_version = 1');
    $database->commit();
    return $database;
}

function isValidDate(string $value): bool
{
    $date = DateTimeImmutable::createFromFormat('!Y-m-d', $value);
    return $date !== false && $date->format('Y-m-d') === $value;
}

function isListArray(array $value): bool
{
    return $value === [] || array_keys($value) === range(0, count($value) - 1);
}

function decodedRackNames(array $record): array
{
    $names = $record['rack_names'] ?? [];
    if (is_string($names)) {
        $names = json_decode($names, true, 512, JSON_THROW_ON_ERROR);
    }
    $result = [];
    for ($index = 0; $index < (int) $record['rack_count']; $index++) {
        $result[] = $names[$index] ?? sprintf('Rack %02d', $index + 1);
    }
    return $result;
}

function userNotes(string $notes): string
{
    return trim(implode("\n", array_filter(preg_split('/\r\n|\r|\n/', $notes), static fn($line) => !preg_match('/^\s*\[엑셀 임시값\]/u', $line))));
}

function activityRecordData(array $record): array
{
    $moduleCounts = $record['module_counts'];
    if (is_string($moduleCounts)) {
        $moduleCounts = json_decode($moduleCounts, true, 512, JSON_THROW_ON_ERROR);
    }
    $contacts = $record['contacts_json'] ?? $record['contacts'] ?? [];
    if (is_string($contacts)) {
        $contacts = json_decode($contacts, true, 512, JSON_THROW_ON_ERROR);
    }

    return [
        'visit_date' => $record['visit_date'],
        'device_name' => $record['device_name'],
        'existing_version' => $record['existing_version'],
        'upgrade_version' => $record['upgrade_version'],
        'door_existing_version' => $record['door_existing_version'] ?? '',
        'door_upgrade_version' => $record['door_upgrade_version'] ?? '',
        'rack_count' => (int) $record['rack_count'],
        'module_counts' => array_values($moduleCounts),
        'rack_names' => decodedRackNames($record),
        'category' => $record['category'] ?? '',
        'region' => $record['region'] ?? '',
        'site_name' => $record['site_name'] ?? '',
        'address' => $record['address'] ?? '',
        'contacts' => array_values($contacts),
        'notes' => userNotes($record['notes'] ?? ''),
        'work_status' => $record['work_status'] ?? '방문예정',
        'work_status_other' => $record['work_status_other'] ?? '',
        'visit_schedule' => $record['visit_schedule'] ?? '{}',
        'stored_module_count' => (int) ($record['stored_module_count'] ?? 0),
    ];
}

function recordActivity(PDO $database, string $action, int $recordId, array $record, array $details = []): void
{
    $database->exec("DELETE FROM activity_log WHERE occurred_at < datetime('now', '-1 year')");
    $recordData = activityRecordData($record);
    $summary = sprintf(
        '%s · %s · %s → %s',
        $recordData['visit_date'],
        $recordData['device_name'],
        $recordData['existing_version'],
        $recordData['upgrade_version']
    );
    $auditDetails = ['record' => $recordData, 'ip_address' => connectionIp()] + $details;
    $insert = $database->prepare(
        'INSERT INTO activity_log (record_id, action, summary, details) VALUES (?, ?, ?, ?)'
    );
    $insert->execute([
        $recordId,
        $action,
        $summary,
        json_encode($auditDetails, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR),
    ]);
}

function loadData(PDO $database, array $filters): array
{
    [$conditions, $parameters] = filterConditions($filters);

    $sql = 'SELECT id, revision, (SELECT group_concat(position || char(58) || id) FROM record_photos WHERE record_id = records.id) AS photo_ids, visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version,
                   rack_count, module_counts, rack_names, category, region, site_name, address, contacts_json, notes,
                   work_status, work_status_other, visit_schedule, stored_module_count, created_at
            FROM records';
    if ($conditions !== []) {
        $sql .= ' WHERE ' . implode(' AND ', $conditions);
    }
    $sql .= ' ORDER BY visit_date DESC, id DESC';

    $recordQuery = $database->prepare($sql);
    $recordQuery->execute($parameters);
    $records = $recordQuery->fetchAll();

    foreach ($records as &$record) {
        $record['photos'] = photoIds($record);
        $record['notes'] = userNotes($record['notes'] ?? '');
        $record['id'] = (int) $record['id'];
        $record['rack_count'] = (int) $record['rack_count'];
        $record['module_counts'] = json_decode($record['module_counts'], true, 512, JSON_THROW_ON_ERROR);
        $record['rack_names'] = decodedRackNames($record);
        $record['contacts'] = json_decode($record['contacts_json'], true, 512, JSON_THROW_ON_ERROR);
        unset($record['contacts_json']);
    }
    unset($record);

    $devices = $database->query('SELECT name FROM devices ORDER BY CASE name WHEN \'SMU02C + Door LCD\' THEN 0 WHEN \'Door LCD\' THEN 1 WHEN \'iIoT Gateway\' THEN 2 WHEN \'SMU02C\' THEN 3 ELSE 4 END, name COLLATE NOCASE')->fetchAll(PDO::FETCH_COLUMN);
    $currentVersions = $database->query(
        'SELECT DISTINCT upgrade_version FROM records ORDER BY upgrade_version COLLATE NOCASE'
    )->fetchAll(PDO::FETCH_COLUMN);
    $existingVersions = $database->query(
        'SELECT DISTINCT existing_version FROM records ORDER BY existing_version COLLATE NOCASE'
    )->fetchAll(PDO::FETCH_COLUMN);
    $upgradeVersions = $currentVersions;
    $installationSummary = $database->query(
        'SELECT device_name, work_status, COUNT(*) AS record_count
         FROM records GROUP BY device_name, work_status'
    )->fetchAll();
    $moduleMapRecords = $database->query(
        'SELECT id, device_name, address, site_name, work_status, rack_count, rack_names, module_counts, stored_module_count FROM records'
    )->fetchAll();
    foreach ($moduleMapRecords as &$mapRecord) {
        $mapRecord['module_counts'] = json_decode($mapRecord['module_counts'], true, 512, JSON_THROW_ON_ERROR);
        $mapRecord['rack_names'] = decodedRackNames($mapRecord);
        $mapRecord['installed'] = array_sum($mapRecord['module_counts']);
        $mapRecord['stored'] = (int) $mapRecord['stored_module_count'];
        unset($mapRecord['stored_module_count']);
    }
    unset($mapRecord);
    $inputHistory = $database->query(
        'SELECT id, revision, (SELECT group_concat(position || char(58) || id) FROM record_photos WHERE record_id = records.id) AS photo_ids, visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version,
                rack_count, module_counts, rack_names, category, region, site_name, address, contacts_json, notes,
                work_status, work_status_other, visit_schedule, stored_module_count
         FROM records
         ORDER BY visit_date DESC, id DESC
         LIMIT 100'
    )->fetchAll();

    foreach ($inputHistory as &$record) {
        $record['photos'] = photoIds($record);
        $record['notes'] = userNotes($record['notes'] ?? '');
        $record['id'] = (int) $record['id'];
        $record['rack_count'] = (int) $record['rack_count'];
        $record['module_counts'] = json_decode($record['module_counts'], true, 512, JSON_THROW_ON_ERROR);
        $record['rack_names'] = decodedRackNames($record);
        $record['contacts'] = json_decode($record['contacts_json'], true, 512, JSON_THROW_ON_ERROR);
        unset($record['contacts_json']);
    }
    unset($record);

    return [
        'records' => $records,
        'devices' => $devices,
        'current_versions' => $currentVersions,
        'existing_versions' => $existingVersions,
        'upgrade_versions' => $upgradeVersions,
        'input_history' => $inputHistory,
        'installation_summary' => $installationSummary,
        'module_map_records' => $moduleMapRecords,
    ];
}

function validatedFilters(array $source): array
{
    $dateMode = $source['date_mode'] ?? 'all';
    if (!is_string($dateMode) || !in_array($dateMode, ['day', 'range', 'all'], true)) {
        respond(422, ['error' => '조회 기간 선택을 확인해 주세요.']);
    }

    $filters = [
        'date_mode' => $dateMode,
        'date' => '',
        'start_date' => '',
        'end_date' => '',
        'device' => $source['device'] ?? '',
        'version' => $source['version'] ?? '',
        'work_status' => $source['work_status'] ?? '',
    ];
    if ($dateMode === 'day') {
        $filters['date'] = $source['date'] ?? '';
        if (!is_string($filters['date']) || !isValidDate($filters['date'])) {
            respond(422, ['error' => '조회 날짜를 선택해 주세요.']);
        }
    } elseif ($dateMode === 'range') {
        $filters['start_date'] = $source['start_date'] ?? '';
        $filters['end_date'] = $source['end_date'] ?? '';
        if (!is_string($filters['start_date']) || !isValidDate($filters['start_date']) ||
            !is_string($filters['end_date']) || !isValidDate($filters['end_date'])) {
            respond(422, ['error' => '시작 날짜와 끝 날짜를 선택해 주세요.']);
        }
        if ($filters['start_date'] > $filters['end_date']) {
            respond(422, ['error' => '시작 날짜는 끝 날짜보다 늦을 수 없습니다.']);
        }
    }

    $deviceLength = is_string($filters['device']) ? preg_match_all('/./us', $filters['device']) : false;
    if (!is_string($filters['work_status']) || !in_array($filters['work_status'], ['', '방문예정', '작업중', '작업완료', '작업실패', '작업보류', '기타'], true)) {
        respond(422, ['error' => '작업 상태 필터를 확인해 주세요.']);
    }
    $versionLength = is_string($filters['version']) ? preg_match_all('/./us', $filters['version']) : false;
    if ($deviceLength === false || $deviceLength > 100 ||
        $versionLength === false || $versionLength > 50) {
        respond(422, ['error' => '장비명 또는 버전 필터를 확인해 주세요.']);
    }
    return $filters;
}

function filterConditions(array $filters): array
{
    $conditions = [];
    $parameters = [];
    if ($filters['date_mode'] === 'day') {
        $conditions[] = 'visit_date = ?';
        $parameters[] = $filters['date'];
    } elseif ($filters['date_mode'] === 'range') {
        $conditions[] = 'visit_date BETWEEN ? AND ?';
        $parameters[] = $filters['start_date'];
        $parameters[] = $filters['end_date'];
    }
    if ($filters['device'] !== '') {
        $conditions[] = 'device_name = ?';
        $parameters[] = $filters['device'];
    }
    if ($filters['version'] !== '') {
        $conditions[] = 'upgrade_version = ?';
        $parameters[] = $filters['version'];
    }
    if (($filters['work_status'] ?? '') !== '') {
        $conditions[] = 'work_status = ?';
        $parameters[] = $filters['work_status'];
    }
    return [$conditions, $parameters];
}

function requiredText(array $input, string $key, int $maxLength): string
{
    $value = $input[$key] ?? null;
    if (!is_string($value)) {
        respond(422, ['error' => '필수 항목을 입력해 주세요.']);
    }

    $value = trim($value);
    $length = preg_match_all('/./us', $value);
    if ($value === '' || $length === false || $length > $maxLength) {
        respond(422, ['error' => '입력 항목이 비어 있거나 허용 길이를 초과했습니다.']);
    }

    return $value;
}

function validateAdditionalFields(array $input, bool $requireVersions = true): array
{
    $errors = [];
    $storedModuleCount = $input['stored_module_count'] ?? 0;
    if (!is_int($storedModuleCount) || $storedModuleCount < 0 || $storedModuleCount > 50) {
        $errors[] = 'Rack 외 보관 모듈 수는 0~50대 사이의 정수로 선택해 주세요.';
        $storedModuleCount = 0;
    }
    $rackNames = $input['rack_names'] ?? null;
    $rackCount = $input['rack_count'] ?? 0;
    $normalizedNames = [];
    if ($rackNames !== null &&
        (!is_array($rackNames) || !isListArray($rackNames) || count($rackNames) !== $rackCount)) {
        $errors[] = 'Rack 이름은 Rack 수와 같은 개수로 입력해 주세요.';
    } elseif (is_int($rackCount) && $rackCount >= 1 && $rackCount <= 100) {
        for ($index = 0; $index < $rackCount; $index++) {
            $name = $rackNames[$index] ?? '';
            if (!is_string($name)) {
                $errors[] = 'Rack 이름은 문자로 입력해 주세요.';
                continue;
            }
            $name = trim($name);
            $length = preg_match_all('/./us', $name);
            if ($length === false || $length > 100) {
                $errors[] = 'Rack 이름은 100자 이내로 입력해 주세요.';
            }
            $normalizedNames[] = $name === '' ? sprintf('Rack %02d', $index + 1) : $name;
        }
    }
    $fields = [
        'door_existing_version' => ['Door LCD 기존 설치 버전', 50],
        'door_upgrade_version' => ['Door LCD 업그레이드 버전', 50],
        'category' => ['구분', 100],
        'region' => ['지역', 100],
        'site_name' => ['설치장소(국소)', 100],
        'address' => ['주소', 300],
        'notes' => ['비고', 2000],
        'work_status_other' => ['기타 작업상태', 100],
    ];
    $record = ['rack_names' => $normalizedNames, 'stored_module_count' => $storedModuleCount];
    foreach ($fields as $key => [$label, $maxLength]) {
        $value = $input[$key] ?? '';
        if (!is_string($value)) {
            $errors[] = $label . ' 입력 형식이 올바르지 않습니다.';
            $record[$key] = '';
            continue;
        }
        $value = trim($value);
        $length = preg_match_all('/./us', $value);
        if ($length === false || $length > $maxLength) {
            $errors[] = $label . '은(는) ' . $maxLength . '자 이내로 입력해 주세요.';
        }
        $record[$key] = $key === 'notes' ? userNotes($value) : $value;
    }

    foreach (['door_existing_version', 'door_upgrade_version'] as $key) {
        if (($input['device_name'] ?? '') === 'SMU02C + Door LCD') {
            if ($requireVersions && $record[$key] === '') $errors[] = $fields[$key][0] . '을(를) 입력해 주세요.';
        } else {
            $record[$key] = '';
        }
    }

    $workStatus = $input['work_status'] ?? '방문예정';
    $allowedStatuses = ['방문예정', '작업중', '작업완료', '작업실패', '작업보류', '기타'];
    if (!is_string($workStatus) || !in_array($workStatus, $allowedStatuses, true)) {
        $errors[] = '작업상태를 목록에서 선택해 주세요.';
        $workStatus = '방문예정';
    }
    if ($workStatus !== '기타') {
        $record['work_status_other'] = '';
    }
    $record['work_status'] = $workStatus;
    $record['visit_schedule'] = validateVisitSchedule($input['visit_schedule'] ?? ['mode' => 'undecided'], $workStatus, $errors);

    $contacts = $input['contacts'] ?? [];
    if (!is_array($contacts) || !isListArray($contacts) || count($contacts) > 20) {
        $errors[] = '담당자는 최대 20명까지 입력할 수 있습니다.';
        $contacts = [];
    }
    $record['contacts'] = [];
    foreach ($contacts as $index => $contact) {
        if (!is_array($contact)) {
            $errors[] = '담당자 ' . ($index + 1) . ' 정보 형식이 올바르지 않습니다.';
            continue;
        }
        $name = $contact['name'] ?? '';
        $phone = $contact['phone'] ?? '';
        if (!is_string($name) || !is_string($phone)) {
            $errors[] = '담당자 이름과 연락처는 문자로 입력해 주세요.';
            continue;
        }
        $name = trim($name);
        $phone = trim($phone);
        $nameLength = preg_match_all('/./us', $name);
        $phoneLength = preg_match_all('/./us', $phone);
        if ($name === '' && $phone === '') {
            continue;
        }
        if ($name === '' || $phone === '') {
            $errors[] = '담당자 이름과 연락처를 함께 입력해 주세요.';
            continue;
        }
        if ($nameLength === false || $nameLength > 100 || $phoneLength === false || $phoneLength > 50) {
            $errors[] = '담당자 이름은 100자, 연락처는 50자 이내로 입력해 주세요.';
            continue;
        }
        $record['contacts'][] = ['name' => $name, 'phone' => $phone];
    }

    return ['record' => $record, 'errors' => $errors];
}

function validateBulkRecord($input, bool $basic = false): array
{
    if (!is_array($input)) {
        return ['record' => null, 'errors' => ['행 데이터 형식이 올바르지 않습니다.']];
    }

    $errors = [];
    $textFields = [
        'visit_date' => ['현장방문날짜', 10],
        'device_name' => ['장비명', 100],
        'existing_version' => ['기존 설치 버전', 50],
        'upgrade_version' => ['업그레이드 버전', 50],
    ];
    $record = [];

    foreach ($textFields as $key => [$label, $maxLength]) {
        $value = $input[$key] ?? null;
        if (!is_string($value)) {
            $errors[] = $label . '을(를) 입력해 주세요.';
            $record[$key] = '';
            continue;
        }
        $value = trim($value);
        $length = preg_match_all('/./us', $value);
        if (($value === '' && !($basic && in_array($key, ['existing_version', 'upgrade_version'], true))) || $length === false || $length > $maxLength) {
            $errors[] = $label . '이(가) 비어 있거나 허용 길이를 초과했습니다.';
        }
        $record[$key] = $value;
    }

    if ($record['visit_date'] !== '' && !isValidDate($record['visit_date'])) {
        $errors[] = '현장방문날짜는 YYYY-MM-DD 형식이어야 합니다.';
    }

    $rackCount = $input['rack_count'] ?? null;
    $moduleCounts = $input['module_counts'] ?? null;
    if (!is_int($rackCount) || $rackCount < 1 || $rackCount > 100) {
        $errors[] = 'Rack 수는 1~100 사이의 정수여야 합니다.';
    }
    if (!is_array($moduleCounts)) {
        $errors[] = 'Rack별 모듈 수 목록을 확인해 주세요.';
        $moduleCounts = [];
    } else {
        if (!isListArray($moduleCounts)) {
            $errors[] = 'Rack별 모듈 수는 Rack 순서대로 입력해야 합니다.';
        }
        if (is_int($rackCount) && count($moduleCounts) !== $rackCount) {
            $errors[] = 'Rack 수와 Rack별 모듈 수의 개수가 일치해야 합니다.';
        }
    }
    foreach ($moduleCounts as $moduleCount) {
        if (!is_int($moduleCount) || $moduleCount < 1 || $moduleCount > 10) {
            $errors[] = '각 Rack의 모듈 수는 1~10 사이의 정수여야 합니다.';
            break;
        }
    }

    $additional = validateAdditionalFields($input, !$basic);
    $errors = array_merge($errors, $additional['errors']);
    $record = array_merge($record, $additional['record']);
    $record['rack_count'] = $rackCount;
    $record['module_counts'] = $moduleCounts;
    return ['record' => $record, 'errors' => $errors];
}

try {
    startAppSession();
    if (connectionBlocked()) respond(403, ['error' => '관리자가 접속을 금지한 IP입니다.', 'access_blocked' => true]);
    $requestAction = $_GET['action'] ?? '';
    if ($_SERVER['REQUEST_METHOD'] === 'GET' && $requestAction === 'session') {
        ensurePasswordHash();
        respond(200, [
            'authenticated' => isAppAuthenticated(),
            'session_remaining' => appSessionRemaining(),
            'can_manage_connections' => canDeleteActivity(),
            'can_delete_activity' => canDeleteActivity(),
            'can_delete_records' => canDeleteRecords(),
            'contacts_restricted' => contactsRestricted(),
            'csrf_token' => isAppAuthenticated() ? csrfToken() : null,
        ]);
    }

    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $requestInput = readJsonRequest();
        $requestAction = $requestInput['action'] ?? '';
        if ($requestAction === 'login') {
            $password = $requestInput['password'] ?? null;
            $passwordHash = ensurePasswordHash();
            $secondaryHash = ensurePasswordHash(true);
            if (!is_string($password) || strlen($password) > 72 ||
                (!password_verify($password, $passwordHash) && !password_verify($password, $secondaryHash))) {
                respond(401, ['error' => '암호가 올바르지 않습니다.']);
            }
            $admin = password_verify($password, $passwordHash) && hash_equals(DEFAULT_APP_PASSWORD, $password);
            $registration = registerConnection($admin);
            if (isset($registration['error'])) respond($registration['status'], ['error' => $registration['error']]);
            session_regenerate_id(true);
            $_SESSION['connection_id'] = $registration['id'];
            $_SESSION['app_authenticated'] = true;
            extendAppSession();
            $_SESSION['account_role'] = password_verify($password, $secondaryHash) ? 'secondary' : 'primary';
            unset($_SESSION['contact_approval_owner']);
            $_SESSION['can_delete_activity'] = password_verify($password, $passwordHash) && hash_equals(DEFAULT_APP_PASSWORD, $password);
            unset($_SESSION['app_csrf_token']);
            respond(200, ['can_manage_connections' => canDeleteActivity(), 'csrf_token' => csrfToken(), 'can_delete_activity' => canDeleteActivity(), 'can_delete_records' => canDeleteRecords(), 'contacts_restricted' => contactsRestricted(), 'session_remaining' => appSessionRemaining()]);
        }

        if (!isAppAuthenticated()) {
            respond(401, ['error' => '로그인이 필요합니다.']);
        }
        verifyCsrfToken();
        if (in_array($requestAction, ['disconnect_session', 'block_ip'], true)) {
            if (!canDeleteActivity()) respond(403, ['error' => '접속 관리 권한이 없습니다.']);
            try { manageConnection($requestInput); }
            catch (InvalidArgumentException $error) { respond(422, ['error' => $error->getMessage()]); }
            respond(200, ['ok' => true]);
        }
        if ($requestAction !== 'logout' && !activateConnection()) {
            respond(429, ['error' => '최근 5분 활동 세션이 20개입니다. 입력 내용은 유지됩니다. 잠시 후 다시 시도해 주세요.']);
        }
        if ($requestAction === 'extend_session') {
            extendAppSession();
            respond(200, ['session_remaining' => appSessionRemaining()]);
        }
        if ($requestAction === 'logout') {
            removeConnection();
            $_SESSION = [];
            session_regenerate_id(true);
            respond(200, ['logged_out' => true]);
        }
    } elseif (!isAppAuthenticated()) {
        respond(401, ['error' => '로그인이 필요합니다.']);
    }

    if ($_SERVER['REQUEST_METHOD'] === 'GET' && $requestAction === 'connections') {
        if (!canDeleteActivity()) respond(403, ['error' => '접속 관리 권한이 없습니다.']);
        respond(200, connectionOverview());
    }
    if ($_SERVER['REQUEST_METHOD'] === 'GET' && !activateConnection()) {
        respond(429, ['error' => '최근 5분 활동 세션이 20개입니다. 잠시 후 다시 시도해 주세요.']);
    }
    $database = connectDatabase();
    initializePhotos($database);

    if ($_SERVER['REQUEST_METHOD'] === 'GET') {
        if ($requestAction === 'photo') servePhoto($database);
        if (($_GET['action'] ?? '') === 'dashboard_records') {
            $filters = validatedFilters($_GET);
            if ($filters['device'] === '' || $filters['work_status'] === '') respond(422, ['error' => '장비와 작업상태를 선택해 주세요.']);
            $query = $database->prepare('SELECT device_name, site_name, work_status, visit_schedule, stored_module_count, rack_count, rack_names, module_counts, existing_version, upgrade_version, door_existing_version, door_upgrade_version FROM records WHERE device_name = ? AND work_status = ? ORDER BY visit_date DESC, id DESC');
            $query->execute([$filters['device'], $filters['work_status']]);
            $records = $query->fetchAll();
            foreach ($records as &$record) {
                $record['rack_count'] = (int) $record['rack_count'];
                $record['rack_names'] = decodedRackNames($record);
                $record['module_counts'] = json_decode($record['module_counts'], true, 512, JSON_THROW_ON_ERROR);
            }
            unset($record);
            respond(200, ['records' => $records]);
        }
        if (($_GET['action'] ?? '') === 'activity') {
            $activityQuery = $database->query(
                "SELECT id, record_id, action, summary, details, occurred_at
                 FROM activity_log
                 WHERE occurred_at >= datetime('now', '-1 year')
                 ORDER BY occurred_at DESC, id DESC"
            );
            $activities = $activityQuery->fetchAll();
            foreach ($activities as &$activity) {
                $activity['id'] = (int) $activity['id'];
                $activity['record_id'] = (int) $activity['record_id'];
                $activity['details'] = json_decode($activity['details'], true, 512, JSON_THROW_ON_ERROR);
            }
            unset($activity);
            respond(200, ['activities' => $activities, 'can_delete_activity' => canDeleteActivity()]);
        }
        respond(200, loadData($database, validatedFilters($_GET)));
    }

    if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
        header('Allow: GET, POST');
        respond(405, ['error' => '지원하지 않는 요청입니다.']);
    }

    $input = $requestInput;
    if (($input['action'] ?? '') === 'navigation') {
        $statement = $database->prepare('SELECT address FROM records WHERE id = ?');
        $statement->execute([(int) ($input['record_id'] ?? 0)]);
        $address = trim((string) $statement->fetchColumn());
        if ($address === '' || $address !== ($input['address'] ?? null)) {
            respond(409, ['error' => '주소가 변경되었거나 삭제되었습니다. 목록을 새로고침해 주세요.']);
        }
        $key = trim((string) getenv('KAKAO_REST_API_KEY'));
        if ($key === '' || !function_exists('curl_init')) {
            respond(200, ['destination' => null]);
        }
        session_write_close();
        $curl = curl_init('https://dapi.kakao.com/v2/local/search/address.json?analyze_type=exact&query=' . rawurlencode($address));
        curl_setopt_array($curl, [
            CURLOPT_HTTPHEADER => ['Authorization: KakaoAK ' . $key],
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_TIMEOUT => 5,
            CURLOPT_FAILONERROR => true,
        ]);
        $result = json_decode((string) curl_exec($curl), true);
        $place = ($result['meta']['total_count'] ?? 0) === 1 ? ($result['documents'][0] ?? null) : null;
        $x = (float) ($place['x'] ?? 0);
        $y = (float) ($place['y'] ?? 0);
        respond(200, ['destination' => $x > 124 && $x < 132 && $y > 32 && $y < 39
            ? ['lng' => $x, 'lat' => $y] : null]);
    }

    if (in_array($input['action'] ?? '', ['delete_selected', 'delete_filtered'], true) && !canDeleteRecords()) {
        respond(403, ['error' => '설치 정보를 삭제할 권한이 없습니다.']);
    }

    if (in_array($input['action'] ?? '', ['request_contact_approval', 'consume_contact_approval'], true)) {
        handleContactApproval($input);
    }

    if (in_array($input['action'] ?? '', ['delete_activity_selected', 'delete_activity_all'], true)) {
        if (!canDeleteActivity()) respond(403, ['error' => '작업이력을 삭제할 권한이 없습니다.']);
        if (($input['confirmed'] ?? false) !== true) respond(422, ['error' => '작업이력 삭제를 확인해 주세요.']);
        if ($input['action'] === 'delete_activity_all') {
            $deleted = $database->exec('DELETE FROM activity_log');
        } else {
            $ids = $input['ids'] ?? null;
            if (!is_array($ids) || !isListArray($ids) || count($ids) < 1 || count($ids) > 500) {
                respond(422, ['error' => '삭제할 작업이력을 1~500개 선택해 주세요.']);
            }
            foreach ($ids as $id) {
                if (!is_int($id) || $id < 1) respond(422, ['error' => '작업이력 번호가 올바르지 않습니다.']);
            }
            $ids = array_values(array_unique($ids));
            $delete = $database->prepare('DELETE FROM activity_log WHERE id IN (' . implode(',', array_fill(0, count($ids), '?')) . ')');
            $delete->execute($ids);
            $deleted = $delete->rowCount();
        }
        respond(200, ['deleted_count' => $deleted]);
    }

    if (($input['action'] ?? '') === 'update_record') {
        $recordId = $input['id'] ?? null;
        if (!is_int($recordId) || $recordId < 1) {
            respond(422, ['error' => '수정할 기록을 확인해 주세요.']);
        }
        $database->beginTransaction();
        $database->exec('UPDATE devices SET name = name WHERE 0');
        $exists = $database->prepare(
            'SELECT revision, visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version, rack_count, module_counts, rack_names,
                    category, region, site_name, address, contacts_json, notes, work_status, work_status_other, visit_schedule, stored_module_count
             FROM records WHERE id = ?'
        );
        $exists->execute([$recordId]);
        $oldRecord = $exists->fetch();
        if ($oldRecord === false) {
            $database->rollBack();
            respond(404, ['error' => '수정할 설치 기록을 찾을 수 없습니다. 새로고침 후 다시 시도해 주세요.']);
        }
        if (!is_int($input['revision'] ?? null) || $input['revision'] !== (int) $oldRecord['revision']) {
            $database->rollBack();
            respond(409, ['error' => '다른 사용자가 이 기록을 수정했습니다. 입력 내용은 유지됩니다. 최신 기록을 다시 열어 변경 내용을 확인한 뒤 저장해 주세요.']);
        }
        $oldRecord = activityRecordData($oldRecord);
        if (contactsRestricted()) {
            $contactErrors = [];
            $input['contacts'] = resolveContactEdits($input['contacts'] ?? [], $oldRecord['contacts'], $contactErrors);
            if ($contactErrors !== []) {
                $database->rollBack();
                respond(422, ['error' => implode(' ', $contactErrors)]);
            }
        }
        $validated = validateBulkRecord($input);
        if ($validated['errors'] !== []) {
            $database->rollBack();
            respond(422, ['error' => implode(' ', $validated['errors'])]);
        }
        $newRecord = activityRecordData($validated['record']);
        $fieldLabels = [
            'visit_date' => '현장방문날짜',
            'device_name' => '장비명',
            'existing_version' => '기존 설치 버전',
            'upgrade_version' => '업그레이드 버전',
            'door_existing_version' => 'Door LCD 기존 설치 버전',
            'door_upgrade_version' => 'Door LCD 업그레이드 버전',
            'rack_count' => '축전지 Rack 수',
            'module_counts' => 'Rack별 모듈 수',
            'rack_names' => 'Rack 이름',
            'category' => '구분',
            'region' => '지역',
            'site_name' => '설치장소(국소)',
            'address' => '주소',
            'contacts' => '담당자 정보',
            'notes' => '비고',
            'work_status' => '작업상태',
            'work_status_other' => '기타 작업상태',
            'visit_schedule' => '방문 일정',
            'stored_module_count' => 'Rack 외 보관 모듈 수',
        ];
        $changes = [];
        foreach ($fieldLabels as $field => $label) {
            if ($oldRecord[$field] !== $newRecord[$field]) {
                $formatValue = static function ($value): string {
                    if (is_array($value)) {
                        return isset($value[0]['name'])
                            ? implode(', ', array_map(
                                static fn(array $contact): string => $contact['name'] . ' (' . $contact['phone'] . ')',
                                $value
                            ))
                            : implode(', ', $value);
                    }
                    return (string) $value;
                };
                $changes[$label] = [
                    'before' => $formatValue($oldRecord[$field]),
                    'after' => $formatValue($newRecord[$field]),
                ];
            }
        }
        $deviceInsert = $database->prepare('INSERT OR IGNORE INTO devices (name) VALUES (?)');
        $deviceInsert->execute([$validated['record']['device_name']]);
        $recordUpdate = $database->prepare(
            'UPDATE records
             SET visit_date = ?, device_name = ?, existing_version = ?, upgrade_version = ?, door_existing_version = ?, door_upgrade_version = ?,
                 rack_count = ?, module_counts = ?, rack_names = ?, category = ?, region = ?, site_name = ?, address = ?, contacts_json = ?,
                 notes = ?, work_status = ?, work_status_other = ?, visit_schedule = ?, stored_module_count = ?
             WHERE id = ?'
        );
        $recordUpdate->execute([
            $validated['record']['visit_date'],
            $validated['record']['device_name'],
            $validated['record']['existing_version'],
            $validated['record']['upgrade_version'],
            $validated['record']['door_existing_version'],
            $validated['record']['door_upgrade_version'],
            $validated['record']['rack_count'],
            json_encode(array_values($validated['record']['module_counts']), JSON_THROW_ON_ERROR),
            json_encode($validated['record']['rack_names'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
            $validated['record']['category'],
            $validated['record']['region'],
            $validated['record']['site_name'],
            $validated['record']['address'],
            json_encode($validated['record']['contacts'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
            $validated['record']['notes'],
            $validated['record']['work_status'],
            $validated['record']['work_status_other'],
            $validated['record']['visit_schedule'],
            $validated['record']['stored_module_count'],
            $recordId,
        ]);
        savePhotos($database, $recordId, $input, $changes);
        if ($changes !== []) {
            recordActivity($database, 'update', $recordId, $newRecord, ['changes' => $changes]);
        }
        $database->commit();

        respond(200, ['record_id' => $recordId]);
    }

    if (($input['action'] ?? '') === 'delete_selected') {
        $recordIds = $input['record_ids'] ?? null;
        if (!is_array($recordIds) || !isListArray($recordIds) ||
            count($recordIds) < 1 || count($recordIds) > 5000) {
            respond(422, ['error' => '선택 삭제할 기록을 확인해 주세요. 한 번에 최대 5,000건까지 삭제할 수 있습니다.']);
        }
        foreach ($recordIds as $recordId) {
            if (!is_int($recordId) || $recordId < 1) {
                respond(422, ['error' => '삭제할 기록 번호가 올바르지 않습니다.']);
            }
        }
        $recordIds = array_values(array_unique($recordIds));
        $database->beginTransaction();
        $database->exec('UPDATE devices SET name = name WHERE 0');
        $deletedCount = 0;
        foreach (array_chunk($recordIds, 500) as $idChunk) {
            $placeholders = implode(',', array_fill(0, count($idChunk), '?'));
            $recordsQuery = $database->prepare(
                'SELECT id, revision, visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version,
                        rack_count, module_counts, rack_names, category, region, site_name, address, contacts_json, notes,
                        work_status, work_status_other, visit_schedule, stored_module_count
                 FROM records WHERE id IN (' . $placeholders . ')'
            );
            $recordsQuery->execute($idChunk);
            $recordsToDelete = $recordsQuery->fetchAll();
            foreach ($recordsToDelete as $record) {
                recordActivity($database, 'delete', (int) $record['id'], $record);
            }
            $delete = $database->prepare('DELETE FROM records WHERE id IN (' . $placeholders . ')');
            $delete->execute($idChunk);
            $deletedCount += $delete->rowCount();
        }
        $database->commit();

        respond(200, ['deleted_count' => $deletedCount]);
    }

    if (($input['action'] ?? '') === 'delete_filtered') {
        if (!is_array($input['filters'] ?? null)) {
            respond(422, ['error' => '현재 조회 조건을 확인한 뒤 다시 시도해 주세요.']);
        }
        $filters = validatedFilters($input['filters']);
        [$conditions, $parameters] = filterConditions($filters);
        $sql = 'DELETE FROM records';
        $selectSql = 'SELECT id, revision, visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version,
                             rack_count, module_counts, rack_names, category, region, site_name, address, contacts_json, notes,
                             work_status, work_status_other, visit_schedule, stored_module_count FROM records';
        if ($conditions !== []) {
            $sql .= ' WHERE ' . implode(' AND ', $conditions);
            $selectSql .= ' WHERE ' . implode(' AND ', $conditions);
        }
        $database->beginTransaction();
        $database->exec('UPDATE devices SET name = name WHERE 0');
        $recordsQuery = $database->prepare($selectSql);
        $recordsQuery->execute($parameters);
        foreach ($recordsQuery->fetchAll() as $record) {
            recordActivity($database, 'delete', (int) $record['id'], $record);
        }
        $delete = $database->prepare($sql);
        $delete->execute($parameters);
        $deletedCount = $delete->rowCount();
        $database->commit();

        respond(200, ['deleted_count' => $deletedCount]);
    }

    if (($input['action'] ?? '') === 'bulk_create') {
        $records = $input['records'] ?? null;
        if (!is_array($records) || count($records) < 1 || count($records) > 100 ||
            !isListArray($records)) {
            respond(422, ['error' => '한 번에 1~100개 현장 기록만 등록할 수 있습니다.']);
        }

        $validatedRecords = [];
        $rowErrors = [];
        foreach (array_values($records) as $index => $row) {
            $basic = is_array($row) && ($row['import_layout'] ?? '') === 'basic';
            if ($basic) {
                $device = $row['device_name'] ?? '';
                $row['existing_version'] = $device === 'iIoT Gateway' ? 'V100R024C10SPC265'
                    : (in_array($device, ['SMU02C', 'SMU02C + Door LCD'], true) ? 'V100R024C10SPC235' : '');
                $row['upgrade_version'] = '';
                $row['door_existing_version'] = '';
                $row['door_upgrade_version'] = '';
                $row['rack_count'] = 1;
                $row['module_counts'] = [10];
                $row['rack_names'] = ['Rack 01'];
            }
            if (is_array($row)) {
                $defaults = [];
                $fallbacks = [
                    'visit_date' => ['현장방문날짜', (new DateTimeImmutable('now', new DateTimeZone('Asia/Seoul')))->format('Y-m-d')],
                    'device_name' => ['장비명', '미입력'],
                ];
                if (!$basic) {
                    $fallbacks['existing_version'] = ['기존 설치 버전', '미입력'];
                    $fallbacks['upgrade_version'] = ['업그레이드 버전', '미입력'];
                    if (($row['device_name'] ?? '') === 'SMU02C + Door LCD') {
                        $fallbacks['door_existing_version'] = ['Door LCD 기존 설치 버전', '미입력'];
                        $fallbacks['door_upgrade_version'] = ['Door LCD 업그레이드 버전', '미입력'];
                    }
                }
                foreach ($fallbacks as $key => [$label, $value]) {
                    if (!isset($row[$key]) || (is_string($row[$key]) && trim($row[$key]) === '')) {
                        $row[$key] = $value;
                        $defaults[] = $label . ': ' . $value;
                    }
                }
            }
            $validated = validateBulkRecord($row, $basic);
            if ($validated['errors'] !== []) {
                $sourceRow = is_array($row) && isset($row['source_row']) &&
                    is_int($row['source_row']) && $row['source_row'] >= 2
                    ? $row['source_row']
                    : $index + 2;
                $rowErrors[] = [
                    'row' => $sourceRow,
                    'messages' => $validated['errors'],
                ];
            } else {
                $validatedRecords[] = $validated['record'];
            }
        }
        if ($rowErrors !== []) {
            respond(422, [
                'error' => '입력값을 확인해 주세요. 오류가 있는 행은 저장되지 않았습니다.',
                'row_errors' => $rowErrors,
            ]);
        }

        $database->beginTransaction();
        $database->exec('UPDATE devices SET name = name WHERE 0');
        $deviceInsert = $database->prepare('INSERT OR IGNORE INTO devices (name) VALUES (?)');
        $recordInsert = $database->prepare(
            'INSERT INTO records (
                visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version, rack_count, module_counts, rack_names,
                category, region, site_name, address, contacts_json, notes, work_status, work_status_other, visit_schedule, stored_module_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
        );
        foreach ($validatedRecords as $record) {
            $deviceInsert->execute([$record['device_name']]);
            $recordInsert->execute([
                $record['visit_date'],
                $record['device_name'],
                $record['existing_version'],
                $record['upgrade_version'],
                $record['door_existing_version'],
                $record['door_upgrade_version'],
                $record['rack_count'],
                json_encode(array_values($record['module_counts']), JSON_THROW_ON_ERROR),
                json_encode($record['rack_names'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
                $record['category'],
                $record['region'],
                $record['site_name'],
                $record['address'],
                json_encode($record['contacts'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
                $record['notes'],
                $record['work_status'],
                $record['work_status_other'],
                $record['visit_schedule'],
                $record['stored_module_count'],
            ]);
            recordActivity(
                $database,
                'create',
                (int) $database->lastInsertId(),
                $record
            );
        }
        $database->commit();

        respond(201, ['created_count' => count($validatedRecords)]);
    }

    $visitDate = requiredText($input, 'visit_date', 10);
    if (!isValidDate($visitDate)) {
        respond(422, ['error' => '현장방문날짜를 확인해 주세요.']);
    }

    $deviceName = requiredText($input, 'device_name', 100);
    $existingVersion = requiredText($input, 'existing_version', 50);
    $upgradeVersion = requiredText($input, 'upgrade_version', 50);
    $rackCount = $input['rack_count'] ?? null;
    $moduleCounts = $input['module_counts'] ?? null;

    if (!is_int($rackCount) || $rackCount < 1 || $rackCount > 100 ||
        !is_array($moduleCounts) || count($moduleCounts) !== $rackCount) {
        respond(422, ['error' => 'Rack 수는 1~100개로 설정하고 각 Rack의 모듈 수를 선택해 주세요.']);
    }
    foreach ($moduleCounts as $moduleCount) {
        if (!is_int($moduleCount) || $moduleCount < 1 || $moduleCount > 10) {
            respond(422, ['error' => '각 Rack의 모듈 수는 1~10대여야 합니다.']);
        }
    }

    $additional = validateAdditionalFields($input);
    if ($additional['errors'] !== []) {
        respond(422, ['error' => implode(' ', $additional['errors'])]);
    }
    $record = array_merge([
        'visit_date' => $visitDate,
        'device_name' => $deviceName,
        'existing_version' => $existingVersion,
        'upgrade_version' => $upgradeVersion,
        'door_existing_version' => $additional['record']['door_existing_version'],
        'door_upgrade_version' => $additional['record']['door_upgrade_version'],
        'rack_count' => $rackCount,
        'module_counts' => $moduleCounts,
    ], $additional['record']);

    $database->beginTransaction();
    $deviceInsert = $database->prepare('INSERT OR IGNORE INTO devices (name) VALUES (?)');
    $deviceInsert->execute([$deviceName]);

    $recordInsert = $database->prepare(
        'INSERT INTO records (
            visit_date, device_name, existing_version, upgrade_version, door_existing_version, door_upgrade_version, rack_count, module_counts, rack_names,
            category, region, site_name, address, contacts_json, notes, work_status, work_status_other, visit_schedule, stored_module_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)'
    );
    $recordInsert->execute([
        $visitDate,
        $deviceName,
        $existingVersion,
        $upgradeVersion,
        $record['door_existing_version'],
        $record['door_upgrade_version'],
        $rackCount,
        json_encode(array_values($moduleCounts), JSON_THROW_ON_ERROR),
        json_encode($record['rack_names'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
        $record['category'],
        $record['region'],
        $record['site_name'],
        $record['address'],
        json_encode($record['contacts'], JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR),
        $record['notes'],
        $record['work_status'],
        $record['work_status_other'],
        $record['visit_schedule'],
        $record['stored_module_count'],
    ]);
    $recordId = (int) $database->lastInsertId();
    savePhotos($database, $recordId, $input);
    recordActivity($database, 'create', $recordId, [
        'visit_date' => $visitDate,
        'device_name' => $deviceName,
        'existing_version' => $existingVersion,
        'upgrade_version' => $upgradeVersion,
        'door_existing_version' => $additional['record']['door_existing_version'],
        'door_upgrade_version' => $additional['record']['door_upgrade_version'],
        'rack_count' => $rackCount,
        'module_counts' => $moduleCounts,
        'category' => $record['category'] ?? '',
        'region' => $record['region'] ?? '',
        'site_name' => $record['site_name'],
        'address' => $record['address'],
        'contacts' => $record['contacts'],
        'rack_names' => $record['rack_names'],
        'notes' => $record['notes'],
        'work_status' => $record['work_status'],
        'work_status_other' => $record['work_status_other'],
        'visit_schedule' => $record['visit_schedule'],
        'stored_module_count' => $record['stored_module_count'],
    ]);
    $database->commit();

    respond(201, ['record_id' => $recordId]);
} catch (PDOException $exception) {
    if (isset($database) && $database->inTransaction()) {
        $database->rollBack();
    }
    if (in_array((int) ($exception->errorInfo[1] ?? 0), [5, 6], true)) {
        respond(503, ['error' => '다른 저장 작업을 처리 중입니다. 입력 내용은 유지됩니다. 잠시 후 다시 시도해 주세요.']);
    }
    error_log('Installed Management Version database error: ' . $exception->getMessage());
    respond(500, ['error' => '기록을 저장하거나 불러오지 못했습니다. 서버 관리자에게 문의해 주세요.']);
} catch (Throwable $exception) {
    if (isset($database) && $database instanceof PDO && $database->inTransaction()) {
        $database->rollBack();
    }
    error_log('Installed Management Version error: ' . $exception->getMessage());
    respond(500, ['error' => '요청을 처리하지 못했습니다. 서버 관리자에게 문의해 주세요.']);
}
