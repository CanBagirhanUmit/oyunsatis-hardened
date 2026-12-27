<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();
$counts = db_row(
    'SELECT (SELECT COUNT(*) FROM users) AS `admin_users.php`,
            (SELECT COUNT(*) FROM games) AS `admin_games.php`,
            (SELECT COUNT(*) FROM reviews) AS `admin_reviews.php`,
            (SELECT COUNT(*) FROM contacts) AS `admin_contacts.php`,
            (SELECT COUNT(*) FROM orders WHERE status = ?) AS `admin_orders.php`,
            (SELECT COUNT(*) FROM orders WHERE status <> ?) AS `admin_ordersold.php`',
    [ORDER_PENDING, ORDER_PENDING]
);
$labels = ADMIN_NAV;
// The queue comes first: it is the one that waits for somebody.
$queue = 'admin_reviews.php?status=' . REVIEW_PENDING;
$labels[$queue] = 'admin.reviews_pending';
$counts = [$queue => review_counts()[REVIEW_PENDING]] + $counts;
render_admin_header(t('admin.panel'), 'admin.php');
?>
        <div class="stats">
            <?php foreach ($counts as $href => $count): ?>
            <a class="panel stat<?= $href === $queue && $count > 0 ? ' stat-waiting' : '' ?>" href="<?= e($href) ?>">
                <strong><?= e($count) ?></strong>
                <span><?= e(t($labels[$href])) ?></span>
            </a>
            <?php endforeach; ?>
        </div>
<?php render_admin_footer();
