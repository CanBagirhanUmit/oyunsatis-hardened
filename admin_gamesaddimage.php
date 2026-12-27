<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

if (is_post()) {
    handle_form(function (): void {
        $id = post_id('id');
        $game = db_row('SELECT img FROM games WHERE id = ?', [$id]) ?? throw new UserError(t('shop.game_not_found'));
        replace_image('image', 'uploads', $game['img'], fn(string $img) => db_run(
            'UPDATE games SET img = ? WHERE id = ?',
            [$img, $id]
        ));
    }, t('admin_games.image_updated'), 'admin_gamesaddimage.php');
}
render_admin_header(t('admin_games.image_title'), 'admin_games.php');
?>
        <form class="panel admin-form" method="post" action="admin_gamesaddimage.php" enctype="multipart/form-data">
            <?= csrf_field() ?>
            <div class="field">
                <label for="id"><?= e(t('admin_games.game_id')) ?></label>
                <input type="number" id="id" name="id" min="1" required>
            </div>
            <?php render_image_field('image', t('admin_games.picture'), true); ?>
            <div class="form-actions">
                <button type="submit" class="btn"><?= e(t('common.update')) ?></button>
                <a class="btn btn-ghost" href="admin_games.php"><?= e(t('common.back')) ?></a>
            </div>
        </form>
<?php render_admin_footer();
