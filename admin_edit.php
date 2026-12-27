<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

$id = parse_id($_POST['id'] ?? $_GET['id'] ?? null);
$user = $id === null ? null : db_row('SELECT * FROM users WHERE id = ?', [$id]);
if ($user === null) {
    redirect('admin_users.php');
}
if (is_post()) {
    handle_form(fn() => update_account($user), t('admin_users.updated'), 'admin_edit.php?id=' . $id);
}
render_admin_header(t('admin_users.edit_title'), 'admin_users.php');
?>
        <form class="panel admin-form" method="post" action="admin_edit.php" enctype="multipart/form-data">
            <?= csrf_field() ?>
            <input type="hidden" name="id" value="<?= e($user['id']) ?>">
            <img class="avatar" src="<?= image_url('useruploads', $user['img']) ?>" alt="<?= e(t('account.picture')) ?>" width="88" height="88">
            <?php render_account_fields($user); ?>
            <?php render_card_fields($user); ?>
            <div class="form-actions">
                <button type="submit" class="btn"><?= e(t('common.update')) ?></button>
                <a class="btn btn-ghost" href="admin_users.php"><?= e(t('common.back')) ?></a>
            </div>
        </form>
<?php render_admin_footer(['js/card-form.js']);
