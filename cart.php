<?php
require __DIR__ . '/includes/bootstrap.php';
$user = require_login();

if (is_post()) {
    try {
        if (isset($_POST['delete'])) {
            cart_remove_one(post_id('game_id'));
        } elseif (isset($_POST['buy_now'])) {
            cart_add(post_id('game_id'));
        }
    } catch (UserError $e) {
        flash($e->getMessage(), 'error');
    }
    redirect('cart.php');
}
$lines = cart_lines();
render_store_header(t('nav.cart'), 'cart.php', $user);
?>
        <section class="wrap page">
            <h1><?= e(t('nav.cart')) ?></h1>
            <?php render_message(); ?>
            <?php if ($lines === []): ?>
            <div class="panel empty-cart">
                <a class="btn" href="games.php"><?= e(t('cart.empty_link')) ?></a>
            </div>
            <?php else: ?>
            <div class="checkout">
                <div class="panel"><?php render_cart_lines($lines, true); ?></div>
                <aside class="panel summary">
                    <p class="total-price"><?= e(t('cart.total', ['total' => cart_total($lines)])) ?></p>
                    <a class="btn btn-block" href="payment.php"><?= e(t('cart.checkout')) ?></a>
                </aside>
            </div>
            <?php endif; ?>
        </section>
<?php render_store_footer();
