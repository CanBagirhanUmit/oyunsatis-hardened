<?php
/* Request input, output escaping, redirects, flash messages and CSRF tokens. */
declare(strict_types=1);

/** A problem the visitor can fix. Its message is safe to show; others are not. */
class UserError extends RuntimeException
{
}

/** Escapes a value for HTML text and for quoted attributes. */
function e(string|int|null $value): string
{
    return htmlspecialchars((string) $value, ENT_QUOTES | ENT_SUBSTITUTE | ENT_HTML5, 'UTF-8');
}

/** Turns arrays, invalid UTF-8 and NUL bytes into an empty string. */
function clean_string(mixed $value): string
{
    return is_string($value) && mb_check_encoding($value, 'UTF-8') && !str_contains($value, "\0") ? $value : '';
}

function post_string(string $key): string
{
    return clean_string($_POST[$key] ?? '');
}

function get_string(string $key): string
{
    return clean_string($_GET[$key] ?? '');
}

/** A positive database id, or null. */
function parse_id(mixed $value): ?int
{
    $id = filter_var($value, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1, 'max_range' => 2147483647]]);
    return $id === false ? null : $id;
}

function post_id(string $key): int
{
    return parse_id($_POST[$key] ?? null) ?? throw new UserError(t('error.invalid_request'));
}

function is_post(): bool
{
    return $_SERVER['REQUEST_METHOD'] === 'POST';
}

function redirect(string $location): never
{
    header('Location: ' . $location, true, 303);
    exit;
}

/** Ends the request with a plain error page. */
function abort(int $status, string $message): never
{
    if (!headers_sent()) {
        http_response_code($status);
        header('Content-Type: text/html; charset=UTF-8');
    }
    // Stands alone on purpose: the database or the session may be what failed.
    echo '<!DOCTYPE html><html lang="', current_lang(), '"><head><meta charset="UTF-8"><title>', e(t('error.title')), ' - OyunSatış</title>',
        '<link rel="icon" type="image/png" href="photos/logo.png"><link rel="stylesheet" href="style.css"></head>',
        '<body class="store"><main class="site-main auth-page"><div class="panel auth-card"><h1>', e(t('error.title')), '</h1><p>',
        e($message), '</p><a class="btn" href="index.php">', e(t('nav.home')), '</a></div></main></body></html>';
    exit;
}

/** Keeps a message for the next page. $type is 'ok', 'info', 'warning' or 'error', as in style.css. */
function flash(string $message, string $type = 'ok'): void
{
    $_SESSION['flash'] = ['message' => $message, 'type' => $type];
}

/** Returns the pending message once, as ['message' => string, 'type' => string]. */
function take_flash(): ?array
{
    $flash = $_SESSION['flash'] ?? null;
    unset($_SESSION['flash']);
    return $flash;
}

/**
 * Runs a form action, then redirects so that a reload cannot repeat it. A
 * UserError becomes an error message; anything else is a 500. Pass null as the
 * message when the action sets its own with flash().
 */
function handle_form(callable $action, ?string $successMessage, string $redirectTo): never
{
    try {
        $action();
        if ($successMessage !== null) {
            flash($successMessage);
        }
    } catch (UserError $e) {
        flash($e->getMessage(), 'error');
    }
    redirect($redirectTo);
}

function csrf_token(): string
{
    return $_SESSION['csrf'] ??= bin2hex(random_bytes(32));
}

function csrf_field(): string
{
    return '<input type="hidden" name="csrf_token" value="' . e(csrf_token()) . '">';
}

/** Rejects any POST that does not carry this session's token. */
function csrf_verify(): void
{
    if (!is_post()) {
        return;
    }
    // PHP drops the whole body, token included, when it exceeds post_max_size.
    if ($_POST === [] && (int) ($_SERVER['CONTENT_LENGTH'] ?? 0) > ini_parse_quantity(ini_get('post_max_size'))) {
        abort(413, t('error.body_too_large'));
    }
    $expected = $_SESSION['csrf'] ?? '';
    if ($expected === '' || !hash_equals($expected, post_string('csrf_token'))) {
        abort(403, t('error.csrf'));
    }
}
