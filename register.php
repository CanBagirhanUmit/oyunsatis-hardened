<?php
require __DIR__ . '/includes/bootstrap.php';

$error = null;
if (is_post()) {
    try {
        register_account();
        flash(t('auth.registered'));
        redirect('login.php');
    } catch (UserError $e) {
        $error = $e->getMessage();
    }
}
render_store_header(t('auth.register'), 'register.php', current_user(), false);
?>
        <section class="wrap auth-page">
            <div class="panel auth-card">
                <?php render_auth_head(t('auth.register')); ?>
                <?php render_message($error); ?>
                <form method="POST" action="register.php">
                    <?= csrf_field() ?>
                    <div class="field">
                        <label for="username"><?= e(t('account.username')) ?></label>
                        <input type="text" name="username" id="username" value="<?= e(post_string('username')) ?>"
                            minlength="3" maxlength="20" autocomplete="username" required>
                    </div>
                    <div class="field">
                        <label for="password"><?= e(t('account.password')) ?></label>
                        <input type="password" name="password" id="password" minlength="8" maxlength="72"
                            autocomplete="new-password" required>
                    </div>
                    <div class="field">
                        <label for="email"><?= e(t('account.email')) ?></label>
                        <input type="email" name="email" id="email" value="<?= e(post_string('email')) ?>" maxlength="55"
                            autocomplete="email" required>
                    </div>
                    <button type="submit" class="btn btn-block"><?= e(t('auth.register')) ?></button>
                </form>
                <p class="auth-switch"><?= e(t('auth.have_account')) ?> <a href="login.php"><?= e(t('auth.login')) ?></a></p>
            </div>
        </section>
<?php render_store_footer();
