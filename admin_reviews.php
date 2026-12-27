<?php
require __DIR__ . '/includes/bootstrap.php';
require_admin();

// ?status= selects a tab, null shows all. The forms post to the same tab and return to it.
$filter = parse_review_status(get_string('status'));
$page = 'admin_reviews.php' . ($filter === null ? '' : "?status=$filter");

if (isset($_POST['delete'])) {
    handle_form(function (): void {
        if (db_run('DELETE FROM reviews WHERE id = ?', [post_id('delete')]) === 0) {
            throw new UserError(t('reviews.not_found'));
        }
    }, t('admin_reviews.deleted'), $page);
}
if (isset($_POST['moderate'])) {
    $decision = post_string('moderate');
    handle_form(
        fn() => moderate_review(post_id('id'), $decision, post_string('version')),
        t($decision === REVIEW_APPROVED ? 'admin_reviews.approved' : 'admin_reviews.rejected'),
        $page
    );
}
if (is_post()) {
    handle_form(fn() => admin_update_review(post_id('id'), post_string('version')), t('admin_reviews.updated'), $page);
}

$select = 'SELECT r.*, u.username, u.email, g.name AS game_name
           FROM reviews r JOIN users u ON u.id = r.user_id JOIN games g ON g.id = r.game_id ';
$order = ' ORDER BY r.created_at DESC, r.id DESC';
$reviews = $filter === null ? db_all($select . $order) : db_all($select . 'WHERE r.status = ?' . $order, [$filter]);
// ?id= opens one review in the edit form.
$editing = db_row($select . 'WHERE r.id = ?', [parse_id($_GET['id'] ?? null) ?? 0]);

$counts = review_counts();
$tabs = ['admin_reviews.php' => ['admin_reviews.all', array_sum($counts)]];
foreach (REVIEW_STATUS_TEXTS as $status => $label) {
    $tabs["admin_reviews.php?status=$status"] = [$label, $counts[$status]];
}
render_admin_header(t('admin.reviews'), 'admin_reviews.php');
?>
        <nav class="tabs" aria-label="<?= e(t('admin_reviews.filter')) ?>">
            <?php foreach ($tabs as $href => [$label, $count]): ?>
            <a href="<?= e($href) ?>"<?= $href === $page ? ' aria-current="page"' : '' ?>><?= e(t($label)) ?> <span class="tab-count"><?= e($count) ?></span></a>
            <?php endforeach; ?>
        </nav>
        <?php if ($editing !== null): ?>
        <form class="panel admin-form" method="post" action="<?= e($page) ?>">
            <?= csrf_field() ?>
            <input type="hidden" name="id" value="<?= e($editing['id']) ?>">
            <input type="hidden" name="version" value="<?= e(review_version($editing)) ?>">
            <h2><?= e(t('admin_reviews.edit_title')) ?></h2>
            <p class="hint"><?= e($editing['game_name']) ?> &middot; <?= e($editing['username']) ?></p>
            <?php render_review_fields($editing); ?>
            <div class="field">
                <label for="status"><?= e(t('common.status')) ?></label>
                <select id="status" name="status">
                    <?php foreach (REVIEW_STATUS_TEXTS as $status => $label): ?>
                    <option value="<?= e($status) ?>"<?= $status === $editing['status'] ? ' selected' : '' ?>><?= e(t($label)) ?></option>
                    <?php endforeach; ?>
                </select>
            </div>
            <div class="form-actions">
                <button type="submit" class="btn"><?= e(t('common.update')) ?></button>
                <a class="btn btn-ghost" href="<?= e($page) ?>"><?= e(t('admin_reviews.discard')) ?></a>
            </div>
        </form>
        <?php endif; ?>
        <?php if ($reviews === []): ?>
        <p class="panel empty"><?= e(t('admin_reviews.none')) ?></p>
        <?php else: ?>
        <div class="panel table-scroll">
            <table>
                <thead>
                    <tr>
                        <th><?= e(t('common.id')) ?></th>
                        <th><?= e(t('common.game')) ?></th>
                        <th><?= e(t('common.user')) ?></th>
                        <th><?= e(t('reviews.comment')) ?></th>
                        <th><?= e(t('common.status')) ?></th>
                        <th><?= e(t('admin_reviews.actions')) ?></th>
                    </tr>
                </thead>
                <tbody>
                    <?php foreach ($reviews as $review): ?>
                    <tr>
                        <td><?= e($review['id']) ?></td>
                        <td><strong><?= e($review['game_name']) ?></strong></td>
                        <td><strong><?= e($review['username']) ?></strong><small><?= e($review['email']) ?></small></td>
                        <td class="review-cell">
                            <div class="review-meta">
                                <?php render_stars($review['rating']); ?>
                                <span class="dates"><?= e($review['created_at']) ?></span>
                                <?php if ($review['updated_at'] !== $review['created_at']): ?><span class="dates"><?= e($review['updated_at'] . ' ' . t('reviews.edited')) ?></span><?php endif; ?>
                            </div>
                            <p class="review-text"><?= e($review['comment']) ?></p>
                        </td>
                        <td class="nowrap">
                            <?php render_review_status($review['status']); ?>
                            <?php if ($review['status'] === REVIEW_REJECTED): ?>
                            <small><?= e(t($review['moderation_reason'] === REASON_AUTO_FILTER ? 'admin_reviews.source.auto_filter' : 'admin_reviews.source.admin')) ?></small>
                            <?php endif; ?>
                        </td>
                        <td>
                            <div class="review-actions">
                                <?php if ($review['status'] !== REVIEW_APPROVED) { render_moderate_button($page, $review, REVIEW_APPROVED); } ?>
                                <?php if ($review['status'] !== REVIEW_REJECTED) { render_moderate_button($page, $review, REVIEW_REJECTED); } ?>
                                <a class="btn btn-ghost btn-small" href="<?= e('admin_reviews.php?' . http_build_query(['status' => $filter, 'id' => $review['id']])) ?>"><?= e(t('common.edit')) ?></a>
                                <?php render_post_button($page, 'delete', $review['id'], t('common.delete'), t('admin_reviews.confirm_delete')); ?>
                            </div>
                        </td>
                    </tr>
                    <?php endforeach; ?>
                </tbody>
            </table>
        </div>
        <?php endif; ?>
<?php render_admin_footer();
