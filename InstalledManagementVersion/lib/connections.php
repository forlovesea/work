<?php
declare(strict_types=1);

const LOGIN_SESSION_LIMIT = 30;
const ACTIVE_SESSION_LIMIT = 20;
const ACTIVE_SESSION_SECONDS = 300;

function connectionDatabase(): PDO
{
    static $db;
    if ($db instanceof PDO) return $db;
    $directory = dirname(__DIR__) . '/data';
    if (!is_dir($directory) && !@mkdir($directory, 0770, true) && !is_dir($directory)) {
        throw new RuntimeException('접속 관리 저장소를 만들 수 없습니다.');
    }
    $db = new PDO('sqlite:' . $directory . '/connections.sqlite');
    $db->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
    $db->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
    $db->exec('PRAGMA busy_timeout = 5000');
    $db->exec('CREATE TABLE IF NOT EXISTS connections (
        id TEXT PRIMARY KEY, ip TEXT NOT NULL, is_admin INTEGER NOT NULL,
        created_at INTEGER NOT NULL, last_active INTEGER NOT NULL, expires_at INTEGER NOT NULL
    )');
    $db->exec('CREATE TABLE IF NOT EXISTS blocked_ips (ip TEXT PRIMARY KEY, blocked_at INTEGER NOT NULL)');
    return $db;
}

function connectionIp(): string
{
    // Forwarded headers are client-controlled unless a trusted proxy is configured.
    return $_SERVER['REMOTE_ADDR'] ?? 'unknown';
}

function connectionTransaction(callable $operation)
{
    $db = connectionDatabase();
    $db->exec('BEGIN IMMEDIATE');
    try {
        $db->prepare('DELETE FROM connections WHERE expires_at <= ?')->execute([time()]);
        $result = $operation($db);
        $db->exec('COMMIT');
        return $result;
    } catch (Throwable $error) {
        $db->exec('ROLLBACK');
        throw $error;
    }
}

function connectionBlocked(): bool
{
    $query = connectionDatabase()->prepare('SELECT 1 FROM blocked_ips WHERE ip = ?');
    $query->execute([connectionIp()]);
    return (bool) $query->fetchColumn();
}

function connectionValid(): bool
{
    if (empty($_SESSION['connection_id']) || connectionBlocked()) return false;
    $query = connectionDatabase()->prepare('SELECT 1 FROM connections WHERE id = ? AND ip = ? AND expires_at > ?');
    $query->execute([$_SESSION['connection_id'], connectionIp(), time()]);
    return (bool) $query->fetchColumn();
}

function registerConnection(bool $admin): array
{
    return connectionTransaction(static function (PDO $db) use ($admin): array {
        if (connectionBlocked()) return ['error' => '관리자가 접속을 금지한 IP입니다.', 'status' => 403];
        $previous = $_SESSION['connection_id'] ?? '';
        $count = $db->prepare('SELECT COUNT(*) FROM connections WHERE id <> ?');
        $count->execute([$previous]);
        if ((int) $count->fetchColumn() >= LOGIN_SESSION_LIMIT) {
            return ['error' => '로그인 세션이 최대 30개입니다. 잠시 후 다시 로그인해 주세요.', 'status' => 429];
        }
        $db->prepare('DELETE FROM connections WHERE id = ?')->execute([$previous]);
        $active = (int) $db->query('SELECT COUNT(*) FROM connections WHERE last_active > ' . (time() - ACTIVE_SESSION_SECONDS))->fetchColumn();
        $id = bin2hex(random_bytes(24));
        $expires = time() + max(1, (int) ini_get('session.gc_maxlifetime'));
        $db->prepare('INSERT INTO connections VALUES (?, ?, ?, ?, ?, ?)')->execute([
            $id, connectionIp(), (int) $admin, time(), $active < ACTIVE_SESSION_LIMIT ? time() : 0, $expires,
        ]);
        return ['id' => $id, 'expires' => $expires];
    });
}

function activateConnection(): bool
{
    return connectionTransaction(static function (PDO $db): bool {
        if (!connectionValid()) return false;
        $query = $db->prepare('SELECT COUNT(*) FROM connections WHERE last_active > ? AND id <> ?');
        $query->execute([time() - ACTIVE_SESSION_SECONDS, $_SESSION['connection_id']]);
        if ((int) $query->fetchColumn() >= ACTIVE_SESSION_LIMIT) return false;
        $db->prepare('UPDATE connections SET last_active = ? WHERE id = ?')->execute([time(), $_SESSION['connection_id']]);
        return true;
    });
}

function removeConnection(): void
{
    connectionDatabase()->prepare('DELETE FROM connections WHERE id = ?')->execute([$_SESSION['connection_id'] ?? '']);
}

function connectionOverview(): array
{
    return connectionTransaction(static function (PDO $db): array {
        $rows = $db->query('SELECT * FROM connections ORDER BY created_at, id')->fetchAll();
        $active = 0;
        foreach ($rows as &$row) {
            $row['active'] = (int) $row['last_active'] > time() - ACTIVE_SESSION_SECONDS;
            $row['current'] = $row['id'] === ($_SESSION['connection_id'] ?? '');
            $row['is_admin'] = (bool) $row['is_admin'];
            if ($row['active']) $active++;
        }
        unset($row);
        return ['connections' => $rows, 'blocked_ips' => $db->query('SELECT ip, blocked_at FROM blocked_ips ORDER BY blocked_at DESC')->fetchAll(),
            'login_count' => count($rows), 'active_count' => $active, 'login_limit' => LOGIN_SESSION_LIMIT,
            'active_limit' => ACTIVE_SESSION_LIMIT, 'active_seconds' => ACTIVE_SESSION_SECONDS];
    });
}

function manageConnection(array $input): void
{
    connectionTransaction(static function (PDO $db) use ($input): void {
        if ($input['action'] === 'disconnect_session') {
            $id = $input['id'] ?? null;
            if (!is_string($id) || !preg_match('/^[a-f0-9]{48}$/D', $id)) throw new InvalidArgumentException('접속 세션을 확인해 주세요.');
            $db->prepare('DELETE FROM connections WHERE id = ?')->execute([$id]);
            return;
        }
        $ip = $input['ip'] ?? null;
        if (!is_string($ip) || !filter_var($ip, FILTER_VALIDATE_IP) || !is_bool($input['blocked'] ?? null)) {
            throw new InvalidArgumentException('IP와 접속 금지 여부를 확인해 주세요.');
        }
        if ($input['blocked']) {
            // A shared public IP may include this administrator and everyone in the office.
            if ($ip === connectionIp()) throw new InvalidArgumentException('현재 관리자 IP는 차단할 수 없습니다.');
            $db->prepare('INSERT OR REPLACE INTO blocked_ips VALUES (?, ?)')->execute([$ip, time()]);
            $db->prepare('DELETE FROM connections WHERE ip = ?')->execute([$ip]);
        } else {
            $db->prepare('DELETE FROM blocked_ips WHERE ip = ?')->execute([$ip]);
        }
    });
}
