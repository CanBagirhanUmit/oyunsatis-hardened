"""Turkish and English: the texts, the switcher, its cookie and its redirect."""
import json
import re
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
import requests

from conftest import (ADMIN_COOKIE, BASE, CUSTOMER_COOKIE, DEATHLOOP, DOOM, OUT_OF_STOCK, PENDING, REPO_ROOT, SHIPPED, TIMEOUT,
                      USER_CANCELLED, WEB_ROOT, Client, add_carol, add_order, add_review, container, db_query, db_scalar,
                      docker, order_status, web_exec, web_logs)
from test_application_layer import ADMIN_PAGES, PUBLIC_PAGES
from test_features import review, shown_average
from test_functional import GAME_PAGES

COOKIE = "OYUNSATIS_LANG"
AUTH_PAGES = ["login.php", "register.php", "admin_login.php"]
TURKISH_LETTERS = re.compile("[çğıöşüÇĞİÖŞÜ]")


def use(client, lang):
    client.http.cookies.set(COOKIE, lang, domain="127.0.0.1", path="/")
    return client


def switch(raw_query, **kwargs):
    """GET set_lang.php with exactly this query string."""
    return requests.get(f"{BASE}/set_lang.php?{raw_query}", allow_redirects=False, timeout=TIMEOUT, **kwargs)


def switch_links(page):
    """The targets of the TR | EN links on a page, by language."""
    links = re.findall(r'<a href="(set_lang\.php\?[^"]+)" lang="(\w+)"', page.text)
    return {lang: url.replace("&amp;", "&") for url, lang in links}


def dictionary(lang):
    code = f"echo json_encode(require '{WEB_ROOT}/includes/lang/{lang}.php', JSON_THROW_ON_ERROR);"
    return json.loads(web_exec("php", "-r", code).stdout)


def flatten(branch, prefix=""):
    if isinstance(branch, str):
        return {prefix: branch}
    items = branch.items() if isinstance(branch, dict) else enumerate(branch)
    return {k: v for key, value in items for k, v in flatten(value, f"{prefix}.{key}".lstrip(".")).items()}


# --------------------------------------------------------------------------- #
# Texts
# --------------------------------------------------------------------------- #
def test_dictionaries_match():
    turkish, english = flatten(dictionary("tr")), flatten(dictionary("en"))
    assert turkish.keys() == english.keys() and len(turkish) > 200
    for key in turkish:
        assert turkish[key].strip() and english[key].strip(), key
        assert re.findall(r"\{\w+}", turkish[key]) == re.findall(r"\{\w+}", english[key]), key
        assert not TURKISH_LETTERS.search(english[key].replace("OyunSatış", "")), key


def test_every_key_in_the_code_exists_and_is_used():
    known = flatten(dictionary("tr"))
    code = "".join(path.read_text(encoding="utf-8") for path in [*REPO_ROOT.glob("*.php"), *REPO_ROOT.glob("includes/*.php")])
    used = set(re.findall(r"\bt\('([\w.]+)'", code))
    assert len(used) > 150 and used <= known.keys(), used - known.keys()
    plural = {f"{key}.{form}" for key in re.findall(r"t_count\('([\w.]+)'", code) for form in ("one", "many")}
    assert plural and plural <= known.keys()
    # The other way round: a key that is not named anywhere is a leftover.
    quoted = set(re.findall(r"'([a-z_]+\.[\w.]+)'", code)) | plural
    assert not {key for key in known if key not in quoted and not key.startswith(("games.", "about.body", "lang."))}


def test_page_code_has_no_fixed_texts():
    """Turkish letters appear in the dictionary only, apart from the brand and the stored statuses."""
    for path in [*REPO_ROOT.glob("*.php"), *REPO_ROOT.glob("includes/*.php"), *REPO_ROOT.glob("js/*.js")]:
        code = path.read_text(encoding="utf-8").replace("OyunSatış", "")
        if path.name == "shop.php":
            code = re.sub(r"const ORDER_\w+ = '[^']+';", "", code)
        assert not TURKISH_LETTERS.search(code), path.name


def test_turkish_is_the_default(anon):
    for page in [*PUBLIC_PAGES, *AUTH_PAGES]:
        text = anon.get(page).text
        assert '<html lang="tr">' in text and re.search(r'lang="tr"[^>]* aria-current="true">TR</a>', text), page
    assert COOKIE not in anon.http.cookies
    # The browser's own preference does not override it.
    assert '<html lang="tr">' in anon.http.get(f"{BASE}/index.php", headers={"Accept-Language": "en"}).text


def test_every_page_in_english(alice, admin):
    """No Turkish is left on any page once names and stored form values are set aside."""
    started = int(time.time())
    db_query("UPDATE users SET exp_date = '01/20' WHERE id = 2")
    for status in (PENDING, SHIPPED, OUT_OF_STOCK, USER_CANCELLED):
        add_order(1, status)
    db_query("INSERT INTO contacts (name, email, message) VALUES ('n', 'e@example.com', 'm')")
    add_review(1, status="pending"), add_review(2, status="rejected", reason="auto_filter")
    add_review(2, DEATHLOOP), add_review(1, DEATHLOOP, status="rejected", reason="admin_rejected")
    for client in (alice, admin):
        use(client, "en")
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    ids = {"admin_edit.php": 1, "admin_gamesedit.php": DOOM, "admin_reviews.php": 1}
    pages = [alice.get(page) for page in [*PUBLIC_PAGES, "cart.php", "payment.php", "profile.php", "card.php"]]
    pages += [admin.get(page, id=ids.get(page, 0)) for page in ADMIN_PAGES]
    pages += [admin.get("admin_reviews.php", status=status) for status in ("pending", "approved", "rejected")]
    pages += [use(Client(), "en").get(page) for page in [*PUBLIC_PAGES, *AUTH_PAGES]]
    pages += [alice.get("games.php", search=query) for query in ("doom", "zzz", "")]
    db_query("DELETE FROM reviews; DELETE FROM contacts; DELETE FROM orders; DELETE FROM games")
    pages += [admin.get(page) for page in ADMIN_PAGES] + [alice.get("profile.php"), alice.get("payment.php")]
    for page in pages:
        assert page.status_code == 200 and '<html lang="en">' in page.text, page.url
        text = re.sub(r'<option value="[^"]*"', "", page.text.replace("OyunSatış", ""))
        assert not TURKISH_LETTERS.search(text), (page.url, re.findall(r".{30}[çğıöşüÇĞİÖŞÜ].{30}", text)[:3])
    assert not re.search(r"PHP (Warning|Notice|Deprecated|Fatal|Parse)", web_logs(started))


@pytest.mark.parametrize("page", GAME_PAGES)
def test_game_pages_in_both_languages(page, alice):
    about = {}
    for lang, heading, locked in (("tr", "Hakkında", "durumu “Gönderildi”"), ("en", "About", "status is “Shipped”")):
        text = use(alice, lang).get(page).text
        about[lang] = text.split(f"<h2>{heading}</h2>")[1].split("</article>")[0]
        assert len(about[lang]) > 200 and locked in text
        # Names and prices are the same in both.
        assert f'alt="{GAME_PAGES[page]}"' in text and re.search(r'class="price">₺\d+<', text) and "OyunSatış" in text
    assert about["tr"] != about["en"] and " the " in about["en"]


def test_messages_and_reviews_in_english(alice, bob, anon, admin):
    for client in (alice, bob, anon, admin):
        use(client, "en")
    assert "Invalid username or password." in anon.login("alice", "wrong").text
    assert "Please log in to continue." in anon.get("cart.php").text
    assert "The username must be 3-20" in anon.post("register.php", {"username": "x"}).text
    assert "could not be verified" in anon.post("login.php", csrf=False).text
    assert "Invalid username or password." in anon.login("x", "wrong", page="admin_login.php").text
    assert "Reviews unlock once you have bought this game" in alice.post("doom.php", review()).text
    assert db_scalar("SELECT COUNT(*) FROM reviews") == "0"

    add_carol(), add_order(1, SHIPPED), add_order(2, SHIPPED), add_review(3, rating=2)
    page = alice.get("doom.php").text
    assert "1 review<" in page and "Write a Review" in page
    alice.post("doom.php", review(5))
    page = bob.post("doom.php", review(4)).text
    assert "It will be published once an admin approves it." in page and "1 review<" in page
    db_query("UPDATE reviews SET status = 'approved'")
    page = bob.get("doom.php").text
    assert "3 reviews<" in page and "out of 5 stars" in page
    assert shown_average(page) == ("3.7", 3) and shown_average(use(bob, "tr").get("doom.php").text) == ("3,7", 3)
    db_query("UPDATE reviews SET created_at = '2026-01-02 03:04:05'")
    assert ">2 Jan 2026</time>" in alice.get("doom.php").text and ">02.01.2026</time>" in bob.get("doom.php").text


def test_order_status_is_translated_but_stored_unchanged(alice, admin):
    order = add_order(1)
    use(alice, "en"), use(admin, "en")
    assert 'badge-pending">Pending<' in alice.get("profile.php").text
    listing = admin.get("admin_orders.php").text
    assert f'<option value="{SHIPPED}" >Shipped</option>' in listing
    admin.post("admin_orders.php", {"order_id": order, "status": "Shipped", "update_status": "1"})
    assert order_status(order) == PENDING                   # the translation is not a value
    assert "The order has been updated." in admin.post(
        "admin_orders.php", {"order_id": order, "status": SHIPPED, "update_status": "1"}).text
    assert order_status(order) == SHIPPED
    assert 'badge-shipped">Shipped<' in alice.get("profile.php").text
    assert f'badge-shipped">{SHIPPED}<' in use(alice, "tr").get("profile.php").text


def test_scripts_get_their_texts_from_the_page(alice, admin):
    add_order(1, SHIPPED), add_review(1)
    expected = {
        "tr": ("Oyun bulunamadı.", "Değerlendirmeniz silinsin mi?", "Kart son kullanma tarihi geçersiz.",
               "Bu değerlendirme silinsin mi?", "Oyun önerileri"),
        "en": ("No games found.", "Delete your review?", "The expiry date of the card is not valid.",
               "Delete this review?", "Game suggestions"),
    }
    for lang, (empty, own_review, expired, any_review, suggestions) in expected.items():
        use(alice, lang), use(admin, lang)
        page = alice.get("doom.php").text
        assert f'aria-label="{suggestions}" data-empty="{empty}"' in page and f'data-confirm="{own_review}"' in page
        assert f'data-expired="{expired}"' in alice.get("profile.php").text
        assert f'data-confirm="{any_review}"' in admin.get("admin_reviews.php").text
    search, card = ((REPO_ROOT / "js" / name).read_text(encoding="utf-8") for name in ("search.js", "card-form.js"))
    assert "dataset.empty" in search and "dataset.expired" in card


# --------------------------------------------------------------------------- #
# The switcher and its cookie
# --------------------------------------------------------------------------- #
def test_switcher_returns_to_the_same_page(anon, alice, admin):
    """Follows the links as a visitor would, there and back."""
    visits = [(anon, page, {}) for page in [*PUBLIC_PAGES, *AUTH_PAGES]]
    visits += [(alice, page, {}) for page in ("cart.php", "payment.php", "profile.php")]
    visits += [(admin, page, {}) for page in ("admin.php", "admin_orders.php")]
    visits += [(anon, "games.php", {"search": "Ölüm & \"x\"=+%/?#"}), (anon, "games.php", {"game_id": DOOM}),
               (admin, "admin_edit.php", {"id": 1}), (admin, "admin_reviews.php", {"id": 1}),
               (admin, "admin_reviews.php", {"status": "pending", "id": 1})]
    for client, page, params in visits:
        start = client.get(page, **params)
        assert switch_links(start).keys() == {"tr", "en"}, page
        for lang in ("en", "tr"):
            shown = client.http.get(f"{BASE}/{switch_links(start)[lang]}", timeout=TIMEOUT)
            assert shown.status_code == 200 and f'<html lang="{lang}">' in shown.text, page
            url = urlsplit(shown.url)
            assert url.path.endswith(f"/{page}"), page
            assert parse_qs(url.query) == {key: [str(value)] for key, value in params.items()}, page


def test_switcher_is_in_the_header_the_cards_and_the_admin_menu(anon, admin):
    assert 'class="lang-switch"' in anon.get("index.php").text.split("</header>")[0]
    for page in AUTH_PAGES:
        assert 'class="lang-switch"' in anon.get(page).text.split('class="auth-head"')[1], page
    assert 'class="lang-switch"' in admin.get("admin.php").text.split("</header>")[0]


def test_language_cookie_flags():
    response = switch("lang=en&return=games.php")
    cookie = response.headers["Set-Cookie"]
    assert cookie.startswith(f"{COOKIE}=en;") and cookie.count("=en") == 1
    flags = {part.strip().lower() for part in cookie.split(";")}
    assert {"httponly", "samesite=lax", "path=/"} <= flags and "secure" not in flags
    assert CUSTOMER_COOKIE not in cookie and ADMIN_COOKIE not in cookie     # needs no session
    assert response.status_code == 303 and response.text == "" and response.headers["Cache-Control"] == "no-store"


def test_language_cookie_is_secure_behind_https():
    code = f"require '{WEB_ROOT}/includes/i18n.php'; echo json_encode(lang_cookie_options());"
    for value, secure in (("1", True), ("0", False)):
        out = docker("exec", "-e", f"SESSION_COOKIE_SECURE={value}", container("web"), "php", "-r", code).stdout
        options = json.loads(out)
        assert options["secure"] is secure and options["httponly"] is True and options["samesite"] == "Lax"


def test_switching_keeps_the_session_and_the_cart(alice):
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    session = alice.session_id()
    page = alice.get("set_lang.php", lang="en", **{"return": "cart.php"})
    assert page.url.endswith("/cart.php") and "Quantity: 1" in page.text and alice.session_id() == session


# --------------------------------------------------------------------------- #
# Hostile input
# --------------------------------------------------------------------------- #
BAD_LANGUAGES = ["", "de", "EN", "en ", "en.php", "tr/../en", "../en", "../lang/en", "../../index", "../../../../../../etc/passwd",
                 "..%2f..%2fetc%2fpasswd", "....//....//etc/passwd", "/etc/passwd", "C:\\Windows\\win.ini", "..\\..\\db",
                 "php://filter/convert.base64-encode/resource=../db", "data://text/plain,x", "http://evil.example/x",
                 "en\0", "en\r\nX-Injected: 1", "<script>x</script>", "0", "x" * 3000]


@pytest.mark.parametrize("value", BAD_LANGUAGES, ids=lambda value: repr(value[:30]))
def test_unknown_language_falls_back_to_turkish(value):
    started = int(time.time())
    refused = switch(urlencode({"lang": value, "return": "games.php"}))
    assert refused.status_code == 303 and refused.headers["Location"] == "games.php"
    assert "Set-Cookie" not in refused.headers and "X-Injected" not in refused.headers
    # The same value as a cookie, percent-encoded, as PHP decodes it.
    cookie = urlencode({COOKIE: value})
    for page in ("index.php", "admin_login.php"):
        shown = requests.get(f"{BASE}/{page}", headers={"Cookie": cookie}, timeout=TIMEOUT)
        assert shown.status_code == 200 and '<html lang="tr">' in shown.text, page
        assert "root:" not in shown.text and "<script>x" not in shown.text, page
    assert not re.search(r"PHP (Warning|Notice|Deprecated|Fatal)|Failed opening", web_logs(started))


def test_array_input_is_harmless():
    assert "Set-Cookie" not in switch("lang[]=en&return[]=games.php").headers
    assert switch("lang[]=en&return[]=games.php").headers["Location"] == "index.php"
    assert switch("").headers["Location"] == "index.php"
    shown = requests.get(f"{BASE}/index.php", headers={"Cookie": f"{COOKIE}[]=en"}, timeout=TIMEOUT)
    assert shown.status_code == 200 and '<html lang="tr">' in shown.text


@pytest.mark.parametrize("target", [
    "https://evil.com", "http://evil.com/index.php", "HTTPS://evil.com", "//evil.com", "///evil.com", "////evil.com/x.php",
    "/\\evil.com", "\\\\evil.com", "\\/evil.com", "/\\/evil.com/index.php", "https:evil.com", "https:/evil.com", "https:\\\\evil.com",
    "evil.com", "evil.com/index.php", "@evil.com", "index.php@evil.com", "index.php:80@evil.com", ".evil.com",
    "javascript:alert(1)", "data:text/html,x", "\t//evil.com", " //evil.com", " https://evil.com", "/%09/evil.com",
    "%2F%2Fevil.com", "https%3A%2F%2Fevil.com", "index.php\r\nLocation: https://evil.com", "index.php\r\nSet-Cookie: x=1",
    "index.php\nX-Injected: 1", "index.php\n", "index.php\r", "index.php?x=1\r\nX-Injected: 1", "index.php%0d%0aX-Injected: 1",
    "index.php\0.evil.com", "/index.php", "/webproje/index.php", "../index.php", "./index.php", "includes/db.php",
    "..\\index.php", "index.php/evil", "index.php#x", "index.php?next=//evil.com", "index.php?x=<script>", "index.php??",
    "set_lang.php?lang=en", "missing.php", "style.css", "index.php\u2028", "\uff0f\uff0fevil.com", "",
], ids=lambda target: repr(target))
def test_redirect_stays_on_this_site(target):
    response = switch(urlencode({"lang": "en", "return": target}))
    assert response.status_code == 303 and response.headers["Location"] == "index.php"
    assert response.headers["Set-Cookie"].startswith(f"{COOKIE}=en;")
    assert "X-Injected" not in response.headers and "x=1" not in response.headers["Set-Cookie"]
    assert response.text == ""


def test_redirect_accepts_the_pages_of_this_site():
    for target in ("games.php", "games.php?search=doom", "dishonored_death-of-the-outsider.php", "admin_edit.php?id=1",
                   "games.php?search=%C3%B6l%C3%BCm+%26+x"):
        assert switch(urlencode({"lang": "tr", "return": target})).headers["Location"] == target


def test_page_address_cannot_break_out_of_the_switcher(anon):
    evil = '"><script>posc</script>'
    for page in ("index.php", "login.php", "admin_login.php"):
        text = anon.get(page, **{"x": evil, evil: "1", "return": "//evil.com"}).text
        assert "<script>posc" not in text and 'href="//evil.com' not in text
