<?php
require __DIR__ . '/includes/bootstrap.php';
render_store_header(t('nav.about'), 'about.php', current_user());
?>
        <section class="wrap page">
            <div class="panel about">
                <img src="photos/logo.png" alt="" width="256" height="182">
                <div>
                    <h1><?= e(t('nav.about')) ?></h1>
                    <?php foreach (t_list('about.body') as $paragraph): ?>
                    <p><?= e($paragraph) ?></p>
                    <?php endforeach; ?>
                </div>
            </div>
        </section>
<?php render_store_footer();
