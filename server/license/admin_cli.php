<?php
// php admin_cli.php keygen | license <perpetual|subscription> <زبون> [timestamp] | announce <level> <ar> <en> [ckb] | revoke <key>
$cfg = is_file(__DIR__.'/config.php') ? require __DIR__.'/config.php' : null;
$c = $argv[1] ?? '';
if ($c === 'keygen') { $kp = sodium_crypto_sign_keypair(); echo "public_key=".base64_encode(sodium_crypto_sign_publickey($kp))."\nsecret_key=".base64_encode(sodium_crypto_sign_secretkey($kp))."\n"; exit; }
$pdo = new PDO($cfg['dsn'], $cfg['user'], $cfg['pass'], [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
if ($c === 'license') { $k = strtoupper(bin2hex(random_bytes(10))); $pdo->prepare('INSERT INTO licenses (license_key,kind,valid_until,customer) VALUES (?,?,?,?)')->execute([$k, $argv[2], $argv[4] ?? null, $argv[3]]); echo "$k\n"; }
elseif ($c === 'announce') { $t = ['ar' => ['title' => $argv[3], 'body' => $argv[3]], 'en' => ['title' => $argv[4] ?? $argv[3], 'body' => $argv[4] ?? $argv[3]]]; $pdo->prepare('INSERT INTO announcements (level,texts) VALUES (?,?)')->execute([$argv[2], json_encode($t, JSON_UNESCAPED_UNICODE)]); echo "ok\n"; }
elseif ($c === 'revoke') { $pdo->prepare('UPDATE licenses SET revoked=1 WHERE license_key=?')->execute([$argv[2]]); echo "ok\n"; }
