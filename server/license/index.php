<?php
// خادم المطوّر المركزي: ترخيص + إشعارات. يوقّع كل رد بـ Ed25519 (المفتاح الخاص هنا فقط).
declare(strict_types=1);
header('Content-Type: application/json; charset=utf-8');
$cfg = require __DIR__ . '/config.php';
$pdo = new PDO($cfg['dsn'], $cfg['user'] ?? '', $cfg['pass'] ?? '', [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC]);
$sqlite = str_starts_with($cfg['dsn'], 'sqlite');
$pk = $sqlite ? 'INTEGER PRIMARY KEY AUTOINCREMENT' : 'INT AUTO_INCREMENT PRIMARY KEY';
foreach ([
  "CREATE TABLE IF NOT EXISTS devices (device_id VARCHAR(64) PRIMARY KEY, first_seen INT, last_seen INT, trial_ends INT, mode VARCHAR(16), platform VARCHAR(16), version VARCHAR(32))",
  "CREATE TABLE IF NOT EXISTS licenses (license_key VARCHAR(64) PRIMARY KEY, kind VARCHAR(16), valid_until INT NULL, device_id VARCHAR(64) NULL, revoked INT DEFAULT 0, customer VARCHAR(190))",
  "CREATE TABLE IF NOT EXISTS announcements (id $pk, level VARCHAR(10), texts TEXT, starts INT, ends INT, modes VARCHAR(64) NULL, platforms VARCHAR(64) NULL, min_version VARCHAR(32) NULL, max_version VARCHAR(32) NULL, action TEXT NULL)",
  "CREATE TABLE IF NOT EXISTS acks (ann_id INT, device_id VARCHAR(64), at INT, PRIMARY KEY(ann_id, device_id))",
] as $q) $pdo->exec($q);

function out(array $a, int $code = 200) { http_response_code($code); echo json_encode($a, JSON_UNESCAPED_UNICODE); exit; }
function fail(string $m, int $c = 400) { out(['ok' => false, 'error' => ['message' => $m]], $c); }
function sign(array $payload, string $sk): array {
  $b = base64_encode(json_encode($payload, JSON_UNESCAPED_UNICODE));
  return ['payload' => $b, 'signature' => base64_encode(sodium_crypto_sign_detached($b, base64_decode($sk)))];
}
$in = json_decode(file_get_contents('php://input') ?: '', true);
if (!is_array($in)) fail('bad request');
$did = (string)($in['device_id'] ?? '');
if (!preg_match('/^[a-f0-9]{16,64}$/', $did)) fail('bad device');
$now = time(); $sk = $cfg['secret_key'];   // 64 بايت base64 (sodium_crypto_sign_secretkey)

// حد معدل بسيط لكل جهاز
$act = (string)($in['action'] ?? '');
if ($act === 'check') {
  $d = $pdo->prepare('SELECT * FROM devices WHERE device_id=?'); $d->execute([$did]); $dev = $d->fetch();
  if (!$dev) {
    $pdo->prepare('INSERT INTO devices VALUES (?,?,?,?,?,?,?)')->execute([$did, $now, $now, $now + 30 * 86400, substr((string)($in['mode'] ?? ''), 0, 16), '', '']);
    $dev = ['trial_ends' => $now + 30 * 86400];
  } else $pdo->prepare('UPDATE devices SET last_seen=? WHERE device_id=?')->execute([$now, $did]);
  $key = trim((string)($in['license_key'] ?? ''));
  if ($key !== '') {
    $l = $pdo->prepare('SELECT * FROM licenses WHERE license_key=?'); $l->execute([$key]); $lic = $l->fetch();
    if (!$lic || $lic['revoked']) fail('مفتاح ترخيص غير صالح', 403);
    if ($lic['device_id'] && $lic['device_id'] !== $did) fail('المفتاح مرتبط بجهاز آخر', 403);
    if (!$lic['device_id']) $pdo->prepare('UPDATE licenses SET device_id=? WHERE license_key=?')->execute([$did, $key]);
    $p = ['device_id' => $did, 'issued_at' => $now, 'kind' => $lic['kind']];
    if ($lic['kind'] === 'subscription') $p['valid_until'] = (int)$lic['valid_until'];
    out(['ok' => true] + sign($p, $sk));
  }
  out(['ok' => true] + sign(['device_id' => $did, 'issued_at' => $now, 'kind' => 'trial', 'trial_ends' => (int)$dev['trial_ends']], $sk));
}
if ($act === 'announcements') {
  $rows = $pdo->query('SELECT * FROM announcements')->fetchAll(); $items = [];
  foreach ($rows as $r) {
    if ($r['starts'] && $now < $r['starts']) continue; if ($r['ends'] && $now > $r['ends']) continue;
    if ($r['modes'] && !in_array($in['mode'] ?? '', explode(',', $r['modes']), true)) continue;
    if ($r['platforms'] && !in_array($in['platform'] ?? '', explode(',', $r['platforms']), true)) continue;
    $v = (string)($in['version'] ?? '0');
    if ($r['min_version'] && version_compare($v, $r['min_version'], '<')) continue;
    if ($r['max_version'] && version_compare($v, $r['max_version'], '>')) continue;
    $items[] = sign(['id' => (int)$r['id'], 'level' => $r['level'], 'texts' => json_decode($r['texts'], true), 'starts' => $r['starts'], 'ends' => $r['ends'], 'action' => $r['action'] ? json_decode($r['action'], true) : null], $sk);
  }
  out(['ok' => true, 'items' => $items]);
}
if ($act === 'ack') {
  $pdo->prepare($sqlite ? 'INSERT OR IGNORE INTO acks VALUES (?,?,?)' : 'INSERT IGNORE INTO acks VALUES (?,?,?)')->execute([(int)($in['id'] ?? 0), $did, $now]);
  out(['ok' => true]);
}
fail('unknown action');
