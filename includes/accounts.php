<?php
/* Customer accounts: validation, registration and editing. */
declare(strict_types=1);

const PASSWORD_MIN_LENGTH = 8;
const PASSWORD_MAX_BYTES = 72; // bcrypt ignores anything beyond this

function valid_username(string $username): string
{
    if (!preg_match('/^[\p{L}\p{N}_.-]{3,20}$/Du', $username)) {
        throw new UserError(t('account.bad_username'));
    }
    return $username;
}

/**
 * The username a customer posted. It is shown to everyone next to their reviews and
 * can change after an admin has approved those, so a new one passes the same filter.
 */
function customer_username(string $current = ''): string
{
    $username = valid_username(post_string('username'));
    if ($username !== $current && is_blocked_text($username)) {
        throw new UserError(t('account.blocked_username'));
    }
    return $username;
}

function valid_email(string $email): string
{
    if (mb_strlen($email) > 55 || filter_var($email, FILTER_VALIDATE_EMAIL) === false) {
        throw new UserError(t('account.bad_email'));
    }
    return $email;
}

function hash_new_password(string $password): string
{
    if (mb_strlen($password) < PASSWORD_MIN_LENGTH || strlen($password) > PASSWORD_MAX_BYTES) {
        throw new UserError(t('account.bad_password'));
    }
    return password_hash($password, PASSWORD_BCRYPT, ['cost' => 12]);
}

/** Runs $save and turns a unique-key violation into a readable message. */
function save_unique_account(callable $save): void
{
    try {
        $save();
    } catch (mysqli_sql_exception $e) {
        if ($e->getCode() === DB_DUPLICATE_KEY) {
            throw new UserError(t('account.taken'));
        }
        throw $e;
    }
}

/** Creates an account from the posted form. Used by registration. */
function register_account(): void
{
    $username = customer_username();
    $email = valid_email(post_string('email'));
    $hash = hash_new_password(post_string('password'));
    save_unique_account(fn() => db_run(
        'INSERT INTO users (username, email, password) VALUES (?, ?, ?)',
        [$username, $email, $hash]
    ));
}

/** Creates an account, with image and card details. Used by the admin panel. */
function admin_create_account(): void
{
    $username = valid_username(post_string('username'));
    $email = valid_email(post_string('email'));
    $hash = hash_new_password(post_string('password'));
    $card = parse_card(['card_name' => '', 'card_last4' => '', 'exp_date' => '']);
    replace_image('img', 'useruploads', '', fn(string $img) => save_unique_account(fn() => db_run(
        'INSERT INTO users (username, email, password, card_name, card_last4, exp_date, img)
         VALUES (?, ?, ?, ?, ?, ?, ?)',
        [$username, $email, $hash, $card['card_name'], $card['card_last4'], $card['exp_date'], $img]
    )));
}

/**
 * Applies the posted form to $user. The row to change always comes from the
 * caller (the session, or an admin's selection), never from the form itself.
 * An empty password keeps the current one. Returns the stored password hash.
 *
 * Refused if the password has changed since $user was read: the request may come
 * from a session that this change was meant to end.
 */
function update_account(array $user): string
{
    $username = valid_username(post_string('username'));
    $email = valid_email(post_string('email'));
    $password = post_string('password');
    $hash = $password === '' ? $user['password'] : hash_new_password($password);
    $card = parse_card($user);
    $save = function (string $img) use ($user, $username, $email, $hash, $card): void {
        $stored = db_row('SELECT password FROM users WHERE id = ? FOR UPDATE', [$user['id']]);
        if ($stored === null || $stored['password'] !== $user['password']) {
            throw new UserError(t('error.csrf'));
        }
        db_run(
            'UPDATE users SET username = ?, email = ?, password = ?, card_name = ?, card_last4 = ?, exp_date = ?,
                    img = ?, last_edit = NOW()
             WHERE id = ?',
            [$username, $email, $hash, $card['card_name'], $card['card_last4'], $card['exp_date'], $img, $user['id']]
        );
    };
    replace_image('img', 'useruploads', $user['img'], fn(string $img) => save_unique_account(
        fn() => db_transaction(fn() => $save($img))
    ));
    return $hash;
}

/** Updates the logged-in customer's own account and keeps them logged in. */
function update_own_account(array $user): void
{
    customer_username($user['username']);
    $hash = update_account($user);
    if ($hash !== $user['password']) {
        session_regenerate_id(true);
        $_SESSION['password_mark'] = password_mark($hash);
    }
}

/**
 * Reads the posted card fields over $current. Only the last four digits of the
 * number are kept; the full number is dropped here and never stored or logged.
 * An empty number keeps the current card, unless name and date are cleared too.
 */
function parse_card(array $current): array
{
    $name = isset($_POST['card_name']) ? trim(post_string('card_name')) : $current['card_name'];
    $expiry = isset($_POST['exp_date']) ? post_string('exp_date') : $current['exp_date'];
    $number = str_replace(' ', '', post_string('card_no'));

    if (mb_strlen($name) > 100 || !preg_match('/^[\p{L}\s.\'-]*$/Du', $name)) {
        throw new UserError(t('card.bad_name'));
    }
    if ($number !== '' && !preg_match('/^[0-9]{16}$/D', $number)) {
        throw new UserError(t('card.bad_number'));
    }
    if ($expiry !== '' && $expiry !== $current['exp_date'] && !card_date_is_valid($expiry)) {
        throw new UserError(t('card.bad_expiry'));
    }

    $last4 = $number !== '' ? substr($number, -4) : $current['card_last4'];
    if ($number === '' && $name === '' && $expiry === '') {
        $last4 = '';
    }
    return ['card_name' => $name, 'card_last4' => $last4, 'exp_date' => $expiry];
}

/** Reads a complete card from the checkout form. Nothing is taken from the profile. */
function parse_new_card(): array
{
    $card = parse_card(['card_name' => '', 'card_last4' => '', 'exp_date' => '']);
    if (in_array('', $card, true)) {
        throw new UserError(t('card.incomplete'));
    }
    return $card;
}

/** The card saved in the profile, or null if there is none or it has expired. */
function saved_card(array $user): ?array
{
    $card = array_intersect_key($user, ['card_name' => 1, 'card_last4' => 1, 'exp_date' => 1]);
    return in_array('', $card, true) || !card_date_is_valid($card['exp_date']) ? null : $card;
}

/** True for an MM/YY date that has not passed yet. */
function card_date_is_valid(string $expiry): bool
{
    return preg_match('#^(0[1-9]|1[0-2])/([0-9]{2})$#D', $expiry, $m) === 1
        && "20$m[2]$m[1]" >= date('Ym');
}

function masked_card(string $last4): string
{
    return $last4 === '' ? '' : '**** **** **** ' . $last4;
}
