# OyunSatış: from vulnerable PHP storefront to hardened release

An end-to-end application security project on a legacy PHP/MySQL digital game store: a white-box
and black-box **audit**, working **exploits** for the findings, full **remediation**, and a
**UI modernization** that runs under a strict Content Security Policy.

| | |
|---|---|
| **Runtime** | PHP 8.5.14 on Apache, MariaDB 10.11.20, both pinned by image digest |
| **Findings** | 26 found, 26 fixed (8 critical, 6 high, 9 medium, 3 low), then 5 more in a final red-team audit, all fixed (2 medium, 3 low) |
| **Verification** | 477 automated tests against the live Docker stack |
| **Languages** | Turkish (default) and English, switched with one click |
| **Dependencies** | No PHP framework, no JavaScript library, no CDN: the site works offline |

![Storefront home page as a guest](docs/screenshots/home-guest.jpg)

| Catalog, signed in | Game page |
|---|---|
| ![Game catalog](docs/screenshots/catalog.jpg) | ![Game detail page](docs/screenshots/game-detail.jpg) |
| **Cart** | **Admin panel** |
| ![Shopping cart](docs/screenshots/cart.jpg) | ![Active orders in the admin panel](docs/screenshots/admin-orders.jpg) |
| **In Turkish, before the order has shipped** | **Login** |
| ![Game page in Turkish with reviews locked](docs/screenshots/game-detail-turkish.jpg) | ![Login page](docs/screenshots/login.jpg) |

## What Changed From the Original Site

This project started as a legacy PHP/MySQL student storefront with outdated habits: raw database queries,
unprotected admin pages, unvalidated file uploads, and a rigid interface that forced visitors to log in before
they could even browse. Rather than patching it superficially, the entire application was rebuilt around
security, usability, and real-world reliability.

- **Open, Modern Storefront (No Login Wall):** Previously, visitors hit a login screen immediately. Now anyone
  can browse the catalog, use live search suggestions, and switch smoothly between **Turkish and English** on
  every page, including the admin dashboard.
- **Safer Checkout & Real Role Separation:** Checkout now supports one-time card payments where card numbers are
  masked and security codes (CVC) are never stored or logged. Customer accounts and the admin panel run on
  completely separate sessions, so a regular account can never cross into administrative access.
- **Verified Reviews & Two-Layer Moderation:** Only customers whose order has actually shipped can leave a review.
  Every submission is checked first by an automated profanity and spam filter, then reviewed by an admin before
  going public — including checks that stop users from sneaking offensive names or edits through after approval.
- **Closed Real-World Attack Paths:** Eliminated the classic web flaws present in the original codebase — database
  tampering, script injection, forged requests, accessing other users' orders or profiles, and malicious file
  uploads — while protecting the new language switch against deceptive redirects and locking down Apache, PHP, and
  MariaDB to strict least-privilege defaults.
- **Battle-Tested Under Stress:** A final adversarial security pass caught and fixed five subtle concurrency and
  logic flaws (such as concurrent password-change races, stock overselling during admin edits, and checkout
  deadlocks). Every feature and fix is now backed by **477 automated tests** running against the live Docker
  stack, and a separate browser check found no console or security policy errors.

## How the project progressed

1. **Containerize.** The original code runs unmodified on a patched PHP, which shows that the
   findings are flaws in the application and not in an old interpreter.
2. **Audit.** Source review, then proof-of-concept exploits against the running site.
3. **Remediate.** Every finding is fixed, and the exploits become regression tests that must fail.
4. **Modernize.** Guests can browse and search, the interface is rebuilt on shared layouts, and the
   CSP no longer allows any inline script or style. Verified-purchase reviews with moderation, live
   search, checkout with a new card and the English translation are built on the same controls.
5. **Attack again.** A final red-team audit of the new features found five race and moderation flaws,
   which are fixed and covered by tests.

## Features

- **Store:** guests browse and search. The search box suggests games while typing, with full keyboard
  support, and still works as a plain form without JavaScript.
- **Checkout:** pay with the saved card or enter another one, and save it only if you want to. Just the
  last four digits are stored; the CVC is never requested.
- **Reviews:** only customers whose order of a game has been shipped (`Gönderildi`) can review it: 1 to 5
  stars and a comment, one review per game, which they can edit or delete.
- **Review moderation, in two layers:** a content filter rejects Turkish and English profanity, slurs and
  links, also when they are disguised with leetspeak, separators or repeated letters (the way `word` becomes
  `w0rd`, `w.o.r.d` or `woooord`). Everything else waits for an admin.
  Only approved reviews are public or count towards the average, and every edit starts over. Authors see
  whether their review is pending, approved or rejected.
- **Turkish and English:** a `TR | EN` switch in the header, on the login cards and in the admin menu
  covers every page, message and game description. The choice is kept in a cookie.
- **Admin panel:** users, games, orders, messages, and a review queue with filter tabs, one-click approve and
  reject, and a count of what is waiting. Admins can overrule the content filter. The panel
  has its own session, so an admin and a customer can be signed in side by side in one browser.

## Security transformation

Severity scores, evidence and the test for each finding are in
**[SECURITY_AUDIT.md](SECURITY_AUDIT.md)**.

| Finding | Before | After |
|---|---|---|
| **Access control** | | |
| F-01 Admin authorization | 8 of 9 admin pages open to anyone | `require_admin()` before any output on every admin page |
| F-06 Account takeover (IDOR) | Profile form chose which account to change | The account comes from the session |
| F-13 Cancelling others' orders | Any order id accepted | Ownership checked in a locked transaction |
| F-22 Order list leak | `AND`/`OR` precedence showed other users' orders | Query always limited to the owner |
| **Injection and uploads** | | |
| F-04 Login bypass (SQLi) | `' OR id=73 -- -` logged in | Prepared statements |
| F-05 SQLi in search | 12 injectable pages, before login | Prepared query with escaped wildcards |
| F-09 SQLi in other parameters | Ids concatenated into SQL | Prepared statements and integer validation |
| F-02 Anonymous upload to RCE | `shell.php` uploaded and executed | Admin only, PHP engine off in upload folders |
| F-03 Authenticated upload to RCE | No checks on type or name | Content and extension checks, 4 MB limit, random names |
| F-12 Stored XSS | Contact message ran in the admin's browser | Output escaping, backed by a strict CSP |
| F-17 Reflected XSS | `PHP_SELF` printed into forms | Removed; extra path after a script is a 404 |
| **Credentials and sessions** | | |
| F-07 Password storage | Plaintext | bcrypt, cost 12 |
| F-08 Default admin | `admin` / `admin` in the seed data | Created from `.env`, 12+ characters enforced |
| F-18 Session cookie | No HttpOnly or SameSite, fixation possible | HttpOnly, SameSite, strict mode, new id at login, separate cookies for store and admin |
| F-19 Admin logout | A link; the session lived on | POST that destroys the session on the server |
| F-20 Brute force | Unlimited attempts | 5 per account and 30 per address in 15 minutes |
| F-21 Password comparison | Ignored case and accents | Exact, through `password_verify()` |
| F-26 Duplicate accounts | Possible under concurrency | `UNIQUE` keys on username and email |
| **Business logic** | | |
| F-10 Price tampering | The browser sent the price | Prices read from the database at checkout |
| F-23 Overselling | No stock check, double decrement | Stock taken atomically, once per order |
| F-24 Cancel deleted others' orders | Clean-up covered all users | Limited to the customer who cancels |
| F-14 CSRF | No tokens, deletes over GET | Token on every POST; GET never changes data |
| **Data and configuration** | | |
| F-11 Card data | Full number and CVC in clear text | Last four digits only, also for a card typed at checkout; CVC is never requested |
| F-15 SQL dump download | Served from the web root | Outside the web root and the image |
| F-16 Database account | `root` with an empty password | Dedicated user with per-table rights |
| F-25 Error messages | SQL errors shown to visitors | Logged on the server, generic page shown |

**Final red-team audit**

| Finding | Before | After |
|---|---|---|
| R-01 Username bypassed moderation | Get a review approved, then rename to an insult or a link | New usernames pass the review content filter |
| R-02 Stale review edit | An admin's old form republished withdrawn text | Refused if the review has changed |
| R-03 Stale stock edit | Changing a price put sold copies back on sale | Stock is saved as a difference |
| R-04 Password change race | A stolen session could overwrite the new password | Refused if the password has changed |
| R-05 Deadlocks | Error page under simultaneous orders | The transaction starts over |

**Runtime and container hardening**

- **Containers:** read-only root filesystem, all capabilities dropped except the four Apache needs,
  `no-new-privileges`, and a web port bound to `127.0.0.1`.
- **Database:** on an internal network with no published port and no internet access.
- **PHP:** command-execution functions disabled, `open_basedir`, no version header, errors logged only.
- **Apache:** `default-src 'self'` with no `unsafe-inline`, clickjacking and MIME-sniffing protection,
  no directory listing, no server signature.
- **Secrets:** none in the repository. Compose refuses to start until `.env` is filled in.

## Quickstart

Requires Docker with Compose.

```powershell
cp .env.example .env
```

Fill in every empty value in `.env` (`ADMIN_PASSWORD` needs at least 12 characters), then:

```powershell
docker compose up -d --build
```

- **Store:** <http://localhost:8080/webproje/index.php>. No account is needed to browse and search.
- **Admin panel:** <http://localhost:8080/webproje/admin_login.php>, with the admin account from `.env`.

To stop the stack and **delete its database and uploaded files**:

```powershell
docker compose down -v
```

## Automated verification

The suite sends real HTTP requests to the running stack and checks the results in the database,
the server log and the containers. **It wipes the data of the stack it runs against.**

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
docker compose up -d --build --wait
.venv\Scripts\pytest
```

| File | Tests | What it covers |
|---|---|---|
| [test_application_layer.py](tests/test_application_layer.py) | 140 | Attack regressions: each exploit from the audit, replayed as a guest, a customer and an admin, including races |
| [test_features.py](tests/test_features.py) | 78 | Checkout with a new card, separate sessions, who may review, average ratings, search suggestions, and their security boundaries |
| [test_moderation.py](tests/test_moderation.py) | 62 | The content filter (disguised profanity and innocent lookalikes), approval before publication, edits after approval, forged fields, the admin queue |
| [test_redteam.py](tests/test_redteam.py) | 34 | The final red-team audit: its five findings, attacks that failed, and the footer link |
| [test_infrastructure.py](tests/test_infrastructure.py) | 48 | PHP settings, response headers, file exposure, database privileges, container lockdown |
| [test_functional.py](tests/test_functional.py) | 18 | End-to-end flows: guest browsing and search, registration to checkout, profile, admin work |
| [test_i18n.py](tests/test_i18n.py) | 97 | Both languages on every page, the switcher and its cookie, hostile language values and redirect targets |

Each file can run on its own stack at the same time: give every one a different
`COMPOSE_PROJECT_NAME` and `WEB_PORT`.

## Deployment notes

The stack speaks plain HTTP on the local machine. Before exposing it:

- **TLS:** put it behind a proxy that terminates HTTPS, and set `SESSION_COOKIE_SECURE=1` in `.env`
  so that browsers send the session cookie over HTTPS only.
- **Client addresses:** behind a proxy, login limits would count all visitors as one address. Enable
  Apache's `mod_remoteip` in the `Dockerfile` (`a2enmod remoteip`) and trust only your proxy:

  ```apache
  RemoteIPHeader X-Forwarded-For
  RemoteIPInternalProxy 10.0.0.5
  ```

- **Contact form and registration:** guests can use them and they have no rate limit, so limit them at the proxy.
- **Payments are simulated.** No payment provider is connected.
- **Email addresses are not verified.** This is intentional: the demo runs offline in Docker without a mail
  server. A public shop should confirm the address before it activates an account.
- **Existing databases are not migrated.** The schema, including the `reviews` table and its moderation
  columns, is created on an empty volume. `docker compose down -v` starts over and deletes all data.

## Versions

| Tag | Contents |
|---|---|
| `v1.0-vulnerable` | The original code. **Never expose it to a network.** |
| `v2.0-hardened` | All findings fixed, public storefront, new interface |

```powershell
git diff v1.0-vulnerable v2.0-hardened
```

## Project layout

```text
*.php         One file per page: its logic, then its markup
includes/     Shared code: database, sessions, CSRF, uploads, orders, reviews, content filter,
              layouts, languages (texts in includes/lang/)
js/           Small scripts, no libraries
style*.css    Storefront styles, and additions for the admin panel
docker/       Apache, PHP and database configuration
tests/        The pytest suite
```


## License

Code is MIT-licensed; third-party fonts and demo assets remain under their respective licenses.
