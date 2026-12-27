<?php
require __DIR__ . '/includes/bootstrap.php';
$user = current_user();
$games = db_all('SELECT * FROM games');
render_store_header(t('home.title'), 'index.php', $user);
?>
<?php if (!is_searching()): ?>
        <section class="hero">
            <div class="wrap hero-layout">
                <div class="hero-text">
                    <h1><?= e(t('home.headline')) ?></h1>
                    <p><?= e(t('home.intro')) ?></p>
                    <a class="btn btn-large" href="games.php"><?= e(t('home.browse')) ?></a>
                </div>
                <div class="hero-covers" aria-hidden="true">
                    <?php foreach (array_slice($games, 0, 3) as $game) { render_cover($game); } ?>
                </div>
            </div>
        </section>
<?php endif; ?>
        <section class="wrap showcase" aria-label="<?= e(t('nav.games')) ?>">
            <div class="section-head">
                <h2><?= e(t('nav.games')) ?></h2>
                <div class="slider-buttons">
                    <button type="button" class="slider-button" data-slide="-1" aria-label="<?= e(t('home.previous')) ?>">&#8249;</button>
                    <button type="button" class="slider-button" data-slide="1" aria-label="<?= e(t('home.next')) ?>">&#8250;</button>
                </div>
            </div>
            <div class="slider" tabindex="0" aria-label="<?= e(t('nav.games')) ?>">
                <?php foreach ($games as $game) { render_game_card($game, $user); } ?>
            </div>
        </section>
<?php render_store_footer(['js/slider.js']);
