<?php
require __DIR__ . '/includes/bootstrap.php';

$error = null;
$username = '';
if (is_post()) {
    $username = post_string('username');
    try {
        login('user', $username, post_string('password'));
        db_run('UPDATE users SET last_login = NOW() WHERE id = ?', [$_SESSION['id']]);
        redirect('index.php');
    } catch (UserError $e) {
        $error = $e->getMessage();
    }
}
render_store_header(t('auth.login'), 'login.php', current_user(), false);
?>
        <section class="wrap auth-page">
            <div class="panel auth-card">
                <?php render_auth_head(t('auth.login')); ?>
                <?php render_message($error); ?>
                <form method="post" action="login.php">
                    <?= csrf_field() ?>
                    <div class="field">
                        <label for="username"><?= e(t('account.username')) ?></label>
                        <input type="text" id="username" name="username" value="<?= e($username) ?>" autocomplete="username" required>
                    </div>
                    <div class="field">
                        <label for="password"><?= e(t('account.password')) ?></label>
                        <input type="password" id="password" name="password" autocomplete="current-password" required>
                    </div>
                    <button type="submit" class="btn btn-block"><?= e(t('auth.login')) ?></button>
                </form>
                <p class="auth-switch"><?= e(t('auth.no_account')) ?> <a href="register.php"><?= e(t('auth.register')) ?></a></p>
            </div>
        </section>
<?php render_store_footer();
