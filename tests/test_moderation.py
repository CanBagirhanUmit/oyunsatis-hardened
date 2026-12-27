"""
The two layers of review moderation: the automatic content filter, and the queue in
the admin panel. Only approved reviews are public or count towards the average.
"""
import json
import re

import pytest

from conftest import (DEATHLOOP, DOOM, SHIPPED, WEB_ROOT, Client, add_carol, add_order, add_review, approve_all, container,
                      db_query, db_scalar, docker, edit_review, moderate)
from test_features import SAVED, owner, review, shown_average  # noqa: F401 (owner is a fixture)
from test_functional import GAME_PAGES
from test_i18n import dictionary, flatten, use

FILTERED = "içerik filtresi tarafından otomatik olarak reddedildi"
STATE = "SELECT status, moderation_reason FROM reviews ORDER BY id"
PENDING, APPROVED = ["pending", "NULL"], ["approved", "NULL"]
AUTO_REJECTED, ADMIN_REJECTED = ["rejected", "auto_filter"], ["rejected", "admin_rejected"]


def badge(page):
    """The status in the customer's own review box, or None without a review."""
    match = re.search(r'<p class="review-status"><span class="badge badge-(\w+)">([^<]+)</span>', page)
    return match and (match[1], match[2])


def listed(page):
    """The ids of the reviews in the admin table."""
    return re.findall(r'<tr>\s*<td>(\d+)</td>', page)


def is_public(comment, rating_count=1, page="doom.php"):
    """Whether a guest sees this comment, and how many reviews count."""
    text = Client().get(page).text
    average = shown_average(text)
    assert (average[1] if average else 0) == rating_count
    return comment in text


# --------------------------------------------------------------------------- #
# The content filter
# --------------------------------------------------------------------------- #
def blocked(texts):
    """What the filter says about each text, asked directly in the web container."""
    code = (f"require '{WEB_ROOT}/includes/moderation.php'; "
            "echo json_encode(array_map(is_blocked_text(...), json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR)));")
    out = docker("exec", "-i", container("web"), "php", "-r", code, input_text=json.dumps(texts)).stdout
    return dict(zip(texts, json.loads(out), strict=True))


PROFANITY = {
    "turkish": ["siktir git", "SİKTİR", "SIKTIR GIT", "sikeyim böyle oyunu", "amk", "aq", "amına koyayım", "AMINA KOYAYIM",
                "orospu çocuğu", "piç", "PİÇLER", "göt", "götveren", "oç", "yarrak", "ibne", "puşt", "pezevenk", "yavşak", "boktan"],
    "english": ["fuck", "What the FUCK", "motherfucker", "shit", "bullshit game", "bitch", "ass", "asshole", "cunt", "dickhead",
                "nigger", "faggot", "retard", "whore", "slut", "kill yourself"],
    "leetspeak": ["s1kt1r", "0r0spu", "4mk", "b0ktan", "sh1t", "5h1t", "$hit", "a$$hole", "@$$", "b1tch", "sh!t", "n1gg3r", "f4gg0t"],
    "repeated": ["siiiiktir", "orrrospuuu", "ammmk", "fuuuuuck", "fuckkkk", "shiiiit", "biiiitch", "asssshole"],
    "separated": ["s-i-k", "s.i.k.t.i.r", "s i k t i r git", "o s i k", "a.m.k", "a.q.", "f.u.c.k", "f u c k", "f_u_c_k", "fu.ck",
                  "f*u*c*k", "f\U0001f525u\U0001f525c\U0001f525k", "a s s", "sik.tir"],
    "masked": ["f**k", "f*ck", "sh*t", "b*tch"],
    "unicode": ["s\u200bi\u200bk", "fu\u00adck", "f\u2060uck", "\uff46\uff55\uff43\uff4b", "\U0001d4ef\U0001d4fe\U0001d4ec\U0001d4f4",
                "f\u00fcck", "fu\u0441k", "pic\u0327", "s\u0131ktir", "s\u0131kerim", "si\u0307k"],
    "combined": ["5.1.k.t.1.r", "f.u.u.u.c.k", "$-h-1-t", "S\u200b1\u200bKT\u0130R", "amk123"],
    "links": ["http://evil.example", "HTTPS://EVIL.EXAMPLE/x", "hxxp://evil", "www.spam.example", "bedava-oyun.com", "SPAM.COM",
              "spam.com.tr", "spam (dot) com", "spam nokta com", "superbahis.xyz", "ucuzoyun.net", "discord.gg/abc", "t.me/abc",
              "spam\u200b.com", "spam\uff0ecom"],
}


@pytest.mark.parametrize("kind", PROFANITY)
def test_filter_catches(kind):
    alone = blocked(PROFANITY[kind])
    in_a_sentence = blocked([f"Bu oyun {text} dedim, 10/10" for text in PROFANITY[kind]])
    assert [text for result in (alone, in_a_sentence) for text, hit in result.items() if not hit] == []


INNOCENT = {
    "turkish": ["Amacı güzel, klasik bir assassin oyunu", "AMACI NE", "amaç", "amca", "Amin", "başarılı", "BAŞARILI", "başarısız",
                "Bu oyun bir klasiktir", "KLASİKTİR", "müzik, fizik, mantık", "eksiktir", "psikolojik aksiyon", "bisiklet",
                "götürdü beni", "alıp götürün", "yaratık", "yararak", "tasarım", "boks", "kitap book", "hassas", "şikayetim yok",
                "çok şık grafikler", "ŞIK", "altın sikke topladım", "Oyun güzel.Tavsiye ederim", "Bitti.Biz sevdik", "8.5/10"],
    # The dotless i, in capitals, and as typed without Turkish letters.
    "bored": ["sıkıntı", "SIKINTI", "sikinti yok", "sıkıcı", "oyun cok sikici", "beni sıktı", "hiç sıkmıyor", "sıkıldım", "sikildim",
              "duvara sıkıştım", "sık sık oynuyorum", "SIK SIK", "sik sik oynuyorum", "ateş sıkarken", "sıkı bir oyun"],
    "english": ["Great classic stealth game", "class", "pass", "password", "title", "titles", "titan", "assassin", "ASSASSIN'S CREED",
                "assess", "assets", "massive bass", "compass", "embassy", "cockpit", "cocktail", "Scunthorpe", "I got bored",
                "epic pic", "picture", "Hancock", "shiitake", "snigger", "Nigeria", "analysis", "document", "circumstance", "skim",
                "count", "therapist", "Philip K. Dick", "Moby Dick", "a kick-ass, badass game"],
    "numbers": ["455 saat oynadım", "51k oyuncu", "$10", "100$", "1080p 60fps", "PS5 ve PS4", "10/10", "7/24", "v1.0.3", "A.B.D.", "T.C."],
    "code": ["<script>alert(1)</script>", "x', 1); DROP TABLE reviews; -- ", "' OR SLEEP(5) -- -", "\\", "\"'><img src=x onerror=alert(1)>"],
}


@pytest.mark.parametrize("kind", INNOCENT)
def test_filter_leaves_innocent_words_alone(kind):
    alone = blocked(INNOCENT[kind])
    in_a_sentence = blocked([f"Bence {text}, 10/10" for text in INNOCENT[kind]])
    assert [text for result in (alone, in_a_sentence) for text, hit in result.items() if hit] == []


def test_filter_accepts_every_text_of_the_site():
    """The site's own texts, game descriptions included, are a sample of ordinary Turkish and English."""
    texts = [text for lang in ("tr", "en") for text in flatten(dictionary(lang)).values()]
    assert len(texts) > 400 and [text for text, hit in blocked(texts).items() if hit] == []


def test_filter_is_fast_on_hostile_input():
    """Neither backtracking nor a pattern error, which would show up as a failed command."""
    units = ["a", "s", "si", "s ", "s.", "f", "f.", "a5", "$", ".", "www", "sik ", "s\u0131", "son of a ", "a.b ", "\U0001f525", "!", "a-"]
    code = (f"require '{WEB_ROOT}/includes/moderation.php'; $slowest = 0; "
            "foreach (json_decode(stream_get_contents(STDIN)) as $text) { $start = hrtime(true); is_blocked_text($text); "
            "$slowest = max($slowest, hrtime(true) - $start); } echo $slowest / 1e6;")
    texts = [(unit * 1000)[:999] + "\u00e9" for unit in units]
    assert float(docker("exec", "-i", container("web"), "php", "-r", code, input_text=json.dumps(texts)).stdout) < 500


# --------------------------------------------------------------------------- #
# Writing and editing
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("page", GAME_PAGES)
def test_clean_review_waits_for_approval_on_every_game_page(page, alice, bob, admin):
    game = db_scalar(f"SELECT id FROM games WHERE name = '{GAME_PAGES[page]}'")
    add_order(1, SHIPPED, game_id=game), add_review(2, game, 2)
    text = alice.post(page, review(5, "Temiz bir yorum")).text
    assert f'<p role="status" class="message message-info">{SAVED}</p>' in text
    assert db_query(STATE) == [APPROVED, PENDING]
    # The author sees the status and the text in the form, but not in the public list.
    assert badge(text) == ("pending", "Onay Bekliyor") and ">Temiz bir yorum</textarea>" in text and "badge-own" not in text
    for client in (alice, bob, admin, Client()):
        shown = client.get(page).text
        assert shown_average(shown) == ("2,0", 1) and shown.count('<li class="review">') == 1
        assert ("Temiz bir yorum" in shown) == (client is alice)
        assert (badge(shown) is not None) == (client in (alice, bob))

    approve_all(admin)
    assert is_public("Temiz bir yorum", 2, page)
    shown = alice.get(page).text
    assert badge(shown) == ("approved", "Onaylandı") and "badge-own" in shown and shown_average(shown) == ("3,5", 2)


def test_first_review_does_not_show_an_average_before_approval(owner, anon):
    owner.post("doom.php", review(5, "Temiz bir yorum"))
    for client in (owner, anon):
        page = client.get("doom.php").text
        assert "reviews-average" not in page and "henüz değerlendirme yok" in page and "İlk yorumu siz yazın." not in page


@pytest.mark.parametrize("comment", [
    "Siktir git", "s1kt1r git", "siiiiktir", "s-i-k", "f.u.c.k this", "What a shiiiit game", "b1tch", "amına koyayım",
    "Ucuz oyun: http://evil.example", "www.spam.example"])
def test_offensive_review_is_rejected_and_never_public(comment, owner, anon, bob):
    text = owner.post("doom.php", review(1, comment)).text
    assert 'class="message message-warning">' in text and FILTERED in text and SAVED not in text
    assert db_query(STATE) == [AUTO_REJECTED]           # kept, so that an admin can overrule the filter
    assert badge(text) == ("rejected", "Reddedildi") and "İçerik filtresi" in text and f">{comment}</textarea>" in text
    for client in (anon, bob):
        page = client.get("doom.php").text
        assert comment not in page and shown_average(page) is None


@pytest.mark.parametrize("comment", ["Amacı güzel, klasik bir assassin oyunu", "Great classic stealth game", "Sık sık oynuyorum, sıkıntı yok",
                                     "This title passes every class of test. Başarılı!"])
def test_innocent_review_is_not_rejected(comment, owner, admin):
    assert SAVED in owner.post("doom.php", review(5, comment)).text
    assert db_query(STATE) == [PENDING]
    approve_all(admin)
    assert is_public(comment)


def test_editing_an_approved_review_takes_it_off_the_page(owner, admin):
    """Bait and switch: get something harmless approved, then change it."""
    add_review(2, rating=1)
    owner.post("doom.php", review(5, "Harmless"))
    approve_all(admin)
    assert is_public("Harmless", 2)

    assert SAVED in owner.post("doom.php", review(4, "Changed")).text
    assert db_query(STATE) == [APPROVED, PENDING] and not is_public("Changed", 1) and not is_public("Harmless", 1)
    assert shown_average(Client().get("doom.php").text) == ("1,0", 1)
    approve_all(admin)
    assert is_public("Changed", 2)

    assert FILTERED in owner.post("doom.php", review(4, "f.u.c.k")).text
    assert db_query(STATE) == [APPROVED, AUTO_REJECTED] and not is_public("f.u.c.k", 1) and not is_public("Changed", 1)
    # The author can fix it. A changed rating alone needs approval as well.
    assert SAVED in owner.post("doom.php", review(4, "Fixed")).text and db_query(STATE)[1] == PENDING
    approve_all(admin)
    owner.post("doom.php", review(1, "Fixed"))
    assert db_query(STATE)[1] == PENDING and not is_public("Fixed", 1)


def test_resubmitting_after_an_admin_rejected_it(owner, admin):
    owner.post("doom.php", review(2, "Konu dışı"))
    moderate(admin, db_scalar("SELECT id FROM reviews"), "rejected")
    page = owner.get("doom.php").text
    assert badge(page) == ("rejected", "Reddedildi") and "Bir yönetici değerlendirmenizi reddetti." in page
    assert SAVED in owner.post("doom.php", review(2, "Konuyla ilgili")).text and db_query(STATE) == [PENDING]
    assert "Değerlendirmeniz silindi." in owner.post("doom.php", {"delete_review": "1"}).text
    assert db_query(STATE) == []


@pytest.mark.parametrize("comment, state", [("Clean", PENDING), ("fuck", AUTO_REJECTED)])
def test_customers_cannot_choose_the_status(comment, state, owner):
    forged = {"status": "approved", "moderation_reason": "", "moderate": "approved", "approve": "1", "is_approved": "1",
              "review[status]": "approved", "status[]": "approved"}
    for _ in range(2):                          # when creating it, and again when editing it
        owner.post("doom.php", review(5, comment, **forged))
        assert db_query(STATE) == [state] and not is_public(comment, 0)


def test_status_stays_visible_when_the_order_is_taken_back(owner):
    owner.post("doom.php", review(5, "Temiz"))
    db_query("UPDATE orders SET status = 'Beklemede'")
    page = owner.get("doom.php").text
    assert 'id="review-form"' not in page and badge(page) == ("pending", "Onay Bekliyor") and 'name="delete_review"' in page


# --------------------------------------------------------------------------- #
# The admin queue
# --------------------------------------------------------------------------- #
def test_only_admins_can_moderate(anon, alice):
    waiting, public = add_review(1, status="pending"), add_review(2)
    for client in (anon, alice):
        for review_id, decision in ((waiting, "approved"), (public, "rejected")):
            for form in ({"moderate": decision, "id": review_id}, {"id": review_id, "rating": 5, "comment": "x", "status": decision}):
                response = client.post("admin_reviews.php", form, follow=False)
                assert response.status_code == 303 and response.headers["Location"] == "admin_login.php" and response.text == ""
        # Nor through a page they may post to, nor with the token of the store.
        client.post("doom.php", {"moderate": "approved", "id": waiting, "save_review": "1"})
    assert db_query(STATE) == [PENDING, APPROVED]


def test_moderation_needs_post_and_a_token(admin):
    waiting = add_review(1, status="pending")
    admin.get("admin_reviews.php", moderate="approved", id=waiting)
    assert admin.post("admin_reviews.php", {"moderate": "approved", "id": waiting}, csrf=False).status_code == 403
    assert db_query(STATE) == [PENDING]


def test_approve_reject_and_override_update_the_average_at_once(admin, anon):
    def average():
        return shown_average(anon.get("doom.php").text)

    add_carol()
    waiting = add_review(1, rating=5, status="pending")
    filtered = add_review(2, rating=2, status="rejected", reason="auto_filter")
    add_review(3, rating=2)
    assert average() == ("2,0", 1)
    assert "Değerlendirme onaylandı ve yayınlandı." in moderate(admin, waiting).text
    assert average() == ("3,5", 2)
    # Overruling the filter clears its reason.
    moderate(admin, filtered)
    assert average() == ("3,0", 3) and db_query(STATE) == [APPROVED, APPROVED, APPROVED]
    assert "Değerlendirme reddedildi." in moderate(admin, waiting, "rejected").text
    assert average() == ("2,0", 2) and db_query(STATE)[0] == ADMIN_REJECTED
    moderate(admin, waiting)
    assert average() == ("3,0", 3) and db_query(STATE)[0] == APPROVED


def test_moderating_does_not_mark_the_review_as_edited(owner, admin, anon):
    owner.post("doom.php", review(5, "Temiz"))
    db_query("UPDATE reviews SET created_at = '2026-01-02 03:04:05', updated_at = '2026-01-02 03:04:05'")
    approve_all(admin)
    assert "(düzenlendi)" not in anon.get("doom.php").text


def test_admin_cannot_approve_a_text_that_changed_meanwhile(owner, admin):
    """The author edits the review between the moment the admin reads it and the click."""
    owner.post("doom.php", review(5, "What the admin reads"))
    review_id = db_scalar("SELECT id FROM reviews")
    version = re.search(r'name="version" value="(\w{64})"', admin.get("admin_reviews.php").text)[1]
    owner.post("doom.php", review(5, "What the author publishes"))
    form = {"moderate": "approved", "id": review_id}
    for stale in (form | {"version": version}, form, form | {"version": ""}, form | {"version[]": version}):
        assert "siz sayfayı açtıktan sonra değişti" in admin.post("admin_reviews.php", stale).text
        assert db_query(STATE) == [PENDING]
    moderate(admin, review_id)
    assert is_public("What the author publishes")


def test_moderation_input_is_validated(admin):
    waiting = add_review(1, status="pending")
    for decision in ("", "pending", "APPROVED", "approved ", "x' OR '1'='1"):
        assert "Geçersiz istek." in moderate(admin, waiting, decision).text, decision
    for bad_id in ("", "0", "-1", "1 OR 1=1", "x"):
        assert "Geçersiz istek." in moderate(admin, waiting, id=bad_id).text, bad_id
    assert "Değerlendirme bulunamadı." in moderate(admin, waiting, id=999).text
    form = {"id": waiting, "rating": 5, "comment": "x"}
    for status in ("", "public", "approved'"):
        assert "Geçersiz istek." in admin.post("admin_reviews.php", form | {"status": status}).text, status
    assert db_query("SELECT rating, comment, status FROM reviews") == [["4", "Review of alice", "pending"]]


def test_admin_edit_keeps_or_sets_the_status(owner, admin):
    owner.post("doom.php", review(1, "fuck"))
    review_id = db_scalar("SELECT id FROM reviews")
    form = admin.get("admin_reviews.php", id=review_id).text
    assert '<option value="rejected" selected>Reddedildi</option>' in form

    def edit(comment, **status):
        page = edit_review(admin, review_id, 3, comment, **status).text
        assert "Değerlendirme güncellendi." in page
        return db_query(STATE)[0]

    assert edit("Still bad") == AUTO_REJECTED and edit("Still bad", status="rejected") == AUTO_REJECTED
    assert edit("Cleaned up", status="approved") == APPROVED and is_public("Cleaned up")
    # The filter is for customers. An admin's edit does not run into it, nor back to the queue.
    assert edit("Corvo Attano") == APPROVED and edit("the word shit, quoted") == APPROVED
    assert edit("x", status="rejected") == ADMIN_REJECTED and edit("x", status="pending") == PENDING
    # The author keeps full control of the review.
    page = owner.get("doom.php").text
    assert 'id="review-form"' in page and 'name="delete_review"' in page
    assert SAVED in owner.post("doom.php", review(5, "Mine again")).text
    assert db_query("SELECT comment, status FROM reviews") == [["Mine again", "pending"]]


TABS = {"tr": ("Tümü", "Onay Bekliyor", "Onaylandı", "Reddedildi"), "en": ("All", "Pending Approval", "Approved", "Rejected")}


@pytest.mark.parametrize("lang", TABS)
def test_filter_tabs(lang, admin):
    use(admin, lang)
    add_carol()
    waiting, public = add_review(1, status="pending"), add_review(2)
    filtered = add_review(1, DEATHLOOP, status="rejected", reason="auto_filter")
    refused = add_review(2, DEATHLOOP, status="rejected", reason="admin_rejected")
    expected = {"": [refused, filtered, public, waiting], "pending": [waiting], "approved": [public], "rejected": [refused, filtered]}
    for (status, ids), label in zip(expected.items(), TABS[lang], strict=True):
        page = admin.get("admin_reviews.php", **({"status": status} if status else {})).text
        assert listed(page) == [str(i) for i in ids]
        tabs = re.findall(r'<a href="admin_reviews\.php(?:\?status=(\w+))?"( aria-current="page")?>([^<]+) <span class="tab-count">(\d+)<', page)
        assert [(t[0], t[2], int(t[3])) for t in tabs] == [(s, l, len(i)) for (s, i), l in zip(expected.items(), TABS[lang])]
        assert [t[2] for t in tabs if t[1]] == [label]
    rows = dict(re.findall(r'<tr>\s*<td>(\d+)</td>(.*?)</tr>', admin.get("admin_reviews.php").text, re.S))
    auto, by_admin = {"tr": ("Otomatik Filtre", "Yönetici"), "en": ("Auto Filter", "Admin")}[lang]
    assert "badge-rejected" in rows[str(filtered)] and f"<small>{auto}</small>" in rows[str(filtered)]
    assert f"<small>{by_admin}</small>" in rows[str(refused)] and auto not in rows[str(refused)] + rows[str(waiting)]
    # Only decisions that change something are offered.
    for review_id, decisions in ((waiting, ["approved", "rejected"]), (public, ["rejected"]), (filtered, ["approved"])):
        assert re.findall(r'name="moderate" value="(\w+)"', rows[str(review_id)]) == decisions


@pytest.mark.parametrize("status", ["x", "", "PENDING", "' OR '1'='1", "pending'--", "../x", '"><script>posc</script>'])
def test_unknown_filter_shows_everything(status, admin):
    add_review(1, status="pending"), add_review(2)
    response = admin.get("admin_reviews.php", status=status)
    assert response.status_code == 200 and len(listed(response.text)) == 2 and "<script>posc" not in response.text
    assert re.search(r'href="admin_reviews\.php" aria-current="page">Tümü', response.text)
    assert len(listed(admin.get("admin_reviews.php", **{"status[]": "pending"}).text)) == 2


def test_actions_return_to_the_same_tab(admin):
    first, second = add_review(1, status="pending"), add_review(2, status="pending")
    page = admin.get("admin_reviews.php", status="pending")
    assert page.text.count('action="admin_reviews.php?status=pending"') == 6
    assert f'href="admin_reviews.php?status=pending&amp;id={first}"' in page.text
    version = re.search(rf'value="{first}">\s*<input type="hidden" name="version" value="(\w+)"', page.text)[1]
    done = admin.post("admin_reviews.php?status=pending", {"moderate": "approved", "id": first, "version": version})
    assert done.url.endswith("/admin_reviews.php?status=pending") and listed(done.text) == [str(second)]
    # A tab name is never copied into the redirect.
    response = admin.post("admin_reviews.php?status=//evil.example", {"delete": second}, follow=False)
    assert response.headers["Location"] == "admin_reviews.php"


def test_waiting_reviews_are_counted_in_the_menu_and_on_the_dashboard(admin):
    def counts():
        page = admin.get("admin.php").text
        menu = re.search(r'<span class="nav-count"[^>]*>(\d+)</span>', page)
        card = re.search(r'href="admin_reviews\.php\?status=pending">\s*<strong>(\d+)</strong>\s*<span>Onay Bekleyen Değerlendirmeler<', page)
        return menu and int(menu[1]), int(card[1]), "stat-waiting" in page

    add_review(2), add_review(2, DEATHLOOP, status="rejected", reason="auto_filter")
    assert counts() == (None, 0, False)
    waiting = add_review(1, status="pending"), add_review(1, DEATHLOOP, status="pending")
    assert counts() == (2, 2, True)
    for page in ("admin_users.php", "admin_orders.php", "admin_contacts.php"):
        assert re.search(r'class="nav-count"[^>]*>2<', admin.get(page).text)
    moderate(admin, waiting[0]), moderate(admin, waiting[1], "rejected")
    assert counts() == (None, 0, False)


def test_moderation_in_english(owner, admin, anon):
    use(owner, "en"), use(anon, "en")
    page = owner.post("doom.php", review(5, "Great classic stealth game")).text
    assert "It will be published once an admin approves it." in page and badge(page) == ("pending", "Pending Approval")
    approve_all(admin)
    assert badge(owner.get("doom.php").text) == ("approved", "Approved") and "Great classic" in anon.get("doom.php").text
    page = owner.post("doom.php", review(1, "sh1t")).text
    assert "automatically rejected by the content filter" in page and badge(page) == ("rejected", "Rejected")
    use(admin, "en")
    assert "The review has been approved and published." in moderate(admin, db_scalar("SELECT id FROM reviews")).text


# --------------------------------------------------------------------------- #
# Database
# --------------------------------------------------------------------------- #
def test_database_defaults_to_pending():
    db_query(f"INSERT INTO reviews (game_id, user_id, rating, comment) VALUES ({DOOM}, 1, 5, 'x')")
    assert db_query(STATE) == [PENDING]
    with pytest.raises(AssertionError, match="Data truncated"):
        db_query("UPDATE reviews SET status = 'published'")
    index = db_query("SELECT column_name FROM information_schema.statistics WHERE table_schema = DATABASE() "
                     "AND table_name = 'reviews' AND index_name = 'ix_reviews_game_status' ORDER BY seq_in_index")
    assert index == [["game_id"], ["status"]]
