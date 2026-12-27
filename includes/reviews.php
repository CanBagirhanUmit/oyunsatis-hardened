<?php
/* Game ratings and reviews: the rules, moderation, and the section on the game pages. */
declare(strict_types=1);

const REVIEW_MAX_LENGTH = 1000;

const REVIEW_PENDING = 'pending';
const REVIEW_APPROVED = 'approved';     // the only status that visitors see
const REVIEW_REJECTED = 'rejected';

// Every status there is, with its translation key.
const REVIEW_STATUS_TEXTS = [
    REVIEW_PENDING => 'reviews.status.pending',
    REVIEW_APPROVED => 'reviews.status.approved',
    REVIEW_REJECTED => 'reviews.status.rejected',
];

// Why a review is rejected: reviews.moderation_reason, NULL for any other status.
const REASON_AUTO_FILTER = 'auto_filter';
const REASON_ADMIN = 'admin_rejected';

/** Reads and validates the posted rating and comment. */
function parse_review(): array
{
    $rating = filter_var(post_string('rating'), FILTER_VALIDATE_INT, ['options' => ['min_range' => 1, 'max_range' => 5]]);
    if ($rating === false) {
        throw new UserError(t('reviews.bad_rating'));
    }
    // Browsers send line breaks as two characters but count them as one.
    $comment = trim(str_replace("\r\n", "\n", post_string('comment')));
    if ($comment === '' || mb_strlen($comment) > REVIEW_MAX_LENGTH) {
        throw new UserError(t('reviews.bad_comment', ['max' => REVIEW_MAX_LENGTH]));
    }
    return ['rating' => $rating, 'comment' => $comment];
}

/**
 * The save and delete actions of a game page. The review is always the one that
 * the logged-in customer wrote for this game; no review id is read from the form.
 */
function handle_review_form(string $page, ?array $game): never
{
    $user = require_login();
    $isDelete = isset($_POST['delete_review']);
    handle_form(function () use ($game, $user, $isDelete): void {
        if ($game === null) {
            throw new UserError(t('shop.game_not_found'));
        }
        if ($isDelete) {
            delete_own_review($user['id'], $game['id']);
            flash(t('reviews.deleted_own'));
        } elseif (save_own_review($user['id'], $game['id']) === REVIEW_REJECTED) {
            flash(t('reviews.saved_rejected'), 'warning');
        } else {
            flash(t('reviews.saved_pending'), 'info');
        }
    }, null, $page . '#reviews');
}

/**
 * Creates the customer's review of this game, or updates the one they have. Only
 * for customers with a shipped order of it; the page hiding its form is not enough.
 *
 * Every save is moderated from the start, so an approved review cannot be edited
 * into something else. Returns the new status, which is never read from the form.
 */
function save_own_review(int $userId, int $gameId): string
{
    if (!has_shipped_order($userId, $gameId)) {
        throw new UserError(t('reviews.locked', ['status' => status_text(ORDER_SHIPPED)]));
    }
    $review = parse_review();
    $blocked = is_blocked_text($review['comment']);
    $status = $blocked ? REVIEW_REJECTED : REVIEW_PENDING;
    db_run(
        'INSERT INTO reviews (game_id, user_id, rating, comment, status, moderation_reason) VALUES (?, ?, ?, ?, ?, ?)
         ON DUPLICATE KEY UPDATE rating = VALUES(rating), comment = VALUES(comment), status = VALUES(status),
                                 moderation_reason = VALUES(moderation_reason), updated_at = NOW()',
        [$gameId, $userId, $review['rating'], $review['comment'], $status, $blocked ? REASON_AUTO_FILTER : null]
    );
    return $status;
}

function delete_own_review(int $userId, int $gameId): void
{
    if (db_run('DELETE FROM reviews WHERE game_id = ? AND user_id = ?', [$gameId, $userId]) === 0) {
        throw new UserError(t('reviews.not_found'));
    }
}

/** The public reviews of a game with their authors' names, newest first. */
function approved_reviews(int $gameId): array
{
    return db_all(
        'SELECT r.*, u.username FROM reviews r JOIN users u ON u.id = r.user_id
         WHERE r.game_id = ? AND r.status = ? ORDER BY r.created_at DESC, r.id DESC',
        [$gameId, REVIEW_APPROVED]
    );
}

/** The customer's own review of a game in any status, or null. */
function own_review(int $userId, int $gameId): ?array
{
    return db_row('SELECT * FROM reviews WHERE game_id = ? AND user_id = ?', [$gameId, $userId]);
}

/* ---- Moderation by an admin ---- */

/** The value if it names a review status, otherwise null. */
function parse_review_status(string $value): ?string
{
    return isset(REVIEW_STATUS_TEXTS[$value]) ? $value : null;
}

/** How many reviews there are in each status. */
function review_counts(): array
{
    $counts = db_all('SELECT status, COUNT(*) AS total FROM reviews GROUP BY status');
    return array_column($counts, 'total', 'status') + array_fill_keys(array_keys(REVIEW_STATUS_TEXTS), 0);
}

/** Identifies what a review says, so that a decision applies to the text the admin has read. */
function review_version(array $review): string
{
    return hash('sha256', $review['rating'] . "\n" . $review['comment']);
}

/**
 * Locks a review for an admin's change. Refused if its author has changed it since the
 * admin's page was loaded: a new text has not been read yet, and an old one was withdrawn.
 */
function lock_review(int $id, string $version): array
{
    $review = db_row('SELECT * FROM reviews WHERE id = ? FOR UPDATE', [$id])
        ?? throw new UserError(t('reviews.not_found'));
    if (!hash_equals(review_version($review), $version)) {
        throw new UserError(t('admin_reviews.changed_meanwhile'));
    }
    return $review;
}

/** Approves or rejects the given version of a review, whatever its status was. */
function moderate_review(int $id, string $status, string $version): void
{
    if (!in_array($status, [REVIEW_APPROVED, REVIEW_REJECTED], true)) {
        throw new UserError(t('error.invalid_request'));
    }
    db_transaction(function () use ($id, $status, $version): void {
        set_review_status(lock_review($id, $version), $status);
    });
}

/** Saves the admin's edit form. Without a status in it, the review keeps the one it has. */
function admin_update_review(int $id, string $version): void
{
    $edited = parse_review();
    $status = parse_review_status(post_string('status'));
    if ($status === null && isset($_POST['status'])) {
        throw new UserError(t('error.invalid_request'));
    }
    db_transaction(function () use ($id, $version, $edited, $status): void {
        $review = lock_review($id, $version);
        db_run(
            'UPDATE reviews SET rating = ?, comment = ?, updated_at = NOW() WHERE id = ?',
            [$edited['rating'], $edited['comment'], $id]
        );
        set_review_status($review, $status ?? $review['status']);
    });
}

/** A review that stays rejected keeps its reason. */
function set_review_status(array $review, string $status): void
{
    $reason = $status === REVIEW_REJECTED ? $review['moderation_reason'] ?? REASON_ADMIN : null;
    db_run('UPDATE reviews SET status = ?, moderation_reason = ? WHERE id = ?', [$status, $reason, $review['id']]);
}

/* ---- The section on the game pages ---- */

/** The reviews section of a game page: average, form (or why there is none) and list. */
function render_reviews(string $page, array $game, ?array $user): void
{
    $reviews = approved_reviews($game['id']);
    $canReview = $user !== null && has_shipped_order($user['id'], $game['id']);
    $own = $user === null ? null : own_review($user['id'], $game['id']);
    ?>
    <section class="panel reviews" id="reviews" aria-labelledby="reviews-title">
        <div class="reviews-head">
            <h2 id="reviews-title"><?= e(t('reviews.title')) ?></h2>
            <?php if ($reviews !== []): ?>
            <?php $average = array_sum(array_column($reviews, 'rating')) / count($reviews); ?>
            <p class="reviews-average">
                <?php render_stars((int) round($average)); ?>
                <strong><?= e(number_format($average, 1, t('format.decimal'), '')) ?> / 5</strong>
                <span class="reviews-count"><?= e(t_count('reviews.count', count($reviews))) ?></span>
            </p>
            <?php endif; ?>
        </div>
        <?php render_message(); ?>
        <?php match (true) {
            $user === null => render_review_login(),
            $canReview => render_review_form($page, $own),
            default => render_review_lock($page, $own),
        }; ?>
        <?php if ($reviews === []): ?>
        <p class="empty"><?= e(t('reviews.none') . ($canReview && $own === null ? ' ' . t('reviews.be_first') : '')) ?></p>
        <?php else: ?>
        <ul class="review-list">
            <?php foreach ($reviews as $review) { render_review($review, $review['id'] === ($own['id'] ?? null)); } ?>
        </ul>
        <?php endif; ?>
    </section>
    <?php
}

function render_review_login(): void
{
    ?>
        <p class="review-login"><?= e(t('reviews.login_before')) ?> <a href="login.php"><?= e(t('reviews.login_link')) ?></a>
            <?= e(t('reviews.login_or')) ?> <a href="register.php"><?= e(t('reviews.register_link')) ?></a><?= e(t('reviews.login_after')) ?></p>
    <?php
}

/** Writes a new review, or edits $own if the customer already has one. */
function render_review_form(string $page, ?array $own): void
{
    ?>
        <div class="review-editor">
            <h3><?= e(t($own === null ? 'reviews.write' : 'reviews.edit_own')) ?></h3>
            <?php if ($own !== null) { render_own_review_status($own); } ?>
            <form method="post" action="<?= e($page) ?>" id="review-form">
                <?= csrf_field() ?>
                <?php render_review_fields($own); ?>
            </form>
            <div class="form-actions">
                <button type="submit" form="review-form" name="save_review" value="1" class="btn"><?= e(t($own === null ? 'reviews.submit' : 'common.update')) ?></button>
                <?php if ($own !== null) { render_review_delete($page); } ?>
            </div>
        </div>
    <?php
}

/**
 * Shown instead of the form until an order for this game is shipped. A review
 * from an order that has since been changed can still be deleted by its author.
 */
function render_review_lock(string $page, ?array $own): void
{
    ?>
        <div class="review-lock">
            <?php render_icon('lock'); ?>
            <div>
                <strong><?= e(t('reviews.locked_title')) ?></strong>
                <p><?= e(t('reviews.locked', ['status' => status_text(ORDER_SHIPPED)])) ?></p>
                <?php if ($own !== null) { render_own_review_status($own); } ?>
            </div>
            <?php if ($own !== null) { render_review_delete($page); } ?>
        </div>
    <?php
}

/** Tells the author whether the review is waiting, published or rejected, and what that means. */
function render_own_review_status(array $own): void
{
    $hint = match ($own['status']) {
        REVIEW_PENDING => 'reviews.hint.pending',
        REVIEW_APPROVED => 'reviews.hint.approved',
        REVIEW_REJECTED => $own['moderation_reason'] === REASON_AUTO_FILTER ? 'reviews.hint.auto_filter' : 'reviews.hint.rejected',
    };
    ?>
            <p class="review-status"><?php render_review_status($own['status']); ?> <span><?= e(t($hint)) ?></span></p>
    <?php
}

function render_review_delete(string $page): void
{
    ?>
                <form method="post" action="<?= e($page) ?>" data-confirm="<?= e(t('reviews.confirm_delete_own')) ?>">
                    <?= csrf_field() ?>
                    <button type="submit" name="delete_review" value="1" class="btn btn-danger"><?= e(t('common.delete')) ?></button>
                </form>
    <?php
}

/** The star rating and comment inputs, shared by the game pages and the admin panel. */
function render_review_fields(?array $review): void
{
    ?>
                <fieldset class="star-input">
                    <legend><?= e(t('reviews.rating')) ?></legend>
                    <?php for ($i = 1; $i <= 5; $i++): ?>
                    <label title="<?= e(t_count('reviews.star', $i)) ?>"><input type="radio" name="rating" value="<?= $i ?>" class="sr-only" required<?= $i === ($review['rating'] ?? null) ? ' checked' : '' ?>><?php render_icon('star'); ?><span class="sr-only"><?= e(t_count('reviews.star', $i)) ?></span></label>
                    <?php endfor; ?>
                </fieldset>
                <div class="field">
                    <label for="comment"><?= e(t('reviews.comment')) ?></label>
                    <textarea id="comment" name="comment" rows="4" maxlength="<?= REVIEW_MAX_LENGTH ?>" required><?= e($review['comment'] ?? '') ?></textarea>
                </div>
    <?php
}

function render_review(array $review, bool $isOwn): void
{
    ?>
            <li class="review">
                <div class="review-head">
                    <strong><?= e($review['username']) ?></strong>
                    <?php if ($isOwn): ?><span class="badge badge-own"><?= e(t('reviews.yours')) ?></span><?php endif; ?>
                    <?php render_stars($review['rating']); ?>
                    <time datetime="<?= e(substr($review['created_at'], 0, 10)) ?>"><?= e(date(t('format.date'), strtotime($review['created_at']))) ?></time>
                    <?php if ($review['updated_at'] !== $review['created_at']): ?><span class="review-edited"><?= e(t('reviews.edited')) ?></span><?php endif; ?>
                </div>
                <p class="review-text"><?= e($review['comment']) ?></p>
            </li>
    <?php
}

function render_stars(int $rating): void
{
    echo '<span class="stars" role="img" aria-label="', e(t('reviews.stars_label', ['rating' => $rating])), '">';
    for ($i = 1; $i <= 5; $i++) {
        echo '<span class="', $i <= $rating ? 'star-on' : 'star-off', '">';
        render_icon('star');
        echo '</span>';
    }
    echo '</span>';
}
