<?php
require __DIR__ . '/includes/bootstrap.php';
require_login();

// For scripted requests; the pages post to cart.php.
header('Content-Type: text/plain; charset=UTF-8');
if (!is_post()) {
    http_response_code(405);
    header('Allow: POST');
    exit;
}
try {
    cart_add(post_id('game_id'));
    echo 'success';
} catch (UserError $e) {
    http_response_code(400);
    echo $e->getMessage();
}
