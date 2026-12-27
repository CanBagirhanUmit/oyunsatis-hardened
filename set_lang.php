<?php
/*
 * Target of the TR | EN links. It only sets a display preference, so it needs no
 * session and no CSRF token, and does not load the rest of the application.
 */
declare(strict_types=1);

require __DIR__ . '/includes/http.php';
require __DIR__ . '/includes/i18n.php';

$lang = parse_lang($_GET['lang'] ?? null);
if ($lang !== null) {
    remember_lang($lang);
}
header('Cache-Control: no-store');
redirect(safe_return_page($_GET['return'] ?? null));
