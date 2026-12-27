<?php
/* Sessions, login, logout, rate limiting and the guards that protect pages. */
declare(strict_types=1);

// The store and the admin panel keep separate sessions, so one browser can be
// signed in to both, and signing in or out of one never touches the other.
const SESSION_COOKIES = ['user' => 'OYUNSATIS_SID', 'admin' => 'OYUNSATIS_ADMIN_SID'];

const LOGIN_WINDOW_MINUTES = 15;
const LOGIN_MAX_PER_ACCOUNT = 5;   // per username and IP address
const LOGIN_MAX_PER_IP = 30;       // per IP address, across all usernames

// Compared against when the username is unknown, so that a missing account takes
// as long to reject as a wrong password.
const DUMMY_HASH = '$2y$12$abcdefghijklmnopqrstuuW3FogT0WLDxqwgLK23cI..2q07im5LG';

/**
 * Opens the session of the area this page belongs to: admin.php and admin_*.php
 * are the panel, everything else is the store. The cookie flags are in php.ini.
 */
function start_area_session(): void
{
    $isAdminPage = preg_match('/^admin(_\w+)?\.php$/D', basename($_SERVER['SCRIPT_NAME'])) === 1;
    session_name(SESSION_COOKIES[$isAdminPage ? 'admin' : 'user']);
    session_start();
}

/**
 * Checks a username and password, and on success starts a fresh session.
 * $scope is 'user' or 'admin'. Throws UserError when the login is refused.
 */
function login(string $scope, string $username, string $password): void
{
    $attempt = register_login_attempt($scope, $username);

    $account = db_row(
        $scope === 'admin'
            ? 'SELECT id, password FROM admin WHERE username = ?'
            : 'SELECT id, password FROM users WHERE username = ?',
        [$username]
    );
    $valid = password_verify($password, $account['password'] ?? DUMMY_HASH);
    if ($account === null || !$valid) {
        throw new UserError(t('auth.invalid'));
    }

    db_run(
        'DELETE FROM login_attempts WHERE scope = ? AND username = ? AND ip = ?',
        [$scope, $attempt['username'], $attempt['ip']]
    );
    start_authenticated_session($scope, $account);
}

/**
 * Records the attempt before the password is checked, so that parallel requests
 * cannot slip past the limit. A refused attempt does not extend the block.
 */
function register_login_attempt(string $scope, string $username): array
{
    $ip = $_SERVER['REMOTE_ADDR'];
    $username = mb_substr($username, 0, 50);

    db_run('DELETE FROM login_attempts WHERE attempted_at < NOW() - INTERVAL ' . LOGIN_WINDOW_MINUTES . ' MINUTE');
    db_run('INSERT INTO login_attempts (scope, username, ip) VALUES (?, ?, ?)', [$scope, $username, $ip]);
    $attemptId = db()->insert_id;

    $count = db_row(
        'SELECT COUNT(*) AS by_ip, COALESCE(SUM(username = ?), 0) AS by_account
         FROM login_attempts WHERE scope = ? AND ip = ?',
        [$username, $scope, $ip]
    );
    if ($count['by_account'] > LOGIN_MAX_PER_ACCOUNT || $count['by_ip'] > LOGIN_MAX_PER_IP) {
        db_run('DELETE FROM login_attempts WHERE id = ?', [$attemptId]);
        http_response_code(429);
        header('Retry-After: ' . LOGIN_WINDOW_MINUTES * 60);
        throw new UserError(t('auth.too_many'));
    }
    return ['username' => $username, 'ip' => $ip];
}

/** Drops everything from the old session, including its id and CSRF token. */
function start_authenticated_session(string $scope, array $account): void
{
    session_regenerate_id(true);
    $_SESSION = [
        'scope' => $scope,
        'id' => (int) $account['id'],
        'password_mark' => password_mark($account['password']),
    ];
}

/** Changes whenever the password does, which logs out every other session. */
function password_mark(string $passwordHash): string
{
    return hash('sha256', $passwordHash);
}

/** The logged-in customer's row, or null for a guest. Public pages use this one. */
function current_user(): ?array
{
    return session_account('user', 'SELECT * FROM users WHERE id = ?');
}

function current_admin(): ?array
{
    return session_account('admin', 'SELECT id, username, password FROM admin WHERE id = ?');
}

/**
 * The scope is checked as well as the cookie: a customer's session id sent under
 * the admin cookie's name is still a customer's session.
 */
function session_account(string $scope, string $sql): ?array
{
    if (($_SESSION['scope'] ?? null) !== $scope) {
        return null;
    }
    $account = db_row($sql, [$_SESSION['id']]);
    if ($account === null || !hash_equals($_SESSION['password_mark'], password_mark($account['password']))) {
        end_session();
        session_start(); // carry on as a guest: public pages still need a CSRF token
        return null;
    }
    return $account;
}

/** Guard for private customer pages and actions. Call before any output. */
function require_login(): array
{
    $user = current_user();
    if ($user === null) {
        flash(t('auth.login_required'), 'error');
        redirect('login.php');
    }
    return $user;
}

/** Guard for admin pages. Call before any output. */
function require_admin(): array
{
    return current_admin() ?? redirect('admin_login.php');
}

/** Destroys the session on the server and expires its cookie. */
function end_session(): void
{
    $cookie = session_get_cookie_params();
    unset($cookie['lifetime']);
    $_SESSION = [];
    setcookie(session_name(), '', ['expires' => 1] + $cookie);
    session_destroy();
}
