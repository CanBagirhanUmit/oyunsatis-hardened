<?php
require __DIR__ . '/includes/bootstrap.php';

$error = null;
if (is_post()) {
    try {
        login('admin', post_string('username'), post_string('password'));
        redirect('admin.php');
    } catch (UserError $e) {
        $error = $e->getMessage();
    }
}
render_head(t('auth.admin_login'), 'store');
?>
    <main class="site-main auth-page">
        <div class="panel auth-card">
            <?php render_auth_head(t('auth.admin_login')); ?>
            <?php render_message($error); ?>
            <form method="POST" action="admin_login.php">
                <?= csrf_field() ?>
                <div class="field">
                    <label for="username"><?= e(t('account.username')) ?></label>
                    <input type="text" id="username" name="username" autocomplete="username" required>
                </div>
                <div class="field">
                    <label for="password"><?= e(t('account.password')) ?></label>
                    <input type="password" id="password" name="password" autocomplete="current-password" required>
                </div>
                <button type="submit" name="login" value="1" class="btn btn-block"><?= e(t('auth.login')) ?></button>
            </form>
        </div>
    </main>
<?php render_page_end();
