# Hardened runtime. docker-compose.yml publishes it on 127.0.0.1 only.

# 8.5.14 = PHP security release of 2026-12-17. The digest makes builds repeatable.
ARG PHP_IMAGE=php:8.5.14-apache-trixie@sha256:482f5e761acf3dae9115046094165205ec33f6492de9d0f1fc714a634f2b2d5e
FROM ${PHP_IMAGE}

RUN docker-php-ext-install mysqli \
    && a2enmod headers \
    && a2dismod -f status autoindex \
    && echo "ServerName localhost" > /etc/apache2/conf-available/servername.conf \
    && a2enconf servername

COPY docker/php/hardened.ini /usr/local/etc/php/php.ini
COPY docker/apache/zz-hardening.conf /etc/apache2/conf-enabled/zz-hardening.conf

WORKDIR /var/www/html/webproje
COPY *.php *.css *.woff *.woff2 ./
COPY includes/ ./includes/
COPY js/ ./js/
COPY photos/ ./photos/
# Only the upload folders are writable by Apache. Uploads stay in Docker volumes
# and never reach the repository on the host.
COPY --chown=www-data:www-data uploads/ ./uploads/
COPY --chown=www-data:www-data useruploads/ ./useruploads/

# Fail the build on a syntax error or a broken Apache configuration.
RUN find . -name '*.php' -exec php -l {} + > /dev/null \
    && SESSION_COOKIE_SECURE=0 apache2ctl configtest

# Record the exact PHP version in the container log on every start.
CMD ["sh", "-c", "php -v && exec apache2-foreground"]
