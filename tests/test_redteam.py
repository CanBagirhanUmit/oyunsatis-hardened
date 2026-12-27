"""
The final red-team audit: one group per finding (R-01 to R-05), then attacks on the
newest surfaces that failed and must keep failing. See section 12 of SECURITY_AUDIT.md.
"""
import http.client
import json
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import pytest

from conftest import (BASE, CUSTOMER_COOKIE, DEATHLOOP, DOOM, PASSWORD, PENDING, REPO_ROOT, SHIPPED, TIMEOUT, USER_CANCELLED,
                      WEB_ROOT, Client, add_order, add_review, approve_all, container, db_query, db_scalar, docker,
                      edit_review, game_form, order_status, profile_form, redirects_to, set_stock, stock)
from test_application_layer import PUBLIC_PAGES
from test_features import review
from test_i18n import use

BLOCKED_NAME = "uygunsuz bir ifade veya bağlantı"
OFFENSIVE_NAMES = ["orospu_cocugu", "fuck_you", "s1kt1r.git", "f.u.c.k", "xXfuckXx", "www.evil-spam.com", "evil-spam.com"]


def form_fields(page, action):
    """What a browser would send from the form with this action: its inputs, as they are on the page."""
    form = re.search(rf'<form class="panel admin-form" method="post" action="{re.escape(action)}".*?</form>', page.text, re.S)[0]
    fields = dict(re.findall(r'<input type="(?:hidden|text|number)"[^>]* name="(\w+)" value="([^"]*)"', form))
    return {name: value for name, value in fields.items() if name != "csrf_token"}


# --------------------------------------------------------------------------- #
# R-01  Usernames are public next to approved reviews, but were never moderated
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", ["profile.php", "card.php", "update_profile.php"])
def test_r01_approved_author_cannot_rename_into_abuse(page, alice, admin, anon):
    add_order(1, SHIPPED)
    alice.post("doom.php", review(5, "Harmless"))
    approve_all(admin)
    for name in OFFENSIVE_NAMES:
        assert BLOCKED_NAME in alice.post(page, profile_form(name, email="alice@example.com")).text, name
        assert db_scalar("SELECT username FROM users WHERE id = 1") == "alice"
    shown = anon.get("doom.php").text
    assert "Harmless" in shown and "<strong>alice</strong>" in shown


def test_r01_offensive_names_cannot_register(anon):
    for name in OFFENSIVE_NAMES:
        page = anon.post("register.php", {"username": name, "email": "new@example.com", "password": PASSWORD})
        assert BLOCKED_NAME in page.text, name
    assert db_scalar("SELECT COUNT(*) FROM users") == "2"
    assert "offensive language or a link" in use(anon, "en").post(
        "register.php", {"username": "fuck_you", "email": "new@example.com", "password": PASSWORD}).text


def test_r01_ordinary_names_and_existing_accounts_still_work(alice):
    for name in ("Hasan.Demir", "assassin_47", "sıkıcı-adam", "klasik", "x_1.2", "Şükrü", "alice"):
        assert "Profil güncellendi." in alice.post("profile.php", profile_form(name, email="alice@example.com")).text, name
    # A name from before this rule does not lock its owner out of the profile.
    db_query("UPDATE users SET username = 'fuck_you' WHERE id = 1")
    assert "Profil güncellendi." in alice.post("profile.php", profile_form("fuck_you", email="new@example.com")).text
    assert db_scalar("SELECT email FROM users WHERE id = 1") == "new@example.com"


# --------------------------------------------------------------------------- #
# R-02  A stale edit form in the admin panel published text its author had withdrawn
# --------------------------------------------------------------------------- #
def test_r02_stale_admin_edit_cannot_republish_withdrawn_text(alice, admin, anon):
    add_order(1, SHIPPED)
    review_id = add_review(1, comment="My phone number is 555 1234")
    opened = form_fields(admin.get("admin_reviews.php", id=review_id), "admin_reviews.php")
    alice.post("doom.php", review(4, "Phone number removed"))

    stale = {"rating": 4, "comment": "My phone number is 555 1234", "status": "approved"}
    for version in (opened, {"id": review_id}, {"id": review_id, "version": ""}, {"id": review_id, "version[]": opened["version"]}):
        assert "siz sayfayı açtıktan sonra değişti" in admin.post("admin_reviews.php", version | stale).text
        assert db_query("SELECT comment, status FROM reviews") == [["Phone number removed", "pending"]]
    assert "555 1234" not in anon.get("doom.php").text

    # With the current version on the page, the same edit works.
    assert "Değerlendirme güncellendi." in edit_review(admin, review_id, comment="Checked", status="approved").text
    assert "Checked" in anon.get("doom.php").text


# --------------------------------------------------------------------------- #
# R-03  Saving a game put copies back on sale that were sold while the form was open
# --------------------------------------------------------------------------- #
def test_r03_price_change_does_not_restore_sold_stock(alice, bob, admin):
    set_stock(1)
    opened = form_fields(admin.get("admin_gamesedit.php", id=DOOM), "admin_gamesedit.php")
    assert opened["quantity"] == opened["stock_shown"] == "1"
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    alice.post("payment.php", {"buy_all": "1"})
    assert stock() == 0

    assert "Oyun güncellendi." in admin.post("admin_gamesedit.php", opened | {"price": "150"}).text
    assert db_query(f"SELECT price, quantity FROM games WHERE id = {DOOM}") == [["150", "0"]]
    bob.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    bob.post("payment.php", {"buy_all": "1"})
    assert db_scalar("SELECT COUNT(*) FROM orders") == "1"


@pytest.mark.parametrize("shown, now, typed, saved", [
    ("5", 5, "20", 20), ("5", 3, "20", 18), ("5", 3, "5", 3), ("5", 1, "2", 0), ("5", 9, "5", 9),
    # Without a usable field, the number is taken as it is.
    (None, 3, "20", 20), ("x", 3, "20", 20), ("-5", 3, "20", 20), ("99999999999999999999", 3, "20", 20),
])
def test_r03_stock_is_saved_as_a_difference(shown, now, typed, saved, admin):
    set_stock(now)
    form = game_form(id=DOOM, quantity=typed) | ({} if shown is None else {"stock_shown": shown})
    assert "Oyun güncellendi." in admin.post("admin_gamesedit.php", form).text
    assert stock() == saved


# --------------------------------------------------------------------------- #
# R-04  A request in flight survived the password change that should have ended its session
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("password", ["", "Intruder-passw0rd"], ids=["restores the old one", "sets another one"])
def test_r04_stolen_session_cannot_overwrite_a_new_password(password, alice):
    """The victim's change is committed after the intruder's request was let in, but before it writes."""
    token = alice.token()
    victim = threading.Thread(target=db_query, args=(
        "START TRANSACTION; UPDATE users SET password = 'the new hash' WHERE id = 1; DO SLEEP(3); COMMIT",))
    victim.start()
    for _ in range(50):
        if db_scalar("SELECT COUNT(*) FROM information_schema.processlist WHERE info LIKE 'DO SLEEP%'") == "1":
            break
        time.sleep(0.05)
    else:
        pytest.fail("the victim's transaction did not start")
    sent = time.monotonic()
    page = alice.post("profile.php", profile_form("intruder", password=password, csrf_token=token), follow=False)
    waited = time.monotonic() - sent
    victim.join()
    assert waited > 0.5, "the request did not overlap the change"
    assert page.status_code == 303
    assert db_query("SELECT username, email, password FROM users WHERE id = 1") == [["alice", "alice@example.com", "the new hash"]]
    assert redirects_to(alice.get("profile.php", follow=False), "login.php")


# --------------------------------------------------------------------------- #
# R-05  Database deadlocks between customers ended in an error page
# --------------------------------------------------------------------------- #
def test_r05_transactions_start_over_after_a_deadlock():
    code = f"""require '{WEB_ROOT}/includes/db.php';
        function runs(int $failures, Throwable $error): array {{
            $runs = 0;
            try {{
                db_transaction(function () use (&$runs, $failures, $error): void {{
                    db_run("INSERT INTO contacts (name, email, message) VALUES ('t', 'e', 'm')");
                    if (++$runs <= $failures) {{ throw $error; }}
                }});
                return [$runs, 'done'];
            }} catch (Throwable $e) {{
                return [$runs, get_class($e)];
            }}
        }}
        $deadlock = new mysqli_sql_exception('Deadlock', 1213);
        echo json_encode([runs(0, $deadlock), runs(2, $deadlock), runs(99, $deadlock),
                          runs(1, new mysqli_sql_exception('Duplicate', 1062)), runs(1, new RuntimeException('x', 1213))]);"""
    out = json.loads(docker("exec", container("web"), "php", "-r", code).stdout)
    assert out == [[1, "done"], [3, "done"], [5, "mysqli_sql_exception"], [1, "mysqli_sql_exception"], [1, "RuntimeException"]]
    assert db_scalar("SELECT COUNT(*) FROM contacts") == "2"        # one for each run that succeeded


def test_r05_simultaneous_cancellations_and_checkouts():
    """Both customers cancel and buy in several tabs. Nobody sees an error and no copy is lost."""
    set_stock(100), set_stock(100, DEATHLOOP)
    tabs = [Client() for _ in range(6)]
    for i, tab in enumerate(tabs):
        assert redirects_to(tab.login(("alice", "bob")[i % 2]), "index.php")
    tokens = [tab.token() for tab in tabs]
    orders = [[add_order(1 + i % 2, game_id=game) for game in (DOOM, DEATHLOOP) * 2] for i in range(6)]

    def shop(i):
        def post(page, **form):
            return tabs[i].post(page, form | {"csrf_token": tokens[i]}, follow=False).status_code
        codes = []
        for order in orders[i]:
            codes += [post("cart.php", buy_now=1, game_id=game) for game in (DOOM, DEATHLOOP)]
            codes += [post("payment.php", buy_all=1), post("profile.php", cancel_order=order)]
        return codes

    with ThreadPoolExecutor(6) as pool:
        codes = [code for result in pool.map(shop, range(6)) for code in result]
    assert set(codes) == {303}
    # 24 checkouts of one copy of each game, and 12 cancelled orders of each.
    assert (stock(), stock(DEATHLOOP)) == (100 - 24 + 12,) * 2
    assert db_query("SELECT status, COUNT(*) FROM orders GROUP BY status ORDER BY 2") == [[USER_CANCELLED, "24"], [PENDING, "48"]]


# --------------------------------------------------------------------------- #
# Attacks that failed
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("method", ["post", "Post", "PUT", "PATCH", "DELETE", "GET", "HEAD", "X"])
def test_other_methods_do_not_skip_the_csrf_check(method, alice):
    order = add_order(1)
    connection = http.client.HTTPConnection(urlsplit(BASE).netloc, timeout=TIMEOUT)
    connection.request(method, f"{urlsplit(BASE).path}/profile.php", f"cancel_order={order}", {
        "Cookie": f"{CUSTOMER_COOKIE}={alice.session_id()}", "Content-Type": "application/x-www-form-urlencoded"})
    assert connection.getresponse().status < 500
    assert order_status(order) == PENDING


def test_cancelling_and_shipping_at_the_same_time(alice, admin):
    """Either one wins. A cancelled order gives its copy back exactly once, a shipped one never."""
    tokens = alice.token(), admin.token("admin.php")
    for _ in range(5):
        before, order = stock(), add_order(1)
        with ThreadPoolExecutor(2) as pool:
            pool.submit(alice.post, "profile.php", {"cancel_order": order, "csrf_token": tokens[0]})
            pool.submit(admin.post, "admin_orders.php",
                        {"update_status": 1, "order_id": order, "status": SHIPPED, "csrf_token": tokens[1]})
        assert order_status(order) in (SHIPPED, USER_CANCELLED)
        assert stock() == before + (order_status(order) == USER_CANCELLED)


def test_card_number_cannot_be_smuggled_into_another_field(alice):
    number = "4111111111111111"
    wide = "".join(chr(0xFF10 + int(digit)) for digit in number)
    alice.post("cart.php", {"buy_now": "1", "game_id": DOOM})
    card = {"card_name": "A", "card_no": number, "exp_date": "11/98"}
    for change in ({"card_name": number}, {"card_name": wide}, {"card_no": wide}, {"card_no": number + "\n"}, {"exp_date": number}):
        alice.post("payment.php", {"buy_all": "1", "card_source": "new", "save_card": "1"} | card | change)
        alice.post("profile.php", profile_form() | card | change)
    assert db_scalar("SELECT COUNT(*) FROM orders") == "0"
    assert db_query("SELECT card_last4, card_name, exp_date FROM users WHERE id = 1") == [["4242", "Test Alice", "12/99"]]


def test_filter_survives_random_input():
    """1000 characters of every mixture the patterns care about: no pattern error, and no slow one."""
    parts = ["a", "s", "\u0131", "I", "\u0130", "k", "t", "r", "o", "p", "u", "f", "c", "n", "m", "i", " ", "  ", ".", "-", "*", "$", "@", "!",
             "1", "0", "\n", "\u200b", "\u00e9", "\u00e7", "\U0001f600", "(", "dot", ".com", "www", "http", ":/", "/", "sik", "orospu",
             "son of a", "kill your", "amina ", "\u0327", "I\u0307", "&", "_"]
    dice = random.Random(2026)
    texts = [("".join(dice.choices(parts, k=dice.randint(1, 4))) * 1000)[:999] + dice.choice("x\u00e9!") for _ in range(1500)]
    texts += ["".join(dice.choices(parts, k=1000))[:1000] for _ in range(500)]
    code = (f"require '{WEB_ROOT}/includes/moderation.php'; $slowest = 0; "
            "foreach (json_decode(stream_get_contents(STDIN)) as $text) { $start = hrtime(true); is_blocked_text($text); "
            "$slowest = max($slowest, hrtime(true) - $start); } echo $slowest / 1e6;")
    out = docker("exec", "-i", container("web"), "php", "-d", "max_execution_time=0", "-r", code, input_text=json.dumps(texts)).stdout
    assert float(out) < 500


# --------------------------------------------------------------------------- #
# Footer
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("lang", ["tr", "en"])
def test_footer_links_to_github(lang, anon):
    for page in [*PUBLIC_PAGES, "login.php", "register.php"]:
        footer = use(anon, lang).get(page).text.split('<footer class="site-footer">')[1].split("</footer>")[0]
        assert re.search(r'<a class="footer-social" href="https://github\.com/CanBagirhanUmit" target="_blank" '
                         r'rel="noopener noreferrer"><svg class="icon"[^>]*><path d="[^"]+"/></svg>GitHub</a>', footer), page
        assert "style=" not in footer and "<img" not in footer


def test_no_instagram_reference_is_left(anon):
    for path in [*REPO_ROOT.glob("*.php"), *REPO_ROOT.glob("*.css"), *REPO_ROOT.glob("js/*"), *REPO_ROOT.glob("includes/**/*.php")]:
        assert "instagram" not in path.read_text(encoding="utf-8").lower(), path.name
    assert anon.get("photos/instagram.png").status_code == 404
