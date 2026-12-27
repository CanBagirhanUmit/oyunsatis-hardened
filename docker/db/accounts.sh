#!/bin/sh
# Creates the least-privilege database user and the first admin account from
# environment variables. Runs once, after init.sql, when the volume is empty.
set -eu

fail() {
    echo "accounts.sh: $1" >&2
    echo "accounts.sh: fix .env, then run 'docker compose down -v' and start again." >&2
    exit 1
}

case "$APP_DB_USER" in
    root | *[!A-Za-z0-9_]*) fail "DB_USER must use only A-Z a-z 0-9 _ and must not be root" ;;
esac
case "$MARIADB_DATABASE" in
    *[!A-Za-z0-9_]*) fail "DB_NAME must use only A-Z a-z 0-9 _" ;;
esac
case "$ADMIN_USERNAME" in
    *[!A-Za-z0-9_.-]*) fail "ADMIN_USERNAME must use only A-Z a-z 0-9 _ . -" ;;
esac
[ "${#ADMIN_PASSWORD}" -ge 12 ] || fail "ADMIN_PASSWORD must be at least 12 characters"
[ "$(printf '%s' "$ADMIN_PASSWORD" | wc -c)" -le 72 ] || fail "ADMIN_PASSWORD must be at most 72 bytes"

db_password=$(printf '%s' "$APP_DB_PASSWORD" | sed "s/[\\\\']/\\\\&/g")

# bcrypt, cost 12: the format PHP's password_verify() expects. The plaintext is
# read from the environment, so it never appears in a process list or in SQL.
admin_hash=$(perl -e '
    open(my $r, "<:raw", "/dev/urandom") or die; read($r, my $b, 22) == 22 or die;
    my @c = (".", "/", "A".."Z", "a".."z", "0".."9");
    my $salt = join "", map { $c[ord($_) % 64] } split //, $b;
    my $h = crypt($ENV{ADMIN_PASSWORD}, "\$2y\$12\$$salt");
    die "bcrypt unavailable" unless defined $h && length($h) == 60;
    print $h;')

export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"
mariadb -uroot --protocol=socket "$MARIADB_DATABASE" <<SQL
CREATE OR REPLACE USER '$APP_DB_USER'@'%' IDENTIFIED BY '$db_password';
GRANT SELECT, INSERT, UPDATE, DELETE ON users          TO '$APP_DB_USER'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON games          TO '$APP_DB_USER'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON orders         TO '$APP_DB_USER'@'%';
GRANT SELECT, INSERT, UPDATE, DELETE ON reviews        TO '$APP_DB_USER'@'%';
GRANT SELECT, INSERT, DELETE         ON contacts       TO '$APP_DB_USER'@'%';
GRANT SELECT, INSERT, DELETE         ON login_attempts TO '$APP_DB_USER'@'%';
GRANT SELECT                         ON admin          TO '$APP_DB_USER'@'%';

INSERT INTO admin (username, password) VALUES ('$ADMIN_USERNAME', '$admin_hash')
ON DUPLICATE KEY UPDATE password = VALUES(password);
SQL
