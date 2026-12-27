<?php
require __DIR__ . '/includes/bootstrap.php';
$user = require_login();

// Form target only: the page itself is profile.php.
if (is_post()) {
    handle_form(fn() => update_own_account($user), t('account.saved'), 'profile.php');
}
redirect('profile.php');
