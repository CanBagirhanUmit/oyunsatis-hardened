<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

if (isset($_POST['delete'])) {
    handle_form(function (): void {
        $id = post_id('delete');
        $user = db_row('SELECT img FROM users WHERE id = ?', [$id]);
        db_run('DELETE FROM users WHERE id = ?', [$id]);
        delete_uploaded_image('useruploads', $user['img'] ?? null);
    }, t('admin_users.deleted'), 'admin_users.php');
}
if (is_post()) {
    handle_form(admin_create_account(...), t('admin_users.added'), 'admin_users.php');
}
$users = db_all('SELECT * FROM users ORDER BY id');
render_admin_header(t('admin.users'), 'admin_users.php');
?>
        <?php if ($users === []): ?>
        <p class="panel empty"><?= e(t('admin_users.none')) ?></p>
        <?php else: ?>
        <div class="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th><?= e(t('common.id')) ?></th>
                        <th><?= e(t('common.user')) ?></th>
                        <th><?= e(t('common.card')) ?></th>
                        <th><?= e(t('admin_users.created_edited')) ?></th>
                        <th><?= e(t('admin_users.login_logout')) ?></th>
                        <th><?= e(t('common.edit')) ?></th>
                        <th><?= e(t('common.delete')) ?></th>
                    </tr>
                </thead>
                <tbody>
                    <?php foreach ($users as $user): ?>
                    <tr>
                        <td><?= e($user['id']) ?></td>
                        <td>
                            <div class="user-cell">
                                <img class="avatar" src="<?= image_url('useruploads', $user['img']) ?>" alt="" width="40" height="40">
                                <div>
                                    <strong><?= e($user['username']) ?></strong>
                                    <small><?= e($user['email']) ?></small>
                                </div>
                            </div>
                        </td>
                        <td class="nowrap">
                            <?= e(masked_card($user['card_last4']) ?: '-') ?>
                            <small><?= e($user['card_name']) ?></small>
                            <small><?= e($user['exp_date']) ?></small>
                        </td>
                        <td class="dates"><?= e($user['date']) ?><small><?= e($user['last_edit']) ?></small></td>
                        <td class="dates"><?= e($user['last_login']) ?><small><?= e($user['logout']) ?></small></td>
                        <td><a href="admin_edit.php?id=<?= e($user['id']) ?>" class="btn btn-ghost btn-small"><?= e(t('common.edit')) ?></a></td>
                        <td><?php render_post_button('admin_users.php', 'delete', $user['id'], t('common.delete'), t('admin_users.confirm_delete')); ?></td>
                    </tr>
                    <?php endforeach; ?>
                </tbody>
            </table>
        </div>
        <?php endif; ?>
        <form class="panel admin-form" method="post" action="admin_users.php" enctype="multipart/form-data">
            <?= csrf_field() ?>
            <?php $empty = ['username' => '', 'email' => '', 'card_name' => '', 'card_last4' => '', 'exp_date' => '']; ?>
            <h2><?= e(t('admin_users.add_title')) ?></h2>
            <?php render_account_fields($empty, true); ?>
            <?php render_card_fields($empty); ?>
            <div class="form-actions"><button type="submit" class="btn"><?= e(t('admin_users.add')) ?></button></div>
        </form>
<?php render_admin_footer(['js/card-form.js']);
