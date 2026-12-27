# Security Audit — oyunsatis-hardened (Digital Game Store)

**Target:** `oyunsatis-hardened`, a PHP/MariaDB digital-game storefront with a customer
site and an admin panel.
**Assessment type:** White-box source review + black-box dynamic exploitation against
a containerized copy of the deliberately vulnerable baseline.
**Date:** 2026-12-27
**Baseline under test:** git tag `v1.0-vulnerable` (commit `18596e8`), run unmodified.
**Status of code:** No application code (`*.php`) or the SQL dump was modified for this
audit. Only additive test/infra files were introduced.

> ✅ **Phase 3 update:** all 26 findings are remediated on `fix/security-hardening`; see
> [Section 8](#8-remediation--verification-summary). Sections 1–7 describe the original,
> vulnerable baseline and are kept as the audit record.
> Phase 4 opened the storefront to guests; its security impact is in
> [Section 9](#9-phase-4-public-storefront). Verified-purchase reviews and the English translation are in
> [Section 10](#10-verified-purchase-reviews-and-two-languages), and review moderation in
> [Section 11](#11-review-moderation). The final red-team audit of all of it is in
> [Section 12](#12-final-red-team-audit).

> ⚠️ **The baseline is not safe to deploy on any network.** An unauthenticated
> attacker can read every user's password and card data, upload a web shell for
> remote code execution, and destroy all data. The issues below are systemic, not
> isolated bugs.

---

## 1. Executive summary

The application was built without any of the standard web-security controls:
queries are assembled by string concatenation, passwords are stored and compared in
clear text, 8 of 9 admin pages perform no authorization check, uploads are not
validated, and no CSRF or session hardening exists anywhere.

- **21 automated PoC tests** reproduce the findings end-to-end against a live stack
  and **all pass**. See [Section 6](#6-how-to-reproduce).
- **8 Critical** and **6 High** severity issues were confirmed with live evidence.
- Several findings are **unauthenticated and pre-authentication** — no account needed.

| Severity | Count |
|---|---|
| Critical (9.0–10.0) | 8 |
| High (7.0–8.9) | 6 |
| Medium (4.0–6.9) | 9 |
| Low (0.1–3.9) | 3 |

*CVSS v3.1 base scores are the assessor's estimates for this deployment context.*

---

## 2. Scope & methodology

- **In scope:** all 30 `.php` endpoints, the SQL schema/seed dump, upload handling,
  session/auth logic, and the Phase 1 runtime.
- **Approach:** source review located the sinks; a `pytest` + `requests` suite then
  proved each one against `http://localhost:8080/webproje/`.
- **Safety:** upload RCE proofs write only a one-line script that echoes a fixed
  marker string, then delete it. State-changing tests restore the seed database in
  teardown, so the suite is repeatable and order-independent.
- **Artifacts (additive, not committed by the assistant):** `Dockerfile`,
  `docker-compose.yml`, `docker/php/legacy.ini`, `.dockerignore`, `tests/`,
  `requirements-dev.txt`.

---

## 3. Runtime / Infrastructure layer

The runtime was rebuilt on a **patched interpreter** so that application findings are
demonstrated on a current, CVE-free PHP — proving they are code defects, not
artifacts of an old runtime.

| Component | Value (observed) | Evidence |
|---|---|---|
| PHP | **8.5.14**, NTS, built Dec 19 2026 | `php -v`; `X-Powered-By: PHP/8.5.14` |
| DB engine | **MariaDB 10.11.20** | `SELECT @@version` |
| Web binding | `127.0.0.1:8080` only | `docker compose port web 80` |
| DB binding | no published host port | `docker compose ps` |
| `sql_mode` | `NO_ZERO_IN_DATE,NO_ZERO_DATE,NO_ENGINE_SUBSTITUTION` (non-strict) | `SELECT @@sql_mode` |
| `secure_file_priv` | `NULL` (import/export disabled) | `SELECT @@secure_file_priv` |

**Patched PHP 8.5.14.** This is the PHP security release of 2026-12-17; it rolls up
the late-2026 runtime CVE fixes (the 8.5.14 and 8.5.13 security batches). Pinning the
image by digest makes the build reproducible. Running the vulnerable app here shows
that none of the application findings depend on an unpatched interpreter.

**Container isolation.** Web and DB run in separate containers on separate networks;
the DB network is `internal` (no egress), and only MariaDB's socket is shared with
the web container. The DB container has **no web document root**
(`DB_HAS_NO_WEBROOT`), which constrains one attack path (see
[Section 5](#5-findings-constrained-by-the-environment)).

**Legacy vs. hardened config gap.** Phase 1 intentionally uses an insecure
`php.ini` (`docker/php/legacy.ini`) that mimics the original XAMPP defaults so the
PoCs reflect production-like behaviour:

| Setting | Legacy (Phase 1) | Hardened target (Phase 3) |
|---|---|---|
| `display_errors` | `On` | `Off` (+ `log_errors`) |
| `session.cookie_httponly` | `0` | `1` |
| `session.cookie_secure` | `0` | `1` (behind TLS) |
| `session.cookie_samesite` | *(unset)* | `Lax`/`Strict` |
| `session.use_strict_mode` | `0` | `1` |
| upload limits | `40M`, unrestricted | validated type + size |

---

## 4. Application layer findings

`†` after a severity = outcome depends on server configuration and was **settled with
a live test** in this run. "PoC" names the test in `tests/`.

### Summary table

| ID | Finding | CWE | Sev (CVSS) | Location | PoC |
|----|---------|-----|-----------|----------|-----|
| F-01 | Missing authorization on admin pages | CWE-862 | Critical (9.8) | `admin_users.php`, `admin_edit.php`, `admin_games.php`, `admin_gamesedit.php`, `admin_gamesaddimage.php`, `admin_orders.php`, `admin_ordersold.php`, `admin_contacts.php` | `test_f01` |
| F-02 | Unauthenticated file upload → RCE | CWE-434 | Critical (9.8) † | `admin_games.php:125-128`, `admin_users.php:141-144` | `test_f02` |
| F-03 | Authenticated file upload → RCE | CWE-434 | High (8.8) † | `profile.php:76-83`, `card.php:73-79`, `admin_edit.php:90-97`, `admin_gamesedit.php:90-97` | `test_f03` |
| F-04 | SQL injection — login bypass | CWE-89 | Critical (9.8) | `login.php:25` | `test_f04` |
| F-05 | SQL injection — search (pre-auth) | CWE-89 | Critical (9.8) | 12 search pages (e.g. `games.php:68`, `index.php:68`) | `test_f05_*` |
| F-06 | IDOR — account takeover via profile update | CWE-639 | High (8.1) | `profile.php:66,86,89`; `card.php:66,82,85` | `test_f06` |
| F-07 | Plaintext password storage | CWE-256 | High (7.5) | `register.php:37`, `login.php:25`, `profile.php:89`, `admin_login.php:15` | `test_f07` |
| F-08 | Default admin credentials `admin`/`admin` | CWE-1392 | Critical (9.8) | seed `database/127_0_0_1.sql:44` | `test_f08` |
| F-09 | SQL injection — authenticated/stored params | CWE-89 | High (8.8) | `games.php:253`, `payment.php:466`, `profile.php:100,324`, admin pages | code review + F-05 |
| F-10 | Price tampering (client-trusted price) | CWE-602 | Medium (6.5) | `cart.php:293-310` → `payment.php:454,466` | `test_f10` |
| F-11 | Card number + CVC stored in clear text | CWE-312 | High (7.5) | schema `:110-113,144-147`; `payment.php:466` | `test_f11` |
| F-12 | Stored XSS → fires in admin session | CWE-79 | High (8.2) | `admin_contacts.php:182-185`, `admin_users.php:184-197`, nav headers | `test_f12` |
| F-13 | IDOR — cancel another user's order | CWE-639 | Medium (6.5) | `profile.php:322-325`, `card.php:213-216` | `test_f13` |
| F-14 | CSRF + state change over GET | CWE-352 | High (8.0) | all forms; 7 GET deletes (e.g. `admin_users.php:127`) | `test_f14` |
| F-15 | SQL dump served from web root | CWE-538 | High (7.5) † | `database/127_0_0_1.sql` | `test_f15` |
| F-16 | DB access as `root` with empty password | CWE-258 | High (7.5) † | all 28 connecting files | `test_f16` |
| F-17 | Reflected XSS via `PHP_SELF` | CWE-79 | Medium (6.1) † | `admin_*`, `profile.php:373`, `card.php:264` | `test_f17` |
| F-18 | Session cookie lacks HttpOnly/Secure/SameSite | CWE-1004 | Medium (5.4) † | `login.php:32`, `admin_login.php:21` | `test_f18` |
| F-19 | Admin "logout" is a link; session persists | CWE-613 | Low (3.5) | `admin.php:32` | code review |
| F-20 | No login rate limiting / lockout | CWE-307 | Medium (5.3) | `login.php`, `admin_login.php` | code review |
| F-21 | Password check case/accent-insensitive | CWE-178 | Low (3.7) | `login.php:25` (collation) | `test_f21` |
| F-22 | `AND`/`OR` precedence leaks others' orders | CWE-863 | Medium (5.3) | `profile.php:333-340`, `card.php:224-231` | code review |
| F-23 | No stock check; re-ship double-decrements | CWE-840 | Medium (5.3) | `payment.php:451-468`, `admin_orders.php:143-153` | code review |
| F-24 | One user's cancel hard-deletes others' orders | CWE-840 | Medium (4.3) | `profile.php:328`, `card.php:219` | code review |
| F-25 | Verbose SQL errors to the client | CWE-209 | Medium (5.3) † | e.g. `login.php:15`, `profile.php:94` | `test_f05` (error-based) |
| F-26 | No unique constraint on username/email | CWE-362 | Low (3.1) | `register.php:28-37`, schema | code review |

### Selected finding detail

**F-01 — Missing admin authorization (Critical).**
Only `admin.php:8` checks `$_SESSION['is_admin']`. Every other admin page connects to
the DB and renders data with no check. `GET /admin_users.php` while logged out returns
HTTP 200 containing every user's plaintext password, full card number, expiry and CVC.
*Evidence:* response contains `asd@asd` and `5555555555555555`.
*Fix:* a shared `require_admin()` guard at the top of every admin script.

**F-02 — Unauthenticated upload to RCE (Critical, † settled).**
`admin_games.php` and `admin_users.php` save uploads under the original filename with
no authentication and no type/extension check. Uploading `poc.php` and requesting
`/uploads/poc.php` executes it — Apache maps `.php` to the interpreter in the upload
directory. *Evidence:* the uploaded script returned its marker string over HTTP.
*Fix:* require admin; store with a server-generated name and forced image extension
after verifying content; serve upload dirs with PHP execution disabled.

**F-04 — SQL injection login bypass (Critical).**
`login.php:25` builds `SELECT * FROM users WHERE username='$username' AND
password='$password'`. Username `' OR id=73 -- -` logs in as user 73 with no valid
password. *Evidence:* HTTP 302 → `index.php?id=73`.
*Fix:* prepared statements + password hashing (F-07).

**F-05 — Pre-authentication SQL injection in search (Critical).**
The search box on 12 pages concatenates `$_GET['search']` into
`... LIKE '%$search_query%'`, and the search block executes **before** the page's
login redirect. Error-based injection (`search='`) surfaces a raw SQL error to an
anonymous visitor; boolean injection controls the result set. *Evidence:* a lone
quote returns a SQL syntax error pre-auth; `zzz%' OR '1'='1' -- -` returns all games
while `Doom%' AND '1'='2' -- -` returns none.
*Note:* for anonymous users the *successful* result HTML is discarded by the later
login redirect (output buffering), so full data exfiltration is blind/error-based
pre-auth and direct once authenticated (F-09).

**F-06 — Account takeover by IDOR (High).**
`profile.php`/`card.php` update `WHERE id='$_POST[id]'` instead of the session id, and
then reload the session from that row. A logged-in user posting another user's `id`
overwrites that account's credentials and switches their own session into it.
*Evidence:* as user 73, posting `id=75` set user 75's username/password to attacker
values (confirmed in the DB).

**F-12 — Stored XSS firing in the admin session (High).**
The public contact form stores `name`/`message` unescaped; `admin_contacts.php`
renders them without encoding. A script submitted anonymously executes in the admin's
browser when they view messages — chaining to full admin compromise. *Evidence:* a
`<script>` payload submitted to `contact.php` appears verbatim in `admin_contacts.php`.
*(A single quote in a payload instead triggers the SQLi in `contact.php` and aborts
the insert — the two bugs coexist.)*

**F-14 — CSRF with state change over GET (High).**
No form carries a CSRF token, and 7 destructive actions are plain `GET` links
(`?delete=<id>`). A single `GET` with no session or token deletes a user row.
*Evidence:* an anonymous `GET /admin_users.php?delete=<id>` removed the row (this also
re-confirms F-01).

---

## 5. Findings constrained by the environment

**SQL-injection → web-shell via file write: not reachable here.** A classic
escalation of F-04/F-05/F-09 is `SELECT ... INTO OUTFILE '<webroot>/shell.php'`. In
this deployment it is blocked twice over:

1. **Container separation** — the DB container has no web document root
   (`DB_HAS_NO_WEBROOT`), so anything it writes is invisible to Apache.
2. **`secure_file_priv = NULL`** — MariaDB file import/export is disabled entirely.

This constraint is a property of the Phase 1 runtime, **not** of the code. On the
original single-host XAMPP setup (shared `htdocs`, no `secure_file_priv`), this path
would likely succeed. The direct upload RCE (F-02/F-03) is unaffected and already
proves code execution.

**F-16 (root/empty password)** is real in the code but network-constrained here: the
DB has no published port and its network is `internal`. It remains a critical
amplifier for every SQLi and must be fixed with a least-privilege DB user.

---

## 6. How to reproduce

> These steps apply to the Phase 2 commit (`1da4642`), which still contains the vulnerable
> code and its PoC suite. For the hardened version, see [Section 8](#8-remediation--verification-summary).

```powershell
# 1. Bring up the vulnerable baseline (local only)
docker compose up -d --wait

# 2. Create the test venv (first time only)
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt

# 3. Run the PoC suite
.\.venv\Scripts\python -m pytest tests -v

# 4. Tear down and wipe test data
docker compose down -v
```

Expected result: **21 passed**. The suite resets the seed database around
state-changing tests, so it can be run repeatedly.

---

## 7. Remediation roadmap (Phase 3 preview)

1. **Shared bootstrap** — one `db.php` reading credentials from the environment, a
   least-privilege DB user, secure session cookies + `session_regenerate_id()`, and
   `require_login()` / `require_admin()` / CSRF-token helpers.
2. **Data access** — convert every query to prepared statements (fixes F-04, F-05,
   F-09); hash passwords with `password_hash()` and widen the column (fixes F-07, F-21).
3. **Uploads** — verify image content, generate random names, force-serve upload dirs
   as non-executable (fixes F-02, F-03).
4. **Business logic** — recompute prices and totals server-side from the DB, enforce
   row ownership, check stock atomically, stop storing CVC / full PAN (fixes F-06,
   F-10, F-11, F-13, F-23, F-24).
5. **Output & errors** — context-aware output encoding (F-12, F-17); `display_errors
   = Off` with logging (F-25); CSRF tokens on all forms and POST-only state changes
   (F-14); move the SQL dump out of the web root (F-15).

**Regression goal:** every PoC in `tests/` fails against the hardened build while the
normal user and admin flows continue to pass.

---

## 8. Remediation & Verification Summary

**Phase 3, 2026-12-27.** All 26 findings are fixed. The PoCs were rewritten as regression
tests that replay each attack and require it to fail, next to a functional suite for the
normal customer and admin flows.

**Phase 3 result: 171 passed, 0 failed** (46 infrastructure, 111 attack regression, 14 functional).
The current figures are in [Section 12](#12-final-red-team-audit).

| ID | Fix | Verified by | Status |
|----|-----|-------------|--------|
| F-01 | `require_admin()` runs before any output on every admin page | `test_f01_*` | ✅ Fixed |
| F-02 | Admin-only uploads; PHP engine off and only plainly named images served in upload folders | `test_f02_*` | ✅ Fixed |
| F-03 | One upload handler for every form: `finfo` + `getimagesize`, extension allowlist, 4 MB limit, random names | `test_f03_*` | ✅ Fixed |
| F-04 | Prepared statements; password checked in PHP, not in SQL | `test_f04_*` | ✅ Fixed |
| F-05 | Prepared search with escaped wildcards, for guests and customers alike | `test_f05_*` | ✅ Fixed |
| F-06 | The row to update comes from the session; a posted `id` is ignored | `test_f06_*` | ✅ Fixed |
| F-07 | bcrypt (cost 12) in `VARCHAR(255)`; hashes are never displayed | `test_f07_*` | ✅ Fixed |
| F-08 | No accounts in the seed; first admin created from `.env`, 12+ character password enforced | `test_f08_*` | ✅ Fixed |
| F-09 | Every query prepared through `includes/db.php`; ids validated as integers | `test_f09_*` | ✅ Fixed |
| F-10 | Cart stores only ids and quantities; prices are read from `games` at checkout | `test_f10_*` | ✅ Fixed |
| F-11 | Only the last 4 digits are stored; CVC is no longer requested at all | `test_f11_*` | ✅ Fixed |
| F-12 | All output escaped with `e()`; script links rejected; CSP blocks inline scripts and styles | `test_f12_*` | ✅ Fixed |
| F-13 | Cancelling checks the order's owner inside a locked transaction | `test_f13_*` | ✅ Fixed |
| F-14 | Every POST needs the session's CSRF token; no GET request changes data | `test_f14_*` | ✅ Fixed |
| F-15 | SQL moved to `docker/db/`, outside the web root and the image | `test_f15_*` | ✅ Fixed |
| F-16 | Dedicated user with per-table rights; root has a password and no network login | `test_f16_*` | ✅ Fixed |
| F-17 | `PHP_SELF` removed; extra path after a script name is a 404 | `test_f17_*` | ✅ Fixed |
| F-18 | HttpOnly, SameSite=Lax, strict mode, new id at login, separate store and admin cookies; Secure through `SESSION_COOKIE_SECURE` | `test_f18_*` | ✅ Fixed (set to `1` behind HTTPS) |
| F-19 | Admin logout is a POST that destroys the session on the server | `test_f19_*` | ✅ Fixed |
| F-20 | 15-minute window: 5 failures per username and address, 30 per address | `test_f20_*` | ✅ Fixed |
| F-21 | `password_verify()` compares exactly | `test_f21_*` | ✅ Fixed |
| F-22 | Order list query rewritten and always limited to the owner | `test_f22_*` | ✅ Fixed |
| F-23 | Stock taken atomically at checkout, returned on cancellation, untouched by shipping | `test_f23_*` | ✅ Fixed |
| F-24 | Clean-up of old cancellations limited to the customer who cancels | `test_f24_*` | ✅ Fixed |
| F-25 | Errors go to the server log; visitors get a generic page | `test_f25_*` | ✅ Fixed |
| F-26 | `UNIQUE` keys on username and email; duplicates handled without a race | `test_f26_*` | ✅ Fixed |

### Running the hardened stack and its tests

```powershell
Copy-Item .env.example .env      # then fill in every empty value
docker compose up -d --build --wait
.venv\Scripts\pytest
docker compose down -v           # deletes the database and uploaded files
```

The suite wipes the data of the stack it runs against.

### Known limits

- **HTTPS is not part of this stack.** Put it behind a TLS proxy before exposing it, and set
  `SESSION_COOKIE_SECURE=1`.
- **Rate limiting uses the connecting address.** Behind a proxy (or Docker Desktop) all
  visitors share one address, so configure Apache's `mod_remoteip` first.
- **Git history still contains the old SQL dump**, with its plaintext passwords, dummy card
  number and cardholder name.
- **Existing databases are not migrated.** The new schema is created on an empty volume.
- **Payment is simulated.** No payment provider is involved.
- **The contact form has no rate limit.** Since Phase 4 guests can use it, so limit it at the proxy.

---

## 9. Phase 4: public storefront

**2026-12-27.** Guests can now browse without an account. That puts more code in front of anonymous
visitors, so each change was checked against the original findings.

| Change | Exposure | Control | Verified by |
|--------|----------|---------|-------------|
| Home, catalog, game, about and contact pages are public | Pages without a login | Read-only queries; no cart form is rendered for guests | `test_guests_can_browse_the_store` |
| Guests can search | F-05 was a pre-login injection in this feature | Prepared statement, wildcards escaped; union, boolean and time-based payloads replayed as a guest | `test_f05_*` |
| The search box repeats the query | New reflected value | Escaped with `e()`; attribute break-out payloads replayed | `test_f12_search_text_is_escaped` |
| Guests can send contact messages | F-12 started in this form | CSRF token still required, output escaped, input limits unchanged | `test_f12_guest_contact_*`, `test_f14_*` |
| A revoked session on a public page | The page now loads instead of redirecting | The old session is destroyed and a new guest session starts | `test_ended_session_continues_as_a_guest` |
| Cart, checkout, profile and admin pages | Must stay private | Still guarded by `require_login()` and `require_admin()`; GET, POST and upload requests refused with an empty body | `test_private_pages_need_a_customer`, `test_f01_*` |

**Stricter CSP.** All inline styles are gone, so `style-src` no longer allows `'unsafe-inline'`.

**Changed tests.** Tests that used `index.php` to prove a session was alive or dead now use
`profile.php`; on a public page they would have passed without checking anything.

### Feature pass

Four features were added on the same controls: prepared statements, CSRF tokens, escaped output and
the unchanged CSP.

| Change | Exposure | Control | Verified by |
|--------|----------|---------|-------------|
| A new card can be typed at checkout | F-11: a full card number reaches the server | Cut to the last four digits while it is read; never stored, logged, put in the session or sent back, also when the form is refused. The CVC is not requested, and a posted one is ignored. The card is saved to the profile only on request, in the same transaction as the order | `test_number_and_cvc_from_checkout_are_never_kept`, `test_invalid_card_is_refused`, `test_failed_checkout_does_not_save_the_card` |
| Store and admin panel use separate sessions (`OYUNSATIS_SID`, `OYUNSATIS_ADMIN_SID`) | One browser can now hold both roles | Each area reads only its own cookie, and the role stored in the session is checked too, so an id copied into the other cookie is refused. CSRF tokens are separate as well | `test_session_ids_do_not_work_in_the_other_area`, `test_csrf_tokens_belong_to_one_area`, `test_f18_*`, `test_f19_*` |
| Customers write reviews that everyone sees | Stored XSS (F-12), changing others' data (F-06, F-13) | Escaped with `e()`; the row is found by the session's customer and the page's game, and no id is read from the form; rating and length checked in PHP, rating and one review per customer and game also in the database | `test_review_text_cannot_inject_html_or_sql`, `test_reviews_of_others_cannot_be_changed`, `test_review_limits`, `test_simultaneous_reviews_create_one` |
| `admin_reviews.php` edits and deletes any review | A new admin page (F-01) | `require_admin()` before any output; POST and CSRF token for every change | `test_f01_*`, `test_f14_*`, `test_admin_moderates_reviews` |
| `search_suggest.php` returns games as JSON | A new query before login (F-05) and data that a script puts in the page | Prepared statement, escaped wildcards, six results at most; `application/json` with `nosniff` and HTML characters escaped; links limited like everywhere else. The script uses `createElement` and `textContent` only | `test_suggestions_*`, `test_scripts_never_build_html_from_strings` |

**Known limits.** An admin's edit is marked as edited, but not as made by an admin. The original version of
this feature did not require a purchase; [Section 10](#10-verified-purchase-reviews-and-two-languages) closes that.

**Result of this pass: 261 passed, 0 failed** (46 infrastructure, 139 attack regression, 18 functional, 58 feature).

---

## 10. Verified-purchase reviews and two languages

**2026-12-27.** Reviews now need a delivered order, and the whole site is available in Turkish and English.

| Change | Exposure | Control | Verified by |
|--------|----------|---------|-------------|
| Only customers with a `Gönderildi` order of a game can review it | Direct POST requests that skip the hidden form; forged order, user, game or status fields | `save_own_review()` looks for a shipped order of the session's customer and the page's game in the database on every save, new or edited. Nothing is read from the form except the rating and the comment | `test_direct_review_posts_need_a_shipped_order` (no order, pending, out of stock, cancelled, another game, another customer), `test_reviews_are_locked_on_every_game_page`, `test_review_unlocks_when_the_order_is_shipped` |
| The language is read from a cookie or a query value | Path traversal and local file inclusion through the file name | The value is only looked up in a constant list of two languages, each with a fixed path; it never becomes part of a path. Anything else means Turkish. `includes/lang/` is not served | `test_unknown_language_falls_back_to_turkish`, `test_array_input_is_harmless`, `test_internal_paths_are_forbidden` |
| `set_lang.php` sends the visitor back to the page | Open redirect, header injection | The target must be an existing page of the site's own folder with an encoded query string. Schemes, hosts, slashes, backslashes, control characters and line breaks all lead to `index.php` | `test_redirect_stays_on_this_site` |
| New cookie `OYUNSATIS_LANG` | A cookie without flags (F-18) | HttpOnly, SameSite=Lax, and Secure through `SESSION_COOKIE_SECURE`. It holds `tr` or `en` and no identifier | `test_language_cookie_flags`, `test_language_cookie_is_secure_behind_https` |
| Translated texts on every page and in the scripts | XSS (F-12), inline code against the CSP | Texts are plain and escaped with `e()` like any value. Scripts read theirs from `data-*` attributes and add them as text. The CSP is unchanged | `test_every_page_in_english`, `test_scripts_get_their_texts_from_the_page`, `test_every_page_renders_cleanly` |

**Order statuses stay as they are in the database.** Only their display is translated, so a translated status
sent by a form is refused (`test_order_status_is_translated_but_stored_unchanged`).

**Average ratings were checked and were already correct.** The result was compared with exact integer
arithmetic for every possible average of up to 400 reviews. Tests now cover fractional averages, halves, and
recalculation after an edit or deletion by the customer or an admin.

**Decisions.**

- `set_lang.php` works over GET without a CSRF token. It changes no stored data, so another site could at most
  switch the display language.
- If an admin takes a shipped order back or deletes it, a review that was already written stays public. Its
  author can delete it but no longer edit it.
- Email addresses are not verified. The demo has no mail server and is meant to run offline.

**Result: 380 passed, 0 failed** (48 infrastructure, 139 attack regression, 18 functional, 78 feature, 97 language).

---

## 11. Review moderation

**2026-12-27.** Until now a review was public as soon as it was sent. It now passes two layers: an automatic
content filter, and an admin who approves it.

| Status | Reason | Set by | Public |
|--------|--------|--------|--------|
| `pending` | `NULL` | Every save by a customer that the filter lets through | No |
| `approved` | `NULL` | An admin | Yes |
| `rejected` | `auto_filter` | The content filter, on a customer's save | No |
| `rejected` | `admin_rejected` | An admin | No |

| Risk | Control | Verified by |
|------|---------|-------------|
| Unapproved text reaches visitors or the average | `approved_reviews()` is the only query behind the public list, the count and the average, and it selects `approved` rows. The author sees the own review in the review box only | `test_clean_review_waits_for_approval_on_every_game_page`, `test_offensive_review_is_rejected_and_never_public` |
| Bait and switch: get a harmless text approved, then edit it | Every save by a customer runs the filter again and sets the status anew, also when only the rating changes | `test_editing_an_approved_review_takes_it_off_the_page` |
| The same trick between the admin's reading and clicking | The buttons carry a hash of the rating and text on the page. If the review has changed since, the decision is refused, inside a locked transaction | `test_admin_cannot_approve_a_text_that_changed_meanwhile` |
| Forged `status` or `moderation_reason` fields | Customer code never reads them; the status comes from the filter alone | `test_customers_cannot_choose_the_status` |
| Customers or guests call the approve and reject actions | `require_admin()` before any output, POST only, CSRF token of the admin session | `test_only_admins_can_moderate`, `test_moderation_needs_post_and_a_token`, `test_f01_*`, `test_f14_*` |
| Hostile status, tab or id values | Status and tab are compared with a constant list, ids are validated as integers, all queries are prepared. An unknown tab shows all reviews and never reaches the redirect | `test_moderation_input_is_validated`, `test_unknown_filter_shows_everything`, `test_actions_return_to_the_same_tab` |
| Profanity in disguise | Before matching: invisible characters removed; full-width, script and lookalike letters resolved; Turkish-aware lowercase; leetspeak, stretched letters, separators and spelled-out words undone | `test_filter_catches` |
| Innocent words rejected (the Scunthorpe problem) | Whole-word matching with listed endings. Words that differ only in Turkish letters are told apart, so "sık" (often) passes | `test_filter_leaves_innocent_words_alone`, `test_filter_accepts_every_text_of_the_site` |
| Slow patterns as a denial of service, or a failing pattern that lets text through | Bounded input (1000 characters), timed on repetitive input; a pattern error stops the request instead of passing the text | `test_filter_is_fast_on_hostile_input` |

**Decisions.**

- The filter keeps what it rejects, so that an admin can check it and approve a false positive.
- Where a word has an innocent reading, the filter lets it through to the admin. Examples are "sikici", which is
  how many people type "sıkıcı" (boring), and "got". A word list never catches everything; the second layer does.
- The filter does not run on an admin's own edits. They keep the current status unless another one is chosen.
- An admin's decision does not mark a review as edited.

**Known limits.** Words split across spaces in larger pieces ("si ktir") are left to the admin. There is no record
of which admin made a decision. Existing databases need a new volume, as before.

**Result: 443 passed, 0 failed** (48 infrastructure, 140 attack regression, 18 functional, 78 feature, 97 language,
62 moderation).

---

## 12. Final red-team audit

**2026-12-27.** An adversarial pass over everything added since Phase 3, by source review and live attacks on a
disposable stack. **Five new findings, all fixed.** None gives access to the server, the database or the admin panel.

| ID | Finding | CWE | Severity | Fix | Verified by |
|----|---------|-----|----------|-----|-------------|
| R-01 | **Usernames bypassed review moderation.** They are public next to approved reviews, but nothing checked them. A customer could get a harmless review approved, then rename the account to `orospu_cocugu` or `www.evil-spam.com`, which visitors saw at once | CWE-367 | Medium | A new username chosen by a customer passes the review content filter, at registration and in all three profile forms | `test_r01_*` |
| R-04 | **A stolen session could outlive a password change.** The profile form wrote to the account without checking that the password was still the one the session was opened with. A request already in flight could replace the victim's new password with the intruder's (4 of 4 attempts), or restore the old one | CWE-367, CWE-613 | Medium | The row is locked and its password hash compared before writing; if it has changed, the request is refused | `test_r04_*` |
| R-02 | **A stale admin edit form published withdrawn text.** The approve button was protected against changes made meanwhile, the edit form was not. If the author removed something, such as a phone number, an admin's older form put it back, approved | CWE-367 | Low | The edit form carries the same version hash as the buttons, checked under the same lock | `test_r02_*` |
| R-03 | **Editing a game could cause overselling.** The form saved stock as an absolute number, so changing only the price put copies back on sale that were sold while the form was open | CWE-362 | Low | Stock is saved as the difference from the number shown in the form, in one statement, never below zero | `test_r03_*` |
| R-05 | **Deadlocks ended in an error page.** Simultaneous cancellations and checkouts of different customers gave HTTP 500 in 3 of 180 requests. Data stayed correct | CWE-833 | Low | A transaction that the database picks as the victim starts over, five attempts at most | `test_r05_*` |

Run against the code from before the fixes, 14 of the `test_r0*` tests fail.

**Surfaces attacked without a finding**

| Surface | Attacks | Verified by |
|---------|---------|-------------|
| Review gate and moderation | Posting without a `Gönderildi` order, other customers' reviews, forged status fields, unapproved reviews in the list or average, 96 parallel writes and deletes of one review | `test_direct_review_posts_*`, `test_reviews_of_others_*`, `test_customers_cannot_choose_the_status`, `test_simultaneous_reviews_create_one` |
| Content filter | 4,500 random and repetitive texts of up to 1000 characters: no pattern error, slowest 16 ms | `test_filter_survives_random_input` (2,000 texts), `test_filter_is_fast_on_hostile_input` |
| Language and redirects | 24 redirect targets (`//`, `/\`, `https:`, encoded slashes, CRLF, `@`, port, NUL), as value and as array; traversal through the cookie and the query | `test_redirect_stays_on_this_site`, `test_unknown_language_falls_back_to_turkish` |
| Sessions | Fixation, ids swapped between the areas, reuse after login, logout and password change | `test_session_ids_do_not_work_in_the_other_area`, `test_f18_*`, `test_f19_*` |
| CSRF | Lowercase and unusual HTTP methods with a form body | `test_other_methods_do_not_skip_the_csrf_check` |
| Checkout and orders | Full card number in other fields or in full-width digits, CVC in the database, sessions and logs, price and quantity tampering, cancelling others' or shipped orders, cancelling and shipping at once | `test_card_number_cannot_be_smuggled_*`, `test_number_and_cvc_*`, `test_f10_*`, `test_f13_*`, `test_cancelling_and_shipping_at_the_same_time` |
| Live search | Quotes, wildcards, backslashes, broken UTF-8, 7000 characters; returned fields, content type, DOM code | `test_suggestions_*`, `test_scripts_never_build_html_from_strings` |
| Contact, uploads, infrastructure | Stored XSS and line breaks in messages, PNG with PHP code, double extensions, SVG, `.htaccess`, headers, database rights | `test_f12_*`, `test_f02_*`, `test_f03_*`, `test_infrastructure.py` |

In Microsoft Edge, 28 page views in each language, store and admin panel, gave no CSP violation and no console message.

**Footer.** The personal Instagram link and its image are gone. The footer links to the project owner's GitHub
profile with an inline SVG icon and `rel="noopener noreferrer"`.

**Known limits that remain**

- Changing the password does not ask for the current one, so whoever holds an open session can still take over the account.
- Registration has no rate limit, and each attempt costs a bcrypt hash. Limit it at the proxy, like the contact form.
- No admin approves usernames. Abuse that the word list misses has to be renamed in the admin panel, where the filter
  does not apply.
- If the author changes a review while an admin edits it, the admin's text is refused and has to be entered again.

**Result: 477 passed, 0 failed** (48 infrastructure, 140 attack regression, 18 functional, 78 feature, 97 language,
62 moderation, 34 red team).
