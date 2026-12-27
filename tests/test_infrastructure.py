"""Runtime layer: PHP, Apache, MariaDB and container hardening."""
import json
import os
import re
import subprocess

import pytest
import requests

from conftest import (BASE, DOCKER, REPO_ROOT, TIMEOUT, WEB_ROOT, container, db_exec, db_query, db_scalar,
                      docker, web_exec)

SITE_ROOT = BASE.rsplit("/", 1)[0]


def fetch(path, **kwargs):
    return requests.get(f"{BASE}/{path}", timeout=TIMEOUT, allow_redirects=False, **kwargs)


# --------------------------------------------------------------------------- #
# PHP
# --------------------------------------------------------------------------- #
def test_php_version_is_patched():
    assert web_exec("php", "-r", "echo PHP_VERSION;").stdout == "8.5.14"


def test_php_settings():
    expected = {
        "display_startup_errors": "0", "log_errors": "1", "expose_php": "", "output_buffering": "0",
        "allow_url_fopen": "", "open_basedir": f"{WEB_ROOT}:/tmp", "zend.exception_ignore_args": "1",
        "session.cookie_httponly": "1", "session.cookie_samesite": "Lax", "session.use_strict_mode": "1",
        "session.use_only_cookies": "1", "session.upload_progress.enabled": "",
        "upload_max_filesize": "4M", "post_max_size": "5M", "memory_limit": "64M", "max_file_uploads": "1",
    }
    code = "foreach (array_slice($argv, 1) as $k) $r[$k] = (string) ini_get($k); echo json_encode($r);"
    actual = json.loads(web_exec("php", "-r", code, *expected).stdout)
    # An "Off" boolean reads back as either "" or "0".
    assert {k: v or "0" for k, v in actual.items()} == {k: v or "0" for k, v in expected.items()}
    # The command line always turns display_errors on, so check the file for that one.
    # test_f25 shows the effect on a real page.
    ini = web_exec("cat", "/usr/local/etc/php/php.ini").stdout
    assert re.findall(r"^display_errors = (\w+)", ini, re.M) == ["Off"]


def test_command_execution_functions_are_disabled():
    code = "foreach (['exec','system','shell_exec','passthru','proc_open','popen'] as $f) echo (int) function_exists($f);"
    assert web_exec("php", "-r", code).stdout == "000000"


def test_f18_secure_cookie_flag_follows_the_environment():
    code = "echo ini_get('session.cookie_secure');"
    on = docker("exec", "-e", "SESSION_COOKIE_SECURE=1", container("web"), "php", "-r", code).stdout
    off = docker("exec", "-e", "SESSION_COOKIE_SECURE=0", container("web"), "php", "-r", code).stdout
    assert (on, off) == ("1", "0")


# --------------------------------------------------------------------------- #
# Apache
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", ["login.php", "style.css", "missing-page", "includes/db.php", "uploads/1.jpeg"])
def test_security_headers_on_every_response(path):
    headers = fetch(path).headers
    csp = headers["Content-Security-Policy"]
    assert "unsafe" not in csp and "http" not in csp
    assert "script-src 'self';" in csp and "style-src 'self';" in csp and "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Referrer-Policy"] == "same-origin"
    assert headers["Server"] == "Apache"
    assert "X-Powered-By" not in headers


def test_error_pages_have_no_server_signature():
    body = fetch("missing-page").text
    assert "Apache" not in body and "Debian" not in body


def test_trace_and_status_are_unavailable():
    assert requests.request("TRACE", f"{BASE}/login.php", timeout=TIMEOUT).status_code == 405
    # Ask from inside the container, where Debian's default would allow it.
    status = web_exec("curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "http://localhost/server-status").stdout
    assert status == "404"


@pytest.mark.parametrize("path", ["includes/", "includes/bootstrap.php", "includes/db.php", "includes/lang/",
                                  "includes/lang/en.php", "uploads/", "useruploads/"])
def test_internal_paths_are_forbidden(path):
    assert fetch(path).status_code == 403


@pytest.mark.parametrize("directory", ["uploads", "useruploads"])
def test_f02_f03_nothing_but_images_is_served_from_upload_folders(directory):
    """Even a script that somehow lands in the folder neither runs nor leaks."""
    names = ["zz_t.php", "zz_t.phtml", "zz_t.phar", "zz_t.php.jpg", "zz_t.html", "zz_t.svg", ".htaccess"]
    folder = f"{WEB_ROOT}/{directory}"
    write = "cd $1; shift; for f in \"$@\"; do printf '%s' '<?php echo 6*7, \"RAN\"; ?>' > $f; done"
    web_exec("sh", "-c", write, "sh", folder, *names, user="www-data")
    try:
        for name in names:
            response = fetch(f"{directory}/{name}")
            assert response.status_code == 403, name
            assert "RAN" not in response.text, name
        # The PHP engine itself is off here, whatever the file is called.
        web_exec("cp", f"{folder}/zz_t.php", f"{folder}/zz_t.jpg", user="www-data")
        assert "42RAN" not in fetch(f"{directory}/zz_t.jpg").text
    finally:
        web_exec("sh", "-c", f"rm -f {folder}/zz_t* {folder}/.htaccess", user="www-data")


# --------------------------------------------------------------------------- #
# F-15  SQL dump served from the web root
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("path", [
    "database/127_0_0_1.sql", "database/", "docker/db/init.sql", "init.sql", ".env", "docker-compose.yml",
    "SECURITY_AUDIT.md", "tests/conftest.py", ".git/config",
])
def test_f15_no_private_file_is_downloadable(path):
    assert fetch(path).status_code in (403, 404)


def test_f15_image_contains_no_sql_or_secrets():
    found = web_exec("sh", "-c", "find /var/www -name '*.sql' -o -name '.env*' -o -name '*.md' -o -name '*.yml'").stdout
    assert found == ""


# --------------------------------------------------------------------------- #
# F-08 / F-11  The seed ships no accounts, card data or personal data
# --------------------------------------------------------------------------- #
def test_f08_f11_seed_contains_only_games():
    seed = (REPO_ROOT / "docker/db/init.sql").read_text(encoding="utf-8")
    assert re.findall(r"INSERT INTO `?(\w+)", seed) == ["games"]
    assert not re.search(r"\b\d{16}\b", seed)


def test_f08_f16_stack_refuses_to_start_without_secrets():
    names = ("DB_", "ADMIN_")
    env = {k: v for k, v in os.environ.items() if not k.startswith(names)}
    proc = subprocess.run([DOCKER, "compose", "--env-file", ".env.example", "config", "-q"],
                          cwd=REPO_ROOT, env=env, capture_output=True, text=True)
    assert proc.returncode != 0
    assert "in .env" in proc.stderr


@pytest.mark.parametrize("password", ["admin", "short", "x" * 73])
def test_f08_weak_admin_password_is_refused(password):
    before = db_scalar("SELECT password FROM admin")
    proc = db_exec(f"ADMIN_PASSWORD={password} sh /docker-entrypoint-initdb.d/02-accounts.sh", check=False)
    assert proc.returncode != 0 and "ADMIN_PASSWORD" in proc.stderr
    assert db_scalar("SELECT password FROM admin") == before


# --------------------------------------------------------------------------- #
# F-16  Database access as root with an empty password
# --------------------------------------------------------------------------- #
def app_sql(sql):
    """Run SQL with the website's own database account."""
    return db_exec('MYSQL_PWD="$APP_DB_PASSWORD" mariadb -h db -u"$APP_DB_USER" "$MARIADB_DATABASE"',
                   input_text=sql, check=False)


def test_f16_root_needs_a_password_and_has_no_network_login():
    assert db_exec("mariadb -uroot -e 'SELECT 1'", check=False).returncode != 0
    assert db_query("SELECT host FROM mysql.user WHERE user = 'root'") == [["localhost"]]
    remote = db_exec('MYSQL_PWD="$MARIADB_ROOT_PASSWORD" mariadb -h db -uroot -e "SELECT 1"', check=False)
    assert "Access denied" in remote.stderr


def test_f16_website_uses_its_own_account():
    assert web_exec("sh", "-c", 'echo "$DB_USER"').stdout.strip() != "root"
    assert "ROOT" not in web_exec("env").stdout
    assert app_sql("SELECT COUNT(*) FROM games").returncode == 0


@pytest.mark.parametrize("sql", [
    "DROP TABLE users",
    "ALTER TABLE users ADD x INT",
    "CREATE TABLE x (id INT)",
    "INSERT INTO admin (username, password) VALUES ('x', 'x')",
    "UPDATE admin SET password = 'x'",
    "SELECT * FROM mysql.user",
    "SELECT 1 INTO OUTFILE '/tmp/x'",
    "GRANT ALL ON *.* TO CURRENT_USER()",
])
def test_f16_website_account_is_least_privilege(sql):
    proc = app_sql(sql)
    assert proc.returncode != 0 and "denied" in proc.stderr


def test_mariadb_is_strict_and_isolated():
    mode = db_scalar("SELECT @@GLOBAL.sql_mode")
    assert "STRICT_TRANS_TABLES" in mode and "STRICT_ALL_TABLES" in mode
    assert db_scalar("SELECT @@local_infile") == "0"
    inspect = docker("inspect", "-f", "{{json .NetworkSettings.Ports}}", container("db")).stdout
    assert "HostPort" not in inspect
    assert db_exec("test -e /var/www/html", check=False).returncode != 0


# --------------------------------------------------------------------------- #
# Container
# --------------------------------------------------------------------------- #
def test_web_container_is_locked_down():
    inspect = docker("inspect", "-f", "{{.HostConfig.ReadonlyRootfs}} {{.HostConfig.CapDrop}} "
                     "{{.HostConfig.SecurityOpt}} {{json .NetworkSettings.Ports}}", container("web")).stdout
    assert inspect.startswith("true [ALL] [no-new-privileges:true]")
    assert '"HostIp":"127.0.0.1"' in inspect and "0.0.0.0" not in inspect
    # The application cannot rewrite its own code.
    write = web_exec("sh", "-c", f"echo x > {WEB_ROOT}/index.php", check=False)
    assert "Read-only file system" in write.stderr


def test_site_root_exposes_nothing():
    assert requests.get(f"{SITE_ROOT}/", timeout=TIMEOUT).status_code in (403, 404)
