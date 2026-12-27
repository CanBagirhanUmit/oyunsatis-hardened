<?php
/* Games, cart, checkout and orders. */
declare(strict_types=1);

const ORDER_PENDING = 'Beklemede';
const ORDER_SHIPPED = 'Gönderildi';
const ORDER_OUT_OF_STOCK = 'İptal Edildi (Stokta Kalmadı)';
const ORDER_CANCELLED_BY_USER = 'Sipariş Kullanıcı Tarafından İptal Edildi';

// What visitors read for each status. The database and the forms keep the values above.
const ORDER_STATUS_TEXTS = [
    ORDER_PENDING => 'orders.status.pending',
    ORDER_SHIPPED => 'orders.status.shipped',
    ORDER_OUT_OF_STOCK => 'orders.status.out_of_stock',
    ORDER_CANCELLED_BY_USER => 'orders.status.cancelled_by_user',
];

// The statuses an admin may choose. ORDER_CANCELLED_BY_USER is final.
const ADMIN_ORDER_STATUSES = [ORDER_PENDING, ORDER_SHIPPED, ORDER_OUT_OF_STOCK];

const CART_MAX_PER_GAME = 10;

const SUGGESTION_LIMIT = 6;

function search_games(string $query, ?int $limit = null): array
{
    // % and _ are LIKE wildcards; match them literally.
    return db_all(
        'SELECT * FROM games WHERE name LIKE ? ORDER BY id' . ($limit === null ? '' : " LIMIT $limit"),
        ['%' . addcslashes($query, '%_\\') . '%']
    );
}

/** A stored link, limited to web addresses and pages of this site. */
function game_link(string $link): string
{
    return preg_match('#^(https?://|[A-Za-z0-9_-]+\.php($|\?))#', $link) ? $link : 'games.php';
}

/* ---- Cart: $_SESSION['cart'] maps game id => quantity, and nothing else ---- */

function cart_add(int $gameId): void
{
    $game = db_row('SELECT quantity FROM games WHERE id = ?', [$gameId]);
    if ($game === null) {
        throw new UserError(t('shop.game_not_found'));
    }
    $wanted = ($_SESSION['cart'][$gameId] ?? 0) + 1;
    if ($wanted > $game['quantity']) {
        throw new UserError(t('shop.low_stock'));
    }
    if ($wanted > CART_MAX_PER_GAME) {
        throw new UserError(t('shop.max_per_game', ['max' => CART_MAX_PER_GAME]));
    }
    $_SESSION['cart'][$gameId] = $wanted;
}

function cart_remove_one(int $gameId): void
{
    if (($_SESSION['cart'][$gameId] ?? 0) > 1) {
        $_SESSION['cart'][$gameId]--;
    } else {
        unset($_SESSION['cart'][$gameId]);
    }
}

/** The cart with names and prices read from the database, plus 'in_cart'. */
function cart_lines(): array
{
    $cart = $_SESSION['cart'] ?? [];
    if ($cart === []) {
        return [];
    }
    $placeholders = implode(',', array_fill(0, count($cart), '?'));
    $games = db_all("SELECT * FROM games WHERE id IN ($placeholders)", array_keys($cart));
    // Forget games that were deleted since they were added.
    $_SESSION['cart'] = array_intersect_key($cart, array_column($games, null, 'id'));
    return array_map(fn(array $game) => $game + ['in_cart' => $cart[$game['id']]], $games);
}

function cart_total(array $lines): int
{
    return array_sum(array_map(fn(array $line) => $line['price'] * $line['in_cart'], $lines));
}

/**
 * Turns the cart into orders, all or nothing. Prices come from the games table.
 * Stock is taken here, once; shipping an order later does not touch it.
 * $card comes from saved_card() or parse_new_card(): it has the last four digits
 * only. With $saveCard it also becomes the customer's saved card.
 */
function checkout(array $user, array $card, bool $saveCard = false): void
{
    $cart = $_SESSION['cart'] ?? [];
    if ($cart === []) {
        throw new UserError(t('cart.empty'));
    }
    ksort($cart); // a fixed locking order prevents deadlocks between checkouts

    db_transaction(function () use ($cart, $user, $card, $saveCard): void {
        foreach ($cart as $gameId => $quantity) {
            if (!take_stock($gameId, $quantity)) {
                throw new UserError(t('payment.low_stock'));
            }
            $game = db_row('SELECT name, price FROM games WHERE id = ?', [$gameId]);
            for ($i = 0; $i < $quantity; $i++) {
                db_run(
                    'INSERT INTO orders (user_id, username, email, game_id, game_name, game_price,
                                         card_last4, card_name, exp_date, status)
                     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    [
                        $user['id'], $user['username'], $user['email'], $gameId, $game['name'], $game['price'],
                        $card['card_last4'], $card['card_name'], $card['exp_date'], ORDER_PENDING,
                    ]
                );
            }
        }
        if ($saveCard) {
            db_run(
                'UPDATE users SET card_name = ?, card_last4 = ?, exp_date = ?, last_edit = NOW() WHERE id = ?',
                [$card['card_name'], $card['card_last4'], $card['exp_date'], $user['id']]
            );
        }
    });
    unset($_SESSION['cart']);
}

/* ---- Stock ---- */

/** Atomically takes units from stock. False if there are not enough. */
function take_stock(int $gameId, int $quantity = 1): bool
{
    return db_run(
        'UPDATE games SET quantity = quantity - ? WHERE id = ? AND quantity >= ?',
        [$quantity, $gameId, $quantity]
    ) === 1;
}

function return_stock(int $gameId): void
{
    db_run('UPDATE games SET quantity = quantity + 1 WHERE id = ?', [$gameId]);
}

/** Whether an order in this status holds a unit of stock. */
function holds_stock(string $status): bool
{
    return in_array($status, [ORDER_PENDING, ORDER_SHIPPED], true);
}

/* ---- Orders ---- */

/** A customer's open orders, plus closed ones for five minutes. */
function visible_orders(int $userId): array
{
    return db_all(
        'SELECT id, game_name, game_price, status FROM orders
         WHERE user_id = ? AND (status = ? OR last_edit > NOW() - INTERVAL 5 MINUTE)
         ORDER BY id',
        [$userId, ORDER_PENDING]
    );
}

/** Whether the customer has received this game: at least one of their orders for it is shipped. */
function has_shipped_order(int $userId, int $gameId): bool
{
    return db_row(
        'SELECT id FROM orders WHERE user_id = ? AND game_id = ? AND status = ? LIMIT 1',
        [$userId, $gameId, ORDER_SHIPPED]
    ) !== null;
}

function status_text(string $status): string
{
    return isset(ORDER_STATUS_TEXTS[$status]) ? t(ORDER_STATUS_TEXTS[$status]) : $status;
}

function lock_order(int $orderId): array
{
    return db_row('SELECT id, user_id, game_id, status FROM orders WHERE id = ? FOR UPDATE', [$orderId])
        ?? throw new UserError(t('orders.not_found'));
}

/** Cancels a pending order, only if it belongs to this customer. */
function cancel_own_order(int $userId, int $orderId): void
{
    db_transaction(function () use ($userId, $orderId): void {
        $order = lock_order($orderId);
        if ($order['user_id'] !== $userId) {
            throw new UserError(t('orders.not_found'));
        }
        if ($order['status'] !== ORDER_PENDING) {
            throw new UserError(t('orders.cannot_cancel'));
        }
        db_run('UPDATE orders SET status = ?, last_edit = NOW() WHERE id = ?', [ORDER_CANCELLED_BY_USER, $orderId]);
        return_stock($order['game_id']);
        // Tidy up old cancellations, of this customer only.
        db_run(
            'DELETE FROM orders WHERE user_id = ? AND status = ? AND last_edit < NOW() - INTERVAL 5 MINUTE',
            [$userId, ORDER_CANCELLED_BY_USER]
        );
    });
}

/** Admin status change. Stock moves only when the order starts or stops holding it. */
function set_order_status(int $orderId, string $status): void
{
    if (!in_array($status, ADMIN_ORDER_STATUSES, true)) {
        throw new UserError(t('orders.bad_status'));
    }
    db_transaction(function () use ($orderId, $status): void {
        $order = lock_order($orderId);
        if ($order['status'] === ORDER_CANCELLED_BY_USER) {
            throw new UserError(t('orders.cancelled_is_final'));
        }
        if ($order['status'] === $status) {
            return;
        }
        if (holds_stock($order['status']) && !holds_stock($status)) {
            return_stock($order['game_id']);
        } elseif (!holds_stock($order['status']) && holds_stock($status) && !take_stock($order['game_id'])) {
            throw new UserError(t('orders.low_stock'));
        }
        db_run('UPDATE orders SET status = ?, last_edit = NOW() WHERE id = ?', [$status, $orderId]);
    });
}

/** Deletes an order. A pending one gives its unit back; a shipped one was sold. */
function delete_order(int $orderId): void
{
    db_transaction(function () use ($orderId): void {
        $order = lock_order($orderId);
        if ($order['status'] === ORDER_PENDING) {
            return_stock($order['game_id']);
        }
        db_run('DELETE FROM orders WHERE id = ?', [$orderId]);
    });
}

/* ---- Admin: games ---- */

function parse_stock(string $value): int|false
{
    return filter_var($value, FILTER_VALIDATE_INT, ['options' => ['min_range' => 0, 'max_range' => 1000000]]);
}

/** Validates the posted game form. */
function parse_game(): array
{
    $game = [
        'name' => trim(post_string('name')),
        'price' => filter_var(post_string('price'), FILTER_VALIDATE_INT, ['options' => ['min_range' => 0, 'max_range' => 1000000]]),
        'link' => trim(post_string('link')),
        'quantity' => parse_stock(post_string('quantity')),
    ];
    if ($game['name'] === '' || mb_strlen($game['name']) > 100) {
        throw new UserError(t('admin_games.bad_name'));
    }
    if ($game['price'] === false || $game['quantity'] === false) {
        throw new UserError(t('admin_games.bad_number'));
    }
    if (mb_strlen($game['link']) > 150 || game_link($game['link']) !== $game['link']) {
        throw new UserError(t('admin_games.bad_link'));
    }
    return $game;
}
