<?php
/* Interface language: Turkish by default, English on request. */
declare(strict_types=1);

// The only languages there are, and the only files that are ever loaded for them.
// A cookie or query value is compared with the keys and never becomes part of a path.
const LANGUAGES = [
    'tr' => __DIR__ . '/lang/tr.php',
    'en' => __DIR__ . '/lang/en.php',
];
const DEFAULT_LANGUAGE = 'tr';
const LANGUAGE_COOKIE = 'OYUNSATIS_LANG';
const LANGUAGE_COOKIE_DAYS = 365;

/** The value if it names a language, otherwise null. */
function parse_lang(mixed $value): ?string
{
    return is_string($value) && isset(LANGUAGES[$value]) ? $value : null;
}

function current_lang(): string
{
    return parse_lang($_COOKIE[LANGUAGE_COOKIE] ?? null) ?? DEFAULT_LANGUAGE;
}

/**
 * The text for a key such as 'nav.home' in the current language, with {name}
 * placeholders filled in. This is plain text: escape it with e() like any other value.
 */
function t(string $key, array $params = []): string
{
    $text = translation($key);
    if (!is_string($text)) {
        trigger_error("Missing translation: $key", E_USER_WARNING);
        return $key;
    }
    $placeholders = [];
    foreach ($params as $name => $value) {
        $placeholders['{' . $name . '}'] = (string) $value;
    }
    return strtr($text, $placeholders);
}

/** A text made of several paragraphs. */
function t_list(string $key): array
{
    return (array) translation($key);
}

/** Like t(), for a text that differs between one and many. Fills in {count}. */
function t_count(string $key, int $count): string
{
    return t($key . ($count === 1 ? '.one' : '.many'), ['count' => $count]);
}

function translation(string $key): string|array|null
{
    static $texts = [];
    $lang = current_lang();
    $texts[$lang] ??= require LANGUAGES[$lang];
    return array_reduce(
        explode('.', $key),
        fn(mixed $branch, string $part) => is_array($branch) ? $branch[$part] ?? null : null,
        $texts[$lang]
    );
}

/** Remembers the language. The cookie holds nothing but 'tr' or 'en'. */
function remember_lang(string $lang): void
{
    setcookie(LANGUAGE_COOKIE, $lang, lang_cookie_options());
}

function lang_cookie_options(): array
{
    return [
        'expires' => time() + LANGUAGE_COOKIE_DAYS * 86400,
        'path' => '/',
        'secure' => (bool) ini_get('session.cookie_secure'), // SESSION_COOKIE_SECURE
        'httponly' => true,
        'samesite' => 'Lax',
    ];
}

/**
 * Where set_lang.php may send the visitor: a page of this folder with an encoded
 * query string, such as 'games.php?search=doom'. Everything else, including any
 * host, scheme, slash, backslash or line break, becomes index.php.
 */
function safe_return_page(mixed $value): string
{
    $isPage = is_string($value)
        && preg_match('/^([A-Za-z0-9_-]+\.php)(\?[A-Za-z0-9%&=+._~-]*)?$/D', $value, $match) === 1
        && $match[1] !== 'set_lang.php'
        && is_file(dirname(__DIR__) . '/' . $match[1]);
    return $isPage ? $value : 'index.php';
}

/** The page being shown, as a value that safe_return_page() accepts. */
function current_page_url(): string
{
    $page = basename($_SERVER['SCRIPT_NAME']);
    $query = http_build_query($_GET);
    return $query === '' || strlen($query) > 1000 ? $page : "$page?$query";
}

/** The TR | EN links. They work without JavaScript. */
function render_lang_switch(): void
{
    echo '<div class="lang-switch" role="group" aria-label="', e(t('lang.label')), '">';
    foreach (array_keys(LANGUAGES) as $lang) {
        $url = 'set_lang.php?' . http_build_query(['lang' => $lang, 'return' => current_page_url()]);
        echo '<a href="', e($url), '" lang="', $lang, '" hreflang="', $lang, '" title="', e(t("lang.$lang")), '"',
            $lang === current_lang() ? ' aria-current="true"' : '', '>', strtoupper($lang), '</a>';
    }
    echo '</div>';
}
