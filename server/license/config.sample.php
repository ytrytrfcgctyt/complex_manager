<?php
// php tools/gen_keys.php لتوليد الزوج. المفتاح الخاص هنا فقط، والعام يُضمَّن في التطبيق.
return ['dsn' => 'sqlite:' . __DIR__ . '/vendor.db', 'user' => '', 'pass' => '', 'secret_key' => 'BASE64_SECRET_KEY'];
