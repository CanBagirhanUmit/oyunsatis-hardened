"""
Shared fixtures for the regression suite, which runs against the hardened stack
from docker-compose.yml (`docker compose up -d --build --wait`).

Every test starts from the same state: the seeded games, no orders, reviews or
messages, and two customers, alice and bob. The suite WIPES the data of the stack it runs
against, so point it at a disposable one only.

To run files in parallel, give each its own stack through COMPOSE_PROJECT_NAME
and WEB_PORT; both are honoured here and by docker compose.
"""
import os
import re
import shutil
import struct
import subprocess
import time
import zlib
from pathlib import Path

import pytest
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
# Not "localhost": Windows tries IPv6 first and loses two seconds per request,
# because the port is published on 127.0.0.1 only.
BASE = f"http://127.0.0.1:{os.environ.get('WEB_PORT', '8080')}/webproje"
WEB_ROOT = "/var/www/html/webproje"
TIMEOUT = 20

# Exists only inside the disposable test database.
PASSWORD = "Test-only-passw0rd"

PENDING = "Beklemede"
SHIPPED = "Gönderildi"
OUT_OF_STOCK = "İptal Edildi (Stokta Kalmadı)"
USER_CANCELLED = "Sipariş Kullanıcı Tarafından İptal Edildi"

DOOM, DEATHLOOP = 96, 95

CUSTOMER_COOKIE, ADMIN_COOKIE = "OYUNSATIS_SID", "OYUNSATIS_ADMIN_SID"


# --------------------------------------------------------------------------- #
# Docker and database access
# --------------------------------------------------------------------------- #
def _docker_exe():
    """Locate docker.exe even when PATH was stale when this shell started."""
    found = shutil.which("docker")
    if found:
        return found
    fallback = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
    if os.path.exists(fallback):
        return fallback
    raise RuntimeError("docker CLI not found on PATH or in Docker Desktop's bin")


DOCKER = _docker_exe()
_containers = {}


def docker(*args, input_text=None, check=True):
    proc = subprocess.run(
        [DOCKER, *args], cwd=REPO_ROOT, input=input_text,
        capture_output=True, text=True, encoding="utf-8",
    )
    if check and proc.returncode != 0:
        raise AssertionError(f"docker {args[0]} failed ({proc.returncode}):\n{proc.stdout}\n{proc.stderr}")
    return proc


def container(service):
    if service not in _containers:
        _containers[service] = docker("compose", "ps", "-q", service).stdout.strip()
    return _containers[service]


def web_exec(*cmd, user="root", **kwargs):
    return docker("exec", "-u", user, container("web"), *cmd, **kwargs)


def db_exec(script, input_text=None, check=True):
    """Run a shell script in the db container, where the secrets are."""
    return docker("exec", "-i", container("db"), "sh", "-c", script, input_text=input_text, check=check)


def db_query(sql):
    """Run SQL as root. Rows come back as lists of strings."""
    out = db_exec(
        'MYSQL_PWD="$MARIADB_ROOT_PASSWORD" exec mariadb -uroot '
        '--default-character-set=utf8mb4 --batch --skip-column-names "$MARIADB_DATABASE"',
        input_text=sql,
    ).stdout
    return [line.split("\t") for line in out.splitlines() if line]


def db_scalar(sql):
    rows = db_query(sql)
    return rows[0][0] if rows else None


def web_logs(since):
    proc = docker("logs", "--since", str(since), container("web"))
    return proc.stdout + proc.stderr


def upload_files(directory):
    return set(web_exec("ls", "-A", f"{WEB_ROOT}/{directory}").stdout.split())


# --------------------------------------------------------------------------- #
# HTTP client
# --------------------------------------------------------------------------- #
class Client:
    """
    A browser stand-in: keeps cookies and sends the CSRF token on POST. The store
    and the admin panel have separate sessions, so the token depends on the page.
    """

    def __init__(self):
        self.http = requests.Session()

    def get(self, page, follow=True, **params):
        return self.http.get(f"{BASE}/{page}", params=params, allow_redirects=follow, timeout=TIMEOUT)

    def token(self, page="login.php"):
        form = self.get("admin_login.php" if page.startswith("admin") else "login.php").text
        return re.search(r'name="csrf_token" value="([0-9a-f]{64})"', form).group(1)

    def post(self, page, data=None, files=None, follow=True, csrf=True):
        data = dict(data or {})
        if csrf:
            data.setdefault("csrf_token", self.token(page))
        return self.http.post(f"{BASE}/{page}", data=data, files=files, allow_redirects=follow, timeout=TIMEOUT)

    def login(self, username, password=PASSWORD, page="login.php"):
        return self.post(page, {"username": username, "password": password}, follow=False)

    def session_id(self, cookie=CUSTOMER_COOKIE):
        return self.http.cookies.get(cookie)


def signed_in_as(page, username):
    """Whether the header of a storefront page shows this customer."""
    return f'<span class="user-name" title="{username}">{username}</span>' in page.text


def redirects_to(response, page):
    return response.status_code == 303 and response.headers["Location"] == page


@pytest.fixture
def anon():
    return Client()


def _customer(name):
    client = Client()
    assert redirects_to(client.login(name), "index.php")
    return client


@pytest.fixture
def alice():
    return _customer("alice")


@pytest.fixture
def bob():
    return _customer("bob")


@pytest.fixture(scope="session")
def admin_credentials():
    lines = db_exec('printf "%s\\n%s\\n" "$ADMIN_USERNAME" "$ADMIN_PASSWORD"').stdout.splitlines()
    return lines[0], lines[1]


@pytest.fixture
def admin(admin_credentials):
    client = Client()
    assert redirects_to(client.login(*admin_credentials, page="admin_login.php"), "admin.php")
    return client


# --------------------------------------------------------------------------- #
# Known state for every test
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def reset_sql():
    """Rebuild the database from the real init files, then snapshot the games."""
    for _ in range(30):
        try:
            if requests.get(f"{BASE}/login.php", timeout=3).status_code == 200:
                break
        except requests.RequestException:
            pass
        time.sleep(1)
    else:
        pytest.exit(f"No stack at {BASE}. Run `docker compose up -d --build --wait` first.", returncode=2)

    db_exec(
        'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; set -e; '
        'mariadb -uroot -e "DROP DATABASE $MARIADB_DATABASE; CREATE DATABASE $MARIADB_DATABASE; '
        'CREATE DATABASE IF NOT EXISTS test_snapshot"; '
        'mariadb -uroot "$MARIADB_DATABASE" < /docker-entrypoint-initdb.d/01-init.sql; '
        'sh /docker-entrypoint-initdb.d/02-accounts.sh'
    )
    db_query("CREATE OR REPLACE TABLE test_snapshot.games AS SELECT * FROM games")
    # A cheap hash, for these two accounts only: it keeps the many test logins fast.
    hashed = web_exec("php", "-r", "echo password_hash($argv[1], PASSWORD_BCRYPT, ['cost' => 4]);", PASSWORD).stdout
    return f"""
        SET foreign_key_checks = 0;
        TRUNCATE reviews; TRUNCATE users; TRUNCATE orders; TRUNCATE contacts; TRUNCATE login_attempts; TRUNCATE games;
        SET foreign_key_checks = 1;
        INSERT INTO games SELECT * FROM test_snapshot.games;
        INSERT INTO users (id, username, email, password, card_last4, card_name, exp_date) VALUES
            (1, 'alice', 'alice@example.com', '{hashed}', '4242', 'Test Alice', '12/99'),
            (2, 'bob',   'bob@example.com',   '{hashed}', '1881', 'Test Bob',   '12/99');
    """


@pytest.fixture(autouse=True)
def known_state(reset_sql):
    db_query(reset_sql)


def add_order(user_id, status=PENDING, age_minutes=0, game_id=DOOM):
    """Insert an order directly. A pending or shipped one has already taken stock."""
    name = {1: "alice", 2: "bob", 3: "carol"}[user_id]
    return int(db_scalar(f"""
        INSERT INTO orders (user_id, username, email, game_id, game_name, game_price,
                            card_last4, card_name, exp_date, status, last_edit)
        VALUES ({user_id}, '{name}', '{name}@example.com', {game_id}, 'Order of {name}', 179,
                '4242', 'Test', '12/99', '{status}', NOW() - INTERVAL {age_minutes} MINUTE);
        SELECT LAST_INSERT_ID();"""))


def add_review(user_id, game_id=DOOM, rating=4, comment=None, status="approved", reason=None):
    """Insert a review directly. It is public unless another status is given."""
    comment = comment or f"Review of {({1: 'alice', 2: 'bob', 3: 'carol'})[user_id]}"
    return int(db_scalar(f"""
        INSERT INTO reviews (game_id, user_id, rating, comment, status, moderation_reason)
        VALUES ({game_id}, {user_id}, {rating}, '{comment.replace("'", "''")}', '{status}', {f"'{reason}'" if reason else "NULL"});
        SELECT LAST_INSERT_ID();"""))


def moderate(admin, review_id, decision="approved", **changes):
    """Press the approve or reject button of a review in the admin panel."""
    listing = admin.get("admin_reviews.php").text
    version = re.search(rf'name="id" value="{review_id}">\s*<input type="hidden" name="version" value="([0-9a-f]{{64}})"', listing)[1]
    return admin.post("admin_reviews.php", {"moderate": decision, "id": review_id, "version": version} | changes)


def edit_review(admin, review_id, rating=4, comment="x", **changes):
    """Open the edit form of a review in the admin panel and save it."""
    form = admin.get("admin_reviews.php", id=review_id).text.split('class="panel admin-form"')[1]
    version = re.search(r'name="version" value="([0-9a-f]{64})"', form)[1]
    return admin.post("admin_reviews.php", {"id": review_id, "version": version, "rating": rating, "comment": comment} | changes)


def approve_all(admin):
    """Approve every review that is waiting, one by one, as an admin would."""
    for (review_id,) in db_query("SELECT id FROM reviews WHERE status = 'pending' ORDER BY id"):
        assert "Değerlendirme onaylandı" in moderate(admin, review_id).text


def add_carol():
    """A third customer, with the same password as the other two."""
    db_query("INSERT INTO users (id, username, email, password) "
             "SELECT 3, 'carol', 'carol@example.com', password FROM users WHERE id = 1")


def order_status(order_id):
    return db_scalar(f"SELECT status FROM orders WHERE id = {order_id}")


def stock(game_id=DOOM):
    return int(db_scalar(f"SELECT quantity FROM games WHERE id = {game_id}"))


def set_stock(quantity, game_id=DOOM):
    db_query(f"UPDATE games SET quantity = {quantity} WHERE id = {game_id}")


# --------------------------------------------------------------------------- #
# Form data and files
# --------------------------------------------------------------------------- #
def png(width=2, height=2):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + b"\x80\x20\xa0" * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def profile_form(name="alice", **changes):
    return {"username": name, "email": f"{name}@example.com", "password": "",
            "card_name": "Test Card", "card_no": "", "exp_date": "12/99"} | changes


def game_form(**changes):
    return {"name": "New Game", "price": "50", "link": "doom.php", "quantity": "3"} | changes
