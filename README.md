# Portfolio (FastAPI + Jinja2 + SQLAlchemy + MySQL)

A portfolio website you edit **from the website itself**: log in as admin and add or change projects,
experience, skills, certifications, your profile, photo and resume, with no code editing. Visitors can only view.
Includes user accounts (registration, login, JWT sessions, bcrypt hashing, CSRF protection) and a rate-limited contact form.

## Run locally
```bash
python -m venv env && source env/bin/activate      # Windows: env\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # then edit .env (see below)
uvicorn main:app --reload
```
Minimum `.env`: the `DB_*` values (or `DATABASE_URL=sqlite:///./portfolio.db` for quick local use),
a `SECRET_KEY`, and `ADMIN_EMAIL` + `ADMIN_PASSWORD` to create your admin account.
```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"   # use the output as SECRET_KEY
```
Tables are created automatically on startup.

## Editing your portfolio (admin only)
1. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`, start the app and log in at `/login`.
2. An **Admin** bar appears on every page. Open **Dashboard** (`/admin`) to edit:
   - **Profile & about:** name, title, hero text, links, about paragraphs, technology strip, **photo** and **resume PDF**
   - **Projects:** add, edit, delete, reorder (up/down arrows), screenshot upload, "show on home page" tick box
   - **Experience & education**, **Skills**, **Certifications**, and your contact **Messages**
3. Changes appear on the public site immediately. Normal visitors and registered users can never open `/admin`.

Your original `data.json` content is imported into the database **once**, on first start. After that, edit
in the admin pages (editing `data.json` no longer changes the live site; it is only the starting content and a fallback).

Uploads: images are checked by actually decoding them, resized to 1600 px, stripped of metadata (e.g. GPS)
and saved under random names in `uploads/` (see `UPLOAD_DIR`). Only JPG/PNG/WebP and PDF are accepted.
On hosts with temporary disks, set `UPLOAD_DIR` to a persistent disk or uploaded files vanish on redeploy.

## Upgrading your existing database
Your old `contacts` table (and its saved messages) is kept. On startup the app adds the new
`users` table and a nullable `contacts.user_id` column. If you prefer to do it by hand, run
`migrations/001_users_and_auth.sql` instead. Take a backup first.

## Project layout
| File | Role |
|---|---|
| `main.py` | App setup, public pages, contact form, admin inbox |
| `routers/auth.py` | Register, login, logout, account page, `/api/token`, `/api/me` |
| `routers/admin.py` | Admin pages: one `Resource(...)` entry per editable section generates list, form, delete and reorder |
| `content.py` | Loads the content into an in-memory copy for the pages; first-run import of `data.json` |
| `uploads.py` | Safe image/PDF upload handling |
| `models.py` | ORM models: `User`, `ContactMessage`, and the content tables (`Project`, `SkillGroup`, `Experience`, `Certification`, `SiteSettings`) |
| `database.py` | Engine, session per request, schema upgrade, admin seeding |
| `security.py` | bcrypt hashing, JWT create/verify, CSRF tokens |
| `deps.py` | Dependencies: current user, admin check, CSRF check |
| `web.py` | Templates, cookies, safe redirects, rendering |
| `settings.py` | Reads environment variables |
| `ratelimit.py`, `validators.py`, `mailer.py` | Rate limiter, input checks, email notification |
| `tests/` | 117 automated tests (`pip install -r requirements-dev.txt && pytest`) |

## How each feature works
- **Password hashing:** bcrypt (`security.hash_password`). A random salt is stored inside the hash; the
  plain password is never stored or logged. Passwords: 8+ characters, a letter and a number, 72 bytes max.
- **JWT:** after login a signed token (`sub`, `exp`, `iss`, ...) is stored in an **HttpOnly, SameSite=Lax**
  cookie, so page JavaScript cannot read it. The algorithm is pinned to HS256. API clients can instead
  send `Authorization: Bearer <token>` (get one from `POST /api/token`).
- **Authorization:** the role is read from the **database** on every protected request, not trusted from the token.
- **CSRF:** every POST form carries a hidden token that is an HMAC of a secret cookie (signed double-submit).
  A forged cross-site form cannot know it. Cookies are also SameSite=Lax. Tokens rotate on login/logout.
- **Login safety:** identical error for unknown email and wrong password, a dummy bcrypt check so response
  time does not reveal valid emails, 10 failed logins per 10 minutes per IP, and `next=` redirects limited to
  paths on this site.
- **ORM:** no raw SQL in the routes. `select()` queries are parameterized, so SQL injection is not possible.

## Production checklist
- Serve over **HTTPS** and set `COOKIE_SECURE=1`. Set `TRUST_PROXY=1` behind a proxy.
- Use a long random `SECRET_KEY` (changing it logs everyone out) and a strong `ADMIN_PASSWORD`.
- Set the same variables in your host's dashboard. Never commit `.env`.

## Known limits (good next steps)
- Content pages read an in-memory copy refreshed on every admin save and every 30 seconds, so with several
  server processes another worker can lag by up to 30 seconds.
- There is no undo or edit history for content, so back up your database.
- JWTs are stateless: logging out deletes the cookie but a copied token stays valid until it expires
  (default 60 minutes). Next steps: refresh tokens, a token blacklist, or server-side sessions.
- No email verification, password reset or "change password" yet.
- The rate limiter is in memory (per process, resets on restart). Use Redis for multiple workers.
- No Content-Security-Policy header yet (the theme script is inline). No CAPTCHA, no 2FA.
- Use Alembic for schema migrations once the schema changes regularly.

