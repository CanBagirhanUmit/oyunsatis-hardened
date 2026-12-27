"""Normal use: everything a customer or an admin does must still work."""
import re
import time

from conftest import (DEATHLOOP, DOOM, OUT_OF_STOCK, PASSWORD, PENDING, SHIPPED, USER_CANCELLED, Client, add_order,
                      add_review, db_query, db_scalar, game_form, order_status, png, profile_form, redirects_to, set_stock,
                      signed_in_as, stock, upload_files, web_logs)
from test_application_layer import ADMIN_PAGES, LOGIN_REFUSED, NOT_FOUND, PUBLIC_PAGES, SEARCH_PAGES

GAME_PAGES = {"deathloop.php": "Deathloop", "dishonored.php": "Dishonored - Definitive Edition",
              "dishonored2.php": "Dishonored 2", "dishonored_death-of-the-outsider.php": "Dishonored: Death of the Outsider",
              "doom.php": "Doom", "prey.php": "Prey"}


def test_customer_journey_from_registration_to_logout(anon):
    # Register, then log in.
    form = {"username": "çağrı_1", "email": "cagri@example.com", "password": "Güçlü-şifre-1"}
    response = anon.post("register.php", form)
    assert response.url.endswith("/login.php") and "Kayıt başarılı" in response.text
    assert redirects_to(anon.login("çağrı_1", "Güçlü-şifre-1"), "index.php")
    assert signed_in_as(anon.get("index.php"), "çağrı_1")

    # Search, then add two games, one of them twice.
    assert "Aradığınız oyun bulunamadı." not in anon.get("games.php", search="deathloop").text
    anon.post("cart.php", {"buy_now": "Buy Now", "game_id": DEATHLOOP})
    anon.post("cart.php", {"buy_now": "Buy Now", "game_id": DOOM})
    cart = anon.post("cart.php", {"buy_now": "Buy Now", "game_id": DOOM}).text
    assert "Adet: 2" in cart and "Hepsini Satın Al" in cart

    # No card yet, so checkout is refused and the cart is kept.
    assert "kart numarasını ve" in anon.post("payment.php", {"buy_all": "1"}).text
    assert db_scalar("SELECT COUNT(*) FROM orders") == "0"
    card = {"card_name": "Çağrı Test", "card_no": "4111111111111234", "exp_date": "12/99"}
    saved = anon.post("profile.php", profile_form("çağrı_1", email="cagri@example.com") | card).text
    assert "Profil güncellendi." in saved and "**** 1234" in saved

    # Check out at the listed prices.
    assert f"Toplam Fiyat: ₺{539 + 2 * 179}" in anon.get("payment.php").text
    doom_before = stock()
    paid = anon.post("payment.php", {"buy_all": "Buy All"}).text
    assert "Siparişiniz oluşturuldu." in paid and "Toplam Fiyat: ₺0" in paid
    assert db_query("SELECT game_name, game_price, status, card_last4 FROM orders ORDER BY id") == [
        ["Deathloop", "539", PENDING, "1234"], ["Doom", "179", PENDING, "1234"], ["Doom", "179", PENDING, "1234"]]
    assert stock() == doom_before - 2

    # Cancel one order from the profile page, then log out.
    profile = anon.get("profile.php").text
    order = re.search(r'name="cancel_order" value="(\d+)"', profile).group(1)
    assert "Sipariş iptal edildi." in anon.post("profile.php", {"cancel_order": order}).text
    assert order_status(order) == USER_CANCELLED
    assert redirects_to(anon.post("logout.php", follow=False), "login.php")
    assert redirects_to(anon.get("profile.php", follow=False), "login.php")
    assert not signed_in_as(anon.get("index.php"), "çağrı_1")


def test_guests_can_browse_the_store(anon):
    for page in PUBLIC_PAGES:
        response = anon.get(page, follow=False)
        assert response.status_code == 200, page
        header = response.text.split("</header>")[0]
        assert ">Giriş Yap</a>" in header and ">Kayıt Ol</a>" in header, page
        assert not any(link in header for link in ("cart.php", "profile.php", "logout.php")), page
        # Buying starts with a login; there is no cart form a guest could send.
        assert 'action="cart.php"' not in response.text, page
    assert anon.get("games.php").text.count('<a class="btn" href="login.php">Satın Al</a>') == 6
    assert "Devam etmek için giriş yapın." in anon.get("cart.php").text


def test_guests_can_search(anon):
    for page in PUBLIC_PAGES:
        found = anon.get(page, search="DEATH").text
        results = found.split('class="wrap search-results"')[1].split("</section>")[0]
        assert re.findall(r'class="game-name">([^<]+)<', results) == ["Dishonored: Death of the Outsider", "Deathloop"]
        assert NOT_FOUND in anon.get(page, search="zzz").text, page


def test_header_follows_the_login_state(alice, admin):
    for page in [*SEARCH_PAGES, "profile.php"]:
        header = alice.get(page).text.split("</header>")[0]
        assert 'title="alice">alice<' in header, page
        for part in ('href="cart.php"', 'href="profile.php"', 'action="logout.php"', 'name="csrf_token"'):
            assert part in header, f"{part} on {page}"
        assert ">Giriş Yap</a>" not in header and ">Kayıt Ol</a>" not in header, page
    assert "cart-count" not in alice.get("index.php").text
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    assert '<span class="cart-count">1</span>' in alice.get("index.php").text
    # An admin is a guest in the store.
    assert ">Giriş Yap</a>" in admin.get("index.php").text


def test_sold_out_games_have_no_buy_button(alice):
    set_stock(0)
    page = alice.get("doom.php").text
    assert "Stokta Kalmadı" in page and 'name="buy_now"' not in page


def test_game_page_survives_a_deleted_game(anon):
    db_query(f"DELETE FROM games WHERE id = {DOOM}")
    page = anon.get("doom.php")
    assert page.status_code == 200 and "<h1>Doom</h1>" in page.text and "Satın Al" not in page.text


def test_every_page_renders_cleanly(alice, admin):
    """All pages load without PHP warnings, and nothing in them breaks the CSP."""
    started = int(time.time())
    add_order(1), add_order(1, SHIPPED), add_review(1), add_review(2)
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    pages = [alice.get(page) for page in [*SEARCH_PAGES, "profile.php", "card.php"]]
    ids = {"admin_edit.php": 1, "admin_gamesedit.php": DOOM, "admin_reviews.php": 1}
    pages += [admin.get(page, id=ids.get(page, 0)) for page in ADMIN_PAGES]
    pages += [Client().get(page) for page in (*PUBLIC_PAGES, "login.php", "register.php", "admin_login.php")]
    for page in pages:
        assert page.status_code == 200 and not page.history, page.url
        assert page.text.startswith("<!DOCTYPE html>") and page.text.rstrip().endswith("</html>"), page.url
        assert not re.search(r"<script(?![^>]*\ssrc=)|<style|<[^>]+\sstyle\s*=", page.text), page.url
        assert not re.search(r"<[^>]+\son\w+\s*=", page.text), page.url
        for asset in set(re.findall(r'<(?:script|link|img)[^>]+(?:src|href)=[\'"]([^\'"]+)', page.text)):
            assert alice.get(asset).status_code == 200, f"{asset} on {page.url}"
    assert not re.search(r"PHP (Warning|Notice|Deprecated|Fatal|Parse)", web_logs(started))


def test_game_pages_show_their_game(alice):
    for page, name in GAME_PAGES.items():
        shown = alice.get(page).text
        assert f'<h1>{name.replace(" - Def", ": Def")}</h1>' in shown and f'alt="{name}"' in shown
        assert shown.count('class="price"') == 1 and 'name="buy_now"' in shown
    assert alice.get("games.php").text.count('class="price"') == 6
    # Every game has its own description.
    about = {page: alice.get(page).text.split("<h2>Hakkında</h2>")[1].split("</article>")[0] for page in GAME_PAGES}
    assert len(set(about.values())) == 6
    for fact in ("Arkane Studios", "Bethesda", "2016", "Karnaca", "Emily Kaldwin", "Corvo Attano", "Delilah Copperspoon"):
        assert fact in about["dishonored2.php"]
    single = alice.get("games.php", game_id=DOOM).text
    assert single.count('class="price"') == 1 and "₺179" in single
    assert "Lütfen bir oyun adı girin." in alice.get("games.php", search="").text


def test_cart_quantities(alice):
    add = {"buy_now": "1", "game_id": DOOM}
    for _ in range(10):
        alice.post("cart.php", add)
    assert "en fazla 10 adet" in alice.post("cart.php", add).text
    alice.post("cart.php", {"delete": "Delete", "game_id": DOOM})
    assert "Adet: 9" in alice.get("cart.php").text
    # A game that disappears from the shop also disappears from the cart.
    db_query(f"DELETE FROM games WHERE id = {DOOM}")
    assert "Sepetiniz Boş" in alice.get("cart.php").text


def test_add_to_cart_endpoint(alice, anon):
    assert alice.post("add_to_cart.php", {"game_id": DOOM}).text == "success"
    assert alice.post("add_to_cart.php", {"game_id": 9999}).status_code == 400
    assert alice.get("add_to_cart.php").status_code == 405
    assert "Adet: 1" in alice.get("cart.php").text
    assert redirects_to(anon.post("add_to_cart.php", {"game_id": DOOM}, follow=False), "login.php")


def test_profile_edit_and_password_change(alice):
    # Without a new password or card number, both stay as they are.
    before = db_query("SELECT password, card_last4 FROM users WHERE id = 1")
    alice.post("profile.php", profile_form("alice_new", email="new@example.com", card_name="Yeni İsim"))
    assert db_query("SELECT password, card_last4 FROM users WHERE id = 1") == before
    assert db_query("SELECT username, email, card_name FROM users WHERE id = 1") == [
        ["alice_new", "new@example.com", "Yeni İsim"]]

    alice.post("profile.php", profile_form("alice_new", password="Another-passw0rd"))
    assert LOGIN_REFUSED in Client().login("alice_new").text
    assert redirects_to(Client().login("alice_new", "Another-passw0rd"), "index.php")

    # Clearing the card fields removes the card.
    alice.post("profile.php", profile_form("alice_new", card_name="", exp_date=""))
    assert db_query("SELECT card_last4, card_name, exp_date FROM users WHERE id = 1") == [["", "", ""]]


def test_profile_validation_messages(alice):
    for changes, message in [
        ({"username": "ab"}, "Kullanıcı adı 3-20"), ({"email": "nope"}, "Geçerli bir e-mail"),
        ({"password": "short"}, "Şifre en az 8"), ({"card_no": "1234"}, "16 haneli"),
        ({"exp_date": "13/30"}, "son kullanma"), ({"exp_date": "01/20"}, "son kullanma"),
    ]:
        assert message in alice.post("profile.php", profile_form(**changes)).text


def test_profile_image_upload_and_replacement(alice):
    before = upload_files("useruploads")
    alice.post("profile.php", profile_form(), files={"img": ("me.PNG", png(3, 3), "image/png")})
    first = db_scalar("SELECT img FROM users WHERE id = 1")
    image = alice.get(f"useruploads/{first}")
    assert image.headers["Content-Type"] == "image/png" and image.content == png(3, 3)
    assert f"useruploads/{first}" in alice.get("index.php").text
    # Replacing it leaves only the new file; a failed save leaves the old one.
    alice.post("profile.php", profile_form(), files={"img": ("me.png", png(4, 4), "image/png")})
    second = db_scalar("SELECT img FROM users WHERE id = 1")
    alice.post("profile.php", profile_form("bob"), files={"img": ("me.png", png(5, 5), "image/png")})
    assert upload_files("useruploads") - before == {second}


def test_contact_form(alice, admin):
    message = "Merhaba, <b>ğüşıöç</b> & 'tırnak'"
    sent = alice.post("contact.php", {"name": "Alice", "email": "alice@example.com", "message": message})
    assert "Mesajınız alındı." in sent.text
    # Invalid input is explained and what was typed is kept.
    bad = alice.post("contact.php", {"name": "Alice", "email": "alice@example.com", "message": "x" * 501})
    assert "Mesaj 1-500" in bad.text and "x" * 501 in bad.text

    listing = admin.get("admin_contacts.php").text
    assert "&lt;b&gt;ğüşıöç&lt;/b&gt;" in listing
    admin.post("admin_contacts.php", {"delete": db_scalar("SELECT id FROM contacts")})
    assert db_scalar("SELECT COUNT(*) FROM contacts") == "0"


def test_admin_login_and_logout(admin):
    assert "Admin Paneli" in admin.get("admin.php").text
    assert redirects_to(admin.post("admin_logout.php", follow=False), "admin_login.php")
    assert redirects_to(admin.get("admin.php", follow=False), "admin_login.php")


def test_admin_manages_users(admin):
    before = upload_files("useruploads")
    new = profile_form("carol", password=PASSWORD, card_no="4111111111111234")
    assert "Yeni kullanıcı eklendi." in admin.post("admin_users.php", new, files={"img": ("c.png", png(), "image/png")}).text
    user = db_scalar("SELECT id FROM users WHERE username = 'carol'")
    assert redirects_to(Client().login("carol"), "index.php")

    edited = admin.post("admin_edit.php", profile_form("carol2", id=user, email="c2@example.com"))
    assert "Kullanıcı güncellendi." in edited.text and 'value="carol2"' in edited.text
    assert redirects_to(Client().login("carol2"), "index.php")       # password unchanged

    assert "Kullanıcı silindi." in admin.post("admin_users.php", {"delete": user}).text
    assert db_scalar("SELECT COUNT(*) FROM users") == "2"
    assert upload_files("useruploads") == before


def test_admin_manages_games(admin, alice):
    before = upload_files("uploads")
    picture = {"img": ("cover.png", png(), "image/png")}
    assert "Oyunun resmi gerekli." in admin.post("admin_games.php", game_form()).text
    assert "Yeni oyun eklendi." in admin.post("admin_games.php", game_form(), files=picture).text
    game = db_scalar("SELECT id FROM games WHERE name = 'New Game'")
    assert "New Game" in alice.get("games.php").text

    edit = game_form(id=game, name="Renamed", price="75", link="https://example.com/game")
    assert "Oyun güncellendi." in admin.post("admin_gamesedit.php", edit).text
    first_image = db_scalar(f"SELECT img FROM games WHERE id = {game}")
    shown = admin.post("admin_gamesaddimage.php", {"id": game}, files={"image": ("n.png", png(3, 3), "image/png")})
    assert "Resim güncellendi." in shown.text
    row = db_query(f"SELECT name, price, link, quantity, img FROM games WHERE id = {game}")[0]
    assert row[:4] == ["Renamed", "75", "https://example.com/game", "3"] and row[4] != first_image
    for bad in ({"price": "-1"}, {"price": "1.5"}, {"quantity": "-1"}, {"quantity": "x"}, {"price": ""}):
        assert "pozitif tam sayı" in admin.post("admin_gamesedit.php", edit | bad).text

    admin.post("admin_games.php", {"delete": game})
    assert "Renamed" not in alice.get("games.php").text
    assert upload_files("uploads") == before


def test_admin_manages_orders(admin, alice):
    order, before = add_order(1), stock()
    assert "Order of alice" in admin.get("admin_orders.php").text
    admin.post("admin_orders.php", {"order_id": order, "status": SHIPPED, "update_status": "Güncelle"})
    assert "Order of alice" not in admin.get("admin_orders.php").text
    assert "Order of alice" in admin.get("admin_ordersold.php").text
    assert SHIPPED in alice.get("profile.php").text
    # The customer can no longer cancel it.
    assert "artık iptal edilemez" in alice.post("profile.php", {"cancel_order": order}).text

    admin.post("admin_ordersold.php", {"delete": order})
    assert order_status(order) is None and stock() == before         # sold, so not returned
    pending = add_order(1)
    admin.post("admin_orders.php", {"delete": pending})
    assert order_status(pending) is None and stock() == before + 1
    sold_out = add_order(1)
    admin.post("admin_orders.php", {"order_id": sold_out, "status": OUT_OF_STOCK, "update_status": "Güncelle"})
    assert OUT_OF_STOCK in alice.get("profile.php").text
