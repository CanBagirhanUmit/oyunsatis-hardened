<?php
require __DIR__ . '/includes/bootstrap.php';

// JSON for the suggestions under the search box (js/search.js). Public, read-only,
// and limited to what the catalog shows anyway.
$query = mb_substr(trim(get_string('q')), 0, 100);
$games = $query === '' ? [] : search_games($query, SUGGESTION_LIMIT);

header('Content-Type: application/json; charset=UTF-8');
echo json_encode(array_map(fn(array $game) => [
    'name' => $game['name'],
    'price' => $game['price'],
    'image' => image_url('uploads', $game['img']),
    'url' => game_link($game['link']),
], $games), JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_HEX_TAG | JSON_HEX_AMP | JSON_HEX_APOS | JSON_HEX_QUOT);
