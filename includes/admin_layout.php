<?php
/* HTML shared by the admin pages. Everything dynamic is escaped here. */
declare(strict_types=1);

// Page => translation key.
const ADMIN_NAV = [
    'admin.php' => 'admin.panel',
    'admin_users.php' => 'admin.users',
    'admin_games.php' => 'admin.games',
    'admin_reviews.php' => 'admin.reviews',
    'admin_contacts.php' => 'admin.contacts',
    'admin_orders.php' => 'admin.orders',
    'admin_ordersold.php' => 'admin.orders_past',
];

/** Opens an admin page. $section is the menu entry to highlight. */
function render_admin_header(string $title, string $section): void
{
    $pending = review_counts()[REVIEW_PENDING];
    render_head($title, 'admin', ['style_admin.css']);
    ?>
    <header class="admin-side">
        <a class="brand" href="admin.php"><img src="photos/logo.png" alt="" width="45" height="32"><span>OyunSatış</span></a>
        <nav class="admin-nav" aria-label="<?= e(t('admin.menu')) ?>">
            <?php foreach (ADMIN_NAV as $href => $label): ?>
            <a href="<?= e($href) ?>"<?= $href === $section ? ' aria-current="page"' : '' ?>><?= e(t($label)) ?><?php if ($href === 'admin_reviews.php' && $pending > 0): ?> <span class="nav-count" title="<?= e(t('reviews.status.pending')) ?>"><?= e($pending) ?></span><?php endif; ?></a>
            <?php endforeach; ?>
        </nav>
        <div class="admin-side-end">
            <?php render_lang_switch(); ?>
            <form method="post" action="admin_logout.php">
                <?= csrf_field() ?>
                <button type="submit" name="logout" class="btn btn-danger btn-block"><?= e(t('nav.logout')) ?></button>
            </form>
        </div>
    </header>
    <main class="admin-main">
        <h1><?= e($title) ?></h1>
        <?php render_message(); ?>
    <?php
}

function render_admin_footer(array $scripts = []): void
{
    echo "    </main>\n";
    render_page_end($scripts);
}

/** The name, price, link and stock inputs of the add and edit forms. */
function render_game_fields(array $game): void
{
    ?>
    <div class="field">
        <label for="name"><?= e(t('shop.game_name')) ?></label>
        <input type="text" id="name" name="name" value="<?= e($game['name']) ?>" maxlength="100" required>
    </div>
    <div class="field">
        <label for="price"><?= e(t('admin_games.price')) ?></label>
        <input type="number" id="price" name="price" value="<?= e($game['price']) ?>" min="0" step="1" required>
    </div>
    <div class="field">
        <label for="link"><?= e(t('common.link')) ?></label>
        <input type="text" id="link" name="link" value="<?= e($game['link']) ?>" maxlength="150" required>
    </div>
    <div class="field">
        <label for="quantity"><?= e(t('admin_games.quantity')) ?></label>
        <input type="number" id="quantity" name="quantity" value="<?= e($game['quantity']) ?>" min="0" step="1" required>
    </div>
    <?php
}

/** The approve or reject button of a review, for the version of it that is on the page. */
function render_moderate_button(string $page, array $review, string $decision): void
{
    $isApproval = $decision === REVIEW_APPROVED;
    ?>
    <form method="post" action="<?= e($page) ?>">
        <?= csrf_field() ?>
        <input type="hidden" name="id" value="<?= e($review['id']) ?>">
        <input type="hidden" name="version" value="<?= e(review_version($review)) ?>">
        <button type="submit" name="moderate" value="<?= e($decision) ?>" class="btn btn-small <?= $isApproval ? 'btn-approve' : 'btn-danger' ?>"><?= e(t($isApproval ? 'admin_reviews.approve' : 'admin_reviews.reject')) ?></button>
    </form>
    <?php
}

/** Active and past orders in the admin panel. */
function render_admin_orders(array $orders, string $page): void
{
    if ($orders === []) {
        echo '<p class="panel empty">', e(t('admin_orders.none')), '</p>';
        return;
    }
    ?>
    <div class="panel table-scroll">
        <table>
            <thead>
                <tr>
                    <th><?= e(t('common.id')) ?></th>
                    <th><?= e(t('common.user')) ?></th>
                    <th><?= e(t('common.game')) ?></th>
                    <th><?= e(t('common.price')) ?></th>
                    <th><?= e(t('common.card')) ?></th>
                    <th><?= e(t('common.created_changed')) ?></th>
                    <th><?= e(t('common.status')) ?></th>
                    <th><?= e(t('common.cancel')) ?></th>
                </tr>
            </thead>
            <tbody>
                <?php foreach ($orders as $order): ?>
                <tr>
                    <td><?= e($order['id']) ?></td>
                    <td>
                        <strong><?= e($order['username']) ?></strong>
                        <small><?= e($order['email']) ?></small>
                        <small><?= e(t('admin_orders.user_id', ['id' => $order['user_id']])) ?></small>
                    </td>
                    <td>
                        <strong><?= e($order['game_name']) ?></strong>
                        <small><?= e(t('admin_orders.game_id', ['id' => $order['game_id']])) ?></small>
                    </td>
                    <td>₺<?= e($order['game_price']) ?></td>
                    <td class="nowrap">
                        <?= e(masked_card($order['card_last4'])) ?>
                        <small><?= e($order['card_name']) ?></small>
                        <small><?= e($order['exp_date']) ?></small>
                    </td>
                    <td class="dates">
                        <?= e($order['date']) ?>
                        <small><?= e($order['last_edit']) ?></small>
                    </td>
                    <td>
                        <?php if ($order['status'] === ORDER_CANCELLED_BY_USER): ?>
                        <?php render_status($order['status']); ?>
                        <?php else: ?>
                        <form method="post" action="<?= e($page) ?>" class="status-form">
                            <?= csrf_field() ?>
                            <input type="hidden" name="order_id" value="<?= e($order['id']) ?>">
                            <select name="status" aria-label="<?= e(t('common.status')) ?>">
                                <?php foreach (ADMIN_ORDER_STATUSES as $status): ?>
                                <option value="<?= e($status) ?>" <?= $status === $order['status'] ? 'selected' : '' ?>><?= e(status_text($status)) ?></option>
                                <?php endforeach; ?>
                            </select>
                            <button type="submit" name="update_status" value="1" class="btn btn-small"><?= e(t('common.update')) ?></button>
                        </form>
                        <?php endif; ?>
                    </td>
                    <td><?php render_post_button($page, 'delete', $order['id'], t('common.cancel')); ?></td>
                </tr>
                <?php endforeach; ?>
            </tbody>
        </table>
    </div>
    <?php
}

/** The update and delete actions of both admin order pages. */
function handle_admin_order_form(string $page): void
{
    if (isset($_POST['delete'])) {
        handle_form(fn() => delete_order(post_id('delete')), t('admin_orders.deleted'), $page);
    }
    if (isset($_POST['update_status'])) {
        handle_form(
            fn() => set_order_status(post_id('order_id'), post_string('status')),
            t('admin_orders.updated'),
            $page
        );
    }
}
