<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

$id = parse_id($_POST['id'] ?? $_GET['id'] ?? null);
$game = $id === null ? null : db_row('SELECT * FROM games WHERE id = ?', [$id]);
if ($game === null) {
    redirect('admin_games.php');
}
if (is_post()) {
    handle_form(function () use ($id, $game): void {
        $new = parse_game();
        // Stock is saved as a difference, so copies sold while the form was open stay sold.
        $shown = parse_stock(post_string('stock_shown'));
        $change = $new['quantity'] - ($shown === false ? $game['quantity'] : $shown);
        replace_image('img', 'uploads', $game['img'], fn(string $img) => db_run(
            'UPDATE games SET name = ?, price = ?, link = ?, quantity = GREATEST(0, quantity + ?), img = ? WHERE id = ?',
            [$new['name'], $new['price'], $new['link'], $change, $img, $id]
        ));
    }, t('admin_games.updated'), 'admin_gamesedit.php?id=' . $id);
}
render_admin_header(t('admin_games.edit_title'), 'admin_games.php');
?>
        <form class="panel admin-form" method="post" action="admin_gamesedit.php" enctype="multipart/form-data">
            <?= csrf_field() ?>
            <input type="hidden" name="id" value="<?= e($game['id']) ?>">
            <input type="hidden" name="stock_shown" value="<?= e($game['quantity']) ?>">
            <img class="thumb thumb-large" src="<?= image_url('uploads', $game['img']) ?>" alt="" width="120" height="160">
            <?php render_game_fields($game); ?>
            <?php render_image_field('img', t('admin_games.picture')); ?>
            <div class="form-actions">
                <button type="submit" class="btn"><?= e(t('common.update')) ?></button>
                <a class="btn btn-ghost" href="admin_games.php"><?= e(t('common.back')) ?></a>
            </div>
        </form>
<?php render_admin_footer();
