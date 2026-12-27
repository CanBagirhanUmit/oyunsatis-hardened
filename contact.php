<?php
require __DIR__ . '/includes/bootstrap.php';
$user = current_user();

$error = null;
$name = $email = $message = '';
if (is_post()) {
    $name = trim(post_string('name'));
    $email = trim(post_string('email'));
    $message = trim(post_string('message'));
    try {
        if ($name === '' || mb_strlen($name) > 55) {
            throw new UserError(t('contact.bad_name'));
        }
        valid_email($email);
        if ($message === '' || mb_strlen($message) > 500) {
            throw new UserError(t('contact.bad_message'));
        }
        db_run('INSERT INTO contacts (name, email, message) VALUES (?, ?, ?)', [$name, $email, $message]);
        flash(t('contact.sent'));
        redirect('contact.php');
    } catch (UserError $e) {
        $error = $e->getMessage();
    }
}
render_store_header(t('nav.contact'), 'contact.php', $user);
?>
        <section class="wrap page page-narrow">
            <form class="panel" action="contact.php" method="POST">
                <?= csrf_field() ?>
                <h1><?= e(t('nav.contact')) ?></h1>
                <?php render_message($error); ?>
                <p><?= e(t('contact.intro')) ?></p>
                <div class="field">
                    <label for="name"><?= e(t('contact.name')) ?></label>
                    <input type="text" id="name" name="name" value="<?= e($name) ?>" maxlength="55" autocomplete="name" required>
                </div>
                <div class="field">
                    <label for="email"><?= e(t('contact.email')) ?></label>
                    <input type="email" id="email" name="email" value="<?= e($email) ?>" maxlength="55" autocomplete="email" required>
                </div>
                <div class="field">
                    <label for="message"><?= e(t('contact.message')) ?></label>
                    <textarea id="message" name="message" rows="6" maxlength="500" required><?= e($message) ?></textarea>
                </div>
                <button type="submit" class="btn"><?= e(t('contact.submit')) ?></button>
            </form>
        </section>
<?php render_store_footer();
