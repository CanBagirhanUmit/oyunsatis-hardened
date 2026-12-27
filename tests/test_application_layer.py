"""
Attack regressions: every Phase 2 exploit, replayed against the hardened app.
Test names carry the finding IDs from SECURITY_AUDIT.md.
"""
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

from conftest import (ADMIN_COOKIE, BASE, CUSTOMER_COOKIE, DEATHLOOP, DOOM, OUT_OF_STOCK, PASSWORD, PENDING, REPO_ROOT,
                      SHIPPED, TIMEOUT, USER_CANCELLED, WEB_ROOT, Client, add_order, add_review, db_exec, db_query,
                      db_scalar, game_form, order_status, png, profile_form, redirects_to, set_stock, signed_in_as, stock, upload_files,
                      web_exec, web_logs)

ADMIN_PAGES = ["admin.php", "admin_users.php", "admin_edit.php", "admin_games.php", "admin_gamesedit.php",
               "admin_gamesaddimage.php", "admin_orders.php", "admin_ordersold.php", "admin_contacts.php", "admin_reviews.php"]
PUBLIC_PAGES = ["index.php", "games.php", "about.php", "contact.php", "deathloop.php", "dishonored.php",
                "dishonored2.php", "dishonored_death-of-the-outsider.php", "doom.php", "prey.php"]
PRIVATE_PAGES = ["cart.php", "payment.php", "profile.php", "card.php", "add_to_cart.php", "update_profile.php"]
SEARCH_PAGES = [*PUBLIC_PAGES, "cart.php", "payment.php"]
NOT_FOUND = "Aradığınız oyun bulunamadı."
LOGIN_REFUSED = "Kullanıcı adı veya şifre hatalı."


def user_row(user_id):
    return db_query(f"SELECT * FROM users WHERE id = {user_id}")[0]


# --------------------------------------------------------------------------- #
# F-01  Missing authorization on admin pages
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", ADMIN_PAGES)
def test_f01_admin_pages_need_an_admin(page, anon, alice):
    for client in (anon, alice):
        response = client.get(page, follow=False, id=1)
        assert redirects_to(response, "admin_login.php")
        assert response.text == ""


def test_f01_customers_cannot_use_admin_actions(alice):
    order, review = add_order(2), add_review(2)
    for page, data in [
        ("admin_reviews.php", {"delete": review}),
        ("admin_reviews.php", {"id": review, "rating": 1, "comment": "changed", "status": "rejected"}),
        ("admin_reviews.php", {"moderate": "rejected", "id": review}),
        ("admin_users.php", {"delete": 2}),
        ("admin_edit.php", profile_form("bob", id=2, password="Hacked-by-alice1")),
        ("admin_games.php", {"delete": DOOM}),
        ("admin_gamesedit.php", game_form(id=DOOM, price="1")),
        ("admin_orders.php", {"delete": order}),
        ("admin_orders.php", {"order_id": order, "status": SHIPPED, "update_status": "1"}),
    ]:
        assert redirects_to(alice.post(page, data, follow=False), "admin_login.php")
    assert user_row(2)[1] == "bob"
    assert db_scalar(f"SELECT price FROM games WHERE id = {DOOM}") == "179"
    assert order_status(order) == PENDING
    assert db_query("SELECT id, rating, comment, status FROM reviews") == [[str(review), "4", "Review of bob", "approved"]]


@pytest.mark.parametrize("page", PRIVATE_PAGES)
def test_private_pages_need_a_customer(page, anon, admin):
    """Opening the storefront to guests must not open anything else."""
    order = add_order(1)
    everything = "SELECT * FROM users; SELECT * FROM games; SELECT * FROM orders"
    before = db_query(everything), upload_files("useruploads")
    form = profile_form("changed", id=1, buy_now="1", buy_all="1", game_id=DOOM)
    for client in (anon, admin):        # an admin session is not a customer session
        requests_made = [
            client.get(page, follow=False),
            client.get(page, follow=False, search="Doom", id=1),
            client.post(page, form, follow=False),
            client.post(page, form, files={"img": ("a.png", png(), "image/png")}, follow=False),
            client.post(page, {"cancel_order": order}, follow=False),
        ]
        for response in requests_made:
            assert redirects_to(response, "login.php")
            assert response.text == ""
    assert (db_query(everything), upload_files("useruploads")) == before


# --------------------------------------------------------------------------- #
# F-02 / F-03  File upload to remote code execution
# --------------------------------------------------------------------------- #
PHP = b"<?php echo 'EXECUTED'; ?>"
BAD_UPLOADS = {
    "php script": ("shell.php", PHP, "image/png"),
    "php script named as an image": ("shell.png", PHP, "image/png"),
    "real image with a php extension": ("shell.php", png() + PHP, "image/png"),
    "double extension": ("shell.png.php", png() + PHP, "image/png"),
    "extension that does not match": ("photo.jpg", png(), "image/jpeg"),
    "svg with script": ("x.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>', "image/svg+xml"),
    "html": ("x.html", b"<script>alert(1)</script>", "image/png"),
    "truncated image header": ("x.png", b"\x89PNG\r\n\x1a\n", "image/png"),
    "oversized dimensions": ("x.png", png(6001, 1), "image/png"),
}


def test_f02_anonymous_upload_is_refused(anon):
    before = upload_files("uploads"), upload_files("useruploads")
    for page in ("admin_games.php", "admin_users.php"):
        response = anon.post(page, game_form(), files={"img": ("a.png", png(), "image/png")}, follow=False)
        assert redirects_to(response, "admin_login.php")
    assert (upload_files("uploads"), upload_files("useruploads")) == before


@pytest.mark.parametrize("who, page, field, directory, data", [
    ("alice", "profile.php", "img", "useruploads", profile_form()),
    ("alice", "card.php", "img", "useruploads", profile_form()),
    ("alice", "update_profile.php", "img", "useruploads", profile_form()),
    ("admin", "admin_users.php", "img", "useruploads", profile_form("newuser", password=PASSWORD)),
    ("admin", "admin_edit.php", "img", "useruploads", profile_form("bob", id=2)),
    ("admin", "admin_games.php", "img", "uploads", game_form()),
    ("admin", "admin_gamesedit.php", "img", "uploads", game_form(id=DOOM)),
    ("admin", "admin_gamesaddimage.php", "image", "uploads", {"id": DOOM}),
])
def test_f03_every_upload_form_accepts_only_real_images(who, page, field, directory, data, request):
    client = request.getfixturevalue(who)
    files_before = upload_files(directory)
    rows_before = db_query("SELECT id, name, img FROM games; SELECT id, username, img FROM users")
    for label, upload in BAD_UPLOADS.items():
        response = client.post(page, data, files={field: upload})
        assert response.status_code == 200, label
        assert "Resim boyutları" in response.text or "Yalnızca JPG" in response.text, label
    assert upload_files(directory) == files_before
    assert db_query("SELECT id, name, img FROM games; SELECT id, username, img FROM users") == rows_before


def test_f03_valid_image_with_embedded_php_is_inert(alice):
    alice.post("profile.php", profile_form(), files={"img": ("../../evil.png", png() + PHP, "image/png")})
    stored = db_scalar("SELECT img FROM users WHERE id = 1")
    # Random name chosen by the server: no traversal, no overwrite, no guessing.
    assert re.fullmatch(r"[0-9a-f]{32}\.png", stored)
    response = alice.get(f"useruploads/{stored}")
    assert response.headers["Content-Type"] == "image/png"
    assert response.content == png() + PHP       # sent as data, not executed


def test_f03_oversized_upload_is_refused(alice):
    before = upload_files("useruploads")
    over_app_limit = png() + b"\0" * (4 * 1024 * 1024)
    assert "en fazla 4 MB" in alice.post("profile.php", profile_form(), files={"img": ("a.png", over_app_limit)}).text
    over_body_limit = png() + b"\0" * (6 * 1024 * 1024)
    try:
        status = alice.post("profile.php", profile_form(), files={"img": ("a.png", over_body_limit)}).status_code
    except requests.ConnectionError:
        status = 413    # Apache closed the connection while the body was being sent
    assert status == 413
    assert upload_files("useruploads") == before


# --------------------------------------------------------------------------- #
# F-04 / F-05 / F-09  SQL injection
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", ["login.php", "admin_login.php"])
def test_f04_login_cannot_be_bypassed(page, anon):
    for username in ("' OR id=1 -- -", "alice' -- -", "' OR '1'='1", "\\"):
        response = anon.login(username, "' OR '1'='1", page=page)
        assert response.status_code == 200
        assert LOGIN_REFUSED in response.text


@pytest.mark.parametrize("page", SEARCH_PAGES)
def test_f05_search_is_not_injectable(page, anon, alice):
    injections = ("'", "zzz%' OR '1'='1' -- -", "Doom%' AND '1'='1' -- -", "' UNION SELECT 1,2,3,4,5,6,7 -- -",
                  "' UNION SELECT 1,username,3,password,5,6,7 FROM users -- -", "' OR SLEEP(5) -- -", "\\", "%", "_")
    if page not in PUBLIC_PAGES:
        # On private pages a guest does not reach the query at all.
        assert redirects_to(anon.get(page, follow=False, search="'"), "login.php")
    for client in ([anon, alice] if page in PUBLIC_PAGES else [alice]):
        for injection in injections:
            response = client.get(page, follow=False, search=injection)
            assert response.status_code == 200, injection
            assert NOT_FOUND in response.text, injection
            assert "$2y$" not in response.text and response.elapsed.total_seconds() < 4, injection
        assert NOT_FOUND not in client.get(page, search="Doom").text


def test_f09_id_parameters_are_not_injectable(alice, admin):
    victim = add_order(2)
    assert "Deathloop" in alice.get("games.php", game_id="0 OR 1=1").text     # ignored: the normal list
    assert ">bob<" not in alice.get("games.php", game_id="0 UNION SELECT 1,username,3,4,5,6,7 FROM users").text
    assert redirects_to(admin.get("admin_edit.php", follow=False, id="1 OR 1=1"), "admin_users.php")
    assert redirects_to(admin.get("admin_gamesedit.php", follow=False, id="0' OR '1'='1"), "admin_games.php")
    alice.post("profile.php", {"cancel_order": f"{victim} OR 1=1"})
    for page in ("admin_users.php", "admin_games.php", "admin_orders.php", "admin_ordersold.php", "admin_contacts.php",
                 "admin_reviews.php"):
        assert "Geçersiz istek." in admin.post(page, {"delete": "1 OR 1=1"}).text
    admin.post("admin_orders.php", {"order_id": "0 OR 1=1", "status": SHIPPED, "update_status": "1"})
    assert order_status(victim) == PENDING
    assert db_query("SELECT (SELECT COUNT(*) FROM users), (SELECT COUNT(*) FROM games)") == [["2", "6"]]


def test_f09_quotes_are_stored_as_data(alice):
    text = "it's'); DROP TABLE contacts; -- "
    alice.post("contact.php", {"name": "O'Neil", "email": "a@example.com", "message": text})
    assert db_query("SELECT name, message FROM contacts") == [["O'Neil", text.strip()]]
    alice.post("profile.php", profile_form(card_name="D'Arc', email='x"))     # '=' is not allowed in a name
    alice.post("profile.php", profile_form(card_name="Jeanne D'Arc"))
    assert db_scalar("SELECT card_name FROM users WHERE id = 1") == "Jeanne D'Arc"


def test_f09_array_and_binary_input_is_harmless(alice, anon):
    assert alice.http.get(f"{BASE}/games.php?search[]=x&game_id[]=1", timeout=TIMEOUT).status_code == 200
    assert LOGIN_REFUSED in anon.login("alice\0", PASSWORD).text
    assert LOGIN_REFUSED in anon.post("login.php", {"username": b"\xff\xfe", "password": "x"}).text
    assert anon.post("login.php", {"username[]": "alice", "password[]": "x"}).status_code == 200


def test_f09_source_has_no_unprepared_queries():
    sources = [*REPO_ROOT.glob("*.php"), *REPO_ROOT.glob("includes/*.php")]
    assert len(sources) >= 37
    for path in sources:
        code = path.read_text(encoding="utf-8")
        assert not re.search(r"mysqli_query|->(query|multi_query|real_query)\(", code), path.name
        assert path.name == "db.php" or "new mysqli" not in code, path.name


# --------------------------------------------------------------------------- #
# F-06 / F-13  Acting on another user's data
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", ["profile.php", "card.php", "update_profile.php"])
def test_f06_profile_update_ignores_a_posted_id(page, alice):
    bob_before = user_row(2)
    alice.post(page, profile_form("alice2", id=2, password="Attacker-passw0rd"))
    assert user_row(2) == bob_before
    assert db_scalar("SELECT username FROM users WHERE id = 1") == "alice2"
    assert signed_in_as(alice.get("index.php"), "alice2")       # still in her own session


@pytest.mark.parametrize("page", ["profile.php", "card.php"])
def test_f13_cannot_cancel_another_users_order(page, alice):
    order, before = add_order(2), stock()
    assert "Sipariş bulunamadı." in alice.post(page, {"cancel_order": order}).text
    assert order_status(order) == PENDING and stock() == before


# --------------------------------------------------------------------------- #
# F-07 / F-08 / F-21  Passwords
# --------------------------------------------------------------------------- #
def test_f07_passwords_are_hashed_and_never_displayed(anon, admin):
    secret = "Sifre-ğüş-12345"
    anon.post("register.php", {"username": "carol", "email": "carol@example.com", "password": secret})
    admin.post("admin_users.php", profile_form("dave", password=secret))
    hashes = [row[0] for row in db_query("SELECT password FROM users WHERE username IN ('carol', 'dave') "
                                         "UNION ALL SELECT password FROM admin")]
    assert len(hashes) == 3 and len(set(hashes)) == 3               # same password, different salt
    assert all(re.fullmatch(r"\$2y\$12\$.{53}", h) for h in hashes)
    assert redirects_to(anon.login("carol", secret), "index.php")
    for page in (admin.get("admin_users.php"), admin.get("admin_edit.php", id=1), anon.get("profile.php")):
        assert "$2y$" not in page.text and secret not in page.text


def test_f07_password_length_limits(anon):
    for password in ("short", "x" * 73):
        form = {"username": "carol", "email": "carol@example.com", "password": password}
        assert "Şifre en az 8" in anon.post("register.php", form).text
    assert db_scalar("SELECT COUNT(*) FROM users") == "2"


@pytest.mark.parametrize("username, password", [("admin", "admin"), ("root", ""), ("admin", "password")])
def test_f08_no_default_admin(username, password, anon):
    assert LOGIN_REFUSED in anon.login(username, password, page="admin_login.php").text


def test_f08_customer_password_does_not_open_the_admin_panel(anon, admin_credentials):
    assert anon.login("alice", PASSWORD, page="admin_login.php").status_code == 200
    assert anon.login(*admin_credentials).status_code == 200        # nor the other way round


def test_f21_password_is_case_and_accent_sensitive(anon):
    for wrong in (PASSWORD.upper(), PASSWORD.lower(), PASSWORD.replace("a", "á"), PASSWORD + " "):
        assert LOGIN_REFUSED in anon.login("alice", wrong).text


# --------------------------------------------------------------------------- #
# F-10 / F-23 / F-24  Business logic
# --------------------------------------------------------------------------- #
def test_f10_price_comes_from_the_database(alice):
    alice.post("cart.php", {"buy_now": "1", "game_id": DEATHLOOP, "game_name": "Free", "game_price": "1",
                            "price": "1", "quantity": "-5"})
    assert "Toplam Fiyat: ₺539" in alice.get("payment.php").text
    alice.post("payment.php", {"buy_all": "1", "total": "1", "game_price": "1"})
    assert db_query("SELECT game_name, game_price, user_id, status FROM orders") == [["Deathloop", "539", "1", PENDING]]


def test_f10_price_change_applies_to_carts_already_filled(alice):
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    db_query(f"UPDATE games SET price = 200 WHERE id = {DOOM}")
    alice.post("payment.php", {"buy_all": "1"})
    assert db_scalar("SELECT game_price FROM orders") == "200"


def test_f23_cannot_order_more_than_the_stock(alice, bob):
    set_stock(1)
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    assert "yeterli stok yok" in alice.post("cart.php", {"buy_now": "1", "game_id": DOOM}).text
    # Another game in the same cart must not go through either: all or nothing.
    alice.post("cart.php", {"buy_now": "1", "game_id": DEATHLOOP})
    set_stock(0)
    before = stock(DEATHLOOP)
    assert "yeterli stok yok" in alice.post("payment.php", {"buy_all": "1"}).text
    assert db_scalar("SELECT COUNT(*) FROM orders") == "0"
    assert stock(DEATHLOOP) == before and stock() == 0


def test_f23_concurrent_checkouts_cannot_oversell(alice, bob):
    buyers = [alice, bob] + [Client() for _ in range(4)]
    for i, client in enumerate(buyers[2:]):
        assert redirects_to(client.login("alice" if i % 2 else "bob"), "index.php")
    set_stock(2)
    tokens = []
    for client in buyers:
        client.post("cart.php", {"buy_now": "1", "game_id": DOOM})
        tokens.append(client.token())
    with ThreadPoolExecutor(len(buyers)) as pool:
        list(pool.map(lambda c, t: c.post("payment.php", {"buy_all": "1", "csrf_token": t}), buyers, tokens))
    assert db_scalar("SELECT COUNT(*) FROM orders") == "2"
    assert stock() == 0


def test_f23_stock_moves_once_per_order(alice, admin):
    start = stock()
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    alice.post("payment.php", {"buy_all": "1"})
    alice.post("payment.php", {"buy_all": "1"})             # empty cart: no second order
    order = db_scalar("SELECT id FROM orders")
    assert db_scalar("SELECT COUNT(*) FROM orders") == "1" and stock() == start - 1

    def move(status, page="admin_ordersold.php"):
        admin.post(page, {"order_id": order, "status": status, "update_status": "1"})
        assert order_status(order) == status
        return stock()

    # Shipping, re-shipping and going back and forth never double-count.
    assert move(SHIPPED, "admin_orders.php") == start - 1
    assert move(SHIPPED) == start - 1
    assert move(PENDING) == start - 1
    assert move(SHIPPED, "admin_orders.php") == start - 1
    assert move(OUT_OF_STOCK) == start
    assert move(OUT_OF_STOCK) == start
    assert move(SHIPPED) == start - 1
    set_stock(0)
    move(OUT_OF_STOCK)
    set_stock(0)
    admin.post("admin_ordersold.php", {"order_id": order, "status": SHIPPED, "update_status": "1"})
    assert order_status(order) == OUT_OF_STOCK and stock() == 0


def test_f23_cancelling_twice_returns_stock_once(alice, admin):
    order, before = add_order(1), stock()
    alice.post("profile.php", {"cancel_order": order})
    alice.post("profile.php", {"cancel_order": order})
    assert order_status(order) == USER_CANCELLED and stock() == before + 1
    # An admin cannot revive it, and deleting it does not return stock again.
    admin.post("admin_ordersold.php", {"order_id": order, "status": SHIPPED, "update_status": "1"})
    assert order_status(order) == USER_CANCELLED
    admin.post("admin_ordersold.php", {"delete": order})
    assert order_status(order) is None and stock() == before + 1


def test_f23_unknown_status_is_refused(admin):
    order = add_order(1)
    for status in ("Bedava", USER_CANCELLED, ""):
        admin.post("admin_orders.php", {"order_id": order, "status": status, "update_status": "1"})
    assert order_status(order) == PENDING


def test_f24_cancel_leaves_other_users_orders_alone(alice):
    others = add_order(2, USER_CANCELLED, age_minutes=60)
    own_old = add_order(1, USER_CANCELLED, age_minutes=60)
    own_shipped = add_order(1, SHIPPED, age_minutes=60)
    own = add_order(1)
    alice.post("profile.php", {"cancel_order": own})
    assert order_status(others) == USER_CANCELLED
    assert order_status(own_old) is None and order_status(own_shipped) == SHIPPED


# --------------------------------------------------------------------------- #
# F-11  Card data
# --------------------------------------------------------------------------- #
def test_f11_full_card_number_and_cvc_are_never_kept(alice, admin):
    started, number = int(time.time()) - 1, "4111111111111234"
    for page in ("profile.php", "card.php", "update_profile.php"):
        alice.post(page, profile_form(card_no=number, cvc="987"))
    admin.post("admin_users.php", profile_form("dave", password=PASSWORD, card_no=number, cvc="987"))
    admin.post("admin_edit.php", profile_form("bob", id=2, card_no=number, cvc="987"))
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    alice.post("payment.php", {"buy_all": "1"})

    assert db_scalar("SELECT GROUP_CONCAT(card_last4) FROM (SELECT card_last4 FROM users UNION ALL "
                     "SELECT card_last4 FROM orders) t") == "1234,1234,1234,1234"
    assert db_scalar("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() "
                     "AND column_name IN ('card_no', 'cvc')") == "0"
    dump = db_exec('MYSQL_PWD="$MARIADB_ROOT_PASSWORD" mariadb-dump -uroot "$MARIADB_DATABASE"').stdout
    sessions = web_exec("sh", "-c", "cat /tmp/sess_*", user="www-data").stdout
    assert "alice@example.com" in dump and "password_mark" in sessions      # the searches below mean something
    pages = [alice.get("profile.php"), alice.get("payment.php"), admin.get("admin_users.php"),
             admin.get("admin_edit.php", id=2), admin.get("admin_orders.php")]
    for text in (dump, sessions, web_logs(started), *(page.text for page in pages)):
        assert number not in text
    assert "**** 1234" in pages[0].text and "**** 1234" in pages[2].text


# --------------------------------------------------------------------------- #
# F-12 / F-17  Cross-site scripting
# --------------------------------------------------------------------------- #
def test_f12_contact_message_is_escaped_in_the_admin_panel(alice, admin):
    tag = f"<script>{uuid.uuid4().hex}</script>"
    alice.post("contact.php", {"name": tag[:55], "email": "x@example.com", "message": tag})
    page = admin.get("admin_contacts.php").text
    assert tag not in page and tag.replace("<", "&lt;").replace(">", "&gt;") in page


def test_f12_stored_values_are_escaped_everywhere(alice, admin):
    # Written straight to the database, as if left over from before the fix.
    evil = "\"'><img src=x>"
    sql = evil.replace("'", "''")
    order = add_order(1)
    db_query(f"""UPDATE users SET username = '{sql}', card_name = '{sql}', email = '{sql}', img = '{sql}' WHERE id = 1;
                 UPDATE games SET name = 'Doom{sql}', img = '{sql}', link = 'javascript:alert(1)' WHERE id = {DOOM};
                 UPDATE orders SET username = '{sql}', email = '{sql}', game_name = '{sql}', card_name = '{sql}';
                 INSERT INTO reviews (game_id, user_id, rating, comment, status) VALUES ({DOOM}, 1, 5, '{sql}', 'approved');
                 INSERT INTO contacts (name, email, message) VALUES ('{sql}', '{sql}', '{sql}')""")
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    pages = [alice.get(p, search="Doom") for p in SEARCH_PAGES] + [alice.get("profile.php"), alice.get("card.php")]
    pages += [admin.get(p) for p in ("admin_users.php", "admin_games.php", "admin_orders.php", "admin_contacts.php")]
    pages += [admin.get("admin_reviews.php", id=1), admin.get("admin_edit.php", id=1), admin.get("admin_gamesedit.php", id=DOOM)]
    admin.post("admin_orders.php", {"order_id": order, "status": SHIPPED, "update_status": "1"})
    pages.append(admin.get("admin_ordersold.php"))
    for page in pages:
        assert page.status_code == 200
        assert "<img src=x>" not in page.text, page.url
        assert 'href="javascript:' not in page.text, page.url


@pytest.mark.parametrize("page", SEARCH_PAGES)
def test_f12_search_text_is_escaped(page, anon, alice):
    """The search box repeats the query, so it must not be able to leave the attribute."""
    clients = [anon, alice] if page in PUBLIC_PAGES else [alice]
    for evil in ('"><script>posc</script>', "'><img src=x onerror=posc>", '" autofocus onfocus="posc'):
        for client in clients:
            text = client.get(page, search=evil).text
            assert evil not in text and "<script>posc" not in text and "<img src=x" not in text
            assert 'onfocus="posc' not in text
            assert "posc" in text       # it is repeated, only escaped


def test_f12_guest_contact_message_is_escaped(anon, admin):
    tag = f"<script>{uuid.uuid4().hex}</script>"
    form = {"name": tag[:55], "email": "x@example.com", "message": tag}
    assert "Mesajınız alındı." in anon.post("contact.php", form).text
    assert tag not in admin.get("admin_contacts.php").text
    # A refused form is shown again with what was typed.
    refused = anon.post("contact.php", form | {"name": '"><b>x', "email": "nope", "message": "</textarea>" + tag})
    assert "Geçerli bir e-mail" in refused.text
    assert '"><b>x' not in refused.text and tag not in refused.text and "&lt;/textarea&gt;" in refused.text


def test_f12_login_and_register_errors_do_not_reflect_input(anon):
    evil = '"><script>x</script>'
    assert evil not in anon.login(evil, "x").text
    assert evil not in anon.post("register.php", {"username": evil, "email": evil, "password": "x"}).text
    assert evil not in anon.get("login.php", x=evil).text


def test_f12_games_reject_script_links(admin):
    for link in ("javascript:alert(1)", "data:text/html,x", "//evil.example", "doom.php\nx"):
        response = admin.post("admin_games.php", game_form(link=link), files={"img": ("a.png", png(), "image/png")})
        assert "Link bir web adresi" in response.text
    assert db_scalar("SELECT COUNT(*) FROM games") == "6"


@pytest.mark.parametrize("page", ["admin_users.php", "admin_orders.php", "profile.php", "card.php", "login.php"])
def test_f17_path_after_script_name_is_not_reflected(page, anon, alice, admin):
    for client in (anon, alice, admin):
        response = client.http.get(f"{BASE}/{page}/%22%3E%3Cscript%3Eposc%3C/script%3E", timeout=TIMEOUT)
        assert response.status_code == 404
        assert "<script>posc" not in response.text


# --------------------------------------------------------------------------- #
# F-14  CSRF
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("who, page, data", [
    ("anon", "login.php", {"username": "alice", "password": PASSWORD}),
    ("anon", "admin_login.php", {"username": "x", "password": "x"}),
    ("anon", "register.php", {"username": "carol", "email": "c@example.com", "password": PASSWORD}),
    ("anon", "contact.php", {"name": "x", "email": "x@example.com", "message": "x"}),
    ("alice", "contact.php", {"name": "x", "email": "x@example.com", "message": "x"}),
    ("alice", "cart.php", {"buy_now": "1", "game_id": DOOM}),
    ("alice", "add_to_cart.php", {"game_id": DOOM}),
    ("alice", "payment.php", {"buy_all": "1"}),
    ("alice", "profile.php", profile_form("changed")),
    ("alice", "profile.php", {"cancel_order": 1}),
    ("alice", "card.php", profile_form("changed")),
    ("alice", "update_profile.php", profile_form("changed")),
    ("alice", "doom.php", {"save_review": "1", "rating": 1, "comment": "changed"}),
    ("alice", "doom.php", {"delete_review": "1"}),
    ("alice", "logout.php", {}),
    ("admin", "admin_logout.php", {}),
    ("admin", "admin_users.php", {"delete": 1}),
    ("admin", "admin_users.php", profile_form("changed", password=PASSWORD)),
    ("admin", "admin_edit.php", profile_form("changed", id=1)),
    ("admin", "admin_games.php", {"delete": DOOM}),
    ("admin", "admin_gamesedit.php", game_form(id=DOOM)),
    ("admin", "admin_gamesaddimage.php", {"id": DOOM}),
    ("admin", "admin_orders.php", {"delete": 1}),
    ("admin", "admin_orders.php", {"order_id": 1, "status": SHIPPED, "update_status": "1"}),
    ("admin", "admin_ordersold.php", {"delete": 1}),
    ("admin", "admin_contacts.php", {"delete": 1}),
    ("admin", "admin_reviews.php", {"delete": 1}),
    ("admin", "admin_reviews.php", {"id": 1, "rating": 1, "comment": "changed"}),
    ("admin", "admin_reviews.php", {"id": 1, "moderate": "rejected"}),
])
def test_f14_every_post_needs_this_sessions_token(who, page, data, request):
    client = request.getfixturevalue(who)
    assert add_order(1) == 1 and add_review(1) == 1
    client.get(page, id=1)
    tables = ("SELECT * FROM users; SELECT * FROM games; SELECT * FROM orders; SELECT * FROM contacts; "
              "SELECT * FROM reviews")
    before = db_query(tables)
    foreign = Client().token(page)
    for forged in ({}, {"csrf_token": ""}, {"csrf_token": "0" * 64}, {"csrf_token": foreign}):
        assert client.post(page, data | forged, csrf=False, follow=False).status_code == 403
    assert db_query(tables) == before
    # The victim's session survived the forged logout, too.
    if who != "anon":
        home = {"alice": "profile.php", "admin": "admin.php"}[who]
        assert client.get(home, follow=False).status_code == 200


def test_f14_get_requests_change_nothing(alice, admin):
    order, review = add_order(1), add_review(1)
    db_query("INSERT INTO contacts (id, name, email, message) VALUES (1, 'n', 'e', 'm')")
    alice.get("doom.php", delete_review=1, save_review=1, rating=1, comment="changed")
    admin.get("admin_reviews.php", delete=review, rating=1, comment="changed")
    admin.get("admin_reviews.php", id=review, moderate="rejected", status="rejected")
    for page in ("profile.php", "card.php"):
        alice.get(page, delete=order, cancel_order=order)
    for page in ("admin_users.php", "admin_contacts.php", "admin_orders.php", "admin_ordersold.php"):
        admin.get(page, delete=1)
    admin.get("admin_games.php", delete=DOOM)
    alice.get("logout.php")
    admin.get("admin_logout.php")
    assert order_status(order) == PENDING
    assert db_query("SELECT (SELECT COUNT(*) FROM users), (SELECT COUNT(*) FROM games), "
                    "(SELECT COUNT(*) FROM contacts)") == [["2", "6", "1"]]
    assert db_query("SELECT rating, comment, status FROM reviews") == [["4", "Review of alice", "approved"]]
    assert alice.get("profile.php", follow=False).status_code == 200
    assert admin.get("admin.php", follow=False).status_code == 200


# --------------------------------------------------------------------------- #
# F-18 / F-19  Sessions
# --------------------------------------------------------------------------- #
AREAS = [("login.php", CUSTOMER_COOKIE, "profile.php"), ("admin_login.php", ADMIN_COOKIE, "admin.php")]


@pytest.mark.parametrize("login_page, name, home", AREAS)
def test_f18_session_cookie_flags(login_page, name, home, anon, admin_credentials):
    account = admin_credentials if name == ADMIN_COOKIE else ("alice", PASSWORD)
    for response in (anon.get(login_page), anon.login(*account, page=login_page)):
        cookie = response.headers["Set-Cookie"]
        assert re.findall(r"(\w+)=[\w,-]{20,}", cookie) == [name]         # this area's cookie and no other
        assert "httponly" in cookie.lower() and "samesite=lax" in cookie.lower()


@pytest.mark.parametrize("login_page, name, home", AREAS)
def test_f18_session_fixation_is_blocked(login_page, name, home, anon, admin_credentials):
    account = admin_credentials if name == ADMIN_COOKIE else ("alice", PASSWORD)
    anon.http.cookies.set(name, "attackerchosenid0123456789", domain="127.0.0.1", path="/")
    anon.get(login_page)
    before_login = anon.session_id(name)
    assert before_login != "attackerchosenid0123456789"
    assert anon.login(*account, page=login_page).status_code == 303
    assert anon.session_id(name) != before_login
    old = requests.get(f"{BASE}/{home}", cookies={name: before_login}, allow_redirects=False, timeout=TIMEOUT)
    assert redirects_to(old, login_page)


@pytest.mark.parametrize("who, page, home, login_page, cookie", [
    ("admin", "admin_logout.php", "admin.php", "admin_login.php", ADMIN_COOKIE),
    ("alice", "logout.php", "profile.php", "login.php", CUSTOMER_COOKIE),
])
def test_f19_logout_destroys_the_session_on_the_server(who, page, home, login_page, cookie, request):
    client = request.getfixturevalue(who)
    stolen = {cookie: client.session_id(cookie)}
    assert requests.get(f"{BASE}/{home}", cookies=stolen, allow_redirects=False, timeout=TIMEOUT).status_code == 200
    assert redirects_to(client.post(page, follow=False), login_page)
    replay = requests.get(f"{BASE}/{home}", cookies=stolen, allow_redirects=False, timeout=TIMEOUT)
    assert redirects_to(replay, login_page)


def test_password_change_and_deletion_end_other_sessions(alice, bob, admin):
    other = Client()
    other.login("alice")
    alice.post("profile.php", profile_form(password="A-brand-new-passw0rd"))
    assert alice.get("profile.php", follow=False).status_code == 200
    assert redirects_to(other.get("profile.php", follow=False), "login.php")
    admin.post("admin_users.php", {"delete": 2})
    assert redirects_to(bob.get("profile.php", follow=False), "login.php")


def test_ended_session_continues_as_a_guest(alice):
    """A public page that finds its session revoked shows a guest page that works."""
    other = Client()
    other.login("alice")
    alice.post("profile.php", profile_form(password="A-brand-new-passw0rd"))
    revoked = other.session_id()
    page = other.get("contact.php", follow=False)
    assert page.status_code == 200 and not signed_in_as(page, "alice") and 'href="login.php"' in page.text
    assert other.session_id() != revoked
    token = re.search(r'name="csrf_token" value="([0-9a-f]{64})"', page.text).group(1)
    form = {"name": "Guest", "email": "g@example.com", "message": "m", "csrf_token": token}
    assert "Mesajınız alındı." in other.post("contact.php", form).text


# --------------------------------------------------------------------------- #
# F-20  Login rate limiting
# --------------------------------------------------------------------------- #
def test_f20_repeated_failures_are_blocked(anon, admin_credentials):
    # Case, accent and padding variants of a name share one counter.
    for name in ("alice", "ALICE", "Alice ", "álice", "alicE"):
        assert anon.login(name, "wrong").status_code == 200
    blocked = anon.login("alice")          # the right password no longer helps
    assert blocked.status_code == 429 and blocked.headers["Retry-After"] == "900"
    assert Client().login("alice").status_code == 429      # a new session does not either
    assert redirects_to(Client().login("bob"), "index.php")
    assert redirects_to(Client().login(*admin_credentials, page="admin_login.php"), "admin.php")

    db_query("UPDATE login_attempts SET attempted_at = NOW() - INTERVAL 16 MINUTE")
    assert redirects_to(anon.login("alice"), "index.php")


def test_f20_admin_login_is_limited_too(anon, admin_credentials):
    for _ in range(5):
        assert anon.login(admin_credentials[0], "wrong", page="admin_login.php").status_code == 200
    assert anon.login(*admin_credentials, page="admin_login.php").status_code == 429


def test_f20_one_address_cannot_spray_many_accounts(anon):
    db_query("INSERT INTO login_attempts (scope, username, ip) "
             f"SELECT 'user', CONCAT('u', seq), '{client_ip(anon)}' FROM seq_1_to_30")
    assert anon.login("alice").status_code == 429


def client_ip(client):
    client.login("nobody", "x")
    ip = db_scalar("SELECT ip FROM login_attempts")
    db_query("TRUNCATE login_attempts")
    return ip


def test_f20_parallel_guesses_do_not_slip_through():
    clients = [Client() for _ in range(12)]
    tokens = [client.token() for client in clients]
    form = {"username": "alice", "password": "wrong"}
    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(lambda c, t: c.post("login.php", form | {"csrf_token": t}).status_code, clients, tokens))
    assert codes.count(200) <= 5 and set(codes) <= {200, 429}


def test_f20_successful_login_clears_the_counter(anon):
    for _ in range(3):
        for _ in range(4):
            anon.login("alice", "wrong")
        assert redirects_to(anon.login("alice"), "index.php")


# --------------------------------------------------------------------------- #
# F-22  AND/OR precedence leaked other users' orders
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", ["profile.php", "card.php"])
def test_f22_only_own_orders_are_listed(page, alice):
    for status in (PENDING, SHIPPED, OUT_OF_STOCK, USER_CANCELLED):
        add_order(2, status)
    assert "Order of bob" not in alice.get(page).text
    # Her own: open orders always, closed ones for five minutes.
    for status, age in ((PENDING, 600), (SHIPPED, 1), (OUT_OF_STOCK, 1), (USER_CANCELLED, 1), (SHIPPED, 10)):
        add_order(1, status, age)
    assert alice.get(page).text.count("Order of alice") == 4


# --------------------------------------------------------------------------- #
# F-25  Verbose errors
# --------------------------------------------------------------------------- #
def test_f25_database_errors_are_logged_not_shown(alice):
    started = int(time.time()) - 1
    db_query("RENAME TABLE contacts TO contacts_hidden")
    try:
        response = alice.post("contact.php", {"name": "n", "email": "e@example.com", "message": "m"})
    finally:
        db_query("RENAME TABLE contacts_hidden TO contacts")
    assert response.status_code == 500
    assert "Beklenmeyen bir hata oluştu" in response.text
    assert not re.search(r"mysqli|sql|contacts|/var/www|stack trace|exception", response.text, re.I)
    assert "mysqli_sql_exception" in web_logs(started)


# --------------------------------------------------------------------------- #
# F-26  Unique usernames and email addresses
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("username, email", [
    ("alice", "new@example.com"), ("ALICE", "new@example.com"),
    ("newname", "alice@example.com"), ("newname", "ALICE@example.com"),
])
def test_f26_duplicates_are_refused(username, email, anon, bob, admin):
    form = {"username": username, "email": email, "password": PASSWORD}
    assert "kullanılıyor" in anon.post("register.php", form).text
    assert "kullanılıyor" in admin.post("admin_users.php", form).text
    bob_before = user_row(2)
    assert "kullanılıyor" in bob.post("profile.php", profile_form("bob", username=username, email=email)).text
    assert user_row(2) == bob_before
    assert db_scalar("SELECT COUNT(*) FROM users") == "2"


def test_f26_simultaneous_registrations_create_one_account():
    clients = [Client() for _ in range(6)]
    tokens = [client.token() for client in clients]
    form = {"username": "carol", "email": "carol@example.com", "password": PASSWORD}
    with ThreadPoolExecutor(6) as pool:
        pages = list(pool.map(lambda c, t: c.post("register.php", form | {"csrf_token": t}), clients, tokens))
    assert all(page.status_code == 200 for page in pages)
    assert db_scalar("SELECT COUNT(*) FROM users WHERE username = 'carol'") == "1"
