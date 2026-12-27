<?php
require __DIR__ . '/includes/bootstrap.php';

// Only a POST (with its CSRF token already checked) logs out.
if (!is_post()) {
    redirect('admin.php');
}
if (current_admin() !== null) {
    end_session();
}
redirect('admin_login.php');
