<?php
require __DIR__ . '/includes/bootstrap.php';
$user = require_login();

if (isset($_POST['cancel_order'])) {
    handle_form(fn() => cancel_own_order($user['id'], post_id('cancel_order')), t('orders.cancelled'), 'profile.php');
}
if (is_post()) {
    handle_form(fn() => update_own_account($user), t('account.saved'), 'profile.php');
}
render_account_page($user, 'profile.php');
