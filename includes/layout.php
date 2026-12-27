<?php
/* HTML shared by the storefront pages. Everything dynamic is escaped here. */
declare(strict_types=1);

// Page => translation key.
const STORE_NAV = [
    'index.php' => 'nav.home',
    'games.php' => 'nav.games',
    'about.php' => 'nav.about',
    'contact.php' => 'nav.contact',
];

const STATUS_CLASSES = [
    ORDER_PENDING => 'badge-pending',
    ORDER_SHIPPED => 'badge-shipped',
    ORDER_OUT_OF_STOCK => 'badge-refused',
];

/** The document head, shared by the storefront and the admin panel. */
function render_head(string $title, string $bodyClass, array $stylesheets = []): void
{
    ?>
<!DOCTYPE html>
<html lang="<?= current_lang() ?>">

<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title><?= e($title) ?> - OyunSatış</title>
    <link rel="icon" type="image/png" href="photos/logo.png">
    <?php foreach (['style.css', ...$stylesheets] as $stylesheet): ?>
    <link rel="stylesheet" href="<?= e($stylesheet) ?>">
    <?php endforeach; ?>
</head>

<body class="<?= e($bodyClass) ?>">
    <?php
}

/**
 * Opens a storefront page, for a customer or (with null) a guest. Pages with
 * $searchable handle ?search themselves; the others send it to games.php.
 */
function render_store_header(string $title, string $page, ?array $user, bool $searchable = true): void
{
    $searchPage = $searchable ? $page : 'games.php';
    $searching = $searchable && is_searching();
    render_head($title, 'store');
    ?>
    <header class="site-header">
        <div class="wrap site-bar">
            <a class="brand" href="index.php"><img src="photos/logo.png" alt="" width="45" height="32"><span>OyunSatış</span></a>
            <button type="button" class="nav-toggle" aria-expanded="false" aria-controls="site-menu"><?= e(t('nav.toggle')) ?></button>
            <div class="site-menu" id="site-menu">
                <nav class="site-nav" aria-label="<?= e(t('nav.main')) ?>">
                    <?php foreach (STORE_NAV as $href => $label): ?>
                    <a href="<?= e($href) ?>"<?= $href === $page ? ' aria-current="page"' : '' ?>><?= e(t($label)) ?></a>
                    <?php endforeach; ?>
                </nav>
                <form class="site-search" action="<?= e($searchPage) ?>" method="GET" role="search" autocomplete="off">
                    <input type="search" name="search" value="<?= $searching ? e(get_string('search')) : '' ?>"
                        placeholder="<?= e(t('search.placeholder')) ?>" aria-label="<?= e(t('search.label')) ?>" maxlength="100" role="combobox"
                        aria-autocomplete="list" aria-expanded="false" aria-controls="search-suggestions">
                    <button type="submit" aria-label="<?= e(t('search.submit')) ?>"><?php render_icon('search'); ?></button>
                    <!-- Filled by js/search.js. Without it, the form still searches. -->
                    <div class="suggestions" id="search-suggestions" role="listbox"
                        aria-label="<?= e(t('search.suggestions')) ?>" data-empty="<?= e(t('search.no_suggestions')) ?>" hidden></div>
                </form>
                <div class="site-actions">
                    <?php render_lang_switch(); ?>
                    <?php $user === null ? render_guest_actions($page) : render_customer_actions($user, $page); ?>
                </div>
            </div>
        </div>
    </header>
    <main class="site-main">
    <?php
    if ($searching) {
        render_search_results(get_string('search'), $page);
    }
}

function render_guest_actions(string $page): void
{
    ?>
                    <a class="btn btn-ghost" href="login.php"<?= $page === 'login.php' ? ' aria-current="page"' : '' ?>><?= e(t('auth.login')) ?></a>
                    <a class="btn" href="register.php"<?= $page === 'register.php' ? ' aria-current="page"' : '' ?>><?= e(t('auth.register')) ?></a>
    <?php
}

function render_customer_actions(array $user, string $page): void
{
    $inCart = array_sum($_SESSION['cart'] ?? []);
    ?>
                    <a class="cart-link" href="cart.php" title="<?= e(t('nav.cart')) ?>"<?= $page === 'cart.php' ? ' aria-current="page"' : '' ?>>
                        <?php render_icon('cart'); ?><span class="sr-only"><?= e(t('nav.cart')) ?></span>
                        <?php if ($inCart > 0): ?><span class="cart-count"><?= e($inCart) ?></span><?php endif; ?>
                    </a>
                    <span class="user-chip">
                        <img src="<?= image_url('useruploads', $user['img']) ?>" alt="" width="32" height="32">
                        <span class="user-name" title="<?= e($user['username']) ?>"><?= e($user['username']) ?></span>
                    </span>
                    <a class="btn btn-ghost" href="profile.php"<?= $page === 'profile.php' ? ' aria-current="page"' : '' ?>><?= e(t('nav.profile')) ?></a>
                    <form method="post" action="logout.php">
                        <?= csrf_field() ?>
                        <button type="submit" name="logout" class="btn btn-quiet"><?= e(t('nav.logout')) ?></button>
                    </form>
    <?php
}

/** Closes what render_store_header() opened. */
function render_store_footer(array $scripts = []): void
{
    ?>
    </main>
    <footer class="site-footer">
        <div class="wrap footer-bar">
            <p>&copy; 2023 OyunSatış</p>
            <nav aria-label="<?= e(t('nav.footer')) ?>">
                <?php foreach (STORE_NAV as $href => $label): ?>
                <a href="<?= e($href) ?>"><?= e(t($label)) ?></a>
                <?php endforeach; ?>
            </nav>
            <a class="footer-social" href="https://github.com/CanBagirhanUmit" target="_blank" rel="noopener noreferrer"><?php render_icon('github'); ?>GitHub</a>
        </div>
    </footer>
    <?php
    render_page_end(['js/search.js', ...$scripts]);
}

function render_page_end(array $scripts = []): void
{
    foreach (['js/page.js', ...$scripts] as $script) {
        echo '<script src="', e($script), '"></script>', "\n";
    }
    echo "</body>\n\n</html>\n";
}

function render_icon(string $name): void
{
    $paths = [
        'cart' => '<path d="M2 3h3l2.6 12.2a1.5 1.5 0 0 0 1.5 1.2h8.6a1.5 1.5 0 0 0 1.5-1.1L21.5 7H6"/>'
            . '<circle cx="9.5" cy="20" r="1.3"/><circle cx="17.5" cy="20" r="1.3"/>',
        'star' => '<path d="m12 2.5 2.9 6.3 6.8.8-5 4.7 1.3 6.8-6-3.4-6 3.4 1.3-6.8-5-4.7 6.8-.8z"/>',
        'lock' => '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/>',
        'search' => '<circle cx="11" cy="11" r="7"/><path d="m20.5 20.5-4.5-4.5"/>',
        'github' => '<path d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/>',
    ];
    echo '<svg class="icon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">', $paths[$name], '</svg>';
}

function is_searching(): bool
{
    return isset($_GET['search']);
}

function render_search_results(string $query, string $page): void
{
    $games = $query === '' ? [] : search_games($query);
    ?>
        <section class="wrap search-results" aria-label="<?= e(t('search.results_label')) ?>">
            <div class="section-head">
                <h2><?= e(t('search.results')) ?></h2>
                <a class="btn btn-ghost" href="<?= e($page) ?>"><?= e(t('search.reset')) ?></a>
            </div>
            <?php if ($games === []): ?>
            <p class="empty"><?= e(t($query === '' ? 'search.empty_query' : 'search.not_found')) ?></p>
            <?php else: ?>
            <div class="games">
                <?php foreach ($games as $game) { render_game_tile($game); } ?>
            </div>
            <?php endif; ?>
        </section>
    <?php
}

/**
 * A game's cover. Covers come in different shapes, so the whole picture is
 * shown and a blurred copy of it fills the rest of the frame.
 */
function render_cover(array $game): void
{
    $url = image_url('uploads', $game['img']);
    ?>
    <span class="cover"><img class="cover-fill" src="<?= $url ?>" alt=""><img class="cover-art" src="<?= $url ?>" alt="<?= e($game['name']) ?>"></span>
    <?php
}

/** Cover and name only, linking to the game's page. Used by search and the home page. */
function render_game_tile(array $game): void
{
    ?>
    <a class="game" href="<?= e(game_link($game['link'])) ?>">
        <?php render_cover($game); ?>
        <span class="game-name"><?= e($game['name']) ?></span>
    </a>
    <?php
}

/** A game with its price and buy button. */
function render_game_card(array $game, ?array $user): void
{
    ?>
    <article class="game">
        <a class="game-link" href="<?= e(game_link($game['link'])) ?>">
            <?php render_cover($game); ?>
            <h3><?= e($game['name']) ?></h3>
        </a>
        <div class="game-buy">
            <p class="price">₺<?= e($game['price']) ?></p>
            <?php render_buy_button($game, $user); ?>
        </div>
    </article>
    <?php
}

/** Customers post the game's id (and no price) to the cart; guests log in first. */
function render_buy_button(array $game, ?array $user): void
{
    if ($game['quantity'] < 1) {
        echo '<span class="btn btn-disabled">', e(t('shop.sold_out')), '</span>';
        return;
    }
    if ($user === null) {
        echo '<a class="btn" href="login.php">', e(t('shop.buy')), '</a>';
        return;
    }
    ?>
    <form action="cart.php" method="POST">
        <?= csrf_field() ?>
        <input type="hidden" name="game_id" value="<?= e($game['id']) ?>">
        <button type="submit" name="buy_now" value="Buy Now" class="btn"><?= e(t('shop.buy')) ?></button>
    </form>
    <?php
}

/**
 * A complete game detail page. $name selects the row in `games`; the backdrop
 * is a class in style.css, and $textKey the description under 'games' in the
 * translations. The page's only form action is the review form, which is handled
 * here before any output.
 */
function render_game_page(string $page, string $name, string $title, string $backdrop, string $textKey): void
{
    $game = db_row('SELECT * FROM games WHERE name = ?', [$name]);
    if (is_post()) {
        handle_review_form($page, $game);
    }
    $user = current_user();
    render_store_header($title, $page, $user);
    ?>
        <section class="game-hero <?= e($backdrop) ?>">
            <div class="wrap game-layout">
                <?php if ($game !== null): ?>
                <aside class="game-side">
                    <?php render_cover($game); ?>
                    <div class="game-buy">
                        <p class="price">₺<?= e($game['price']) ?></p>
                        <?php render_buy_button($game, $user); ?>
                    </div>
                </aside>
                <?php endif; ?>
                <article class="panel game-about">
                    <h1><?= e($title) ?></h1>
                    <h2><?= e(t('shop.about_game')) ?></h2>
                    <?php foreach (t_list("games.$textKey") as $paragraph): ?>
                    <p><?= e($paragraph) ?></p>
                    <?php endforeach; ?>
                </article>
            </div>
        </section>
        <?php if ($game !== null): ?>
        <div class="wrap game-reviews"><?php render_reviews($page, $game, $user); ?></div>
        <?php endif; ?>
    <?php
    render_store_footer();
}

/** The games in the cart, with a remove button if $removable. */
function render_cart_lines(array $lines, bool $removable): void
{
    ?>
    <ul class="cart-lines">
        <?php foreach ($lines as $line): ?>
        <li class="cart-line">
            <?php render_cover($line); ?>
            <div class="cart-line-text">
                <h3><?= e($line['name']) ?></h3>
                <p class="quantity"><?= e(t('cart.quantity', ['count' => $line['in_cart']])) ?></p>
            </div>
            <p class="price">₺<?= e($line['price']) ?></p>
            <?php if ($removable): ?>
            <form action="cart.php" method="POST">
                <?= csrf_field() ?>
                <input type="hidden" name="game_id" value="<?= e($line['id']) ?>">
                <button type="submit" name="delete" value="Delete" class="btn btn-danger"><?= e(t('cart.remove')) ?></button>
            </form>
            <?php endif; ?>
        </li>
        <?php endforeach; ?>
    </ul>
    <?php
}

/** Shows the pending flash message, or the given error. */
function render_message(?string $error = null): void
{
    $message = $error !== null ? ['message' => $error, 'type' => 'error'] : take_flash();
    if ($message !== null) {
        echo '<p role="status" class="message message-', e($message['type']), '">',
            e($message['message']), '</p>';
    }
}

/** The language links, logo and title at the top of the login and registration cards. */
function render_auth_head(string $title): void
{
    ?>
    <div class="auth-head">
        <?php render_lang_switch(); ?>
        <img src="photos/logo.png" alt="" width="90" height="64">
        <h1><?= e($title) ?></h1>
    </div>
    <?php
}

/** The card number, name and date inputs, shared by the checkout, profile and admin forms. */
function render_card_fields(array $user, bool $required = false): void
{
    $required = $required ? ' required' : '';
    ?>
    <div class="field">
        <label for="card_name"><?= e(t('card.name')) ?></label>
        <input type="text" id="card_name" name="card_name" value="<?= e($user['card_name']) ?>" maxlength="100"
            autocomplete="cc-name"<?= $required ?>>
    </div>
    <div class="field">
        <label for="card_no"><?= e(t('card.number')) ?></label>
        <input type="text" id="card_no" name="card_no" value="" minlength="16" maxlength="19" pattern="[0-9 ]*"
            inputmode="numeric" autocomplete="cc-number" placeholder="<?= e(masked_card($user['card_last4'])) ?>"<?= $required ?>>
    </div>
    <div class="field">
        <label for="exp_date"><?= e(t('card.expiry')) ?></label>
        <input type="text" id="exp_date" name="exp_date" value="<?= e($user['exp_date']) ?>"
            pattern="(0[1-9]|1[0-2])/[0-9]{2}" placeholder="MM/YY" maxlength="5" autocomplete="cc-exp"
            data-expired="<?= e(t('card.bad_expiry')) ?>"<?= $required ?>>
    </div>
    <?php
}

/** Name, email, password and picture inputs, shared by the profile and admin forms. */
function render_account_fields(array $user, bool $isNew = false): void
{
    ?>
    <div class="field">
        <label for="username"><?= e(t('account.username')) ?></label>
        <input type="text" id="username" name="username" value="<?= e($user['username']) ?>" minlength="3" maxlength="20"
            autocomplete="username" required>
    </div>
    <div class="field">
        <label for="email"><?= e(t('account.email')) ?></label>
        <input type="email" id="email" name="email" value="<?= e($user['email']) ?>" maxlength="55" autocomplete="email" required>
    </div>
    <div class="field">
        <label for="password"><?= e(t('account.password')) ?></label>
        <input type="password" id="password" name="password" minlength="8" maxlength="72" autocomplete="new-password"
            <?= $isNew ? 'required' : 'placeholder="' . e(t('account.password_keep')) . '"' ?>>
    </div>
    <?php
    render_image_field('img', t('account.picture'));
}

function render_image_field(string $name, string $label, bool $required = false): void
{
    ?>
    <div class="field">
        <label for="<?= e($name) ?>"><?= e($label) ?></label>
        <input type="file" id="<?= e($name) ?>" name="<?= e($name) ?>" accept="image/jpeg,image/png,image/gif,image/webp"
            <?= $required ? 'required' : '' ?>>
    </div>
    <?php
}

/** The customer's account form and orders: profile.php and card.php. */
function render_account_page(array $user, string $page): void
{
    render_store_header(t('nav.profile'), $page, $user, false);
    ?>
        <div class="wrap page">
            <h1><?= e(t('nav.profile')) ?></h1>
            <?php render_message(); ?>
            <form method="post" action="<?= e($page) ?>" enctype="multipart/form-data">
                <?= csrf_field() ?>
                <div class="columns">
                    <section class="panel">
                        <div class="profile-head">
                            <img class="avatar" src="<?= image_url('useruploads', $user['img']) ?>" alt="<?= e(t('account.picture')) ?>" width="88" height="88">
                            <h2><?= e(t('account.info')) ?></h2>
                        </div>
                        <?php render_account_fields($user); ?>
                    </section>
                    <section class="panel">
                        <h2><?= e(t('card.info')) ?></h2>
                        <?php render_card_fields($user); ?>
                    </section>
                </div>
                <div class="form-actions">
                    <button type="submit" class="btn"><?= e(t('account.save')) ?></button>
                    <a class="btn btn-ghost" href="index.php"><?= e(t('common.back')) ?></a>
                </div>
            </form>
            <?php render_own_orders($user, $page); ?>
        </div>
    <?php
    render_store_footer(['js/card-form.js']);
}

/** The customer's order list with cancel buttons, shown under the profile. */
function render_own_orders(array $user, string $page): void
{
    $orders = visible_orders($user['id']);
    ?>
    <section class="panel orders">
        <h2><?= e(t('orders.title')) ?></h2>
        <?php if ($orders === []): ?>
        <p class="empty"><?= e(t('orders.none_active')) ?></p>
        <?php else: ?>
        <div class="table-scroll">
            <table>
                <thead>
                    <tr>
                        <th><?= e(t('shop.game_name')) ?></th>
                        <th><?= e(t('common.price')) ?></th>
                        <th><?= e(t('common.status')) ?></th>
                        <th><?= e(t('common.cancel')) ?></th>
                    </tr>
                </thead>
                <tbody>
                    <?php foreach ($orders as $order): ?>
                    <tr>
                        <td><?= e($order['game_name']) ?></td>
                        <td>₺<?= e($order['game_price']) ?></td>
                        <td><?php render_status($order['status']); ?></td>
                        <td>
                            <?php if ($order['status'] === ORDER_PENDING) {
                                render_post_button($page, 'cancel_order', $order['id'], t('orders.cancel'));
                            } ?>
                        </td>
                    </tr>
                    <?php endforeach; ?>
                </tbody>
            </table>
        </div>
        <?php endif; ?>
    </section>
    <?php
}

function render_status(string $status): void
{
    echo '<span class="badge ', STATUS_CLASSES[$status] ?? 'badge-closed', '">', e(status_text($status)), '</span>';
}

function render_review_status(string $status): void
{
    echo '<span class="badge badge-', e($status), '">', e(t(REVIEW_STATUS_TEXTS[$status])), '</span>';
}

/** A one-button POST form for destructive actions, optionally confirmed first. */
function render_post_button(string $page, string $name, int $id, string $label, string $confirm = ''): void
{
    ?>
    <form method="post" action="<?= e($page) ?>"<?= $confirm === '' ? '' : ' data-confirm="' . e($confirm) . '"' ?>>
        <?= csrf_field() ?>
        <button type="submit" name="<?= e($name) ?>" value="<?= $id ?>" class="btn btn-danger btn-small"><?= e($label) ?></button>
    </form>
    <?php
}
