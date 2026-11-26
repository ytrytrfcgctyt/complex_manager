<?php
// انسخ هذا الملف إلى config.php وعدّله. لا ترفع config.php إلى أي مستودع.
return [
    // MySQL connection settings live in database.php, copied from database.sample.php.
    // لا يحتاج العميل إلى مفتاح مشترك؛ تسجيل الدخول محمي عبر HTTPS.
    'require_client_signature' => false,
    'install_token' => 'CHANGE_ME_ONE_TIME_INSTALL_TOKEN',
    'require_https' => true,                // false فقط لتطوير XAMPP على الجهاز نفسه
    'trusted_proxies' => [],                // عناوين proxy موثوقة فقط عند إنهاء TLS خارج PHP
    'max_skew'      => 300,                    // ثوانٍ: أقصى فرق بين ساعة الجهاز والخادم
    'max_body'      => 16 * 1024 * 1024,
    'max_file'      => 10 * 1024 * 1024,
    'rate'          => ['per_minute' => 600, 'login_per_minute' => 10],
];
