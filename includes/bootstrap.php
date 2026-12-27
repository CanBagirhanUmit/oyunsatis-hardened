<?php
/*
 * Loaded first by every page, before any output. Sets up error handling, the
 * session and CSRF protection: a POST without a valid token never reaches the
 * page's own code.
 */
declare(strict_types=1);

require __DIR__ . '/http.php';
require __DIR__ . '/i18n.php';
require __DIR__ . '/db.php';
require __DIR__ . '/auth.php';
require __DIR__ . '/uploads.php';
require __DIR__ . '/accounts.php';
require __DIR__ . '/shop.php';
require __DIR__ . '/moderation.php';
require __DIR__ . '/reviews.php';
require __DIR__ . '/layout.php';
require __DIR__ . '/admin_layout.php';

// Details go to the server log only; visitors get a generic page.
set_exception_handler(function (Throwable $e): void {
    error_log((string) $e);
    abort(500, t('error.unexpected'));
});

start_area_session();
csrf_verify();
