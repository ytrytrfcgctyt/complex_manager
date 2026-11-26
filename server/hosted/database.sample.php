<?php
// Copy this file to database.php and enter this installation's MySQL details.
$dsn = 'mysql:host=YOUR_MYSQL_HOST;dbname=YOUR_DATABASE;charset=utf8mb4';
$user = 'YOUR_DATABASE_USER';
$pass = 'YOUR_DATABASE_PASSWORD';

$options = [
    PDO::MYSQL_ATTR_INIT_COMMAND => 'SET NAMES utf8mb4',
    PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION,
    PDO::ATTR_DEFAULT_FETCH_MODE => PDO::FETCH_ASSOC,
    PDO::ATTR_EMULATE_PREPARES => false,
];

try {
    $con = new PDO($dsn, $user, $pass, $options);
} catch (PDOException $e) {
    error_log('[database] ' . $e->getMessage());
    throw new RuntimeException('Database connection failed.', 0, $e);
}

return $con;
