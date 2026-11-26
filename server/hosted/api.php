<?php
/**
 * api.php: واجهة النمط المستضاف.
 * - HTTPS فقط، كل طلب موقّع HMAC مع ختم زمني وnonce (منع إعادة الإرسال).
 * - استعلامات مهيّأة (PDO) فقط، وقوائم سماح للجداول والأعمدة من schema.json.
 * - صلاحيات حسب الدور من permissions.json، وسجل تدقيق وسجل تغييرات لكل عملية.
 */
declare(strict_types=1);

const API_VERSION = '1.0.0';

$config = require __DIR__ . '/config.php';
$filesDir = __DIR__ . '/uploads';
$schema = json_decode(file_get_contents(__DIR__ . '/schema.json'), true);
$perms  = json_decode(file_get_contents(__DIR__ . '/permissions.json'), true);

header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-store');

class ApiError extends Exception {
    public string $apiCode;
    public int $httpStatus;
    public array $extra;
    public function __construct(string $code, string $message, int $status = 400, array $extra = []) {
        parent::__construct($message);
        $this->apiCode = $code; $this->httpStatus = $status; $this->extra = $extra;
    }
}

function respond(array $data, int $status = 200): void {
    http_response_code($status);
    echo json_encode($data, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function fail(ApiError $e): void {
    respond(['ok' => false, 'error' => array_merge(['code' => $e->apiCode, 'message' => $e->getMessage()], $e->extra)],
        $e->httpStatus);
}

function db(): PDO {
    global $config;
    static $pdo = null;
    static $inventorySchemaReady = false;
    if ($pdo === null) {
        $databaseFile = __DIR__ . '/database.php';
        if (is_file($databaseFile)) {
            $pdo = require $databaseFile;
            if (!$pdo instanceof PDO) throw new RuntimeException('database.php must return a PDO connection');
        } else {
            // Backward compatibility for an existing config.php during upgrade.
            $pdo = new PDO($config['db']['dsn'], $config['db']['user'] ?? null, $config['db']['pass'] ?? null, [
                PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
                PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
                PDO::ATTR_EMULATE_PREPARES => false,
            ]);
            if ($pdo->getAttribute(PDO::ATTR_DRIVER_NAME) === 'mysql') $pdo->exec("SET NAMES utf8mb4");
        }
    }
    if (!$inventorySchemaReady) {
        $drv = $pdo->getAttribute(PDO::ATTR_DRIVER_NAME);
        $version = $pdo->prepare('SELECT ' . ($drv === 'mysql' ? '`v`' : '"v"') . ' FROM '
            . ($drv === 'mysql' ? '`settings`' : '"settings"') . ' WHERE '
            . ($drv === 'mysql' ? '`k`' : '"k"') . ' = ?');
        $version->execute(['schema_version']);
        if ((int)$version->fetchColumn() < 4) {
            $additions = ['units' => ['quantity' => ['INT', '1']],
                'contracts' => ['unit_count' => ['INT', '1'], 'unit_numbers' => ['TEXT', "'[]'"]],
                'bookings' => ['unit_count' => ['INT', '1']], 'maintenance' => ['unit_count' => ['INT', '0']]];
            foreach ($additions as $table => $columns) {
                foreach ($columns as $column => [$type, $default]) {
                if ($drv === 'mysql') {
                    $check = $pdo->prepare('SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS '
                        . 'WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?');
                    $check->execute([$table, $column]);
                    $exists = (int)$check->fetchColumn() > 0;
                    $qt = '`' . $table . '`'; $qc = '`' . $column . '`';
                } else {
                    $qt = '"' . $table . '"'; $qc = '"' . $column . '"';
                    $exists = false;
                    foreach ($pdo->query('PRAGMA table_info(' . $qt . ')')->fetchAll() as $info) {
                        if (($info['name'] ?? '') === $column) { $exists = true; break; }
                    }
                }
                if (!$exists) $pdo->exec("ALTER TABLE {$qt} ADD COLUMN {$qc} {$type} NULL");
                $pdo->exec("UPDATE {$qt} SET {$qc} = {$default} WHERE {$qc} IS NULL");
                }
            }
            $pdo->prepare('UPDATE ' . ($drv === 'mysql' ? '`settings`' : '"settings"')
                . ' SET ' . ($drv === 'mysql' ? '`v`' : '"v"') . ' = ? WHERE '
                . ($drv === 'mysql' ? '`k`' : '"k"') . ' = ?')->execute(['4', 'schema_version']);
        }
        $inventorySchemaReady = true;
    }
    return $pdo;
}

function driver(): string { return db()->getAttribute(PDO::ATTR_DRIVER_NAME); }
function q(string $id): string { return driver() === 'mysql' ? "`$id`" : "\"$id\""; }
function now(): string { return date('Y-m-d H:i:s'); }

function tableDef(string $t): array {
    global $schema;
    if (!isset($schema['tables'][$t])) throw new ApiError('validation', "جدول غير معروف: $t");
    return $schema['tables'][$t];
}

function checkCol(array $def, string $t, string $col): void {
    if ($col !== 'id' && $col !== 'version' && !isset($def['cols'][$col]))
        throw new ApiError('validation', "عمود غير معروف: $t.$col");
}

function can(string $role, string $table, string $flag): bool {
    global $perms;
    return str_contains($perms[$role][$table] ?? '', $flag);
}

function need(string $role, string $table, string $flag): void {
    if (!can($role, $table, $flag)) throw new ApiError('permission', "غير مسموح ($flag) على $table", 403);
}

// ----------------------------------------------------------------- التحقق من الطلب
function verifyRequest(string $raw): string {
    global $config;
    if (($config['require_https'] ?? true)) {
        $https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off');
        $trustedProxies = $config['trusted_proxies'] ?? [];
        if (in_array($_SERVER['REMOTE_ADDR'] ?? '', $trustedProxies, true)
            && (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https')) $https = true;
        if (!$https) throw new ApiError('auth', 'HTTPS مطلوب', 400);
    }
    // New installs rely on TLS, per-user password verification and session
    // tokens. Keep optional HMAC support for older configured deployments.
    $signatureRequired = $config['require_client_signature'] ?? !empty($config['clients']);
    if (!$signatureRequired) return 'app';
    $cid = $_SERVER['HTTP_X_CLIENT_ID'] ?? '';
    $ts = $_SERVER['HTTP_X_TIMESTAMP'] ?? '';
    $nonce = $_SERVER['HTTP_X_NONCE'] ?? '';
    $sig = $_SERVER['HTTP_X_SIGNATURE'] ?? '';
    $secret = $config['clients'][$cid] ?? null;
    if (!$secret || $ts === '' || $nonce === '' || $sig === '') throw new ApiError('auth', 'طلب غير موقّع', 401);
    $calc = hash_hmac('sha256', $ts . "\n" . $nonce . "\n" . hash('sha256', $raw), $secret);
    if (!hash_equals($calc, $sig)) throw new ApiError('auth', 'توقيع غير صالح', 401);
    if (abs(time() - (int)$ts) > ($config['max_skew'] ?? 300)) throw new ApiError('auth', 'انتهت صلاحية الطلب', 401);
    $pdo = db();
    try {
        $pdo->prepare('INSERT INTO api_nonces (nonce, ts) VALUES (?, ?)')->execute([$cid . ':' . $nonce, (int)$ts]);
    } catch (PDOException $e) {
        throw new ApiError('auth', 'طلب مكرّر', 401);
    }
    if (random_int(1, 50) === 1) {
        $pdo->prepare('DELETE FROM api_nonces WHERE ts < ?')->execute([time() - 900]);
    }
    return $cid;
}

function rateLimit(string $bucket, int $max): void {
    $pdo = db();
    $win = intdiv(time(), 60);
    $key = $bucket . ':' . $win;
    $st = $pdo->prepare('UPDATE api_rate SET cnt = cnt + 1 WHERE k = ?');
    $st->execute([$key]);
    if ($st->rowCount() === 0) {
        try { $pdo->prepare('INSERT INTO api_rate (k, cnt, win) VALUES (?, 1, ?)')->execute([$key, $win]); }
        catch (PDOException $e) { $pdo->prepare('UPDATE api_rate SET cnt = cnt + 1 WHERE k = ?')->execute([$key]); }
        $cnt = 1;
    } else {
        $s2 = $pdo->prepare('SELECT cnt FROM api_rate WHERE k = ?'); $s2->execute([$key]);
        $cnt = (int)$s2->fetchColumn();
    }
    if ($cnt > $max) throw new ApiError('rate', 'طلبات كثيرة، حاول بعد قليل', 429);
    if (random_int(1, 100) === 1) $pdo->prepare('DELETE FROM api_rate WHERE win < ?')->execute([$win - 5]);
}

// ----------------------------------------------------------------- الجلسات
function loginUser(array $in): array {
    $pdo = db();
    $st = $pdo->prepare('SELECT * FROM ' . q('users') . ' WHERE ' . q('username') . ' = ?');
    $st->execute([(string)($in['username'] ?? '')]);
    $u = $st->fetch();
    $pass = (string)($in['password'] ?? '');
    if (!$u || !(int)$u['active']) {
        password_verify($pass, '$2y$10$abcdefghijklmnopqrstuuAbCdEfGhIjKlMnOpQrStUvWxYzAbCdE');
        throw new ApiError('auth', 'بيانات الدخول غير صحيحة', 401);
    }
    if (!empty($u['locked_until']) && strtotime($u['locked_until']) > time())
        throw new ApiError('locked', 'الحساب مقفل مؤقتاً', 403, ['until' => $u['locked_until']]);
    if (!password_verify($pass, (string)$u['password_hash'])) {
        $failed = (int)$u['failed_attempts'] + 1;
        if ($failed >= 5) {
            $pdo->prepare('UPDATE ' . q('users') . ' SET failed_attempts = 0, locked_until = ?, version = version + 1 WHERE id = ?')
                ->execute([date('Y-m-d H:i:s', time() + 900), $u['id']]);
        } else {
            $pdo->prepare('UPDATE ' . q('users') . ' SET failed_attempts = ?, version = version + 1 WHERE id = ?')
                ->execute([$failed, $u['id']]);
        }
        throw new ApiError('auth', 'بيانات الدخول غير صحيحة', 401, ['remaining' => max(0, 5 - $failed)]);
    }
    if ((int)$u['failed_attempts'] > 0 || !empty($u['locked_until'])) {
        $pdo->prepare('UPDATE ' . q('users') . ' SET failed_attempts = 0, locked_until = NULL WHERE id = ?')->execute([$u['id']]);
    }
    $token = bin2hex(random_bytes(32));
    $pdo->prepare('INSERT INTO api_sessions (token_hash, user_id, expires) VALUES (?, ?, ?)')
        ->execute([hash('sha256', $token), $u['id'], time() + 12 * 3600]);
    $pdo->prepare('DELETE FROM api_sessions WHERE expires < ?')->execute([time()]);
    return ['token' => $token, 'user' => [
        'id' => (int)$u['id'], 'username' => $u['username'], 'full_name' => $u['full_name'],
        'role' => $u['role'], 'branch_id' => $u['branch_id'] !== null ? (int)$u['branch_id'] : null,
        'language' => $u['language']]];
}

function sessionUser(): array {
    $tok = $_SERVER['HTTP_X_TOKEN'] ?? '';
    if ($tok === '') throw new ApiError('auth', 'يلزم تسجيل الدخول', 401);
    $st = db()->prepare('SELECT s.user_id, s.expires, u.role, u.active, u.branch_id FROM api_sessions s '
        . 'JOIN ' . q('users') . ' u ON u.id = s.user_id WHERE s.token_hash = ?');
    $st->execute([hash('sha256', $tok)]);
    $r = $st->fetch();
    if (!$r || (int)$r['expires'] < time() || !(int)$r['active']) throw new ApiError('auth', 'انتهت الجلسة', 401);
    return ['id' => (int)$r['user_id'], 'role' => $r['role'], 'branch_id' => $r['branch_id']];
}

// ----------------------------------------------------------------- مساعدات البيانات
function toDb(array $def, string $col, $v) {
    if ($v === null) return null;
    $t = $def['cols'][$col] ?? 'str';
    switch ($t) {
        case 'bool': return $v ? 1 : 0;
        case 'int': return (int)$v;
        case 'real': return (float)$v;
        case 'money': case 'rate':
            if (!is_numeric((string)$v)) throw new ApiError('validation', "قيمة رقمية غير صالحة: $col");
            return (string)$v;
        default: return is_scalar($v) ? (string)$v : json_encode($v);
    }
}

function buildWhere(array $def, string $table, $where): array {
    if (empty($where)) return ['', []];
    $conds = [];
    $isList = array_is_list($where);
    foreach ($where as $k => $item) {
        $conds[] = $isList ? (count($item) === 2 ? [$item[0], '=', $item[1]] : $item) : [$k, '=', $item];
    }
    $map = ['=' => '=', '!=' => '<>', '<' => '<', '<=' => '<=', '>' => '>', '>=' => '>='];
    $parts = []; $params = [];
    foreach ($conds as [$col, $op, $val]) {
        checkCol($def, $table, (string)$col);
        $c = q((string)$col);
        $conv = fn($x) => ($col === 'id' || $col === 'version') ? (int)$x : toDb($def, (string)$col, $x);
        if ($op === 'isnull' || $op === 'notnull' || ($val === null && in_array($op, ['=', '!='], true))) {
            $parts[] = "$c IS " . (in_array($op, ['notnull', '!='], true) ? 'NOT ' : '') . 'NULL';
        } elseif (isset($map[$op])) {
            $parts[] = "$c {$map[$op]} ?"; $params[] = $conv($val);
        } elseif ($op === 'like') {
            $parts[] = "$c LIKE ?"; $params[] = (string)$val;
        } elseif ($op === 'in') {
            if (!is_array($val) || !$val) { $parts[] = '1 = 0'; continue; }
            $parts[] = "$c IN (" . implode(',', array_fill(0, count($val), '?')) . ')';
            foreach ($val as $x) $params[] = $conv($x);
        } else {
            throw new ApiError('validation', "عملية مقارنة غير مدعومة: $op");
        }
    }
    return [' WHERE ' . implode(' AND ', $parts), $params];
}

function buildOrder(array $def, string $table, ?string $order): string {
    if (!$order) return ' ORDER BY ' . q('id');
    $bits = [];
    foreach (explode(',', $order) as $p) {
        $tok = preg_split('/\s+/', trim($p));
        $d = strtolower($tok[1] ?? 'asc');
        if (!in_array($d, ['asc', 'desc'], true)) throw new ApiError('validation', 'اتجاه ترتيب غير صالح');
        checkCol($def, $table, $tok[0]);
        $bits[] = q($tok[0]) . ' ' . strtoupper($d);
    }
    return ' ORDER BY ' . implode(', ', $bits);
}

function selectRows(string $table, $where, ?string $order, $limit, $offset): array {
    $def = tableDef($table);
    $cols = implode(', ', array_map('q', array_merge(['id'], array_keys($def['cols']))));
    [$w, $params] = buildWhere($def, $table, $where);
    $sql = "SELECT $cols FROM " . q($table) . $w . buildOrder($def, $table, $order);
    if ($limit !== null) { $sql .= ' LIMIT ' . (int)$limit . ' OFFSET ' . (int)($offset ?? 0); }
    elseif ($offset) { $sql .= ' LIMIT 18446744073709551615 OFFSET ' . (int)$offset; }
    $st = db()->prepare($sql);
    $st->execute($params);
    $rows = $st->fetchAll();
    if ($table === 'users') foreach ($rows as &$r) unset($r['password_hash']);
    return $rows;
}

function getRow(string $table, int $id): ?array {
    $def = tableDef($table);
    $cols = implode(', ', array_map('q', array_merge(['id'], array_keys($def['cols']))));
    $st = db()->prepare("SELECT $cols FROM " . q($table) . ' WHERE ' . q('id') . ' = ?');
    $st->execute([$id]);
    $r = $st->fetch();
    return $r ?: null;
}

function logChange(array $def, string $table, int $rid, string $op, ?array $before, ?array $after, array $user): void {
    if (!$def['tracked']) return;
    $ts = now();
    $pdo = db();
    $pdo->prepare('INSERT INTO ' . q('change_log') . ' (ts, table_name, record_id, op, user_id, branch_id) VALUES (?,?,?,?,?,?)')
        ->execute([$ts, $table, $rid, $op, $user['id'], $user['branch_id']]);
    $strip = function (?array $r) { if ($r && isset($r['password_hash'])) $r['password_hash'] = '***'; return $r; };
    $pdo->prepare('INSERT INTO ' . q('audit_log') . ' (ts, user_id, action, table_name, record_id, before_json, after_json) VALUES (?,?,?,?,?,?,?)')
        ->execute([$ts, $user['id'], $op, $table, $rid,
            $before ? json_encode($strip($before), JSON_UNESCAPED_UNICODE) : null,
            $after ? json_encode($strip($after), JSON_UNESCAPED_UNICODE) : null]);
}

function resolveRefs($v, array $results) {
    if (is_string($v) && str_starts_with($v, '$ref:')) return $results[(int)substr($v, 5)];
    if (is_array($v)) { foreach ($v as $k => $x) $v[$k] = resolveRefs($x, $results); }
    return $v;
}

function prepareData(array $def, string $table, array $data, bool $insert, string $role): array {
    // كلمة مرور المستخدم تُشفَّر في الخادم ولا يُقبل password_hash من العميل
    if ($table === 'users') {
        unset($data['password_hash'], $data['failed_attempts'], $data['locked_until']);
        if (isset($data['password'])) {
            if (strlen((string)$data['password']) < 4) throw new ApiError('validation', 'كلمة المرور أقصر من 4 أحرف');
            $algo = defined('PASSWORD_ARGON2ID') ? PASSWORD_ARGON2ID : PASSWORD_BCRYPT;
            $data['password_hash'] = password_hash((string)$data['password'], $algo);
            unset($data['password']);
        }
    }
    $out = [];
    foreach ($data as $k => $v) {
        if ($k === 'id' || $k === 'version') continue;
        if (!isset($def['cols'][$k])) throw new ApiError('validation', "عمود غير معروف: $table.$k");
        $out[$k] = toDb($def, $k, $v);
    }
    if ($insert) {
        foreach (['version'] as $c) if (isset($def['cols'][$c])) $out[$c] = 1;
    }
    return $out;
}

function runOp(array $op, array &$results, array $user) {
    $pdo = db();
    $kind = $op['op'] ?? '';
    if ($kind === 'next_number') {
        $seq = (string)$op['seq']; $prefix = (string)($op['prefix'] ?? ''); $width = (int)($op['width'] ?? 4);
        $up = $pdo->prepare('UPDATE ' . q('sequences') . ' SET ' . q('value') . ' = ' . q('value') . ' + 1 WHERE ' . q('name') . ' = ?');
        $up->execute([$seq]);
        if ($up->rowCount() === 0) {
            $pdo->prepare('INSERT INTO ' . q('sequences') . ' (' . q('name') . ', ' . q('value') . ') VALUES (?, 1)')->execute([$seq]);
        }
        $s = $pdo->prepare('SELECT ' . q('value') . ' FROM ' . q('sequences') . ' WHERE ' . q('name') . ' = ?');
        $s->execute([$seq]);
        return $prefix . str_pad((string)(int)$s->fetchColumn(), $width, '0', STR_PAD_LEFT);
    }
    $table = (string)($op['table'] ?? '');
    $def = tableDef($table);
    if (in_array($table, ['change_log', 'audit_log'], true)) throw new ApiError('permission', 'جدول للقراءة فقط', 403);
    $role = $user['role'];

    if ($kind === 'insert') {
        need($role, $table, 'c');
        $data = resolveRefs($op['data'] ?? [], $results);
        if ($table === 'vouchers' && !can($role, 'vouchers', 'a')) {
            // من لا يملك صلاحية الاعتماد: الصرف يبقى بانتظار الاعتماد، ولا يضع approved_by
            if (($data['kind'] ?? '') !== 'receipt' && ($data['kind'] ?? '') !== 'deposit_in') $data['status'] = 'pending';
            unset($data['approved_by']);
        }
        $row = prepareData($def, $table, $data, true, $role);
        $cols = array_keys($row);
        $sql = 'INSERT INTO ' . q($table) . ' (' . implode(', ', array_map('q', $cols)) . ') VALUES ('
            . implode(', ', array_fill(0, count($cols), '?')) . ')';
        $pdo->prepare($sql)->execute(array_values($row));
        $id = (int)$pdo->lastInsertId();
        logChange($def, $table, $id, 'insert', null, getRow($table, $id), $user);
        return $id;
    }
    if ($kind === 'update') {
        need($role, $table, 'u');
        $id = (int)resolveRefs($op['id'], $results);
        $before = getRow($table, $id);
        if (!$before) throw new ApiError('not_found', "$table#$id", 404);
        $exp = $op['expected_version'] ?? null;
        if ($def['tracked'] && $exp !== null && (int)$before['version'] !== (int)$exp)
            throw new ApiError('conflict', "$table#$id", 409, ['current' => (int)$before['version']]);
        $data = resolveRefs($op['data'] ?? [], $results);
        if ($table === 'vouchers' && isset($data['status']) && $data['status'] === 'approved' && !can($role, 'vouchers', 'a'))
            throw new ApiError('permission', 'الاعتماد للمحاسب أو المدير', 403);
        $row = prepareData($def, $table, $data, false, $role);
        if (!$row) return (int)($before['version'] ?? 0);
        $sets = array_map(fn($c) => q($c) . ' = ?', array_keys($row));
        $params = array_values($row);
        if ($def['tracked']) $sets[] = q('version') . ' = ' . q('version') . ' + 1';
        $sql = 'UPDATE ' . q($table) . ' SET ' . implode(', ', $sets) . ' WHERE ' . q('id') . ' = ?';
        $params[] = $id;
        if ($def['tracked']) { $sql .= ' AND ' . q('version') . ' = ?'; $params[] = (int)$before['version']; }
        $st = $pdo->prepare($sql); $st->execute($params);
        if ($def['tracked'] && $st->rowCount() === 0) throw new ApiError('conflict', "$table#$id", 409);
        $after = getRow($table, $id);
        logChange($def, $table, $id, 'update', $before, $after, $user);
        return $def['tracked'] ? (int)$after['version'] : 0;
    }
    if ($kind === 'delete') {
        need($role, $table, 'd');
        $id = (int)resolveRefs($op['id'], $results);
        $before = getRow($table, $id);
        if (!$before) throw new ApiError('not_found', "$table#$id", 404);
        $pdo->prepare('DELETE FROM ' . q($table) . ' WHERE ' . q('id') . ' = ?')->execute([$id]);
        logChange($def, $table, $id, 'delete', $before, null, $user);
        return true;
    }
    throw new ApiError('validation', "عملية غير معروفة: $kind");
}

function subscriptionCheck(): void {
    $st = db()->prepare('SELECT ' . q('v') . ' FROM ' . q('settings') . ' WHERE ' . q('k') . ' = ?');
    $st->execute(['subscription_until']);
    $v = $st->fetchColumn();
    if ($v && $v < date('Y-m-d')) throw new ApiError('subscription', 'انتهى الاشتراك. جدّد الاشتراك لمتابعة العمل.', 402);
}

// ----------------------------------------------------------------- الدخول إلى النظام
try {
    if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') throw new ApiError('validation', 'POST فقط', 405);
    if (is_file(__DIR__ . '/install.php') && !is_file(__DIR__ . '/install.lock') && empty($config['allow_without_lock']))
        throw new ApiError('validation', 'شغّل install.php أولاً ثم احذفه', 503);
    $raw = file_get_contents('php://input', false, null, 0, ($config['max_body'] ?? 16 * 1024 * 1024) + 1);
    if (strlen($raw) > ($config['max_body'] ?? 16 * 1024 * 1024)) throw new ApiError('validation', 'الطلب كبير', 413);
    $cid = verifyRequest($raw);
    $in = json_decode($raw, true);
    if (!is_array($in)) throw new ApiError('validation', 'JSON غير صالح');
    $action = (string)($in['action'] ?? '');
    $ip = $_SERVER['REMOTE_ADDR'] ?? '0';
    rateLimit(($action === 'login' ? 'login:' : 'api:') . $cid . ':' . $ip,
        $action === 'login' ? ($config['rate']['login_per_minute'] ?? 10) : ($config['rate']['per_minute'] ?? 600));

    if ($action === 'ping') respond(['ok' => true, 'version' => API_VERSION, 'time' => time()]);
    if ($action === 'login') respond(['ok' => true] + loginUser($in));

    $user = sessionUser();
    $role = $user['role'];
    subscriptionCheck();

    switch ($action) {
        case 'logout':
            db()->prepare('DELETE FROM api_sessions WHERE token_hash = ?')->execute([hash('sha256', $_SERVER['HTTP_X_TOKEN'])]);
            respond(['ok' => true]);
        case 'select':
            $t = (string)($in['table'] ?? ''); tableDef($t); need($role, $t, 'r');
            respond(['ok' => true, 'rows' => selectRows($t, $in['where'] ?? null, $in['order'] ?? null,
                $in['limit'] ?? null, $in['offset'] ?? 0)]);
        case 'count':
            $t = (string)($in['table'] ?? ''); $def = tableDef($t); need($role, $t, 'r');
            [$w, $p] = buildWhere($def, $t, $in['where'] ?? null);
            $st = db()->prepare('SELECT COUNT(*) FROM ' . q($t) . $w); $st->execute($p);
            respond(['ok' => true, 'count' => (int)$st->fetchColumn()]);
        case 'changes':
            need($role, 'change_log', 'r');
            respond(['ok' => true, 'rows' => selectRows('change_log', [['id', '>', (int)($in['since'] ?? 0)]], 'id',
                min(1000, (int)($in['limit'] ?? 500)), 0)]);
        case 'batch':
            $ops = $in['ops'] ?? [];
            if (!is_array($ops) || count($ops) > 500) throw new ApiError('validation', 'دفعة غير صالحة');
            $pdo = db();
            $sqlite = driver() === 'sqlite';
            $sqlite ? $pdo->exec('BEGIN IMMEDIATE') : $pdo->beginTransaction();
            try {
                $results = [];
                foreach ($ops as $op) $results[] = runOp($op, $results, $user);
                $sqlite ? $pdo->exec('COMMIT') : $pdo->commit();
            } catch (Throwable $e) {
                if ($sqlite) { try { $pdo->exec('ROLLBACK'); } catch (Throwable $x) {} }
                elseif ($pdo->inTransaction()) $pdo->rollBack();
                throw $e;
            }
            respond(['ok' => true, 'results' => $results]);
        case 'upload':
            need($role, 'attachments', 'c');
            $bin = base64_decode((string)($in['data'] ?? ''), true);
            if ($bin === false || strlen($bin) > ($config['max_file'] ?? 10 * 1024 * 1024)) throw new ApiError('validation', 'ملف غير صالح');
            $hash = hash('sha256', $bin);
            $safe = preg_replace('/[^A-Za-z0-9._-]/', '', basename((string)($in['filename'] ?? 'file'))) ?: 'file';
            $rel = substr($hash, 0, 2) . '/' . substr($hash, 0, 16) . '_' . $safe;
            $full = $filesDir . '/' . $rel;
            if (!is_dir(dirname($full))) mkdir(dirname($full), 0750, true);
            if (file_put_contents($full, $bin, LOCK_EX) !== strlen($bin))
                throw new ApiError('server', 'تعذر حفظ الملف', 500);
            respond(['ok' => true, 'path' => $rel, 'sha256' => $hash]);
        case 'download':
            need($role, 'attachments', 'r');
            $base = realpath($filesDir);
            $full = realpath($filesDir . '/' . (string)($in['path'] ?? ''));
            if (!$base || !$full || !str_starts_with($full, $base . DIRECTORY_SEPARATOR) || !is_file($full))
                throw new ApiError('not_found', 'الملف غير موجود', 404);
            respond(['ok' => true, 'data' => base64_encode(file_get_contents($full))]);
        default:
            throw new ApiError('validation', "إجراء غير معروف: $action");
    }
} catch (ApiError $e) {
    fail($e);
} catch (Throwable $e) {
    error_log('[api] ' . $e->getMessage());
    respond(['ok' => false, 'error' => ['code' => 'server', 'message' => 'خطأ في الخادم']], 500);
}
