"""
The features added in Phase 4 and their security boundaries: paying with a card
that is not saved, separate customer and admin sessions, reviews (who may write
them, their average, editing by an admin) and search suggestions. The moderation of
reviews has its own file, test_moderation.py.
"""
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

from conftest import (ADMIN_COOKIE, BASE, CUSTOMER_COOKIE, DEATHLOOP, DOOM, OUT_OF_STOCK, PENDING, REPO_ROOT, SHIPPED,
                      TIMEOUT, USER_CANCELLED, Client, add_carol, add_order, add_review, approve_all, db_exec, db_query,
                      db_scalar, edit_review, profile_form, redirects_to, set_stock, signed_in_as, stock, web_exec, web_logs)
from test_functional import GAME_PAGES

NUMBER = "4111111111111234"
NEW_CARD = {"buy_all": "1", "card_source": "new", "card_name": "Yeni Kart", "card_no": NUMBER, "exp_date": "11/98"}
OWN_CARD = "SELECT card_last4, card_name, exp_date FROM users WHERE id = 1"
ORDER_CARDS = "SELECT card_last4, card_name, exp_date FROM orders"
ALL_REVIEWS = "SELECT game_id, user_id, rating, comment FROM reviews ORDER BY id"


@pytest.fixture
def buyer(alice):
    """Alice with a game in her cart and no saved card."""
    db_query("UPDATE users SET card_last4 = '', card_name = '', exp_date = '' WHERE id = 1")
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    return alice


@pytest.fixture
def owner(alice):
    """Alice with a shipped order of Doom, so she may review it."""
    add_order(1, SHIPPED)
    return alice


def review(rating=5, comment="Harika bir oyun", **extra):
    return {"save_review": "1", "rating": rating, "comment": comment} | extra


# --------------------------------------------------------------------------- #
# Checkout with a card that is not saved
# --------------------------------------------------------------------------- #
def test_checkout_without_a_saved_card(buyer):
    page = buyer.get("payment.php").text
    assert all(f'name="{field}"' in page for field in ("card_name", "card_no", "exp_date", "save_card"))
    assert 'name="card_source"' not in page and "cvc" not in page.lower()
    # The number may be typed with spaces.
    assert "Siparişiniz oluşturuldu." in buyer.post("payment.php", NEW_CARD | {"card_no": "4111 1111 1111 1234"}).text
    assert db_query(ORDER_CARDS) == [["1234", "Yeni Kart", "11/98"]]
    assert db_query(OWN_CARD) == [["", "", ""]]              # saved only when asked


def test_checkout_can_save_the_card(buyer):
    buyer.post("payment.php", NEW_CARD | {"save_card": "1"})
    assert db_query(OWN_CARD) == [["1234", "Yeni Kart", "11/98"]]
    assert "**** **** **** 1234" in buyer.get("profile.php").text
    buyer.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    page = buyer.get("payment.php").text
    assert 'value="saved" checked' in page and "**** **** **** 1234" in page


def test_checkout_with_another_card_than_the_saved_one(alice):
    for form in (NEW_CARD, NEW_CARD | {"card_source": "saved"}):
        alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
        assert "Siparişiniz oluşturuldu." in alice.post("payment.php", form).text
    # With the saved card chosen, whatever else was typed is ignored.
    assert db_query(ORDER_CARDS) == [["1234", "Yeni Kart", "11/98"], ["4242", "Test Alice", "12/99"]]
    assert db_query(OWN_CARD) == [["4242", "Test Alice", "12/99"]]


def test_expired_saved_card_cannot_pay(buyer):
    db_query("UPDATE users SET card_last4 = '4242', card_name = 'Test Alice', exp_date = '01/20' WHERE id = 1")
    page = buyer.get("payment.php").text
    assert "dolmuş" in page and 'name="card_source"' not in page
    buyer.post("payment.php", {"buy_all": "1", "card_source": "saved"})
    assert db_scalar("SELECT COUNT(*) FROM orders") == "0"
    assert "Siparişiniz oluşturuldu." in buyer.post("payment.php", NEW_CARD).text


@pytest.mark.parametrize("changes, message", [
    ({"card_name": ""}, "kart numarasını ve"), ({"card_name": "   "}, "kart numarasını ve"),
    ({"card_no": ""}, "kart numarasını ve"), ({"exp_date": ""}, "kart numarasını ve"),
    ({"card_no": NUMBER[:-1]}, "16 haneli"), ({"card_no": NUMBER + "5"}, "16 haneli"),
    ({"card_no": "4111x11111111234"}, "16 haneli"), ({"card_no": "' OR '1'='1"}, "16 haneli"),
    ({"card_name": "<script>x</script>"}, "isim geçersiz"), ({"card_name": "x" * 101}, "isim geçersiz"),
    ({"exp_date": "01/20"}, "tarihi geçersiz"), ({"exp_date": "13/90"}, "tarihi geçersiz"),
    ({"exp_date": '"><b>'}, "tarihi geçersiz"),
])
def test_invalid_card_is_refused(changes, message, buyer):
    page = buyer.post("payment.php", NEW_CARD | {"save_card": "1"} | changes).text
    assert message in page and "Siparişiniz oluşturuldu." not in page
    assert db_scalar("SELECT COUNT(*) FROM orders") == "0" and db_query(OWN_CARD) == [["", "", ""]]
    assert "Adet: 1" in page                                    # the cart is kept
    assert NUMBER not in page and "<script>x" not in page and '"><b>' not in page


def test_failed_checkout_does_not_save_the_card(buyer):
    set_stock(0)
    assert "yeterli stok yok" in buyer.post("payment.php", NEW_CARD | {"save_card": "1"}).text
    assert db_query(OWN_CARD) == [["", "", ""]] and db_scalar("SELECT COUNT(*) FROM orders") == "0"


def test_new_card_checkout_keeps_the_price_and_csrf_checks(buyer):
    assert buyer.post("payment.php", NEW_CARD, csrf=False).status_code == 403
    assert db_scalar("SELECT COUNT(*) FROM orders") == "0"
    before = stock()
    buyer.post("payment.php", NEW_CARD | {"game_price": "1", "price": "1", "total": "1", "user_id": "2"})
    assert db_query("SELECT user_id, game_price FROM orders") == [["1", "179"]] and stock() == before - 1


def test_number_and_cvc_from_checkout_are_never_kept(buyer, admin):
    started, cvc = int(time.time()) - 1, "cvcmarker7391"
    secret = {"cvc": cvc, "cvv": cvc, "card_cvc": cvc}
    refused = buyer.post("payment.php", NEW_CARD | secret | {"exp_date": "01/20"}).text
    paid = buyer.post("payment.php", NEW_CARD | secret | {"save_card": "1"}).text
    assert "Siparişiniz oluşturuldu." in paid
    dump = db_exec('MYSQL_PWD="$MARIADB_ROOT_PASSWORD" mariadb-dump -uroot "$MARIADB_DATABASE"').stdout
    sessions = web_exec("sh", "-c", "cat /tmp/sess_*", user="www-data").stdout
    assert "Yeni Kart" in dump and "password_mark" in sessions      # the searches below mean something
    listing = admin.get("admin_orders.php").text
    assert "**** **** **** 1234" in listing
    for text in (refused, paid, dump, sessions, listing, web_logs(started)):
        assert NUMBER not in text and cvc not in text
    columns = "SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE() AND column_name "
    assert db_scalar(columns + "REGEXP 'cvc|cvv|card_no'") == "0"


# --------------------------------------------------------------------------- #
# Separate customer and admin sessions
# --------------------------------------------------------------------------- #
def test_one_browser_can_be_customer_and_admin(anon, admin_credentials):
    def customer_works():
        return anon.get("profile.php", follow=False).status_code == 200 and signed_in_as(anon.get("index.php"), "alice")

    def admin_works():
        return anon.get("admin.php", follow=False).status_code == 200

    assert redirects_to(anon.login(*admin_credentials, page="admin_login.php"), "admin.php")
    assert redirects_to(anon.login("alice"), "index.php")
    assert customer_works() and admin_works()
    assert anon.session_id(CUSTOMER_COOKIE) != anon.session_id(ADMIN_COOKIE)

    # Order in one tab, ship in the other.
    anon.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    anon.post("payment.php", {"buy_all": "1"})
    order = db_scalar("SELECT id FROM orders")
    shipped = {"order_id": order, "status": "Gönderildi", "update_status": "1"}
    assert "Sipariş güncellendi." in anon.post("admin_orders.php", shipped).text
    assert "Gönderildi" in anon.get("profile.php").text

    # Logging out of one, or in again, leaves the other alone.
    anon.post("logout.php")
    assert not customer_works() and admin_works()
    anon.login("alice")
    assert customer_works() and admin_works()
    anon.post("admin_logout.php")
    assert customer_works() and not admin_works()


def test_session_ids_do_not_work_in_the_other_area(alice, admin):
    def visit(page, **cookies):
        return requests.get(f"{BASE}/{page}", cookies=cookies, allow_redirects=False, timeout=TIMEOUT)

    customer_id, admin_id = alice.session_id(CUSTOMER_COOKIE), admin.session_id(ADMIN_COOKIE)
    assert visit("profile.php", **{CUSTOMER_COOKIE: customer_id}).status_code == 200
    assert visit("admin.php", **{ADMIN_COOKIE: admin_id}).status_code == 200
    # Under its own cookie name in the other area, or renamed to that area's cookie.
    for cookies in ({CUSTOMER_COOKIE: customer_id}, {ADMIN_COOKIE: customer_id}, {"PHPSESSID": customer_id}):
        for page in ("admin.php", "admin_users.php", "admin_reviews.php"):
            assert redirects_to(visit(page, **cookies), "admin_login.php")
    for cookies in ({ADMIN_COOKIE: admin_id}, {CUSTOMER_COOKIE: admin_id}, {"PHPSESSID": admin_id}):
        for page in ("profile.php", "cart.php", "payment.php"):
            assert redirects_to(visit(page, **cookies), "login.php")


def test_csrf_tokens_belong_to_one_area(anon, admin_credentials):
    anon.login(*admin_credentials, page="admin_login.php")
    anon.login("alice")
    store_token, admin_token = anon.token("login.php"), anon.token("admin_login.php")
    assert store_token != admin_token
    assert anon.post("admin_users.php", {"delete": 2, "csrf_token": store_token}).status_code == 403
    assert anon.post("cart.php", {"buy_now": "1", "game_id": DOOM, "csrf_token": admin_token}).status_code == 403
    assert db_scalar("SELECT COUNT(*) FROM users") == "2"


# --------------------------------------------------------------------------- #
# Reviews
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", GAME_PAGES)
def test_reviews_on_every_game_page(page, anon, alice, admin):
    game = db_scalar(f"SELECT id FROM games WHERE name = '{GAME_PAGES[page]}'")
    assert "henüz değerlendirme yok" in anon.get(page).text
    add_order(1, SHIPPED, game_id=game)
    add_review(2, game, 2, "Fena değil")
    waiting = alice.post(page, review(5, "Çok iyi")).text
    assert SAVED in waiting and shown_average(waiting) == ("2,0", 1)
    approve_all(admin)
    for shown in (alice.get(page).text, anon.get(page).text):
        assert "3,5 / 5" in shown and "2 değerlendirme" in shown
        # Newest first, each with its author, stars and date.
        items = shown.split('class="review-list"')[1].split("</ul>")[0].split('class="review"')[1:]
        for item, name, stars, text in zip(items, ("alice", "bob"), (5, 2), ("Çok iyi", "Fena değil"), strict=True):
            assert f"<strong>{name}</strong>" in item and text in item and item.count("star-on") == stars
            assert re.search(r'<time datetime="\d{4}-\d\d-\d\d">\d\d\.\d\d\.\d{4}</time>', item)
    assert db_scalar(f"SELECT COUNT(*) FROM reviews WHERE game_id = {game}") == "2"


SAVED = "Değerlendirmeniz alındı. Yönetici onayından sonra yayınlanacak."
LOCKED = "siparişinizin durumu “Gönderildi” olduktan sonra açılır."


def test_review_unlocks_when_the_order_is_shipped(alice, admin):
    """The whole way through the site: buy, wait, receive, review."""
    def can_review():
        page = alice.get("doom.php").text
        locked, form = LOCKED in page, 'id="review-form"' in page
        assert locked != form and form == ('name="rating"' in page)
        return form

    def set_status(status, page="admin_ordersold.php"):
        admin.post(page, {"order_id": order, "status": status, "update_status": "1"})

    assert not can_review()
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    alice.post("payment.php", {"buy_all": "1"})
    order = db_scalar("SELECT id FROM orders")
    assert not can_review()
    set_status(SHIPPED, "admin_orders.php")
    assert can_review()
    assert SAVED in alice.post("doom.php", review(4, "Geldi")).text
    assert SAVED in alice.post("doom.php", review(5, "Bitirdim")).text
    # Taking the order back locks it again. The author can still remove the review.
    set_status(OUT_OF_STOCK)
    assert not can_review()
    assert LOCKED in alice.post("doom.php", review(1, "Sonradan")).text
    assert db_query(ALL_REVIEWS) == [[str(DOOM), "1", "5", "Bitirdim"]]
    assert 'name="delete_review"' in alice.get("doom.php").text
    assert "Değerlendirmeniz silindi." in alice.post("doom.php", {"delete_review": "1"}).text
    assert db_query(ALL_REVIEWS) == []


@pytest.mark.parametrize("orders", [
    [], [(1, PENDING, DOOM)], [(1, OUT_OF_STOCK, DOOM)], [(1, USER_CANCELLED, DOOM)],
    [(1, SHIPPED, DEATHLOOP)], [(2, SHIPPED, DOOM)],
    [(1, PENDING, DOOM), (1, USER_CANCELLED, DOOM), (1, SHIPPED, DEATHLOOP), (2, SHIPPED, DOOM)],
], ids=["no order", "pending", "out of stock", "cancelled", "other game", "other customer", "all of them"])
def test_direct_review_posts_need_a_shipped_order(orders, alice):
    ids = [add_order(user, status, game_id=game) for user, status, game in orders]
    page = alice.get("doom.php").text
    assert LOCKED in page and 'id="review-form"' not in page and 'name="save_review"' not in page
    # Nothing in the request can claim an order.
    claims = {"status": SHIPPED, "order_status": SHIPPED, "order_id": ids[-1] if ids else 1, "user_id": 2,
              "game_id": DEATHLOOP, "can_review": "1"}
    for form in (review(), review(**claims)):
        assert LOCKED in alice.post("doom.php", form).text
        assert db_query(ALL_REVIEWS) == []
    # Nor can the same request change a review that already exists.
    add_review(1)
    assert LOCKED in alice.post("doom.php", review(1, "changed", **claims)).text
    assert db_query(ALL_REVIEWS) == [[str(DOOM), "1", "4", "Review of alice"]]


@pytest.mark.parametrize("page", GAME_PAGES)
def test_reviews_are_locked_on_every_game_page(page, alice):
    game = db_scalar(f"SELECT id FROM games WHERE name = '{GAME_PAGES[page]}'")
    add_order(1, PENDING, game_id=game)
    assert LOCKED in alice.get(page).text and LOCKED in alice.post(page, review()).text
    assert db_query(ALL_REVIEWS) == []
    db_query(f"UPDATE orders SET status = '{SHIPPED}'")
    assert 'id="review-form"' in alice.get(page).text
    alice.post(page, review())
    assert db_query("SELECT game_id FROM reviews") == [[game]]


def shown_average(page):
    """(average, count) as printed at the top of the reviews, or None without reviews."""
    match = re.search(r'<strong>([\d.,]+) / 5</strong>\s*<span class="reviews-count">(\d+) ', page)
    return match and (match[1], int(match[2]))


def test_average_follows_every_change(owner, bob, admin, anon):
    add_carol(), add_order(2, SHIPPED), add_order(3, SHIPPED)
    carol = Client()
    carol.login("carol")

    def average():
        return shown_average(anon.get("doom.php").text)

    assert average() is None and "reviews-average" not in anon.get("doom.php").text
    # Each review counts from the moment it is approved, not from when it is written.
    for client, rating, before, after in ((owner, 5, None, ("5,0", 1)), (bob, 4, ("5,0", 1), ("4,5", 2)),
                                          (carol, 2, ("4,5", 2), ("3,7", 3))):          # 11 / 3
        assert shown_average(client.post("doom.php", review(rating)).text) == before
        approve_all(admin)
        assert average() == after
    assert db_scalar(f"SELECT ROUND(AVG(rating), 1) FROM reviews WHERE game_id = {DOOM}") == "3.7"
    assert shown_average(anon.get("deathloop.php").text) is None                        # only its own game

    carol.post("doom.php", review(1))
    assert average() == ("4,5", 2)                                                      # edited: waiting again
    approve_all(admin)
    assert average() == ("3,3", 3)                                                      # 10 / 3
    bob.post("doom.php", {"delete_review": "1"})
    assert average() == ("3,0", 2)
    ids = dict(db_query("SELECT user_id, id FROM reviews"))
    edit_review(admin, ids["3"])
    assert average() == ("4,5", 2)
    admin.post("admin_reviews.php", {"delete": ids["1"]})
    assert average() == ("4,0", 1)
    admin.post("admin_users.php", {"delete": 3})
    assert average() is None and "henüz değerlendirme yok" in anon.get("doom.php").text


@pytest.mark.parametrize("ratings, average", [
    ([4, 3, 3, 3], "3,3"), ([5] * 9 + [4] * 11, "4,5"), ([5] * 19 + [4], "5,0"), ([1, 1, 2], "1,3"), ([5, 5, 4], "4,7")])
def test_average_rounds_halves_up(ratings, average, anon):
    """3.25, 4.45 and 4.95 are halves that binary fractions cannot represent exactly."""
    for i, rating in enumerate(ratings, 100):
        db_query(f"INSERT INTO users (id, username, email, password) VALUES ({i}, 'u{i}', 'u{i}@example.com', 'x'); "
                 f"INSERT INTO reviews (game_id, user_id, rating, comment, status) VALUES ({DOOM}, {i}, {rating}, 'x', 'approved')")
    assert shown_average(anon.get("doom.php").text) == (average, len(ratings))


def test_guests_can_only_read_reviews(anon, admin):
    add_review(1)
    before = db_query(ALL_REVIEWS)
    for guest in (anon, admin):             # an admin is a guest in the store
        page = guest.get("doom.php").text
        assert "Review of alice" in page and 'name="rating"' not in page and 'name="delete_review"' not in page
        assert 'Değerlendirme yazmak için <a href="login.php">' in page
        for form in (review(), {"delete_review": "1"}):
            assert redirects_to(guest.post("doom.php", form, follow=False), "login.php")
    assert db_query(ALL_REVIEWS) == before


def test_customer_edits_and_deletes_the_own_review(owner, admin):
    owner.post("doom.php", review(3, "İlk izlenim"))
    approve_all(admin)
    created = db_scalar("SELECT created_at FROM reviews")
    page = owner.get("doom.php").text
    assert 'value="3" class="sr-only" required checked' in page and ">İlk izlenim</textarea>" in page
    assert "Sizin yorumunuz" in page and "(düzenlendi)" not in page

    db_query("UPDATE reviews SET created_at = '2026-01-02 03:04:05', updated_at = '2026-01-02 03:04:05'")
    owner.post("doom.php", review(4, "Bitirdim: satır 1\r\nsatır 2"))
    approve_all(admin)
    page = owner.get("doom.php").text
    assert db_query("SELECT rating, comment, created_at, updated_at > created_at FROM reviews") == [
        ["4", "Bitirdim: satır 1\\nsatır 2", "2026-01-02 03:04:05", "1"]] and created
    assert "02.01.2026" in page and "(düzenlendi)" in page and "1 değerlendirme" in page

    assert "Değerlendirmeniz silindi." in owner.post("doom.php", {"delete_review": "1"}).text
    assert db_query(ALL_REVIEWS) == []
    assert "Değerlendirme bulunamadı." in owner.post("doom.php", {"delete_review": "1"}).text


def test_reviews_of_others_cannot_be_changed(owner):
    """No request field chooses the review: not its id, its author or its game."""
    bobs = add_review(2, DOOM), add_review(2, DEATHLOOP)
    before = db_query("SELECT * FROM reviews ORDER BY id")
    page = owner.get("doom.php").text
    assert "badge-own" not in page and "Review of bob" in page and 'name="delete_review"' not in page and "Sizin yorumunuz" not in page
    for target in ({"id": bobs[0], "review_id": bobs[0], "user_id": 2, "username": "bob"}, {"game_id": DEATHLOOP, "id": bobs[1]}):
        assert "Değerlendirme bulunamadı." in owner.post("doom.php", {"delete_review": bobs[0]} | target).text
        owner.post("doom.php", review(1, "hijacked", **target))
        assert db_query("SELECT * FROM reviews WHERE user_id = 2 ORDER BY id") == before
        assert db_query("SELECT game_id, user_id, comment FROM reviews WHERE user_id <> 2") == [[str(DOOM), "1", "hijacked"]]
        owner.post("doom.php", {"delete_review": "1"} | target)
        assert db_query("SELECT * FROM reviews ORDER BY id") == before


@pytest.mark.parametrize("form, message", [
    *((review(rating), "1 ile 5 arasında") for rating in ("0", "6", "-1", "4.5", "", "x", "5 OR 1=1", "99999999999999999999")),
    ({"save_review": "1", "comment": "x"}, "1 ile 5 arasında"),
    ({"save_review": "1", "rating[]": "5", "comment": "x"}, "1 ile 5 arasında"),
    *((review(5, comment), "Yorum 1-1000") for comment in ("", "  \r\n ", "x" * 1001, b"\xff\xfe", "a\0b")),
])
def test_review_limits(form, message, owner, admin):
    assert message in owner.post("doom.php", form).text
    assert db_query(ALL_REVIEWS) == []
    # The admin form has the same limits.
    existing = add_review(2)
    assert message in admin.post("admin_reviews.php", form | {"id": existing}).text
    assert db_query(ALL_REVIEWS) == [[str(DOOM), "2", "4", "Review of bob"]]


def test_longest_review_is_accepted(owner):
    # 1000 characters for the browser: a line break counts once, though it is sent as two.
    owner.post("doom.php", review(1, "ğ" * 499 + "\r\n" + "😀" * 500))
    assert db_scalar("SELECT CHAR_LENGTH(comment) FROM reviews") == "1000"


def test_review_text_cannot_inject_html_or_sql(owner, anon, admin):
    attacks = ["<script>alert(1)</script>", "\"'><img src=x onerror=alert(1)>", "</textarea><svg onload=alert(1)>",
               "x', 1); DROP TABLE reviews; -- ", "' OR SLEEP(5) -- -", "\\"]
    for attack in attacks:
        assert SAVED in owner.post("doom.php", review(5, attack)).text
        approve_all(admin)
        assert db_scalar("SELECT HEX(comment) FROM reviews") == attack.strip().encode().hex().upper()
        pages = [client.get("doom.php") for client in (owner, anon)] + [admin.get("admin_reviews.php", id=1)]
        for page in pages:
            assert page.status_code == 200 and page.elapsed.total_seconds() < 4
            assert not re.search(r"<script>alert|<img src=x|<svg onload", page.text), page.url
    assert db_scalar("SELECT COUNT(*) FROM users") == "2"


def test_simultaneous_reviews_create_one(owner):
    tabs = [Client() for _ in range(6)]
    for tab in tabs:
        assert redirects_to(tab.login("alice"), "index.php")
    tokens = [tab.token() for tab in tabs]
    with ThreadPoolExecutor(6) as pool:
        pages = list(pool.map(lambda tab, token: tab.post("doom.php", review(csrf_token=token)), tabs, tokens))
    assert all(page.status_code == 200 for page in pages)
    assert db_scalar("SELECT COUNT(*) FROM reviews") == "1"


def test_reviews_disappear_with_their_author_or_game(admin):
    add_review(1), add_review(2), add_review(2, DEATHLOOP)
    admin.post("admin_users.php", {"delete": 1})
    assert [row[1] for row in db_query(ALL_REVIEWS)] == ["2", "2"]
    admin.post("admin_games.php", {"delete": DOOM})
    assert [row[0] for row in db_query(ALL_REVIEWS)] == [str(DEATHLOOP)]


def test_database_enforces_the_rating_and_uniqueness():
    add_review(1)
    for values in (f"({DOOM}, 2, 0, 'x')", f"({DOOM}, 2, 6, 'x')", f"({DOOM}, 1, 5, 'x')", f"({DOOM}, 99, 5, 'x')", "(1, 1, 5, 'x')"):
        with pytest.raises(AssertionError, match="CONSTRAINT|Duplicate|constraint"):
            db_query(f"INSERT INTO reviews (game_id, user_id, rating, comment) VALUES {values}")
    assert db_scalar("SELECT COUNT(*) FROM reviews") == "1"


def test_admin_moderates_reviews(admin, anon):
    first, second = add_review(1, DOOM, 1, "Kaba bir yorum"), add_review(2, DEATHLOOP, 5)
    assert 'href="admin_reviews.php">' in admin.get("admin.php").text
    listing = admin.get("admin_reviews.php").text
    for text in ("alice", "bob", "Doom", "Deathloop", "Kaba bir yorum", "Review of bob"):
        assert text in listing
    form = admin.get("admin_reviews.php", id=first).text
    assert ">Kaba bir yorum</textarea>" in form and 'value="1" class="sr-only" required checked' in form

    edited = edit_review(admin, first, 2, "Düzeltildi")
    assert "Değerlendirme güncellendi." in edited.text
    assert db_query(ALL_REVIEWS) == [[str(DOOM), "1", "2", "Düzeltildi"], [str(DEATHLOOP), "2", "5", "Review of bob"]]
    assert "Düzeltildi" in anon.get("doom.php").text
    assert "Değerlendirme silindi." in admin.post("admin_reviews.php", {"delete": first}).text
    assert db_query(ALL_REVIEWS) == [[str(DEATHLOOP), "2", "5", "Review of bob"]]

    for missing in ({"delete": first}, {"id": first, "rating": 2, "comment": "x"}):
        assert "Değerlendirme bulunamadı." in admin.post("admin_reviews.php", missing).text
    assert "Geçersiz istek." in admin.post("admin_reviews.php", {"id": f"{second} OR 1=1", "rating": 1, "comment": "x"}).text
    assert db_scalar(f"SELECT rating FROM reviews WHERE id = {second}") == "5"


# --------------------------------------------------------------------------- #
# Search suggestions
# --------------------------------------------------------------------------- #
def test_suggestions_match_the_catalog(anon, alice):
    for client in (anon, alice):
        response = client.get("search_suggest.php", q="DEATH")
        assert response.headers["Content-Type"] == "application/json; charset=UTF-8"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.json() == [
            {"name": "Dishonored: Death of the Outsider", "price": 259, "image": "uploads/645945e55b68c.jpg",
             "url": "dishonored_death-of-the-outsider.php"},
            {"name": "Deathloop", "price": 539, "image": "uploads/5.jpg", "url": "deathloop.php"}]
    for game in anon.get("search_suggest.php", q="o").json():
        assert anon.get(game["url"]).status_code == 200 and anon.get(game["image"]).status_code == 200
    for nothing in ({"q": ""}, {"q": "   "}, {"q": "zzz"}, {"q[]": "Doom"}, {}):
        assert anon.get("search_suggest.php", **nothing).json() == []


def test_suggestions_are_capped(anon):
    db_query("INSERT INTO games (name, price, link, quantity) SELECT CONCAT('Bulk ', seq), 1, 'doom.php', 1 FROM seq_1_to_50")
    assert len(anon.get("search_suggest.php", q="Bulk").json()) == 6
    assert anon.get("search_suggest.php", q="Bulk" + "x" * 5000).json() == []


def test_suggestions_are_not_injectable(anon):
    for attack in ("'", "\\", "%", "_", "zzz%' OR '1'='1' -- -", "' UNION SELECT 1,username,3,password,5,6,7 FROM users -- -",
                   "' OR SLEEP(5) -- -", "Doom' AND '1'='1", "<script>alert(1)</script>"):
        response = anon.get("search_suggest.php", q=attack)
        assert response.status_code == 200 and response.json() == [], attack
        assert response.elapsed.total_seconds() < 4, attack


def test_suggestions_carry_stored_markup_as_data(anon):
    evil = "Doom</script><img src=x onerror=\"alert('1')\">&"
    db_query(f"""UPDATE games SET name = '{evil.replace("'", "''")}', img = '../"><b>.png', link = 'javascript:alert(1)'
                 WHERE id = {DOOM}""")
    response = anon.get("search_suggest.php", q="Doom")
    assert not set("<>&'") & set(response.text)         # escaped even if a browser took it for HTML
    game = response.json()[0]
    assert game["name"] == evil and game["url"] == "games.php"
    assert re.fullmatch(r"uploads/[\w%.-]+", game["image"])


def test_scripts_never_build_html_from_strings():
    scripts = list(REPO_ROOT.glob("js/*.js"))
    assert len(scripts) >= 4
    for script in scripts:
        code = script.read_text(encoding="utf-8")
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|\.style\b", code), script.name
    page = Client().get("index.php").text
    assert '<script src="js/search.js"></script>' in page and 'id="search-suggestions"' in page
