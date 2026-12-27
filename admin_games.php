<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

if (isset($_POST['delete'])) {
    handle_form(function (): void {
        $id = post_id('delete');
        $game = db_row('SELECT img FROM games WHERE id = ?', [$id]);
        db_run('DELETE FROM games WHERE id = ?', [$id]);
        delete_uploaded_image('uploads', $game['img'] ?? null);
    }, t('admin_games.deleted'), 'admin_games.php');
}
if (is_post()) {
    handle_form(function (): void {
        $game = parse_game();
        replace_image('img', 'uploads', '', function (string $img) use ($game): void {
            if ($img === '') {
                throw new UserError(t('admin_games.image_required'));
            }
            db_run(
                'INSERT INTO games (name, price, link, quantity, img) VALUES (?, ?, ?, ?, ?)',
                [$game['name'], $game['price'], $game['link'], $game['quantity'], $img]
            );
        });
    }, t('admin_games.added'), 'admin_games.php');
}
$games = db_all('SELECT * FROM games ORDER BY id');
render_admin_header(t('admin.games'), 'admin_games.php');
?>
        <div class="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th><?= e(t('common.id')) ?></th>
                        <th><?= e(t('admin_games.image')) ?></th>
                        <th><?= e(t('admin_games.name')) ?></th>
                        <th><?= e(t('admin_games.price')) ?></th>
                        <th><?= e(t('common.link')) ?></th>
                        <th><?= e(t('admin_games.quantity')) ?></th>
                        <th><?= e(t('common.edit')) ?></th>
                        <th><?= e(t('common.delete')) ?></th>
                    </tr>
                </thead>
                <tbody>
                    <?php foreach ($games as $game): ?>
                    <tr>
                        <td><?= e($game['id']) ?></td>
                        <td><img class="thumb" src="<?= image_url('uploads', $game['img']) ?>" alt="" width="48" height="64"></td>
                        <td><strong><?= e($game['name']) ?></strong></td>
                        <td>₺<?= e($game['price']) ?></td>
                        <td><?= e($game['link']) ?></td>
                        <td><?= e($game['quantity']) ?></td>
                        <td><a class="btn btn-ghost btn-small" href="admin_gamesedit.php?id=<?= e($game['id']) ?>"><?= e(t('common.edit')) ?></a></td>
                        <td><?php render_post_button('admin_games.php', 'delete', $game['id'], t('common.delete'), t('admin_games.confirm_delete')); ?></td>
                    </tr>
                    <?php endforeach; ?>
                    <?php if ($games === []): ?>
                    <tr>
                        <td colspan="8"><?= e(t('admin_games.none')) ?></td>
                    </tr>
                    <?php endif; ?>
                </tbody>
            </table>
        </div>
        <form class="panel admin-form" method="post" action="admin_games.php" enctype="multipart/form-data">
            <?= csrf_field() ?>
            <h2><?= e(t('admin_games.add_title')) ?></h2>
            <?php render_game_fields(['name' => '', 'price' => '', 'link' => '', 'quantity' => '']); ?>
            <?php render_image_field('img', t('admin_games.picture'), true); ?>
            <div class="form-actions"><button type="submit" class="btn"><?= e(t('admin_games.add')) ?></button></div>
        </form>
<?php render_admin_footer();
