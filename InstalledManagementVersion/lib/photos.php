<?php
declare(strict_types=1);

function initializePhotos(PDO $db): void
{
    $db->exec('PRAGMA foreign_keys = ON');
    $db->exec('CREATE TABLE IF NOT EXISTS record_photos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        record_id INTEGER NOT NULL REFERENCES records(id) ON DELETE CASCADE,
        position INTEGER NOT NULL, mime TEXT NOT NULL, image BLOB NOT NULL, thumb BLOB NOT NULL
    )');
    $db->exec('CREATE INDEX IF NOT EXISTS photos_by_record ON record_photos(record_id, position)');
}

function photoIds(array &$record): array
{
    $ids = [];
    foreach (array_filter(explode(',', $record['photo_ids'] ?? '')) as $entry) {
        [$position, $id] = explode(':', $entry);
        $ids[(int)$position] = (int)$id;
    }
    unset($record['photo_ids']);
    ksort($ids);
    return array_values($ids);
}

function servePhoto(PDO $db): void
{
    $thumb = isset($_GET['thumb']);
    $query = $db->prepare('SELECT mime, ' . ($thumb ? 'thumb' : 'image') . ' AS bytes FROM record_photos WHERE id = ?');
    $query->execute([(int)($_GET['id'] ?? 0)]);
    $row = $query->fetch();
    if (!$row) respond(404, ['error' => '사진을 찾을 수 없습니다.']);
    $mime = $thumb ? 'image/jpeg' : $row['mime'];
    header('Content-Type: ' . $mime);
    header("Content-Security-Policy: default-src 'none'; sandbox");
    if (isset($_GET['download'])) {
        header('Content-Disposition: attachment; filename="installation-' . (int)$_GET['id'] . ($mime === 'image/png' ? '.png' : '.jpg') . '"');
    }
    echo $row['bytes'];
    exit;
}

function decodePhoto($data, bool $thumb): array
{
    if (is_string($data) && strlen($data) <= ($thumb ? 40000 : 680000)) {
        $bytes = base64_decode($data, true);
        $info = $bytes ? @getimagesizefromstring($bytes) : false;
        if ($info && max($info[0], $info[1]) <= ($thumb ? 200 : 2560)
            && ($info[2] === IMAGETYPE_JPEG || (!$thumb && $info[2] === IMAGETYPE_PNG))) {
            return [$bytes, $info['mime']];
        }
    }
    respond(422, ['error' => 'JPEG 또는 PNG 사진을 확인해 주세요.']);
}

function savePhotos(PDO $db, int $recordId, array $input, array &$changes = []): void
{
    if (!array_key_exists('photos', $input)) return;
    $photos = $input['photos'];
    if (!is_array($photos) || !isListArray($photos) || count($photos) > 10) {
        respond(422, ['error' => '사진은 최대 10장까지 등록할 수 있습니다.']);
    }
    $query = $db->prepare('SELECT id FROM record_photos WHERE record_id = ? ORDER BY position');
    $query->execute([$recordId]);
    $old = array_map('intval', $query->fetchAll(PDO::FETCH_COLUMN));
    if ($old === $photos) return;
    $remaining = array_flip($old);
    $insert = $db->prepare('INSERT INTO record_photos(record_id,position,mime,image,thumb) VALUES(?,?,?,?,?)');
    foreach ($photos as $position => $photo) {
        if (is_int($photo) && isset($remaining[$photo])) {
            unset($remaining[$photo]);
            $db->prepare('UPDATE record_photos SET position = ? WHERE id = ?')->execute([$position, $photo]);
        } elseif (is_array($photo)) {
            [$image, $mime] = decodePhoto($photo['image'] ?? null, false);
            [$thumb] = decodePhoto($photo['thumb'] ?? null, true);
            $insert->bindValue(1, $recordId);
            $insert->bindValue(2, $position);
            $insert->bindValue(3, $mime);
            $insert->bindValue(4, $image, PDO::PARAM_LOB);
            $insert->bindValue(5, $thumb, PDO::PARAM_LOB);
            $insert->execute();
        } else {
            respond(422, ['error' => '등록된 사진을 다시 확인해 주세요.']);
        }
    }
    $delete = $db->prepare('DELETE FROM record_photos WHERE id = ?');
    foreach ($remaining as $id => $_) $delete->execute([$id]);
    $changes['사진'] = ['before' => count($old) . '장', 'after' => count($photos) . '장'];
}
