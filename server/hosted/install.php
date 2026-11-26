<?php
/**
 * مثبّت الاستضافة (يُشغَّل مرة واحدة): ينشئ الجداول وحساب المدير.
 * 1) عدّل config.php  2) افتح install.php?token=رمز_التثبيت  3) املأ بيانات المدير  4) احذف هذا الملف.
 */
declare(strict_types=1);

$config = require __DIR__ . '/config.php';
$filesDir = __DIR__ . '/uploads';
header('Content-Type: text/html; charset=utf-8');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header('Cache-Control: no-store');

function out(string $msg, bool $ok = true): void {
    echo '<!doctype html><meta charset="utf-8"><body dir="rtl" style="font-family:sans-serif;max-width:520px;margin:40px auto">'
        . '<h2>' . ($ok ? '✔' : '✖') . ' ' . htmlspecialchars($msg) . '</h2></body>';
    exit;
}

if (is_file(__DIR__ . '/install.lock')) out('تم التثبيت سابقاً. احذف install.php من الاستضافة.', false);
$https = (!empty($_SERVER['HTTPS']) && $_SERVER['HTTPS'] !== 'off');
$trustedProxies = $config['trusted_proxies'] ?? [];
if (in_array($_SERVER['REMOTE_ADDR'] ?? '', $trustedProxies, true)
    && (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') === 'https')) $https = true;
if (($config['require_https'] ?? true) && !$https) out('استخدم HTTPS لفتح صفحة التثبيت.', false);
$token = $_GET['token'] ?? '';
if (!hash_equals((string)($config['install_token'] ?? ''), (string)$token) || $token === '' || str_starts_with($token, 'CHANGE_ME'))
    out('رمز التثبيت غير صحيح', false);

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') {
    echo '<!doctype html><meta charset="utf-8"><body dir="rtl" style="font-family:sans-serif;max-width:520px;margin:40px auto">'
        . '<h2>إعداد قاعدة البيانات والمستخدم الأول</h2><form method="post">'
        . '<p>تأكد من إعداد config.php وربط قاعدة MySQL أولاً.</p>'
        . '<p><label>اسم مستخدم المدير<br><input name="username" required style="width:100%;padding:8px"></label></p>'
        . '<p><label>كلمة المرور (4 أحرف فأكثر)<br><input name="password" type="password" minlength="4" required style="width:100%;padding:8px"></label></p>'
        . '<p><label>اسم المنشأة<br><input name="company" maxlength="190" style="width:100%;padding:8px"></label></p>'
        . '<p><button style="padding:10px 24px">تثبيت</button></p></form></body>';
    exit;
}

$user = trim((string)($_POST['username'] ?? ''));
$pass = (string)($_POST['password'] ?? '');
if ($user === '' || strlen($user) > 190 || strlen($pass) < 4) out('بيانات المدير غير صالحة', false);
$company = trim((string)($_POST['company'] ?? ''));

try {
    $databaseFile = __DIR__ . '/database.php';
    if (is_file($databaseFile)) {
        $pdo = require $databaseFile;
        if (!$pdo instanceof PDO) throw new RuntimeException('database.php must return a PDO connection');
    } else {
        // Backward compatibility for an existing config.php during upgrade.
        $pdo = new PDO($config['db']['dsn'], $config['db']['user'] ?? null, $config['db']['pass'] ?? null,
            [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
    }
    $drv = $pdo->getAttribute(PDO::ATTR_DRIVER_NAME);
    if (!in_array($drv, ['mysql', 'sqlite'], true)) throw new RuntimeException('يجب استخدام MySQL أو SQLite');
    $file = __DIR__ . '/schema.' . ($drv === 'mysql' ? 'mysql' : 'sqlite') . '.sql';
    foreach (preg_split('/;\s*\n--\n/', file_get_contents($file)) as $stmt) {
        $stmt = trim($stmt, " \n;");
        if ($stmt !== '') $pdo->exec($stmt);
    }
    $sys = $drv === 'mysql' ? [
        'CREATE TABLE IF NOT EXISTS api_nonces (nonce VARCHAR(100) PRIMARY KEY, ts INT NOT NULL) ENGINE=InnoDB',
        'CREATE TABLE IF NOT EXISTS api_sessions (token_hash CHAR(64) PRIMARY KEY, user_id INT NOT NULL, expires INT NOT NULL) ENGINE=InnoDB',
        'CREATE TABLE IF NOT EXISTS api_rate (k VARCHAR(190) PRIMARY KEY, cnt INT NOT NULL, win INT NOT NULL) ENGINE=InnoDB',
    ] : [
        'CREATE TABLE IF NOT EXISTS api_nonces (nonce TEXT PRIMARY KEY, ts INTEGER NOT NULL)',
        'CREATE TABLE IF NOT EXISTS api_sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires INTEGER NOT NULL)',
        'CREATE TABLE IF NOT EXISTS api_rate (k TEXT PRIMARY KEY, cnt INTEGER NOT NULL, win INTEGER NOT NULL)',
    ];
    foreach ($sys as $s) $pdo->exec($s);
    $q = fn(string $i) => $drv === 'mysql' ? "`$i`" : "\"$i\"";
    $algo = defined('PASSWORD_ARGON2ID') ? PASSWORD_ARGON2ID : PASSWORD_BCRYPT;
    $userRow = $pdo->query('SELECT ' . $q('id') . ' FROM ' . $q('users') . ' ORDER BY ' . $q('id') . ' LIMIT 1')->fetchColumn();
    $passwordHash = password_hash($pass, $algo);
    if ($userRow === false) {
        $pdo->prepare('INSERT INTO ' . $q('users') . ' (' . implode(',', array_map($q, ['username','password_hash','full_name','role','active','failed_attempts','version'])) . ') VALUES (?,?,?,?,?,?,?)')
            ->execute([$user, $passwordHash, $user, 'admin', 1, 0, 1]);
    } else {
        $pdo->prepare('UPDATE ' . $q('users') . ' SET ' . $q('username') . '=?, ' . $q('password_hash') . '=?, ' . $q('full_name') . '=?, ' . $q('role') . "='admin', " . $q('active') . '=1, ' . $q('failed_attempts') . '=0, ' . $q('locked_until') . '=NULL, ' . $q('version') . '=' . $q('version') . '+1 WHERE ' . $q('id') . '=?')
            ->execute([$user, $passwordHash, $user, $userRow]);
    }
    $insertMissing = function (string $table, array $data, string $key) use ($pdo, $q): void {
        $check = $pdo->prepare('SELECT ' . $q('id') . ' FROM ' . $q($table) . ' WHERE ' . $q($key) . '=? LIMIT 1');
        $check->execute([$data[$key]]);
        if ($check->fetchColumn() !== false) return;
        $data['version'] = 1;
        $cols = array_keys($data);
        $pdo->prepare('INSERT INTO ' . $q($table) . ' (' . implode(',', array_map($q, $cols)) . ') VALUES (' . implode(',', array_fill(0, count($cols), '?')) . ')')
            ->execute(array_values($data));
    };
    foreach ([['code'=>'IQD','name'=>'دينار عراقي','symbol'=>'د.ع','rate'=>1,'decimals'=>0,'is_main'=>1,'is_preferred'=>1,'active'=>1], ['code'=>'USD','name'=>'دولار أمريكي','symbol'=>'$','rate'=>1480,'decimals'=>2,'is_main'=>0,'is_preferred'=>0,'active'=>1]] as $row)
        $insertMissing('currencies', $row, 'code');
    $insertMissing('taxes', ['name'=>'ضريبة الإيجار','pct'=>0,'active'=>1], 'name');
    foreach (['شقة','محل','قاعة','مكتب','شقة مفروشة'] as $value) $insertMissing('unit_types', ['name'=>$value], 'name');
    foreach (['الأرضي','الأول','الثاني','الثالث'] as $value) $insertMissing('floors', ['name'=>$value], 'name');
    foreach ([['كهرباء','expense'],['ماء','expense'],['صيانة','expense'],['رواتب','expense'],['خدمات','expense'],['سحوبات الملاك','owner']] as $row)
        $insertMissing('expense_categories', ['name'=>$row[0],'kind'=>$row[1]], 'name');
    foreach ([['owners_mode','single'], ['approval_threshold','0'], ['default_grace_days','5'], ['late_fee_enabled','0'], ['company_name',$company], ['language','ar'], ['digits','latin'], ['theme','color'], ['schema_version','4']] as $row)
    $insertMissing('settings', ['k'=>$row[0],'v'=>$row[1]], 'k');
    if (!is_dir($filesDir) && !mkdir($filesDir, 0750, true) && !is_dir($filesDir))
        throw new RuntimeException('تعذر إنشاء مجلد الملفات');
    file_put_contents($filesDir . '/.htaccess', "Require all denied\n");
    file_put_contents($filesDir . '/web.config', '<?xml version="1.0" encoding="UTF-8"?><configuration><system.webServer><directoryBrowse enabled="false" /><security><authorization><clear /><add accessType="Deny" users="*" /></authorization></security></system.webServer></configuration>');
    file_put_contents(__DIR__ . '/install.lock', date('c'));
} catch (Throwable $e) {
    error_log('[install] ' . $e->getMessage());
    out('فشل التثبيت: ' . $e->getMessage(), false);
}
out('تم التثبيت. احذف install.php الآن، ثم سجّل الدخول من التطبيق.');
