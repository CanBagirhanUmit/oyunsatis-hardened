<?php
/*
 * The automatic content filter for reviews: Turkish and English profanity, slurs
 * and links. It is the first of two layers. Whatever it lets through still waits
 * for an admin, and whatever it stops can be approved by one, so when a word has
 * an innocent reading the filter leaves the decision to the admin.
 *
 * Text is compared in "marked" form: lowercase, with the special Turkish letters
 * written as ASCII capitals (C G I O S U, where I is the dotless i). This keeps
 * apart words that differ only in those letters, such as "sIk" (often) and "sik".
 * Most words are then compared in "folded" form, which is all lowercase.
 */
declare(strict_types=1);

/*
 * Word lists. In an entry, ~ stands for any further letters, _ for spaces,
 * and (a|b)? for an optional ending. Every letter also matches when it is
 * repeated, and a doubled letter needs at least two. Nothing else is special.
 */

// Folded form, as whole words.
const BLOCKED_WORDS = [
    // Turkish. The endings are listed because many innocent words start alike:
    // "sikinti", "sikici" and "sikildim" are how bored players write without Turkish letters.
    'sik(im~|in|ine|inde|ini|indirik|ik~|er~|ey~|ec~|en~|ti~|mis~|me~|iyorum|iyoruz|is|isme~|isen~)?',
    'sike_sike', 'sktir~', 'sktr~', 'skerim', 'skeyim', 'anan(i|in|a)?sik~',
    'amk~', 'amq~', 'aq', 'amina_?ko~', 'amcik~', 'amcuk~', 'aminoglu~',
    'orspu~', 'yarrak~', 'yarrag~', 'yarak', 'yarakli', 'yaragi~', 'dalyara(k|g)~', 'tassa(k|g)~', 'tasa(k|g)~', 'dassa(k|g)~',
    'ibne~', 'pust(lar|luk)?', 'kahpe~', 'kaltak~', 'surtuk~', 'gavat~', 'pezevenk~', 'yavsak~', 'godos~',
    'got(veren|lek|une|unu)~', 'pic(_kurusu|ler|lik)', 'bok(tan|lu|luk|un)?', 'kendini_oldur',
    // English.
    'fck~', 'fcuk~', 'fvck~', 'fuk(er|in|ing)?', 'fking', 'phuck~', 'mofo(s)?', 'stfu', 'kys', 'kill_your_?self',
    'shit(s|ty|tier|tiest|ting|head~|hole~|show~|post~|bag~)?', 'sht', '(bull|horse|dip|ape|bat)shit~',
    '(son_?of_?a_?)?bitch~', 'biatch', 'btch(es)?', 'cunt~', 'twat(s)?', 'wank(er|ers|ing)?', 'whore~', 'slut~',
    'ass(es|hole~|hat~|wipe~|clown~|face~)?', '(dumb|jack|fat|smart)ass(es)?', 'arsehole(s)?',
    'dick(s|head~)?', 'cocksuck~', 'pussy', 'pussies', 'tits', 'titties', 'porn(o|os|osu|hub)?',
    'nigg(er|a|ah|az)(s)?', 'faggot~', 'fag(s)?', 'retard(s|ed)?', 'kike(s)?', 'gook(s)?', 'tranny',
];

// Folded form, also inside longer words. Only for letters that no innocent word contains;
// "siktir" is not one of them, because "klasiktir" means "it is a classic".
const BLOCKED_ANYWHERE = ['fuck', 'orospu', 'orosbu', 'oruspu', 'motherf'];

// Marked form, as whole words: without their Turkish letters these are "pic", "got", "oc" and "amina".
const BLOCKED_MARKED = [
    'p(i|I)C(ler~|lik~|in~|i|e|leS~)?', 'gOt(U|Um~|Un~|e|ten|ler~|lek~|lUk|veren~)?', 'oC(lar~|un~)?', 'amIn(a|I|da|dan|I~)',
    // An all-capital "SIKTIR" typed on an English keyboard.
    'sIktIr(_git|_ol|_lan)?',
];

// Marked form: innocent words and names that would match the lists above. Regular expressions.
const ALLOWED_MARKED = [
    // "sIk", "sIkIcI", "sIkIntI", "sIktI", "SIk": with a dotless i, Turkish vowel harmony allows
    // no e, i, o or u with dots in the endings. "sIktir" and "sIkerim" break the rule and stay blocked.
    's+I+k+(?!t+I+r)(?:(?![ei])[a-zICGS])*',
    'S+I+k+[a-zA-Z]*',
    'sik[\s-]+sik',
    // Doubled letters that are not stretched ones.
    'sikke[a-zA-Z]*|books?|assess[a-z]*',
    'philip k\W{1,2}dick|moby\W?dick|dick (?:grayson|tracy)',
    '(?:kick(?:s|ing|ed|in)?|bad)[\s-]?ass',
];

// Letters replaced by asterisks. The other masked words are found by removing the asterisks.
const MASKED_WORDS = 'f\*{1,3}c?k(?:ing|er|ed)?|s\*{1,2}t|s\*k|a\*k|b\*{1,3}ch|or\*{1,3}pu';

// Lookalikes from the Cyrillic and Greek alphabets.
const LOOKALIKES = [
    "\u{430}" => 'a', "\u{435}" => 'e', "\u{43e}" => 'o', "\u{440}" => 'p', "\u{441}" => 'c', "\u{443}" => 'y',
    "\u{445}" => 'x', "\u{456}" => 'i', "\u{455}" => 's', "\u{43a}" => 'k', "\u{43c}" => 'm', "\u{442}" => 't',
    "\u{3b1}" => 'a', "\u{3bf}" => 'o', "\u{3b9}" => 'i', "\u{3ba}" => 'k', "\u{3c5}" => 'u', "\u{3c1}" => 'p',
];

const TURKISH_MARKS = [
    "\u{e7}" => 'C', "\u{11f}" => 'G', "\u{131}" => 'I', "\u{f6}" => 'O', "\u{15f}" => 'S', "\u{fc}" => 'U',
];

const LEETSPEAK = ['0' => 'o', '1' => 'i', '3' => 'e', '4' => 'a', '5' => 's', '7' => 't', '@' => 'a', '$' => 's'];

/** Whether a review must be held back: it has profanity, a slur or a link. */
function is_blocked_text(string $text): bool
{
    $visible = visible_text($text);
    return has_link($visible) || has_profanity($visible);
}

/** Resolves typographic letters ("full width", script, circled) and removes invisible characters. */
function visible_text(string $text): string
{
    $text = mb_convert_kana($text, 'as', 'UTF-8');
    $text = filter_replace_callback('/[\x{1D400}-\x{1D6A3}\x{24B6}-\x{24E9}]/u', function (array $match): string {
        $code = mb_ord($match[0], 'UTF-8');
        // Both blocks repeat the alphabet: 26 capitals, then 26 small letters.
        return chr(ord('a') + ($code >= 0x1D400 ? $code - 0x1D400 : $code - 0x24B6) % 26);
    }, $text);
    // Letters written as a base letter and an accent. The dot of a capital I needs no letter of its own.
    $text = strtr($text, [
        "c\u{327}" => "\u{e7}", "C\u{327}" => "\u{c7}", "s\u{327}" => "\u{15f}", "S\u{327}" => "\u{15e}",
        "g\u{306}" => "\u{11f}", "G\u{306}" => "\u{11e}", "o\u{308}" => "\u{f6}", "O\u{308}" => "\u{d6}",
        "u\u{308}" => "\u{fc}", "U\u{308}" => "\u{dc}", "I\u{307}" => "\u{130}",
    ]);
    // Zero-width characters, soft hyphens, direction marks, other accents, blank letters.
    return filter_replace('/[\p{Cf}\p{M}\x{115F}\x{1160}\x{2800}\x{3164}\x{FFA0}]/u', '', $text);
}

function has_link(string $text): bool
{
    // Endings that are also words need a path after them: "bitti.biz" is only a missing space.
    return filter_match(
        '~[a-z][a-z0-9+.-]{1,10}:\s?/\s?/|\bwww\s?\.|\bhttps?\b'
        . '|[\p{L}\p{N}-]{2,}\s?(?:\.|[(\[]\s?(?:dot|nokta|\.)\s?[)\]])\s?com\b'
        . '|[\p{L}\p{N}-]{4,}\s(?:dot|nokta)\scom\b'
        . '|[\p{L}\p{N}-]{2,}\.(?:org|xyz|ru|cn|tk|icu|casino|(?-i:net))\b'
        . '|[\p{L}\p{N}-]\.(?:net|biz|info|io|me|co|gg|ly|gl|be|cc|to|tv|app|dev|bet|win|top|vip|club|link|live|shop|site|store|online|tr|de|us|uk|eu)/\w~iu',
        $text
    );
}

function has_profanity(string $text): bool
{
    static $marked, $folded, $allowed;
    $marked ??= '/' . whole_words(BLOCKED_MARKED) . '/u';
    $folded ??= '/' . whole_words(BLOCKED_WORDS) . '|' . implode('|', array_map(word_pattern(...), BLOCKED_ANYWHERE)) . '/u';
    $allowed ??= '/(?<!\p{L})(?:' . implode('|', ALLOWED_MARKED) . ')(?!\p{L})/u';

    foreach (spellings(marked_text($text)) as $spelling) {
        // A letter would join the words around it, and a space would let "s k" become a spelled-out word.
        $spelling = filter_replace($allowed, '...', $spelling);
        if (filter_match($marked, $spelling) || filter_match($folded, strtolower($spelling))) {
            return true;
        }
    }
    return filter_match('/(?<!\p{L})(?:' . MASKED_WORDS . ')(?!\p{L})/iu', $text);
}

/** Lowercase by Turkish rules, with accents removed and Turkish letters as ASCII capitals. */
function marked_text(string $text): string
{
    $text = mb_strtolower(strtr($text, ["\u{130}" => 'i', 'I' => "\u{131}"]), 'UTF-8');
    $text = strtr($text, LOOKALIKES + TURKISH_MARKS);
    return filter_replace(
        ['/[\x{e0}-\x{e5}]/u', '/[\x{e8}-\x{eb}]/u', '/[\x{ec}-\x{ef}]/u', '/[\x{f2}-\x{f5}]/u', '/[\x{f9}-\x{fb}]/u', '/\x{f1}/u'],
        ['a', 'e', 'i', 'o', 'u', 'n'],
        $text
    );
}

/**
 * The text as written, without punctuation inside words ("f.uck"), and with
 * spelled-out words joined ("s i k", "f-u-c-k"); each also with leetspeak resolved.
 */
function spellings(string $text): array
{
    $sign = '[\p{L}\p{N}@$]';
    $gap = '[^\p{L}\p{N}@$]{1,3}';
    $joined = filter_replace_callback(
        "/(?<!$sign)(?:($sign)\\1*$gap){2,}($sign)\\2*(?!$sign)/u",
        function (array $match): string {
            $word = filter_replace('/[^\p{L}\p{N}@$]+/u', '', $match[0]);
            // "o" (Turkish "he"), "a" and "I" are words, so the spelled-out one may start after them.
            return $word . ' ' . filter_replace('/^[oaiIuU]+/', '', $word);
        },
        $text
    );
    $spellings = [$text, filter_replace('/(?<=[\p{L}\p{N}@$])[^\p{L}\p{N}\s@$]{1,3}(?=[\p{L}\p{N}@$])/u', '', $text), $joined];
    return array_unique([...$spellings, ...array_map(resolve_leetspeak(...), $spellings)]);
}

/** "s1kt1r" and "a$$", but not amounts: "455", "51k" and "$10" stay as they are. */
function resolve_leetspeak(string $text): string
{
    $text = filter_replace('/(?<=[\p{L}\p{N}])!(?=\p{L})/u', '1', $text);
    return filter_replace_callback(
        '/[\p{L}\p{N}@$]+/u',
        fn(array $match) => filter_match('/^\$?\d+k?\$?$/D', $match[0]) ? $match[0] : strtr($match[0], LEETSPEAK),
        $text
    );
}

function whole_words(array $words): string
{
    return '(?<!\p{L})(?:' . implode('|', array_map(word_pattern(...), $words)) . ')(?!\p{L})';
}

/** Turns a list entry into a regular expression. */
function word_pattern(string $word): string
{
    $pattern = preg_replace_callback(
        '/([a-zA-Z])\1*/',
        fn(array $run) => $run[1] . (strlen($run[0]) === 1 ? '+' : '{' . strlen($run[0]) . ',}'),
        $word
    );
    return strtr($pattern, ['(' => '(?:', '_?' => '\s*', '_' => '\s+', '~' => '[a-zA-Z]*']);
}

/* preg_*, except that an internal error is an error: a filter that gave up must not let a text pass. */

function filter_match(string $pattern, string $text): bool
{
    $result = preg_match($pattern, $text);
    return $result === false ? throw new RuntimeException('Content filter: ' . preg_last_error_msg()) : $result === 1;
}

function filter_replace(string|array $pattern, string|array $replacement, string $text): string
{
    return preg_replace($pattern, $replacement, $text)
        ?? throw new RuntimeException('Content filter: ' . preg_last_error_msg());
}

function filter_replace_callback(string $pattern, callable $callback, string $text): string
{
    return preg_replace_callback($pattern, $callback, $text)
        ?? throw new RuntimeException('Content filter: ' . preg_last_error_msg());
}
