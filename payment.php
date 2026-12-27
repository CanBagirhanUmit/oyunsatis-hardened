<?php
require __DIR__ . '/includes/bootstrap.php';
$user = require_login();

$savedCard = saved_card($user);
$useNewCard = $savedCard === null || post_string('card_source') === 'new';
$error = null;
if (isset($_POST['buy_all'])) {
    try {
        checkout($user, $useNewCard ? parse_new_card() : $savedCard, $useNewCard && isset($_POST['save_card']));
        flash(t('payment.done'));
        redirect('payment.php');
    } catch (UserError $e) {
        // Shown again with the name and date. The number is never sent back.
        $error = $e->getMessage();
    }
}
$typed = ['card_name' => post_string('card_name'), 'card_last4' => '', 'exp_date' => post_string('exp_date')];
$lines = cart_lines();
render_store_header(t('payment.title'), 'payment.php', $user);
?>
        <section class="wrap page">
            <h1><?= e(t('payment.title')) ?></h1>
            <?php render_message($error); ?>
            <form class="checkout" action="payment.php" method="POST">
                <?= csrf_field() ?>
                <div class="checkout-main">
                    <?php if ($lines === []): ?>
                    <div class="panel empty-cart">
                        <a class="btn" href="games.php"><?= e(t('cart.empty_link')) ?></a>
                    </div>
                    <?php else: ?>
                    <div class="panel">
                        <h2><?= e(t('card.info')) ?></h2>
                        <dl class="details">
                            <dt><?= e(t('payment.send_to')) ?></dt>
                            <dd><?= e($user['email']) ?></dd>
                        </dl>
                        <?php if ($savedCard !== null): ?>
                        <div class="choices" role="radiogroup" aria-label="<?= e(t('payment.method')) ?>">
                            <label class="choice">
                                <input type="radio" name="card_source" value="saved"<?= $useNewCard ? '' : ' checked' ?>>
                                <span><?= e(t('payment.saved_card')) ?>
                                    <small><?= e(masked_card($savedCard['card_last4'])) ?> &middot; <?= e($savedCard['card_name']) ?> &middot; <?= e($savedCard['exp_date']) ?></small></span>
                            </label>
                            <label class="choice">
                                <input type="radio" name="card_source" value="new"<?= $useNewCard ? ' checked' : '' ?>>
                                <span><?= e(t('payment.other_card')) ?></span>
                            </label>
                        </div>
                        <?php elseif ($user['card_last4'] !== ''): ?>
                        <p class="hint"><?= e(t('payment.saved_card_unusable', ['card' => masked_card($user['card_last4'])])) ?></p>
                        <?php endif; ?>
                        <!-- js/card-form.js hides this while the saved card is chosen. -->
                        <fieldset class="new-card" id="new-card">
                            <legend class="sr-only"><?= e(t('payment.new_card')) ?></legend>
                            <?php render_card_fields($typed, $savedCard === null); ?>
                            <label class="choice">
                                <input type="checkbox" name="save_card" value="1"<?= isset($_POST['save_card']) ? ' checked' : '' ?>>
                                <span><?= e(t('payment.save_card')) ?>
                                    <small><?= e(t('payment.last_four_only') . ($user['card_last4'] === '' ? '' : ' ' . t('payment.replaces_saved'))) ?></small></span>
                            </label>
                        </fieldset>
                    </div>
                    <div class="panel">
                        <h2><?= e(t('nav.cart')) ?></h2>
                        <?php render_cart_lines($lines, false); ?>
                    </div>
                    <?php endif; ?>
                </div>
                <aside class="panel summary">
                    <p class="total-price"><?= e(t('cart.total', ['total' => cart_total($lines)])) ?></p>
                    <button type="submit" name="buy_all" value="Buy All" class="btn btn-block" <?= $lines === [] ? 'disabled' : '' ?>><?= e(t('payment.submit')) ?></button>
                </aside>
            </form>
        </section>
<?php render_store_footer(['js/card-form.js']);
