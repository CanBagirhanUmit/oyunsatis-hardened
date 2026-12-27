<?php
require __DIR__ . '/includes/bootstrap.php';
$user = current_user();
$gameId = parse_id($_GET['game_id'] ?? null);
$games = $gameId === null
    ? db_all('SELECT * FROM games')
    : db_all('SELECT * FROM games WHERE id = ?', [$gameId]);
render_store_header(t('nav.games'), 'games.php', $user);
?>
<?php if (!is_searching()): ?>
        <section class="wrap page">
            <h1><?= e(t('nav.games')) ?></h1>
            <div class="games">
                <?php foreach ($games as $game) { render_game_card($game, $user); } ?>
            </div>
        </section>
<?php endif; ?>
<?php render_store_footer();
