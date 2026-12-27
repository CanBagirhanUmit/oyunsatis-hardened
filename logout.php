<?php
require __DIR__ . '/includes/bootstrap.php';

// Only a POST (with its CSRF token already checked) logs out.
if (!is_post()) {
    redirect('index.php');
}
$user = current_user();
if ($user !== null) {
    db_run('UPDATE users SET logout = NOW() WHERE id = ?', [$user['id']]);
    end_session();
}
redirect('login.php');
